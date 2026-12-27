from __future__ import annotations

import frappe

from white_label.api.apps import sync_installed_apps
from white_label.boot import clear_cache

# Keep defaults conservative and customer-agnostic: never hardcode a specific
# tenant brand name or replace vendor domains with empty strings.
def _default_text_replacements(brand_name: str | None) -> list[dict]:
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
	sync_installed_apps()
	clear_cache()


def after_migrate() -> None:
	sync_installed_apps()
	_generate_asset_derivatives()
	_sync_navbar_logo()
	clear_cache()


def _generate_asset_derivatives() -> None:
	try:
		from white_label.utils.image_optimize import generate_all_derivatives

		generate_all_derivatives()
	except Exception:
		pass


def _sync_navbar_logo() -> None:
	try:
		s = frappe.get_doc("White Label Settings")
		if hasattr(s, "_sync_navbar_app_logo"):
			s._sync_navbar_app_logo()
	except Exception:
		pass


def before_uninstall() -> None:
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
