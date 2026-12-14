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


def property_sections(run, prop, client, label) -> tuple[list[tuple[str, bytes]], set, set, list[str]]:
	"""One property's sections in report order: (sections, manual, skipped, notes).

	Sections hold every received file, the summary, and a placeholder for each report not yet received.
	"""
	notes, have, manual = [], {}, set()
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
		pdf = _file_bytes(f.pdf_file)
		# Several files in one section (e.g. a Bank Register per account) are joined in order.
		have[item.report_type] = _join(have[item.report_type], pdf) if item.report_type in have else pdf
		if f.period_source == "Chosen by user":
			manual.add(item.report_type)
	sections = []
	order = ["Cover Page", "Table of Contents"] + [r["report_type"] for r in run.package()] + ["Additional Pages"]
	for title in order:
		if title in skipped:
			continue
		if title in have:
			sections.append((title, have[title]))
		elif title not in ("Cover Page", "Table of Contents", "Additional Pages"):
			sections.append((title, placeholder_pdf(title, label, prop)))
			notes.append(f"{prop.property_code} {title}: not received yet, placeholder page added")
	return sections, manual, skipped, notes


def _join(a: bytes, b: bytes) -> bytes:
	w = PdfWriter()
	w.append(PdfReader(io.BytesIO(a)))
	w.append(PdfReader(io.BytesIO(b)))
	out = io.BytesIO()
	w.write(out)
	return out.getvalue()


def _pages(pdf: bytes) -> int:
	return len(PdfReader(io.BytesIO(pdf)).pages)


def assemble(run) -> tuple[bytes, int, list[str]]:
	"""Build the merged PDF for a Lens Report Run. Returns (pdf, pages, notes)."""
	prop = frappe.get_doc("Lens Property", run.property)
	client = frappe.get_doc("Lens Client", prop.client)
	label = frappe.utils.getdate(run.period).strftime("%B %Y")
	sections, manual, skipped, notes = property_sections(run, prop, client, label)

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
			page += _pages(pdf)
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


# --- Combined report for a landlord with several properties ---


def group_cover_pdf(client, submitted_to: list[str], entities: list[str], period_label: str) -> bytes:
	"""Cover naming the landlord (Submitted to) and every property entity (For)."""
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
	c.drawCentredString(W / 2, H - 395, period_label)
	y = H - 450
	c.setFont("Helvetica-Oblique", 10.5)
	c.drawCentredString(W / 2, y, client.submit_label or "Submitted to:")
	c.setFillColor(acc)
	c.setFont("Helvetica-Bold", 16)
	for line in submitted_to[:3]:
		y -= 24
		c.drawCentredString(W / 2, y, line)
	y -= 34
	c.setFillColor(colors.black)
	c.setFont("Helvetica-Oblique", 10.5)
	c.drawCentredString(W / 2, y, "For:")
	c.setFillColor(acc)
	size = 16 if len(entities) <= 4 else 13
	step = 30 if len(entities) <= 4 else 22
	c.setFont("Helvetica-Bold", size)
	for line in entities[:8]:
		y -= step
		c.drawCentredString(W / 2, y, line)
	footer = [l for l in (client.cover_footer or "").splitlines() if l.strip()]
	if footer:
		c.setStrokeColor(colors.grey)
		c.setLineWidth(0.5)
		c.line(72, 115, W - 72, 115)
		c.setFillColor(colors.black)
		c.setFont("Helvetica", 8.5)
		for i, line in enumerate(footer[:4]):
			c.drawCentredString(W / 2, 98 - i * 14, line.strip())
	c.showPage()
	c.save()
	return buf.getvalue()


def group_toc_pdf(client, groups: list[tuple[str, list[tuple[str, int]]]]) -> bytes:
	"""Contents with one heading per property and its reports numbered underneath; runs onto more pages if needed."""
	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=letter)
	acc = _hex(client.accent_color)

	def start(first):
		c.setFillColor(colors.black)
		c.setFont("Helvetica-Bold", 17)
		c.drawCentredString(W / 2, H - 90, "Table of Contents" if first else "Table of Contents (continued)")
		c.setStrokeColor(acc)
		c.setLineWidth(0.9)
		c.line(72, H - 115, W - 72, H - 115)
		return H - 150

	y = start(True)
	for heading, entries in groups:
		if y - 34 - 21 * min(len(entries), 3) < 72:
			c.showPage()
			y = start(False)
		c.setFillColor(acc)
		c.setFont("Helvetica-Bold", 14)
		c.drawCentredString(W / 2, y, heading)
		y -= 30
		for i, (name, page) in enumerate(entries):
			if y < 72:
				c.showPage()
				y = start(False)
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
			y -= 21
		y -= 18
	c.showPage()
	c.save()
	return buf.getvalue()


def assemble_group(group, period) -> tuple[bytes, int, list[str], list[str]]:
	"""One PDF for every property in a report group. Returns (pdf, pages, notes, missing)."""
	from lens_builder.tasks import get_or_create_run

	client = frappe.get_doc("Lens Client", group.client)
	label = frappe.utils.getdate(period).strftime("%B %Y")
	parts, notes, missing, entities = [], [], [], []
	for row in group.properties:
		prop = frappe.get_doc("Lens Property", row.property)
		run = get_or_create_run(prop.name, period)
		run.refresh_items()
		sections, _manual, _skipped, n = property_sections(run, prop, client, label)
		# The group has one cover and one contents page; each property's own are left out.
		sections = [s for s in sections if s[0] not in ("Cover Page", "Table of Contents")]
		name = (row.for_label or prop.cover_entity or prop.legal_name or prop.property_name).splitlines()[0].strip()
		entities.append(name)
		parts.append((name, sections))
		notes += n
		missing += [f"{prop.property_code}: {m}" for m in (run.missing_reports or "").splitlines() if m]

	cover = group_cover_pdf(client, [l.strip() for l in (group.submitted_to or "").splitlines() if l.strip()], entities, label)

	def toc_for(start_page):
		page, groups = start_page, []
		for name, sections in parts:
			entries = []
			for title, pdf in sections:
				entries.append((title, page))
				page += _pages(pdf)
			groups.append((name, entries))
		return group_toc_pdf(client, groups)

	# The contents page count decides where the reports start, so lay it out twice.
	toc = toc_for(2)
	toc = toc_for(2 + _pages(toc))
	writer = PdfWriter()
	writer.append(PdfReader(io.BytesIO(cover)))
	writer.append(PdfReader(io.BytesIO(toc)))
	for _name, sections in parts:
		for _title, pdf in sections:
			writer.append(PdfReader(io.BytesIO(pdf)))
	total = len(writer.pages)
	if client.number_pages:
		fmt = client.page_footer or "Page {n} of {total}"
		_stamp(writer, lambda n: fmt.format(code=group.name, name=group.group_name, report=client.report_name, period=label, n=n, total=total), 1)
	writer.add_metadata({"/Title": f"{group.group_name} {client.report_name} {label}", "/Author": client.client_name, "/Creator": "Lens Builder"})
	out = io.BytesIO()
	writer.write(out)
	return out.getvalue(), total, notes, missing
