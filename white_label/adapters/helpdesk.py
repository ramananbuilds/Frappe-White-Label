"""Frappe Helpdesk adapter (standalone Vue SPA + customer portal)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="helpdesk",
	display_label="Helpdesk",
	adapter_kind="spa",
	support_level="full",
	frontend_framework="vue",
	supported_versions=">=15.0.0,<17.0.0",
	required_apps=("frappe", "telephony"),
	route_prefix="/helpdesk",
	home_route="/helpdesk",
	public_route_patterns=("/helpdesk/kb", "/helpdesk/my-tickets"),
	manifest_supported=True,
	service_worker_path="/assets/helpdesk/desk/sw.js",
	upstream_logo_paths=("/assets/helpdesk/desk/favicon.svg",),
	upstream_logo_prefixes=("/assets/helpdesk/desk/",),
	apple_splash_prefixes=("/assets/helpdesk/desk/manifest/apple-splash-",),
	inline_svg_viewboxes=("0 0 118 118",),
	native_brand_target={
		"doctype": "HD Settings",
		"fields": {
			"brand_name": "custom_title",
			"brand_logo": "custom_logo",
			"favicon": "custom_favicon",
		},
	},
	label_aliases=("helpdesk", "frappe helpdesk"),
	spa_defaults={
		"route_prefix": "/helpdesk",
		"hide_about": ["[data-modal='about']"],
		"hide_help": [
			"a[href*='docs.frappehelpdesk.com']",
			"a[href*='docs.frappe.io/helpdesk']",
			"a[href*='frappe.io/helpdesk']",
		],
		"hide_onboarding": [".onboarding", ".driver-popover"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": ["img[src*='/helpdesk/desk/favicon.svg']"],
	},
	capabilities={
		"app_switcher": True,
		"browser_title": True,
		"favicon": True,
		"manifest": True,
		"sidebar_logo": True,
		"login_branding": True,
		"dark_mode": True,
		"email_branding": True,
		"pdf_branding": False,
		"setup_wizard_scrub": True,
		"promo_cards": False,
		"telemetry_toggle": True,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Never auto-enable telemetry or hide mandatory consent dialogs.",
		"Preserve ticket descriptions, customer replies, SLAs, and KB articles.",
	),
)
