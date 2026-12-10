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
	if max(len(t[0]) for _, _, t in laid) > 9:
		orient = landscape(letter)
	doc = SimpleDocTemplate(buf, pagesize=orient, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=44, title=title)
	usable = orient[0] - 72
	for n, (titles, meta, table) in enumerate(laid):
		if n:
			story.append(Spacer(1, 18))
		for i, t in enumerate(titles):
			story.append(Paragraph(_esc(t), TITLE if i == 0 else SUBTITLE))
		for m in meta:
			story.append(Paragraph(_esc(m), META))
		story.append(Spacer(1, 8))
		head, body = table[0], table[1:]
		numeric = []
		for c in range(len(head)):
			vals = [r[c] for r in body if r[c]]
			numeric.append(bool(vals) and sum(1 for v in vals if NUM_RE.match(v.replace(" ", ""))) / len(vals) >= 0.6)
		lens = [max([len(head[c])] + [len(r[c]) for r in body[:300]]) for c in range(len(head))]
		weights = [min(max(l, 6), 45) for l in lens]
		widths = [usable * w / sum(weights) for w in weights]
		data = [[Paragraph(_esc(h), HEAD_R if numeric[i] else HEAD) for i, h in enumerate(head)]]
		bold_rows = []
		for ri, r in enumerate(body, start=1):
			if any(TOTAL_RE.match(v) for v in r):
				bold_rows.append(ri)
			data.append([Paragraph(_esc(v), CELL_R if numeric[i] else CELL) for i, v in enumerate(r)])
		t = LongTable(data, colWidths=widths, repeatRows=1)
		style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
			("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
		style += [("LINEABOVE", (0, r), (-1, r), 0.4, colors.grey) for r in bold_rows]
		t.setStyle(TableStyle(style))
		story.append(t)

	def footer(canvas, d):
		canvas.saveState()
		canvas.setFont("Helvetica", 7.5)
		canvas.setFillGray(0.45)
		canvas.drawString(36, 22, title)
		canvas.drawRightString(d.pagesize[0] - 36, 22, f"Page {d.page}")
		canvas.restoreState()

	doc.build(story, onFirstPage=footer, onLaterPages=footer)
	return buf.getvalue()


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
