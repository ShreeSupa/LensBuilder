"""Sync runs and the import log: a record of every intake run and every file received."""

import hashlib
import json
from contextlib import contextmanager
from email.utils import getaddresses

import frappe
from frappe.utils import add_days, now_datetime

SETTINGS = "Lens Sync Settings"


def settings():
	return frappe.get_cached_doc(SETTINGS)


def sender_accepted(sender: str | None) -> bool:
	"""True when the settings accept this sender (an empty list accepts all)."""
	allowed = {x.strip().lower() for x in (settings().accept_from or "").replace(",", "\n").splitlines() if x.strip()}
	if not allowed:
		return True
	return bool({a.lower() for _, a in getaddresses([sender or ""]) if a} & allowed)


def due_now() -> bool:
	"""True when a scheduled sync should run in this 5-minute slot."""
	s = settings()
	if not s.enabled or s.sync_via == "Upload only":
		return False
	times = [t.strip() for t in (s.run_times or "").split(",") if t.strip()]
	if not times:
		return True
	try:
		local = _local_now(s.time_zone)
	except Exception:
		local = now_datetime()
	minute = local.hour * 60 + local.minute
	for t in times:
		h, _, m = t.partition(":")
		if h.isdigit() and m.isdigit() and 0 <= minute - (int(h) * 60 + int(m)) < 5:
			return True
	return False


def _local_now(tz: str | None):
	from datetime import datetime
	from zoneinfo import ZoneInfo

	return datetime.now(ZoneInfo(tz or "UTC"))


@contextmanager
def sync_run(trigger: str):
	"""Record one intake run. Nested calls join the outer run."""
	if frappe.flags.lens_sync_run:
		yield frappe.flags.lens_sync_run
		return
	run = frappe.get_doc({"doctype": "Lens Sync Run", "trigger": trigger, "status": "Running", "started": now_datetime()}).insert(ignore_permissions=True)
	frappe.flags.lens_sync_run = run.name
	if not frappe.flags.in_test:
		# The run must survive the rollback of one failed email.
		frappe.db.commit()  # nosemgrep
	error = None
	try:
		yield run.name
	except Exception:
		error = frappe.get_traceback()
		raise
	finally:
		frappe.flags.lens_sync_run = None
		_finish(run.name, error)


def _finish(name: str, error: str | None):
	logs = frappe.get_all("Lens Import Log", filters={"sync_run": name}, fields=["files_found", "files_filed", "status"])
	found = sum(x.files_found or 0 for x in logs)
	filed = sum(x.files_filed or 0 for x in logs)
	if error or (logs and all(x.status == "Failed" for x in logs)):
		status = "Failed"
	elif not logs:
		status = "Nothing new"
	elif any(x.status != "Loaded" for x in logs):
		status = "Partial"
	else:
		status = "Success"
	if status == "Nothing new" and not error:
		# An empty scheduled run every 5 minutes is noise: keep only the time on the settings.
		frappe.delete_doc("Lens Sync Run", name, ignore_permissions=True, force=True)
	else:
		frappe.db.set_value("Lens Sync Run", name, {
			"status": status, "ended": now_datetime(), "imports": len(logs),
			"files_found": found, "files_filed": filed, "error": (error or "")[-5000:],
		})
	frappe.db.set_single_value(SETTINGS, {"last_run": now_datetime(), "last_status": status})
	if status == "Failed":
		_alert(name, error)


def _alert(run: str, error: str | None):
	to = [x.strip() for x in (settings().alert_emails or "").replace(",", "\n").splitlines() if x.strip()]
	if not to:
		return
	from frappe.utils import escape_html, format_datetime, get_url

	from lens_builder import email_templates as et

	r = frappe.db.get_value("Lens Sync Run", run, ["started", "files_found", "files_filed"], as_dict=True) or {}
	problems = []
	for log in frappe.get_all("Lens Import Log", filters={"sync_run": run}, fields=["file_name", "problems"]):
		for line in (log.problems or "").splitlines():
			file, _, problem = line.partition(": ")
			problems.append({"file": file if problem else log.file_name, "problem": problem or line})
	if error and not problems:
		problems.append({"file": "Sync run", "problem": error.strip().splitlines()[-1][:300]})
	subject = f"Lens Builder: report intake failed ({run})"
	fallback = f"<p>Sync run {escape_html(run)} failed.</p><p>Open Lens Builder &gt; Settings &gt; Sync runs for details.</p>"
	subject, html = et.render(et.ALERT, {
		"run": run, "when": format_datetime(r.get("started"), "d MMM yyyy, HH:mm") if r.get("started") else "",
		"found": r.get("files_found") or 0, "filed": r.get("files_filed") or 0, "problems": problems,
		"import_log_url": get_url("/lens/settings"),
	}, subject, fallback)
	try:
		frappe.sendmail(recipients=to, subject=subject, message=html)
	except Exception:
		frappe.log_error("Lens Builder could not send the sync alert")


def log_import(source: str, file_name: str, content: bytes, comm, created: list[str], problems: list[str]) -> str:
	"""One row per email attachment or uploaded file, with what came of it."""
	rows = frappe.get_all("Lens Inbound File", filters={"name": ["in", created or [""]]}, fields=["name", "status", "match_note", "file_name", "property", "period"])
	for r in rows:
		if r.status in ("Error", "Unmatched"):
			problems.append(f"{r.file_name}: {r.match_note or r.status}")
	filed = sum(1 for r in rows if r.status not in ("Error", "Unmatched"))
	if not rows and not problems:
		problems.append("No PDF, Excel, CSV or Word files inside.")
	props = [r.property for r in rows if r.property]
	periods = [r.period for r in rows if r.period]
	status = "Loaded" if not problems else ("Loaded with problems" if filed else "Failed")
	msg = frappe.db.get_value("Communication", comm.name, "message_id") if comm.name else None
	return frappe.get_doc({
		"doctype": "Lens Import Log",
		"file_name": file_name,
		"status": status,
		"source": source,
		"sha256": hashlib.sha256(content or b"").hexdigest(),
		"size": len(content or b""),
		"received_on": comm.communication_date or now_datetime(),
		"loaded_on": now_datetime(),
		"sender": comm.sender,
		"message_id": msg,
		"communication": comm.name,
		"sync_run": frappe.flags.lens_sync_run,
		"property": max(set(props), key=props.count) if props else None,
		"period": max(periods) if periods else None,
		"files_found": len(rows),
		"files_filed": filed,
		"problems": "\n".join(problems),
		"inbound_files": json.dumps([r.name for r in rows]),
	}).insert(ignore_permissions=True).name


def clear_old_logs():
	"""Daily: drop import logs and runs older than the kept days. Report files are not touched."""
	days = settings().keep_days or 90
	cutoff = add_days(now_datetime(), -days)
	for dt in ("Lens Import Log", "Lens Sync Run"):
		frappe.db.delete(dt, {"creation": ["<", cutoff]})
