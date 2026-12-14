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

	def test_report_period_markers_decide_the_month_and_repeats_are_set_aside(self):
		import tempfile

		folder = tempfile.mkdtemp()
		files = {
			"Balance_Sheet_wp_Cash.csv": "Balance Sheet,\nPeriod = Nov 2026,\nAccount,Amount\nCash,100\n",
			"Cash_Flow_wp_Cash.csv": "Cash Flow,\nPeriod = Nov 2026,\nAccount,Amount\nRent,50\n",
			"Bank_Register_wp.csv": "Bank Register,\nDate Range :10/01/2026 - 10/31/2026,\nDate,Amount\n10/02/2026,5\n",
			"Management_Financial_Report_wp.csv": "Management Financial Report,\nDecember 2026,\nProperty,wp\n",
		}
		paths = []
		for name, text in files.items():
			path = os.path.join(folder, name)
			with open(path, "w") as f:
				f.write(text)
			paths.append(path)

		first = simulate_yardi_email(paths)
		rows = frappe.get_all("Lens Inbound File", filters={"communication": first}, fields=["file_name", "period", "status", "match_note"])
		self.assertEqual({str(r.period) for r in rows}, {"2026-11-01"})
		bank = next(r for r in rows if r.file_name.startswith("Bank_Register"))
		self.assertIn("File shows October 2026", bank.match_note)

		second = simulate_yardi_email(paths)
		newer = frappe.get_all("Lens Inbound File", filters={"communication": second}, fields=["status"])
		older = frappe.get_all("Lens Inbound File", filters={"communication": first}, fields=["status"])
		self.assertTrue(newer)
		self.assertNotIn("Ignored", {r.status for r in newer})
		self.assertEqual({r.status for r in older}, {"Ignored"})

	def test_a_damaged_pdf_does_not_stop_the_rest_of_the_email(self):
		import tempfile

		folder = tempfile.mkdtemp()
		broken = os.path.join(folder, "Balance_Sheet_wp_Cash.pdf")
		with open(broken, "wb") as f:
			f.write(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog")  # cut off part way
		good = os.path.join(folder, "Cash_Flow_wp_Cash.csv")
		with open(good, "w") as f:
			f.write("Cash Flow,\nPeriod = Nov 2026,\nAccount,Amount\nRent,50\n")
		import zipfile

		bundle = os.path.join(folder, "Scheduler_Reports.zip")
		with zipfile.ZipFile(bundle, "w") as z:
			z.write(broken, "Balance_Sheet_wp_Cash.pdf")
			z.write(good, "Cash_Flow_wp_Cash.csv")
		comm = simulate_yardi_email([bundle])
		rows = {r.file_name: r for r in frappe.get_all("Lens Inbound File", filters={"communication": comm}, fields=["file_name", "status", "match_note"])}
		self.assertEqual(rows["Balance_Sheet_wp_Cash.pdf"].status, "Error")
		self.assertIn("damaged", rows["Balance_Sheet_wp_Cash.pdf"].match_note)
		self.assertNotEqual(rows["Cash_Flow_wp_Cash.csv"].status, "Error")

	def test_secondary_codes_match_too(self):
		from lens_builder import classify

		frappe.db.set_value("Lens Property", "WP", {"property_code": "windsorp", "secondary_codes": "wp\nwp-old"})
		self.assertEqual(classify.detect_property("Balance_Sheet_windsorp_Cash.pdf"), "WP")
		self.assertEqual(classify.detect_property("Balance_Sheet_wp_Cash.pdf"), "WP")
		self.assertEqual(classify.detect_property("Bank_Register_wp-old.pdf"), "WP")

	def test_property_code_can_change_without_renaming(self):
		doc = frappe.get_doc("Lens Property", "WP")
		doc.property_code = "windsorp"
		doc.secondary_codes = "WP"
		doc.save()
		self.assertEqual(frappe.db.get_value("Lens Property", "WP", "property_code"), "windsorp")

	def test_cash_flow_in_a_file_name_is_not_the_flow_property(self):
		from lens_builder import classify

		if not frappe.db.exists("Lens Property", "FLOW"):
			self.skipTest("no FLOW property in the test data")
		self.assertEqual(classify.detect_property("Cash_Flow_wp_Cash.pdf"), "WP")
		self.assertEqual(classify.detect_property("Cash_Flow_flow_Cash.pdf"), "FLOW")
