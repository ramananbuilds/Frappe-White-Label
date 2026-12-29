app_name = "white_label"
app_title = "White Label"
app_publisher = "Shahab Alam"
app_description = "Rebranding and white-labelling for Frappe and ERPNext."
app_email = "whoisshahab@gmail.com"
app_license = "mit"
app_logo_url = "/assets/white_label/images/white-label-logo.svg"

# Assets — legacy fix-spa-logos.js has been retired from default includes
# and replaced by scoped, Vue-safe brand overrides in the built bundles.
app_include_js = ["white_label.bundle.js"]
app_include_css = ["white_label.bundle.css"]
web_include_js = ["white_label_web.bundle.js"]
web_include_css = ["white_label.bundle.css"]

# Boot & website context (server-rendered login logo, Desk splash, favicon, menu filtering).
extend_bootinfo = ["white_label.boot.extend_bootinfo"]
update_website_context = ["white_label.boot.update_website_context"]

# Sanctioned whitelisted overrides (preserves Frappe's auth, permission checks, and HTTP methods).
override_whitelisted_methods = {
	"frappe.apps.get_apps": "white_label.api.apps.get_apps",
	"frappe.www.printview.get_html_and_style": "white_label.print_overrides.get_html_and_style",
}

# Response middleware: injects SPA bundle + server-rendered <title>/meta/favicon
# and scoped login background styles.
after_request = ["white_label.middleware.after_response"]

# One-shot idempotent installer for the get_pdf wrapper.
before_request = ["white_label.print_overrides.install_once"]

# Email rewrites for outgoing system Email Queue HTML text nodes and non-email
# Communications (incoming customer messages are never altered).
doc_events = {
	"Email Queue": {
		"before_insert": "white_label.email.apply_to_email_queue",
	},
	"Communication": {
		"before_insert": "white_label.email.apply_to_communication",
	},
}

# Override Frappe's /manifest.json and per-app /wl-manifest-<app>.json routes so
# PWA installs use the configured brand.
page_renderer = ["white_label.www.manifest.ManifestPageRenderer"]
website_route_rules = [
	{"from_route": "/manifest.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-crm.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-helpdesk.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-hrms.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-wiki.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-insights.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-raven.json", "to_route": "manifest"},
	{"from_route": "/wl-manifest-lms.json", "to_route": "manifest"},
]

# Lifecycle (includes automatic discovery when OTHER apps are installed/removed)
after_install = "white_label.install.after_install"
after_migrate = "white_label.install.after_migrate"
after_app_install = ["white_label.discovery.on_app_installed"]
after_app_uninstall = ["white_label.discovery.on_app_uninstalled"]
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
