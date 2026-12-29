"""Frappe Framework core adapter."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="frappe",
	display_label="Workspace",
	adapter_kind="desk",
	support_level="full",
	frontend_framework="frappe_desk",
	supported_versions=">=15.0.0,<17.0.0",
	home_route="/desk",
	public_route_patterns=("/login", "/signup", "/update-password", "/forgot-password", "/reset-password"),
	manifest_supported=False,
	upstream_logo_paths=(
		"/assets/frappe/images/framework.png",
		"/assets/frappe/images/frappe-framework-logo.svg",
		"/assets/helpdesk/desk/desk.png",
	),
	upstream_logo_prefixes=("/assets/frappe/",),
	label_aliases=("framework", "frappe framework", "desk"),
	capabilities={
		"app_switcher": True,
		"browser_title": True,
		"favicon": True,
		"manifest": True,
		"sidebar_logo": True,
		"login_branding": True,
		"dark_mode": True,
		"email_branding": True,
		"pdf_branding": True,
		"setup_wizard_scrub": False,
		"promo_cards": False,
		"telemetry_toggle": False,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Never spoof setup_complete or bypass mandatory initial setup.",
		"Preserve open-source license notices, emails, URLs, and reset tokens.",
	),
)
