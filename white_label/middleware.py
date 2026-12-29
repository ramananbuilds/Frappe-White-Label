from __future__ import annotations

import html
import json
import re

import frappe

from white_label.adapters.registry import (
	get_adapter,
	get_manifest_apps,
)
from white_label.boot import _get_bootinfo_payload
from white_label.spa_defaults import SPA_DEFAULTS
from white_label.utils.assets import (
	DEFAULT_FALLBACK_LOGO,
	get_image_mime_type,
	is_safe_asset_url,
	safe_public_asset_url,
	sanitize_css_block,
)

# Frappe SPAs (/crm, /helpdesk, /hrms, etc.) ship their own HTML and do not
# extend the website base template, so web_include_js never reaches them.
# This after_request hook rewrites <title>, favicons, apple-touch-icon,
# theme-color, and injects the built SPA bundle on matching prefixes.

INJECTION_MARKER = "<!-- white_label_spa -->"
LOGIN_BG_MARKER = "<!-- white_label_login_bg -->"

_TITLE_RE = re.compile(r"<title\b[^>]*>.*?</title>", re.IGNORECASE | re.DOTALL)
_APPLE_TITLE_RE = re.compile(
	r'(<meta\b[^>]*\bname=["\']apple-mobile-web-app-title["\'][^>]*\bcontent=["\'])[^"\']*(["\'][^>]*>)',
	re.IGNORECASE,
)
_THEME_COLOR_RE = re.compile(
	r'(<meta\b[^>]*\bname=["\']theme-color["\'][^>]*\bcontent=["\'])[^"\']*(["\'][^>]*>)',
	re.IGNORECASE,
)
_ICON_LINK_RE = re.compile(
	r'(<link\b[^>]*\brel=["\'](?:shortcut\s+)?icon["\'][^>]*\bhref=["\'])[^"\']*(["\'][^>]*>)',
	re.IGNORECASE,
)
_APPLE_ICON_RE = re.compile(
	r'(<link\b[^>]*\brel=["\']apple-touch-icon["\'][^>]*\bhref=["\'])[^"\']*(["\'][^>]*>)',
	re.IGNORECASE,
)
_MASK_ICON_RE = re.compile(
	r'(<link\b[^>]*\brel=["\']mask-icon["\'][^>]*\bhref=["\'])[^"\']*(["\'][^>]*>)',
	re.IGNORECASE,
)
_ATTR_RE = re.compile(r'([a-zA-Z_:][a-zA-Z0-9_.:-]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'=<>`]+))')
_TENANT_MANIFEST_APPS = frozenset(get_manifest_apps(include_external=False).keys())
_RAW_TEXT_TAGS = frozenset({"script", "style", "template"})
_HTML_TOKEN_RE = re.compile(
	r"(?P<comment><!--.*?-->)"
	r"|(?P<raw><(?P<raw_tag>script|style|template)\b(?:[^\"'>]|\"[^\"]*\"|'[^']*')*>.*?</(?P=raw_tag)\s*>)"
	r"|(?P<link><link\b(?:[^\"'>]|\"[^\"]*\"|'[^']*')*>)",
	re.IGNORECASE | re.DOTALL,
)


_APPLE_ITUNES_APP_RE = re.compile(
	r'<meta\b[^>]*\bname=["\']apple-itunes-app["\'][^>]*>\s*',
	re.IGNORECASE,
)
_UPSTREAM_SPLASH_HREF_RE = re.compile(
	r"^(?:/assets/(?:helpdesk|crm|hrms|wiki|insights|raven|lms|frappe)/(?:desk/|frontend/|raven/)?(?:manifest/)?apple-splash-|public/manifest/apple-splash-|/splash_screens/)",
	re.IGNORECASE,
)


def _strip_upstream_apple_splash_links(body: str) -> str:
	"""Remove upstream `apple-touch-startup-image` <link> tags pointing at upstream splash JPEGs.

	Handles reversed attribute order, single/double quotes, and multi-line tags.
	Leaves comments, scripts, styles, templates, and custom user-supplied splash links untouched.
	"""
	if not body or "apple-touch-startup-image" not in body.lower():
		return body

	out_parts: list[str] = []
	pos = 0
	for m in _HTML_TOKEN_RE.finditer(body):
		start, end = m.span()
		if start > pos:
			out_parts.append(body[pos:start])
		if m.group("link") is not None:
			tag = m.group("link")
			attrs: dict[str, str] = {}
			for am in _ATTR_RE.finditer(tag):
				k = am.group(1).lower()
				v = am.group(2) if am.group(2) is not None else (am.group(3) if am.group(3) is not None else am.group(4) or "")
				attrs[k] = v
			rel_tokens = {t.strip().lower() for t in (attrs.get("rel") or "").split() if t.strip()}
			href = (attrs.get("href") or "").strip()
			if "apple-touch-startup-image" in rel_tokens and _UPSTREAM_SPLASH_HREF_RE.match(href):
				# Drop upstream splash reference cleanly (skip trailing newline/indent if standalone).
				pos = end
				continue
			out_parts.append(tag)
		else:
			out_parts.append(m.group(0))
		pos = end
	if pos < len(body):
		out_parts.append(body[pos:])
	return "".join(out_parts)


def _is_manifest_link_tag(tag_html: str) -> bool:
	for m in _ATTR_RE.finditer(tag_html):
		name = m.group(1).lower()
		if name != "rel":
			continue
		val = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else m.group(4) or "")
		tokens = {tok.strip().lower() for tok in val.split() if tok.strip()}
		if "manifest" in tokens:
			return True
	return False


def _rewrite_manifest_links(body: str, manifest_href: str) -> str:
	"""Collapse all active HTML <link rel='manifest'> tags into EXACTLY ONE branded link.

	Skips HTML comments (<!-- ... -->), <script>, <style>, and <template> blocks,
	as well as escaped HTML entities (&lt;link ...&gt;). Handles reversed attribute
	order, single/double quotes, whitespace/newlines, extra attributes, and duplicates.
	"""
	new_tag = f'<link rel="manifest" href="{html.escape(manifest_href, quote=True)}">'
	replaced = False
	out_parts: list[str] = []
	pos = 0

	for m in _HTML_TOKEN_RE.finditer(body):
		start, end = m.span()
		if start > pos:
			out_parts.append(body[pos:start])
		if m.group("link") is not None:
			tag = m.group("link")
			if _is_manifest_link_tag(tag):
				if not replaced:
					out_parts.append(new_tag)
					replaced = True
				# Drop duplicate active manifest tags.
			else:
				out_parts.append(tag)
		else:
			# Preserve comments, script, style, and template blocks verbatim!
			out_parts.append(m.group(0))
		pos = end

	if pos < len(body):
		out_parts.append(body[pos:])

	updated = "".join(out_parts)
	if not replaced:
		if "</head>" in updated:
			updated = updated.replace("</head>", f"{new_tag}\n</head>", 1)
		elif "</body>" in updated:
			updated = updated.replace("</body>", f"{new_tag}\n</body>", 1)
		else:
			updated = f"{updated}\n{new_tag}"
	return updated

_LOGIN_PATHS = frozenset({
	"/login",
	"/update-password",
	"/signup",
	"/forgot-password",
	"/reset-password",
	"/activate",
	"/verify-email",
	"/403",
	"/404",
})


def after_response(response=None, request=None):
	try:
		if response is None or request is None:
			return
		if not _should_process(response):
			return
		path = (request.path or "/").rstrip("/") or "/"
		config = _get_bootinfo_payload()
		if not config or not config.get("enabled"):
			return

		if path in _LOGIN_PATHS:
			_inject_login_assets(response, config)
			return

		match = _match_spa(path, config)
		if match:
			app_name, app_cfg, spa = match
			_inject_spa_response(response, config, app_name, app_cfg, spa)
			return

		# Published Wiki pages live under arbitrary space routes (e.g. /docs/*);
		# swap ONLY their upstream favicon when White Label is enabled and Wiki
		# branding has not been explicitly disabled, leaving customer content intact.
		if "wiki" not in set(config.get("disabled_spa_apps") or []):
			_rewrite_wiki_page_favicon(response, config)
	except Exception:
		try:
			frappe.log_error(title="white_label.middleware.after_response failed")
		except Exception:
			pass


def _should_process(response) -> bool:
	headers = getattr(response, "headers", None)
	if not headers:
		return False
	status_code = getattr(response, "status_code", 200)
	if isinstance(status_code, int) and 300 <= status_code < 400:
		return False
	if getattr(response, "direct_passthrough", False):
		return False
	if headers.get("Content-Encoding"):
		return False
	ct = (headers.get("Content-Type") or "").lower()
	return ct.startswith("text/html")


def _is_html(response) -> bool:
	"""Backwards-compatible helper used by tests."""
	ct = (response.headers.get("Content-Type", "") if response and response.headers else "").lower()
	return ct.startswith("text/html")


def _match_spa(path: str, config: dict) -> tuple[str, dict, dict] | None:
	# 1. Explicit App Branding Config entries (matches even when per-app is_active=0
	#    while global White Label is enabled, unless spa.inject_bundle is explicitly False).
	for app_name, app_cfg in (config.get("apps") or {}).items():
		if not isinstance(app_cfg, dict):
			continue
		spa = app_cfg.get("spa") or {}
		if not spa.get("is_spa"):
			continue
		if spa.get("inject_bundle") is False and app_cfg.get("is_active"):
			continue
		prefix = (spa.get("route_prefix") or "").rstrip("/")
		if not prefix:
			continue
		if path == prefix or path.startswith(prefix + "/"):
			effective_spa = dict(spa)
			effective_spa.setdefault("inject_bundle", True)
			return app_name, app_cfg, effective_spa

	# 2. Fallback to built-in SPA_DEFAULTS prefixes (e.g. before sync_installed_apps runs
	#    or for newly installed HRMS/CRM/Helpdesk/Wiki), honoring explicit opt-outs.
	disabled_spa = set(config.get("disabled_spa_apps") or [])
	for app_name, defaults in SPA_DEFAULTS.items():
		if app_name in disabled_spa:
			continue
		prefix = (defaults.get("route_prefix") or "").rstrip("/")
		if not prefix:
			continue
		if path == prefix or path.startswith(prefix + "/"):
			app_cfg = (config.get("apps") or {}).get(app_name) or {"is_active": False}
			effective_spa = {
				"is_spa": True,
				"route_prefix": prefix,
				"inject_bundle": True,
				"hide_about": list(defaults.get("hide_about") or []),
				"hide_help": list(defaults.get("hide_help") or []),
				"hide_onboarding": list(defaults.get("hide_onboarding") or []),
				"hide_extra": list(defaults.get("hide_extra") or []),
				"logo_replace": list(defaults.get("logo_replace") or []),
			}
			return app_name, app_cfg, effective_spa
	return None


def _resolve_bundled_asset(asset_name: str) -> str | None:
	try:
		from frappe.utils import get_assets_json

		manifest = get_assets_json() or {}
		resolved = manifest.get(asset_name)
		if isinstance(resolved, str) and resolved:
			return resolved if resolved.startswith("/assets/") else f"/assets/{resolved.lstrip('/')}"
	except Exception:
		pass
	return None


def _safe_inline_json(data: dict) -> str:
	raw = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
	return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _format_browser_title(config: dict, app_cfg: dict, app_name: str) -> str:
	custom = (app_cfg.get("custom_title") or "").strip() if app_cfg.get("is_active") else ""
	brand = (config.get("product_name") or config.get("brand_name") or "").strip()
	app_label = custom or get_adapter(app_name, include_external=False).display_label
	fmt = (config.get("browser_title_format") or "").strip()
	if fmt and brand:
		return fmt.replace("{app}", app_label).replace("{brand}", brand)
	if custom:
		return custom
	if brand:
		return f"{app_label} · {brand}"
	return app_label


def _inject_login_assets(response, config: dict) -> None:
	assets = config.get("assets") or {}
	login_bg = safe_public_asset_url(assets.get("login_background"))
	login_logo = safe_public_asset_url(assets.get("login_logo")) or safe_public_asset_url(assets.get("logo"))
	favicon = safe_public_asset_url(assets.get("favicon")) or safe_public_asset_url(assets.get("square_icon")) or login_logo
	brand = (config.get("product_name") or config.get("brand_name") or "").strip()

	try:
		body = response.get_data(as_text=True)
	except Exception:
		return
	if not body or LOGIN_BG_MARKER in body:
		return

	changed = False
	if favicon:
		esc_fav = html.escape(favicon, quote=True)
		new_body, subs = _ICON_LINK_RE.subn(rf"\g<1>{esc_fav}\g<2>", body)
		if subs:
			body = new_body
			changed = True
		new_body, subs2 = _APPLE_ICON_RE.subn(rf"\g<1>{esc_fav}\g<2>", body)
		if subs2:
			body = new_body
			changed = True

	if brand and "<title" in body.lower():
		def _title_sub(m):
			inner = m.group(0)
			if re.search(r"frappe|erpnext", inner, re.IGNORECASE):
				return f"<title>{html.escape(brand, quote=True)}</title>"
			return inner
		new_body, subs = _TITLE_RE.subn(_title_sub, body, count=1)
		if subs and new_body != body:
			body = new_body
			changed = True

	style_parts = ["img.app-logo { display: inline-block; visibility: visible; } img.app-logo { object-fit: contain; }"]
	if login_bg:
		safe_bg = html.escape(login_bg, quote=True).replace("'", "%27").replace(")", "%29")
		style_parts.append(
			"body[data-path=\"login\"], body[data-path=\"signup\"], body[data-path=\"update-password\"], "
			"body[data-path=\"forgot-password\"], body[data-path=\"reset-password\"] {"
			f" background-image: url('{safe_bg}') !important;"
			" background-size: cover !important;"
			" background-position: center !important;"
			" background-repeat: no-repeat !important;"
			" background-attachment: fixed !important;"
			"}"
		)

	style = f"{LOGIN_BG_MARKER}\n<style data-wl=\"login-bg\">{' '.join(style_parts)}</style>\n"
	if "</head>" in body:
		body = body.replace("</head>", style + "</head>", 1)
		changed = True
	elif "</body>" in body:
		body = body.replace("</body>", style + "</body>", 1)
		changed = True

	if changed:
		_set_response_body(response, body)


def _rewrite_wiki_page_favicon(response, config: dict) -> None:
	"""Brand ONLY the upstream Wiki favicon & site suffix on published Wiki pages (/docs/*).

	Never alters customer document titles or authored content.
	"""
	try:
		body = response.get_data(as_text=True)
	except Exception:
		return
	if not body or "frappe-wiki-favicon.png" not in body:
		return

	assets = config.get("assets") or {}
	app_cfg = (config.get("apps") or {}).get("wiki") or {}
	favicon = (
		safe_public_asset_url(app_cfg.get("custom_favicon"))
		or safe_public_asset_url(app_cfg.get("custom_square_icon"))
		or safe_public_asset_url(app_cfg.get("custom_compact_symbol"))
		or safe_public_asset_url(assets.get("favicon"))
		or safe_public_asset_url(assets.get("square_icon"))
		or DEFAULT_FALLBACK_LOGO
	)
	updated = body.replace("/assets/wiki/images/frappe-wiki-favicon.png", html.escape(favicon, quote=True))
	brand = (app_cfg.get("custom_title") if app_cfg.get("is_active") else None) or (config.get("product_name") or config.get("brand_name") or "").strip()
	if brand:
		updated = updated.replace("| Frappe Wiki</title>", f"| {html.escape(brand, quote=True)}</title>")
	if updated != body:
		_set_response_body(response, updated)


def _rewrite_spa_head_metadata(body: str, config: dict, app_cfg: dict, app_name: str = "") -> str:
	title = _format_browser_title(config, app_cfg, app_name) if app_name else (app_cfg.get("custom_title") or config.get("brand_name") or "").strip()
	if title:
		escaped_title = html.escape(title, quote=True)
		new_body, subs = _TITLE_RE.subn(f"<title>{escaped_title}</title>", body, count=1)
		if subs:
			body = new_body
		body = _APPLE_TITLE_RE.sub(rf"\g<1>{escaped_title}\g<2>", body)

	assets = config.get("assets") or {}
	favicon = (
		safe_public_asset_url(app_cfg.get("custom_favicon"))
		or safe_public_asset_url(app_cfg.get("custom_square_icon"))
		or safe_public_asset_url(app_cfg.get("custom_compact_symbol"))
		or safe_public_asset_url(assets.get("favicon"))
		or safe_public_asset_url(assets.get("square_icon"))
		or safe_public_asset_url(app_cfg.get("custom_logo"))
		or safe_public_asset_url(assets.get("logo"))
		or DEFAULT_FALLBACK_LOGO
	)
	escaped_favicon = html.escape(favicon, quote=True)
	body = _ICON_LINK_RE.sub(rf"\g<1>{escaped_favicon}\g<2>", body)
	body = _APPLE_ICON_RE.sub(rf"\g<1>{escaped_favicon}\g<2>", body)
	body = _MASK_ICON_RE.sub(rf"\g<1>{escaped_favicon}\g<2>", body)

	primary_color = ((config.get("theme") or {}).get("vars") or {}).get("--wl-primary")
	if primary_color:
		body = _THEME_COLOR_RE.sub(rf"\g<1>{html.escape(primary_color, quote=True)}\g<2>", body)

	# Rewrite static upstream PWA manifest links to exactly ONE dynamic per-tenant manifest link,
	# and remove upstream apple-touch-startup-image splash references for branded SPAs.
	disabled_spa = set(config.get("disabled_spa_apps") or [])
	if app_name not in disabled_spa:
		body = _strip_upstream_apple_splash_links(body)
		# Raven embeds an Apple Smart App Banner pointing at the upstream iOS binary (id=6741682327).
		if app_name == "raven" and (config.get("visibility") or {}).get("hide_promotional_integrations", True):
			body = _APPLE_ITUNES_APP_RE.sub("", body)
	if app_name in _TENANT_MANIFEST_APPS and app_name not in disabled_spa and config.get("pwa_manifest_enabled", True):
		body = _rewrite_manifest_links(body, f"/wl-manifest-{app_name}.json")

	_ = get_image_mime_type(favicon)
	return body


def _inject_spa_response(response, config: dict, app_name: str, app_cfg: dict, spa: dict) -> None:
	try:
		body = response.get_data(as_text=True)
	except Exception:
		return
	if not body:
		return

	updated = _rewrite_spa_head_metadata(body, config, app_cfg, app_name=app_name)

	if INJECTION_MARKER not in updated:
		theme_block = _theme_style_block(config)
		inline_config = (
			"<script>"
			f"window.__white_label_spa_prefix = {_safe_inline_json({'prefix': spa.get('route_prefix'), 'app': app_name})}.prefix;"
			f"window.__white_label_spa_app = {_safe_inline_json({'app': app_name})}.app;"
			f"window.white_label = {_safe_inline_json(config)};"
			"</script>"
		)

		head_tags = [INJECTION_MARKER]
		if theme_block:
			head_tags.append(theme_block)

		css_url = _resolve_bundled_asset("white_label.bundle.css")
		if css_url:
			head_tags.append(f'<link rel="stylesheet" href="{html.escape(css_url, quote=True)}">')

		js_url = _resolve_bundled_asset("white_label_spa.bundle.js")
		body_tags = [inline_config]
		if js_url:
			body_tags.append(f'<script src="{html.escape(js_url, quote=True)}"></script>')

		head_injection = "\n".join(head_tags) + "\n"
		body_injection = "\n".join(body_tags) + "\n"

		if "</head>" in updated:
			updated = updated.replace("</head>", head_injection + "</head>", 1)
		else:
			body_injection = head_injection + body_injection

		if "</body>" in updated:
			updated = updated.replace("</body>", body_injection + "</body>", 1)
		elif "</html>" in updated:
			updated = updated.replace("</html>", body_injection + "</html>", 1)
		else:
			updated = updated + body_injection

	if updated != body:
		_set_response_body(response, updated)


def _set_response_body(response, body: str) -> None:
	response.set_data(body)
	try:
		encoded = response.get_data()
		if isinstance(encoded, (bytes, bytearray)):
			response.headers["Content-Length"] = str(len(encoded))
		else:
			response.headers["Content-Length"] = str(len(str(encoded).encode("utf-8")))
	except Exception:
		pass


def _theme_style_block(config: dict | None = None) -> str:
	try:
		payload = config if config is not None else _get_bootinfo_payload()
		theme = (payload or {}).get("theme") or {}
		if not theme.get("enabled"):
			return ""
		decls = "; ".join(f"{k}: {v}" for k, v in (theme.get("vars") or {}).items() if k and v)
		extra = sanitize_css_block(theme.get("extra_css_variables") or "")
		if not decls and not extra:
			return ""
		font_url = theme.get("font_import_url")
		font_import = ""
		if font_url and is_safe_asset_url(font_url, allow_external=True, allow_private=False):
			font_import = f'<link rel="stylesheet" href="{html.escape(font_url, quote=True)}">'
		style_body = sanitize_css_block(f":root {{ {decls}; {extra} }}")
		return f"{font_import}<style data-wl=\"theme\">{style_body}</style>"
	except Exception:
		return ""
