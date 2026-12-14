"""Work out which property, report type and month a received file belongs to."""

import io
import re
from datetime import date

import frappe
from frappe.utils import add_months, get_first_day, getdate

MONTHS = [
	"january", "february", "march", "april", "may", "june",
	"july", "august", "september", "october", "november", "december",
]
MONTH_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{4})\b", re.I)
ISO_MONTH_RE = re.compile(r"\b(20\d{2})[-_](0[1-9]|1[0-2])\b")
ABBR = [m[:3] for m in MONTHS]

# Report-period markers that Yardi prints in report headers. These name the period the figures
# cover, so they win over any other month in the file (print dates, narrative text).
_MON = r"(" + "|".join(ABBR) + r")[a-z]*\.?"
PERIOD_MARKERS = [
	(re.compile(r"\bPeriod\s*=\s*" + _MON + r"\s+(\d{4})", re.I), "name"),
	(re.compile(r"\bPost\s*To\s*:?\s*(\d{1,2})/(\d{4})", re.I), "num"),
	(re.compile(r"\bDate\s*Range\s*:?\s*\d{1,2}/\d{1,2}/\d{4}\s*-\s*(\d{1,2})/\d{1,2}/(\d{4})", re.I), "num"),
	(re.compile(r"\b(?:As\s*of\s*Date|Age\s*As\s*Of|As\s*Of)\s*:?\s*(\d{1,2})/\d{1,2}/(\d{4})", re.I), "num"),
	(re.compile(r"\bPeriod\s*(?:Ending|Ended)\s*:?\s*(\d{1,2})/\d{1,2}/(\d{4})", re.I), "num"),
]


def report_period(text: str) -> date | None:
	"""The period a Yardi report covers, read from its header markers."""
	for rx, kind in PERIOD_MARKERS:
		m = rx.search(text or "")
		if not m:
			continue
		month = ABBR.index(m.group(1).lower()[:3]) + 1 if kind == "name" else int(m.group(1))
		if 1 <= month <= 12:
			return date(int(m.group(2)), month, 1)
	return None

# Built-in patterns: (words in the report-type name, file-name pattern, weight).
# Checked in order, so specific rules come before general ones.
RULES = [
	(r"^cover page$", r"management.?financial.?report|cover", 6),
	(r"^table of contents$", r"(^|[^a-z])toc([^a-z]|$)|table.?of.?contents", 6),
	(r"12", r"12.?month|twelve", 5),
	(r"payable", r"payable|ap.?analytic|ap.?aging", 5),
	(r"receivable detail", r"receivable.?detail|ar.?detail", 5),
	(r"aging detail", r"aging.?detail", 5),
	(r"ag(ed|ing)|receivable", r"ar.?analytic|aged|aging|receivable", 2),
	(r"rent roll", r"rent.?roll", 3),
	(r"bank rec", r"bank.?rec(?!ord)", 3),
	(r"bank statement", r"bank.?statement", 3),
	(r"bank register", r"bank.?reg", 3),
	(r"deposit", r"deposit", 3),
	(r"check register", r"check.?reg", 3),
	(r"payment register", r"payment.?reg", 3),
	(r"management fee", r"mgmt.?fee|management.?fee", 4),
	(r"management summary", r"management.?summary|mgmt.?summary", 3),
	(r"mortgage", r"mortgage", 3),
	(r"tenancy", r"tenancy", 3),
	(r"trial", r"trial.?bal", 3),
	(r"general ledger", r"general.?ledger|(^|[^a-z])gl([^a-z]|$)", 3),
	(r"operating statement", r"operating|variance", 3),
	(r"cash flow", r"cash.?flow", 3),
	(r"budget", r"budget", 2),
	(r"balance sheet", r"balance.?sheet", 3),
	(r"income statement", r"income.?statement|(^|[^a-z])is([^a-z]|$)", 2),
]


def _keyword_pattern(keywords: str) -> str | None:
	words = [w.strip().lower() for w in (keywords or "").split(",") if w.strip()]
	if not words:
		return None
	return "|".join(re.escape(w).replace(r"\ ", ".?") for w in words)


def rule_for(report_type: str, keywords: str | None = None) -> tuple[str, int]:
	"""File-name pattern and weight for a report type."""
	own = _keyword_pattern(keywords)
	if own:
		return own, 7
	name = report_type.lower()
	for name_re, file_re, weight in RULES:
		if re.search(name_re, name):
			return file_re, weight
	tokens = [t for t in re.split(r"[^a-z0-9]+", name) if len(t) > 2]
	return "".join(f"(?=.*{re.escape(t)})" for t in tokens) or "^$", 1


def score(report_type: str, keywords: str | None, file_name: str) -> int:
	pattern, weight = rule_for(report_type, keywords)
	f = file_name.lower()
	if not re.search(pattern, f):
		return 0
	if weight < 5 and re.search(r"12.?month", f) and "12" not in report_type:
		return 0
	return weight


def detect_property(file_name: str, clients: list[str] | None = None) -> str | None:
	"""Property whose code appears as a separate token in the file name; longest code wins."""
	found = property_candidates(file_name, clients)
	return found[0] if found else None


def property_candidates(file_name: str, clients: list[str] | None = None) -> list[str]:
	"""Every property whose code appears as a token in the file name, longest code first.

	A file name like Cash_Flow_wp_Cash.pdf can hold more than one code (FLOW and WP);
	the email-level pass in intake picks the one the other files agree on.
	"""
	filters = {"active": 1}
	if clients:
		filters["client"] = ["in", clients]
	stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
	found = _properties_in(stem, filters)
	# Frappe adds a 6-character hash (sometimes more than once) when a file name is already taken
	while not found and len(stem) > 6 and re.search(r"[0-9a-f]{6}$", stem):
		stem = stem[:-6]
		found = _properties_in(stem, filters)
	return found


# Report names that contain words which are also property codes (Cash_Flow vs the FLOW property).
REPORT_WORDS = re.compile(r"cash[_\s.\-]*flow", re.I)


def _properties_in(stem: str, filters: dict) -> list[str]:
	hits = []
	stem = REPORT_WORDS.sub(" ", stem)
	for row in frappe.get_all("Lens Property", filters=filters, fields=["name", "property_code", "secondary_codes"]):
		best = 0
		for code in property_codes(row):
			code_re = re.escape(code.lower()).replace(r"\-", "[-_ ]?")
			if re.search(rf"(^|[_\s.\-]){code_re}([_\s.\-]|$)", stem.lower()):
				best = max(best, len(code))
		if best:
			hits.append((best, row.name))
	return [name for _, name in sorted(hits, reverse=True)]


def property_codes(row) -> list[str]:
	"""The main code, then any secondary codes (one per line or comma-separated)."""
	codes = [(row.get("property_code") or "").strip()] + re.split(r"[\n,;]+", row.get("secondary_codes") or "")
	seen, out = set(), []
	for c in (c.strip() for c in codes):
		if c and c.lower() not in seen:
			seen.add(c.lower())
			out.append(c)
	return out


def detect_report_type(file_name: str, property_name: str | None) -> str | None:
	"""Best report type for the file, preferring the property's own package."""
	candidates = []
	if property_name:
		candidates = frappe.get_all(
			"Lens Package Item", filters={"parent": property_name, "parenttype": "Lens Property"}, pluck="report_type"
		)
	candidates = list(dict.fromkeys(candidates + ["Cover Page", "Table of Contents"]))
	rows = frappe.get_all(
		"Lens Report Type", filters={"name": ["in", candidates]}, fields=["name", "match_keywords"]
	)
	if property_name is None or not rows:
		rows = frappe.get_all("Lens Report Type", fields=["name", "match_keywords"])
	scored = sorted(((score(r.name, r.match_keywords, file_name), r.name) for r in rows), reverse=True)
	return scored[0][1] if scored and scored[0][0] > 0 else None


def month_from_text(text: str, allow_numeric: bool = True) -> date | None:
	"""A month written as 'October 2026' (or, if allowed, '2026-10')."""
	m = MONTH_RE.search(text or "")
	if m:
		return date(int(m.group(2)), MONTHS.index(m.group(1).lower()) + 1, 1)
	if not allow_numeric:
		return None
	m = ISO_MONTH_RE.search(text or "")
	if m:
		return date(int(m.group(1)), int(m.group(2)), 1)
	return None


def _head_text(content: bytes, file_type: str) -> str:
	try:
		if file_type == "pdf":
			from pypdf import PdfReader

			reader = PdfReader(io.BytesIO(content))
			return (reader.pages[0].extract_text() or "") if reader.pages else ""
		if file_type == "csv":
			return content[:3000].decode("utf-8", "ignore")
		if file_type == "xlsx":
			from openpyxl import load_workbook

			ws = load_workbook(io.BytesIO(content), read_only=True, data_only=True).worksheets[0]
			return " ".join(str(v) for row in ws.iter_rows(max_row=8, values_only=True) for v in row if v)
	except Exception:
		return ""
	return ""


PERIOD_STRONG, PERIOD_WEAK = "Report period", "Month in the file"


def period_from_content(content: bytes, file_type: str) -> tuple[date | None, str | None]:
	"""The month a file covers and how sure we are: a Yardi period marker, else a written-out month."""
	text = _head_text(content, file_type)
	strong = report_period(text)
	if strong:
		return strong, PERIOD_STRONG
	weak = month_from_text(text, False)
	return (weak, PERIOD_WEAK) if weak else (None, None)


def month_from_content(content: bytes, file_type: str) -> date | None:
	return period_from_content(content, file_type)[0]


def default_period(received_on) -> date:
	"""Reports arrive after month end, so default to the month before the email."""
	return getdate(add_months(get_first_day(getdate(received_on)), -1))
