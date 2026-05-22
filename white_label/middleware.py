from __future__ import annotations

import frappe

from white_label.boot import _get_bootinfo_payload

# Frappe SPAs ship their own HTML and don't extend the website base template,
# so web_include_js never reaches them. We inject the bundle through the
# after_request hook on responses whose path matches a configured SPA prefix.

INJECTION_MARKER = "<!-- white_label_spa -->"


def after_response(response=None, request=None):
	try:
		if response is None or request is None:
			return
		if not _is_html(response):
			return
		path = (request.path or "/").rstrip("/") or "/"
		config = _get_bootinfo_payload()
		if not config or not config.get("enabled"):
			return
		spa = _match_spa(path, config)
		if not spa:
			return
		_inject_bundle(response, spa)
	except Exception:
		frappe.log_error(title="white_label.middleware.after_response failed")


def _is_html(response) -> bool:
	ct = response.headers.get("Content-Type", "") if response and response.headers else ""
	return ct.startswith("text/html")


def _match_spa(path: str, config: dict) -> dict | None:
	for _app_name, app_cfg in (config.get("apps") or {}).items():
		spa = (app_cfg or {}).get("spa") or {}
		if not spa.get("is_spa") or not spa.get("inject_bundle"):
			continue
		prefix = spa.get("route_prefix")
		if not prefix:
			continue
		# /crm matches /crm and /crm/...
		if path == prefix or path.startswith(prefix + "/"):
			return spa
	return None


def _inject_bundle(response, spa: dict) -> None:
	try:
		body = response.get_data(as_text=True)
	except Exception:
		return
	if not body:
		return
	if INJECTION_MARKER in body:
		return

	# Pass the matched route prefix to the bundle through a global so it
	# knows which SPA it's in before the API call returns.
	inline_config = (
		"<script>window.__white_label_spa_prefix = "
		f"{frappe.as_json(spa.get('route_prefix'))};</script>"
	)

	theme_block = _theme_style_block()
	tags = [
		INJECTION_MARKER,
		theme_block,
		inline_config,
		# Production esbuild writes to /dist/, source builds keep /js/.
		# Try both so the same bundle works in either layout.
		'<script src="/assets/white_label/dist/js/white_label_spa.bundle.js" '
		'onerror="this.onerror=null;this.src=\'/assets/white_label/js/white_label_spa.bundle.js\';"></script>',
		'<link rel="stylesheet" href="/assets/white_label/dist/css/white_label.bundle.css" '
		'onerror="this.onerror=null;this.href=\'/assets/white_label/css/white_label.bundle.css\';">',
	]
	injection = "\n".join(tags) + "\n"

	if "</body>" in body:
		body = body.replace("</body>", injection + "</body>", 1)
	elif "</html>" in body:
		body = body.replace("</html>", injection + "</html>", 1)
	else:
		body = body + injection

	response.set_data(body)
	# Werkzeug usually recalculates Content-Length but be explicit.
	try:
		response.headers["Content-Length"] = str(len(response.get_data()))
	except Exception:
		pass


def _theme_style_block() -> str:
	try:
		payload = _get_bootinfo_payload()
		theme = (payload or {}).get("theme") or {}
		if not theme.get("enabled"):
			return ""
		decls = "; ".join(f"{k}: {v}" for k, v in (theme.get("vars") or {}).items())
		if not decls and not theme.get("extra_css_variables"):
			return ""
		extra = theme.get("extra_css_variables") or ""
		font_import = (
			f'<link rel="stylesheet" href="{theme["font_import_url"]}">'
			if theme.get("font_import_url")
			else ""
		)
		return f"{font_import}<style>:root {{ {decls}; {extra} }}</style>"
	except Exception:
		return ""
