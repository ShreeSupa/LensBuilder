import frappe


@frappe.whitelist(methods=["POST"])
def run_pipeline_now() -> dict:
	"""Run the intake and build pipeline immediately (Lens Manager or System Manager)."""
	frappe.only_for(["Lens Manager", "System Manager"])
	from lens_builder import tasks

	emails = tasks.sweep_mail()
	tasks.retry_unmatched()
	runs = tasks.assemble_runs()
	return {"emails_processed": emails, "runs_updated": len(runs)}
