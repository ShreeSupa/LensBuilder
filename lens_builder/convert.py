"""Turn any received file (PDF, CSV, XLSX, XLS) into PDF bytes."""

import csv
import datetime
import io
import re

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

NUM_RE = re.compile(r"^[(\-]?\$?\(?-?[\d,]*\.?\d+\)?%?$")
DATE_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$")
TOTAL_RE = re.compile(r"^(grand\s+)?total\b|^(ending|beginning) balance$", re.I)

CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.5, leading=9)
CELL_R = ParagraphStyle("cellr", parent=CELL, alignment=2)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold")
HEAD_R = ParagraphStyle("headr", parent=HEAD, alignment=2)
TITLE = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=12, leading=15, alignment=1)
SUBTITLE = ParagraphStyle("sub", fontName="Helvetica-Bold", fontSize=10, leading=13, alignment=1)
META = ParagraphStyle("meta", fontName="Helvetica", fontSize=7.5, leading=9, alignment=2)


class ConversionError(Exception):
	pass


def page_count(pdf: bytes) -> int:
	from pypdf import PdfReader

	return len(PdfReader(io.BytesIO(pdf)).pages)


def to_pdf(content: bytes, file_type: str, title: str) -> bytes:
	"""PDF bytes for any supported file type."""
	if file_type == "pdf":
		page_count(content)  # raises if the PDF cannot be read
		return content
	if file_type == "csv":
		return sheets_to_pdf([(title, _csv_rows(content))], title)
	if file_type == "xlsx":
		return sheets_to_pdf(_xlsx_sheets(content), title)
	if file_type == "xls":
		return sheets_to_pdf(_xls_sheets(content), title)
	if file_type in ("docx", "doc", "odt"):
		return word_to_pdf(content, file_type)
	raise ConversionError(f"Unsupported file type: {file_type}")


def _csv_rows(content: bytes) -> list[list[str]]:
	for enc in ("utf-8-sig", "cp1252", "latin-1"):
		try:
			text = content.decode(enc)
			break
		except UnicodeDecodeError:
			continue
	dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|") if text.strip() else csv.excel
	return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), dialect)]


def _fmt(value, number_format: str = "") -> str:
	if value is None:
		return ""
	if isinstance(value, datetime.datetime):
		return value.strftime("%m/%d/%Y") if not (value.hour or value.minute) else value.strftime("%m/%d/%Y %H:%M")
	if isinstance(value, datetime.date):
		return value.strftime("%m/%d/%Y")
	if isinstance(value, bool):
		return "Yes" if value else "No"
	if isinstance(value, int | float):
		if "$" in (number_format or ""):
			text = f"${abs(value):,.2f}"
			return f"({text})" if value < 0 else text
		if "%" in (number_format or ""):
			return f"{value * 100:.2f}%"
		fmt = number_format or ""
		if "0.00" in fmt:
			text = f"{abs(value):,.2f}" if "," in fmt else f"{abs(value):.2f}"
			return f"({text})" if value < 0 and "(" in fmt else ("-" + text if value < 0 else text)
		if "#,##0" in fmt:
			return f"{value:,.0f}"
		if isinstance(value, float) and not value.is_integer():
			return f"{value:,.2f}"
		return str(int(value)) if abs(value) < 10000 else f"{value:,.0f}"
	return str(value).strip()


def _xlsx_sheets(content: bytes) -> list[tuple[str, list[list[str]]]]:
	from openpyxl import load_workbook

	wb = load_workbook(io.BytesIO(content), data_only=True)
	return [
		(ws.title, [[_fmt(c.value, c.number_format) for c in row] for row in ws.iter_rows()])
		for ws in wb.worksheets
	]


def _xls_sheets(content: bytes) -> list[tuple[str, list[list[str]]]]:
	try:
		import xlrd
	except ImportError as e:
		raise ConversionError("Old .xls files need the xlrd package") from e
	book = xlrd.open_workbook(file_contents=content)
	return [(s.name, [[_fmt(v) for v in s.row_values(r)] for r in range(s.nrows)]) for s in book.sheets()]


def _layout(rows: list[list[str]], sheet_name: str):
	rows = [[re.sub(r"\s+", " ", c or "").strip() for c in r] for r in rows]
	rows = [r for r in rows if any(r)]
	if not rows:
		return None
	hi = next((i for i, r in enumerate(rows) if sum(1 for c in r if c) >= 4), 0)
	pre, grid = rows[:hi], rows[hi:]
	width = max(len(r) for r in grid)
	keep = [c for c in range(width) if any(c < len(r) and r[c] for r in grid)]
	table = [[r[c] if c < len(r) else "" for c in keep] for r in grid]
	titles, meta = [], []
	for r in pre:
		cells = [c for c in r if c]
		for i, t in enumerate(cells):
			(meta if i > 0 or re.match(r"^page\s*\d+", t, re.I) else titles).append(t)
	meta = [m for m in meta if not re.match(r"^page\s*\d+", m, re.I)]
	return titles or [sheet_name], meta, table


def sheets_to_pdf(sheets: list[tuple[str, list[list[str]]]], title: str) -> bytes:
	"""Lay out spreadsheet rows as a printable table report, one section per sheet."""
	buf = io.BytesIO()
	story, orient = [], letter
	laid = [x for x in (_layout(rows, name) for name, rows in sheets) if x]
	if not laid:
		raise ConversionError("The file has no data")
	portrait_w, land_w = letter[0] - 72, landscape(letter)[0] - 72
	plans = [_plan(table) for _, _, table in laid]
	need = max(p["natural"] for p in plans)
	if need > portrait_w or max(p["minimum"] for p in plans) > portrait_w:
		orient = landscape(letter)
	usable = orient[0] - 72
	doc = SimpleDocTemplate(buf, pagesize=orient, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=44, title=title)
	for n, ((titles, meta, table), plan) in enumerate(zip(laid, plans)):
		if n:
			story.append(Spacer(1, 18))
		for i, t in enumerate(titles):
			story.append(Paragraph(_esc(t), TITLE if i == 0 else SUBTITLE))
		for m in meta:
			story.append(Paragraph(_esc(m), META))
		story.append(Spacer(1, 8))
		story.append(_table(table, plan, usable))

	def footer(canvas, d):
		canvas.saveState()
		canvas.setFont("Helvetica", 7.5)
		canvas.setFillGray(0.45)
		canvas.drawString(36, 22, title)
		canvas.drawRightString(d.pagesize[0] - 36, 22, f"Page {d.page}")
		canvas.restoreState()

	doc.build(story, onFirstPage=footer, onLaterPages=footer)
	return buf.getvalue()


PAD = 3  # left and right cell padding, in points


def _words_width(text: str, font: str, size: float) -> float:
	from reportlab.pdfbase.pdfmetrics import stringWidth

	return max((stringWidth(w, font, size) for w in text.split()), default=0)


def _is_group_row(row: list[str]) -> bool:
	"""A heading or subtotal line: a label in the first cell and little else (spans the empty cells after it)."""
	return bool(row and row[0]) and (len(row) < 2 or not row[1])


def _plan(table: list[list[str]], size: float = 7.5) -> dict:
	"""Measure each column: the narrowest it can be without breaking a word, and its natural width."""
	from reportlab.pdfbase.pdfmetrics import stringWidth

	head, body = table[0], table[1:]
	sample = [r for r in body[:400] if not _is_group_row(r)] or body[:400]
	numeric, minimum, natural = [], [], []
	for c in range(len(head)):
		vals = [r[c] for r in sample if c < len(r) and r[c]]
		is_num = bool(vals) and sum(1 for v in vals if NUM_RE.match(v.replace(" ", "")) or DATE_RE.match(v) or re.match(r"^\d{1,2}/\d{4}$", v) or re.match(r"^\d{1,2}/\d{1,2}/\d{2,4} \d{1,2}:\d{2}$", v)) / len(vals) >= 0.6
		numeric.append(is_num)
		cell_full = max((stringWidth(v, "Helvetica", size) for v in vals), default=0)
		cell_word = max((_words_width(v, "Helvetica", size) for v in vals), default=0)
		head_word = _words_width(head[c], "Helvetica-Bold", size)
		head_full = stringWidth(head[c], "Helvetica-Bold", size)
		lo = max(head_word, cell_full if is_num else min(cell_word, 160)) + 2 * PAD + 1
		hi = max(lo, min(max(cell_full, head_full), 260) + 2 * PAD + 1)
		minimum.append(lo)
		natural.append(hi)
	return {"numeric": numeric, "min": minimum, "nat": natural, "minimum": sum(minimum), "natural": sum(natural), "size": size}


def _fit(plan: dict, usable: float) -> list[float]:
	"""Column widths that fill the page: everyone gets their minimum, then room to grow toward natural."""
	lo, hi = plan["min"], plan["nat"]
	if sum(lo) >= usable:
		return [w * usable / sum(lo) for w in lo]
	spare, grow = usable - sum(lo), [h - l for l, h in zip(lo, hi)]
	if sum(grow) >= spare:
		return [l + spare * g / sum(grow) for l, g in zip(lo, grow)] if sum(grow) else lo
	extra = (spare - sum(grow)) / len(lo)
	return [h + extra for h in hi]


def _table(table: list[list[str]], plan: dict, usable: float):
	size = plan["size"]
	while plan["minimum"] > usable and size > 6:
		size -= 0.5
		plan = _plan(table, size)
	cell = ParagraphStyle("c", parent=CELL, fontSize=size, leading=size + 1.5)
	cell_r = ParagraphStyle("cr", parent=cell, alignment=2)
	head_s = ParagraphStyle("h", parent=cell, fontName="Helvetica-Bold")
	head_r = ParagraphStyle("hr", parent=head_s, alignment=2)
	widths, numeric = _fit(plan, usable), plan["numeric"]
	head, body = table[0], table[1:]
	data = [[Paragraph(_esc(h), head_r if numeric[i] else head_s) for i, h in enumerate(head)]]
	style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
		("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
		("LEFTPADDING", (0, 0), (-1, -1), PAD), ("RIGHTPADDING", (0, 0), (-1, -1), PAD)]
	for ri, r in enumerate(body, start=1):
		data.append([Paragraph(_esc(v), cell_r if numeric[i] else cell) for i, v in enumerate(r)])
		if any(TOTAL_RE.match(v) for v in r):
			style.append(("LINEABOVE", (0, ri), (-1, ri), 0.4, colors.grey))
		if r and r[0]:
			# Let a heading or total label run across the empty cells beside it.
			end = next((i for i in range(1, len(r)) if r[i]), len(r)) - 1
			if end > 0:
				style.append(("SPAN", (0, ri), (end, ri)))
			if TOTAL_RE.match(r[0]) or re.match(r"^total\b", r[0], re.I) or end == len(r) - 1:
				data[ri][0] = Paragraph("<b>%s</b>" % _esc(r[0]), cell) if TOTAL_RE.match(r[0]) or r[0].lower().startswith("total") else data[ri][0]
	t = LongTable(data, colWidths=widths, repeatRows=1)
	t.setStyle(TableStyle(style))
	return t


def _esc(s: str) -> str:
	return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def word_to_pdf(content: bytes, file_type: str = "docx") -> bytes:
	"""Convert a Word document to PDF with LibreOffice, when the server has it."""
	import os
	import shutil
	import subprocess
	import tempfile

	exe = shutil.which("soffice") or shutil.which("libreoffice")
	if not exe:
		raise ConversionError("This server cannot convert Word files. In Word, use File › Save As › PDF and upload the PDF.")
	with tempfile.TemporaryDirectory() as tmp:
		src = os.path.join(tmp, f"in.{file_type}")
		# Paths are inside a temporary folder this function creates.
		with open(src, "wb") as fh:  # nosemgrep
			fh.write(content)
		subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", tmp, src], check=True, timeout=180, capture_output=True)
		with open(os.path.join(tmp, "in.pdf"), "rb") as fh:  # nosemgrep
			return fh.read()
