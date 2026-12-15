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
	"cron": {
		"*/5 * * * *": ["lens_builder.tasks.run_pipeline"],
		"* * * * *": ["lens_builder.tasks.pull_reporting_mailbox"],
	},
	"daily": ["lens_builder.sync_log.clear_old_logs"],
}

# The Lens Builder front end (Vue, built into public/frontend) lives at /lens.
website_route_rules = [{"from_route": "/lens/<path:app_path>", "to_route": "lens"}]
add_to_apps_screen = [{"name": "lens_builder", "logo": "/assets/lens_builder/lens-logo.svg", "title": "Lens Builder", "route": "/lens"}]

# Branded sign-in page (the styles and script act only on /login).
web_include_css = ["/assets/lens_builder/css/lens_login.css"]
web_include_js = ["/assets/lens_builder/js/lens_login.js"]

# Cohen Commercial icon in the browser tab (desk, sign-in and web pages; Website Settings can override).
website_context = {"favicon": "/assets/lens_builder/cc-favicon.ico", "splash_image": "/assets/lens_builder/cc-logo-mark.png"}
