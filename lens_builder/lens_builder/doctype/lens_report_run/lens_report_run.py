import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_first_day, getdate, now_datetime
from frappe.utils.file_manager import save_file


class LensReportRun(Document):
	def validate(self):
		self.period = get_first_day(getdate(self.period))
		self.client = frappe.db.get_value("Lens Property", self.property, "client")

	def package(self) -> list[dict]:
		return frappe.get_all(
			"Lens Package Item",
			filters={"parent": self.property, "parenttype": "Lens Property"},
			fields=["report_type", "required"],
			order_by="idx asc",
		)

	def refresh_items(self) -> bool:
		"""Match the newest received file to each report in the package. Returns True if anything changed."""
		files = frappe.get_all(
			"Lens Inbound File",
			filters={"property": self.property, "period": self.period, "status": ["in", ["Matched", "Used"]]},
			fields=["name", "report_type", "file_type", "pages"],
			order_by="received_on desc, creation desc",
		)
		newest = {}
		for f in files:
			newest.setdefault(f.report_type, f)
		before = [(i.report_type, i.inbound_file, i.source_kind) for i in self.items]
		self.items = []
		missing = []
		wanted = [{"report_type": "Cover Page", "required": 0}, {"report_type": "Table of Contents", "required": 0}] + self.package()
		wanted.append({"report_type": "Additional Pages", "required": 0})
		summary = frappe.db.get_value("Lens Summary", {"property": self.property, "period": self.period}, ["name", "status", "edited_file", "document_html"], as_dict=True)
		for row in wanted:
			f = newest.get(row["report_type"])
			if row["report_type"] == "Management Summary" and summary:
				# A summary written in Lens Builder takes the place of a received file.
				kind = "Edited in Word" if summary.edited_file else "Edited in app" if (summary.document_html or "").strip() else "Written"
				self.append("items", {"report_type": "Management Summary", "source_kind": f"{kind} ({summary.status})"})
				if summary.status != "Approved" and row["required"]:
					missing.append("Management Summary (not approved yet)")
				continue
			if f:
				self.append("items", {"report_type": row["report_type"], "inbound_file": f.name, "source_kind": f.file_type.upper(), "pages": f.pages})
			elif row["required"]:
				missing.append(row["report_type"])
		self.missing_reports = "\n".join(missing)
		if self.status not in ("Built", "Sent"):
			self.status = "Collecting" if missing else "Ready"
		changed = before != [(i.report_type, i.inbound_file, i.source_kind) for i in self.items]
		if changed and self.status == "Built":
			self.status = "Ready"
		return changed

	@frappe.whitelist(methods=["POST"])
	def build(self):
		"""Merge the files into one PDF and attach it to this run."""
		from lens_builder.merge import assemble

		self.check_permission("write")
		self.refresh_items()
		try:
			pdf, pages, notes = assemble(self)
		except Exception:
			self.status = "Error"
			self.build_log = frappe.get_traceback()
			self.save(ignore_permissions=True)
			raise
		prop = frappe.get_doc("Lens Property", self.property)
		client = frappe.get_doc("Lens Client", prop.client)
		label = getdate(self.period).strftime("%B %Y")
		fname = (client.file_name_format or "{code} {report} - {period}.pdf").format(
			code=prop.property_code, name=prop.property_name, report=client.report_name, period=label
		)
		self.output_file = save_file(fname, pdf, self.doctype, self.name, is_private=1).file_url
		self.page_count = pages
		self.built_on = now_datetime()
		self.status = "Built"
		log = [f"Built {pages} pages from {len([i for i in self.items if i.inbound_file or (i.source_kind or '').startswith(('Written', 'Edited'))])} sections"]
		if self.missing_reports:
			log.append("Missing: " + ", ".join(self.missing_reports.splitlines()))
		self.build_log = "\n".join(log + notes)
		self.save(ignore_permissions=True)
		for i in self.items:
			if i.inbound_file:
				frappe.db.set_value("Lens Inbound File", i.inbound_file, {"status": "Used", "report_run": self.name})
		return self.output_file

	@frappe.whitelist(methods=["POST"])
	def refresh(self):
		self.check_permission("write")
		self.refresh_items()
		self.save()

	@frappe.whitelist(methods=["POST"])
	def mark_sent(self):
		self.check_permission("write")
		if self.status != "Built":
			frappe.throw(_("Build the report before marking it sent."))
		self.status = "Sent"
		self.save()
