from __future__ import annotations

# Mounted via website_route_rules so it serves at /manifest.json and
# /wl-manifest.json. Reads from White Label Settings and respects
# pwa_manifest_enabled, proper MIME types, and guest-safe public URLs.

import json

import frappe

from white_label.utils.assets import (
	DEFAULT_BRAND_NAME,
	DEFAULT_FALLBACK_LOGO,
	get_image_mime_type,
	safe_public_asset_url,
)

no_cache = True


def get_context(context):
	context.no_cache = 1


def _build_manifest_payload() -> dict:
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
		"display": "standalone",
		"background_color": "#ffffff",
		"theme_color": "#2D3748",
		"icons": icons,
	}


@frappe.whitelist(allow_guest=True)
def manifest() -> str:
	payload = _build_manifest_payload()
	frappe.local.response_headers = {"Content-Type": "application/manifest+json"}
	frappe.local.response.update({"type": "json", "data": payload})
	return json.dumps(payload)
