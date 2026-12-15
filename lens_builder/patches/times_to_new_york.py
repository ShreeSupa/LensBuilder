"""The site moved from America/Adak to America/New_York (5 hours ahead) on 2026-12-15.
Frappe stores local times without a zone, so move times recorded before the switch forward by 5 hours."""

import frappe

# Records created before the switch carry Adak times; the switch was at 09:31 Adak (14:31 New York).
CUTOFF = "2026-12-15 09:32:00"
FIELDS = {
	"Lens Inbound File": ["received_on"],
	"Lens Import Log": ["received_on", "loaded_on"],
	"Lens Sync Run": ["started", "ended"],
	"Lens Report Run": ["built_on", "sent_on"],
	"Lens Summary": ["document_on"],
	"Communication": ["communication_date"],
}


def execute():
	if frappe.db.get_single_value("System Settings", "time_zone") != "America/New_York":
		return
	for doctype, fields in FIELDS.items():
		if not frappe.db.table_exists(doctype):
			continue
		meta = frappe.get_meta(doctype)
		for f in fields:
			if not meta.has_field(f):
				continue
			# doctype and field come from the fixed list above, not from input.
			frappe.db.sql(  # nosemgrep
				f"update `tab{doctype}` set `{f}` = timestampadd(hour, 5, `{f}`) where `{f}` is not null and creation < %s",
				CUTOFF,
			)
