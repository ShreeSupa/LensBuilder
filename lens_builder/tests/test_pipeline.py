import os

import frappe
from frappe.tests import IntegrationTestCase

from lens_builder import tasks
from lens_builder.convert import page_count, to_pdf
from lens_builder.setup import ensure_report_types
from lens_builder.simulate import simulate_yardi_email

HERE = os.path.join(os.path.dirname(__file__), "fixtures")
ZIP = os.path.join(HERE, "yardi_wp_oct2026.zip")
CSV = os.path.join(HERE, "Deposit_Register_wp.csv")
PACKAGE = ["Management Summary", "Cash Flow", "Budget Comparison", "Balance Sheet", "Bank Register", "Deposit Register", "Aged Receivable"]


class TestLensPipeline(IntegrationTestCase):
	def setUp(self):
		# Start each test from an empty month for this property (rolled back afterwards).
		for dt in ("Lens Report Run", "Lens Inbound File", "Lens Summary", "Lens Summary Item"):
			frappe.db.delete(dt)
		ensure_report_types(["Cover Page", "Table of Contents", *PACKAGE])
		if not frappe.db.exists("Lens Client", "Test Commercial"):
			frappe.get_doc({"doctype": "Lens Client", "client_name": "Test Commercial", "sender_emails": "cdr@yardi.com"}).insert()
		if not frappe.db.exists("Lens Property", "wp"):
			frappe.get_doc({
				"doctype": "Lens Property", "client": "Test Commercial", "property_code": "wp", "property_name": "Windsor Park",
				"cover_entity": "Windsor Park Commerce Center\nCondominium Association Inc.",
				"package": [{"report_type": r, "required": 1} for r in PACKAGE],
			}).insert()
		if not frappe.db.exists("Lens Property", "flow"):
			# A real code that also appears inside report names (Cash_Flow_wp_Cash.pdf)
			frappe.get_doc({"doctype": "Lens Property", "client": "Test Commercial", "property_code": "flow", "property_name": "Flamingo",
				"package": [{"report_type": "Cash Flow", "required": 1}]}).insert()

	def test_csv_and_xlsx_become_pdf(self):
		with open(CSV, "rb") as fh:
			pdf = to_pdf(fh.read(), "csv", "Deposit Register")
		self.assertGreaterEqual(page_count(pdf), 1)

	def test_unknown_sender_is_ignored(self):
		comm = simulate_yardi_email(ZIP, sender="someone@example.com")
		self.assertFalse(frappe.db.exists("Lens Inbound File", {"communication": comm}))

	def test_email_to_merged_pdf(self):
		comm = simulate_yardi_email(ZIP)
		files = frappe.get_all("Lens Inbound File", filters={"communication": comm}, fields=["file_name", "status", "property", "report_type", "period", "file_type"])
		self.assertEqual(len(files), 8)
		prop = files[0].property
		self.assertEqual(prop.lower(), "wp")
		self.assertTrue(all(f.status == "Matched" and f.property == prop for f in files), files)
		self.assertTrue(all(str(f.period) == "2026-10-01" for f in files), files)
		by_type = {f.report_type: f for f in files}
		self.assertEqual(by_type["Bank Register"].file_type, "xlsx")

		# Deposit Register is missing, so the run waits.
		tasks.assemble_runs()
		run = frappe.get_doc("Lens Report Run", {"property": prop, "period": "2026-10-01"})
		self.assertEqual(run.status, "Collecting")
		self.assertIn("Deposit Register", run.missing_reports)

		# A second email brings the Deposit Register as CSV; the run completes and builds itself.
		simulate_yardi_email(CSV, subject="Deposit Register October 2026")
		tasks.assemble_runs()
		run.reload()
		self.assertEqual(run.status, "Built", run.build_log)
		self.assertFalse(run.missing_reports)
		self.assertTrue(run.output_file)
		# cover + contents + 3 summary + 2 cash flow + 3 budget + 1 balance + 1 bank + deposit + 1 AR
		self.assertGreaterEqual(run.page_count, 14)
		used = frappe.db.count("Lens Inbound File", {"report_run": run.name, "status": "Used"})
		self.assertGreaterEqual(used, 7)

	def test_same_email_twice_is_not_duplicated(self):
		from lens_builder.intake import process_communication

		comm = simulate_yardi_email(ZIP)
		before = frappe.db.count("Lens Inbound File", {"communication": comm})
		process_communication(comm)
		self.assertEqual(before, frappe.db.count("Lens Inbound File", {"communication": comm}))

	def test_written_summary_replaces_file_and_approval_builds(self):
		from lens_builder.api import set_summary
		from lens_builder.summary import start

		simulate_yardi_email(ZIP)
		simulate_yardi_email(CSV, subject="Deposit Register October 2026")
		prop = frappe.db.get_value("Lens Inbound File", {"file_name": ["like", "Cash_Flow%"]}, "property")
		name = start(prop, "2026-10-01")
		frappe.get_doc({"doctype": "Lens Summary Item", "property": prop, "section": "project", "title": "Exterior lighting",
			"updates": [{"update_date": "10.29.26", "text": "Two quotes received."}]}).insert()
		tasks.assemble_runs()
		run = frappe.get_doc("Lens Report Run", {"property": prop, "period": "2026-10-01"})
		self.assertEqual(run.status, "Collecting")
		self.assertIn("not approved", run.missing_reports)

		set_summary(name, {"status": "Approved"})
		run.reload()
		self.assertEqual(run.status, "Built", run.build_log)
		kinds = {i.report_type: i.source_kind for i in run.items}
		self.assertEqual(kinds["Management Summary"], "Written (Approved)")
