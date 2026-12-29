"""Frappe Lending adapter (native Desk app built on ERPNext)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="lending",
	display_label="Lending",
	adapter_kind="desk",
	support_level="desk_only",
	frontend_framework="frappe_desk",
	supported_versions=">=16.0.0,<17.0.0",
	required_apps=("frappe", "erpnext"),
	home_route="/app/lending",
	upstream_logo_paths=("/assets/lending/images/frappe-lending-logo.svg",),
	upstream_logo_prefixes=("/assets/lending/images/",),
	label_aliases=("lending", "frappe lending"),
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
		"Never alter interest calculations, GL entries, repayment schedules, or regulatory disclosures.",
		"Never alter audit-trail DocTypes: Loan Balance Adjustment, Loan Disbursement, Loan Interest Accrual, Loan Refund, Loan Repayment, Loan Write Off.",
		"Preserve lender legal identities, sanction terms, signed agreements, and account statements.",
	),
	limitations=(
		"Uses native Frappe Desk UI (no separate SPA frontend).",
		"Requires ERPNext >=16.0.0,<17.0.0.",
	),
)
