frappe.ui.form.on("Lens Inbound File", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Reprocess"), () => frm.call("reprocess").then(() => frm.reload_doc()));
		if (frm.doc.pdf_file) frm.add_custom_button(__("Open PDF"), () => window.open(frm.doc.pdf_file));
	},
});
