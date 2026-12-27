from __future__ import annotations

import html

import frappe

from white_label.utils.assets import (
	DEFAULT_FALLBACK_LOGO,
	get_image_mime_type,
	is_upstream_docs_or_marketing_item,
	is_upstream_support_item,
	safe_public_asset_url,
)

CACHE_KEY = "white_label:bootinfo"
CACHE_TTL = 300


def _get_field(obj, key: str, default=None):
	if obj is None:
		return default
	if hasattr(obj, "get"):
		try:
			val = obj.get(key)
			if val is not None:
				return val
		except Exception:
			pass
	return getattr(obj, key, default)


def _set_field(obj, key: str, value) -> None:
	try:
		setattr(obj, key, value)
	except Exception:
		obj[key] = value


def extend_bootinfo(bootinfo) -> None:
	# Always expose a white_label payload on boot so client-side JS can read
	# frappe.boot.white_label synchronously instead of waiting on an async fetch.
	_set_field(bootinfo, "white_label", {"enabled": False})

	try:
		payload = _get_bootinfo_payload()
		_set_field(bootinfo, "white_label", payload)
		if payload.get("enabled"):
			_mutate_bootinfo(bootinfo, payload)
	except Exception:
		frappe.log_error(title="white_label.boot.extend_bootinfo failed")
		_set_field(bootinfo, "white_label", {"enabled": False})


def filter_navbar_dropdown(items: list | None, payload: dict, *, is_help_menu: bool = False) -> list:
	"""Filter upstream support/marketing/hidden items without mutating DB rows.

	- Always drops Frappe Support / upstream support destinations.
	- Drops About when hide_about_dialog is enabled.
	- Drops keyboard shortcuts when hide_keyboard_shortcuts is enabled.
	- Drops release notes when hide_release_notes is enabled.
	- Drops help menu entries when hide_help_menu is enabled (except an
	  explicitly approved BizSmith/brand support link when configured).
	- Appends at most one branded support link when approved support_url is set.
	- Preserves custom client entries that do not target upstream vendor sites.
	"""
	visibility = payload.get("visibility") or {}
	approved_support_url = payload.get("support_url")
	support_label = payload.get("support_menu_label")
	url_policy_enabled = (payload.get("url_policy") or {}).get("enabled", True)

	if is_help_menu and visibility.get("hide_help_menu"):
		result = []
		if approved_support_url and support_label:
			result.append({
				"name": "wl-brand-support",
				"item_label": support_label,
				"item_type": "Route",
				"route": approved_support_url,
				"hidden": 0,
				"is_standard": 0,
			})
		return result

	filtered: list = []
	has_approved_support = False

	for row in items or []:
		if not isinstance(row, dict):
			filtered.append(row)
			continue

		if row.get("hidden"):
			continue

		label = str(row.get("item_label") or "").strip().lower()
		action = str(row.get("action") or "").strip().lower()
		route = str(row.get("route") or "").strip()

		# Always remove upstream support entries (even if renamed).
		if is_upstream_support_item(row):
			continue

		# Optionally remove upstream docs/marketing/forum rows when URL policy is on.
		if url_policy_enabled and row.get("is_standard") and is_upstream_docs_or_marketing_item(row):
			continue

		# Visibility switches.
		if visibility.get("hide_about_dialog") and ("show_about" in action or label == "about"):
			continue
		if visibility.get("hide_keyboard_shortcuts") and "show_shortcuts" in action:
			continue
		if visibility.get("hide_release_notes") and ("release notes" in label or "change_log" in action):
			continue

		if approved_support_url and (
			route == approved_support_url
			or (support_label and label == support_label.strip().lower())
		):
			if has_approved_support:
				continue
			has_approved_support = True

		filtered.append(row)

	if is_help_menu and approved_support_url and support_label and not has_approved_support:
		filtered.append({
			"name": "wl-brand-support",
			"item_label": support_label,
			"item_type": "Route",
			"route": approved_support_url,
			"hidden": 0,
			"is_standard": 0,
		})

	return filtered


def _mutate_bootinfo(bootinfo, payload: dict) -> None:
	# Rewrite keys the Desk reads on first paint so we don't flash vendor branding.
	apps_payload = payload.get("apps") or {}
	brand_name = payload.get("brand_name")
	assets = payload.get("assets") or {}
	global_logo = safe_public_asset_url(assets.get("logo"))
	splash_image = safe_public_asset_url(assets.get("splash")) or global_logo
	visibility = payload.get("visibility") or {}

	# 1. Per-app titles / logos on the apps switcher (boot.app_data)
	app_data = _get_field(bootinfo, "app_data")
	if isinstance(app_data, list):
		filtered = []
		for meta in app_data:
			if not isinstance(meta, dict):
				filtered.append(meta)
				continue
			meta = dict(meta)
			app_name = meta.get("app_name") or meta.get("name")
			cfg = apps_payload.get(app_name)
			if cfg and cfg.get("is_active"):
				if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
					continue
				if cfg.get("custom_title"):
					meta["app_title"] = cfg["custom_title"]
				custom_logo = safe_public_asset_url(cfg.get("custom_logo"))
				if custom_logo:
					meta["app_logo_url"] = custom_logo
				elif global_logo:
					meta["app_logo_url"] = global_logo
				if cfg.get("custom_home_route"):
					meta["app_home"] = cfg["custom_home_route"]
				if cfg.get("custom_publisher"):
					meta["app_publisher"] = cfg["custom_publisher"]
				if cfg.get("custom_description"):
					meta["app_description"] = cfg["custom_description"]
			elif global_logo and meta.get("app_logo_url", "").startswith(("/assets/frappe/", "/assets/erpnext/")):
				meta["app_logo_url"] = global_logo
			filtered.append(meta)
		_set_field(bootinfo, "app_data", filtered)

	# 2. Global logo & splash
	if global_logo:
		_set_field(bootinfo, "app_logo_url", global_logo)
	if splash_image:
		_set_field(bootinfo, "splash_image", splash_image)

	# 3. Navbar settings: app_logo + filtered dropdown menus (no DB mutation)
	nav = _get_field(bootinfo, "navbar_settings")
	if isinstance(nav, dict):
		nav = dict(nav)
		if global_logo:
			nav["app_logo"] = global_logo
		if "help_dropdown" in nav and isinstance(nav["help_dropdown"], list):
			nav["help_dropdown"] = filter_navbar_dropdown(nav["help_dropdown"], payload, is_help_menu=True)
		if "settings_dropdown" in nav and isinstance(nav["settings_dropdown"], list):
			nav["settings_dropdown"] = filter_navbar_dropdown(
				nav["settings_dropdown"], payload, is_help_menu=False
			)
		_set_field(bootinfo, "navbar_settings", nav)

	# 4. App name (Desk / OTP / window title)
	if brand_name:
		_set_field(bootinfo, "app_name", brand_name)

	# 5. Onboarding tours - empty list if globally hidden
	if visibility.get("hide_onboarding_tours"):
		_set_field(bootinfo, "onboarding_tours", [])

	# 6. Setup wizard - mark complete if hidden
	if visibility.get("hide_setup_wizard"):
		_set_field(bootinfo, "setup_complete", 1)


def update_website_context(context) -> None:
	"""Populate server-rendered context for login, recovery, portal, and Desk splash.

	In Frappe v16, TemplatePage.post_process_context runs update_website_context
	AFTER get_website_settings() and login.get_context(), so setting `logo` and
	`splash_image` here ensures the very first HTML frame renders the configured
	brand assets without flashing upstream Frappe/ERPNext logos.
	"""
	try:
		payload = _get_bootinfo_payload()
		context["white_label"] = payload
		if not payload.get("enabled"):
			return

		brand = payload.get("brand_name")
		if brand:
			context["brand_html"] = html.escape(brand)
			context["app_name"] = brand

		assets = payload.get("assets") or {}
		logo = safe_public_asset_url(assets.get("logo"), fallback=DEFAULT_FALLBACK_LOGO)
		splash = safe_public_asset_url(assets.get("splash"), fallback=logo)
		favicon = safe_public_asset_url(assets.get("favicon"), fallback=logo)
		login_bg = safe_public_asset_url(assets.get("login_background"))

		# Login template renders `<img class="app-logo" src="{{ logo }}">`.
		context["logo"] = logo
		# Website navbar brand image.
		context["brand_image"] = logo
		# Desk splash_screen.html renders `<img src="{{ splash_image }}">`.
		context["splash_image"] = splash
		# Favicon and MIME type.
		context["favicon"] = favicon
		context["favicon_type"] = get_image_mime_type(favicon, default="image/x-icon")
		# Login background is kept distinct from the logo.
		if login_bg:
			context["login_background"] = login_bg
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
