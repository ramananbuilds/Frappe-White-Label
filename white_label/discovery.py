"""Automatic site-scoped application discovery and idempotent reconciliation.

Handles:
- Installing another supported app AFTER White Label (`after_app_install(app_name)`)
- Uninstalling an app (`after_app_uninstall(app_name)`) without losing recoverable explicit config
- Reinstalling an app (restores prior row without duplicating or overwriting explicit opt-outs)
- Applying pending branding profile defaults (`wl:pending_profile_defaults`) strictly to
  unconfigured/profile-managed fields while respecting explicit overrides, disabled (`0`),
  and cleared (`""`) states tracked in `wl:branding_field_meta`
- Observable error reporting (never silently swallowing failures)
"""
from __future__ import annotations

import json
import traceback
from datetime import datetime, timezone

import frappe

from white_label.adapters.registry import get_adapter
from white_label.boot import clear_cache
from white_label.inheritance import (
	STATE_DEFAULT,
	STATE_PROFILE,
	get_field_meta,
	is_protected_override,
	set_field_meta,
	set_field_state,
)

PENDING_DEFAULTS_KEY = "wl:pending_profile_defaults"
DISCOVERY_STATE_KEY = "wl:discovery_state"

_ALLOWED_PENDING_FIELDS = (
	"is_active",
	"custom_title",
	"custom_publisher",
	"custom_description",
	"custom_logo",
	"custom_dark_logo",
	"custom_square_icon",
	"custom_compact_symbol",
	"custom_dark_compact_symbol",
	"custom_favicon",
	"custom_pwa_icon",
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

_BOOL_FIELDS = frozenset({
	"is_active",
	"hide_about",
	"hide_help",
	"hide_setup_wizard",
	"hide_onboarding_tours",
	"hide_module_in_apps_screen",
	"hide_in_navbar",
	"is_spa",
	"spa_inject_bundle",
})


def _load_json_default(key: str, default):
	raw = frappe.db.get_default(key)
	if not raw:
		return default
	if isinstance(raw, (dict, list)):
		return raw
	return json.loads(raw)


def _save_json_default(key: str, value) -> None:
	frappe.db.set_default(key, json.dumps(value, sort_keys=True))


def get_pending_profile_defaults() -> dict[str, dict]:
	try:
		data = _load_json_default(PENDING_DEFAULTS_KEY, {})
		return data if isinstance(data, dict) else {}
	except Exception as exc:
		_log_error(f"white_label.discovery: corrupt pending defaults ({exc})")
		raise ValueError(f"Corrupt pending profile defaults: {exc}") from exc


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
	try:
		data = _load_json_default(DISCOVERY_STATE_KEY, {})
		return data if isinstance(data, dict) else {}
	except Exception:
		return {"error": "corrupt_discovery_state"}


def _log_error(title: str, message: str | None = None) -> None:
	try:
		frappe.log_error(title=title, message=message or traceback.format_exc())
	except TypeError:
		try:
			frappe.log_error(title=title)
		except Exception:
			pass
	except Exception:
		pass


def _apply_pending_to_doc(
	doc,
	pending_cfg: dict,
	field_meta: dict,
	*,
	is_existing: bool,
) -> tuple[bool, list[str]]:
	"""Apply stored profile defaults without overwriting explicit overrides, disabled (0), or cleared values."""
	if not pending_cfg or not isinstance(pending_cfg, dict):
		return False, []
	app_name = str(getattr(doc, "app_name", "") or "").lower()
	changed = False
	preserved: list[str] = []

	for field, val in pending_cfg.items():
		if field not in _ALLOWED_PENDING_FIELDS or val in (None, ""):
			continue
		cur = doc.get(field)
		if is_existing:
			# Reconciliation fills only blank/unset fields on existing rows; never
			# clobber explicit admin overrides, disabled (0), cleared (""), or even
			# directly-mutated values (upgrades happen explicitly via apply_profile).
			if is_protected_override(field_meta, "app", field, cur, app_name=app_name):
				preserved.append(field)
				continue
			if cur not in (None, ""):
				preserved.append(field)
				continue
		if field in _BOOL_FIELDS:
			norm_val = int(bool(val))
			if int(bool(cur)) != norm_val:
				doc.set(field, norm_val)
				set_field_state(field_meta, "app", field, STATE_PROFILE, app_name=app_name)
				changed = True
		elif cur != val:
			doc.set(field, val)
			set_field_state(field_meta, "app", field, STATE_PROFILE, app_name=app_name)
			changed = True
	return changed, preserved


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
		if only_blanks and current not in (None, ""):
			# Respect explicit 0 on bool flags (`spa_inject_bundle=0` opt-out!)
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
	"""Idempotently reconcile `App Branding Config` rows with site `frappe.get_installed_apps()`."""
	installed = list(frappe.get_installed_apps() or [])
	installed_set = set(installed)
	errors: list[dict] = []

	try:
		pending_map = get_pending_profile_defaults()
	except ValueError as exc:
		pending_map = {}
		errors.append({"app": "*", "error": str(exc)})

	field_meta = get_field_meta()
	meta_dirty = False
	created: list[str] = []
	updated: list[str] = []
	applied_pending: list[str] = []
	preserved_overrides: dict[str, list[str]] = {}

	existing = {
		d.app_name: d.name
		for d in frappe.get_all("App Branding Config", fields=["name", "app_name"])
	}
	uninstalled_preserved = sorted(app for app in existing if app not in installed_set)

	for app in installed:
		if target_app and app != target_app and app in existing:
			continue
		try:
			meta = _get_app_meta(app)
			adapter = get_adapter(app)
			pending_cfg = pending_map.get(app.lower())

			if app not in existing:
				doc = frappe.new_doc("App Branding Config")
				doc.app_name = app
				doc.original_title = meta["title"]
				doc.is_active = 0
				doc._wl_profile_apply = True
				_apply_spa_defaults(doc, adapter.spa_defaults or None, only_blanks=False)
				if pending_cfg:
					did_apply, _ = _apply_pending_to_doc(doc, pending_cfg, field_meta, is_existing=False)
					if did_apply:
						applied_pending.append(app)
						meta_dirty = True
				doc.insert(ignore_permissions=True)
				if "is_active" not in ((field_meta.get("apps") or {}).get(app.lower()) or {}):
					set_field_state(field_meta, "app", "is_active", STATE_DEFAULT, app_name=app.lower())
					meta_dirty = True
				created.append(app)
			else:
				row = frappe.get_doc("App Branding Config", existing[app])
				row._wl_profile_apply = True
				dirty = False
				if row.original_title != meta["title"]:
					row.original_title = meta["title"]
					dirty = True
				if adapter.spa_defaults and _apply_spa_defaults(row, adapter.spa_defaults, only_blanks=True):
					dirty = True
				if pending_cfg:
					did_apply, kept = _apply_pending_to_doc(row, pending_cfg, field_meta, is_existing=True)
					if kept:
						preserved_overrides[app] = kept
					if did_apply:
						applied_pending.append(app)
						meta_dirty = True
						dirty = True
				if dirty:
					row.save(ignore_permissions=True)
					updated.append(app)
		except Exception as exc:
			msg = f"{app}: {exc}"
			errors.append({"app": app, "error": str(exc)})
			_log_error(f"white_label.discovery: failed reconciling {app}", traceback.format_exc())
			# Keep processing remaining apps, but report failure explicitly!
			_ = msg

	if meta_dirty:
		set_field_meta(field_meta)

	state = {
		"last_reconciled_at": datetime.now(timezone.utc).isoformat(),
		"last_trigger": trigger,
		"installed_count": len(installed),
		"created": created,
		"updated": updated,
		"applied_pending_defaults": applied_pending,
		"uninstalled_preserved": uninstalled_preserved,
		"errors": errors,
	}
	_save_json_default(DISCOVERY_STATE_KEY, state)
	if commit:
		try:
			frappe.db.commit()
		except Exception as exc:
			errors.append({"app": "*", "error": f"commit_failed: {exc}"})
			_log_error("white_label.discovery: commit failed")
	clear_cache()
	return {
		"created": created,
		"updated": updated,
		"applied_pending_defaults": applied_pending,
		"preserved_overrides": preserved_overrides,
		"uninstalled_preserved": uninstalled_preserved,
		"total_installed": len(installed),
		"trigger": trigger,
		"errors": errors,
	}


def on_app_installed(app_name: str | None = None) -> dict:
	"""Frappe `after_app_install(app_name)` hook."""
	try:
		return reconcile_site_apps(trigger="after_app_install", target_app=app_name, commit=False)
	except Exception as exc:
		_log_error(f"white_label.discovery.on_app_installed failed ({app_name!r})")
		return {"created": [], "updated": [], "errors": [{"app": app_name or "*", "error": str(exc)}]}


def on_app_uninstalled(app_name: str | None = None) -> dict:
	"""Frappe `after_app_uninstall(app_name)` hook."""
	try:
		return reconcile_site_apps(trigger="after_app_uninstall", target_app=app_name, commit=False)
	except Exception as exc:
		_log_error(f"white_label.discovery.on_app_uninstalled failed ({app_name!r})")
		return {"created": [], "updated": [], "errors": [{"app": app_name or "*", "error": str(exc)}]}
