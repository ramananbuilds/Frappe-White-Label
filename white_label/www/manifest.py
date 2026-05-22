from __future__ import annotations

# Mounted via website_route_rules so it serves at /manifest.json and
# /wl-manifest.json. Reads from White Label Settings.


import json

import frappe

no_cache = True


def get_context(context):
	context.no_cache = 1


@frappe.whitelist(allow_guest=True)
def manifest() -> str:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		brand = (s.enabled and s.brand_name) or "App"
		short = brand[:12]
		logo = (s.assets if False else None) or s.global_logo or "/assets/white_label/images/white-label-logo.svg"
		favicon = s.global_favicon or logo
	except Exception:
		brand = "App"
		short = brand
		logo = "/assets/white_label/images/white-label-logo.svg"
		favicon = logo

	payload = {
		"name": brand,
		"short_name": short,
		"start_url": "/app",
		"display": "standalone",
		"background_color": "#ffffff",
		"theme_color": "#2D3748",
		"icons": [
			{"src": logo, "sizes": "192x192", "type": "image/png", "purpose": "any"},
			{"src": logo, "sizes": "512x512", "type": "image/png", "purpose": "any"},
			{"src": favicon, "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"},
		],
	}
	frappe.local.response_headers = {"Content-Type": "application/manifest+json"}
	frappe.local.response.update({"type": "json", "data": payload})
	return json.dumps(payload)
