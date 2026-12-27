from __future__ import annotations

import json

import frappe

from white_label.boot import _get_bootinfo_payload, clear_cache
from white_label.utils.assets import safe_public_asset_url

# Maps standalone SPA apps to their native brand settings Single DocTypes.
# Verified against CRM v16.8.0 (BrandSettings.vue / FCRM Settings) and
# Helpdesk v16.3.0 (Branding.vue / HD Settings).
NATIVE_BRAND_TARGETS: dict[str, dict] = {
	"crm": {
		"doctype": "FCRM Settings",
		"fields": {
			"brand_name": "custom_title",
			"brand_logo": "custom_logo",
			"favicon": "custom_favicon",
		},
	},
	"helpdesk": {
		"doctype": "HD Settings",
		"fields": {
			"brand_name": "custom_title",
			"brand_logo": "custom_logo",
			"favicon": "custom_favicon",
		},
	},
}

ROLLBACK_CACHE_KEY = "white_label:brand_sync_rollback"


def _desired_values(app_name: str, payload: dict) -> dict[str, str | None]:
	cfg = (payload.get("apps") or {}).get(app_name) or {}
	assets = payload.get("assets") or {}
	if not cfg.get("is_active"):
		return {}
	return {
		"brand_name": cfg.get("custom_title") or payload.get("brand_name") or None,
		"brand_logo": safe_public_asset_url(cfg.get("custom_logo")) or safe_public_asset_url(assets.get("logo")) or None,
		"favicon": safe_public_asset_url(cfg.get("custom_favicon")) or safe_public_asset_url(assets.get("favicon")) or safe_public_asset_url(cfg.get("custom_logo")) or safe_public_asset_url(assets.get("logo")) or None,
	}


@frappe.whitelist()
def preview_brand_sync(apps: str | list[str] | None = None) -> dict:
	"""Preview changes & conflicts before syncing White Label config to CRM/Helpdesk."""
	frappe.only_for("System Manager")
	requested = _parse_apps(apps)
	payload = _get_bootinfo_payload() or {}
	plan: dict[str, dict] = {}

	for app_name in requested:
		target = NATIVE_BRAND_TARGETS.get(app_name)
		if not target or not frappe.db.exists("DocType", target["doctype"]):
			plan[app_name] = {"available": False, "reason": "DocType not installed"}
			continue
		desired = _desired_values(app_name, payload)
		if not desired:
			plan[app_name] = {"available": True, "active": False, "changes": {}, "conflicts": []}
			continue
		doc = frappe.get_single(target["doctype"])
		changes = {}
		conflicts = []
		for native_field in target["fields"]:
			if not hasattr(doc, native_field):
				continue
			current = getattr(doc, native_field, None) or None
			target_val = desired.get(native_field)
			if target_val and current != target_val:
				changes[native_field] = {"from": current, "to": target_val}
				if current:
					conflicts.append({"field": native_field, "existing": current, "proposed": target_val})
		plan[app_name] = {
			"available": True,
			"active": True,
			"doctype": target["doctype"],
			"changes": changes,
			"conflicts": conflicts,
		}
	return plan


@frappe.whitelist(methods=["POST"])
def apply_brand_sync(apps: str | list[str] | None = None, overwrite_conflicts: int | bool = 0) -> dict:
	"""Explicitly synchronize configured brand values to CRM/Helpdesk settings."""
	frappe.only_for("System Manager")
	preview = preview_brand_sync(apps)
	rollback: dict[str, dict] = {}
	applied: dict[str, dict] = {}
	skipped_conflicts: dict[str, list] = {}

	for app_name, info in preview.items():
		if not info.get("available") or not info.get("active") or not info.get("changes"):
			continue
		if info.get("conflicts") and not int(bool(overwrite_conflicts)):
			skipped_conflicts[app_name] = info["conflicts"]
			continue
		doctype = info["doctype"]
		doc = frappe.get_single(doctype)
		prev: dict[str, str | None] = {}
		changed: dict[str, str | None] = {}
		for field, diff in info["changes"].items():
			prev[field] = diff["from"]
			doc.set(field, diff["to"])
			changed[field] = diff["to"]
		doc.save(ignore_permissions=True)
		rollback[app_name] = {"doctype": doctype, "values": prev}
		applied[app_name] = changed

	if rollback:
		frappe.cache().set_value(ROLLBACK_CACHE_KEY, rollback, expires_in_sec=86400 * 7)
		clear_cache()

	return {"applied": applied, "skipped_conflicts": skipped_conflicts, "has_rollback": bool(rollback)}


@frappe.whitelist(methods=["POST"])
def rollback_brand_sync() -> dict:
	"""Restore native CRM/Helpdesk branding values from the last sync snapshot."""
	frappe.only_for("System Manager")
	snapshot = frappe.cache().get_value(ROLLBACK_CACHE_KEY) or {}
	restored: dict[str, dict] = {}
	for app_name, info in snapshot.items():
		doctype = info.get("doctype")
		if not doctype or not frappe.db.exists("DocType", doctype):
			continue
		doc = frappe.get_single(doctype)
		for field, value in (info.get("values") or {}).items():
			if hasattr(doc, field):
				doc.set(field, value or "")
		doc.save(ignore_permissions=True)
		restored[app_name] = info.get("values") or {}
	if restored:
		frappe.cache().delete_key(ROLLBACK_CACHE_KEY)
		clear_cache()
	return {"restored": restored}


def _parse_apps(apps: str | list[str] | None) -> list[str]:
	if not apps:
		return list(NATIVE_BRAND_TARGETS.keys())
	if isinstance(apps, str):
		try:
			parsed = json.loads(apps)
			if isinstance(parsed, list):
				return [str(a) for a in parsed if str(a) in NATIVE_BRAND_TARGETS]
		except Exception:
			pass
		return [a.strip() for a in apps.split(",") if a.strip() in NATIVE_BRAND_TARGETS]
	return [str(a) for a in apps if str(a) in NATIVE_BRAND_TARGETS]
