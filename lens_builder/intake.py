"""Pick up report emails, store every attachment and file it by property and month."""

import io
import re
import zipfile
from collections import Counter
from email.utils import getaddresses

import frappe
from frappe.utils import getdate, now_datetime
from frappe.utils.file_manager import save_file

from lens_builder import classify, sync_log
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
	if not clients or not sync_log.sender_accepted(comm.sender):
		return []
	created = []
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Communication", "attached_to_name": communication},
		fields=["name", "file_name"],
		order_by="creation asc",
	)
	with sync_log.sync_run("On arrival"):
		taken = []
		for f in files:
			content = frappe.get_doc("File", f.name).get_content()
			if isinstance(content, str):
				content = content.encode()
			taken.append(_take_file(comm, clients, f, content, created))
		if created:
			_agree_on_property(created, clients)
			# Attachments can arrive one at a time; settle the month over the whole email each time.
			settle_email(frappe.get_all("Lens Inbound File", filters={"communication": communication}, pluck="name"))
		_log_taken(taken, comm, "Email")
		_rebuild_now(created)
	return created


def _rebuild_now(created):
	"""Update the reports these files belong to straight away, not at the next scheduled run."""
	if not created:
		return
	from lens_builder import tasks

	pairs = frappe.get_all(
		"Lens Inbound File",
		filters={"name": ["in", created], "status": ["in", ["Matched", "Used"]]},
		fields=["property", "period"],
		distinct=True,
	)
	try:
		tasks.assemble_runs(pairs)
	except Exception:
		# The scheduled run will try again; filing must not fail because a build did.
		frappe.log_error("Lens Builder could not rebuild after new files")


def _log_taken(taken, comm, source):
	"""Log each attachment once its files have their final property, month and status."""
	for t in taken:
		if t:
			sync_log.log_import(source, t[0], t[1], comm, t[2], t[3])


def _take_file(comm, clients, f, content, created):
	"""Store every report in one attachment (a zip is unpacked). Returns what to log."""
	mine, problems = [], []
	if _ext(f.file_name) == "zip":
		try:
			zf = zipfile.ZipFile(io.BytesIO(content))
		except zipfile.BadZipFile:
			_log_error(comm, f.file_name, "Not a readable zip file")
			problems.append("Not a readable zip file.")
			zf = None
		for member in zf.infolist() if zf else []:
			base = member.filename.rsplit("/", 1)[-1]
			if member.is_dir() or base.startswith(".") or "__MACOSX" in member.filename or _ext(base) not in SUPPORTED:
				continue
			name = _add_file(comm, clients, base, zf.read(member), f"{f.name}:{member.filename}", from_zip=f.file_name)
			if name:
				mine.append(name)
	elif _ext(f.file_name) in SUPPORTED:
		name = _add_file(comm, clients, f.file_name, content, f.name)
		if name:
			mine.append(name)
	else:
		return None
	created.extend(mine)
	return (f.file_name, content, mine, problems)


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
	try:
		stored = save_file(file_name, content, doc.doctype, doc.name, is_private=1)
	except Exception:
		# Frappe refuses files it cannot read (e.g. a PDF cut off in transit). Record it and move on.
		frappe.log_error(f"Lens Builder could not store {file_name}", reference_doctype="Communication", reference_name=comm.name)
		doc.db_set({"status": "Error", "match_note": "The file is damaged or incomplete and could not be opened. Ask Yardi to send it again, or load it by hand on the Report tab."})
		classify_name_only(doc, clients)
		return doc.name
	doc.source_file = stored.file_url
	file_and_classify(doc, content, clients, comm.subject)
	return doc.name


def classify_name_only(doc, clients):
	"""Fill property and report type from the file name, so a broken file shows up where it belongs."""
	prop = classify.detect_property(doc.file_name)
	rtype = classify.detect_report_type(doc.file_name, prop) if prop else None
	values = {}
	if prop:
		values["property"] = prop
	if rtype:
		values["report_type"] = rtype
	if values:
		doc.db_set(values)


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

	month, how = classify.period_from_content(content, doc.file_type)
	if month:
		doc.period, doc.period_source = month, how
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


def settle_email(names: list[str]):
	"""Give every file in one email the same month, then set aside files that already arrived."""
	_settle_period(names)
	_mark_repeats(names)


def _settle_period(names: list[str]):
	"""Yardi sends one month's package per email, so all its files share one month.

	Yardi period markers ("Period = Nov 2026", "Post To: 11/2026") decide; written-out months
	(cover print dates, narrative text) count only when no file has a marker.
	"""
	rows = frappe.get_all("Lens Inbound File", filters={"name": ["in", names]}, fields=["name", "period", "period_source", "received_on", "match_note"])
	if not rows:
		return
	strong = Counter(r.period for r in rows if r.period and r.period_source == classify.PERIOD_STRONG)
	weak = Counter(r.period for r in rows if r.period and r.period_source in (classify.PERIOD_WEAK, "File contents", "Email subject"))
	votes = strong or weak
	if votes:
		top = max(votes.values())
		period = max(p for p, n in votes.items() if n == top)  # a tie goes to the later month
		why = "Report period in most files of the email" if strong else "Month most files in the email show"
	else:
		period, why = classify.default_period(rows[0].received_on), "Month before the email"
	label = getdate(period).strftime("%B %Y")
	for r in rows:
		values = {"period": period}
		if r.period and getdate(r.period) != getdate(period):
			note = f"File shows {getdate(r.period).strftime('%B %Y')}; filed with the rest of the email ({label})"
			values["match_note"] = "; ".join(x for x in (r.match_note, note) if x)
			values["period_source"] = why
		elif not r.period:
			values["period_source"] = why
		frappe.db.set_value("Lens Inbound File", r.name, values)


def _mark_repeats(names: list[str]):
	"""Yardi sometimes sends a report again (a re-run or a correction). Keep the newest copy.

	Copies are recognised by file name, property and month: Yardi makes the PDF afresh each time,
	so the bytes differ even when nothing changed. Files loaded by hand are left alone.
	"""
	rows = frappe.get_all("Lens Inbound File", filters={"name": ["in", names]}, fields=["property", "period", "file_name"])
	for key in {(r.property, r.period, r.file_name) for r in rows if r.property and r.period}:
		copies = frappe.get_all(
			"Lens Inbound File",
			filters={"property": key[0], "period": key[1], "file_name": key[2], "status": ["not in", ["Error"]], "period_source": ["!=", "Chosen by user"]},
			fields=["name", "status", "communication", "match_note"], order_by="received_on desc, creation desc",
		)
		live = [c for c in copies if not (c.status == "Ignored" and "Removed from the report" in (c.match_note or ""))]
		if len(live) < 2:
			continue
		newest = live[0]
		if newest.status == "Ignored":
			frappe.db.set_value("Lens Inbound File", newest.name, {"status": "Matched" if frappe.db.get_value("Lens Inbound File", newest.name, "report_type") else "Unmatched", "match_note": ""})
		for old in live[1:]:
			if old.status != "Ignored":
				frappe.db.set_value("Lens Inbound File", old.name, {"status": "Ignored", "match_note": f"Replaced by a newer copy (email {newest.communication})"})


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
	with sync_log.sync_run("Upload"):
		taken = [_take_file(comm, clients, f, content, created)]
		if created:
			_agree_on_property(created, clients)
			settle_email(created)
		_log_taken(taken, comm, "Upload")
		_rebuild_now(created)
	return created
