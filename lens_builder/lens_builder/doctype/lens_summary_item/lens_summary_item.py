from frappe.model.document import Document


class LensSummaryItem(Document):
	def validate(self):
		if self.state == "Open":
			self.closed_period = None
