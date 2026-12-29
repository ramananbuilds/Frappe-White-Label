from __future__ import annotations

import importlib.metadata

import frappe

from white_label.adapters.registry import get_adapter
from white_label.boot import _get_bootinfo_payload
from white_label.discovery import _get_app_meta, get_discovery_state, reconcile_site_apps
from white_label.inheritance import resolve_app_effective_config
from white_label.utils.assets import DEFAULT_FALLBACK_LOGO, normalize_logo_url, safe_public_asset_url


def get_app_meta(app: str) -> dict:
	return _get_app_meta(app)


def _installed_version(app: str) -> str | None:
	try:
		return importlib.metadata.version(app)
	except Exception:
		pass
	try:
		mod = importlib.import_module(app)
		ver = getattr(mod, "__version__", None)
		return str(ver) if ver else None
	except Exception:
		return None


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
	from white_label.boot import _resolve_square_icon

	branded: list[dict] = []

	for item in apps or []:
		if not isinstance(item, dict):
			branded.append(item)
			continue
		try:
			app_name = item.get("name")
			cfg = apps_cfg.get(app_name) if isinstance(app_name, str) and app_name else None
			square_icon = _resolve_square_icon(payload, cfg) or DEFAULT_FALLBACK_LOGO
			entry = dict(item)
			if isinstance(cfg, dict) and cfg.get("is_active"):
				if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
					continue
				if cfg.get("custom_title"):
					entry["title"] = cfg["custom_title"]
				preferred_icon = (
					safe_public_asset_url(cfg.get("custom_square_icon"))
					or safe_public_asset_url(cfg.get("custom_compact_symbol"))
					or safe_public_asset_url(cfg.get("custom_logo"))
				)
				entry["logo"] = preferred_icon or square_icon
				if cfg.get("custom_home_route"):
					entry["route"] = cfg["custom_home_route"]
			else:
				raw_logo = normalize_logo_url(entry.get("logo"))
				from white_label.adapters.registry import get_all_upstream_logo_prefixes

				prefixes = get_all_upstream_logo_prefixes(include_external=False)
				if not raw_logo or raw_logo.startswith(prefixes):
					entry["logo"] = square_icon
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
def diagnose() -> dict:
	"""Read-only diagnostics for System Managers (zero credentials/secrets exposed)."""
	frappe.only_for("System Manager")
	from white_label import __version__ as wl_version
	from white_label.discovery import get_pending_profile_defaults
	from white_label.utils.assets import is_svg_url

	installed = frappe.get_installed_apps()
	payload = _get_bootinfo_payload() or {}
	pending_defaults = get_pending_profile_defaults()
	all_rows = frappe.get_all(
		"App Branding Config",
		fields=[
			"app_name", "original_title", "is_active", "is_spa", "spa_route_prefix",
			"custom_title", "custom_logo", "custom_dark_logo", "custom_square_icon",
			"custom_compact_symbol", "custom_dark_compact_symbol", "custom_favicon",
			"custom_pwa_icon", "custom_home_route",
			"spa_hide_about_selectors", "spa_hide_help_selectors",
			"spa_hide_onboarding_selectors", "spa_hide_extra_selectors",
		],
	)
	abc_map = {d.app_name: d for d in all_rows}
	installed_set = set(installed)
	uninstalled_preserved = sorted(app for app in abc_map if app not in installed_set)

	apps_report = []
	for app in installed:
		row = abc_map.get(app) or {}
		adapter = get_adapter(app)
		effective = resolve_app_effective_config(
			app,
			global_payload=payload,
			app_row=row,
			profile_default=pending_defaults.get(app.lower()),
		)
		invalid_selectors = []
		for fn in ("spa_hide_about_selectors", "spa_hide_help_selectors", "spa_hide_onboarding_selectors", "spa_hide_extra_selectors"):
			for ln in str(row.get(fn) or "").splitlines():
				s = ln.strip()
				if s and (":has-text(" in s or ":contains(" in s):
					invalid_selectors.append({"field": fn, "selector": s})
		missing_assets = []
		for asset_key in ("logo", "favicon"):
			val = effective["effective"].get(asset_key)
			if not val or val == DEFAULT_FALLBACK_LOGO:
				missing_assets.append(asset_key)
		unsupported_caps = sorted(k for k, v in (adapter.capabilities or {}).items() if not v)

		apps_report.append({
			"app_name": app,
			"detected_version": _installed_version(app),
			"adapter_name": adapter.app_name,
			"adapter_kind": adapter.adapter_kind,
			"support_level": adapter.support_level,
			"frontend_framework": adapter.frontend_framework,
			"has_branding_row": bool(row),
			"is_active": bool(row.get("is_active")),
			"is_spa": bool(row.get("is_spa") or adapter.is_spa),
			"route_prefix": row.get("spa_route_prefix") or adapter.route_prefix,
			"has_spa_adapter": bool(adapter.adapter_kind in ("spa", "hybrid") or row.get("spa_route_prefix")),
			"manifest_url": effective["effective"].get("manifest_url"),
			"effective_brand_name": effective["effective"].get("title"),
			"effective_icon": effective["effective"].get("square_icon"),
			"effective_logo": effective["effective"].get("logo"),
			"effective_dark_logo": effective["effective"].get("dark_logo"),
			"effective_compact_symbol": effective["effective"].get("compact_symbol"),
			"effective_favicon": effective["effective"].get("favicon"),
			"effective_pwa_icon": effective["effective"].get("pwa_icon"),
			"inherited_settings": effective["inherited_fields"],
			"explicit_overrides": effective["explicit_overrides"],
			"missing_assets": missing_assets,
			"unsupported_capabilities": unsupported_caps,
			"invalid_selectors": invalid_selectors,
			"limitations": list(adapter.limitations),
			"svg_custom_logo_under_files": any(
				row.get(fn) and str(row.get(fn)).startswith("/files/") and is_svg_url(row.get(fn))
				for fn in (
					"custom_logo",
					"custom_dark_logo",
					"custom_square_icon",
					"custom_compact_symbol",
					"custom_dark_compact_symbol",
					"custom_favicon",
					"custom_pwa_icon",
				)
			),
		})

	return {
		"version": wl_version,
		"enabled": bool(payload.get("enabled")),
		"brand_name": payload.get("brand_name"),
		"product_name": payload.get("product_name"),
		"otp_issuer_name": frappe.db.get_single_value("System Settings", "otp_issuer_name"),
		"disabled_spa_apps": payload.get("disabled_spa_apps") or [],
		"svg_warnings": ((payload.get("assets") or {}).get("svg_under_files") or []),
		"private_file_warnings": ((payload.get("assets") or {}).get("private_files") or []),
		"extra_js_count": len((payload.get("advanced") or {}).get("extra_js") or []),
		"extra_css_count": len((payload.get("advanced") or {}).get("extra_css") or []),
		"reconciliation_status": get_discovery_state(),
		"pending_profile_apps": sorted(pending_defaults.keys()),
		"uninstalled_preserved_configs": uninstalled_preserved,
		"apps": apps_report,
	}


@frappe.whitelist()
def sync_installed_apps() -> dict:
	frappe.only_for("System Manager")
	return _sync_installed_apps_internal()


def _sync_installed_apps_internal() -> dict:
	return reconcile_site_apps(trigger="sync_installed_apps", commit=True)
