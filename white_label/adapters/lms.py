"""Frappe Learning / LMS adapter (v16 Vue 3 SPA + public portal/certificates)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="lms",
	display_label="Learning",
	adapter_kind="hybrid",
	support_level="partial",
	frontend_framework="vue",
	supported_versions=">=16.0.0,<17.0.0",
	required_apps=("frappe", "payments"),
	route_prefix="/lms",
	home_route="/lms",
	public_route_patterns=("/lms/courses", "/lms/batches", "/lms/job-openings", "/courses"),
	manifest_supported=True,
	upstream_logo_paths=(
		"/assets/lms/frontend/learning.svg",
		"/assets/lms/images/lms-logo.png",
	),
	upstream_logo_prefixes=("/assets/lms/frontend/learning", "/assets/lms/images/lms-logo"),
	apple_splash_prefixes=("public/manifest/apple-splash-", "/assets/lms/frontend/manifest/apple-splash-"),
	label_aliases=("lms", "frappe_lms", "frappe lms", "learning", "frappe learning"),
	spa_defaults={
		"route_prefix": "/lms",
		"hide_about": ["[data-modal='about']"],
		"hide_help": [
			"a[href*='docs.frappe.io/learning']",
			"a[href*='frappe.io/learning']",
		],
		"hide_onboarding": [".onboarding", ".driver-popover"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [
			"img[src*='/assets/lms/frontend/learning']",
			"img[src*='/assets/lms/images/lms-logo']",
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
		"pdf_branding": True,
		"setup_wizard_scrub": False,
		"promo_cards": False,
		"telemetry_toggle": False,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Never alter instructor-authored course titles, lessons, EditorJS blocks, quizzes, assignments, or student submissions.",
		"Never alter certificate recipient names, issuer identities, credential IDs, or verification links on `/courses/<course>/<cert_id>`.",
	),
	limitations=(
		"Requires `frappe/payments` plus OS packages `libxml2-dev`, `libxslt1-dev` and `cairocffi==1.5.1`.",
		"Note: `lms/hooks.py` declares `app_name = 'frappe_lms'` while the Frappe bench module key is `'lms'`.",
		"No `version-16` branch exists upstream; v16.8.0 tags live on `main` / `main-hotfix`.",
	),
)
