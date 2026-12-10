import frappe
from frappe.model.document import Document
from frappe.utils import get_first_day, getdate


class LensInboundFile(Document):
	def validate(self):
		if self.period:
			self.period = get_first_day(getdate(self.period))
		if self.property and self.report_type and self.status in ("New", "Unmatched"):
			self.status = "Matched"
			self.client = frappe.db.get_value("Lens Property", self.property, "client")

	@frappe.whitelist(methods=["POST"])
	def reprocess(self):
		"""Convert and classify again, e.g. after adding a property or keywords."""
		from lens_builder.intake import file_and_classify

		self.check_permission("write")
		name = frappe.db.get_value("File", {"file_url": self.source_file}, "name")
		content = frappe.get_doc("File", name).get_content()
		file_and_classify(self, content.encode() if isinstance(content, str) else content)
