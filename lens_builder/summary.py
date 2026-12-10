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
