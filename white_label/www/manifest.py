from __future__ import annotations

# Served at /manifest.json and /wl-manifest.json via ManifestPageRenderer
# (registered in hooks.py `page_renderer`). Also keeps the whitelisted method
# for direct API calls. Uses real square-padded 192x192 & 512x512 PNG variants
# (never distorting wide logos), neutral fallbacks, and proper MIME types.

import json

import frappe

try:
	from werkzeug.wrappers import Response
except Exception:
	class Response:  # type: ignore[no-redef]
		def __init__(self, response="", status=200, mimetype="text/plain", headers=None):
			self._body = response.encode("utf-8") if isinstance(response, str) else response
			self.status_code = status
			self.mimetype = mimetype
			self.headers = dict(headers or {})
			self.headers.setdefault("Content-Type", mimetype)

		def get_data(self, as_text=False):
			return self._body.decode("utf-8") if as_text else self._body

from white_label.adapters.registry import get_manifest_apps
from white_label.utils.assets import (
	DEFAULT_BRAND_NAME,
	DEFAULT_FALLBACK_LOGO,
	encode_asset_url,
	get_image_mime_type,
	safe_public_asset_url,
)
from white_label.utils.image_optimize import get_optimized_asset_url

no_cache = True

_APP_MANIFEST_DEFAULTS = get_manifest_apps(include_external=False)
_MANIFEST_PATHS = frozenset(
	{"manifest.json", "wl-manifest.json", "manifest"}
	| {f"wl-manifest-{app}.json" for app in _APP_MANIFEST_DEFAULTS}
)


def _app_from_path(path: str | None) -> str | None:
	candidates = []
	if path:
		candidates.append(path)
	try:
		req = getattr(frappe.local, "request", None)
		req_path = getattr(req, "path", None)
		if isinstance(req_path, str) and req_path:
			candidates.insert(0, req_path)
	except Exception:
		pass
	for cand in candidates:
		p = cand.strip("/").lower()
		if p.startswith("wl-manifest-") and p.endswith(".json"):
			app = p[len("wl-manifest-"):-len(".json")]
			if app in _APP_MANIFEST_DEFAULTS:
				return app
	try:
		req_app = (getattr(frappe.local, "form_dict", None) or {}).get("app")
		if isinstance(req_app, str) and req_app.strip().lower() in _APP_MANIFEST_DEFAULTS:
			return req_app.strip().lower()
	except Exception:
		pass
	return None


def _short_name(brand: str, limit: int = 12) -> str:
	brand = (brand or "").strip()
	if len(brand) <= limit:
		return brand
	# Prefer cutting at a word boundary rather than leaving awkward fragments like "Acme Enterpr".
	cut = brand[:limit]
	if " " in cut and brand[limit:limit + 1] not in ("", " "):
		word_cut = cut.rsplit(" ", 1)[0].strip()
		if len(word_cut) >= 3:
			return word_cut
	return cut.strip()


def get_context(context):
	context.no_cache = 1


def _build_manifest_payload(app_name: str | None = None) -> dict:
	theme_color = "#2D3748"
	background_color = "#ffffff"
	app_meta = _APP_MANIFEST_DEFAULTS.get(app_name or "") if app_name else None
	start_url = app_meta["start_url"] if app_meta else "/desk"
	scope = app_meta["scope"] if app_meta else "/"
	manifest_id = f"/{app_name}" if app_meta else "/"
	try:
		s = frappe.get_cached_doc("White Label Settings")
		if not s.enabled or not getattr(s, "pwa_manifest_enabled", 1):
			base_name = frappe.get_website_settings("app_name") or frappe.get_system_settings("app_name") or DEFAULT_BRAND_NAME or "App"
			brand = f"{base_name} {app_meta['label']}" if app_meta else base_name
			logo = DEFAULT_FALLBACK_LOGO
			favicon = logo
			icon_src = logo
		else:
			base_brand = (getattr(s, "product_name", None) or s.brand_name or "").strip() or DEFAULT_BRAND_NAME or "App"
			app_custom_title = ""
			app_icon_override = None
			app_favicon_override = None
			if app_name:
				try:
					app_cfg = frappe.get_cached_doc("App Branding Config", app_name)
					if getattr(app_cfg, "is_active", 0):
						app_custom_title = (getattr(app_cfg, "custom_title", None) or "").strip()
						app_favicon_override = safe_public_asset_url(getattr(app_cfg, "custom_favicon", None))
						app_icon_override = (
							safe_public_asset_url(getattr(app_cfg, "custom_pwa_icon", None))
							or safe_public_asset_url(getattr(app_cfg, "custom_square_icon", None))
							or app_favicon_override
							or safe_public_asset_url(getattr(app_cfg, "custom_compact_symbol", None))
							or safe_public_asset_url(getattr(app_cfg, "custom_logo", None))
						)
				except Exception:
					pass
			brand = app_custom_title or (f"{base_brand} {app_meta['label']}" if app_meta else base_brand)
			logo = safe_public_asset_url(s.global_logo, fallback=DEFAULT_FALLBACK_LOGO) or DEFAULT_FALLBACK_LOGO
			favicon = app_favicon_override or app_icon_override or safe_public_asset_url(s.global_favicon, fallback=logo) or logo
			icon_src = (
				app_icon_override
				or safe_public_asset_url(getattr(s, "pwa_icon", None))
				or safe_public_asset_url(getattr(s, "square_icon", None))
				or safe_public_asset_url(s.global_favicon)
				or logo
			)
			if getattr(s, "theme_enabled", 0):
				if getattr(s, "primary_color", None):
					theme_color = s.primary_color
				if getattr(s, "background_color", None):
					background_color = s.background_color
	except Exception:
		brand = f"{DEFAULT_BRAND_NAME or 'App'} {app_meta['label']}" if app_meta else (DEFAULT_BRAND_NAME or "App")
		logo = DEFAULT_FALLBACK_LOGO
		favicon = logo
		icon_src = logo

	icon_192 = encode_asset_url(get_optimized_asset_url(icon_src, kind="pwa_192", generate=True) or icon_src) or icon_src
	icon_512 = encode_asset_url(get_optimized_asset_url(icon_src, kind="pwa_512", generate=True) or icon_src) or icon_src
	fav_enc = encode_asset_url(favicon) or favicon

	logo_192_type = get_image_mime_type(icon_192, default="image/png")
	logo_512_type = get_image_mime_type(icon_512, default="image/png")
	fav_type = get_image_mime_type(fav_enc, default=logo_192_type)

	icons = [
		{"src": icon_192, "sizes": "192x192", "type": logo_192_type, "purpose": "any"},
		{"src": icon_512, "sizes": "512x512", "type": logo_512_type, "purpose": "any"},
	]
	if fav_type == "image/svg+xml":
		icons.append({"src": fav_enc, "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"})
	elif fav_enc not in (icon_192, icon_512):
		icons.append({"src": fav_enc, "sizes": "any", "type": fav_type, "purpose": "any"})

	payload = {
		"id": manifest_id,
		"name": brand,
		"short_name": _short_name(brand),
		"start_url": start_url,
		"scope": scope,
		"display": "standalone",
		"background_color": background_color,
		"theme_color": theme_color,
		"icons": icons,
	}
	if app_meta and app_meta.get("share_target"):
		payload["share_target"] = app_meta["share_target"]
	return payload


try:
	from frappe.website.page_renderers.base_renderer import BaseRenderer
except Exception:
	class BaseRenderer:  # type: ignore[no-redef]
		def __init__(self, path=None, http_status_code=None):
			self.path = path
			self.http_status_code = http_status_code


class ManifestPageRenderer(BaseRenderer):
	"""Serve dynamic white-labelled PWA manifest at /manifest.json and /wl-manifest.json."""

	def can_render(self) -> bool:
		return (self.path or "").strip("/") in _MANIFEST_PATHS

	def render(self) -> Response:
		app = _app_from_path(self.path)
		if app:
			try:
				installed = set(frappe.get_installed_apps() or [])
				if installed and app not in installed:
					return Response(
						json.dumps({"error": f"Application '{app}' is not installed on this site."}),
						status=404,
						mimetype="application/json",
						headers={"Cache-Control": "no-cache", "Vary": "Host"},
					)
			except Exception:
				pass
		payload = _build_manifest_payload(app_name=app)
		return Response(
			json.dumps(payload, indent=2),
			status=200,
			mimetype="application/manifest+json",
			headers={"Cache-Control": "no-cache, must-revalidate", "Vary": "Host"},
		)


@frappe.whitelist(allow_guest=True)
def manifest(app: str | None = None) -> str:
	app_clean = app.strip().lower() if isinstance(app, str) and app.strip().lower() in _APP_MANIFEST_DEFAULTS else None
	payload = _build_manifest_payload(app_name=app_clean)
	frappe.local.response_headers = {
		"Content-Type": "application/manifest+json",
		"Cache-Control": "no-cache, must-revalidate",
		"Vary": "Host",
	}
	frappe.local.response.update({"type": "json", "data": payload})
	return json.dumps(payload)
