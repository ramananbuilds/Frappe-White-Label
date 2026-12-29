"""Frappe CRM adapter (standalone Vue SPA)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="crm",
	display_label="CRM",
	adapter_kind="spa",
	support_level="full",
	frontend_framework="vue",
	supported_versions=">=15.0.0,<17.0.0",
	required_apps=("frappe",),
	route_prefix="/crm",
	home_route="/crm",
	public_route_patterns=("/crm_form",),
	manifest_supported=True,
	service_worker_path="/assets/crm/frontend/sw.js",
	upstream_logo_paths=("/assets/crm/images/logo.svg",),
	upstream_logo_prefixes=("/assets/crm/images/logo",),
	apple_splash_prefixes=("/assets/crm/frontend/manifest/apple-splash-",),
	inline_svg_viewboxes=("0 0 300 300",),
	native_brand_target={
		"doctype": "FCRM Settings",
		"fields": {
			"brand_name": "custom_title",
			"brand_logo": "custom_logo",
			"favicon": "custom_favicon",
		},
	},
	label_aliases=("crm", "frappe crm"),
	spa_defaults={
		"route_prefix": "/crm",
		"hide_about": ["[data-modal='about']"],
		"hide_help": [
			"a[href*='docs.frappecrm.com']",
			"a[href*='docs.frappe.io/crm']",
			"a[href*='frappe.io/crm']",
			"button[title='Help']",
		],
		"hide_onboarding": [".onboarding", ".onboarding-tour", ".driver-popover", "[data-onboarding]"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": ["img[src*='/crm/images/logo.svg']", "img[src*='/crm/images/logo.png']"],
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
		"promo_cards": True,
		"telemetry_toggle": True,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Keep legitimate email providers (Gmail, Outlook, Yahoo, SendGrid, Custom) intact.",
		"Never alter lead, contact, organization, deal, or call log records.",
	),
)
