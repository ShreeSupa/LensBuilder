"""Branded emails. The designs live in Frappe Email Templates on the site, so they can be edited there."""

import frappe
from frappe.utils import escape_html

REPORT = "Lens Builder - Monthly Report"
GROUP = "Lens Builder - Landlord Group Report"
ALERT = "Lens Builder - Sync Failed Alert"


def render(template: str, context: dict, fallback_subject: str, fallback_html: str) -> tuple[str, str]:
	"""Subject and HTML from the Email Template, or the plain fallback if it is missing or broken."""
	if not frappe.db.exists("Email Template", template):
		return fallback_subject, fallback_html
	try:
		t = frappe.get_doc("Email Template", template)
		html = t.response_html if t.use_html else t.response
		# Templates are Email Template records, editable only by admins (as in Frappe's own composer).
		# What users type is passed in context, escaped, and never rendered as a template.
		subject = frappe.render_template(t.subject, context)  # nosemgrep
		return subject, frappe.render_template(html, context)  # nosemgrep
	except Exception:
		frappe.log_error(f"Lens Builder could not use the email template {template}")
		return fallback_subject, fallback_html


def message_html(message: str) -> str:
	"""The text typed in the send dialog, safe to put in the template."""
	return escape_html(message or "").replace("\n", "<br>")
