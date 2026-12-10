import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_first_day, getdate


class LensSummary(Document):
	def validate(self):
		self.period = get_first_day(getdate(self.period))
		if not self.report_title:
			self.report_title = frappe.db.get_value("Lens Property", self.property, "property_name")
		before = self.get_doc_before_save()
		if before and before.status != "Draft" and self.status != "Draft" and self.has_value_changed("occupancy"):
			frappe.throw(_("Send the summary back to Draft before editing it."))
