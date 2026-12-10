"""Install-time setup and loading a client's property list."""

import io
import re

import frappe
from frappe import _

BASE_TYPES = ["Cover Page", "Table of Contents", "Additional Pages"]


def after_install():
	for role in ("Lens Manager", "Lens User"):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
	ensure_report_types(BASE_TYPES)


def ensure_report_types(names: list[str]):
	for n in names:
		if n and not frappe.db.exists("Lens Report Type", n):
			frappe.get_doc({"doctype": "Lens Report Type", "report_name": n}).insert(ignore_permissions=True)


def parse_property_sheet(content: bytes) -> list[dict]:
	"""Rows of (code, name, report). Code may appear once with reports listed below it (merged cells)."""
	from openpyxl import load_workbook

	wb = load_workbook(io.BytesIO(content), data_only=True)
	for ws in wb.worksheets:
		rows = [[("" if v is None else str(v).strip()) for v in r] for r in ws.iter_rows(values_only=True)]
		hi = next((i for i, r in enumerate(rows) if any(re.fullmatch(r"(prop(erty)?\s*code|code|prop)", c, re.I) for c in r)
			and any(re.search("report", c, re.I) for c in r)), None)
		if hi is None:
			continue
		h = rows[hi]
		ci = next(i for i, c in enumerate(h) if re.fullmatch(r"(prop(erty)?\s*code|code|prop)", c, re.I))
		ni = next((i for i, c in enumerate(h) if i != ci and re.search("name|property", c, re.I)), ci)
		ri = next(i for i, c in enumerate(h) if re.search("report", c, re.I))
		out, cur = [], None
		for r in rows[hi + 1:]:
			code, name = r[ci] if ci < len(r) else "", r[ni] if ni < len(r) else ""
			rep = re.sub(r"^\s*\d+\s*[.)]\s*", "", r[ri] if ri < len(r) else "").strip()
			if code:
				cur = next((x for x in out if x["code"] == code), None)
				if not cur:
					cur = {"code": code, "name": name or code, "reports": []}
					out.append(cur)
			if rep and cur and rep not in cur["reports"]:
				cur["reports"].append(rep)
		if out:
			return out
	return []


def import_properties(client: str, path: str, sender: str = "cdr@yardi.com") -> int:
	"""Create the client (if needed) and its properties from a spreadsheet on the server.

	bench --site SITE execute lens_builder.setup.import_properties --kwargs "{'client':'Cohen Commercial','path':'/path/file.xlsx'}"
	"""
	if getattr(frappe.local, "request", None):
		frappe.throw(_("This command reads server files and runs only from the command line."))
	if not frappe.db.exists("Lens Client", client):
		frappe.get_doc({"doctype": "Lens Client", "client_name": client, "sender_emails": sender}).insert(ignore_permissions=True)
	# Command-line only (guarded above), so the path comes from the operator.
	with open(path, "rb") as fh:  # nosemgrep
		rows = parse_property_sheet(fh.read())
	ensure_report_types(BASE_TYPES + [r for p in rows for r in p["reports"]])
	for p in rows:
		doc = frappe.get_doc("Lens Property", p["code"]) if frappe.db.exists("Lens Property", p["code"]) else frappe.new_doc("Lens Property")
		doc.update({"client": client, "property_code": p["code"], "property_name": p["name"]})
		doc.set("package", [{"report_type": r, "required": 1} for r in p["reports"]])
		doc.save(ignore_permissions=True)
	frappe.db.commit()  # nosemgrep
	return len(rows)
