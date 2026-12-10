"""Assemble one property's monthly report: cover, contents, the package files in order, page numbers."""

import io

import frappe
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

W, H = letter


def _hex(c: str | None):
	try:
		return colors.HexColor(c or "#a07c3a")
	except Exception:
		return colors.HexColor("#a07c3a")


def _file_bytes(file_url: str) -> bytes:
	name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	content = frappe.get_doc("File", name).get_content()
	return content.encode() if isinstance(content, str) else content


def _letterhead(c, client) -> float:
	"""Draw the client's letterhead at the top; returns its height."""
	if client.letterhead:
		try:
			img = ImageReader(io.BytesIO(_file_bytes(client.letterhead)))
			iw, ih = img.getSize()
			h = W * ih / iw
			c.drawImage(img, 0, H - h, W, h)
			return h
		except Exception:
			pass
	c.setFont("Helvetica-Bold", 15)
	c.drawCentredString(W / 2, H - 48, client.client_name)
	c.setStrokeColor(_hex(client.accent_color))
	c.setLineWidth(1.2)
	c.line(72, H - 60, W - 72, H - 60)
	return 70


def cover_pdf(client, prop, period_label: str) -> bytes:
	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=letter)
	_letterhead(c, client)
	acc = _hex(client.accent_color)
	c.setStrokeColor(acc)
	c.setLineWidth(0.9)
	c.line(72, H - 205, W - 72, H - 205)
	c.line(72, H - 316, W - 72, H - 316)
	c.setFillColor(colors.black)
	c.setFont("Helvetica-Bold", 23)
	c.drawCentredString(W / 2, H - 268, client.cover_title or "Management Report")
	c.setFont("Helvetica", 15)
	c.drawCentredString(W / 2, H - 428, period_label)
	c.setFont("Helvetica-Oblique", 10.5)
	c.drawCentredString(W / 2, H - 512, client.submit_label or "Submitted to:")
	c.setFont("Times-Bold", 16.5)
	c.setFillColor(acc)
	for i, line in enumerate((prop.cover_entity or prop.legal_name or prop.property_name).splitlines()[:4]):
		c.drawCentredString(W / 2, H - 538 - i * 19, line.strip())
	footer = [l for l in (client.cover_footer or "").splitlines() if l.strip()]
	if footer:
		c.setStrokeColor(colors.grey)
		c.setLineWidth(0.5)
		c.line(72, H - 660, W - 72, H - 660)
		c.setFillColor(colors.black)
		c.setFont("Helvetica", 8.5)
		for i, line in enumerate(footer[:4]):
			c.drawCentredString(W / 2, H - 697 - i * 18, line.strip())
	c.showPage()
	c.save()
	return buf.getvalue()


def toc_pdf(client, entries: list[tuple[str, int]]) -> bytes:
	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=letter)
	acc = _hex(client.accent_color)
	c.setFont("Helvetica-Bold", 17)
	c.drawCentredString(W / 2, H - 100, "Table of Contents")
	c.setStrokeColor(acc)
	c.setLineWidth(0.9)
	c.line(72, H - 140, W - 72, H - 140)
	for i, (name, page) in enumerate(entries):
		y = H - 182 - i * 21
		c.setFillColor(acc)
		c.setFont("Helvetica-Bold", 10.5)
		c.drawString(84, y, f"{i + 1}.")
		c.setFillColor(colors.black)
		c.setFont("Helvetica", 10.5)
		c.drawString(102, y, name)
		x0 = 108 + c.stringWidth(name, "Helvetica", 10.5)
		x1 = W - 76 - c.stringWidth(str(page), "Helvetica", 10.5)
		c.setFillColor(colors.grey)
		x = x0
		while x < x1:
			c.drawString(x, y, ".")
			x += 4.5
		c.setFillColor(colors.black)
		c.drawRightString(W - 72, y, str(page))
	c.showPage()
	c.save()
	return buf.getvalue()


def placeholder_pdf(title: str, period_label: str, prop) -> bytes:
	"""A page standing in for a report that has not arrived yet."""
	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=letter)
	c.setFont("Helvetica-Bold", 20)
	c.drawCentredString(W / 2, H / 2 + 40, title)
	c.setFont("Helvetica", 12)
	c.setFillColor(colors.grey)
	c.drawCentredString(W / 2, H / 2 + 12, f"{prop.property_name} · {period_label}")
	c.setFillColor(colors.HexColor("#c2600f"))
	c.drawCentredString(W / 2, H / 2 - 16, "Not received yet — this page is replaced when the report arrives.")
	c.setStrokeColor(colors.HexColor("#e0e0e0"))
	c.rect(72, H / 2 - 50, W - 144, 130)
	c.showPage()
	c.save()
	return buf.getvalue()


def _stamp(writer: PdfWriter, text_for, skip_first: int):
	"""Add a small footer to every page after the first `skip_first`, upright on rotated pages too."""
	for i, page in enumerate(writer.pages):
		if i < skip_first:
			continue
		if page.get("/Rotate"):
			page.transfer_rotation_to_content()
		w, h = float(page.mediabox.width), float(page.mediabox.height)
		buf = io.BytesIO()
		c = canvas.Canvas(buf, pagesize=(w, h))
		c.setFont("Helvetica", 7)
		c.setFillGray(0.45)
		c.drawCentredString(w / 2, 12, text_for(i + 1))
		c.save()
		page.merge_page(PdfReader(io.BytesIO(buf.getvalue())).pages[0])


def assemble(run) -> tuple[bytes, int, list[str]]:
	"""Build the merged PDF for a Lens Report Run. Returns (pdf, pages, notes)."""
	prop = frappe.get_doc("Lens Property", run.property)
	client = frappe.get_doc("Lens Client", prop.client)
	period = frappe.utils.getdate(run.period)
	label = period.strftime("%B %Y")
	notes = []

	sections = []  # (title, pdf bytes)
	have, manual = {}, set()
	skipped = set(run.skipped())
	for item in run.items:
		if (item.source_kind or "").startswith(("Written", "Edited")):
			from lens_builder.summary import summary_bytes

			s = frappe.db.get_value("Lens Summary", {"property": run.property, "period": run.period})
			if s:
				have[item.report_type] = summary_bytes(s)
			continue
		if not item.inbound_file:
			continue
		f = frappe.db.get_value("Lens Inbound File", item.inbound_file, ["pdf_file", "status", "period_source"], as_dict=True)
		if not f or not f.pdf_file:
			notes.append(f"{item.report_type}: no PDF available")
			continue
		have[item.report_type] = _file_bytes(f.pdf_file)
		if f.period_source == "Chosen by user":
			manual.add(item.report_type)
	# Cover and contents (if received) first, then the package in order.
	# A report that has not arrived gets a placeholder page, so a preview shows the full report.
	order = ["Cover Page", "Table of Contents"] + [r["report_type"] for r in run.package()] + ["Additional Pages"]
	for title in order:
		if title in skipped:
			continue
		if title in have:
			sections.append((title, have[title]))
		elif title not in ("Cover Page", "Table of Contents", "Additional Pages"):
			sections.append((title, placeholder_pdf(title, label, prop)))
			notes.append(f"{title}: not received yet, placeholder page added")

	# A cover or contents page the user loaded by hand replaces the generated one.
	make_cover = client.generate_cover and "Cover Page" not in manual and "Cover Page" not in skipped
	make_toc = client.generate_toc and "Table of Contents" not in manual and "Table of Contents" not in skipped
	drop = set()
	if client.generate_cover and "Cover Page" not in manual:
		drop.add("Cover Page")
	if client.generate_toc and "Table of Contents" not in manual:
		drop.add("Table of Contents")
	sections = [s for s in sections if s[0] not in drop]
	writer = PdfWriter()
	first_pages = 0
	if make_cover:
		writer.append(PdfReader(io.BytesIO(cover_pdf(client, prop, label))))
		first_pages = 1
	if make_toc:
		page = first_pages + 2
		entries = []
		for title, pdf in sections:
			entries.append((title, page))
			page += len(PdfReader(io.BytesIO(pdf)).pages)
		writer.append(PdfReader(io.BytesIO(toc_pdf(client, entries))))
	for _, pdf in sections:
		writer.append(PdfReader(io.BytesIO(pdf)))
	total = len(writer.pages)
	if client.number_pages:
		fmt = client.page_footer or "Page {n} of {total}"
		_stamp(writer, lambda n: fmt.format(code=prop.property_code, name=prop.property_name, report=client.report_name, period=label, n=n, total=total), first_pages)
	writer.add_metadata({"/Title": f"{prop.property_code} {client.report_name} {label}", "/Author": client.client_name, "/Creator": "Lens Builder"})
	out = io.BytesIO()
	writer.write(out)
	return out.getvalue(), total, notes
