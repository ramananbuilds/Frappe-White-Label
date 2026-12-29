"""ERPNext Desk application adapter."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="erpnext",
	display_label="ERP",
	adapter_kind="desk",
	support_level="full",
	frontend_framework="frappe_desk",
	supported_versions=">=15.0.0,<17.0.0",
	required_apps=("frappe",),
	home_route="/desk",
	public_route_patterns=("/all-products", "/shop-by-category", "/book-appointment"),
	upstream_logo_paths=("/assets/erpnext/images/erpnext-logo.svg",),
	upstream_logo_prefixes=("/assets/erpnext/",),
	label_aliases=("erp", "erpnext"),
	capabilities={
		"app_switcher": True,
		"browser_title": True,
		"favicon": True,
		"manifest": False,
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
		"Never alter accounting data, GL entries, tax identifiers, or Company legal names.",
		"Preserve customer-authored quotations, invoices, and email prose.",
	),
)
