import io
import zipfile

import frappe
from frappe.tests import IntegrationTestCase

from lens_builder import intake, sync_log


class TestSyncLog(IntegrationTestCase):
	def test_upload_writes_run_and_import(self):
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as z:
			z.writestr("notes.txt", "not a report")
		f = frappe.get_doc({"doctype": "File", "file_name": "empty.zip", "content": buf.getvalue(), "is_private": 1}).insert(ignore_permissions=True)
		intake.process_upload(f.name)
		log = frappe.get_last_doc("Lens Import Log")
		self.assertEqual(log.file_name, "empty.zip")
		self.assertEqual(log.status, "Failed")
		self.assertEqual(len(log.sha256), 64)
		self.assertEqual(frappe.db.get_value("Lens Sync Run", log.sync_run, "status"), "Failed")

	def test_run_times(self):
		s = frappe.get_doc("Lens Sync Settings")
		s.update({"enabled": 1, "sync_via": "Email", "run_times": "", "accept_from": ""})
		s.save()
		self.assertTrue(sync_log.due_now())
		s.enabled = 0
		s.save()
		self.assertFalse(sync_log.due_now())

	def test_accept_from(self):
		frappe.db.set_single_value("Lens Sync Settings", "accept_from", "cdr@yardi.com")
		frappe.clear_document_cache("Lens Sync Settings", "Lens Sync Settings")
		self.assertTrue(sync_log.sender_accepted("Yardi <CDR@yardi.com>"))
		self.assertFalse(sync_log.sender_accepted("x@y.com"))
