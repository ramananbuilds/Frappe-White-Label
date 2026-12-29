"""Generic fallback adapter for unknown or future Frappe applications."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec


def build_generic_adapter(app_name: str, *, display_label: str | None = None) -> AppAdapterSpec:
	"""Construct a safe generic fallback adapter without claiming SPA coverage."""
	clean = (app_name or "unknown").strip().lower()
	label = (display_label or "").strip() or clean.replace("_", " ").replace("-", " ").title()
	return AppAdapterSpec(
		app_name=clean,
		display_label=label,
		adapter_kind="generic",
		support_level="generic_fallback",
		frontend_framework="unknown",
		supported_versions="*",
		home_route=f"/app/{clean}",
		label_aliases=(clean, label.lower()),
		capabilities={
			"app_switcher": True,
			"browser_title": True,
			"favicon": True,
			"manifest": False,
			"sidebar_logo": True,
			"login_branding": True,
			"dark_mode": True,
			"email_branding": False,
			"pdf_branding": False,
			"setup_wizard_scrub": False,
			"promo_cards": False,
			"telemetry_toggle": False,
			"native_mobile_app": False,
		},
		protected_content_notes=(
			"Unknown application: applies only shared Desk title/icon/switcher metadata safely.",
		),
		limitations=(
			"No dedicated frontend adapter registered; standalone SPA chrome is not automatically modified.",
		),
	)
