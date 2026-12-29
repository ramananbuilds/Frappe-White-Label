"""Frappe HR / HRMS adapter (Desk + standalone Vue PWA frontend)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="hrms",
	display_label="HR",
	adapter_kind="hybrid",
	support_level="full",
	frontend_framework="vue",
	supported_versions=">=15.0.0,<17.0.0",
	required_apps=("frappe", "erpnext"),
	route_prefix="/hrms",
	home_route="/hrms",
	public_route_patterns=("/jobs",),
	manifest_supported=True,
	service_worker_path="/assets/hrms/frontend/sw.js",
	upstream_logo_paths=("/assets/hrms/images/frappe-hr-logo.svg",),
	upstream_logo_prefixes=("/assets/hrms/",),
	apple_splash_prefixes=("/assets/hrms/frontend/manifest/apple-splash-",),
	label_aliases=("hr", "frappe hr", "hrms"),
	spa_defaults={
		"route_prefix": "/hrms",
		"hide_about": ["[data-modal='about']"],
		"hide_help": ["a[href*='docs.frappe.io/hr']", "a[href*='frappe.io/hr']"],
		"hide_onboarding": [".onboarding", ".driver-popover"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": ["img[src*='/hrms/images/frappe-hr-logo']"],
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
		"pdf_branding": True,
		"setup_wizard_scrub": False,
		"promo_cards": False,
		"telemetry_toggle": False,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Preserve employee payroll records, leave requests, attendance logs, and expense claims.",
	),
	limitations=(
		"Web PWA manifest/icons are branded; independently distributed native mobile binaries require separate app builds.",
	),
)
