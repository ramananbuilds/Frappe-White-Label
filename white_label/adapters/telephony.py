"""Frappe Telephony supporting application adapter."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="telephony",
	display_label="Telephony",
	adapter_kind="supporting",
	support_level="desk_only",
	frontend_framework="none",
	supported_versions=">=0.0.1",
	required_apps=("frappe",),
	label_aliases=("telephony", "frappe telephony"),
	capabilities={
		"app_switcher": False,
		"browser_title": False,
		"favicon": False,
		"manifest": False,
		"sidebar_logo": False,
		"login_branding": False,
		"dark_mode": False,
		"email_branding": False,
		"pdf_branding": False,
		"setup_wizard_scrub": False,
		"promo_cards": False,
		"telemetry_toggle": False,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Preserve call logs, telephony provider credentials, and webhook endpoints.",
		"Keep supporting dependency hidden from customer product launcher unless explicitly enabled.",
	),
)
