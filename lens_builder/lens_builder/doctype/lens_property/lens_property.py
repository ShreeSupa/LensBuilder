import frappe
from frappe import _
from frappe.model.document import Document


class LensProperty(Document):
	def validate(self):
		self.property_code = (self.property_code or "").strip()
		seen = set()
		for row in self.package:
			if row.report_type in seen:
				frappe.throw(_("{0} is in the package twice.").format(row.report_type))
			seen.add(row.report_type)
