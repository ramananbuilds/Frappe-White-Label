"""Frappe Insights adapter (v3 standalone Vue SPA + Desk islands)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="insights",
	display_label="Insights",
	adapter_kind="hybrid",
	support_level="partial",
	frontend_framework="vue",
	supported_versions=">=15.0.0,<18.0.0",
	required_apps=("frappe",),
	route_prefix="/insights",
	home_route="/insights",
	public_route_patterns=("/insights/public", "/insights/shared"),
	manifest_supported=True,
	upstream_logo_paths=("/assets/insights/frontend/insights-logo.png",),
	upstream_logo_prefixes=("/assets/insights/frontend/insights-logo", "/assets/insights/images/"),
	label_aliases=("insights", "frappe insights", "intelligence", "bi"),
	spa_defaults={
		"route_prefix": "/insights",
		"hide_about": ["[data-modal='about']"],
		"hide_help": [
			"a[href*='docs.frappeinsights.com']",
			"a[href*='docs.frappe.io/insights']",
			"a[href*='frappe.io/insights']",
		],
		"hide_onboarding": [".onboarding", ".driver-popover"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [
			"img[src*='/insights/frontend/insights-logo']",
			"img[src*='/insights/'][src*='logo']",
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
		"Never rewrite SQL queries, CodeMirror editors, query results, or customer-named dashboards/charts.",
		"Never expand data-source permissions or expose internal DB connection info on public/shared dashboards.",
	),
	limitations=(
		"Live browser verification on v3.52.2 requires local bench with heavy deps (duckdb, pandas, ibis-framework, SQLAlchemy).",
		"Custom mount path via site_config `insights_path` requires matching App Branding Config `spa_route_prefix`.",
	),
)
