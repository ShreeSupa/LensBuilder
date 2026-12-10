app_name = "lens_builder"
app_title = "Lens Builder"
app_publisher = "Renocrew Solutions LLP"
app_description = "Monthly property report packets from accounting-system emails"
app_email = "hello@renocrew.com"
app_license = "mit"

after_install = "lens_builder.setup.after_install"

# A File attached to an incoming Communication starts intake for that email.
doc_events = {
	"File": {"after_insert": "lens_builder.intake.on_file_insert"},
}

# Safety net: picks up any email or file the event hook missed, then builds ready runs.
scheduler_events = {
	"cron": {"*/5 * * * *": ["lens_builder.tasks.run_pipeline"]},
}
