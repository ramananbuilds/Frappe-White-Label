from __future__ import annotations

import frappe

CACHE_KEY = "white_label:bootinfo"
CACHE_TTL = 300


def extend_bootinfo(bootinfo) -> None:

	# Always expose a white_label payload on boot so client-side JS (desk AND
	# login/website routes) can read frappe.boot.white_label synchronously
	# instead of falling back to an async API fetch. Guarantees the key is
	# never missing on any route, including /login.
	bootinfo.white_label = {"enabled": False}

	try:
		payload = _get_bootinfo_payload()
		bootinfo.white_label = payload
		if payload.get("enabled"):
			_mutate_bootinfo(bootinfo, payload)
	except Exception:
		frappe.log_error(title="white_label.boot.extend_bootinfo failed")
		bootinfo.white_label = {"enabled": False}


def _mutate_bootinfo(bootinfo, payload: dict) -> None:
	# Rewrite keys the Desk reads on first paint so we don't flash the
	# vendor name before the client bundle gets a chance to run.
	apps_payload = payload.get("apps") or {}
	brand_name = payload.get("brand_name")
	assets = payload.get("assets") or {}
	global_logo = assets.get("logo")

	# 1. Per-app titles / logos on the apps switcher (boot.app_data)
	app_data = getattr(bootinfo, "app_data", None) or bootinfo.get("app_data") if hasattr(bootinfo, "get") else None
	if isinstance(app_data, list):
		filtered = []
		for meta in app_data:
			if not isinstance(meta, dict):
				filtered.append(meta)
				continue
			app_name = meta.get("app_name") or meta.get("name")
			cfg = apps_payload.get(app_name)
			if cfg and cfg.get("is_active"):
				if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
					continue
				if cfg.get("custom_title"):
					meta["app_title"] = cfg["custom_title"]
				if cfg.get("custom_logo"):
					meta["app_logo_url"] = cfg["custom_logo"]
				if cfg.get("custom_home_route"):
					meta["app_home"] = cfg["custom_home_route"]
				if cfg.get("custom_publisher"):
					meta["app_publisher"] = cfg["custom_publisher"]
				if cfg.get("custom_description"):
					meta["app_description"] = cfg["custom_description"]
			filtered.append(meta)
		try:
			bootinfo.app_data = filtered
		except Exception:
			bootinfo["app_data"] = filtered

	# 2. Global logo (navbar)
	if global_logo:
		try:
			bootinfo.app_logo_url = global_logo
		except Exception:
			bootinfo["app_logo_url"] = global_logo
		nav = getattr(bootinfo, "navbar_settings", None)
		if nav and isinstance(nav, dict):
			nav["app_logo"] = global_logo

	# 3. App name (login / OTP / window title)
	if brand_name:
		try:
			bootinfo.app_name = brand_name
		except Exception:
			bootinfo["app_name"] = brand_name

	# 4. Onboarding tours - empty list if globally hidden
	if (payload.get("visibility") or {}).get("hide_onboarding_tours"):
		try:
			bootinfo.onboarding_tours = []
		except Exception:
			bootinfo["onboarding_tours"] = []

	# 5. Setup wizard - mark complete if hidden
	if (payload.get("visibility") or {}).get("hide_setup_wizard"):
		try:
			bootinfo.setup_complete = 1
		except Exception:
			bootinfo["setup_complete"] = 1


def update_website_context(context) -> None:
	try:
		context["white_label"] = _get_bootinfo_payload()
		payload = context["white_label"]
		if payload.get("enabled"):
			brand = payload.get("brand_name")
			if brand:
				context["brand_html"] = brand
				context["app_name"] = brand
			assets = payload.get("assets") or {}
			if assets.get("logo"):
				context["brand_image"] = assets["logo"]
			if assets.get("favicon"):
				context["favicon"] = assets["favicon"]
	except Exception:
		frappe.log_error(title="white_label.boot.update_website_context failed")


def _get_bootinfo_payload() -> dict:
	cached = frappe.cache().get_value(CACHE_KEY)
	if cached:
		return cached

	payload = _build_payload()
	frappe.cache().set_value(CACHE_KEY, payload, expires_in_sec=CACHE_TTL)
	return payload


def _build_payload() -> dict:
	try:
		settings = frappe.get_cached_doc("White Label Settings")
		global_payload = settings.as_payload()
	except Exception:
		global_payload = {"enabled": False}

	installed = set(frappe.get_installed_apps())
	apps_payload: dict[str, dict] = {}
	configs = frappe.get_all(
		"App Branding Config",
		filters={"app_name": ["in", list(installed)]},
		pluck="name",
	)
	for name in configs:
		try:
			doc = frappe.get_cached_doc("App Branding Config", name)
			if doc.is_active:
				apps_payload[doc.app_name] = doc.as_payload()
		except Exception:
			frappe.log_error(title=f"white_label: failed to load App Branding Config {name}")

	global_payload["apps"] = apps_payload
	global_payload["installed_apps"] = sorted(installed)
	return global_payload


def clear_cache() -> None:
	frappe.cache().delete_key(CACHE_KEY)
