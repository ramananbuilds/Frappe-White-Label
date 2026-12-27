from __future__ import annotations

import html
import json
import re

import frappe

from white_label.boot import _get_bootinfo_payload
from white_label.utils.assets import (
	DEFAULT_FALLBACK_LOGO,
	get_image_mime_type,
	is_safe_asset_url,
	safe_public_asset_url,
	sanitize_css_block,
)

# Frappe SPAs ship their own HTML and don't extend the website base template,
# so web_include_js never reaches them. We inject the built bundle and
# server-rendered <title>/meta/favicon through the after_request hook on
# responses whose path matches a configured SPA prefix.

INJECTION_MARKER = "<!-- white_label_spa -->"
LOGIN_BG_MARKER = "<!-- white_label_login_bg -->"

_TITLE_RE = re.compile(r"<title\b[^>]*>.*?</title>", re.IGNORECASE | re.DOTALL)
_APPLE_TITLE_RE = re.compile(
	r'(<meta\b[^>]*\bname=["\']apple-mobile-web-app-title["\'][^>]*\bcontent=["\'])[^"\']*(["\'][^>]*>)',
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

_LOGIN_PATHS = frozenset({"/login", "/update-password", "/signup", "/forgot-password"})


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

		# Inject login background style strictly on login/auth pages when configured.
		if path in _LOGIN_PATHS:
			_inject_login_assets(response, config)
			return

		match = _match_spa(path, config)
		if not match:
			return
		app_name, app_cfg, spa = match
		_inject_spa_response(response, config, app_name, app_cfg, spa)
	except Exception:
		try:
			frappe.log_error(title="white_label.middleware.after_response failed")
		except Exception:
			pass


def _should_process(response) -> bool:
	headers = getattr(response, "headers", None)
	if not headers:
		return False
	# Skip redirects, streaming/passthrough, and pre-compressed responses.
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
	for app_name, app_cfg in (config.get("apps") or {}).items():
		if not isinstance(app_cfg, dict) or not app_cfg.get("is_active"):
			continue
		spa = app_cfg.get("spa") or {}
		if not spa.get("is_spa") or not spa.get("inject_bundle"):
			continue
		prefix = (spa.get("route_prefix") or "").rstrip("/")
		if not prefix:
			continue
		# /crm matches /crm, /crm/, and /crm/leads (not /crm2)
		if path == prefix or path.startswith(prefix + "/"):
			return app_name, app_cfg, spa
	return None


def _resolve_bundled_asset(asset_name: str) -> str | None:
	"""Resolve a bundle name via Frappe's built assets.json manifest.

	Returns None when no built manifest entry exists so we never emit a
	fragile fallback to uncompiled ES module source files.
	"""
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


def _inject_login_assets(response, config: dict) -> None:
	assets = config.get("assets") or {}
	login_bg = safe_public_asset_url(assets.get("login_background"))
	favicon = safe_public_asset_url(assets.get("favicon")) or safe_public_asset_url(assets.get("logo"))
	if not login_bg and not favicon:
		return

	try:
		body = response.get_data(as_text=True)
	except Exception:
		return
	if not body or LOGIN_BG_MARKER in body:
		return

	changed = False
	if favicon:
		new_body, subs = _ICON_LINK_RE.subn(rf"\g<1>{html.escape(favicon, quote=True)}\g<2>", body)
		if subs:
			body = new_body
			changed = True

	if login_bg:
		safe_bg = html.escape(login_bg, quote=True).replace("'", "%27").replace(")", "%29")
		style = (
			f"{LOGIN_BG_MARKER}\n"
			"<style data-wl=\"login-bg\">"
			"body[data-path=\"login\"], body[data-path=\"signup\"], body[data-path=\"update-password\"] {"
			f" background-image: url('{safe_bg}') !important;"
			" background-size: cover !important;"
			" background-position: center !important;"
			" background-repeat: no-repeat !important;"
			" background-attachment: fixed !important;"
			"}"
			"img.app-logo { display: inline-block; visibility: visible; }"
			"</style>\n"
		)
		if "</head>" in body:
			body = body.replace("</head>", style + "</head>", 1)
			changed = True
		elif "</body>" in body:
			body = body.replace("</body>", style + "</body>", 1)
			changed = True

	if changed:
		_set_response_body(response, body)


def _rewrite_spa_head_metadata(body: str, config: dict, app_cfg: dict) -> str:
	"""Rewrite <title>, apple-mobile-web-app-title, and favicons before first paint.

	Replaces the server-side title rewriting previously handled by
	agency_core.spa_title.
	"""
	title = (app_cfg.get("custom_title") or config.get("brand_name") or "").strip()
	if title:
		escaped_title = html.escape(title, quote=True)
		new_body, subs = _TITLE_RE.subn(f"<title>{escaped_title}</title>", body, count=1)
		if subs:
			body = new_body
		body = _APPLE_TITLE_RE.sub(rf"\g<1>{escaped_title}\g<2>", body)

	assets = config.get("assets") or {}
	favicon = (
		safe_public_asset_url(app_cfg.get("custom_favicon"))
		or safe_public_asset_url(assets.get("favicon"))
		or safe_public_asset_url(app_cfg.get("custom_logo"))
		or safe_public_asset_url(assets.get("logo"))
		or DEFAULT_FALLBACK_LOGO
	)
	escaped_favicon = html.escape(favicon, quote=True)
	body = _ICON_LINK_RE.sub(rf"\g<1>{escaped_favicon}\g<2>", body)
	body = _APPLE_ICON_RE.sub(rf"\g<1>{escaped_favicon}\g<2>", body)
	# Keep favicon MIME accurate if we control it (only safe on injected tags).
	_ = get_image_mime_type(favicon)
	return body


def _inject_spa_response(response, config: dict, app_name: str, app_cfg: dict, spa: dict) -> None:
	try:
		body = response.get_data(as_text=True)
	except Exception:
		return
	if not body:
		return

	# Always ensure initial <title> & favicon are branded before first paint.
	updated = _rewrite_spa_head_metadata(body, config, app_cfg)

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
