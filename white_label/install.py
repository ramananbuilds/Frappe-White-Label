from __future__ import annotations

import frappe

from white_label.api.apps import _sync_installed_apps_internal
from white_label.boot import clear_cache


def _default_text_replacements(brand_name: str | None) -> list[dict]:
	"""Customer-agnostic default text replacement rules.

	Never hardcodes any specific company/tenant name (such as BizSmith) and
	never replaces vendor domains with empty strings.
	"""
	brand = (brand_name or "").strip()
	rows: list[dict] = [
		{"find": "Frappe Helpdesk", "replace": "Helpdesk", "whole_word": 0, "case_sensitive": 1, "enabled": 1},
		{"find": "Frappe CRM", "replace": "CRM", "whole_word": 0, "case_sensitive": 1, "enabled": 1},
		{"find": "Frappe HR", "replace": "HR", "whole_word": 0, "case_sensitive": 1, "enabled": 1},
	]
	if brand:
		rows.extend([
			{"find": "Frappe Framework", "replace": brand, "whole_word": 0, "case_sensitive": 1, "enabled": 1},
			{"find": "Frappe Cloud", "replace": f"{brand} Cloud", "whole_word": 0, "case_sensitive": 1, "enabled": 1},
			{"find": "Frappe Technologies", "replace": brand, "whole_word": 0, "case_sensitive": 1, "enabled": 1},
			{"find": "ERPNext", "replace": brand, "whole_word": 1, "case_sensitive": 1, "enabled": 1},
		])
	return rows


# Backward-compatible constant with zero hardcoded customer identities.
DEFAULT_TEXT_REPLACEMENTS: list[dict] = _default_text_replacements(None)

DEFAULT_BLOCKED_URLS: list[dict] = [
	{"pattern": "frappe.io", "match_type": "host", "action": "remove", "enabled": 1, "label": "Frappe homepage / support"},
	{"pattern": "frappeframework.com", "match_type": "host", "action": "remove", "enabled": 1, "label": "Frappe docs"},
	{"pattern": "frappecloud.com", "match_type": "host", "action": "remove", "enabled": 1, "label": "Frappe Cloud"},
	{"pattern": "erpnext.com", "match_type": "host", "action": "remove", "enabled": 1, "label": "ERPNext marketing site"},
	{"pattern": "docs.erpnext.com", "match_type": "host", "action": "remove", "enabled": 1, "label": "ERPNext docs"},
	{"pattern": "discuss.frappe.io", "match_type": "host", "action": "remove", "enabled": 1, "label": "Frappe forum"},
	{"pattern": "github.com/frappe", "match_type": "contains", "action": "remove", "enabled": 1, "label": "Frappe GitHub"},
	{"pattern": "x.com/frappetech", "match_type": "contains", "action": "remove", "enabled": 1},
	{"pattern": "twitter.com/frappetech", "match_type": "contains", "action": "remove", "enabled": 1},
	{"pattern": "youtube.com/@frappetech", "match_type": "contains", "action": "remove", "enabled": 1},
	{"pattern": "linkedin.com/company/frappe-tech", "match_type": "contains", "action": "remove", "enabled": 1},
	{"pattern": "instagram.com/frappetech", "match_type": "contains", "action": "remove", "enabled": 1},
]


def after_install() -> None:
	_seed_settings()
	_sync_installed_apps_internal()
	_rebrand_default_wiki_welcome()
	_sync_otp_and_navbar()
	clear_cache()


def _rebrand_default_wiki_welcome() -> int:
	"""Selectively rebrand ONLY Wiki's untouched auto-seeded demo welcome document.

	Matches strictly `title == 'Welcome to Frappe Wiki'` AND unmodified seed
	content `'# Welcome to Frappe Wiki!'`. Never touches customer-edited or
	custom-authored Wiki pages. Returns count updated.
	"""
	try:
		if not frappe.db.exists("DocType", "Wiki Document"):
			return 0
		s = frappe.get_cached_doc("White Label Settings")
		if not s.enabled:
			return 0
		brand = (getattr(s, "product_name", None) or getattr(s, "brand_name", None) or "").strip()
		if not brand:
			return 0
		rows = frappe.get_all(
			"Wiki Document",
			filters={"title": "Welcome to Frappe Wiki"},
			fields=["name", "content"],
		)
		updated = 0
		for row in rows:
			if (row.get("content") or "").strip() == "# Welcome to Frappe Wiki!":
				new_title = f"Welcome to {brand}"
				frappe.db.set_value(
					"Wiki Document",
					row["name"],
					{"title": new_title, "content": f"# {new_title}!"},
					update_modified=False,
				)
				updated += 1
		return updated
	except Exception:
		return 0


def after_migrate() -> None:
	_sync_installed_apps_internal()
	_migrate_new_defaults()
	_rebrand_default_wiki_welcome()
	_generate_asset_derivatives()
	_sync_otp_and_navbar()
	clear_cache()


def _migrate_new_defaults() -> None:
	"""Apply defaults for newly introduced fields ONLY when not explicitly opted out.

	Distinguishes missing/legacy migrated zero from intentional admin opt-out using
	`wl:promo_explicit_opt_out` (set when an admin saves `hide_promotional_integrations=0`).
	"""
	try:
		if frappe.db.get_default("wl:migrated_hide_promos_v1") == "1":
			return
		if frappe.db.get_default("wl:promo_explicit_opt_out") != "1":
			cur = frappe.db.get_single_value("White Label Settings", "hide_promotional_integrations")
			if cur in (None, "", 0, "0"):
				frappe.db.set_single_value(
					"White Label Settings",
					"hide_promotional_integrations",
					1,
					update_modified=False,
				)
		frappe.db.set_default("wl:migrated_hide_promos_v1", "1")
	except Exception:
		pass


def _generate_asset_derivatives() -> None:
	try:
		from white_label.utils.image_optimize import generate_all_derivatives

		generate_all_derivatives()
	except Exception:
		pass


def _sync_otp_and_navbar() -> None:
	try:
		s = frappe.get_doc("White Label Settings")
		if s.enabled:
			if hasattr(s, "_sync_navbar_app_logo"):
				s._sync_navbar_app_logo()
			if hasattr(s, "_sync_otp_issuer"):
				s._sync_otp_issuer()
		elif hasattr(s, "restore_persistent_settings"):
			s.restore_persistent_settings()
	except Exception:
		pass


def before_uninstall() -> None:
	try:
		s = frappe.get_doc("White Label Settings")
		if hasattr(s, "restore_persistent_settings"):
			s.restore_persistent_settings()
	except Exception:
		pass
	clear_cache()


def _seed_settings() -> None:
	settings = frappe.get_doc("White Label Settings")

	if not settings.global_text_replacements:
		for row in _default_text_replacements(getattr(settings, "brand_name", None)):
			settings.append("global_text_replacements", row)

	if not settings.blocked_url_patterns:
		for row in DEFAULT_BLOCKED_URLS:
			settings.append("blocked_url_patterns", row)

	if settings.is_new() or settings.has_value_changed("global_text_replacements") or settings.has_value_changed("blocked_url_patterns"):
		settings.save(ignore_permissions=True)
