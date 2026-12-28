"""Standalone unit tests for core white-label security, branding, menu,
server-render, print, apps, email, manifest, and SPA middleware logic.

Runs cleanly with plain `python -m unittest` (no MariaDB/Bench required)
and is also compatible with `bench --site <site> run-tests`.
"""
from __future__ import annotations

import json
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def _ensure_fake_frappe():
	"""Install a lightweight fake `frappe` module only if real Frappe isn't installed."""
	if "frappe" in sys.modules:
		return False

	fake_frappe = types.ModuleType("frappe")
	fake_local = types.SimpleNamespace()
	fake_cache_store: dict = {}

	class FakeCache:
		def get_value(self, key):
			return fake_cache_store.get(key)

		def set_value(self, key, value, expires_in_sec=None):
			fake_cache_store[key] = value

		def delete_key(self, key):
			fake_cache_store.pop(key, None)

	def whitelist(allow_guest=False, xss_safe=False, methods=None):
		if not methods:
			allowed = ("GET", "POST", "PUT", "DELETE", "QUERY")
		elif isinstance(methods, str):
			allowed = (methods,)
		else:
			allowed = tuple(methods)
		if "GET" in allowed and "QUERY" not in allowed:
			allowed = (*allowed, "QUERY")

		def deco(fn):
			fake_frappe.whitelisted.add(fn)
			fake_frappe.allowed_http_methods_for_whitelisted_func[fn] = allowed
			if allow_guest:
				fake_frappe.guest_methods.add(fn)
			return fn

		return deco

	fake_frappe.local = fake_local
	fake_frappe.response = {}
	fake_frappe.whitelisted = set()
	fake_frappe.guest_methods = set()
	fake_frappe.allowed_http_methods_for_whitelisted_func = {}
	fake_frappe.whitelist = whitelist
	fake_frappe.cache = lambda: FakeCache()
	fake_frappe.log_error = MagicMock()
	fake_frappe.only_for = MagicMock()
	fake_frappe.get_cached_doc = MagicMock()
	fake_frappe.get_doc = MagicMock()
	fake_frappe.get_single = MagicMock()
	fake_frappe.get_all = MagicMock(return_value=[])
	fake_frappe.get_installed_apps = MagicMock(return_value=["frappe", "erpnext", "hrms", "crm", "helpdesk", "white_label"])
	fake_frappe.get_website_settings = MagicMock(return_value=None)
	fake_frappe.get_system_settings = MagicMock(return_value=None)
	fake_frappe.db = types.SimpleNamespace(exists=MagicMock(return_value=True), commit=MagicMock())
	fake_frappe.as_json = json.dumps

	class FakeDocument:
		pass

	fake_model = types.ModuleType("frappe.model")
	fake_doc = types.ModuleType("frappe.model.document")
	fake_doc.Document = FakeDocument
	fake_utils = types.ModuleType("frappe.utils")
	fake_utils.get_assets_json = MagicMock(return_value={
		"white_label_spa.bundle.js": "white_label/dist/js/white_label_spa.bundle.ABC123.js",
		"white_label.bundle.css": "/assets/white_label/dist/css/white_label.bundle.DEF456.css",
	})

	sys.modules["frappe"] = fake_frappe
	sys.modules["frappe.model"] = fake_model
	sys.modules["frappe.model.document"] = fake_doc
	sys.modules["frappe.utils"] = fake_utils
	return True


_USING_FAKE = _ensure_fake_frappe()

import frappe  # noqa: E402
from white_label import boot, email as wl_email, middleware, print_overrides, spa_defaults  # noqa: E402
from white_label.api import apps as wl_apps, brand_sync  # noqa: E402
from white_label.utils import assets, text_replacer  # noqa: E402
from white_label.www import manifest as wl_manifest  # noqa: E402


def _sample_payload(**overrides):
	base = {
		"enabled": True,
		"brand_name": "BizSmith",
		"tagline": "Modern Business Suite",
		"support_email": "support@bizsmith-test.local",
		"support_url": None,
		"support_menu_label": None,
		"assets": {
			"logo": "/files/bizsmith-logo.svg",
			"favicon": "/files/bizsmith-favicon.svg",
			"splash": "/files/bizsmith-splash.png",
			"login_background": "/files/bizsmith-bg.jpg",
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
		"url_policy": {"enabled": True, "patterns": []},
		"text_policy": {"enabled": True, "replacements": []},
		"theme": {"enabled": False},
		"apps": {
			"frappe": {
				"is_active": True,
				"custom_title": "Desk",
				"custom_logo": "/files/desk-icon.png",
				"spa": {"is_spa": False, "inject_bundle": False},
			},
			"erpnext": {
				"is_active": True,
				"custom_title": "ERP",
				"custom_logo": "/files/erp-icon.png",
				"spa": {"is_spa": False, "inject_bundle": False},
			},
			"hrms": {
				"is_active": True,
				"custom_title": "HR",
				"custom_logo": "/files/hr-icon.png",
				"spa": {"is_spa": False, "inject_bundle": False},
			},
			"crm": {
				"is_active": True,
				"custom_title": "BizSmith CRM",
				"custom_logo": "/files/crm-icon.png",
				"custom_favicon": "/files/crm-fav.ico",
				"spa": {"is_spa": True, "route_prefix": "/crm", "inject_bundle": True},
			},
			"helpdesk": {
				"is_active": True,
				"custom_title": "BizSmith Helpdesk",
				"custom_logo": "/files/hd-icon.png",
				"spa": {"is_spa": True, "route_prefix": "/helpdesk", "inject_bundle": True},
			},
		},
	}
	base.update(overrides)
	return base


class FakeHeaders(dict):
	def get(self, key, default=None):
		return super().get(key, default)


class FakeResponse:
	def __init__(self, body: str, content_type: str = "text/html; charset=utf-8", status_code: int = 200, encoding: str | None = None):
		self._body = body.encode("utf-8")
		self.headers = FakeHeaders({"Content-Type": content_type})
		if encoding:
			self.headers["Content-Encoding"] = encoding
		self.status_code = status_code
		self.direct_passthrough = False

	def get_data(self, as_text: bool = False):
		return self._body.decode("utf-8") if as_text else self._body

	def set_data(self, data):
		self._body = data.encode("utf-8") if isinstance(data, str) else data


class FakeRequest:
	def __init__(self, path: str):
		self.path = path


class TestAssetsAndSupportPolicy(unittest.TestCase):
	def test_rejects_private_and_unsafe_urls(self):
		self.assertFalse(assets.is_safe_asset_url("/private/files/secret.png"))
		self.assertFalse(assets.is_safe_asset_url("javascript:alert(1)"))
		self.assertFalse(assets.is_safe_asset_url("//evil.example/x.png"))
		self.assertTrue(assets.is_safe_asset_url("/files/logo.png"))
		self.assertTrue(assets.is_safe_asset_url("/assets/white_label/images/white-label-logo.svg"))
		self.assertTrue(assets.is_safe_asset_url("https://cdn.example.com/logo.png"))

	def test_rejects_upstream_support_url_and_allows_approved(self):
		self.assertIsNone(assets.resolve_approved_support_url("https://support.frappe.io/help"))
		self.assertIsNone(assets.resolve_approved_support_url("https://frappe.io/support"))
		self.assertIsNone(assets.resolve_approved_support_url("https://frappecloud.com/support"))
		self.assertIsNone(assets.resolve_approved_support_url("https://erpnext.com/support"))
		self.assertIsNone(assets.resolve_approved_support_url("javascript:alert(1)"))
		self.assertIsNone(assets.resolve_approved_support_url(""))
		self.assertEqual(
			assets.resolve_approved_support_url("https://help.bizsmith.example/portal"),
			"https://help.bizsmith.example/portal",
		)
		# Non-upstream domain containing substring "frappe" must NOT be falsely blocked.
		self.assertEqual(
			assets.resolve_approved_support_url("https://notfrappe.io.example.com/support"),
			"https://notfrappe.io.example.com/support",
		)

	def test_mime_types(self):
		self.assertEqual(assets.get_image_mime_type("/files/a.svg"), "image/svg+xml")
		self.assertEqual(assets.get_image_mime_type("/files/a.png"), "image/png")
		self.assertEqual(assets.get_image_mime_type("/files/a.ico"), "image/x-icon")
		self.assertEqual(assets.get_image_mime_type("/files/a.webp"), "image/webp")


class TestBootAndWebsiteContext(unittest.TestCase):
	def test_navbar_dropdown_filters_frappe_support_and_preserves_custom_rows(self):
		items = [
			{"item_label": "My Settings", "item_type": "Action", "action": "frappe.ui.open_user_settings()", "is_standard": 1},
			{"item_label": "About", "item_type": "Action", "action": "frappe.ui.toolbar.show_about()", "is_standard": 1},
			{"item_label": "Frappe Support", "item_type": "Route", "route": "https://frappe.io/support", "is_standard": 1},
			{"item_label": "Renamed Support", "item_type": "Route", "route": "https://support.frappe.io/help", "is_standard": 0},
			{"item_label": "Client Portal", "item_type": "Route", "route": "https://portal.client.example", "is_standard": 0},
		]
		# No approved support_url -> zero support entries
		payload = _sample_payload(support_url=None, support_menu_label=None)
		filtered = boot.filter_navbar_dropdown(items, payload, is_help_menu=True)
		labels = [i["item_label"] for i in filtered]
		self.assertNotIn("Frappe Support", labels)
		self.assertNotIn("Renamed Support", labels)
		self.assertNotIn("About", labels)
		self.assertIn("My Settings", labels)
		self.assertIn("Client Portal", labels)

		# With approved support_url -> exactly one "BizSmith Support" entry
		payload2 = _sample_payload(
			support_url="https://support.bizsmith.example",
			support_menu_label="BizSmith Support",
		)
		filtered2 = boot.filter_navbar_dropdown(items, payload2, is_help_menu=True)
		support_rows = [i for i in filtered2 if i["item_label"] == "BizSmith Support"]
		self.assertEqual(len(support_rows), 1)
		self.assertEqual(support_rows[0]["route"], "https://support.bizsmith.example")

	def test_update_website_context_sets_login_logo_and_desk_splash(self):
		payload = _sample_payload()
		ctx = {"logo": "/assets/frappe/images/frappe-framework-logo.svg", "splash_image": "/assets/erpnext/images/erpnext-logo.svg"}
		with patch.object(boot, "_get_bootinfo_payload", return_value=payload):
			boot.update_website_context(ctx)
		self.assertEqual(ctx["logo"], "/files/bizsmith-logo.svg")
		self.assertEqual(ctx["brand_image"], "/files/bizsmith-logo.svg")
		self.assertEqual(ctx["splash_image"], "/files/bizsmith-splash.png")
		self.assertEqual(ctx["favicon"], "/files/bizsmith-favicon.svg")
		self.assertEqual(ctx["favicon_type"], "image/svg+xml")
		self.assertEqual(ctx["login_background"], "/files/bizsmith-bg.jpg")
		self.assertEqual(ctx["app_name"], "BizSmith")

	def test_update_website_context_private_asset_falls_back_safely(self):
		payload = _sample_payload(assets={"logo": "/private/files/secret.png", "splash": "/private/files/sp.png", "favicon": "/private/files/fav.png", "login_background": "/private/files/bg.png"})
		ctx = {}
		with patch.object(boot, "_get_bootinfo_payload", return_value=payload):
			boot.update_website_context(ctx)
		self.assertEqual(ctx["logo"], assets.DEFAULT_FALLBACK_LOGO)
		self.assertEqual(ctx["splash_image"], assets.DEFAULT_FALLBACK_LOGO)
		self.assertNotIn("login_background", ctx)

	def test_update_website_context_disabled_passthrough(self):
		ctx = {"logo": "/assets/frappe/images/frappe-framework-logo.svg", "splash_image": "/assets/erpnext/images/erpnext-logo.svg"}
		with patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": False}):
			boot.update_website_context(ctx)
		self.assertEqual(ctx["logo"], "/assets/frappe/images/frappe-framework-logo.svg")
		self.assertEqual(ctx["splash_image"], "/assets/erpnext/images/erpnext-logo.svg")

	def test_extend_bootinfo_mutates_app_data_and_navbar(self):
		bootinfo = types.SimpleNamespace(
			app_data=[
				{"app_name": "erpnext", "app_title": "ERPNext", "app_logo_url": "/assets/erpnext/images/erpnext-logo.svg"},
				{"app_name": "crm", "app_title": "Frappe CRM", "app_logo_url": "/assets/crm/images/logo.svg"},
			],
			navbar_settings={
				"app_logo": "",
				"help_dropdown": [
					{"item_label": "Frappe Support", "route": "https://frappe.io/support", "is_standard": 1},
				],
			},
		)
		with patch.object(boot, "_get_bootinfo_payload", return_value=_sample_payload()):
			boot.extend_bootinfo(bootinfo)
		self.assertEqual(bootinfo.app_logo_url, "/files/bizsmith-logo.svg")
		self.assertEqual(bootinfo.splash_image, "/files/bizsmith-splash.png")
		self.assertEqual(bootinfo.navbar_settings["app_logo"], "/files/bizsmith-logo.svg")
		self.assertEqual(bootinfo.navbar_settings["help_dropdown"], [])
		self.assertEqual(bootinfo.app_data[0]["app_logo_url"], "/files/erp-icon.png")
		self.assertEqual(bootinfo.app_data[1]["app_title"], "BizSmith CRM")

	def test_extend_bootinfo_handles_none_and_list_app_logo_url_and_doc_navbar(self):
		"""Regression test for the exact Frappe v16.68.0 prod crash (5fd1cba):
		- telephony/agency_core ship app_logo_url=None
		- white_label ships app_logo_url=[list]
		- bootinfo.navbar_settings is a NavbarSettings Document, not a dict
		"""
		class FakeNavbarDoc:
			def as_dict(self):
				return {
					"app_logo": None,
					"help_dropdown": [
						{"item_label": "About", "action": "frappe.ui.toolbar.show_about()", "is_standard": 1},
						{"item_label": "System Health", "route": "/desk/system-health-report", "is_standard": 1},
						{"item_label": "Frappe Support", "route": "https://frappe.io/support", "is_standard": 1},
					],
					"settings_dropdown": [],
				}

		bootinfo = types.SimpleNamespace(
			app_data=[
				{"app_name": "frappe", "app_title": "Framework", "app_logo_url": "/assets/frappe/images/frappe-framework-logo.svg"},
				{"app_name": "erpnext", "app_title": "ERPNext", "app_logo_url": "/assets/erpnext/images/erpnext-logo.svg"},
				{"app_name": "telephony", "app_title": "Telephony", "app_logo_url": None},
				{"app_name": "agency_core", "app_title": "Agency Core", "app_logo_url": None},
				{"app_name": "white_label", "app_title": "White Label", "app_logo_url": ["/assets/white_label/images/white-label-logo.svg"]},
			],
			apps_data={"apps": [{"name": "erpnext", "title": "ERPNext", "logo": "/assets/erpnext/images/erpnext-logo.svg"}]},
			navbar_settings=FakeNavbarDoc(),
		)
		with patch.object(boot, "_get_bootinfo_payload", return_value=_sample_payload()):
			boot.extend_bootinfo(bootinfo)
		self.assertTrue(bootinfo.white_label["enabled"])
		self.assertEqual(bootinfo.app_data[0]["app_logo_url"], "/files/desk-icon.png")
		self.assertEqual(bootinfo.app_data[1]["app_logo_url"], "/files/erp-icon.png")
		self.assertEqual(bootinfo.app_data[4]["app_logo_url"], "/assets/white_label/images/white-label-logo.svg")
		self.assertEqual(bootinfo.apps_data["apps"][0]["logo"], "/files/erp-icon.png")
		self.assertEqual(bootinfo.navbar_settings["app_logo"], "/files/bizsmith-logo.svg")
		self.assertEqual(
			[r["item_label"] for r in bootinfo.navbar_settings["help_dropdown"]],
			["System Health"],
		)

	def test_manifest_page_renderer_serves_json_200(self):
		settings = types.SimpleNamespace(
			enabled=1,
			pwa_manifest_enabled=1,
			brand_name="BizSmith",
			global_logo="/files/bizsmith-logo.svg",
			global_favicon="/files/bizsmith-logo.svg",
			theme_enabled=1,
			primary_color="#1E293B",
			background_color="#ffffff",
		)
		renderer = wl_manifest.ManifestPageRenderer("manifest.json")
		self.assertTrue(renderer.can_render())
		self.assertFalse(wl_manifest.ManifestPageRenderer("about").can_render())
		with patch.object(frappe, "get_cached_doc", return_value=settings):
			resp = renderer.render()
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.mimetype, "application/manifest+json")
		data = json.loads(resp.get_data(as_text=True))
		self.assertEqual(data["name"], "BizSmith")
		self.assertEqual(data["start_url"], "/desk")
		self.assertEqual(data["scope"], "/")
		self.assertEqual(data["theme_color"], "#1E293B")


class TestMiddleware(unittest.TestCase):
	def test_injects_manifest_bundle_and_rewrites_title_and_favicon(self):
		html_body = (
			'<html><head><title>Frappe CRM</title>'
			'<meta name="apple-mobile-web-app-title" content="Frappe CRM">'
			'<link rel="icon" href="/assets/crm/manifest/apple-icon-180.png">'
			'</head><body><div id="app"></div></body></html>'
		)
		res = FakeResponse(html_body)
		with patch.object(middleware, "_get_bootinfo_payload", return_value=_sample_payload()), \
			patch.object(middleware, "_resolve_bundled_asset", side_effect=lambda name: {
				"white_label_spa.bundle.js": "/assets/white_label/dist/js/white_label_spa.bundle.ABC123.js",
				"white_label.bundle.css": "/assets/white_label/dist/css/white_label.bundle.DEF456.css",
			}.get(name)):
			middleware.after_response(response=res, request=FakeRequest("/crm/leads"))
		out = res.get_data(as_text=True)
		self.assertIn("<title>BizSmith CRM</title>", out)
		self.assertIn('content="BizSmith CRM"', out)
		self.assertIn("/files/crm-fav.ico", out)
		self.assertIn("white_label_spa.bundle.ABC123.js", out)
		self.assertIn("white_label.bundle.DEF456.css", out)
		self.assertNotIn("onerror=", out)
		self.assertEqual(int(res.headers["Content-Length"]), len(res.get_data()))

	def test_skips_redirects_and_compressed_and_non_html(self):
		with patch.object(middleware, "_get_bootinfo_payload", return_value=_sample_payload()):
			r_redir = FakeResponse("<html></html>", status_code=302)
			middleware.after_response(response=r_redir, request=FakeRequest("/crm"))
			self.assertNotIn(middleware.INJECTION_MARKER, r_redir.get_data(as_text=True))

			r_gzip = FakeResponse("<html><title>Frappe CRM</title></html>", encoding="gzip")
			middleware.after_response(response=r_gzip, request=FakeRequest("/crm"))
			self.assertNotIn(middleware.INJECTION_MARKER, r_gzip.get_data(as_text=True))

			r_json = FakeResponse("{}", content_type="application/json")
			middleware.after_response(response=r_json, request=FakeRequest("/crm"))
			self.assertNotIn(middleware.INJECTION_MARKER, r_json.get_data(as_text=True))

	def test_login_background_injected_only_on_login_routes(self):
		res = FakeResponse('<html><head><link rel="icon" href="/assets/frappe/images/frappe-favicon.svg"></head><body data-path="login"><img class="app-logo" src="/files/bizsmith-logo.svg"></body></html>')
		with patch.object(middleware, "_get_bootinfo_payload", return_value=_sample_payload()):
			middleware.after_response(response=res, request=FakeRequest("/login"))
		out = res.get_data(as_text=True)
		self.assertIn(middleware.LOGIN_BG_MARKER, out)
		self.assertIn("/files/bizsmith-bg.jpg", out)
		self.assertIn("/files/bizsmith-favicon.svg", out)
		self.assertIn("img.app-logo { display: inline-block; visibility: visible; }", out)

	def test_spa_defaults_have_no_invalid_selectors(self):
		for app_name, cfg in spa_defaults.SPA_DEFAULTS.items():
			for key in ("hide_about", "hide_help", "hide_onboarding", "hide_extra", "logo_replace"):
				for sel in cfg.get(key) or []:
					self.assertNotIn(":has-text(", sel, f"Invalid CSS selector in {app_name}.{key}: {sel}")


class TestPrintOverridesAndCoexistence(unittest.TestCase):
	def test_get_html_and_style_is_whitelisted_and_not_guest(self):
		fn = print_overrides.get_html_and_style
		self.assertIn(fn, frappe.whitelisted)
		self.assertNotIn(fn, frappe.guest_methods)
		methods = frappe.allowed_http_methods_for_whitelisted_func[fn]
		self.assertIn("GET", methods)
		self.assertIn("POST", methods)

	def test_get_html_and_style_delegates_and_avoids_double_processing(self):
		fake_pv = types.ModuleType("frappe.www.printview")
		fake_pv.get_html_and_style = MagicMock(return_value={"html": "<p>Frappe Framework Invoice $100</p>"})
		fake_www = types.ModuleType("frappe.www")
		fake_www.printview = fake_pv
		if hasattr(frappe.local, "_wl_printview_applied"):
			delattr(frappe.local, "_wl_printview_applied")

		with patch.dict(sys.modules, {"frappe.www": fake_www, "frappe.www.printview": fake_pv}), \
			patch.object(print_overrides, "_enabled", return_value=True), \
			patch.object(print_overrides, "apply_replacements_html", side_effect=lambda s: s.replace("Frappe Framework", "BizSmith")) as mock_repl:
			res1 = print_overrides.get_html_and_style(doc="Sales Invoice", name="SINV-1")
			self.assertEqual(res1["html"], "<p>BizSmith Invoice $100</p>")
			res2 = print_overrides.get_html_and_style(doc="Sales Invoice", name="SINV-1")
			# Same request flag prevents double processing when agency_core or re-entry occurs.
			self.assertEqual(mock_repl.call_count, 1)
			self.assertIn("$100", res2["html"])

	def test_install_once_never_uses_local_dunder_setattr_and_printview_patch_is_noop(self):
		fake_pdf = types.ModuleType("frappe.utils.pdf")
		fake_pdf.get_pdf = lambda html, options=None, output=None: b"%PDF"
		print_overrides._PATCHED = False
		utils_mod = sys.modules.get("frappe.utils")
		orig_attr = getattr(utils_mod, "pdf", None) if utils_mod is not None else None
		with patch.dict(sys.modules, {"frappe.utils.pdf": fake_pdf}):
			if utils_mod is not None:
				utils_mod.pdf = fake_pdf
			try:
				print_overrides.install_once()
				print_overrides._install_printview_patch()
			finally:
				if utils_mod is not None:
					if orig_attr is None:
						if hasattr(utils_mod, "pdf"):
							delattr(utils_mod, "pdf")
					else:
						utils_mod.pdf = orig_attr
		self.assertTrue(getattr(fake_pdf, "_wl_wrapped", False))
		self.assertTrue(print_overrides._PATCHED)


class TestAppsEmailManifestAndTextReplacer(unittest.TestCase):
	def test_get_apps_override_returns_branded_metadata_and_respects_disabled(self):
		fake_apps_mod = types.ModuleType("frappe.apps")
		fake_apps_mod.get_apps = MagicMock(return_value=[
			{"name": "erpnext", "logo": "/assets/erpnext/images/erpnext-logo.svg", "title": "ERPNext", "route": "/desk/home"},
			{"name": "hrms", "logo": "/assets/hrms/images/frappe-hr-logo.svg", "title": "Frappe HR", "route": "/desk/hr-setup"},
			{"name": "crm", "logo": "/assets/crm/images/logo.svg", "title": "Frappe CRM", "route": "/crm"},
			{"name": "helpdesk", "logo": "/assets/helpdesk/desk/favicon.svg", "title": "Helpdesk", "route": "/helpdesk"},
		])
		with patch.dict(sys.modules, {"frappe.apps": fake_apps_mod}):
			with patch.object(wl_apps, "_get_bootinfo_payload", return_value=_sample_payload()):
				branded = wl_apps.get_apps()
			by_name = {a["name"]: a for a in branded}
			self.assertEqual(by_name["erpnext"]["logo"], "/files/erp-icon.png")
			self.assertEqual(by_name["hrms"]["logo"], "/files/hr-icon.png")
			self.assertEqual(by_name["crm"]["logo"], "/files/crm-icon.png")
			self.assertEqual(by_name["crm"]["title"], "BizSmith CRM")
			self.assertEqual(by_name["helpdesk"]["logo"], "/files/hd-icon.png")

			with patch.object(wl_apps, "_get_bootinfo_payload", return_value={"enabled": False}):
				raw = wl_apps.get_apps()
			self.assertEqual(raw[0]["logo"], "/assets/erpnext/images/erpnext-logo.svg")

	def test_html_text_replacer_preserves_tags_urls_and_code(self):
		import re
		rules = [(re.compile(r"\bFrappe Framework\b"), "BizSmith")]
		frappe.local._white_label_rules = rules
		try:
			markup = '<p>Powered by Frappe Framework</p><a href="https://example.com/Frappe%20Framework">Link</a><code>Frappe Framework</code>'
			out = text_replacer.apply_replacements_html(markup)
			self.assertIn("<p>Powered by BizSmith</p>", out)
			self.assertIn('href="https://example.com/Frappe%20Framework"', out)
			self.assertIn("<code>Frappe Framework</code>", out)
		finally:
			if hasattr(frappe.local, "_white_label_rules"):
				delattr(frappe.local, "_white_label_rules")

	def test_email_preserves_incoming_communications(self):
		doc = types.SimpleNamespace(
			sent_or_received="Received",
			communication_medium="Email",
			subject="Order for Frappe coffee beans",
			content="<p>We love Frappe Framework</p>",
		)
		with patch.object(wl_email, "_enabled", return_value=True):
			wl_email.apply_to_communication(doc)
		self.assertEqual(doc.subject, "Order for Frappe coffee beans")
		self.assertEqual(doc.content, "<p>We love Frappe Framework</p>")

	def test_manifest_uses_accurate_mime_types_and_respects_toggle(self):
		settings = types.SimpleNamespace(
			enabled=1,
			pwa_manifest_enabled=1,
			brand_name="BizSmith",
			global_logo="/files/bizsmith-logo.svg",
			global_favicon="/files/bizsmith-fav.svg",
		)
		with patch.object(frappe, "get_cached_doc", return_value=settings):
			payload = wl_manifest._build_manifest_payload()
		self.assertEqual(payload["name"], "BizSmith")
		self.assertEqual(payload["icons"][0]["type"], "image/svg+xml")

		settings_private = types.SimpleNamespace(
			enabled=1,
			pwa_manifest_enabled=1,
			brand_name="BizSmith",
			global_logo="/private/files/secret.png",
			global_favicon=None,
		)
		with patch.object(frappe, "get_cached_doc", return_value=settings_private):
			payload2 = wl_manifest._build_manifest_payload()
		self.assertEqual(payload2["icons"][0]["src"], assets.DEFAULT_FALLBACK_LOGO)

	def test_brand_sync_targets_verified_doctypes(self):
		self.assertEqual(brand_sync.NATIVE_BRAND_TARGETS["crm"]["doctype"], "FCRM Settings")
		self.assertEqual(brand_sync.NATIVE_BRAND_TARGETS["helpdesk"]["doctype"], "HD Settings")

	def test_per_app_fault_isolation_with_malformed_metadata(self):
		"""Missing, null, int, dict, list, and malformed app metadata MUST NEVER disable white_label."""
		bootinfo = types.SimpleNamespace(
			app_data=[
				{"app_name": "erpnext", "app_title": "ERPNext", "app_logo_url": "/assets/erpnext/images/erpnext-logo.svg"},
				{"app_name": "null_app", "app_title": None, "app_logo_url": None},
				{"app_name": "list_app", "app_title": ["List Title"], "app_logo_url": ["/assets/x/logo.svg"]},
				{"app_name": "int_app", "app_title": 123, "app_logo_url": 456},
				{"app_name": "dict_app", "app_title": {"nested": "bad"}, "app_logo_url": {"bad": True}},
				{"app_name": "", "app_logo_url": ""},
				"not-even-a-dict",
				None,
			],
			apps_data={
				"apps": [
					{"name": "hrms", "title": "Frappe HR", "logo": "/assets/hrms/images/frappe-hr-logo.svg"},
					{"name": "bad_int", "logo": 999},
					{"name": "bad_list", "logo": ["/assets/frappe/images/frappe-framework-logo.svg"]},
					{"name": "bad_none", "logo": None},
					"broken-row",
				]
			},
			navbar_settings={"app_logo": None, "help_dropdown": [{"item_label": "Frappe Support", "route": "https://frappe.io/support"}, "bad-row"]},
		)
		with patch.object(boot, "_get_bootinfo_payload", return_value=_sample_payload()):
			boot.extend_bootinfo(bootinfo)
		self.assertTrue(bootinfo.white_label["enabled"])
		self.assertEqual(bootinfo.app_data[0]["app_logo_url"], "/files/erp-icon.png")
		self.assertEqual(bootinfo.app_data[1]["app_logo_url"], None)
		self.assertEqual(bootinfo.app_data[2]["app_logo_url"], "/assets/x/logo.svg")
		self.assertEqual(bootinfo.app_data[3]["app_logo_url"], None)
		self.assertEqual(bootinfo.app_data[4]["app_logo_url"], None)
		self.assertEqual(bootinfo.apps_data["apps"][0]["logo"], "/files/hr-icon.png")
		self.assertEqual(bootinfo.apps_data["apps"][2]["logo"], "/files/bizsmith-logo.svg")
		self.assertEqual(bootinfo.navbar_settings["app_logo"], "/files/bizsmith-logo.svg")

	def test_image_optimize_preserves_original_and_handles_svg_and_private(self):
		from white_label.utils import image_optimize

		# SVGs, external URLs, and private files must pass through safely without mutation.
		self.assertEqual(image_optimize.get_optimized_asset_url("/files/logo.svg", kind="icon"), "/files/logo.svg")
		self.assertIsNone(image_optimize.get_optimized_asset_url("/private/files/secret.png", kind="icon"))
		self.assertEqual(
			image_optimize.get_optimized_asset_url("https://cdn.example.com/logo.png", kind="icon"),
			"https://cdn.example.com/logo.png",
		)

	def test_email_strips_standard_via_email_footer_and_preserves_auth_links(self):
		raw_html = (
			'<p>Hello, reset your password:</p>'
			'<a href="https://acme.example/update-password?key=SECRET123">Reset Password</a>'
			'<table><tr><td class="email-footer-container">'
			'Sent via <a class="text-muted" href="https://frappe.io/erpnext?source=via_email_footer">ERPNext</a>'
			'</td></tr></table>'
			'<p>Customer note: Powered by Acme legal notice © 2026.</p>'
		)
		cleaned = wl_email.strip_standard_email_footer(raw_html)
		self.assertNotIn("via_email_footer", cleaned)
		self.assertNotIn("frappe.io", cleaned)
		self.assertIn('href="https://acme.example/update-password?key=SECRET123"', cleaned)
		self.assertIn("Customer note: Powered by Acme legal notice", cleaned)

		qp_html = '<p>Welcome!</p><a href=3D"https://frappe.io/erpnext?source=3Dvia_em=\r\nail_footer">ERPNext</a>'
		self.assertNotIn("frappe.io", wl_email.strip_standard_email_footer(qp_html))

		# Real multipart quoted-printable MIME test mirroring Frappe v16 Email Queue output.
		import email.encoders
		from email.mime.multipart import MIMEMultipart
		from email.mime.text import MIMEText
		mime = MIMEMultipart("alternative")
		mime["Subject"] = "Invoice Receipt"
		mime["From"] = "ERPNext <noreply@acme.example>"
		mime["To"] = "user@acme.example"
		plain_part = MIMEText("Receipt attached.\nReset: https://acme.example/update-password?key=R9\nSent via\nERPNext\n", "plain", "utf-8")
		html_body = (
			'<p>Thank you. Legal notice © 2026.</p>'
			'<a href="https://acme.example/update-password?key=R9">Reset</a>'
			'<!-- default_mail_footer -->\n'
			'<div class="default-mail-footer">\n'
			'<div><span><a class="text-muted" href="https://frappe.io/erpnext?source=via_email_footer" target="_blank">ERP</a></span></div>\n'
			'</div>\n'
		)
		html_part = MIMEText(html_body, "html", "utf-8")
		email.encoders.encode_quopri(plain_part)
		email.encoders.encode_quopri(html_part)
		del plain_part["Content-Transfer-Encoding"]
		del html_part["Content-Transfer-Encoding"]
		plain_part["Content-Transfer-Encoding"] = "quoted-printable"
		html_part["Content-Transfer-Encoding"] = "quoted-printable"
		mime.attach(plain_part)
		mime.attach(html_part)
		transformed = wl_email._transform_mime_message(mime.as_string(), strip_footer=True, replace_enabled=False)
		parsed = email.message_from_string(transformed)
		for part in parsed.walk():
			if part.get_content_type() in ("text/plain", "text/html"):
				decoded = part.get_payload(decode=True).decode("utf-8")
				self.assertNotIn("via_email_footer", decoded)
				self.assertNotIn("frappe.io", decoded)
				self.assertIn("key=R9", decoded)

		plain = "Hi there,\nReset link: https://acme.example/update-password?key=ABC\nSent via\nERPNext\n"
		plain_cleaned = wl_email.strip_standard_email_footer(plain)
		self.assertIn("https://acme.example/update-password?key=ABC", plain_cleaned)
		self.assertNotIn("Sent via", plain_cleaned)
		self.assertNotIn("ERPNext", plain_cleaned)

	def test_email_queue_hook_strips_footer_without_altering_reset_link(self):
		import re
		doc = types.SimpleNamespace(
			message=(
				'<p>Reset</p><a href="https://acme.example/update-password?key=K1">Click</a>'
				'<div>Sent via <a href="https://frappe.io/erpnext?source=via_email_footer">ERPNext</a></div>'
			),
			sender="ERPNext <noreply@acme.example>",
			subject="Password Reset",
		)
		frappe.local._white_label_rules = [(re.compile(r"\bERPNext\b"), "Acme")]
		try:
			with patch.object(wl_email, "_enabled", return_value=True), patch.object(wl_email, "_strip_footer_enabled", return_value=True):
				wl_email.apply_to_email_queue(doc)
		finally:
			if hasattr(frappe.local, "_white_label_rules"):
				delattr(frappe.local, "_white_label_rules")
		self.assertNotIn("via_email_footer", doc.message)
		self.assertIn("key=K1", doc.message)
		self.assertEqual(doc.sender, "Acme <noreply@acme.example>")

	def test_manifest_url_encodes_spaces_and_uses_pwa_sizes(self):
		settings = types.SimpleNamespace(
			enabled=1,
			pwa_manifest_enabled=1,
			brand_name="Acme Suite",
			global_logo="/files/App icon.png",
			global_favicon=None,
			theme_enabled=1,
			primary_color="#112233",
			background_color="#fafafa",
		)
		with patch.object(frappe, "get_cached_doc", return_value=settings), patch.object(
			wl_manifest, "get_optimized_asset_url", side_effect=lambda u, kind="icon", generate=False: "/files/wl-cache/abc-192.png" if kind == "pwa_192" else "/files/wl-cache/abc-512.png"
		):
			payload = wl_manifest._build_manifest_payload()
		self.assertEqual(payload["name"], "Acme Suite")
		self.assertEqual(payload["theme_color"], "#112233")
		self.assertEqual(payload["background_color"], "#fafafa")
		self.assertEqual(payload["icons"][0]["src"], "/files/wl-cache/abc-192.png")
		self.assertEqual(payload["icons"][0]["sizes"], "192x192")
		self.assertEqual(payload["icons"][1]["src"], "/files/wl-cache/abc-512.png")
		self.assertEqual(payload["icons"][1]["sizes"], "512x512")

		# Fallback when no derivative exists must still percent-encode spaces.
		with patch.object(frappe, "get_cached_doc", return_value=settings), patch.object(
			wl_manifest, "get_optimized_asset_url", return_value=None
		):
			payload_raw = wl_manifest._build_manifest_payload()
		self.assertEqual(payload_raw["icons"][0]["src"], "/files/App%20icon.png")
		self.assertNotIn(" ", payload_raw["icons"][0]["src"])

	def test_reusable_defaults_have_no_hardcoded_bizsmith(self):
		self.assertNotIn("bizsmith", assets.DEFAULT_BRAND_NAME.lower())
		self.assertEqual(assets.get_support_menu_label(None), "Support")
		self.assertEqual(assets.get_support_menu_label("Acme"), "Acme Support")

	def test_boot_navbar_redirects_docs_and_support_when_approved_urls_set(self):
		payload = _sample_payload()
		payload["support_url"] = "https://support.acme.example"
		payload["support_menu_label"] = "Acme Support"
		payload["docs_url"] = "https://docs.acme.example"
		items = [
			{"item_label": "Documentation", "route": "https://docs.frappe.io", "is_standard": 1},
			{"item_label": "Frappe Support", "route": "https://frappe.io/support", "is_standard": 1},
			{"item_label": "Keyboard Shortcuts", "action": "frappe.ui.toolbar.show_shortcuts()", "is_standard": 1},
		]
		out = boot.filter_navbar_dropdown(items, payload, is_help_menu=True)
		by_label = {r["item_label"]: r for r in out}
		self.assertEqual(by_label["Documentation"]["route"], "https://docs.acme.example")
		self.assertEqual(by_label["Acme Support"]["route"], "https://support.acme.example")
		self.assertIn("Keyboard Shortcuts", by_label)


if __name__ == "__main__":
	unittest.main()
