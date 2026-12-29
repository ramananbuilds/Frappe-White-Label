"""White Label v0.3.0 regression tests.

Covers Stage 3A multi-app white-labelling:
- Modular adapter registry (8 BizSmith apps + Wiki + Telephony + generic fallback + external hooks)
- Manifest & middleware coverage for Insights, Raven (share_target + splash + smart banner), LMS (certificates untouched)
- Automatic app discovery & reconciliation (install, uninstall, reinstall, pending profile defaults)
- Explicit branding inheritance semantics & provenance tracking
- Versioned branding profile import/export/preview/apply/rollback + untrusted archive security hardening
- Customer-content protection across Insights, Raven, LMS, Lending, email boilerplate
- Enhanced read-only diagnostics (zero secrets leaked)
- Multi-tenant cache & state isolation
"""
from __future__ import annotations

import email
import io
import json
import unittest
import zipfile
from email.mime.text import MIMEText
from types import SimpleNamespace
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import __version__ as wl_version  # noqa: E402
from white_label import discovery as wl_discovery  # noqa: E402
from white_label import email as wl_email  # noqa: E402
from white_label import inheritance as wl_inheritance  # noqa: E402
from white_label import middleware as wl_mw  # noqa: E402
from white_label import profiles as wl_profiles  # noqa: E402
from white_label.adapters import registry as wl_registry  # noqa: E402
from white_label.api import apps as wl_api_apps  # noqa: E402
from white_label.www import manifest as wl_manifest  # noqa: E402


def _png_bytes(width: int = 32, height: int = 32, color=(37, 99, 235, 255)) -> bytes:
	try:
		from PIL import Image

		buf = io.BytesIO()
		Image.new("RGBA", (width, height), color).save(buf, format="PNG")
		return buf.getvalue()
	except ImportError:
		# Minimal valid 1x1 PNG bytes
		return (
			b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
			b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\x0bIDATx\x9cc`\x00\x02"
			b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
		)


def _make_profile_zip(manifest: dict, branding: dict, applications: dict, assets: dict[str, bytes] | None = None) -> bytes:
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
		zf.writestr("manifest.json", json.dumps(manifest))
		zf.writestr("branding.json", json.dumps(branding))
		zf.writestr("applications.json", json.dumps(applications))
		for path, data in (assets or {}).items():
			zf.writestr(path, data)
	return buf.getvalue()


class _FakeDoc:
	def __init__(self, doctype: str, name: str | None = None, **kwargs):
		self.doctype = doctype
		self.name = name
		self._is_new = name is None
		for k, v in kwargs.items():
			setattr(self, k, v)

	def get(self, key, default=None):
		return getattr(self, key, default)

	def set(self, key, value):
		setattr(self, key, value)

	def is_new(self):
		return self._is_new


class TestV030Adapters(unittest.TestCase):
	def test_version_is_036(self):
		self.assertEqual(wl_version, "0.3.6")

	def test_update_website_context_preserves_studio_app_name(self):
		from white_label import boot as wl_boot

		payload = {
			"enabled": True,
			"product_name": "AcmeCloud",
			"brand_name": "AcmeCloud",
			"assets": {"logo": "/assets/white_label/images/default.png"},
		}
		studio_ctx = {"app_name": "helpdesk", "app_home": "page-8599f810", "app_pages": []}
		web_ctx = {"app_name": "Frappe"}
		with mock.patch.object(wl_boot, "_get_bootinfo_payload", return_value=payload):
			wl_boot.update_website_context(studio_ctx)
			wl_boot.update_website_context(web_ctx)
		self.assertEqual(studio_ctx["app_name"], "helpdesk")
		self.assertEqual(studio_ctx["brand_html"], "AcmeCloud")
		self.assertEqual(web_ctx["app_name"], "AcmeCloud")

	def test_all_builtin_adapters_registered_with_generic_fallback(self):
		expected = {
			"frappe", "erpnext", "hrms", "crm", "helpdesk",
			"insights", "raven", "lms", "lending", "wiki", "telephony",
		}
		self.assertEqual(set(wl_registry.BUILTIN_ADAPTERS.keys()), expected)

		# Generic fallback for unknown future app
		fb = wl_registry.get_adapter("future_pos_app")
		self.assertEqual(fb.adapter_kind, "generic")
		self.assertEqual(fb.support_level, "generic_fallback")
		self.assertFalse(fb.manifest_supported)
		self.assertEqual(fb.display_label, "Future Pos App")

	def test_no_customer_names_hardcoded_in_adapters(self):
		for spec in wl_registry.BUILTIN_ADAPTERS.values():
			blob = json.dumps(spec.to_dict()).lower()
			self.assertNotIn("bizsmith", blob)
			self.assertNotIn("studiolite", blob)
			self.assertNotIn("studio lite", blob)

	def test_external_declarative_hook_adapter_validation(self):
		good = {
			"app_name": "acme_pos",
			"display_label": "POS",
			"adapter_kind": "spa",
			"route_prefix": "/pos",
			"manifest_supported": True,
			"upstream_logo_paths": ["/assets/acme_pos/logo.png"],
		}
		bad_name = {"app_name": "../evil", "route_prefix": "/evil"}
		bad_route = {"app_name": "good_name", "route_prefix": "javascript:alert(1)"}
		with mock.patch.object(frappe, "get_hooks", return_value=[good, bad_name, bad_route, "not-a-dict"], create=True):
			adapters = wl_registry.get_all_adapters(include_external=True)
		self.assertIn("acme_pos", adapters)
		self.assertNotIn("../evil", adapters)
		self.assertIsNone(adapters["good_name"].route_prefix)

	def test_installed_client_adapters_excludes_uninstalled_apps(self):
		scoped = wl_registry.get_installed_client_adapters(["frappe", "erpnext", "insights"])
		self.assertEqual(set(scoped.keys()), {"frappe", "erpnext", "insights"})
		self.assertNotIn("raven", scoped)
		self.assertNotIn("lms", scoped)


class TestV030MiddlewareAndManifests(unittest.TestCase):
	def _config(self, **overrides):
		base = {
			"enabled": True,
			"brand_name": "Meridian Business",
			"product_name": "Meridian Business",
			"pwa_manifest_enabled": True,
			"theme": {"enabled": True, "vars": {"--wl-primary": "#0F766E"}},
			"visibility": {"hide_promotional_integrations": True},
			"assets": {"logo": "/files/m-logo.png", "favicon": "/files/m-fav.png", "square_icon": "/files/m-sq.png"},
			"apps": {},
			"disabled_spa_apps": [],
		}
		base.update(overrides)
		return base

	def test_manifest_supports_insights_raven_and_lms(self):
		for app, expected_url in (
			("insights", "/insights"),
			("raven", "/raven"),
			("lms", "/lms"),
			("crm", "/crm"),
			("helpdesk", "/helpdesk"),
			("hrms", "/hrms"),
			("wiki", "/wiki-app"),
		):
			with mock.patch.object(frappe, "get_cached_doc", return_value=SimpleNamespace(
				enabled=1, pwa_manifest_enabled=1, brand_name="Meridian Business",
				product_name="Meridian Business", global_logo="/files/m.png",
				global_favicon="/files/m.png", square_icon="/files/m.png", pwa_icon=None,
				theme_enabled=1, primary_color="#0F766E", background_color="#FFFFFF",
			)):
				payload = wl_manifest._build_manifest_payload(app_name=app)
			self.assertEqual(payload["start_url"], expected_url)
			self.assertEqual(payload["scope"], expected_url)
			self.assertEqual(payload["theme_color"], "#0F766E")
			if app == "raven":
				self.assertIn("share_target", payload)
				self.assertEqual(payload["share_target"]["action"], "/raven/share-target")

	def test_raven_html_strips_splash_and_itunes_banner_and_rewrites_manifest(self):
		html_in = (
			'<html><head>'
			'<title>Raven</title>'
			'<link rel="manifest" href="/assets/raven/raven/manifest.webmanifest">'
			'<meta name="apple-itunes-app" content="app-id=6741682327, app-argument=test.local">'
			'<link rel="apple-touch-startup-image" href="/splash_screens/iPhone_17_Pro_portrait.png">'
			'</head><body><div id="root"></div></body></html>'
		)
		out = wl_mw._rewrite_spa_head_metadata(html_in, self._config(), {"is_active": False}, app_name="raven")
		self.assertIn('href="/wl-manifest-raven.json"', out)
		self.assertNotIn("manifest.webmanifest", out)
		self.assertNotIn("apple-itunes-app", out)
		self.assertNotIn("/splash_screens/", out)
		self.assertIn("<title>Raven · Meridian Business</title>", out)

	def test_lms_html_strips_relative_apple_splash_and_preserves_certificates(self):
		lms_html = (
			'<html><head>'
			'<title>Learning</title>'
			'<link rel="manifest" href="/api/method/lms.lms.api.get_pwa_manifest">'
			'<link rel="apple-touch-startup-image" href="public/manifest/apple-splash-1170-2532.jpg">'
			'</head><body><div id="app"></div></body></html>'
		)
		out = wl_mw._rewrite_spa_head_metadata(lms_html, self._config(), {"is_active": False}, app_name="lms")
		self.assertIn('href="/wl-manifest-lms.json"', out)
		self.assertNotIn("public/manifest/apple-splash-", out)
		# Certificate verification route MUST NOT match SPA injection
		self.assertIsNone(wl_mw._match_spa("/courses/python-101/CERT-2026-001", self._config()))

	def test_insights_spa_matches_and_rewrites_head(self):
		match = wl_mw._match_spa("/insights/workbooks/123", self._config())
		self.assertIsNotNone(match)
		self.assertEqual(match[0], "insights")
		html_in = '<html><head><title>Frappe Insights</title><link rel="icon" href="/favicon.png"></head><body></body></html>'
		out = wl_mw._rewrite_spa_head_metadata(html_in, self._config(), {"is_active": False}, app_name="insights")
		self.assertIn("<title>Insights · Meridian Business</title>", out)
		self.assertIn('href="/wl-manifest-insights.json"', out)


class TestV030DiscoveryAndInheritance(unittest.TestCase):
	def test_inheritance_priority_chain(self):
		gp = {
			"enabled": True,
			"product_name": "Meridian Business",
			"assets": {"square_icon": "/files/site-sq.png", "favicon": "/files/site-fav.png"},
			"pwa_manifest_enabled": True,
		}
		res = wl_inheritance.resolve_app_effective_config(
			"insights",
			global_payload=gp,
			app_row={"is_active": 1, "custom_title": "Meridian Intelligence"},
			profile_default={"custom_title": "Profile BI", "custom_logo": "/files/prof-bi.png"},
		)
		self.assertEqual(res["effective"]["title"], "Meridian Intelligence")
		self.assertEqual(res["sources"]["title"], "override")
		self.assertEqual(res["effective"]["logo"], "/files/prof-bi.png")
		self.assertEqual(res["sources"]["logo"], "profile_default")
		self.assertEqual(res["effective"]["favicon"], "/files/site-fav.png")
		self.assertEqual(res["sources"]["favicon"], "site_inherited")

		disabled = wl_inheritance.resolve_app_effective_config("insights", global_payload={"enabled": False})
		self.assertEqual(disabled["state"], "disabled")
		self.assertIsNone(disabled["effective"]["logo"])

	def test_reconcile_applies_pending_defaults_to_newly_installed_app_only(self):
		store: dict[str, _FakeDoc] = {}
		defaults: dict[str, str] = {
			wl_discovery.PENDING_DEFAULTS_KEY: json.dumps({
				"insights": {"is_active": 1, "custom_title": "Acme Intelligence", "custom_logo": "/files/bi.png"}
			})
		}

		def fake_get_all(dt, filters=None, fields=None, pluck=None):
			if dt == "App Branding Config":
				return [SimpleNamespace(name=k, app_name=v.app_name) for k, v in store.items()]
			return []

		def fake_new_doc(dt):
			doc = _FakeDoc(dt)

			def _insert(ignore_permissions=False):
				doc.name = doc.app_name
				doc._is_new = False
				store[doc.name] = doc

			doc.insert = _insert
			return doc

		def fake_get_doc(dt, name):
			doc = store[name]
			doc.save = lambda ignore_permissions=False: None
			return doc

		with (
			mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "insights"]),
			mock.patch.object(frappe, "get_all", side_effect=fake_get_all),
			mock.patch.object(frappe, "new_doc", side_effect=fake_new_doc, create=True),
			mock.patch.object(frappe, "get_doc", side_effect=fake_get_doc),
			mock.patch.object(frappe.db, "get_default", side_effect=lambda k: defaults.get(k)),
			mock.patch.object(frappe.db, "set_default", side_effect=lambda k, v: defaults.__setitem__(k, v)),
		):
			# First install creates Insights with pending profile defaults!
			r1 = wl_discovery.reconcile_site_apps(trigger="after_app_install", commit=False)
			self.assertIn("insights", r1["created"])
			self.assertIn("insights", r1["applied_pending_defaults"])
			self.assertEqual(store["insights"].custom_title, "Acme Intelligence")
			self.assertEqual(store["insights"].is_active, 1)

			# Admin explicitly overrides Insights title
			store["insights"].custom_title = "Custom BI Override"
			r2 = wl_discovery.reconcile_site_apps(trigger="manual", commit=False)
			self.assertEqual(store["insights"].custom_title, "Custom BI Override")
			self.assertEqual(r2["created"], [])

			# Uninstall Insights -> row preserved for recovery, reported in uninstalled_preserved
			with mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext"]):
				r3 = wl_discovery.reconcile_site_apps(trigger="after_app_uninstall", commit=False)
			self.assertIn("insights", r3["uninstalled_preserved"])
			self.assertIn("insights", store)


class TestV030ProfilesSecurityAndLifecycle(unittest.TestCase):
	def test_profile_validation_rejects_untrusted_payloads(self):
		# Path traversal
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as zf:
			zf.writestr("../evil.txt", b"boom")
		self.assertFalse(wl_profiles.validate_profile(buf.getvalue())["valid"])

		# Forbidden executable/script extension
		bad_ext = _make_profile_zip(
			{"schema_version": "1.0"}, {"brand_name": "X"}, {},
			assets={"assets/evil.js": b"alert(1)"},
		)
		res_ext = wl_profiles.validate_profile(bad_ext)
		self.assertFalse(res_ext["valid"])
		self.assertTrue(any("Forbidden asset extension" in e for e in res_ext["errors"]))

		# Spoofed magic bytes (text disguised as PNG)
		spoof = _make_profile_zip(
			{"schema_version": "1.0"}, {"brand_name": "X", "global_logo": "assets/logo.png"}, {},
			assets={"assets/logo.png": b"not-a-real-png"},
		)
		res_spoof = wl_profiles.validate_profile(spoof)
		self.assertFalse(res_spoof["valid"])
		self.assertTrue(any("magic bytes" in e for e in res_spoof["errors"]))

		# Forbidden secret/script keys
		res_secret = wl_profiles.validate_profile({
			"manifest": {"schema_version": "1.0"},
			"branding": {"brand_name": "Acme", "api_secret": "shh", "extra_app_include_js": "/x.js"},
			"applications": {},
		})
		self.assertFalse(res_secret["valid"])

		# Unsafe URL & Playwright selector & CSS injection
		res_bad = wl_profiles.validate_profile({
			"manifest": {"schema_version": "1.0"},
			"branding": {
				"support_url": "javascript:alert(1)",
				"extra_css_variables": "--x:1;</style><script>alert(1)</script>",
			},
			"applications": {
				"crm": {"spa_hide_help_selectors": "button:has-text('Help')"},
			},
		})
		self.assertFalse(res_bad["valid"])
		self.assertGreaterEqual(len(res_bad["errors"]), 3)

	def test_profile_export_preview_apply_preserve_and_rollback(self):
		wls = _FakeDoc("White Label Settings", name="White Label Settings", enabled=1, brand_name="OldBrand", primary_color="#111111")
		wls.save = lambda ignore_permissions=False: None
		app_docs: dict[str, _FakeDoc] = {
			"erpnext": _FakeDoc("App Branding Config", name="erpnext", app_name="erpnext", is_active=1, custom_title="Manual ERP Override"),
		}
		for d in app_docs.values():
			d.save = lambda ignore_permissions=False: None
		defaults: dict[str, str] = {}

		def fake_get_doc(dt, name=None):
			if dt == "White Label Settings":
				return wls
			if dt == "App Branding Config":
				return app_docs[name]
			raise KeyError((dt, name))

		def fake_new_doc(dt):
			d = _FakeDoc(dt)

			def _ins(ignore_permissions=False):
				d.name = d.app_name
				d._is_new = False
				d.save = lambda ignore_permissions=False: None
				app_docs[d.name] = d

			d.insert = _ins
			return d

		profile_zip = _make_profile_zip(
			{"schema_version": "1.0", "profile_id": "meridian", "profile_name": "Meridian Business"},
			{"brand_name": "Meridian Business", "primary_color": "#0F766E", "secondary_color": "#14B8A6"},
			{
				"erpnext": {"is_active": 1, "custom_title": "Meridian ERP"},
				"raven": {"is_active": 1, "custom_title": "Meridian Connect"},  # uninstalled -> pending!
			},
		)

		with (
			mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext"]),
			mock.patch.object(frappe, "get_cached_doc", side_effect=fake_get_doc),
			mock.patch.object(frappe, "get_doc", side_effect=fake_get_doc),
			mock.patch.object(frappe, "new_doc", side_effect=fake_new_doc, create=True),
			mock.patch.object(frappe, "get_all", side_effect=lambda dt, **kw: list(app_docs.keys()) if dt == "App Branding Config" else []),
			mock.patch.object(frappe.db, "exists", side_effect=lambda dt, name: name in app_docs if dt == "App Branding Config" else False),
			mock.patch.object(frappe.db, "get_default", side_effect=lambda k: defaults.get(k)),
			mock.patch.object(frappe.db, "set_default", side_effect=lambda k, v: defaults.__setitem__(k, v)),
		):
			# Preview detects preserved override & pending uninstalled app
			prev = wl_profiles.preview_profile(profile_zip, preserve_overrides=True)
			self.assertTrue(prev["valid"])
			self.assertIn("secondary_color", prev["global_changes"])
			self.assertIn("brand_name", prev["preserved_global_overrides"])
			self.assertIn("custom_title", prev["preserved_app_overrides"]["erpnext"])
			self.assertEqual(prev["skipped_uninstalled_apps"], ["raven"])

			# Apply keeps Manual ERP Override, adds secondary_color, saves Raven pending default
			applied = wl_profiles.apply_profile(profile_zip, preserve_overrides=True)
			self.assertTrue(applied["applied"])
			self.assertEqual(wls.brand_name, "OldBrand")
			self.assertEqual(wls.secondary_color, "#14B8A6")
			self.assertEqual(app_docs["erpnext"].custom_title, "Manual ERP Override")
			self.assertIn("raven", wl_discovery.get_pending_profile_defaults())

			# Export roundtrip is valid & contains zero secrets
			exported = wl_profiles.export_profile(profile_id="roundtrip")
			self.assertTrue(wl_profiles.validate_profile(exported)["valid"])

			# Rollback restores previous state cleanly
			rb = wl_profiles.rollback_profile()
			self.assertTrue(rb["restored"])
			self.assertEqual(wls.brand_name, "OldBrand")
			self.assertIsNone(wls.secondary_color)
			self.assertEqual(app_docs["erpnext"].custom_title, "Manual ERP Override")


class TestV030ContentProtectionAndDiagnostics(unittest.TestCase):
	def test_new_product_names_preserved_in_customer_email_prose(self):
		frappe.local._white_label_rules = None
		s = SimpleNamespace(
			enabled=1, brand_name="Kestrel Enterprise", product_name="Kestrel Enterprise",
			text_replacement_enabled=1, email_branding_enabled=1, url_policy_enabled=1,
			global_logo="/files/k.png", email_logo=None, global_text_replacements=[],
		)
		prose = "Our training course covers Frappe Insights, Frappe Raven, Frappe Learning, and Frappe Lending."
		msg = MIMEText(f"<html><body><p>{prose}</p><p>Welcome to Frappe Insights</p><p>Powered by Raven</p></body></html>", "html", "utf-8")
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			out = wl_email._transform_mime_message(msg.as_string(), strip_footer=True, replace_enabled=True)
		decoded = email.message_from_string(out).get_payload(decode=True).decode("utf-8")
		self.assertIn(prose, decoded)
		self.assertIn("<p>Welcome to Insights</p>", decoded)
		self.assertNotIn("Powered by Raven", decoded)

	def test_enhanced_diagnose_exposes_no_secrets(self):
		with (
			mock.patch.object(wl_api_apps, "_get_bootinfo_payload", return_value={"enabled": True, "brand_name": "Meridian", "product_name": "Meridian", "assets": {}, "advanced": {}}),
			mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "insights", "raven", "lms", "lending", "unknown_x"]),
			mock.patch.object(frappe, "get_all", return_value=[]),
			mock.patch.object(frappe.db, "get_single_value", return_value="Meridian"),
		):
			diag = wl_api_apps.diagnose()
		self.assertEqual(diag["version"], "0.3.6")
		by_name = {a["app_name"]: a for a in diag["apps"]}
		self.assertEqual(by_name["insights"]["frontend_framework"], "vue")
		self.assertEqual(by_name["raven"]["frontend_framework"], "react")
		self.assertEqual(by_name["lending"]["support_level"], "desk_only")
		self.assertEqual(by_name["unknown_x"]["support_level"], "generic_fallback")
		serialized = json.dumps(diag).lower()
		for bad in ("password", "api_secret", "token", "cookie", "private_key"):
			self.assertNotIn(bad, serialized)


if __name__ == "__main__":
	unittest.main()
