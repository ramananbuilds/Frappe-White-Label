from __future__ import annotations

import html

import frappe

from white_label.adapters.registry import (
	get_all_upstream_logo_prefixes,
	get_installed_client_adapters,
)
from white_label.utils.assets import (
	DEFAULT_FALLBACK_LOGO,
	get_image_mime_type,
	is_upstream_docs_or_marketing_item,
	is_upstream_support_item,
	normalize_logo_url,
	safe_public_asset_url,
)
from white_label.utils.image_optimize import get_optimized_asset_url

CACHE_KEY = "white_label:bootinfo"
CACHE_TTL = 300

_UPSTREAM_LOGO_PREFIXES = get_all_upstream_logo_prefixes(include_external=False)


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


def _safe_str(value) -> str:
	if value is None:
		return ""
	if isinstance(value, (list, tuple)):
		return str(value[0]).strip() if value and value[0] is not None else ""
	if isinstance(value, dict):
		return ""
	return str(value).strip()


def _safe_log_error(title: str) -> None:
	try:
		frappe.log_error(title=title)
	except Exception:
		pass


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
		_safe_log_error("white_label.boot.extend_bootinfo failed")
		_set_field(bootinfo, "white_label", {"enabled": False})


def filter_navbar_dropdown(items: list | None, payload: dict, *, is_help_menu: bool = False) -> list:
	"""Filter upstream support/marketing/hidden items without mutating DB rows.

	Accepts dicts or Frappe Document child rows (NavbarItem) and always returns
	plain dicts so bootinfo stays JSON-serializable and safe.
	"""
	visibility = payload.get("visibility") or {}
	approved_support_url = payload.get("support_url")
	approved_docs_url = payload.get("docs_url")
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
		try:
			row = _row_to_dict(raw_row)
			if not isinstance(row, dict):
				filtered.append(raw_row)
				continue

			if row.get("hidden"):
				continue

			label = _safe_str(row.get("item_label")).lower()
			action = _safe_str(row.get("action")).lower()
			route = _safe_str(row.get("route"))

			if is_upstream_support_item(row):
				if approved_support_url:
					row["route"] = approved_support_url
					row["item_label"] = support_label or "Support"
					row["action"] = ""
					if has_approved_support:
						continue
					has_approved_support = True
				else:
					continue

			if url_policy_enabled and is_upstream_docs_or_marketing_item(row):
				if approved_docs_url and label in ("documentation", "docs"):
					row["route"] = approved_docs_url
					row["action"] = ""
				else:
					continue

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
		except Exception:
			_safe_log_error("white_label.boot.filter_navbar_dropdown row skipped")
			continue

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


def _resolve_square_icon(payload: dict, app_cfg: dict | None = None) -> str:
	"""Square icon priority (never shrinks wide horizontal logos into squares when a square icon exists):
	1. App-specific square icon (`custom_square_icon` -> `custom_compact_symbol` -> `custom_favicon` -> `custom_logo`)
	2. Configured global `square_icon`
	3. Configured global `pwa_icon`
	4. Generated neutral branded monogram
	5. Neutral bundled fallback
	"""
	from white_label.utils.assets import generate_monogram_data_url

	if isinstance(app_cfg, dict) and app_cfg.get("is_active"):
		if app_sq := safe_public_asset_url(app_cfg.get("custom_square_icon")):
			return app_sq
		if app_sym := safe_public_asset_url(app_cfg.get("custom_compact_symbol")):
			return app_sym
		if app_fav := safe_public_asset_url(app_cfg.get("custom_favicon")):
			return app_fav
		if app_logo := safe_public_asset_url(app_cfg.get("custom_logo")):
			return app_logo
	assets = payload.get("assets") if isinstance(payload.get("assets"), dict) else {}
	if sq := safe_public_asset_url(assets.get("square_icon")):
		return sq
	if pwa := safe_public_asset_url(assets.get("pwa_icon")):
		return pwa
	brand = _safe_str(payload.get("product_name") or payload.get("brand_name"))
	if brand:
		primary = ((payload.get("theme") or {}).get("vars") or {}).get("--wl-primary")
		return generate_monogram_data_url(brand, primary)
	return DEFAULT_FALLBACK_LOGO


def _mutate_app_entry(meta: dict, apps_payload: dict, global_logo: str | None, payload: dict | None = None) -> dict | None:
	meta = dict(meta)
	app_name = _safe_str(meta.get("app_name") or meta.get("name"))
	cfg = apps_payload.get(app_name) if app_name and isinstance(apps_payload, dict) else None
	raw_logo = normalize_logo_url(meta.get("app_logo_url"))
	square_fallback = _resolve_square_icon(payload, cfg) if isinstance(payload, dict) else global_logo
	if isinstance(cfg, dict) and cfg.get("is_active"):
		if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
			return None
		if cfg.get("custom_title"):
			meta["app_title"] = _safe_str(cfg["custom_title"]) or meta.get("app_title")
		preferred_icon = (
			safe_public_asset_url(cfg.get("custom_square_icon"))
			or safe_public_asset_url(cfg.get("custom_compact_symbol"))
			or safe_public_asset_url(cfg.get("custom_logo"))
			or square_fallback
		)
		if preferred_icon:
			meta["app_logo_url"] = preferred_icon
		if cfg.get("custom_home_route"):
			meta["app_home"] = _safe_str(cfg["custom_home_route"]) or meta.get("app_home")
		if cfg.get("custom_publisher"):
			meta["app_publisher"] = _safe_str(cfg["custom_publisher"]) or meta.get("app_publisher")
		if cfg.get("custom_description"):
			meta["app_description"] = _safe_str(cfg["custom_description"]) or meta.get("app_description")
	elif square_fallback and raw_logo and raw_logo.startswith(_UPSTREAM_LOGO_PREFIXES):
		meta["app_logo_url"] = square_fallback
	elif not isinstance(meta.get("app_logo_url"), (str, type(None))):
		meta["app_logo_url"] = raw_logo or None
	return meta


def _mutate_apps_data_entry(item: dict, apps_payload: dict, global_logo: str | None, payload: dict | None = None) -> dict | None:
	item = dict(item)
	name = _safe_str(item.get("name") or item.get("app_name"))
	cfg = apps_payload.get(name) if name and isinstance(apps_payload, dict) else None
	raw_logo = normalize_logo_url(item.get("logo") or item.get("app_logo_url"))
	square_fallback = _resolve_square_icon(payload, cfg) if isinstance(payload, dict) else global_logo
	if isinstance(cfg, dict) and cfg.get("is_active"):
		if cfg.get("hide_module_in_apps_screen") or cfg.get("hide_in_navbar"):
			return None
		if cfg.get("custom_title"):
			item["title"] = _safe_str(cfg["custom_title"]) or item.get("title")
		preferred_icon = (
			safe_public_asset_url(cfg.get("custom_square_icon"))
			or safe_public_asset_url(cfg.get("custom_compact_symbol"))
			or safe_public_asset_url(cfg.get("custom_logo"))
		)
		item["logo"] = preferred_icon or square_fallback or raw_logo or None
		if cfg.get("custom_home_route"):
			item["route"] = _safe_str(cfg["custom_home_route"]) or item.get("route")
	elif square_fallback and raw_logo and raw_logo.startswith(_UPSTREAM_LOGO_PREFIXES):
		item["logo"] = square_fallback
	elif not isinstance(item.get("logo"), (str, type(None))):
		item["logo"] = raw_logo or None
	return item


def _is_local_or_placeholder_host(url: str) -> bool:
	"""Return True for loopback, RFC1918, .local, or .localhost placeholder endpoints."""
	import ipaddress
	from urllib.parse import urlparse

	if not url:
		return False
	try:
		host = (urlparse(url).hostname or "").strip().lower().rstrip(".")
	except Exception:
		return False
	if not host:
		return False
	if host in ("localhost", "pilot-admin.local") or host.endswith((".localhost", ".local")):
		return True
	try:
		ip = ipaddress.ip_address(host)
		return bool(ip.is_private or ip.is_loopback or ip.is_link_local)
	except ValueError:
		return False


def _should_suppress_cloud_settings(cs: dict, bootinfo) -> bool:
	"""Return True when Frappe Cloud billing UI should be suppressed on a self-hosted site.

	Never affects genuine Frappe Cloud sites (is_fc_site=1) or sites that explicitly
	opt in via site_config `white_label_allow_cloud_settings: 1`.
	"""
	if not isinstance(cs, dict) or not cs.get("enabled"):
		return False
	if _get_field(bootinfo, "is_fc_site"):
		return False
	try:
		if getattr(frappe, "conf", None) and frappe.conf.get("white_label_allow_cloud_settings"):
			return False
	except Exception:
		pass

	server_url = _safe_str(cs.get("server_url")).lower()
	is_vendor_fc_url = any(dom in server_url for dom in ("frappecloud.com", "frappe.io"))
	has_pilot_bundle = bool(cs.get("bundle"))
	provider = _safe_str(cs.get("provider") or "frappe_cloud").lower()
	account_url = _safe_str(cs.get("account_url"))

	if is_vendor_fc_url or not has_pilot_bundle:
		return True
	# Self-hosted Pilot writes pilot-admin.local / 127.0.0.1 with provider=frappe_cloud
	# and account_url=None even when no central billing endpoint is reachable, causing
	# Desk billing.bundle.js to fire an unused cloud_settings.get_billing HTTP 417.
	if provider == "frappe_cloud" and not account_url and _is_local_or_placeholder_host(server_url):
		return True
	return False


def _mutate_bootinfo(bootinfo, payload: dict) -> None:
	# Each subsystem is isolated so a single broken app or field can NEVER
	# disable white_label across the rest of Desk.
	apps_payload = payload.get("apps") if isinstance(payload.get("apps"), dict) else {}
	brand_name = _safe_str(payload.get("brand_name")) or None
	assets = payload.get("assets") if isinstance(payload.get("assets"), dict) else {}
	global_logo = safe_public_asset_url(assets.get("logo"))
	navbar_logo = safe_public_asset_url(assets.get("navbar_logo")) or global_logo
	splash_image = safe_public_asset_url(assets.get("splash")) or global_logo
	visibility = payload.get("visibility") if isinstance(payload.get("visibility"), dict) else {}

	# 1. Per-app titles / logos on the apps switcher & dock (boot.app_data)
	app_data = _get_field(bootinfo, "app_data")
	if isinstance(app_data, list):
		filtered = []
		for meta in app_data:
			if not isinstance(meta, dict):
				filtered.append(meta)
				continue
			try:
				updated = _mutate_app_entry(meta, apps_payload, global_logo, payload=payload)
				if updated is not None:
					filtered.append(updated)
			except Exception:
				_safe_log_error(f"white_label.boot: failed to mutate app_data entry {meta.get('app_name')!r}")
				filtered.append(meta)
		_set_field(bootinfo, "app_data", filtered)

	# 1b. Also rewrite boot.apps_data["apps"] if populated in Frappe v16
	apps_data = _get_field(bootinfo, "apps_data")
	if isinstance(apps_data, dict) and isinstance(apps_data.get("apps"), list):
		new_apps = []
		for item in apps_data["apps"]:
			if not isinstance(item, dict):
				new_apps.append(item)
				continue
			try:
				updated = _mutate_apps_data_entry(item, apps_payload, global_logo, payload=payload)
				if updated is not None:
					new_apps.append(updated)
			except Exception:
				_safe_log_error(f"white_label.boot: failed to mutate apps_data entry {item.get('name')!r}")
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
	try:
		nav = _get_field(bootinfo, "navbar_settings")
		if nav is not None:
			if isinstance(nav, dict):
				nav_dict = dict(nav)
			elif hasattr(nav, "as_dict"):
				nav_dict = nav.as_dict()
			else:
				nav_dict = None

			if isinstance(nav_dict, dict):
				if navbar_logo:
					nav_dict["app_logo"] = navbar_logo
				if isinstance(nav_dict.get("help_dropdown"), list):
					nav_dict["help_dropdown"] = filter_navbar_dropdown(
						nav_dict["help_dropdown"], payload, is_help_menu=True
					)
				if isinstance(nav_dict.get("settings_dropdown"), list):
					nav_dict["settings_dropdown"] = filter_navbar_dropdown(
						nav_dict["settings_dropdown"], payload, is_help_menu=False
					)
				_set_field(bootinfo, "navbar_settings", nav_dict)
	except Exception:
		_safe_log_error("white_label.boot: navbar_settings mutation failed")

	# 4. App name (Desk / OTP / window title)
	display_brand = _safe_str(payload.get("product_name")) or brand_name
	if display_brand:
		_set_field(bootinfo, "app_name", display_brand)

	# 5. Onboarding tours - empty list if globally hidden (strictly independent
	#    of setup_complete so mandatory initial setup is NEVER falsified/looped).
	if visibility.get("hide_onboarding_tours"):
		_set_field(bootinfo, "onboarding_tours", [])

	# 6. Prevent Frappe Cloud-only billing prompts (and unused get_billing HTTP 417)
	#    on self-hosted sites WITHOUT interfering with genuine Frappe Cloud sites
	#    or explicitly configured Pilot Cloud Settings embeds (account_url set,
	#    custom provider, or site_config `white_label_allow_cloud_settings: 1`).
	cs = _get_field(bootinfo, "cloud_settings")
	if _should_suppress_cloud_settings(cs, bootinfo):
		cs_copy = dict(cs)
		cs_copy["enabled"] = False
		_set_field(bootinfo, "cloud_settings", cs_copy)


def update_website_context(context) -> None:
	"""Populate server-rendered context for login, recovery, portal, and Desk splash."""
	try:
		payload = _get_bootinfo_payload()
		context["white_label"] = payload
		if not payload.get("enabled"):
			return

		brand = payload.get("product_name") or payload.get("brand_name")
		if brand:
			context["brand_html"] = html.escape(brand)
			# Preserve Studio App identifier (`window.app_name`) used by Frappe Studio's
			# runtime router to fetch published pages (e.g. Helpdesk v16 `/help` portal).
			is_studio_app = bool(
				context.get("app_pages") is not None
				or context.get("app_home")
				or context.get("doctype") == "Studio App"
			)
			if not is_studio_app:
				context["app_name"] = brand

		assets = payload.get("assets") or {}
		logo = safe_public_asset_url(assets.get("logo"), fallback=DEFAULT_FALLBACK_LOGO)
		login_logo = safe_public_asset_url(assets.get("login_logo"), fallback=logo)
		splash = safe_public_asset_url(assets.get("splash"), fallback=logo)
		favicon = safe_public_asset_url(assets.get("favicon"), fallback=logo)
		login_bg = safe_public_asset_url(assets.get("login_background"))

		context["logo"] = login_logo
		context["brand_image"] = login_logo
		context["brand_logo"] = login_logo
		context["splash_image"] = splash
		context["favicon"] = favicon
		context["favicon_type"] = get_image_mime_type(favicon, default="image/x-icon")
		if login_bg:
			context["login_background"] = login_bg
	except Exception:
		_safe_log_error("white_label.boot.update_website_context failed")


def _get_bootinfo_payload() -> dict:
	cached = frappe.cache().get_value(CACHE_KEY)
	if cached:
		return cached

	payload = _build_payload()
	frappe.cache().set_value(CACHE_KEY, payload, expires_in_sec=CACHE_TTL)
	return payload


def _apply_asset_derivatives(global_payload: dict, apps_payload: dict) -> None:
	"""Swap raster asset URLs to cached sized derivatives when present (originals untouched)."""
	assets = global_payload.get("assets")
	if isinstance(assets, dict):
		global_payload["original_assets"] = dict(assets)
		for key, kind, sq in (
			("logo", "logo", False),
			("dark_logo", "logo", False),
			("login_logo", "splash", False),
			("navbar_logo", "logo", False),
			("email_logo", "splash", False),
			("print_logo", "splash", False),
			("square_icon", "icon", True),
			("pwa_icon", "pwa_192", True),
			("favicon", "favicon", True),
			("splash", "splash", False),
		):
			if assets.get(key):
				assets[key] = get_optimized_asset_url(assets[key], kind=kind, square_pad=sq)
		fav_src = global_payload["original_assets"].get("favicon") or global_payload["original_assets"].get("square_icon")
		if fav_src:
			assets["favicon_16"] = get_optimized_asset_url(fav_src, kind="favicon_16", square_pad=True)
			assets["favicon_32"] = get_optimized_asset_url(fav_src, kind="favicon_32", square_pad=True)

	for app_name, cfg in apps_payload.items():
		if not isinstance(cfg, dict):
			continue
		for field, kind, sq in (
			("custom_logo", "logo", False),
			("custom_dark_logo", "logo", False),
			("custom_square_icon", "icon", True),
			("custom_compact_symbol", "icon", True),
			("custom_dark_compact_symbol", "icon", True),
			("custom_favicon", "favicon", True),
			("custom_pwa_icon", "pwa_192", True),
		):
			if cfg.get(field):
				cfg[f"original_{field}"] = cfg[field]
				cfg[field] = get_optimized_asset_url(cfg[field], kind=kind, square_pad=sq)
		# Automatically derive favicon & PWA sizes from an app's single primary square icon.
		sq_src = cfg.get("original_custom_square_icon") or cfg.get("custom_square_icon")
		if sq_src:
			if not cfg.get("custom_favicon"):
				cfg["custom_favicon"] = get_optimized_asset_url(sq_src, kind="favicon", square_pad=True)
			if not cfg.get("custom_pwa_icon"):
				cfg["custom_pwa_icon"] = get_optimized_asset_url(sq_src, kind="pwa_192", square_pad=True)
			cfg["favicon_16"] = get_optimized_asset_url(sq_src, kind="favicon_16", square_pad=True)
			cfg["favicon_32"] = get_optimized_asset_url(sq_src, kind="favicon_32", square_pad=True)
			cfg["pwa_512"] = get_optimized_asset_url(sq_src, kind="pwa_512", square_pad=True)


def _build_payload() -> dict:
	try:
		settings = frappe.get_cached_doc("White Label Settings")
		global_payload = settings.as_payload()
	except Exception:
		global_payload = {"enabled": False}

	installed = set(frappe.get_installed_apps())
	apps_payload: dict[str, dict] = {}
	disabled_spa_apps: list[str] = []
	try:
		configs = frappe.get_all(
			"App Branding Config",
			filters={"app_name": ["in", list(installed)]},
			pluck="name",
		)
	except Exception:
		configs = []

	for name in configs:
		try:
			doc = frappe.get_cached_doc("App Branding Config", name)
			if doc.is_active:
				apps_payload[doc.app_name] = doc.as_payload()
			elif getattr(doc, "is_spa", 0) and not getattr(doc, "spa_inject_bundle", 1):
				disabled_spa_apps.append(doc.app_name)
		except Exception:
			_safe_log_error(f"white_label: failed to load App Branding Config {name}")

	try:
		_apply_asset_derivatives(global_payload, apps_payload)
	except Exception:
		_safe_log_error("white_label: derivative resolution failed")

	global_payload["apps"] = apps_payload
	global_payload["disabled_spa_apps"] = sorted(disabled_spa_apps)
	global_payload["installed_apps"] = sorted(installed)
	try:
		global_payload["adapters"] = get_installed_client_adapters(installed)
	except Exception:
		global_payload["adapters"] = {}
	return global_payload


def clear_cache() -> None:
	frappe.cache().delete_key(CACHE_KEY)
