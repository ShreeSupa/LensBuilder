"""Pick up report emails, store every attachment and file it by property and month."""

import io
import re
import zipfile
from collections import Counter
from email.utils import getaddresses

import frappe
from frappe.utils import now_datetime
from frappe.utils.file_manager import save_file

from lens_builder import classify
from lens_builder.convert import ConversionError, page_count, to_pdf

SUPPORTED = {"pdf", "csv", "xlsx", "xls", "docx", "doc", "odt"}


def _ext(name: str) -> str:
	return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def clients_for_sender(sender: str | None) -> list[str]:
	"""Enabled clients that list this sender among their report senders."""
	addrs = {a.lower() for _, a in getaddresses([sender or ""]) if a}
	found = []
	for c in frappe.get_all("Lens Client", filters={"enabled": 1}, fields=["name", "sender_emails"]):
		allowed = {x.strip().lower() for x in (c.sender_emails or "").replace(",", "\n").splitlines() if x.strip()}
		if addrs & allowed:
			found.append(c.name)
	return found


def on_file_insert(doc, method=None):
	"""Hook: a file attached to an incoming email queues that email for intake."""
	if doc.attached_to_doctype != "Communication" or not doc.attached_to_name:
		return
	if frappe.db.get_value("Communication", doc.attached_to_name, "sent_or_received") != "Received":
		return
	frappe.enqueue(
		"lens_builder.intake.process_communication",
		communication=doc.attached_to_name,
		queue="short",
		enqueue_after_commit=True,
		now=bool(frappe.flags.in_test or frappe.flags.lens_now),
	)


def process_communication(communication: str) -> list[str]:
	"""Store and classify every supported attachment of one email. Safe to run twice."""
	comm = frappe.get_doc("Communication", communication)
	if comm.sent_or_received != "Received":
		return []
	clients = clients_for_sender(comm.sender)
	if not clients:
		return []
	created = []
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Communication", "attached_to_name": communication},
		fields=["name", "file_name"],
		order_by="creation asc",
	)
	for f in files:
		content = frappe.get_doc("File", f.name).get_content()
		if isinstance(content, str):
			content = content.encode()
		if _ext(f.file_name) == "zip":
			try:
				zf = zipfile.ZipFile(io.BytesIO(content))
			except zipfile.BadZipFile:
				_log_error(comm, f.file_name, "Not a readable zip file")
				continue
			for member in zf.infolist():
				base = member.filename.rsplit("/", 1)[-1]
				if member.is_dir() or base.startswith(".") or "__MACOSX" in member.filename or _ext(base) not in SUPPORTED:
					continue
				name = _add_file(comm, clients, base, zf.read(member), f"{f.name}:{member.filename}", from_zip=f.file_name)
				if name:
					created.append(name)
		elif _ext(f.file_name) in SUPPORTED:
			name = _add_file(comm, clients, f.file_name, content, f.name)
			if name:
				created.append(name)
	if created:
		_agree_on_property(created, clients)
		_fill_missing_periods(created)
	return created


def _add_file(comm, clients, file_name, content, ref, from_zip=None) -> str | None:
	if frappe.db.exists("Lens Inbound File", {"source_ref": ref}):
		return None
	doc = frappe.get_doc({
		"doctype": "Lens Inbound File",
		"file_name": file_name,
		"file_type": _ext(file_name),
		"communication": comm.name,
		"sender": comm.sender,
		"received_on": comm.communication_date or now_datetime(),
		"from_zip": from_zip,
		"source_ref": ref,
		"client": clients[0] if len(clients) == 1 else None,
		"status": "New",
	}).insert(ignore_permissions=True)
	stored = save_file(file_name, content, doc.doctype, doc.name, is_private=1)
	doc.source_file = stored.file_url
	file_and_classify(doc, content, clients, comm.subject)
	return doc.name


def file_and_classify(doc, content: bytes, clients: list[str] | None = None, subject: str | None = None):
	"""Convert to PDF, then find property, report type and month. Saves the document."""
	notes = []
	try:
		pdf = to_pdf(content, doc.file_type, doc.file_name.rsplit(".", 1)[0])
		doc.pages = page_count(pdf)
		if doc.file_type == "pdf":
			doc.pdf_file = doc.source_file
		else:
			pdf_name = doc.file_name.rsplit(".", 1)[0] + ".pdf"
			doc.pdf_file = save_file(pdf_name, pdf, doc.doctype, doc.name, is_private=1).file_url
			notes.append(f"Converted from {doc.file_type.upper()} to PDF")
	except (ConversionError, Exception) as e:  # a damaged file must not stop the rest of the email
		doc.status = "Error"
		doc.match_note = f"Could not read the file: {e}"
		doc.save(ignore_permissions=True)
		return doc

	doc.property = classify.detect_property(doc.file_name, clients)
	if doc.property:
		doc.client = frappe.db.get_value("Lens Property", doc.property, "client")
	doc.report_type = classify.detect_report_type(doc.file_name, doc.property)

	month = classify.month_from_content(content, doc.file_type)
	if month:
		doc.period, doc.period_source = month, "File contents"
	elif subject and classify.month_from_text(subject):
		doc.period, doc.period_source = classify.month_from_text(subject), "Email subject"

	if not doc.property:
		notes.append("No property code found in the file name")
	if not doc.report_type:
		notes.append("No report type matched the file name")
	doc.status = "Matched" if doc.property and doc.report_type else "Unmatched"
	doc.match_note = "; ".join(notes)
	doc.save(ignore_permissions=True)
	return doc


def _agree_on_property(names: list[str], clients: list[str]):
	"""When a file name holds several property codes, use the one the rest of the email points to."""
	rows = frappe.get_all("Lens Inbound File", filters={"name": ["in", names]}, fields=["name", "file_name", "property"])
	cands = {r.name: classify.property_candidates(r.file_name, clients) for r in rows}
	votes = Counter(c[0] for c in cands.values() if len(c) == 1)
	for r in rows:
		options = cands[r.name]
		if len(options) < 2:
			continue
		best = max(options, key=lambda p: (votes.get(p, 0), -options.index(p)))
		if best != r.property:
			rtype = classify.detect_report_type(r.file_name, best)
			frappe.db.set_value("Lens Inbound File", r.name, {
				"property": best,
				"client": frappe.db.get_value("Lens Property", best, "client"),
				"report_type": rtype,
				"status": "Matched" if rtype else "Unmatched",
				"match_note": f"File name holds several property codes; chose {best}, like the other files in this email",
			})


def _fill_missing_periods(names: list[str]):
	"""Files without a month take the month most files in the same email show, else the month before receipt."""
	rows = frappe.get_all("Lens Inbound File", filters={"name": ["in", names]}, fields=["name", "period", "received_on"])
	found = Counter(r.period for r in rows if r.period)
	common = found.most_common(1)[0][0] if found else None
	for r in rows:
		if r.period:
			continue
		period = common or classify.default_period(r.received_on)
		source = "Other files in the email" if common else "Month before the email"
		frappe.db.set_value("Lens Inbound File", r.name, {"period": period, "period_source": source})


def _log_error(comm, file_name, message):
	frappe.log_error(title=f"Lens intake: {file_name}", message=f"{message}\nEmail: {comm.name}")


def process_upload(file_doc: str) -> list[str]:
	"""Treat a file uploaded in Lens Builder like an email attachment (zips are unpacked)."""
	f = frappe.get_doc("File", file_doc)
	content = f.get_content()
	content = content.encode() if isinstance(content, str) else content
	user = frappe.session.user
	comm = frappe._dict(name=None, sender=user, subject=None, communication_date=now_datetime())
	clients = [c.name for c in frappe.get_all("Lens Client", filters={"enabled": 1})]
	created = []
	if _ext(f.file_name) == "zip":
		zf = zipfile.ZipFile(io.BytesIO(content))
		for member in zf.infolist():
			base = member.filename.rsplit("/", 1)[-1]
			if member.is_dir() or base.startswith(".") or "__MACOSX" in member.filename or _ext(base) not in SUPPORTED:
				continue
			n = _add_file(comm, clients, base, zf.read(member), f"{f.name}:{member.filename}", from_zip=f.file_name)
			if n:
				created.append(n)
	elif _ext(f.file_name) in SUPPORTED:
		n = _add_file(comm, clients, f.file_name, content, f.name)
		if n:
			created.append(n)
	if created:
		_agree_on_property(created, clients)
		_fill_missing_periods(created)
	return created
