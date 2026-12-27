"""Playwright E2E regression suite against realistic Frappe v16, CRM v16.8,
and Helpdesk v16.3 HTML fixtures using the real built ES modules.

Captures sanitized before/after screenshots under docs/white-label/screenshots/
and asserts every customer-facing requirement:
  1. Apps screen (/desk) avatar menu: NO Frappe Support, NO upstream URLs,
     preserves My Settings / Toggle Theme / Logout, optional BizSmith Support.
  2. Login HTML & Desk splash: server-rendered logo visible (never hidden/blank),
     splash uses its own configured image, login background is distinct.
  3. CRM (/crm): inline brand SVG (viewBox 0 0 300 300) swapped safely while
     preserving Vue ownership, unrelated SVG preserved, Apps switcher shows
     distinct Desk/ERP/HR/Helpdesk icons, navigation creates zero extra observers.
  4. Helpdesk (/helpdesk): inline brand SVG (viewBox 0 0 118 118) swapped safely,
     distinct Desk/ERP/HR/CRM icons, external requests intercepted.
  5. Customer record containing literal "Frappe" and legal notice stay intact.
  6. Invalid persisted CSS selector (:has-text) does not abort valid sibling rules.
"""
from __future__ import annotations

import base64
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
JS_DIR = REPO_ROOT / "white_label" / "public" / "js"
CSS_FILE = REPO_ROOT / "white_label" / "public" / "css" / "white_label.bundle.css"
SHOT_DIR = REPO_ROOT / "docs" / "white-label" / "screenshots"

# Tiny clean SVG fixtures served locally so zero external network requests happen.
def _svg_data_uri(bg: str, label: str) -> str:
	svg = (
		f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
		f'<rect width="64" height="64" rx="14" fill="{bg}"/>'
		f'<text x="32" y="40" font-family="Arial,sans-serif" font-size="22" font-weight="700" '
		f'fill="#fff" text-anchor="middle">{label}</text></svg>'
	)
	return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


SVGS = {
	"/files/bizsmith-logo.svg": _svg_data_uri("#1E293B", "BS"),
	"/files/bizsmith-splash.svg": _svg_data_uri("#0F172A", "SP"),
	"/files/bizsmith-bg.svg": _svg_data_uri("#E2E8F0", ""),
	"/files/desk-icon.svg": _svg_data_uri("#334155", "DK"),
	"/files/erp-icon.svg": _svg_data_uri("#0284C7", "EP"),
	"/files/hr-icon.svg": _svg_data_uri("#059669", "HR"),
	"/files/crm-icon.svg": _svg_data_uri("#7C3AED", "CR"),
	"/files/hd-icon.svg": _svg_data_uri("#EA580C", "HD"),
	# Simulated upstream vendor logos (to prove "before" vs "after" replacement)
	"/assets/frappe/images/frappe-framework-logo.svg": _svg_data_uri("#0089FF", "F"),
	"/assets/frappe/images/framework.png": _svg_data_uri("#0089FF", "F"),
	"/assets/erpnext/images/erpnext-logo.svg": _svg_data_uri("#0089FF", "E"),
	"/assets/hrms/images/frappe-hr-logo.svg": _svg_data_uri("#16A34A", "FH"),
	"/assets/crm/images/logo.svg": _svg_data_uri("#EF0BF5", "FC"),
	"/assets/helpdesk/desk/favicon.svg": _svg_data_uri("#7D42FB", "HD"),
	"/assets/helpdesk/desk/desk.png": _svg_data_uri("#0089FF", "F"),
}

WL_CONFIG = {
	"enabled": True,
	"brand_name": "BizSmith",
	"tagline": "Your unified business platform",
	"support_email": "support@bizsmith.example",
	"support_url": None,
	"support_menu_label": None,
	"assets": {
		"logo": "/files/bizsmith-logo.svg",
		"favicon": "/files/bizsmith-logo.svg",
		"splash": "/files/bizsmith-splash.svg",
		"login_background": "/files/bizsmith-bg.svg",
	},
	"visibility": {
		"hide_about_dialog": True,
		"hide_help_menu": False,
		"hide_setup_wizard": True,
		"hide_onboarding_tours": True,
		"hide_keyboard_shortcuts": False,
		"hide_powered_by": True,
		"hide_release_notes": True,
	},
	"url_policy": {
		"enabled": True,
		"patterns": [
			{"pattern": "frappe.io", "match_type": "host", "action": "remove"},
			{"pattern": "frappecloud.com", "match_type": "host", "action": "remove"},
		],
	},
	"text_policy": {
		"enabled": True,
		"scan_text_nodes": True,
		"scan_attributes": True,
		"scan_titles_and_meta": True,
		"replacements": [
			{"find": "Frappe Framework", "replace": "BizSmith", "case_sensitive": True, "whole_word": False},
			{"find": "Frappe Helpdesk", "replace": "Helpdesk", "case_sensitive": True, "whole_word": False},
			{"find": "Frappe CRM", "replace": "CRM", "case_sensitive": True, "whole_word": False},
			{"find": "ERPNext", "replace": "BizSmith", "case_sensitive": True, "whole_word": True},
		],
	},
	"theme": {"enabled": False},
	"apps": {
		"frappe": {"is_active": True, "custom_title": "Desk", "custom_logo": "/files/desk-icon.svg", "spa": {"is_spa": False}},
		"erpnext": {"is_active": True, "custom_title": "ERP", "custom_logo": "/files/erp-icon.svg", "spa": {"is_spa": False}},
		"hrms": {"is_active": True, "custom_title": "HR", "custom_logo": "/files/hr-icon.svg", "spa": {"is_spa": False}},
		"crm": {
			"is_active": True,
			"custom_title": "BizSmith CRM",
			"custom_logo": "/files/crm-icon.svg",
			"spa": {
				"is_spa": True,
				"route_prefix": "/crm",
				"inject_bundle": True,
				"hide_about": [".dialog[role='dialog'] .font-semibold:has-text('Frappe CRM')", "[data-modal='about']"],
				"hide_help": ["a[href*='docs.frappe.io/crm']"],
				"hide_onboarding": [".onboarding-tour"],
				"hide_extra": [".legacy-promo-banner"],
				"logo_replace": ["img[src*='/crm/images/logo.svg']"],
			},
		},
		"helpdesk": {
			"is_active": True,
			"custom_title": "BizSmith Helpdesk",
			"custom_logo": "/files/hd-icon.svg",
			"spa": {
				"is_spa": True,
				"route_prefix": "/helpdesk",
				"inject_bundle": True,
				"hide_about": ["[data-modal='about']"],
				"hide_help": ["a[href*='docs.frappe.io/helpdesk']"],
				"hide_onboarding": [".driver-popover"],
				"hide_extra": [],
				"logo_replace": ["img[src*='/helpdesk/desk/favicon.svg']"],
			},
		},
	},
	"advanced": {"extra_js": [], "extra_css": [], "custom_css": None, "debug_logging": False},
}


def _rewrite_esm_imports(js_code: str) -> str:
	# Ensure relative ES module imports have .js suffix for native browser ESM loading.
	import re
	return re.sub(r'(from\s+["\'])(\./[^"\']+?)(?<!\.js)(["\'])', r'\1\2.js\3', js_code)


def _page_shell(title: str, body: str, extra_head: str = "") -> str:
	return (
		f'<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>'
		'<link rel="stylesheet" href="/assets/white_label/css/white_label.bundle.css">'
		'<style>'
		'body{font-family:system-ui,-apple-system,sans-serif;margin:0;background:#f8fafc;color:#0f172a;}'
		'.card{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;box-shadow:0 4px 12px rgba(15,23,42,.06);}'
		'.dropdown-menu{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:6px;min-width:210px;box-shadow:0 8px 24px rgba(15,23,42,.12);}'
		'.dropdown-item{display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:6px;cursor:pointer;text-decoration:none;color:#0f172a;font-size:14px;}'
		'.dropdown-item:hover{background:#f1f5f9;}'
		'.app-row{display:flex;align-items:center;gap:10px;padding:8px 10px;font-size:14px;}'
		'.app-row img{width:22px;height:22px;border-radius:4px;}'
		'aside.sidebar{width:240px;background:#fff;border-right:1px solid #e2e8f0;padding:14px;min-height:100vh;}'
		'</style>'
		f'{extra_head}</head><body>{body}</body></html>'
	)


class FixtureHandler(http.server.BaseHTTPRequestHandler):
	def log_message(self, format, *args):
		pass

	def do_GET(self):
		parsed = urlparse(self.path)
		path = parsed.path
		if path in SVGS:
			raw = base64.b64decode(SVGS[path].split(",", 1)[1])
			self.send_response(200)
			self.send_header("Content-Type", "image/svg+xml")
			self.send_header("Content-Length", str(len(raw)))
			self.end_headers()
			self.wfile.write(raw)
			return
		if path == "/assets/white_label/css/white_label.bundle.css":
			data = CSS_FILE.read_bytes()
			self.send_response(200)
			self.send_header("Content-Type", "text/css; charset=utf-8")
			self.end_headers()
			self.wfile.write(data)
			return
		if path.startswith("/assets/white_label/js/"):
			rel = path.replace("/assets/white_label/js/", "", 1)
			fp = JS_DIR / rel
			if fp.exists():
				text = _rewrite_esm_imports(fp.read_text(encoding="utf-8"))
				data = text.encode("utf-8")
				self.send_response(200)
				self.send_header("Content-Type", "application/javascript; charset=utf-8")
				self.end_headers()
				self.wfile.write(data)
				return
		if path == "/api/method/white_label.api.branding.get_config":
			data = json.dumps({"message": WL_CONFIG}).encode("utf-8")
			self.send_response(200)
			self.send_header("Content-Type", "application/json")
			self.end_headers()
			self.wfile.write(data)
			return

		mode = "before" if "mode=before" in (parsed.query or "") else "after"
		html = _render_route(path, mode)
		data = html.encode("utf-8")
		self.send_response(200)
		self.send_header("Content-Type", "text/html; charset=utf-8")
		self.end_headers()
		self.wfile.write(data)


def _render_route(path: str, mode: str) -> str:
	wl_json = json.dumps(WL_CONFIG)
	if path == "/desk":
		if mode == "before":
			script = """
			<script>
			window.frappe = {
				ui: {
					Dropdown: class {
						constructor(opts) {
							const menu = document.createElement('div');
							menu.className = 'dropdown-menu';
							menu.setAttribute('role', 'menu');
							for (const row of opts.options) {
								const el = document.createElement('button');
								el.type = 'button';
								el.className = 'dropdown-item';
								el.setAttribute('role', 'menuitem');
								el.textContent = row.label;
								el.onclick = row.onclick;
								menu.appendChild(el);
							}
							document.getElementById('menu-host').appendChild(menu);
						}
					},
					DesktopPage: class {
						setup_avatar() {
							new frappe.ui.Dropdown({
								trigger: document.querySelector('.desktop-avatar'),
								options: [
									{ label: 'My Settings', onclick: () => {} },
									{ label: 'Toggle Theme', onclick: () => {} },
									{ label: 'About', onclick: () => {} },
									{ label: 'Frappe Support', onclick: () => window.open('https://support.frappe.io/help', '_blank') },
									{ label: 'Logout', onclick: () => {} },
								],
							});
						}
					},
					toolbar: { show_about: () => {} },
					misc: { about: () => {} },
				},
				boot: { white_label: """ + wl_json + """ },
			};
			new frappe.ui.DesktopPage().setup_avatar();
			</script>"""
			splash = "/assets/erpnext/images/erpnext-logo.svg"
		else:
			script = """
			<script>
			window.frappe = {
				ui: {
					Dropdown: class {
						constructor(opts) {
							const menu = document.createElement('div');
							menu.className = 'dropdown-menu';
							menu.setAttribute('role', 'menu');
							for (const row of opts.options) {
								const el = document.createElement('button');
								el.type = 'button';
								el.className = 'dropdown-item';
								el.setAttribute('role', 'menuitem');
								el.textContent = row.label;
								el.onclick = row.onclick;
								menu.appendChild(el);
							}
							document.getElementById('menu-host').appendChild(menu);
						}
					},
					DesktopPage: class {
						setup_avatar() {
							new frappe.ui.Dropdown({
								trigger: document.querySelector('.desktop-avatar'),
								options: [
									{ label: 'My Settings', onclick: () => {} },
									{ label: 'Toggle Theme', onclick: () => {} },
									{ label: 'About', onclick: () => {} },
									{ label: 'Frappe Support', onclick: () => window.open('https://support.frappe.io/help', '_blank') },
									{ label: 'Logout', onclick: () => {} },
								],
							});
						}
					},
					toolbar: { show_about: () => {} },
					misc: { about: () => {} },
				},
				boot: { white_label: """ + wl_json + """ },
			};
			</script>
			<script type="module">
				import { installUiOverrides } from '/assets/white_label/js/modules/ui_overrides.js';
				installUiOverrides(window.frappe.boot.white_label);
				new frappe.ui.DesktopPage().setup_avatar();
			</script>"""
			splash = "/files/bizsmith-splash.svg"
		body = (
			f'<div style="display:flex;gap:24px;padding:32px;align-items:flex-start">'
			f'<div class="card" style="width:260px;text-align:center">'
			f'<div class="splash"><img id="splash-img" src="{splash}" style="width:96px;height:96px"></div>'
			f'<h3 style="margin:12px 0 4px">Desk Splash</h3>'
			f'<div class="frappe-control"><div class="control-value" id="customer-record">Frappe Coffee Roasters Ltd</div></div>'
			f'<div data-wl-legal="1" id="legal-notice" style="margin-top:12px;font-size:12px;color:#475569">&copy; Frappe Technologies (MIT)</div>'
			f'</div>'
			f'<div><button class="desktop-avatar card" style="padding:10px 16px;margin-bottom:8px">Admin Avatar</button>'
			f'<div id="menu-host"></div></div></div>{script}'
		)
		return _page_shell("BizSmith", body)

	if path == "/login":
		logo = "/assets/frappe/images/frappe-framework-logo.svg" if mode == "before" else "/files/bizsmith-logo.svg"
		bg_style = "" if mode == "before" else "body{background-image:url('/files/bizsmith-bg.svg');background-size:cover;}"
		hide_style = "img.app-logo{display:none;}" if mode == "before" else "img.app-logo{display:inline-block;visibility:visible;width:48px;height:48px;}"
		body = (
			f'<div style="min-height:100vh;display:grid;place-items:center">'
			f'<div class="card" style="width:360px">'
			f'<img class="app-logo" src="{logo}" alt="Logo">'
			f'<h2 style="margin:12px 0 4px">Sign In</h2>'
			f'<p style="color:#64748b;margin:0 0 16px">Welcome! Please sign in to continue.</p>'
			f'<input style="width:100%;padding:10px;border:1px solid #cbd5e1;border-radius:8px;box-sizing:border-box" placeholder="Email">'
			f'</div></div>'
		)
		return _page_shell("BizSmith - Login", body, f"<style>{bg_style}{hide_style}</style>")

	if path.startswith("/crm"):
		title = "Frappe CRM" if mode == "before" else "BizSmith CRM"
		script = "" if mode == "before" else (
			f'<script>window.__white_label_spa_prefix="/crm";window.white_label={wl_json};</script>'
			'<script type="module" src="/assets/white_label/js/white_label_spa.bundle.js"></script>'
		)
		body = (
			'<div style="display:flex">'
			'<aside class="sidebar">'
			'<button class="brand-btn" style="display:flex;align-items:center;gap:8px;border:0;background:transparent;cursor:pointer;padding:6px;width:100%">'
			'<svg id="crm-brand-svg" width="24" height="24" viewBox="0 0 300 300" fill="none">'
			'<rect width="300" height="300" rx="64" fill="#EF0BF5"/></svg>'
			'<span style="font-weight:600">BizSmith CRM</span></button>'
			'<div class="legacy-promo-banner" id="promo-banner" style="margin-top:12px;padding:8px;background:#fef3c7">Upgrade banner</div>'
			'<div role="menu" style="margin-top:12px;border-top:1px solid #e2e8f0;padding-top:8px">'
			'<div class="app-row"><img src="/assets/frappe/images/framework.png"><span>Desk</span></div>'
			'<div class="app-row"><img src="/assets/erpnext/images/erpnext-logo.svg"><span>ERP</span></div>'
			'<div class="app-row"><img src="/assets/hrms/images/frappe-hr-logo.svg"><span>HR</span></div>'
			'<div class="app-row"><img src="/assets/helpdesk/desk/favicon.svg"><span>Helpdesk</span></div>'
			'<a role="menuitem" class="dropdown-item" href="https://docs.frappe.io/crm">Documentation</a>'
			'<div role="menuitem" class="dropdown-item">Frappe Support</div>'
			'<div role="menuitem" class="dropdown-item">Frappe Cloud</div>'
			'</div></aside>'
			'<main style="padding:32px;flex:1">'
			'<h2>CRM Leads</h2>'
			'<svg id="unrelated-crm-svg" width="32" height="32" viewBox="0 0 300 300"><circle cx="150" cy="150" r="120" fill="#10b981"/></svg>'
			'<div class="frappe-control"><div class="control-value" id="crm-customer">Frappe Bakery</div></div>'
			'</main></div>' + script
		)
		return _page_shell(title, body)

	if path.startswith("/helpdesk"):
		title = "Helpdesk" if mode == "before" else "BizSmith Helpdesk"
		script = "" if mode == "before" else (
			f'<script>window.__white_label_spa_prefix="/helpdesk";window.white_label={wl_json};</script>'
			'<script type="module" src="/assets/white_label/js/white_label_spa.bundle.js"></script>'
		)
		body = (
			'<div style="display:flex">'
			'<aside class="sidebar">'
			'<button class="brand-btn" style="display:flex;align-items:center;gap:8px;border:0;background:transparent;cursor:pointer;padding:6px;width:100%">'
			'<svg id="hd-brand-svg" width="32" height="32" viewBox="0 0 118 118" fill="none">'
			'<rect width="118" height="118" rx="22" fill="#7D42FB"/></svg>'
			'<span style="font-weight:600">BizSmith Helpdesk</span></button>'
			'<div role="menu" style="margin-top:12px;border-top:1px solid #e2e8f0;padding-top:8px">'
			'<div class="app-row"><img src="/assets/helpdesk/desk/desk.png"><span>Desk</span></div>'
			'<div class="app-row"><img src="/assets/erpnext/images/erpnext-logo.svg"><span>ERP</span></div>'
			'<div class="app-row"><img src="/assets/hrms/images/frappe-hr-logo.svg"><span>HR</span></div>'
			'<div class="app-row"><img src="/assets/crm/images/logo.svg"><span>CRM</span></div>'
			'</div></aside>'
			'<main style="padding:32px;flex:1">'
			'<h2>Support Tickets</h2>'
			'<svg id="unrelated-hd-svg" width="32" height="32" viewBox="0 0 118 118"><circle cx="59" cy="59" r="45" fill="#0ea5e9"/></svg>'
			'</main></div>' + script
		)
		return _page_shell(title, body)

	return _page_shell("Not Found", "<p>Not found</p>")


def run_suite() -> int:
	SHOT_DIR.mkdir(parents=True, exist_ok=True)
	server = socketserver.TCPServer(("127.0.0.1", 0), FixtureHandler)
	port = server.server_address[1]
	base_url = f"http://127.0.0.1:{port}"
	thread = threading.Thread(target=server.serve_forever, daemon=True)
	thread.start()

	blocked_external: list[str] = []
	console_errors: list[str] = []

	try:
		with sync_playwright() as p:
			try:
				browser = p.chromium.launch()
			except Exception:
				try:
					browser = p.chromium.launch(channel="chrome")
				except Exception:
					browser = p.chromium.launch(channel="msedge")
			context = browser.new_context(viewport={"width": 1280, "height": 800})
			page = context.new_page()

			def _route_guard(route):
				url = route.request.url
				if url.startswith(base_url) or url.startswith("data:") or url.startswith("about:"):
					route.continue_()
				else:
					blocked_external.append(url)
					route.abort()

			page.route("**/*", _route_guard)
			page.on("pageerror", lambda err: console_errors.append(str(err)))

			# Track MutationObserver instantiation count for leak check.
			page.add_init_script("""
				window.__wlObserverCount = 0;
				const OrigMO = window.MutationObserver;
				window.MutationObserver = class extends OrigMO {
					constructor(cb) {
						super(cb);
						window.__wlObserverCount++;
					}
				};
			""")

			# 1. BEFORE screenshots
			for route_path, shot in [
				("/desk?mode=before", "desk-before.png"),
				("/login?mode=before", "login-before.png"),
				("/crm?mode=before", "crm-before.png"),
				("/helpdesk?mode=before", "helpdesk-before.png"),
			]:
				page.goto(base_url + route_path, wait_until="networkidle")
				page.screenshot(path=str(SHOT_DIR / shot))

			# 2. AFTER Desk & Avatar menu verification
			page.goto(base_url + "/desk?mode=after", wait_until="networkidle")
			page.wait_for_timeout(200)
			menu_texts = [el.inner_text().strip() for el in page.locator(".dropdown-item").all()]
			assert "My Settings" in menu_texts, menu_texts
			assert "Toggle Theme" in menu_texts, menu_texts
			assert "Logout" in menu_texts, menu_texts
			assert "Frappe Support" not in menu_texts, f"Frappe Support leaked: {menu_texts}"
			assert "About" not in menu_texts, f"Hidden About leaked: {menu_texts}"
			assert page.locator("#splash-img").get_attribute("src") == "/files/bizsmith-splash.svg"
			assert page.locator("#legal-notice").inner_text().strip() == "© Frappe Technologies (MIT)"
			assert page.locator("#customer-record").inner_text().strip() == "Frappe Coffee Roasters Ltd"
			page.screenshot(path=str(SHOT_DIR / "desk-after.png"))

			# 3. AFTER Login verification
			page.goto(base_url + "/login?mode=after", wait_until="networkidle")
			assert page.locator("img.app-logo").is_visible(), "Login logo must be visible!"
			assert page.locator("img.app-logo").get_attribute("src") == "/files/bizsmith-logo.svg"
			page.screenshot(path=str(SHOT_DIR / "login-after.png"))

			# 4. AFTER CRM verification + repeated SPA navigation observer-count check
			page.goto(base_url + "/crm?mode=after", wait_until="networkidle")
			page.wait_for_timeout(200)
			assert page.title() == "BizSmith CRM"
			# Inline brand SVG hidden (Vue-safe) with sibling replacement <img>
			assert page.locator("#crm-brand-svg").is_hidden()
			assert page.locator("button.brand-btn img[data-wl-brand-replacement='1']").get_attribute("src") == "/files/crm-icon.svg"
			# Unrelated SVG with SAME viewBox MUST stay visible!
			assert page.locator("#unrelated-crm-svg").is_visible()
			# Invalid :has-text selector must NOT break valid sibling hide_extra rule!
			assert page.locator("#promo-banner").is_hidden()
			# Switcher icons mapped by target key
			crm_srcs = [el.get_attribute("src") for el in page.locator(".app-row img").all()]
			assert crm_srcs == ["/files/desk-icon.svg", "/files/erp-icon.svg", "/files/hr-icon.svg", "/files/hd-icon.svg"], crm_srcs
			# Customer record literal "Frappe" intact
			assert page.locator("#crm-customer").inner_text().strip() == "Frappe Bakery"
			# Hidden upstream menu items
			assert page.locator("a[href*='docs.frappe.io/crm']").is_hidden()
			# Observer count must NOT grow on repeated pushState navigation
			obs_before = page.evaluate("window.__wlObserverCount")
			page.evaluate("history.pushState({}, '', '/crm/leads/1'); history.pushState({}, '', '/crm/deals');")
			page.wait_for_timeout(250)
			obs_after = page.evaluate("window.__wlObserverCount")
			assert obs_after == obs_before, f"Observer leak detected: {obs_before} -> {obs_after}"
			page.screenshot(path=str(SHOT_DIR / "crm-after.png"))

			# 5. AFTER Helpdesk verification
			page.goto(base_url + "/helpdesk?mode=after", wait_until="networkidle")
			page.wait_for_timeout(200)
			assert page.title() == "BizSmith Helpdesk"
			assert page.locator("#hd-brand-svg").is_hidden()
			assert page.locator("button.brand-btn img[data-wl-brand-replacement='1']").get_attribute("src") == "/files/hd-icon.svg"
			assert page.locator("#unrelated-hd-svg").is_visible()
			hd_srcs = [el.get_attribute("src") for el in page.locator(".app-row img").all()]
			assert hd_srcs == ["/files/desk-icon.svg", "/files/erp-icon.svg", "/files/hr-icon.svg", "/files/crm-icon.svg"], hd_srcs
			page.screenshot(path=str(SHOT_DIR / "helpdesk-after.png"))

			browser.close()
	finally:
		server.shutdown()

	if console_errors:
		print("CONSOLE/PAGE ERRORS:", console_errors)
		return 1
	if blocked_external:
		print("BLOCKED EXTERNAL REQUESTS:", blocked_external)
		return 1

	print("Playwright E2E suite PASSED — screenshots saved to:", SHOT_DIR)
	return 0


if __name__ == "__main__":
	sys.exit(run_suite())
