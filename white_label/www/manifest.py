from __future__ import annotations

# Served at /manifest.json and /wl-manifest.json via ManifestPageRenderer
# (registered in hooks.py `page_renderer`). Also keeps the whitelisted method
# for direct API calls. Reads from White Label Settings and respects
# pwa_manifest_enabled, proper MIME types, theme color, and guest-safe URLs.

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
	get_image_mime_type,
	safe_public_asset_url,
)

no_cache = True

_MANIFEST_PATHS = frozenset({"manifest.json", "wl-manifest.json", "manifest"})


def get_context(context):
	context.no_cache = 1


def _build_manifest_payload() -> dict:
	theme_color = "#2D3748"
	background_color = "#ffffff"
	try:
		s = frappe.get_cached_doc("White Label Settings")
		if not s.enabled or not getattr(s, "pwa_manifest_enabled", 1):
			brand = frappe.get_website_settings("app_name") or frappe.get_system_settings("app_name") or DEFAULT_BRAND_NAME
			logo = DEFAULT_FALLBACK_LOGO
			favicon = logo
		else:
			brand = (s.brand_name or "").strip() or DEFAULT_BRAND_NAME
			logo = safe_public_asset_url(s.global_logo, fallback=DEFAULT_FALLBACK_LOGO) or DEFAULT_FALLBACK_LOGO
			favicon = safe_public_asset_url(s.global_favicon, fallback=logo) or logo
			if getattr(s, "theme_enabled", 0):
				if getattr(s, "primary_color", None):
					theme_color = s.primary_color
				if getattr(s, "background_color", None):
					background_color = s.background_color
	except Exception:
		brand = DEFAULT_BRAND_NAME
		logo = DEFAULT_FALLBACK_LOGO
		favicon = logo

	logo_type = get_image_mime_type(logo, default="image/png")
	fav_type = get_image_mime_type(favicon, default=logo_type)

	icons = [
		{"src": logo, "sizes": "192x192", "type": logo_type, "purpose": "any"},
		{"src": logo, "sizes": "512x512", "type": logo_type, "purpose": "any"},
	]
	if fav_type == "image/svg+xml":
		icons.append({"src": favicon, "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"})
	elif favicon != logo:
		icons.append({"src": favicon, "sizes": "any", "type": fav_type, "purpose": "any"})

	return {
		"name": brand,
		"short_name": brand[:12],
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
