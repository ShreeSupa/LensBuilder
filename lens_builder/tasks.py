"""Background pipeline: pick up mail, file it, group it into monthly runs, build complete runs."""

import frappe
from frappe.utils import add_days, nowdate

from lens_builder.intake import clients_for_sender, process_communication


def run_pipeline(trigger: str = "Scheduled"):
	"""Scheduled every 5 minutes; runs when the sync settings say so. Each step is safe to repeat."""
	from lens_builder import sync_log

	if trigger == "Scheduled" and not sync_log.due_now():
		return
	with sync_log.sync_run(trigger):
		if sync_log.settings().sync_via != "Upload only":
			sweep_mail()
		retry_unmatched()
		assemble_runs()


def sweep_mail(days: int = 45) -> int:
	"""Process received emails from report senders that have no stored files yet."""
	done = 0
	from lens_builder import sync_log

	filters = {"sent_or_received": "Received", "communication_date": [">=", add_days(nowdate(), -days)]}
	if sync_log.settings().email_account:
		filters["email_account"] = sync_log.settings().email_account
	for c in frappe.get_all(
		"Communication",
		filters=filters,
		fields=["name", "sender"],
	):
		if not clients_for_sender(c.sender):
			continue
		if frappe.db.exists("Lens Inbound File", {"communication": c.name}):
			continue
		try:
			if process_communication(c.name):
				done += 1
			frappe.db.commit()  # nosemgrep: keep each email's filing even if a later one fails
		except Exception:
			frappe.db.rollback()
			frappe.log_error(f"Lens Builder could not process email {c.name}", reference_doctype="Communication", reference_name=c.name)
	return done


def retry_unmatched():
	"""Re-check unmatched files, e.g. after a property or report type was added."""
	from lens_builder import classify

	from lens_builder.intake import settle_email

	emails = set()
	for f in frappe.get_all("Lens Inbound File", filters={"status": "Unmatched"}, fields=["name", "file_name", "communication"]):
		prop = classify.detect_property(f.file_name)
		rtype = classify.detect_report_type(f.file_name, prop)
		if prop and rtype:
			frappe.db.set_value("Lens Inbound File", f.name, {
				"property": prop, "report_type": rtype, "status": "Matched",
				"client": frappe.db.get_value("Lens Property", prop, "client"), "match_note": "Matched on retry",
			})
			if f.communication:
				emails.add(f.communication)
	# Files matched now get the same month and repeat checks as files matched on arrival.
	for comm in emails:
		settle_email(frappe.get_all("Lens Inbound File", filters={"communication": comm}, pluck="name"))


def assemble_runs(pairs: list | None = None) -> list[str]:
	"""Create or refresh one run per property and month; build those that are complete.
	Without pairs, every property and month with newly matched files."""
	touched = []
	if pairs is None:
		pairs = frappe.get_all(
			"Lens Inbound File",
			filters={"status": "Matched"},
			fields=["property", "period"],
			group_by="property, period",
		)
	for p in pairs:
		if not p.property or not p.period:
			continue
		run = get_or_create_run(p.property, p.period)
		if run.status == "Sent":
			continue
		was = (run.status, run.missing_reports or "")
		changed = run.refresh_items()
		# A new summary or approval can change what is missing without changing the files.
		changed = changed or was != (run.status, run.missing_reports or "")
		auto = frappe.db.get_value("Lens Client", run.client, "auto_build")
		if auto and not run.missing_reports and (changed or run.status in ("Collecting", "Ready")):
			run.build()
		elif changed:
			run.save(ignore_permissions=True)
		touched.append(run.name)
	return touched


def get_or_create_run(prop: str, period):
	name = frappe.db.get_value("Lens Report Run", {"property": prop, "period": period})
	if name:
		return frappe.get_doc("Lens Report Run", name)
	return frappe.get_doc({"doctype": "Lens Report Run", "property": prop, "period": period}).insert(ignore_permissions=True)


def pull_reporting_mailbox():
	"""Every minute: check the reports mailbox, so new reports load within a minute or two.
	Uses Frappe's own job name, so it never runs next to Frappe's regular check."""
	from frappe.email.doctype.email_account.email_account import pull_from_email_account
	from frappe.utils.background_jobs import get_jobs

	from lens_builder import sync_log

	s = sync_log.settings()
	if not s.enabled or s.sync_via == "Upload only":
		return
	accounts = [s.email_account] if s.email_account else frappe.get_all(
		"Email Account", filters={"enable_incoming": 1, "awaiting_password": 0}, pluck="name"
	)
	queued = get_jobs(site=frappe.local.site, key="job_name").get(frappe.local.site, [])
	for acct in accounts:
		job_name = f"pull_from_email_account|{acct}"
		if job_name not in queued:
			frappe.enqueue(pull_from_email_account, "short", job_name=job_name, email_account=acct)
