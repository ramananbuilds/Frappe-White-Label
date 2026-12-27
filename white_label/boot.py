from __future__ import annotations

import html

import frappe

from white_label.utils.assets import (
	DEFAULT_FALLBACK_LOGO,
	get_image_mime_type,
	is_upstream_docs_or_marketing_item,
	is_upstream_support_item,
	normalize_logo_url,
	safe_public_asset_url,
)

CACHE_KEY = "white_label:bootinfo"
CACHE_TTL = 300

_UPSTREAM_LOGO_PREFIXES = (
	"/assets/frappe/",
	"/assets/erpnext/",
	"/assets/hrms/",
	"/assets/crm/images/logo",
	"/assets/helpdesk/desk/",
)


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


def _row_to_dict(row):
	if isinstance(row, dict):
		return dict(row)
	if hasattr(row, "as_dict"):
		try:
			return row.as_dict()
		except Exception:
			pass
	return row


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
		try:
			frappe.log_error(title="white_label.boot.extend_bootinfo failed")
		except Exception:
			pass
		_set_field(bootinfo, "white_label", {"enabled": False})


def filter_navbar_dropdown(items: list | None, payload: dict, *, is_help_menu: bool = False) -> list:
	"""Filter upstream support/marketing/hidden items without mutating DB rows.

	Accepts either dicts or Frappe Document child rows (e.g. NavbarItem) and
	always returns plain dicts so bootinfo stays JSON-serializable and safe.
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

	for raw_row in items or []:
		row = _row_to_dict(raw_row)
		if not isinstance(row, dict):
			filtered.append(raw_row)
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

		# Visibility flags.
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


def _mutate_app_entry(meta: dict, apps_payload: dict, global_logo: str | None) -> dict | None:
	meta = dict(meta)
	app_name = meta.get("app_name") or meta.get("name")
	cfg = apps_payload.get(app_name) if app_name else None
	raw_logo = normalize_logo_url(meta.get("app_logo_url") or meta.get("logo"))

	if cfg and cfg.get("is_active"):
		if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
			return None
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
	elif global_logo and raw_logo and raw_logo.startswith(_UPSTREAM_LOGO_PREFIXES):
		meta["app_logo_url"] = global_logo
	elif isinstance(meta.get("app_logo_url"), (list, tuple)):
		# Normalize list hook values (e.g. white_label itself) so JS always sees str or None.
		meta["app_logo_url"] = raw_logo or None
	return meta


def _mutate_bootinfo(bootinfo, payload: dict) -> None:
	# Rewrite keys the Desk reads on first paint so we don't flash vendor branding.
	apps_payload = payload.get("apps") or {}
	brand_name = payload.get("brand_name")
	assets = payload.get("assets") or {}
	global_logo = safe_public_asset_url(assets.get("logo"))
	splash_image = safe_public_asset_url(assets.get("splash")) or global_logo
	visibility = payload.get("visibility") or {}

	# 1. Per-app titles / logos on the apps switcher & dock (boot.app_data)
	app_data = _get_field(bootinfo, "app_data")
	if isinstance(app_data, list):
		filtered = []
		for meta in app_data:
			if not isinstance(meta, dict):
				filtered.append(meta)
				continue
			updated = _mutate_app_entry(meta, apps_payload, global_logo)
			if updated is not None:
				filtered.append(updated)
		_set_field(bootinfo, "app_data", filtered)

	# 1b. Also rewrite boot.apps_data["apps"] if populated in Frappe v16
	apps_data = _get_field(bootinfo, "apps_data")
	if isinstance(apps_data, dict) and isinstance(apps_data.get("apps"), list):
		new_apps = []
		for item in apps_data["apps"]:
			if not isinstance(item, dict):
				new_apps.append(item)
				continue
			item = dict(item)
			name = item.get("name") or item.get("app_name")
			cfg = apps_payload.get(name) if name else None
			raw_logo = normalize_logo_url(item.get("logo") or item.get("app_logo_url"))
			if cfg and cfg.get("is_active"):
				if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
					continue
				if cfg.get("custom_title"):
					item["title"] = cfg["custom_title"]
				custom_logo = safe_public_asset_url(cfg.get("custom_logo"))
				item["logo"] = custom_logo or global_logo or raw_logo
				if cfg.get("custom_home_route"):
					item["route"] = cfg["custom_home_route"]
			elif global_logo and raw_logo and raw_logo.startswith(_UPSTREAM_LOGO_PREFIXES):
				item["logo"] = global_logo
			new_apps.append(item)
		apps_data = dict(apps_data)
		apps_data["apps"] = new_apps
		_set_field(bootinfo, "apps_data", apps_data)

	# 2. Global logo & splash
	if global_logo:
		_set_field(bootinfo, "app_logo_url", global_logo)
	if splash_image:
		_set_field(bootinfo, "splash_image", splash_image)

	# 3. Navbar settings: supports BOTH NavbarSettings Document (real Frappe v16)
	#    AND plain dict (unit tests / serialized payloads).
	nav = _get_field(bootinfo, "navbar_settings")
	if nav is not None:
		if isinstance(nav, dict):
			nav_dict = dict(nav)
		elif hasattr(nav, "as_dict"):
			try:
				nav_dict = nav.as_dict()
			except Exception:
				nav_dict = None
		else:
			nav_dict = None

		if isinstance(nav_dict, dict):
			if global_logo:
				nav_dict["app_logo"] = global_logo
			if isinstance(nav_dict.get("help_dropdown"), list):
				nav_dict["help_dropdown"] = filter_navbar_dropdown(
					nav_dict["help_dropdown"], payload, is_help_menu=True
				)
			if isinstance(nav_dict.get("settings_dropdown"), list):
				nav_dict["settings_dropdown"] = filter_navbar_dropdown(
					nav_dict["settings_dropdown"], payload, is_help_menu=False
				)
			_set_field(bootinfo, "navbar_settings", nav_dict)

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
	"""Populate server-rendered context for login, recovery, portal, and Desk splash."""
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

		context["logo"] = logo
		context["brand_image"] = logo
		context["brand_logo"] = logo
		context["splash_image"] = splash
		context["favicon"] = favicon
		context["favicon_type"] = get_image_mime_type(favicon, default="image/x-icon")
		if login_bg:
			context["login_background"] = login_bg
	except Exception:
		try:
			frappe.log_error(title="white_label.boot.update_website_context failed")
		except Exception:
			pass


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
			try:
				frappe.log_error(title=f"white_label: failed to load App Branding Config {name}")
			except Exception:
				pass

	global_payload["apps"] = apps_payload
	global_payload["installed_apps"] = sorted(installed)
	return global_payload


def clear_cache() -> None:
	frappe.cache().delete_key(CACHE_KEY)
