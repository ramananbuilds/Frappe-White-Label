"""Frappe Wiki adapter (supporting app, v3 /wiki-app/ Vue SPA + published docs)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="wiki",
	display_label="Wiki",
	adapter_kind="hybrid",
	support_level="full",
	frontend_framework="vue",
	supported_versions=">=3.0.0",
	required_apps=("frappe",),
	route_prefix="/wiki-app",
	home_route="/wiki-app",
	public_route_patterns=("/docs",),
	manifest_supported=True,
	upstream_logo_paths=(
		"/assets/wiki/images/frappe-wiki-logo.svg",
		"/assets/wiki/images/frappe-wiki-favicon.png",
	),
	upstream_logo_prefixes=("/assets/wiki/images/",),
	label_aliases=("wiki", "frappe wiki"),
	spa_defaults={
		"route_prefix": "/wiki-app",
		"hide_about": ["[data-modal='about']"],
		"hide_help": ["a[href*='docs.frappe.io/wiki']"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [
			"img[src*='/wiki/images/frappe-wiki-logo']",
			"img[src*='/wiki/images/frappe-wiki-favicon']",
		],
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
		"setup_wizard_scrub": False,
		"promo_cards": False,
		"telemetry_toggle": False,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Only rebrand untouched auto-seeded 'Welcome to Frappe Wiki' welcome page; never modify customer-authored Wiki documents.",
	),
	limitations=(
		"On native Pilot, CLI installation requires `python -m pilot.tasks.setup_nginx <bench>` so `/assets/wiki/` serves correctly.",
	),
)
