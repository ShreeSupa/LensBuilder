import io

import frappe
from frappe.tests import IntegrationTestCase
from pypdf import PdfReader

from lens_builder import api
from lens_builder.simulate import simulate_yardi_email
from lens_builder.tests import test_pipeline as base


class TestReportGroups(IntegrationTestCase):
	def setUp(self):
		base.TestLensPipeline.setUp(self)

	def test_combined_report_has_one_cover_and_contents_grouped_by_property(self):
		simulate_yardi_email(base.ZIP)
		client = frappe.db.get_value("Lens Property", "WP", "client")
		other = frappe.get_all("Lens Property", filters={"client": client, "name": ["!=", "WP"]}, pluck="name", limit=1)[0]
		name = api.save_group({"group_name": "Test Landlord", "client": client, "submitted_to": "Pat Owner",
			"properties": [{"property": "WP", "for_label": "Windsor Entity LLC"}, {"property": other, "for_label": "Second Entity LLC"}]})
		rep = api.build_group(name, "2026-10-01")
		self.assertEqual(rep.status, "Built")
		pdf = frappe.get_doc("File", {"file_url": rep.output_file}).get_content()
		reader = PdfReader(io.BytesIO(pdf))
		cover = reader.pages[0].extract_text()
		self.assertIn("Pat Owner", cover)
		self.assertIn("Windsor Entity LLC", cover)
		self.assertIn("Second Entity LLC", cover)
		toc = reader.pages[1].extract_text()
		self.assertIn("Table of Contents", toc)
		self.assertLess(toc.index("Windsor Entity LLC"), toc.index("Second Entity LLC"))
		self.assertEqual(rep.page_count, len(reader.pages))
		groups = api.groups(client, "2026-10-01")
		self.assertEqual(groups[0]["report"]["status"], "Built")
