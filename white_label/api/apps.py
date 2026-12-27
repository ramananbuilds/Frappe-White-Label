from __future__ import annotations

import frappe

from white_label.boot import _get_bootinfo_payload, clear_cache
from white_label.spa_defaults import get_defaults as get_spa_defaults
from white_label.utils.assets import DEFAULT_FALLBACK_LOGO, normalize_logo_url, safe_public_asset_url


def get_app_meta(app: str) -> dict:
	# frappe.get_hooks(key, app_name=app) returns the value declared in that
	# specific app's hooks.py.
	def _first(key: str, default: str | None = None) -> str | None:
		values = frappe.get_hooks(key, app_name=app) or []
		if isinstance(values, list) and values:
			return values[0]
		if isinstance(values, str):
			return values
		return default

	return {
		"app_name": app,
		"title": _first("app_title", app),
		"publisher": _first("app_publisher"),
		"description": _first("app_description"),
		"logo_url": _first("app_logo_url"),
		"home": _first("app_home", f"/app/{app}"),
		"license": _first("app_license"),
	}


@frappe.whitelist()
def get_apps() -> list[dict]:
	"""Override for `frappe.apps.get_apps` so CRM & Helpdesk switchers render branded metadata.

	Preserves upstream permission checks (`has_permission`) and setup-wizard
	filtering. When White Label is disabled, returns the upstream list unchanged.
	"""
	from frappe.apps import get_apps as upstream_get_apps

	apps = upstream_get_apps()
	payload = _get_bootinfo_payload() or {}
	if not payload.get("enabled"):
		return apps

	apps_cfg = payload.get("apps") or {}
	global_logo = safe_public_asset_url((payload.get("assets") or {}).get("logo"), fallback=DEFAULT_FALLBACK_LOGO)
	branded: list[dict] = []

	for item in apps or []:
		if not isinstance(item, dict):
			branded.append(item)
			continue
		try:
			app_name = item.get("name")
			cfg = apps_cfg.get(app_name) if isinstance(app_name, str) and app_name else None
			entry = dict(item)
			if isinstance(cfg, dict) and cfg.get("is_active"):
				if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
					continue
				if cfg.get("custom_title"):
					entry["title"] = cfg["custom_title"]
				custom_logo = safe_public_asset_url(cfg.get("custom_logo"))
				entry["logo"] = custom_logo or global_logo
				if cfg.get("custom_home_route"):
					entry["route"] = cfg["custom_home_route"]
			else:
				raw_logo = normalize_logo_url(entry.get("logo"))
				if not raw_logo or raw_logo.startswith(("/assets/frappe/", "/assets/erpnext/", "/assets/hrms/", "/assets/crm/images/logo", "/assets/helpdesk/desk/")):
					entry["logo"] = global_logo
				elif not isinstance(entry.get("logo"), str):
					entry["logo"] = raw_logo
			branded.append(entry)
		except Exception:
			branded.append(item)

	return branded


@frappe.whitelist()
def list_installed_apps() -> list[dict]:
	frappe.only_for("System Manager")
	return [get_app_meta(a) for a in frappe.get_installed_apps()]


@frappe.whitelist()
def sync_installed_apps() -> dict:
	# Rows for uninstalled apps are intentionally kept so reinstalling
	# preserves whatever branding the admin had configured.
	created: list[str] = []
	updated: list[str] = []

	existing = {
		d.app_name: d.name
		for d in frappe.get_all("App Branding Config", fields=["name", "app_name"])
	}

	for app in frappe.get_installed_apps():
		meta = get_app_meta(app)
		spa_defaults = get_spa_defaults(app)
		if app not in existing:
			doc = frappe.new_doc("App Branding Config")
			doc.app_name = app
			doc.original_title = meta["title"]
			doc.is_active = 0  # opt-in per app
			_apply_spa_defaults(doc, spa_defaults)
			doc.insert(ignore_permissions=True)
			created.append(app)
		else:
			row = frappe.get_doc("App Branding Config", existing[app])
			dirty = False
			if row.original_title != meta["title"]:
				row.original_title = meta["title"]
				dirty = True
			# Fill blank SPA fields with current defaults; never overwrite
			# values the admin has set.
			if spa_defaults and _apply_spa_defaults(row, spa_defaults, only_blanks=True):
				dirty = True
			if dirty:
				row.save(ignore_permissions=True)
				updated.append(app)

	frappe.db.commit()
	clear_cache()
	return {"created": created, "updated": updated, "total_installed": len(frappe.get_installed_apps())}


def _apply_spa_defaults(doc, defaults: dict | None, only_blanks: bool = False) -> bool:
	# Returns True if any field was written.
	# only_blanks=True preserves admin-set values during migrations.
	if not defaults:
		return False

	field_map = {
		"is_spa": True,
		"spa_route_prefix": defaults.get("route_prefix"),
		"spa_inject_bundle": True,
		"spa_hide_about_selectors": "\n".join(defaults.get("hide_about") or []),
		"spa_hide_help_selectors": "\n".join(defaults.get("hide_help") or []),
		"spa_hide_onboarding_selectors": "\n".join(defaults.get("hide_onboarding") or []),
		"spa_hide_extra_selectors": "\n".join(defaults.get("hide_extra") or []),
		"spa_logo_replace_selectors": "\n".join(defaults.get("logo_replace") or []),
	}
	changed = False
	for field, value in field_map.items():
		if value in (None, ""):
			continue
		current = doc.get(field)
		if only_blanks and current not in (None, "", 0):
			continue
		if current != value:
			doc.set(field, value)
			changed = True
	return changed
