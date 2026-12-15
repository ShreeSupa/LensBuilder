"""Endpoints for the Lens Builder front end (/lens). Every call checks the user's DocType permissions."""

from collections import Counter

import frappe
from frappe import _
from frappe.utils import add_days, get_first_day, getdate, nowdate

PROPERTY_FIELDS = {"property_code", "secondary_codes", "property_name", "legal_name", "cover_entity", "address", "send_to", "cc", "run_day", "delivery", "send_as_excel", "active"}


def _period(period: str | None):
	return get_first_day(getdate(period)) if period else get_first_day(add_days(get_first_day(nowdate()), -1))


def _can(doctype: str, ptype: str = "read", doc=None):
	frappe.has_permission(doctype, ptype, doc, throw=True)


@frappe.whitelist(methods=["POST"])
def run_pipeline_now() -> dict:
	"""Run intake and report building immediately."""
	frappe.only_for(["Lens Manager", "System Manager"])
	from lens_builder import sync_log, tasks

	with sync_log.sync_run("Manual"):
		emails = tasks.sweep_mail()
		tasks.retry_unmatched()
		runs = tasks.assemble_runs()
	return {"emails_processed": emails, "runs_updated": len(runs)}


@frappe.whitelist(methods=["GET", "POST"])
def boot() -> dict:
	_can("Lens Client")
	clients = frappe.get_list("Lens Client", fields=["name", "client_name", "short_code", "accounting_system", "enabled"], order_by="client_name asc")
	return {
		"clients": clients,
		"user": frappe.session.user,
		"full_name": frappe.utils.get_fullname(frappe.session.user),
		"is_manager": bool({"Lens Manager", "System Manager"} & set(frappe.get_roles())),
	}


def _run_status(props: list[str], period) -> dict:
	rows = frappe.get_list("Lens Report Run", filters={"property": ["in", props or [""]], "period": period}, fields=["name", "property", "status", "missing_reports", "page_count", "output_file"])
	return {r.property: r for r in rows}


def _summary_status(props: list[str], period) -> dict:
	rows = frappe.get_list("Lens Summary", filters={"property": ["in", props or [""]], "period": period}, fields=["name", "property", "status"])
	return {r.property: r for r in rows}


@frappe.whitelist(methods=["GET", "POST"])
def properties(client: str, period: str | None = None) -> list[dict]:
	_can("Lens Property")
	p = _period(period)
	props = frappe.get_list("Lens Property", filters={"client": client}, fields=["name", "property_code", "property_name", "run_day", "active"], order_by="property_name asc", limit_page_length=0)
	names = [x.name for x in props]
	pkg = {}
	for r in frappe.get_all("Lens Package Item", filters={"parent": ["in", names or [""]], "parenttype": "Lens Property"}, fields=["parent", "report_type"], order_by="idx asc"):
		pkg.setdefault(r.parent, []).append(r.report_type)
	runs, sums = _run_status(names, p), _summary_status(names, p)
	for x in props:
		x.package = pkg.get(x.name, [])
		r = runs.get(x.name)
		x.run = {"name": r.name, "status": r.status, "missing": r.missing_reports} if r else None
		s = sums.get(x.name)
		x.summary = {"name": s.name, "status": s.status} if s else None
	return props


@frappe.whitelist(methods=["GET", "POST"])
def dashboard(client: str, period: str | None = None) -> dict:
	props = properties(client, period)
	p = _period(period)
	status = Counter((x.run or {}).get("status") or "Not started" for x in props)
	sums = Counter((x.summary or {}).get("status") or "None" for x in props)
	mix = Counter(r for x in props for r in x.package)
	due = sorted([x for x in props if (x.run or {}).get("status") != "Sent"], key=lambda x: (x.run_day or 99, x.property_name))[:8]
	unmatched = frappe.db.count("Lens Inbound File", {"status": ["in", ["Unmatched", "Error"]], "client": ["in", [client, ""]]}) if frappe.has_permission("Lens Inbound File") else 0
	received = frappe.db.count("Lens Inbound File", {"client": client, "period": p}) if frappe.has_permission("Lens Inbound File") else 0
	flags = frappe.get_list("Lens Report Type", filters={"notes": ["is", "set"]}, fields=["name", "notes"], limit_page_length=8)
	return {
		"period": str(p),
		"properties": len(props),
		"reports_per_month": sum(len(x.package) for x in props),
		"status": status,
		"summaries": sums,
		"mix": mix.most_common(9),
		"due": due,
		"unmatched": unmatched,
		"files_this_period": received,
		"flags": flags,
		**_dashboard_bi(client, p, props),
	}


def _dashboard_bi(client: str, p, props: list) -> dict:
	"""Figures for the BI view: six-month trend, per-property completeness, missing reports."""
	from frappe.utils import add_months

	months = [add_months(p, -i) for i in range(5, -1, -1)]
	can_files = frappe.has_permission("Lens Inbound File")
	have = {}
	if can_files:
		for r in frappe.get_all(
			"Lens Inbound File",
			filters={"client": client, "period": p, "status": ["in", ["Matched", "Used"]]},
			fields=["property", "report_type"],
			distinct=True,
		):
			have.setdefault(r.property, set()).add(r.report_type)
	trend = []
	for m in months:
		files = frappe.db.count("Lens Inbound File", {"client": client, "period": m}) if can_files else 0
		runs = Counter(frappe.get_all("Lens Report Run", filters={"client": client, "period": m}, pluck="status"))
		trend.append({"period": str(m), "files": files, "sent": runs.get("Sent", 0), "built": runs.get("Built", 0)})
	complete, missing = [], []
	for x in props:
		if not x.package:
			continue
		got = have.get(x.name, set())
		need = [r for r in x.package if r not in got]
		complete.append({"name": x.name, "property_name": x.property_name, "property_code": x.property_code, "have": len(x.package) - len(need), "need": len(x.package), "status": (x.run or {}).get("status")})
		if (x.run or {}).get("status") != "Sent":
			missing += [{"property": x.name, "property_name": x.property_name, "report": r} for r in need]
	complete.sort(key=lambda c: (c["have"] / c["need"], c["property_name"] or ""))
	return {"trend": trend, "complete": complete, "missing": missing[:200], "missing_by_report": Counter(m["report"] for m in missing).most_common(8)}


@frappe.whitelist(methods=["GET", "POST"])
def property_detail(name: str, period: str | None = None) -> dict:
	prop = frappe.get_doc("Lens Property", name)
	prop.check_permission("read")
	p = _period(period)
	client = frappe.get_doc("Lens Client", prop.client)
	from lens_builder.summary import sections

	summary = frappe.db.get_value("Lens Summary", {"property": name, "period": p}, "*", as_dict=True)
	items = frappe.get_list("Lens Summary Item", filters={"property": name}, fields=["name", "section", "title", "state", "closed_period", "description", "creation"], order_by="creation asc")
	updates = {}
	for u in frappe.get_all("Lens Summary Update", filters={"parent": ["in", [i.name for i in items] or [""]], "parenttype": "Lens Summary Item"}, fields=["parent", "name", "update_date", "text", "idx"], order_by="idx asc"):
		updates.setdefault(u.parent, []).append(u)
	for i in items:
		i.updates = updates.get(i.name, [])
	last = frappe.get_all("Lens Summary", filters={"property": name, "period": ["<", p]}, fields=["period"], order_by="period desc", limit=1)
	return {
		"property": prop.as_dict(),
		"client": {
			"name": client.name, "accounting_system": client.accounting_system, "summary_title": client.summary_title,
			"group_heading": client.group_heading, "sections": sections(client), "policies_label": client.policies_label,
			"occupants_label": client.occupants_label, "unit_label": client.unit_label, "tenant_label": client.tenant_label,
			"statuses": [s.strip() for s in (client.compliance_statuses or "").splitlines() if s.strip()],
			"expiry_warn_days": client.expiry_warn_days or 60,
		},
		"period": str(p),
		"previous_period": str(last[0].period) if last else None,
		"summary": summary,
		"items": items,
		"runs": frappe.get_list("Lens Report Run", filters={"property": name}, fields=["name", "period", "status", "page_count", "output_file", "missing_reports", "built_on"], order_by="period desc", limit_page_length=12),
		"run": frappe.db.get_value("Lens Report Run", {"property": name, "period": p}, ["name", "status", "page_count", "output_file", "missing_reports", "built_on", "build_log", "sent_to", "sent_on", "skipped_sections", "confirmed_sections"], as_dict=True),
		"unconfirmed": _unconfirmed(name, p),
		"group": frappe.db.get_value("Lens Report Group Property", {"property": name, "parenttype": "Lens Report Group"}, "parent"),
		"run_items": frappe.get_all("Lens Run Item", filters={"parenttype": "Lens Report Run", "parent": frappe.db.get_value("Lens Report Run", {"property": name, "period": p}) or ""}, fields=["report_type", "inbound_file", "source_kind", "pages"], order_by="idx asc"),
		"files": frappe.get_list("Lens Inbound File", filters={"property": name, "period": p}, fields=["name", "file_name", "file_type", "report_type", "status", "pages", "received_on", "sender", "pdf_file"], order_by="received_on desc"),
	}


@frappe.whitelist(methods=["POST"])
def save_property(name: str, values: dict) -> dict:
	doc = frappe.get_doc("Lens Property", name)
	doc.check_permission("write")
	for k, v in (values or {}).items():
		if k in PROPERTY_FIELDS:
			doc.set(k, v)
		elif k == "package":
			doc.set("package", [{"report_type": r.get("report_type"), "required": r.get("required", 1)} for r in v])
		elif k == "policies":
			doc.set("policies", [{f: r.get(f) for f in ("coverage", "carrier", "expires", "note")} for r in v])
		elif k == "occupants":
			doc.set("occupants", [{f: r.get(f) for f in ("unit", "tenant", "status")} for r in v])
	doc.save()
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def create_property(client: str, property_code: str, property_name: str, reports: list | None = None) -> str:
	_can("Lens Property", "create")
	from lens_builder.setup import ensure_report_types

	reports = [r for r in (reports or []) if r]
	ensure_report_types(reports)
	doc = frappe.get_doc({"doctype": "Lens Property", "client": client, "property_code": property_code.strip(), "property_name": property_name.strip(),
		"package": [{"report_type": r, "required": 1} for r in reports]}).insert()
	return doc.name


@frappe.whitelist(methods=["POST"])
def start_summary(property: str, period: str) -> str:
	_can("Lens Summary", "create")
	from lens_builder.summary import start

	return start(property, period)


@frappe.whitelist(methods=["POST"])
def set_summary(name: str, values: dict) -> dict:
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("write")
	status = (values or {}).get("status")
	if status and status not in ("Draft", "In review", "Approved"):
		frappe.throw(_("Unknown status"))
	if doc.status != "Draft" and set(values) - {"status"}:
		frappe.throw(_("Send the summary back to Draft before editing it."))
	for k in ("report_title", "address", "occupancy", "status"):
		if k in values:
			doc.set(k, values[k])
	doc.save()
	if status:
		_refresh_run(doc.property, doc.period)
	return doc.as_dict()


def _refresh_run(prop: str, period, create: bool = False):
	"""Bring the month's report run up to date; build it if it is now complete and the client builds automatically."""
	name = frappe.db.get_value("Lens Report Run", {"property": prop, "period": period})
	if not name and create:
		from lens_builder.tasks import get_or_create_run

		name = get_or_create_run(prop, period).name
	if not name:
		return
	run = frappe.get_doc("Lens Report Run", name)
	if run.status == "Sent":
		return
	run.refresh_items()
	run.save(ignore_permissions=True)
	if not run.missing_reports and frappe.db.get_value("Lens Client", run.client, "auto_build"):
		run.build()


def _editable_summary(item_property: str, period: str | None):
	if not period:
		return
	status = frappe.db.get_value("Lens Summary", {"property": item_property, "period": _period(period)}, "status")
	if status and status != "Draft":
		frappe.throw(_("Send the summary back to Draft before editing it."))


@frappe.whitelist(methods=["POST"])
def save_item(values: dict, name: str | None = None, period: str | None = None) -> dict:
	"""Create or update a summary item with its dated updates."""
	if name:
		doc = frappe.get_doc("Lens Summary Item", name)
		doc.check_permission("write")
	else:
		_can("Lens Summary Item", "create")
		doc = frappe.new_doc("Lens Summary Item")
		doc.property = values.get("property")
	_editable_summary(doc.property, period)
	for k in ("section", "title", "description"):
		if k in values:
			doc.set(k, values[k])
	if "state" in values:
		doc.state = values["state"]
		doc.closed_period = _period(period) if doc.state == "Closed" else None
	if "updates" in values:
		doc.set("updates", [{"update_date": u.get("update_date"), "text": u.get("text")} for u in values["updates"] if (u.get("text") or "").strip()])
	doc.save()
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def delete_item(name: str, period: str | None = None):
	doc = frappe.get_doc("Lens Summary Item", name)
	doc.check_permission("delete")
	_editable_summary(doc.property, period)
	doc.delete()


@frappe.whitelist(methods=["POST"])
def summary_preview(name: str) -> str:
	"""Render the summary PDF and attach it to the summary; returns its URL."""
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("read")
	from frappe.utils.file_manager import save_file

	from lens_builder.summary import document_pdf, summary_pdf

	code = frappe.db.get_value("Lens Property", doc.property, "property_code")
	fname = f"{code} Management Summary preview {getdate(doc.period).strftime('%B %Y')}.pdf"
	old = frappe.get_all("File", filters={"attached_to_doctype": "Lens Summary", "attached_to_name": name, "file_name": ["like", f"{code} Management Summary preview%"]}, pluck="name")
	for f in old:
		frappe.delete_doc("File", f, ignore_permissions=True)
	pdf = document_pdf(name) if (doc.document_html or "").strip() else summary_pdf(name)
	return save_file(fname, pdf, "Lens Summary", name, is_private=1).file_url


@frappe.whitelist(methods=["POST"])
def upload_reports(file_name: str) -> dict:
	"""Process a zip or report file the user uploaded, then refresh runs."""
	_can("Lens Inbound File", "create")
	f = frappe.get_doc("File", file_name)
	f.check_permission("read")
	from lens_builder import intake, tasks

	created = intake.process_upload(file_name)
	tasks.assemble_runs()
	rows = frappe.get_all("Lens Inbound File", filters={"name": ["in", created or [""]]}, fields=["file_name", "status", "property", "report_type", "period"])
	return {"created": len(created), "files": rows}


@frappe.whitelist(methods=["POST"])
def run_action(name: str, action: str):
	"""Build, refresh or mark a report run as sent."""
	if action not in ("build", "refresh", "mark_sent"):
		frappe.throw(_("Unknown action"))
	doc = frappe.get_doc("Lens Report Run", name)
	doc.check_permission("write")
	if action == "refresh":
		doc.refresh()
	else:
		getattr(doc, action)()
	return frappe.db.get_value("Lens Report Run", name, ["name", "status", "page_count", "output_file", "missing_reports"], as_dict=True)


def _emails(text: str | None) -> list[str]:
	import re

	return [e for e in re.split(r"[,;\s]+", text or "") if e]


@frappe.whitelist(methods=["GET", "POST"])
def email_draft(name: str) -> dict:
	"""Recipients, subject and message to start the send dialog with."""
	run = frappe.get_doc("Lens Report Run", name)
	run.check_permission("read")
	prop = frappe.get_doc("Lens Property", run.property)
	client = frappe.get_doc("Lens Client", prop.client)
	label = getdate(run.period).strftime("%B %Y")
	title = client.cover_title or "Management Report"
	return {
		"to": ", ".join(_emails(prop.send_to)),
		"cc": ", ".join(_emails(prop.cc)),
		"subject": f"{prop.property_name} – {title} – {label}",
		"message": f"Hello,\n\nPlease find attached the {title.lower()} for {prop.property_name} for {label}.\n\nKind regards,\n{client.client_name}",
		"attachment": (run.output_file or "").rsplit("/", 1)[-1],
		"pages": run.page_count,
	}


@frappe.whitelist(methods=["POST"])
def email_report(name: str, to: str, subject: str, message: str, cc: str | None = None) -> dict:
	"""Email the built report PDF and mark the month as sent."""
	from frappe.utils import validate_email_address

	from lens_builder.merge import _file_bytes

	run = frappe.get_doc("Lens Report Run", name)
	run.check_permission("write")
	if run.status not in ("Built", "Sent") or not run.output_file:
		frappe.throw(_("Build the report before sending it."))
	recipients, copies = _emails(to), _emails(cc)
	if not recipients:
		frappe.throw(_("Add at least one recipient."))
	for e in recipients + copies:
		if not validate_email_address(e):
			frappe.throw(_("{0} is not a valid email address.").format(e))
	from lens_builder import email_templates as et

	prop = frappe.get_doc("Lens Property", run.property)
	client = frappe.get_doc("Lens Client", prop.client)
	fname = run.output_file.rsplit("/", 1)[-1]
	body = et.message_html(message)
	_, html = et.render(et.REPORT, {
		"title": client.cover_title or "Management Report", "period_label": getdate(run.period).strftime("%B %Y"),
		"property_name": prop.property_name, "message": body, "file_name": fname, "pages": run.page_count or "",
		"sections": [i.report_type for i in run.items if i.report_type not in ("Cover Page", "Table of Contents")],
	}, subject, body)
	frappe.sendmail(
		recipients=recipients, cc=copies, subject=subject, message=html,
		attachments=[{"fname": fname, "fcontent": _file_bytes(run.output_file)}],
		reference_doctype="Lens Report Run", reference_name=run.name, now=True,
	)
	run.sent_to = ", ".join(recipients + copies)
	run.sent_on, run.sent_by, run.status = frappe.utils.now_datetime(), frappe.session.user, "Sent"
	run.save()
	return frappe.db.get_value("Lens Report Run", name, ["name", "status", "sent_to", "sent_on"], as_dict=True)


@frappe.whitelist(methods=["POST"])
def reprocess_emails(days: int = 30) -> dict:
	"""Work out the month again for files received in the last `days` days and update the reports."""
	_can("Lens Inbound File", "write")
	from lens_builder import classify
	from lens_builder.intake import settle_email
	from lens_builder.merge import _file_bytes

	since = frappe.utils.add_days(frappe.utils.now_datetime(), -int(days))
	rows = frappe.get_all("Lens Inbound File", filters={"creation": [">=", since], "communication": ["is", "set"]}, fields=["name", "communication", "property", "period", "file_type", "source_file", "status", "match_note"], order_by="creation asc")
	touched, emails = set(), {}
	for r in rows:
		emails.setdefault(r.communication, []).append(r.name)
		touched.add((r.property, r.period))
		values = {"period": None, "period_source": None}
		if r.source_file:
			try:
				values["period"], values["period_source"] = classify.period_from_content(_file_bytes(r.source_file), r.file_type)
			except Exception:
				pass
		note = "; ".join(x for x in (r.match_note or "").split("; ") if x and not x.startswith(("File shows ", "Same file already", "Replaced by a newer copy")))
		values["match_note"] = note
		if r.status == "Ignored" and ("Same file already" in (r.match_note or "") or "Replaced by a newer copy" in (r.match_note or "")):
			values["status"] = "Matched" if r.property and frappe.db.get_value("Lens Inbound File", r.name, "report_type") else "Unmatched"
		frappe.db.set_value("Lens Inbound File", r.name, values)
	for names in emails.values():
		settle_email(names)
	for r in frappe.get_all("Lens Inbound File", filters={"name": ["in", [n for v in emails.values() for n in v]]}, fields=["property", "period"]):
		touched.add((r.property, r.period))
	for prop, period in touched:
		if prop and period:
			_refresh_run(prop, period, create=True)
	return {"emails": len(emails), "files": len(rows), "reports_updated": len([t for t in touched if all(t)])}


@frappe.whitelist(methods=["POST"])
def reconvert_files(days: int = 60) -> dict:
	"""Convert received Excel and CSV files to PDF again, e.g. after the layout improved."""
	_can("Lens Inbound File", "write")
	from frappe.utils.file_manager import save_file

	from lens_builder.convert import page_count, to_pdf
	from lens_builder.merge import _file_bytes

	since = frappe.utils.add_days(frappe.utils.now_datetime(), -int(days))
	done, touched = 0, set()
	for r in frappe.get_all("Lens Inbound File", filters={"creation": [">=", since], "file_type": ["in", ["xlsx", "xls", "csv"]], "source_file": ["is", "set"]}, fields=["name", "file_name", "file_type", "source_file", "property", "period"]):
		pdf = to_pdf(_file_bytes(r.source_file), r.file_type, r.file_name)
		url = save_file(r.file_name.rsplit(".", 1)[0] + ".pdf", pdf, "Lens Inbound File", r.name, is_private=1).file_url
		frappe.db.set_value("Lens Inbound File", r.name, {"pdf_file": url, "pages": page_count(pdf)})
		touched.add((r.property, r.period))
		done += 1
	for prop, period in touched:
		if prop and period:
			_refresh_run(prop, period)
	return {"files": done, "reports": len(touched)}


@frappe.whitelist(methods=["POST"])
def ensure_run(property: str, period: str) -> str:
	_can("Lens Report Run", "create")
	from lens_builder.tasks import get_or_create_run

	run = get_or_create_run(property, _period(period))
	run.refresh_items()
	run.save()
	return run.name


@frappe.whitelist(methods=["POST"])
def assign_file(name: str, property: str, report_type: str, period: str) -> dict:
	"""Manually file an unmatched document."""
	doc = frappe.get_doc("Lens Inbound File", name)
	doc.check_permission("write")
	doc.property, doc.report_type, doc.period = property, report_type, _period(period)
	doc.status = "Matched"
	doc.match_note = (doc.match_note or "") + f"; filed by {frappe.session.user}"
	doc.save()
	_refresh_run(property, _period(period), create=True)
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def import_properties(client: str, file_name: str, mode: str = "merge") -> dict:
	"""Create or update properties from an uploaded spreadsheet (code, name, report columns)."""
	_can("Lens Property", "create")
	if mode not in ("merge", "replace"):
		frappe.throw(_("Unknown import mode"))
	from lens_builder.setup import ensure_report_types, parse_property_sheet

	f = frappe.get_doc("File", file_name)
	f.check_permission("read")
	content = f.get_content()
	rows = parse_property_sheet(content.encode() if isinstance(content, str) else content)
	if not rows:
		frappe.throw(_("No properties found. The sheet needs a code column, a name column and a report column."))
	ensure_report_types([r for p in rows for r in p["reports"]])
	codes = {p["code"] for p in rows}
	if mode == "replace":
		for name in frappe.get_list("Lens Property", filters={"client": client, "name": ["not in", list(codes)]}, pluck="name"):
			frappe.db.set_value("Lens Property", name, "active", 0)
	for p in rows:
		exists = frappe.db.exists("Lens Property", p["code"])
		doc = frappe.get_doc("Lens Property", p["code"]) if exists else frappe.new_doc("Lens Property")
		doc.update({"client": client, "property_code": p["code"], "property_name": p["name"], "active": 1})
		if p["reports"]:
			doc.set("package", [{"report_type": r, "required": 1} for r in p["reports"]])
		doc.save()
	return {"properties": len(rows), "reports": sum(len(p["reports"]) for p in rows)}


def _replace_attachment(doctype: str, name: str, file_name: str, content: bytes) -> str:
	from frappe.utils.file_manager import save_file

	for old in frappe.get_all("File", filters={"attached_to_doctype": doctype, "attached_to_name": name, "file_name": ["like", file_name.rsplit(".", 1)[0] + "%"]}, pluck="name"):
		frappe.delete_doc("File", old, ignore_permissions=True)
	return save_file(file_name, content, doctype, name, is_private=1).file_url


@frappe.whitelist(methods=["POST"])
def summary_word(name: str) -> str:
	"""The summary as a Word file to edit; returns its URL."""
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("read")
	from lens_builder.summary_word import summary_docx

	code = frappe.db.get_value("Lens Property", doc.property, "property_code")
	return _replace_attachment("Lens Summary", name, f"{code} Management Summary {getdate(doc.period).strftime('%B %Y')}.docx", summary_docx(name))


def _uploaded_pdf(file_name: str) -> tuple[bytes, str]:
	"""PDF bytes of an uploaded PDF or Word file."""
	from lens_builder.convert import word_to_pdf

	f = frappe.get_doc("File", file_name)
	f.check_permission("read")
	content = f.get_content()
	content = content.encode() if isinstance(content, str) else content
	ext = f.file_name.rsplit(".", 1)[-1].lower()
	if ext == "pdf":
		return content, f.file_name
	if ext in ("docx", "doc", "odt"):
		return word_to_pdf(content, ext), f.file_name
	if ext in ("xlsx", "xls", "csv"):
		from lens_builder.convert import to_pdf

		return to_pdf(content, ext, f.file_name.rsplit(".", 1)[0]), f.file_name
	frappe.throw(_("Upload a PDF, Word, Excel or CSV file."))


@frappe.whitelist(methods=["POST"])
def upload_edited_summary(name: str, file_name: str) -> dict:
	"""Use an edited Word or PDF file as this month's summary."""
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("write")
	pdf, source = _uploaded_pdf(file_name)
	code = frappe.db.get_value("Lens Property", doc.property, "property_code")
	doc.edited_file = _replace_attachment("Lens Summary", name, f"{code} Management Summary edited {getdate(doc.period).strftime('%B %Y')}.pdf", pdf)
	doc.edited_source, doc.edited_on, doc.edited_by = source, frappe.utils.now_datetime(), frappe.session.user
	doc.save()
	_refresh_run(doc.property, doc.period)
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def clear_edited_summary(name: str) -> dict:
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("write")
	doc.edited_file = doc.edited_source = doc.edited_on = doc.edited_by = None
	doc.save()
	_refresh_run(doc.property, doc.period)
	return doc.as_dict()


@frappe.whitelist(methods=["GET", "POST"])
def summary_document(name: str) -> str:
	"""The document to edit: the saved one, or a fresh one built from the form."""
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("read")
	from lens_builder.summary import summary_html

	return doc.document_html if (doc.document_html or "").strip() else summary_html(name)


@frappe.whitelist(methods=["POST"])
def save_summary_document(name: str, html: str) -> dict:
	"""Save the document edited in the app; the report uses it from now on."""
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("write")
	if doc.status != "Draft":
		frappe.throw(_("Reopen the summary to edit it."))
	doc.document_html = html
	doc.document_on, doc.document_by = frappe.utils.now_datetime(), frappe.session.user
	doc.save()
	_refresh_run(doc.property, doc.period)
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def clear_summary_document(name: str) -> dict:
	"""Stop using the document; the report goes back to the form."""
	doc = frappe.get_doc("Lens Summary", name)
	doc.check_permission("write")
	doc.document_html = doc.document_on = doc.document_by = None
	doc.save()
	_refresh_run(doc.property, doc.period)
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def section_action(property: str, period: str, report_type: str, action: str) -> dict:
	"""Remove the file used for a section, or skip / include a section for this month."""
	if action not in ("remove", "skip", "include"):
		frappe.throw(_("Unknown action"))
	frappe.get_doc("Lens Property", property).check_permission("write")
	p = _period(period)
	if action == "remove":
		_can("Lens Inbound File", "write")
		for name in frappe.get_all("Lens Inbound File", filters={"property": property, "period": p, "report_type": report_type, "status": ["in", ["Matched", "Used"]]}, pluck="name"):
			frappe.db.set_value("Lens Inbound File", name, {"status": "Ignored", "match_note": _("Removed from the report by {0}").format(frappe.session.user)})
	else:
		from lens_builder.tasks import get_or_create_run

		run = get_or_create_run(property, p)
		run.check_permission("write")
		names = [x for x in run.skipped() if x != report_type]
		if action == "skip":
			names.append(report_type)
		run.skipped_sections = "\n".join(names)
		run.save()
	_refresh_run(property, p, create=True)
	return frappe.db.get_value("Lens Report Run", {"property": property, "period": p}, ["name", "status", "skipped_sections", "missing_reports"], as_dict=True) or {}


@frappe.whitelist(methods=["POST"])
def replace_section(property: str, period: str, report_type: str, file_name: str, mode: str = "replace") -> str:
	"""Use your own file for one section ('replace'), or add it next to the files already there ('add')."""
	_can("Lens Inbound File", "create")
	frappe.get_doc("Lens Property", property).check_permission("write")
	if mode == "replace":
		for old in frappe.get_all("Lens Inbound File", filters={"property": property, "period": _period(period), "report_type": report_type, "status": ["in", ["Matched", "Used"]]}, pluck="name"):
			frappe.db.set_value("Lens Inbound File", old, {"status": "Ignored", "match_note": _("Replaced by a file loaded by {0}").format(frappe.session.user)})
	from frappe.utils.file_manager import save_file

	pdf, source = _uploaded_pdf(file_name)
	from lens_builder.convert import page_count

	doc = frappe.get_doc({
		"doctype": "Lens Inbound File", "file_name": source, "file_type": source.rsplit(".", 1)[-1].lower(),
		"property": property, "client": frappe.db.get_value("Lens Property", property, "client"), "report_type": report_type,
		"period": _period(period), "period_source": "Chosen by user", "sender": frappe.session.user, "received_on": frappe.utils.now_datetime(),
		"source_ref": f"manual:{file_name}", "status": "Matched", "match_note": f"Uploaded for {report_type} by {frappe.session.user}", "pages": page_count(pdf),
	}).insert()
	doc.source_file = frappe.db.get_value("File", file_name, "file_url")
	doc.pdf_file = save_file(source.rsplit(".", 1)[0] + ".pdf", pdf, doc.doctype, doc.name, is_private=1).file_url if not source.lower().endswith(".pdf") else doc.source_file
	doc.save()
	_refresh_run(property, _period(period), create=True)
	return doc.name


def _unconfirmed(prop: str, period) -> list[str]:
	run = frappe.db.get_value("Lens Report Run", {"property": prop, "period": period})
	return frappe.get_doc("Lens Report Run", run).unconfirmed() if run else []


@frappe.whitelist(methods=["POST"])
def remove_file(name: str) -> dict:
	"""Take one file out of its section (the other files in the section stay)."""
	doc = frappe.get_doc("Lens Inbound File", name)
	doc.check_permission("write")
	doc.db_set({"status": "Ignored", "match_note": _("Removed from the report by {0}").format(frappe.session.user)})
	_refresh_run(doc.property, doc.period, create=True)
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def confirm_section(property: str, period: str, report_type: str) -> dict:
	"""Record that the files in a section with several files are all meant to be there."""
	from lens_builder.lens_builder.doctype.lens_report_run.lens_report_run import section_key
	from lens_builder.tasks import get_or_create_run

	run = get_or_create_run(property, _period(period))
	run.check_permission("write")
	names = [i.inbound_file for i in run.items if i.report_type == report_type and i.inbound_file]
	lines = [l for l in (run.confirmed_sections or "").splitlines() if l and not l.startswith(report_type + ": ")]
	lines.append(section_key(report_type, names))
	run.confirmed_sections = "\n".join(lines)
	run.save()
	return {"report_type": report_type, "files": len(names)}


# --- Report groups: one combined report for a landlord with several properties ---


def _group_report(group: str, period) -> dict:
	return frappe.db.get_value("Lens Group Report", {"report_group": group, "period": period}, ["name", "status", "page_count", "output_file", "built_on", "missing_reports", "sent_to", "sent_on"], as_dict=True) or {}


@frappe.whitelist(methods=["GET", "POST"])
def groups(client: str, period: str | None = None) -> list[dict]:
	"""Every report group of the client, with each property's status for the month."""
	_can("Lens Report Group")
	p = _period(period)
	out = []
	for g in frappe.get_list("Lens Report Group", filters={"client": client}, fields=["name", "group_name", "submitted_to", "send_to", "cc", "active"], order_by="group_name asc"):
		doc = frappe.get_doc("Lens Report Group", g.name)
		members = []
		for row in doc.properties:
			prop = frappe.db.get_value("Lens Property", row.property, ["name", "property_code", "property_name"], as_dict=True) or {}
			run = frappe.db.get_value("Lens Report Run", {"property": row.property, "period": p}, ["status", "missing_reports"], as_dict=True) or {}
			members.append({**prop, "for_label": row.for_label, "run_status": run.get("status") or "Not started", "missing": [m for m in (run.get("missing_reports") or "").splitlines() if m], "to_confirm": _unconfirmed(row.property, p)})
		out.append({**g, "properties": members, "report": _group_report(g.name, p)})
	return out


@frappe.whitelist(methods=["POST"])
def save_group(values: dict, name: str | None = None) -> str:
	"""Create or update a report group."""
	if name:
		doc = frappe.get_doc("Lens Report Group", name)
		doc.check_permission("write")
	else:
		_can("Lens Report Group", "create")
		doc = frappe.new_doc("Lens Report Group")
	for k in ("group_name", "client", "submitted_to", "send_to", "cc", "active"):
		if k in values:
			doc.set(k, values[k])
	if "properties" in values:
		doc.set("properties", [{"property": r.get("property"), "for_label": r.get("for_label")} for r in values["properties"] if r.get("property")])
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def build_group(group: str, period: str) -> dict:
	"""Build the combined report for a group and month."""
	from frappe.utils.file_manager import save_file

	from lens_builder.merge import assemble_group

	doc = frappe.get_doc("Lens Report Group", group)
	doc.check_permission("read")
	_can("Lens Group Report", "create")
	p = _period(period)
	name = frappe.db.get_value("Lens Group Report", {"report_group": group, "period": p})
	rep = frappe.get_doc("Lens Group Report", name) if name else frappe.get_doc({"doctype": "Lens Group Report", "report_group": group, "period": p}).insert()
	try:
		pdf, pages, notes, missing = assemble_group(doc, p)
	except Exception:
		rep.status, rep.build_log = "Error", frappe.get_traceback()
		rep.save()
		raise
	client = frappe.get_doc("Lens Client", doc.client)
	label = getdate(p).strftime("%B %Y")
	fname = f"{doc.group_name} {client.report_name or 'Management Report'} - {label}.pdf"
	rep.output_file = save_file(fname, pdf, rep.doctype, rep.name, is_private=1).file_url
	rep.page_count, rep.built_on, rep.status = pages, frappe.utils.now_datetime(), "Built"
	rep.missing_reports = "\n".join(missing)
	rep.build_log = "\n".join(notes)
	rep.save()
	return _group_report(group, p)


@frappe.whitelist(methods=["GET", "POST"])
def group_email_draft(group: str, period: str) -> dict:
	doc = frappe.get_doc("Lens Report Group", group)
	doc.check_permission("read")
	client = frappe.get_doc("Lens Client", doc.client)
	p = _period(period)
	rep = _group_report(group, p)
	label = getdate(p).strftime("%B %Y")
	title = client.cover_title or "Management Report"
	return {
		"to": ", ".join(_emails(doc.send_to)), "cc": ", ".join(_emails(doc.cc)),
		"subject": f"{doc.group_name} – {title} – {label}",
		"message": f"Hello,\n\nPlease find attached the {title.lower()} for {label}.\n\nKind regards,\n{client.client_name}",
		"attachment": (rep.get("output_file") or "").rsplit("/", 1)[-1], "pages": rep.get("page_count"),
	}


@frappe.whitelist(methods=["POST"])
def email_group_report(group: str, period: str, to: str, subject: str, message: str, cc: str | None = None) -> dict:
	"""Email the combined report and mark it, and each property's month, as sent."""
	from frappe.utils import validate_email_address

	from lens_builder.merge import _file_bytes

	doc = frappe.get_doc("Lens Report Group", group)
	doc.check_permission("read")
	p = _period(period)
	name = frappe.db.get_value("Lens Group Report", {"report_group": group, "period": p})
	if not name:
		frappe.throw(_("Build the combined report before sending it."))
	rep = frappe.get_doc("Lens Group Report", name)
	rep.check_permission("write")
	if not rep.output_file:
		frappe.throw(_("Build the combined report before sending it."))
	recipients, copies = _emails(to), _emails(cc)
	if not recipients:
		frappe.throw(_("Add at least one recipient."))
	for e in recipients + copies:
		if not validate_email_address(e):
			frappe.throw(_("{0} is not a valid email address.").format(e))
	from lens_builder import email_templates as et

	client = frappe.get_doc("Lens Client", frappe.db.get_value("Lens Property", doc.properties[0].property, "client")) if doc.properties else None
	fname = rep.output_file.rsplit("/", 1)[-1]
	body = et.message_html(message)
	props = []
	for row in doc.properties:
		pages = frappe.db.get_value("Lens Report Run", {"property": row.property, "period": p}, "page_count")
		props.append({"name": frappe.db.get_value("Lens Property", row.property, "property_name") or row.property, "pages": pages or ""})
	_, html = et.render(et.GROUP, {
		"title": (client and client.cover_title) or "Management Report", "period_label": getdate(p).strftime("%B %Y"),
		"group_name": doc.group_name, "message": body, "file_name": fname, "pages": rep.page_count or "", "properties": props,
	}, subject, body)
	frappe.sendmail(
		recipients=recipients, cc=copies, subject=subject, message=html,
		attachments=[{"fname": fname, "fcontent": _file_bytes(rep.output_file)}],
		reference_doctype="Lens Group Report", reference_name=rep.name, now=True,
	)
	now, sent_to = frappe.utils.now_datetime(), ", ".join(recipients + copies)
	rep.update({"status": "Sent", "sent_to": sent_to, "sent_on": now, "sent_by": frappe.session.user})
	rep.save()
	for row in doc.properties:
		run = frappe.db.get_value("Lens Report Run", {"property": row.property, "period": p})
		if run:
			frappe.db.set_value("Lens Report Run", run, {"status": "Sent", "sent_to": sent_to, "sent_on": now, "sent_by": frappe.session.user})
	return _group_report(group, p)
