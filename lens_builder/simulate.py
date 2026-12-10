"""Simulate report emails arriving from the accounting system, for testing without a mailbox.

It creates the same records Frappe creates when an Email Account receives mail:
a received Communication with the attachments stored as private Files.
"""

import os

import frappe
from frappe import _
from frappe.utils import now_datetime
from frappe.utils.file_manager import save_file


def simulate_yardi_email(
	paths: list[str] | str,
	sender: str = "cdr@yardi.com",
	subject: str = "Scheduler Reports",
	recipients: str = "reports@renocrew.com",
	body: str = "Attached report(s)",
) -> str:
	"""Command-line test helper: bench --site SITE execute lens_builder.simulate.simulate_yardi_email --kwargs "{'paths': '/path/reports.zip'}" """
	if getattr(frappe.local, "request", None):
		frappe.throw(_("This command reads server files and runs only from the command line."))
	if isinstance(paths, str):
		paths = [paths]
	comm = frappe.get_doc({
		"doctype": "Communication",
		"communication_type": "Communication",
		"communication_medium": "Email",
		"sent_or_received": "Received",
		"sender": sender,
		"recipients": recipients,
		"subject": subject,
		"content": body,
		"communication_date": now_datetime(),
		"email_status": "Open",
	}).insert(ignore_permissions=True)
	frappe.flags.lens_now = True  # process right away instead of waiting for a worker
	try:
		for p in paths:
			# Command-line only (guarded above), so the path comes from the operator.
			with open(p, "rb") as fh:  # nosemgrep
				save_file(os.path.basename(p), fh.read(), "Communication", comm.name, is_private=1)
	finally:
		frappe.flags.lens_now = False
	return comm.name
