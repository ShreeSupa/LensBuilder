frappe.ui.form.on("Lens Report Run", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Build PDF"), () =>
			frm.call("build").then(() => frm.reload_doc()), null).addClass("btn-primary");
		frm.add_custom_button(__("Refresh files"), () => frm.call("refresh").then(() => frm.reload_doc()));
		if (frm.doc.status === "Built") frm.add_custom_button(__("Mark sent"), () => frm.call("mark_sent").then(() => frm.reload_doc()));
		if (frm.doc.output_file) frm.add_custom_button(__("Open PDF"), () => window.open(frm.doc.output_file));
	},
});
