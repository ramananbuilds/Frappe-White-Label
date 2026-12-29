"""Frappe Raven adapter (v3 standalone React 19 SPA + Capacitor native mobile)."""
from __future__ import annotations

from white_label.adapters.base import AppAdapterSpec

ADAPTER = AppAdapterSpec(
	app_name="raven",
	display_label="Raven",
	adapter_kind="spa",
	support_level="partial",
	frontend_framework="react",
	supported_versions=">=15.111.0,<=17.0.0-dev",
	required_apps=("frappe",),
	route_prefix="/raven",
	home_route="/raven",
	public_route_patterns=("/raven/invite", "/raven/share-target"),
	manifest_supported=True,
	service_worker_path="/raven/sw.js",
	upstream_logo_paths=(
		"/assets/raven/raven_logo.svg",
		"/assets/raven/icons/raven.svg",
	),
	upstream_logo_prefixes=("/assets/raven/raven_logo", "/assets/raven/icons/"),
	apple_splash_prefixes=("/splash_screens/", "/assets/raven/raven/splash_screens/"),
	label_aliases=("raven", "frappe raven", "connect", "chat"),
	spa_defaults={
		"route_prefix": "/raven",
		"hide_about": ["[data-modal='about']"],
		"hide_help": [
			"a[href*='docs.frappe.io/raven']",
			"a[href*='frappe.io/products/raven']",
		],
		"hide_onboarding": [],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [
			"img[src*='/assets/raven/raven_logo']",
			"img[src*='/assets/raven/icons/raven']",
		],
	},
	capabilities={
		"app_switcher": True,
		"browser_title": True,
		"favicon": True,
		"manifest": True,
		"sidebar_logo": True,
		"login_branding": True,
		"dark_mode": True,
		"email_branding": True,
		"pdf_branding": False,
		"setup_wizard_scrub": False,
		"promo_cards": False,
		"telemetry_toggle": False,
		"native_mobile_app": False,
	},
	protected_content_notes=(
		"Never rewrite message bodies, channel names, workspace names, TipTap editors, code blocks, uploaded files, or shared URLs.",
		"Never interfere with Raven's CORS headers (`raven.api.native`), Socket.IO events, or `/raven/sw.js` service worker.",
		"Avoid heavy document-wide MutationObservers inside virtualized message timelines.",
	),
	limitations=(
		"Raven v3.3.0 ships an independent Capacitor 8 mobile app (`apple-itunes-app` id=6741682327); web White Label cannot rebrand native iOS/Android store binaries.",
		"Live browser verification on v3.3.0 requires local bench with heavy deps (`openai-agents`, `markitdown`, `google-cloud-documentai`, React 19/Vite 8).",
		"Manifest `share_target` (`/raven/share-target`) is preserved automatically when served via White Label.",
	),
)
