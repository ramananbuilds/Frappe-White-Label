"""Stage 2C.2 (White Label RC2) regression tests.

Covers:
1. Per-app tenant-branded PWA manifests (crm, helpdesk, hrms, wiki) with distinct id,
   start_url, scope, name, short_name, PNG icons, theme_color, background_color, Vary: Host.
2. Disabled White Label mode & pwa_manifest_enabled=0 fallback.
3. Robust HTML <link rel="manifest"> rewriting:
   - reversed href/rel attribute order
   - single & double quotes
   - whitespace / newline variations
   - extra attributes (crossorigin, id, type)
   - duplicate manifest links collapsed to EXACTLY ONE
   - disabled White Label mode & explicit per-app opt-out leave upstream untouched
4. Cross-tenant manifest isolation.
5. Refined self-hosted cloud_settings billing guard:
   - disables vendor Frappe Cloud billing prompt on non-FC sites without Pilot bundle
   - preserves legitimate Pilot Cloud Settings embeds (bundle present & non-FC URL)
   - preserves genuine Frappe Cloud sites (is_fc_site=1)
"""
from __future__ import annotations

import json
import types
import unittest
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import boot, middleware  # noqa: E402
from white_label.www import manifest as wl_manifest  # noqa: E402


class _FakeResp:
	def __init__(self, body: str):
		self._b = body
		self.headers = {"Content-Type": "text/html; charset=utf-8"}

	def get_data(self, as_text: bool = False):
		return self._b if as_text else self._b.encode("utf-8")

	def set_data(self, d):
		self._b = d if isinstance(d, str) else d.decode("utf-8")


class _FakeReq:
	def __init__(self, path: str):
		self.path = path


class TestTenantPwaManifests(unittest.TestCase):
	def _fake_settings(self, **kw):
		base = dict(
			enabled=1,
			pwa_manifest_enabled=1,
			brand_name="Acme Cloud",
			product_name="Acme",
			global_logo="/files/acme-logo.png",
			global_favicon="/files/acme-fav.png",
			pwa_icon="/files/acme-pwa.png",
			square_icon="/files/acme-sq.png",
			theme_enabled=1,
			primary_color="#123456",
			background_color="#f5f7fa",
		)
		base.update(kw)
		return types.SimpleNamespace(**base)

	def test_distinct_identities_for_crm_helpdesk_hrms_wiki(self):
		s = self._fake_settings()
		seen = {}
		with mock.patch.object(frappe, "get_cached_doc", side_effect=lambda dt, name=None: s if dt == "White Label Settings" else (_ for _ in ()).throw(KeyError())), \
			mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "crm", "helpdesk", "hrms", "wiki", "white_label"]), \
			mock.patch.object(wl_manifest, "get_optimized_asset_url", side_effect=lambda src, **kw: src):
			for app in ("crm", "helpdesk", "hrms", "wiki"):
				renderer = wl_manifest.ManifestPageRenderer(path=f"wl-manifest-{app}.json")
				self.assertTrue(renderer.can_render())
				resp = renderer.render()
				data = json.loads(resp.get_data(as_text=True))
				self.assertEqual(data["id"], f"/{app}")
				self.assertEqual(resp.headers.get("Vary"), "Host")
				self.assertIn("no-cache", resp.headers.get("Cache-Control", ""))
				self.assertTrue(any(i["sizes"] == "192x192" and i["type"] == "image/png" for i in data["icons"]))
				seen[app] = (data["id"], data["start_url"], data["scope"])
		self.assertEqual(len(set(seen.values())), 4)

	def test_per_app_custom_branding_override(self):
		s = self._fake_settings()
		def fake_doc(dt, name=None):
			if dt == "White Label Settings":
				return s
			if dt == "App Branding Config" and name == "crm":
				return types.SimpleNamespace(is_active=1, custom_title="Acme Sales", custom_favicon="/files/acme-crm.png", custom_logo=None)
			raise KeyError(name)

		with mock.patch.object(frappe, "get_cached_doc", side_effect=fake_doc), \
			mock.patch.object(wl_manifest, "get_optimized_asset_url", side_effect=lambda src, **kw: src):
			data = wl_manifest._build_manifest_payload("crm")
		self.assertEqual(data["name"], "Acme Sales")
		self.assertEqual(data["theme_color"], "#123456")
		self.assertEqual(data["background_color"], "#f5f7fa")
		self.assertTrue(any("/files/acme-crm.png" in i["src"] for i in data["icons"]))

	def test_cross_tenant_isolation_no_leakage(self):
		sa = self._fake_settings(brand_name="Tenant Alpha", product_name="Alpha", global_logo="/files/alpha.png", pwa_icon="/files/alpha-pwa.png")
		sb = self._fake_settings(brand_name="Tenant Beta", product_name="Beta", global_logo="/files/beta.png", pwa_icon="/files/beta-pwa.png")
		with mock.patch.object(wl_manifest, "get_optimized_asset_url", side_effect=lambda src, **kw: src):
			with mock.patch.object(frappe, "get_cached_doc", side_effect=lambda dt, name=None: sa if dt == "White Label Settings" else (_ for _ in ()).throw(KeyError())):
				pa = wl_manifest._build_manifest_payload("helpdesk")
			with mock.patch.object(frappe, "get_cached_doc", side_effect=lambda dt, name=None: sb if dt == "White Label Settings" else (_ for _ in ()).throw(KeyError())):
				pb = wl_manifest._build_manifest_payload("helpdesk")
		self.assertEqual(pa["name"], "Alpha Helpdesk")
		self.assertEqual(pb["name"], "Beta Helpdesk")
		self.assertNotIn("alpha", json.dumps(pb).lower())

	def test_disabled_white_label_and_pwa_flag_fall_back(self):
		for kw in ({"enabled": 0}, {"pwa_manifest_enabled": 0}):
			s = self._fake_settings(**kw)
			with mock.patch.object(frappe, "get_cached_doc", return_value=s), \
				mock.patch.object(frappe, "get_website_settings", return_value="MySite", create=True), \
				mock.patch.object(wl_manifest, "get_optimized_asset_url", side_effect=lambda src, **kw: src):
				p = wl_manifest._build_manifest_payload("crm")
			self.assertNotIn("Acme", p["name"])

	def test_manifest_link_rewriter_handles_variants_and_duplicates(self):
		html_in = (
			'<html><head>'
			'<link id="m1" href="/assets/crm/manifest.webmanifest" crossorigin="use-credentials" rel="manifest">'
			"<link  rel = 'manifest'\n  href='/assets/crm/dup.webmanifest' type='application/manifest+json' />"
			'<link rel="stylesheet" href="/assets/crm/app.css">'
			'</head><body></body></html>'
		)
		out = middleware._rewrite_manifest_links(html_in, "/wl-manifest-crm.json")
		self.assertEqual(out.count('rel="manifest"'), 1)
		self.assertEqual(out.count("manifest'"), 0)
		self.assertIn('href="/wl-manifest-crm.json"', out)
		self.assertIn('href="/assets/crm/app.css"', out)
		self.assertNotIn("/assets/crm/manifest.webmanifest", out)
		self.assertNotIn("/assets/crm/dup.webmanifest", out)

	def test_manifest_link_rewriter_skips_comments_scripts_styles_templates_escaped(self):
		# Exact independent reviewer reproduction + script/style/template/escaped HTML!
		html_in = (
			"<html><head>\n"
			'<!-- <link rel="manifest" href="old"> -->\n'
			'<link href="current" rel="manifest">\n'
			'<script>const example = \'<link rel="manifest" href="js-fake">\';</script>\n'
			'<style>/* <link rel="manifest" href="css-fake"> */</style>\n'
			'<template><link rel="manifest" href="tpl-fake"></template>\n'
			"</head><body>\n"
			"<pre>&lt;link rel=&quot;manifest&quot; href=&quot;escaped&quot;&gt;</pre>\n"
			"</body></html>"
		)
		out = middleware._rewrite_manifest_links(html_in, "/wl-manifest-crm.json")
		# Comment, JS string, style, template, and escaped example MUST remain verbatim!
		self.assertIn('<!-- <link rel="manifest" href="old"> -->', out)
		self.assertIn("const example = '<link rel=\"manifest\" href=\"js-fake\">';", out)
		self.assertIn('/* <link rel="manifest" href="css-fake"> */', out)
		self.assertIn('<template><link rel="manifest" href="tpl-fake"></template>', out)
		self.assertIn("&lt;link rel=&quot;manifest&quot; href=&quot;escaped&quot;&gt;", out)
		# Active manifest MUST be replaced cleanly with EXACTLY ONE branded link!
		self.assertIn('<link rel="manifest" href="/wl-manifest-crm.json">', out)
		self.assertNotIn('<link href="current" rel="manifest">', out)

	def test_manifest_link_rewriter_comment_only_inserts_active_link(self):
		html_in = '<head>\n<!-- <link rel="manifest" href="old"> -->\n</head>'
		out = middleware._rewrite_manifest_links(html_in, "/wl-manifest-helpdesk.json")
		self.assertIn('<!-- <link rel="manifest" href="old"> -->', out)
		self.assertIn('<link rel="manifest" href="/wl-manifest-helpdesk.json">\n</head>', out)

	def test_middleware_respects_disabled_wl_and_per_app_opt_out(self):
		html_in = '<html><head><link href="/assets/crm/frontend/manifest.webmanifest" rel="manifest"></head><body></body></html>'
		# Global disabled
		resp1 = _FakeResp(html_in)
		with mock.patch.object(middleware, "_get_bootinfo_payload", return_value={"enabled": False}):
			middleware.after_response(response=resp1, request=_FakeReq("/crm"))
		self.assertIn("/assets/crm/frontend/manifest.webmanifest", resp1.get_data(as_text=True))

		# Per-app opt-out via disabled_spa_apps
		resp2 = _FakeResp(html_in)
		cfg_optout = {"enabled": True, "pwa_manifest_enabled": True, "apps": {}, "disabled_spa_apps": ["crm"]}
		with mock.patch.object(middleware, "_get_bootinfo_payload", return_value=cfg_optout):
			middleware.after_response(response=resp2, request=_FakeReq("/crm"))
		self.assertIn("/assets/crm/frontend/manifest.webmanifest", resp2.get_data(as_text=True))


class TestSelfHostedCloudBillingGuard(unittest.TestCase):
	def test_disables_vendor_fc_billing_without_pilot_bundle(self):
		bi = types.SimpleNamespace(is_fc_site=0, cloud_settings={"enabled": True, "server_url": "https://frappecloud.com"})
		with mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True, "brand_name": "Acme"}):
			boot.extend_bootinfo(bi)
		self.assertFalse(bi.cloud_settings["enabled"])

	def test_preserves_legitimate_pilot_embed_on_self_hosted_site(self):
		bi = types.SimpleNamespace(
			is_fc_site=0,
			cloud_settings={
				"enabled": True,
				"provider": "frappe_cloud",
				"server_url": "https://pilot.example.com",
				"account_url": "https://billing.example.com",
				"bundle": {"js": "/_pilot/embed/cloud-settings/cloud-settings.js"},
			},
		)
		with mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True, "brand_name": "Acme"}):
			boot.extend_bootinfo(bi)
		self.assertTrue(bi.cloud_settings["enabled"])

	def test_suppresses_unconfigured_local_pilot_billing_417(self):
		bi = types.SimpleNamespace(
			is_fc_site=0,
			cloud_settings={
				"enabled": True,
				"provider": "frappe_cloud",
				"server_url": "http://pilot-admin.local",
				"account_url": None,
				"bundle": {"js": "/_pilot/embed/cloud-settings/cloud-settings.js"},
			},
		)
		with mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True, "brand_name": "Acme"}):
			boot.extend_bootinfo(bi)
		self.assertFalse(bi.cloud_settings["enabled"])

	def test_preserves_genuine_fc_site(self):
		bi = types.SimpleNamespace(is_fc_site=1, cloud_settings={"enabled": True, "server_url": "https://frappecloud.com"})
		with mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True, "brand_name": "Acme"}):
			boot.extend_bootinfo(bi)
		self.assertTrue(bi.cloud_settings["enabled"])


if __name__ == "__main__":
	unittest.main()
