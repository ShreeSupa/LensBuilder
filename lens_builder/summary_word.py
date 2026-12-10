"""The management summary as a Word document, for editing outside Lens Builder."""

import io

import frappe
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from frappe.utils import getdate

from lens_builder.summary import items_for, sections


def _p(doc, text="", bold=False, underline=False, align=None, indent=0, size=10.5, color=None):
	para = doc.add_paragraph()
	para.paragraph_format.space_after = Pt(3)
	if indent:
		para.paragraph_format.left_indent = Inches(indent)
	if align:
		para.alignment = align
	run = para.add_run(text)
	run.bold, run.underline, run.font.size = bold, underline, Pt(size)
	if color:
		run.font.color.rgb = RGBColor.from_string(color)
	return para


def summary_docx(summary_name: str) -> bytes:
	from lens_builder.merge import _file_bytes

	s = frappe.get_doc("Lens Summary", summary_name)
	prop = frappe.get_doc("Lens Property", s.property)
	client = frappe.get_doc("Lens Client", prop.client)
	label = getdate(s.period).strftime("%B %Y")
	doc = Document()
	sec = doc.sections[0]
	sec.left_margin = sec.right_margin = Inches(1)
	style = doc.styles["Normal"]
	style.font.name, style.font.size = "Calibri", Pt(10.5)

	if client.letterhead:
		try:
			sec.header_distance = Inches(0)
			sec.top_margin = Inches(2)
			hp = sec.header.paragraphs[0]
			hp.paragraph_format.left_indent = Inches(-1)
			hp.add_run().add_picture(io.BytesIO(_file_bytes(client.letterhead)), width=Inches(8.5))
		except Exception:
			sec.header.paragraphs[0].add_run(client.client_name).bold = True
	else:
		sec.header.paragraphs[0].add_run(client.client_name).bold = True

	for t in (s.report_title or prop.property_name, client.summary_title or "Management Summary", label):
		_p(doc, t, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, size=13)
	_p(doc)
	_p(doc, "PROPERTY DESCRIPTION:", underline=True)
	if s.address:
		_p(doc, s.address)
	if s.occupancy:
		_p(doc, "Occupancy: " + s.occupancy)

	items = items_for(s.property, s.period)

	def block(it, indent):
		_p(doc, "o  " + it.title, indent=indent)
		if it.description:
			_p(doc, it.description, indent=indent + 0.25)
		for u in it.updates:
			_p(doc, "▪  " + ((u.update_date + " – ") if u.update_date else "") + (u.text or ""), indent=indent + 0.4)

	secs = sections(client)
	for x in [x for x in secs if not x["grouped"]]:
		_p(doc, x["label"].upper() + ":", underline=True)
		mine = [i for i in items if i.section == x["key"]]
		for it in mine:
			block(it, 0.5)
		if not mine:
			_p(doc, "NA", indent=0.5)
	grouped = [x for x in secs if x["grouped"]]
	if grouped:
		_p(doc, (client.group_heading or "Center items").upper() + ":", underline=True)
		for x in grouped:
			mine = [i for i in items if i.section == x["key"]]
			_p(doc, "•  " + x["label"] + (":" if mine else ": NA"), indent=0.25)
			for it in mine:
				block(it, 0.55)
	if prop.policies:
		_p(doc, (client.policies_label or "Insurance").upper() + ":", underline=True)
		for p in prop.policies:
			bits = [p.coverage, p.carrier, ("Expires " + getdate(p.expires).strftime("%-m/%-d/%y")) if p.expires else ""]
			_p(doc, "•  " + ", ".join(b for b in bits if b) + (f" – {p.note}." if p.note else "."), indent=0.25)
	if prop.occupants:
		_p(doc, (client.occupants_label or "Occupant insurance").upper() + ":", underline=True)
		t = doc.add_table(rows=1, cols=3)
		t.style = "Table Grid"
		for cell, h in zip(t.rows[0].cells, [(client.unit_label or "Unit").upper(), (client.tenant_label or "Tenant").upper(), "Status"]):
			cell.text = h
			cell.paragraphs[0].runs[0].bold = True
		for o in prop.occupants:
			row = t.add_row().cells
			row[0].text, row[1].text, row[2].text = o.unit or "", o.tenant or "", o.status or ""
	out = io.BytesIO()
	doc.save(out)
	return out.getvalue()
