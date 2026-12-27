app_name = "white_label"
app_title = "White Label"
app_publisher = "Shahab Alam"
app_description = "Rebranding and white-labelling for Frappe and ERPNext."
app_email = "whoisshahab@gmail.com"
app_license = "mit"
app_logo_url = "/assets/white_label/images/white-label-logo.svg"

# Assets
app_include_js = ["white_label.bundle.js", "white_label/js/fix-spa-logos.js"]
app_include_css = ["white_label.bundle.css"]
web_include_js = ["white_label_web.bundle.js", "white_label/js/fix-spa-logos.js"]
web_include_css = ["white_label.bundle.css"]

# Boot
extend_bootinfo = ["white_label.boot.extend_bootinfo"]
update_website_context = ["white_label.boot.update_website_context"]

# Response middleware: injects the SPA bundle on configured route prefixes.
after_request = ["white_label.middleware.after_response"]

# One-shot installer (idempotent) for the get_pdf and printview wrappers.
before_request = ["white_label.print_overrides.install_once"]

# Email rewrites. We mutate the document, not just the SMTP payload, so the
# stored record matches what the recipient gets.
doc_events = {
	"Email Queue": {
		"before_insert": "white_label.email.apply_to_email_queue",
	},
	"Communication": {
		"before_insert": "white_label.email.apply_to_communication",
	},
}

# Override Frappe's /manifest.json so PWA installs use the configured brand.
website_route_rules = [
	{"from_route": "/manifest.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest.json", "to_route": "manifest"},
]

# Lifecycle
after_install = "white_label.install.after_install"
after_migrate = "white_label.install.after_migrate"
before_uninstall = "white_label.install.before_uninstall"

# Keep App Branding Config in sync with frappe.get_installed_apps().
scheduler_events = {
	"daily": ["white_label.api.apps.sync_installed_apps"],
}

# Jinja helpers for server-rendered templates.
jinja = {
	"methods": [
		"white_label.utils.text_replacer.apply_replacements",
		"white_label.utils.text_replacer.get_brand_name",
	],
}

fixtures = []
