"""Automatic site-scoped application discovery and idempotent reconciliation.

Handles:
- Installing another supported app AFTER White Label (`after_app_install` hook)
- Uninstalling an app (`after_app_uninstall` hook) without losing recoverable explicit config
- Reinstalling an app (restores prior row without duplicating or overwriting explicit opt-outs)
- Applying pending branding profile defaults (`wl:pending_profile_defaults`) strictly to blank fields
- Safe manual reconciliation recovery trigger for System Managers
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import frappe

from white_label.adapters.registry import get_adapter
from white_label.boot import clear_cache

PENDING_DEFAULTS_KEY = "wl:pending_profile_defaults"
DISCOVERY_STATE_KEY = "wl:discovery_state"

_ALLOWED_PENDING_FIELDS = (
	"is_active",
	"custom_title",
	"custom_publisher",
	"custom_description",
	"custom_logo",
	"custom_favicon",
	"custom_home_route",
	"hide_about",
	"hide_help",
	"hide_setup_wizard",
	"hide_onboarding_tours",
	"hide_module_in_apps_screen",
	"hide_in_navbar",
	"is_spa",
	"spa_route_prefix",
	"spa_inject_bundle",
	"spa_hide_about_selectors",
	"spa_hide_help_selectors",
	"spa_hide_onboarding_selectors",
	"spa_hide_extra_selectors",
	"spa_logo_replace_selectors",
)


def _load_json_default(key: str, default):
	try:
		raw = frappe.db.get_default(key)
		if not raw:
			return default
		return json.loads(raw) if isinstance(raw, str) else raw
	except Exception:
		return default


def _save_json_default(key: str, value) -> None:
	try:
		frappe.db.set_default(key, json.dumps(value, sort_keys=True))
	except Exception:
		pass


def get_pending_profile_defaults() -> dict[str, dict]:
	data = _load_json_default(PENDING_DEFAULTS_KEY, {})
	return data if isinstance(data, dict) else {}


def set_pending_profile_defaults(defaults: dict[str, dict]) -> None:
	clean: dict[str, dict] = {}
	for app_name, cfg in (defaults or {}).items():
		if not isinstance(cfg, dict):
			continue
		filtered = {k: v for k, v in cfg.items() if k in _ALLOWED_PENDING_FIELDS}
		if filtered:
			clean[str(app_name).strip().lower()] = filtered
	_save_json_default(PENDING_DEFAULTS_KEY, clean)


def get_discovery_state() -> dict:
	data = _load_json_default(DISCOVERY_STATE_KEY, {})
	return data if isinstance(data, dict) else {}


def _apply_pending_to_doc(doc, pending_cfg: dict, *, only_blanks: bool = True) -> bool:
	"""Apply stored profile defaults for a newly installed app without clobbering admin values."""
	if not pending_cfg or not isinstance(pending_cfg, dict):
		return False
	changed = False
	for field, val in pending_cfg.items():
		if field not in _ALLOWED_PENDING_FIELDS or val in (None, ""):
			continue
		if field == "is_active":
			# Only auto-activate on fresh creation or when not explicitly configured
			if only_blanks and getattr(doc, "_wl_existing_row", False):
				continue
			if int(bool(doc.get(field))) != int(bool(val)):
				doc.set(field, int(bool(val)))
				changed = True
			continue
		cur = doc.get(field)
		if only_blanks and cur not in (None, "", 0):
			continue
		if cur != val:
			doc.set(field, val)
			changed = True
	return changed


def _apply_spa_defaults(doc, defaults: dict | None, only_blanks: bool = False) -> bool:
	if not defaults:
		return False
	field_map = {
		"is_spa": 1,
		"spa_route_prefix": defaults.get("route_prefix"),
		"spa_inject_bundle": 1,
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


def _get_app_meta(app: str) -> dict:
	def _first(key: str, default: str | None = None) -> str | None:
		try:
			values = frappe.get_hooks(key, app_name=app) or []
		except Exception:
			values = []
		if isinstance(values, list) and values:
			return values[0]
		if isinstance(values, str):
			return values
		return default

	adapter = get_adapter(app)
	return {
		"app_name": app,
		"title": _first("app_title", adapter.display_label or app),
		"publisher": _first("app_publisher"),
		"description": _first("app_description"),
		"logo_url": _first("app_logo_url"),
		"home": _first("app_home", adapter.home_route or f"/app/{app}"),
		"license": _first("app_license"),
	}


def reconcile_site_apps(*, trigger: str = "manual", target_app: str | None = None, commit: bool = True) -> dict:
	"""Idempotently reconcile `App Branding Config` rows with site `frappe.get_installed_apps()`.

	- Creates missing rows for newly installed apps (including generic fallback for unknown apps).
	- Applies stored pending profile defaults strictly to new/blank fields.
	- Preserves rows for uninstalled apps as inactive recovery snapshots (never exposed in bootinfo).
	- Invalidates site-scoped caches.
	"""
	installed = list(frappe.get_installed_apps() or [])
	installed_set = set(installed)
	pending_map = get_pending_profile_defaults()

	created: list[str] = []
	updated: list[str] = []
	applied_pending: list[str] = []

	existing = {
		d.app_name: d.name
		for d in frappe.get_all("App Branding Config", fields=["name", "app_name"])
	}

	uninstalled_preserved = sorted(app for app in existing if app not in installed_set)

	for app in installed:
		if target_app and app != target_app and app in existing:
			continue
		meta = _get_app_meta(app)
		adapter = get_adapter(app)
		pending_cfg = pending_map.get(app.lower())

		if app not in existing:
			doc = frappe.new_doc("App Branding Config")
			doc.app_name = app
			doc.original_title = meta["title"]
			doc.is_active = 0  # opt-in per app unless pending profile supplies default
			doc._wl_existing_row = False
			_apply_spa_defaults(doc, adapter.spa_defaults or None, only_blanks=False)
			if pending_cfg and _apply_pending_to_doc(doc, pending_cfg, only_blanks=False):
				applied_pending.append(app)
			doc.insert(ignore_permissions=True)
			created.append(app)
		else:
			row = frappe.get_doc("App Branding Config", existing[app])
			row._wl_existing_row = True
			dirty = False
			if row.original_title != meta["title"]:
				row.original_title = meta["title"]
				dirty = True
			if adapter.spa_defaults and _apply_spa_defaults(row, adapter.spa_defaults, only_blanks=True):
				dirty = True
			if pending_cfg and _apply_pending_to_doc(row, pending_cfg, only_blanks=True):
				applied_pending.append(app)
				dirty = True
			if dirty:
				row.save(ignore_permissions=True)
				updated.append(app)

	state = {
		"last_reconciled_at": datetime.now(timezone.utc).isoformat(),
		"last_trigger": trigger,
		"installed_count": len(installed),
		"created": created,
		"updated": updated,
		"applied_pending_defaults": applied_pending,
		"uninstalled_preserved": uninstalled_preserved,
	}
	_save_json_default(DISCOVERY_STATE_KEY, state)
	if commit:
		try:
			frappe.db.commit()
		except Exception:
			pass
	clear_cache()
	return {
		"created": created,
		"updated": updated,
		"applied_pending_defaults": applied_pending,
		"uninstalled_preserved": uninstalled_preserved,
		"total_installed": len(installed),
		"trigger": trigger,
	}


def on_app_installed(app_name: str | None = None) -> None:
	"""Frappe `after_app_install` hook: automatically reconcile branding on new app install."""
	try:
		reconcile_site_apps(trigger="after_app_install", target_app=app_name, commit=False)
	except Exception:
		try:
			frappe.log_error(title=f"white_label.discovery.on_app_installed failed ({app_name!r})")
		except Exception:
			pass


def on_app_uninstalled(app_name: str | None = None) -> None:
	"""Frappe `after_app_uninstall` hook: clear active caches while preserving recoverable config."""
	try:
		reconcile_site_apps(trigger="after_app_uninstall", target_app=app_name, commit=False)
	except Exception:
		try:
			frappe.log_error(title=f"white_label.discovery.on_app_uninstalled failed ({app_name!r})")
		except Exception:
			pass
