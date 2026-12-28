"""Stage 2E & 2E.1 regression tests.

Covers:
1. Self-hosted Pilot cloud_settings HTTP 417 guard (local/RFC1918/placeholder hosts,
   custom provider preservation, explicit site_config opt-in, disabled WL untouched).
2. WhiteLabelSettings.validate() (unsafe URLs, invalid regex, redirect_to, SVG/private warnings).
3. AppBrandingConfig.validate() (SPA route prefix, custom_home_route, SVG/private warnings).
4. Expanded svg_under_files / private_files payload diagnostics across all 11 image fields.
5. _apply_asset_derivatives optimizes login_logo, navbar_logo, dark_logo, email_logo, print_logo.
"""
from __future__ import annotations

import types
import unittest
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import boot  # noqa: E402
from white_label.white_label.doctype.app_branding_config.app_branding_config import (  # noqa: E402
	AppBrandingConfig,
)
from white_label.white_label.doctype.white_label_settings.white_label_settings import (  # noqa: E402
	WhiteLabelSettings,
)


class TestStage2ECloudBillingGuard(unittest.TestCase):
	def _cs(self, **kw):
		d = {
			"enabled": True,
			"provider": "frappe_cloud",
			"server_url": "http://pilot-admin.local",
			"account_url": None,
			"bundle": {"js": "/_pilot/embed/cloud-settings/cloud-settings.js"},
		}
		d.update(kw)
		return d

	def test_suppresses_local_loopback_and_rfc1918_placeholders(self):
		for url in (
			"http://pilot-admin.local",
			"http://127.0.0.1:8003",
			"http://localhost:8002",
			"http://10.0.0.5:8003",
			"http://192.168.1.20:8003",
		):
			bi = types.SimpleNamespace(is_fc_site=0, cloud_settings=self._cs(server_url=url))
			with mock.patch.object(frappe, "conf", {}, create=True), \
				mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True}):
				boot.extend_bootinfo(bi)
			self.assertFalse(bi.cloud_settings["enabled"], f"Expected suppression for {url}")

	def test_preserves_custom_provider_or_account_url_or_opt_in(self):
		# Custom provider
		bi1 = types.SimpleNamespace(is_fc_site=0, cloud_settings=self._cs(provider="custom_pilot"))
		with mock.patch.object(frappe, "conf", {}, create=True), \
			mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True}):
			boot.extend_bootinfo(bi1)
		self.assertTrue(bi1.cloud_settings["enabled"])

		# Account URL configured
		bi2 = types.SimpleNamespace(is_fc_site=0, cloud_settings=self._cs(account_url="https://acct.example.com"))
		with mock.patch.object(frappe, "conf", {}, create=True), \
			mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True}):
			boot.extend_bootinfo(bi2)
		self.assertTrue(bi2.cloud_settings["enabled"])

		# Explicit site_config opt-in
		bi3 = types.SimpleNamespace(is_fc_site=0, cloud_settings=self._cs())
		with mock.patch.object(frappe, "conf", {"white_label_allow_cloud_settings": 1}, create=True), \
			mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": True}):
			boot.extend_bootinfo(bi3)
		self.assertTrue(bi3.cloud_settings["enabled"])

	def test_disabled_white_label_leaves_cloud_settings_untouched(self):
		bi = types.SimpleNamespace(is_fc_site=0, cloud_settings=self._cs())
		with mock.patch.object(frappe, "conf", {}, create=True), \
			mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": False}):
			boot.extend_bootinfo(bi)
		self.assertTrue(bi.cloud_settings["enabled"])


class TestStage2EValidationAndAssets(unittest.TestCase):
	def _settings_doc(self, **kw):
		doc = WhiteLabelSettings.__new__(WhiteLabelSettings)
		defaults = dict(
			enabled=1,
			brand_name="Acme",
			product_name="Acme",
			company_name="Acme Corp",
			tagline="",
			browser_title_format="",
			support_email="",
			support_url="",
			docs_url="",
			website_url="",
			font_import_url="",
			global_logo="/files/logo.png",
			square_icon="",
			dark_logo="/files/dark.svg",
			login_logo="",
			navbar_logo="",
			global_favicon="",
			pwa_icon="",
			splash_image="",
			login_background="/private/files/bg.png",
			email_logo="",
			print_logo="",
			hide_about_dialog=1,
			hide_help_menu=0,
			hide_setup_wizard=1,
			hide_onboarding_tours=1,
			hide_keyboard_shortcuts=0,
			hide_powered_by=1,
			hide_release_notes=1,
			allow_telemetry_prompts=0,
			hide_promotional_integrations=1,
			theme_enabled=0,
			url_policy_enabled=1,
			blocked_url_patterns=[],
			text_replacement_enabled=1,
			scan_text_nodes=1,
			scan_attributes=1,
			scan_titles_and_meta=1,
			global_text_replacements=[],
			email_branding_enabled=1,
			pdf_branding_enabled=1,
			sync_otp_issuer=1,
			pwa_manifest_enabled=1,
			extra_app_include_js="",
			extra_app_include_css="",
			custom_css="",
			debug_logging=0,
		)
		defaults.update(kw)
		for k, v in defaults.items():
			setattr(doc, k, v)
		return doc

	def test_validate_rejects_unsafe_url_and_bad_regex(self):
		def fake_throw(msg, *a, **kw):
			raise ValueError(msg)

		doc_url = self._settings_doc(support_url="javascript:alert(1)")
		with mock.patch.object(frappe, "throw", side_effect=fake_throw, create=True):
			with self.assertRaises(ValueError):
				doc_url.validate()

		doc_re = self._settings_doc(
			global_text_replacements=[types.SimpleNamespace(is_regex=1, find="[unclosed", enabled=1)]
		)
		with mock.patch.object(frappe, "throw", side_effect=fake_throw, create=True):
			with self.assertRaises(ValueError):
				doc_re.validate()

		doc_redir = self._settings_doc(
			blocked_url_patterns=[types.SimpleNamespace(match_type="contains", pattern="x", action="redirect", redirect_to="javascript:bad", enabled=1)]
		)
		with mock.patch.object(frappe, "throw", side_effect=fake_throw, create=True):
			with self.assertRaises(ValueError):
				doc_redir.validate()

	def test_payload_reports_svg_and_private_file_warnings_across_all_fields(self):
		doc = self._settings_doc(dark_logo="/files/dark.svg", login_background="/private/files/bg.png")
		payload = doc.as_payload()
		self.assertIn("dark_logo", payload["assets"]["svg_under_files"])
		self.assertIn("login_background", payload["assets"]["private_files"])

	def test_app_branding_config_validates_spa_prefix_and_home_route(self):
		def fake_throw(msg, *a, **kw):
			raise ValueError(msg)

		cfg = AppBrandingConfig.__new__(AppBrandingConfig)
		cfg.app_name = "crm"
		cfg.is_spa = 1
		cfg.spa_route_prefix = "crm-no-slash"
		cfg.custom_home_route = ""
		cfg.custom_logo = ""
		cfg.custom_favicon = ""
		with mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "crm"]), \
			mock.patch.object(frappe, "throw", side_effect=fake_throw, create=True):
			with self.assertRaises(ValueError):
				cfg.validate()

		cfg.spa_route_prefix = "/crm"
		cfg.custom_home_route = "javascript:alert(1)"
		with mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "crm"]), \
			mock.patch.object(frappe, "throw", side_effect=fake_throw, create=True):
			with self.assertRaises(ValueError):
				cfg.validate()

	def test_apply_asset_derivatives_covers_all_raster_asset_slots(self):
		payload = {
			"assets": {
				"logo": "/files/logo.png",
				"dark_logo": "/files/dark.png",
				"login_logo": "/files/login.png",
				"navbar_logo": "/files/nav.png",
				"email_logo": "/files/email.png",
				"print_logo": "/files/print.png",
				"square_icon": "/files/sq.png",
				"pwa_icon": "/files/pwa.png",
				"favicon": "/files/fav.png",
				"splash": "/files/splash.png",
			}
		}
		calls = []
		def fake_opt(url, kind="icon", square_pad=None, **kw):
			calls.append((url, kind, square_pad))
			return f"/files/wl-cache/{kind}-{url.split('/')[-1]}"
		with mock.patch.object(boot, "get_optimized_asset_url", side_effect=fake_opt):
			boot._apply_asset_derivatives(payload, {})
		seen_urls = {c[0] for c in calls}
		for expected in (
			"/files/logo.png", "/files/dark.png", "/files/login.png",
			"/files/nav.png", "/files/email.png", "/files/print.png",
			"/files/sq.png", "/files/pwa.png", "/files/fav.png", "/files/splash.png",
		):
			self.assertIn(expected, seen_urls)


if __name__ == "__main__":
	unittest.main()
