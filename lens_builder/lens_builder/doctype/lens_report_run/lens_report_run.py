import re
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

	def unconfirmed(self) -> list[str]:
		"""Sections holding several files that nobody has confirmed for this set of files yet."""
		files = {}
		for i in self.items:
			if i.inbound_file:
				files.setdefault(i.report_type, []).append(i.inbound_file)
		done = set((self.confirmed_sections or "").splitlines())
		return [t for t, names in files.items() if len(names) > 1 and section_key(t, names) not in done]

	def skipped(self) -> list[str]:
		return [x.strip() for x in (self.skipped_sections or "").split("\n") if x.strip()]

	def refresh_items(self) -> bool:
		"""Match the newest received file to each report in the package. Returns True if anything changed."""
		files = frappe.get_all(
			"Lens Inbound File",
			filters={"property": self.property, "period": self.period, "status": ["in", ["Matched", "Used"]]},
			fields=["name", "report_type", "file_type", "pages", "period_source", "file_name", "received_on", "creation"],
			order_by="received_on desc, creation desc",
		)
		skipped = set(self.skipped())
		client = frappe.db.get_value("Lens Client", frappe.db.get_value("Lens Property", self.property, "client"), ["generate_cover", "generate_toc"], as_dict=True) or {}
		generated = {t for t, on in (("Cover Page", client.get("generate_cover")), ("Table of Contents", client.get("generate_toc"))) if on}
		# When Lens Builder makes the cover or contents, only a file the user loaded by hand replaces it.
		files = [f for f in files if f.report_type not in generated or f.period_source == "Chosen by user"]
		# A section can hold several files (e.g. one Bank Register per bank account): keep them all,
		# Yardi's in file-name order (Bank_Register, Bank_Register_2, ...), then files added by hand.
		by_type = {}
		for f in files:
			by_type.setdefault(f.report_type, []).append(f)
		for t, fs in by_type.items():
			fs.sort(key=lambda f: (f.period_source == "Chosen by user", _natural(f.file_name), str(f.creation)))
		newest = {t: fs[0] for t, fs in by_type.items()}
		before = [(i.report_type, i.inbound_file, i.source_kind) for i in self.items]
		self.items = []
		missing = []
		wanted = [{"report_type": "Cover Page", "required": 0}, {"report_type": "Table of Contents", "required": 0}] + self.package()
		wanted.append({"report_type": "Additional Pages", "required": 0})
		summary = frappe.db.get_value("Lens Summary", {"property": self.property, "period": self.period}, ["name", "status", "edited_file", "document_html"], as_dict=True)
		for row in wanted:
			if row["report_type"] in skipped:
				continue
			f = newest.get(row["report_type"])
			manual = f and f.period_source == "Chosen by user"
			if row["report_type"] == "Management Summary" and summary and not manual:
				# A summary written in Lens Builder takes the place of a received file.
				kind = "Edited in Word" if summary.edited_file else "Edited in app" if (summary.document_html or "").strip() else "Written"
				self.append("items", {"report_type": "Management Summary", "source_kind": f"{kind} ({summary.status})"})
				if summary.status != "Approved" and row["required"]:
					missing.append("Management Summary (not approved yet)")
				continue
			if f:
				for g in by_type[row["report_type"]]:
					self.append("items", {"report_type": row["report_type"], "inbound_file": g.name, "source_kind": g.file_type.upper(), "pages": g.pages})
			elif row["required"]:
				missing.append(row["report_type"])
		self.missing_reports = "\n".join(missing)
		if self.status not in ("Built", "Sent"):
			self.status = "Collecting" if missing else "Ready"
		changed = before != [(i.report_type, i.inbound_file, i.source_kind) for i in self.items]
		if changed and self.status == "Built":
			self.status = "Collecting" if missing else "Ready"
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


def section_key(report_type: str, names: list[str]) -> str:
	"""A confirmation line: the section and exactly the files seen when it was confirmed."""
	return f"{report_type}: {', '.join(sorted(names))}"


def _natural(name: str):
	return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name or "")]
