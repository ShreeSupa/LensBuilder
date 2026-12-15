import json
import os

import frappe
from frappe.tests import IntegrationTestCase

from lens_builder import email_templates as et

HERE = os.path.dirname(__file__)


class TestEmailTemplates(IntegrationTestCase):
	def setUp(self):
		for t in json.load(open(os.path.join(HERE, "email_templates.json"))):
			if not frappe.db.exists("Email Template", t["name"]):
				frappe.get_doc({"doctype": "Email Template", "name": t["name"], "subject": t["subject"], "use_html": 1, "response_html": t["html"]}).insert()

	def test_report_template_fills_in_and_escapes_message(self):
		subject, html = et.render(et.REPORT, {
			"title": "Management Report", "period_label": "November 2026", "property_name": "491 SW",
			"message": et.message_html("Hello <b>\nthere"), "file_name": "a.pdf", "pages": 15, "sections": ["Cash Flow", "Rent Roll"],
		}, "fallback", "fallback")
		self.assertEqual(subject, "491 SW – Management Report – November 2026")
		self.assertIn("Cash Flow · Rent Roll", html)
		self.assertIn("Hello &lt;b&gt;<br>there", html)

	def test_group_and_alert_templates(self):
		_, g = et.render(et.GROUP, {"title": "Management Report", "period_label": "Nov", "group_name": "G", "message": "", "file_name": "f", "pages": 7,
			"properties": [{"name": "A", "pages": 3}, {"name": "B", "pages": 4}]}, "x", "x")
		self.assertIn("B</td>", g)
		_, a = et.render(et.ALERT, {"run": "LSR-1", "when": "", "found": 2, "filed": 1, "problems": [{"file": "x.pdf", "problem": "Damaged"}], "import_log_url": "/lens/settings"}, "x", "x")
		self.assertIn("x.pdf", a)

	def test_missing_template_uses_plain_text(self):
		self.assertEqual(et.render("No such template", {}, "s", "plain"), ("s", "plain"))
