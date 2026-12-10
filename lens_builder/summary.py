"""Management summaries written in Lens Builder, and their PDF."""

import io

import frappe
from frappe.utils import getdate
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DEFAULT_SECTIONS = [
	("member", "Member specific items", 0),
	("violation", "Violations", 1),
	("legal", "Legal", 1),
	("project", "Projects", 1),
]

BODY = ParagraphStyle("b", fontName="Helvetica", fontSize=10.5, leading=13.5)
HEAD = ParagraphStyle("h", parent=BODY, spaceBefore=10, spaceAfter=4)
TITLE = ParagraphStyle("t", fontName="Helvetica", fontSize=13, leading=17, alignment=1)


def sections(client) -> list[dict]:
	rows = [{"key": r.key, "label": r.label, "grouped": r.grouped} for r in client.summary_sections]
	return rows or [{"key": k, "label": l, "grouped": g} for k, l, g in DEFAULT_SECTIONS]


def items_for(prop: str, period) -> list:
	"""Open items, plus items closed in this period."""
	period = getdate(period)
	names = frappe.get_all(
		"Lens Summary Item",
		filters={"property": prop},
		or_filters=[["state", "=", "Open"], ["closed_period", "=", period]],
		order_by="creation asc",
		pluck="name",
	)
	return [frappe.get_doc("Lens Summary Item", n) for n in names]


def start(prop: str, period) -> str:
	"""Create the month's summary, carrying title, address and occupancy from the last one."""
	period = getdate(period).replace(day=1)
	name = frappe.db.get_value("Lens Summary", {"property": prop, "period": period})
	if name:
		return name
	last = frappe.get_all("Lens Summary", filters={"property": prop, "period": ["<", period]}, fields=["report_title", "address", "occupancy"], order_by="period desc", limit=1)
	p = frappe.get_doc("Lens Property", prop)
	base = last[0] if last else {}
	doc = frappe.get_doc({
		"doctype": "Lens Summary", "property": prop, "period": period, "status": "Draft",
		"report_title": base.get("report_title") or p.legal_name or p.property_name,
		"address": base.get("address") or p.address, "occupancy": base.get("occupancy"),
	}).insert()
	return doc.name


def _esc(s):
	return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")


def summary_pdf(summary_name: str) -> bytes:
	"""The summary laid out like the management summary owners receive today."""
	from lens_builder.merge import _letterhead

	s = frappe.get_doc("Lens Summary", summary_name)
	prop = frappe.get_doc("Lens Property", s.property)
	client = frappe.get_doc("Lens Client", prop.client)
	label = getdate(s.period).strftime("%B %Y")
	items = items_for(s.property, s.period)
	buf = io.BytesIO()
	top = {"h": 70}

	def header(c, d):
		c.saveState()
		top["h"] = _letterhead(c, client)
		c.restoreState()

	doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=72, rightMargin=72, topMargin=150, bottomMargin=60, title=f"{prop.property_code} {client.summary_title} {label}")
	st = []
	for t in (s.report_title or prop.property_name, client.summary_title or "Management Summary", label):
		st.append(Paragraph(f"<u>{_esc(t)}</u>", TITLE))
	st.append(Spacer(1, 16))
	st.append(Paragraph("<u>PROPERTY DESCRIPTION:</u>", HEAD))
	if s.address:
		st.append(Paragraph(_esc(s.address), BODY))
	if s.occupancy:
		st.append(Paragraph("Occupancy: " + _esc(s.occupancy), BODY))

	def block(it, indent):
		out = [Paragraph(f"o&nbsp;&nbsp;{_esc(it.title)}", ParagraphStyle("i", parent=BODY, leftIndent=indent))]
		if it.description:
			out.append(Paragraph(_esc(it.description), ParagraphStyle("d", parent=BODY, leftIndent=indent + 14)))
		for u in it.updates:
			text = (f"{_esc(u.update_date)} – " if u.update_date else "") + _esc(u.text)
			out.append(Paragraph(text, ParagraphStyle("u", parent=BODY, leftIndent=indent + 30, bulletIndent=indent + 18, bulletFontName="ZapfDingbats", bulletFontSize=5), bulletText="n"))
		return out

	secs = sections(client)
	for sec in [x for x in secs if not x["grouped"]]:
		st.append(Paragraph(f"<u>{_esc(sec['label'].upper())}:</u>", HEAD))
		mine = [i for i in items if i.section == sec["key"]]
		for it in mine:
			st += block(it, 36)
		if not mine:
			st.append(Paragraph("NA", ParagraphStyle("na", parent=BODY, leftIndent=36)))
	grouped = [x for x in secs if x["grouped"]]
	if grouped:
		st.append(Paragraph(f"<u>{_esc((client.group_heading or 'Center items').upper())}:</u>", HEAD))
		for sec in grouped:
			mine = [i for i in items if i.section == sec["key"]]
			st.append(Paragraph(f"•&nbsp;&nbsp;{_esc(sec['label'])}:{'' if mine else ' NA'}", ParagraphStyle("g", parent=BODY, leftIndent=18)))
			for it in mine:
				st += block(it, 40)
	if prop.policies:
		st.append(Paragraph(f"<u>{_esc((client.policies_label or 'Insurance').upper())}:</u>", HEAD))
		for p in prop.policies:
			bits = [p.coverage, p.carrier, ("Expires " + getdate(p.expires).strftime("%-m/%-d/%y")) if p.expires else ""]
			st.append(Paragraph("•&nbsp;&nbsp;" + _esc(", ".join(b for b in bits if b)) + (f" – {_esc(p.note)}." if p.note else "."), ParagraphStyle("p", parent=BODY, leftIndent=18)))
	if prop.occupants:
		st.append(Paragraph(f"<u>{_esc((client.occupants_label or 'Occupant insurance').upper())}:</u>", HEAD))
		data = [[(client.unit_label or "Unit").upper(), (client.tenant_label or "Tenant").upper(), "Status"]] + [[o.unit or "", o.tenant or "", o.status or ""] for o in prop.occupants]
		t = Table(data, colWidths=[70, 210, 188], repeatRows=1)
		t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9.5), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9.5),
			("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ebebeb")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
		st.append(t)
	doc.build(st, onFirstPage=header, onLaterPages=header)
	return buf.getvalue()


# --- Document mode: the summary edited as one rich-text document in the app ---

def _h(s):
	return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")


def summary_html(summary_name: str) -> str:
	"""The summary as editable HTML, built from what was written in the form."""
	s = frappe.get_doc("Lens Summary", summary_name)
	prop = frappe.get_doc("Lens Property", s.property)
	client = frappe.get_doc("Lens Client", prop.client)
	items = items_for(s.property, s.period)
	label = getdate(s.period).strftime("%B %Y")
	out = [f'<p style="text-align: center"><u>{_h(t)}</u></p>' for t in (s.report_title or prop.property_name, client.summary_title or "Management Summary", label)]
	out.append("<p><u>PROPERTY DESCRIPTION:</u></p>")
	if s.address:
		out.append(f"<p>{_h(s.address)}</p>")
	if s.occupancy:
		out.append(f"<p>Occupancy: {_h(s.occupancy)}</p>")

	def block(it):
		html = f"<li><p>{_h(it.title)}</p>"
		if it.description:
			html += f"<p>{_h(it.description)}</p>"
		if it.updates:
			html += "<ul>" + "".join(f"<li><p>{(_h(u.update_date) + ' – ') if u.update_date else ''}{_h(u.text)}</p></li>" for u in it.updates) + "</ul>"
		return html + "</li>"

	secs = sections(client)
	for sec in [x for x in secs if not x["grouped"]]:
		out.append(f"<p><u>{_h(sec['label'].upper())}:</u></p>")
		mine = [i for i in items if i.section == sec["key"]]
		out.append("<ul>" + "".join(block(i) for i in mine) + "</ul>" if mine else "<p>NA</p>")
	grouped = [x for x in secs if x["grouped"]]
	if grouped:
		out.append(f"<p><u>{_h((client.group_heading or 'Center items').upper())}:</u></p><ul>")
		for sec in grouped:
			mine = [i for i in items if i.section == sec["key"]]
			inner = "<ul>" + "".join(block(i) for i in mine) + "</ul>" if mine else ""
			out.append(f"<li><p>{_h(sec['label'])}:{'' if mine else ' NA'}</p>{inner}</li>")
		out.append("</ul>")
	if prop.policies:
		out.append(f"<p><u>{_h((client.policies_label or 'Insurance').upper())}:</u></p><ul>")
		for p in prop.policies:
			bits = [p.coverage, p.carrier, ("Expires " + getdate(p.expires).strftime("%-m/%-d/%y")) if p.expires else ""]
			out.append(f"<li><p>{_h(', '.join(b for b in bits if b))}{(' – ' + _h(p.note)) if p.note else ''}.</p></li>")
		out.append("</ul>")
	if prop.occupants:
		out.append(f"<p><u>{_h((client.occupants_label or 'Occupant insurance').upper())}:</u></p>")
		head = "".join(f"<th><p>{_h(x)}</p></th>" for x in ((client.unit_label or "Unit").upper(), (client.tenant_label or "Tenant").upper(), "Status"))
		rows = "".join(f"<tr><td><p>{_h(o.unit)}</p></td><td><p>{_h(o.tenant)}</p></td><td><p>{_h(o.status)}</p></td></tr>" for o in prop.occupants)
		out.append(f"<table><tbody><tr>{head}</tr>{rows}</tbody></table>")
	return "\n".join(out)


DOC_CSS = """
body { font-family: Helvetica, Arial, sans-serif; font-size: 10.5pt; line-height: 1.3; color: #000; }
p { margin: 0 0 3pt; } h1 { font-size: 15pt; } h2 { font-size: 13pt; } h3 { font-size: 11.5pt; }
ul, ol { margin: 0 0 4pt; padding-left: 22pt; } ul ul { list-style: square; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0; page-break-inside: auto; } tr { page-break-inside: avoid; }
th, td { border: 0.5pt solid #888; padding: 2pt 4pt; vertical-align: top; font-size: 9.5pt; text-align: left; }
th { background: #ebebeb; font-weight: bold; } img { max-width: 100%; }
hr { border: 0; page-break-after: always; }
"""


def _letterhead_page(client) -> tuple[bytes, float]:
	"""A blank page with the letterhead, and the letterhead's height in points."""
	from reportlab.pdfgen import canvas

	from lens_builder.merge import _letterhead

	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=letter)
	h = _letterhead(c, client)
	c.save()
	return buf.getvalue(), h


def document_pdf(summary_name: str) -> bytes:
	"""Render the document version with the client's letterhead on every page."""
	from frappe.utils.pdf import get_pdf
	from pypdf import PdfReader, PdfWriter

	s = frappe.get_doc("Lens Summary", summary_name)
	client = frappe.get_doc("Lens Client", frappe.db.get_value("Lens Property", s.property, "client"))
	head_pdf, head_h = _letterhead_page(client)
	top_mm = max(25.4, (head_h + 24) * 25.4 / 72)
	# Frappe reads page margins from .print-format styles; a transparent page lets the letterhead show.
	page = f".print-format {{ margin-top: {top_mm:.1f}mm; margin-bottom: 21mm; margin-left: 25.4mm; margin-right: 25.4mm; }} html, body {{ background: transparent; margin: 0; }} .print-format {{ margin: 0 !important; }}"
	html = f'<html><head><meta charset="utf-8"><style>{page}{DOC_CSS}</style></head><body><div class="print-format">{s.document_html}</div></body></html>'
	body = get_pdf(html, {"page-size": "Letter"})
	out = PdfWriter()
	for page in PdfReader(io.BytesIO(body)).pages:
		# Letterhead underneath, body text on top.
		bg = PdfReader(io.BytesIO(head_pdf)).pages[0]
		bg.merge_page(page)
		out.add_page(bg)
	buf = io.BytesIO()
	out.write(buf)
	return buf.getvalue()


def summary_bytes(summary_name: str) -> bytes:
	"""The summary that goes into the report: uploaded file, then the document, then the form."""
	from lens_builder.merge import _file_bytes

	s = frappe.db.get_value("Lens Summary", summary_name, ["edited_file", "document_html"], as_dict=True)
	if s.edited_file:
		return _file_bytes(s.edited_file)
	if (s.document_html or "").strip():
		return document_pdf(summary_name)
	return summary_pdf(summary_name)
