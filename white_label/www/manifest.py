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

from white_label.utils.assets import (
	DEFAULT_BRAND_NAME,
	DEFAULT_FALLBACK_LOGO,
	encode_asset_url,
	get_image_mime_type,
	safe_public_asset_url,
)
from white_label.utils.image_optimize import get_optimized_asset_url

no_cache = True

_MANIFEST_PATHS = frozenset({"manifest.json", "wl-manifest.json", "manifest"})


def _short_name(brand: str, limit: int = 12) -> str:
	brand = (brand or "").strip()
	if len(brand) <= limit:
		return brand
	# Prefer cutting at a word boundary rather than leaving awkward fragments like "BizSmith Alp".
	cut = brand[:limit]
	if " " in cut and brand[limit:limit + 1] not in ("", " "):
		word_cut = cut.rsplit(" ", 1)[0].strip()
		if len(word_cut) >= 3:
			return word_cut
	return cut.strip()


def get_context(context):
	context.no_cache = 1


def _build_manifest_payload() -> dict:
	theme_color = "#2D3748"
	background_color = "#ffffff"
	try:
		s = frappe.get_cached_doc("White Label Settings")
		if not s.enabled or not getattr(s, "pwa_manifest_enabled", 1):
			brand = frappe.get_website_settings("app_name") or frappe.get_system_settings("app_name") or DEFAULT_BRAND_NAME or "App"
			logo = DEFAULT_FALLBACK_LOGO
			favicon = logo
			icon_src = logo
		else:
			brand = (getattr(s, "product_name", None) or s.brand_name or "").strip() or DEFAULT_BRAND_NAME or "App"
			logo = safe_public_asset_url(s.global_logo, fallback=DEFAULT_FALLBACK_LOGO) or DEFAULT_FALLBACK_LOGO
			favicon = safe_public_asset_url(s.global_favicon, fallback=logo) or logo
			icon_src = (
				safe_public_asset_url(getattr(s, "pwa_icon", None))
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
		brand = DEFAULT_BRAND_NAME or "App"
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

	return {
		"name": brand,
		"short_name": _short_name(brand),
		"start_url": "/desk",
		"scope": "/",
		"display": "standalone",
		"background_color": background_color,
		"theme_color": theme_color,
		"icons": icons,
	}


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
		payload = _build_manifest_payload()
		return Response(
			json.dumps(payload, indent=2),
			status=200,
			mimetype="application/manifest+json",
			headers={"Cache-Control": "no-cache, must-revalidate"},
		)


@frappe.whitelist(allow_guest=True)
def manifest() -> str:
	payload = _build_manifest_payload()
	frappe.local.response_headers = {"Content-Type": "application/manifest+json"}
	frappe.local.response.update({"type": "json", "data": payload})
	return json.dumps(payload)
