import frappe
from frappe.tests import IntegrationTestCase

from lens_builder import api, tasks
from lens_builder.simulate import simulate_yardi_email
from lens_builder.tests import test_pipeline as base

CSV, ZIP = base.CSV, base.ZIP


class TestManualSections(IntegrationTestCase):
	def setUp(self):
		base.TestLensPipeline.setUp(self)

	def _run(self):
		return frappe.get_doc("Lens Report Run", {"property": "wp", "period": "2026-10-01"})

	def test_skip_remove_and_load_by_hand(self):
		simulate_yardi_email(ZIP)
		simulate_yardi_email(CSV, subject="Deposit Register October 2026")
		tasks.assemble_runs()
		run = self._run()
		run.build()
		full = run.page_count

		api.section_action("wp", "2026-10-01", "Bank Register", "skip")
		run = self._run()
		self.assertIn("Bank Register", run.skipped())
		self.assertNotIn("Bank Register", [i.report_type for i in run.items])
		run.build()
		self.assertLess(run.page_count, full)

		api.section_action("wp", "2026-10-01", "Bank Register", "include")
		api.section_action("wp", "2026-10-01", "Cash Flow", "remove")
		run = self._run()
		self.assertNotIn("Cash Flow", [i.report_type for i in run.items if i.inbound_file])
		self.assertIn("Cash Flow", run.missing_reports)

		with open(CSV, "rb") as f:
			upload = frappe.get_doc({"doctype": "File", "file_name": "Cash_Flow_by_hand.csv", "content": f.read(), "is_private": 1}).insert()
		api.replace_section("wp", "2026-10-01", "Cash Flow", upload.name)
		run = self._run()
		self.assertNotIn("Cash Flow", run.missing_reports or "")

	def test_several_bank_registers_are_all_kept_and_need_confirming(self):
		import os
		import tempfile
		import zipfile

		folder = tempfile.mkdtemp()
		bundle = os.path.join(folder, "Scheduler_Reports.zip")
		with zipfile.ZipFile(bundle, "w") as z:
			for n in ("Bank_Register_wp.csv", "Bank_Register_wp_2.csv"):
				z.writestr(n, "Bank Register,\nDate Range :10/01/2026 - 10/31/2026,\nDate,Amount\n10/02/2026,5\n")
		simulate_yardi_email(bundle)
		tasks.assemble_runs()
		run = self._run()
		banks = [i.inbound_file for i in run.items if i.report_type == "Bank Register"]
		self.assertEqual(len(banks), 2)
		self.assertEqual(run.unconfirmed(), ["Bank Register"])

		api.confirm_section("wp", "2026-10-01", "Bank Register")
		self.assertEqual(self._run().unconfirmed(), [])

		with open(base.CSV, "rb") as f:
			upload = frappe.get_doc({"doctype": "File", "file_name": "Bank_Register_extra.csv", "content": f.read(), "is_private": 1}).insert()
		api.replace_section("wp", "2026-10-01", "Bank Register", upload.name, mode="add")
		run = self._run()
		self.assertEqual(len([i for i in run.items if i.report_type == "Bank Register"]), 3)
		self.assertEqual(run.unconfirmed(), ["Bank Register"])  # the set changed, so check again

		api.remove_file(banks[1])
		self.assertEqual(len([i for i in self._run().items if i.report_type == "Bank Register"]), 2)
