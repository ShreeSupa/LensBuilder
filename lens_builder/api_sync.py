"""Settings page: sync settings, sync runs and the import log."""

import json
import re

import frappe

from lens_builder.sync_log import SETTINGS

SETTING_FIELDS = ("enabled", "sync_via", "email_account", "accept_from", "run_times", "time_zone", "keep_days", "alert_emails")


def _manager():
	frappe.only_for(["Lens Manager", "System Manager"])


@frappe.whitelist(methods=["GET", "POST"])
def sync_settings() -> dict:
	_manager()
	s = frappe.get_doc(SETTINGS)
	return {
		**{f: s.get(f) for f in (*SETTING_FIELDS, "last_run", "last_status")},
		"email_accounts": frappe.get_all("Email Account", filters={"enable_incoming": 1}, pluck="name"),
	}


@frappe.whitelist(methods=["POST"])
def save_sync_settings(values: dict | str) -> dict:
	_manager()
	values = json.loads(values) if isinstance(values, str) else values
	times = [t.strip() for t in (values.get("run_times") or "").split(",") if t.strip()]
	if any(not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", t) for t in times):
		frappe.throw(frappe._("Run times must look like 06:00, 14:00"))
	s = frappe.get_doc(SETTINGS)
	s.update({f: values.get(f) for f in SETTING_FIELDS if f in values})
	s.run_times = ", ".join(times)
	s.save()
	return sync_settings()


@frappe.whitelist(methods=["GET", "POST"])
def sync_runs(limit: int = 100) -> list[dict]:
	_manager()
	return frappe.get_all(
		"Lens Sync Run",
		fields=["name", "trigger", "status", "started", "ended", "imports", "files_found", "files_filed"],
		order_by="creation desc",
		limit=min(int(limit), 500),
	)


@frappe.whitelist(methods=["GET", "POST"])
def import_logs(status: str | None = None, q: str | None = None, sync_run: str | None = None, limit: int = 200) -> list[dict]:
	_manager()
	filters = {}
	if status:
		filters["status"] = status
	if sync_run:
		filters["sync_run"] = sync_run
	or_filters = {f: ["like", f"%{q}%"] for f in ("file_name", "property", "sha256")} if q else None
	return frappe.get_all(
		"Lens Import Log",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "file_name", "status", "source", "sha256", "property", "period", "files_found", "files_filed", "received_on", "sync_run"],
		order_by="creation desc",
		limit=min(int(limit), 1000),
	)


@frappe.whitelist(methods=["GET", "POST"])
def import_log(name: str) -> dict:
	_manager()
	d = frappe.get_doc("Lens Import Log", name).as_dict()
	ids = json.loads(d.inbound_files or "[]")
	d["files"] = frappe.get_all(
		"Lens Inbound File",
		filters={"name": ["in", ids or [""]]},
		fields=["name", "file_name", "status", "report_type", "property", "period", "pages", "match_note"],
		order_by="file_name asc",
	)
	if d.property:
		d["property_name"] = frappe.db.get_value("Lens Property", d.property, "property_name")
	d["time_zone"] = frappe.db.get_single_value(SETTINGS, "time_zone")
	return d
