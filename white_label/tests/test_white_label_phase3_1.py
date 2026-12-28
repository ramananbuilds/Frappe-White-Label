"""Phase 3.1 regression tests (standalone, zero Frappe bench required)."""
from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

from white_label.boot import _resolve_square_icon, _mutate_app_entry  # noqa: E402
from white_label.email import _rewrite_email_logo  # noqa: E402
from white_label.print_overrides import _apply_print_branding  # noqa: E402
from white_label.utils.assets import DEFAULT_FALLBACK_LOGO, generate_monogram_data_url  # noqa: E402


class TestPhase31Regressions(unittest.TestCase):
	def test_square_icon_5_tier_priority(self):
		# Tier 1: app-specific custom_favicon
		p1 = {"brand_name": "Nova", "assets": {"square_icon": "/files/sq.png", "pwa_icon": "/files/pwa.png"}}
		self.assertEqual(
			_resolve_square_icon(p1, {"is_active": True, "custom_favicon": "/files/app-fav.png", "custom_logo": "/files/app-logo.png"}),
			"/files/app-fav.png",
		)
		# Tier 2: configured square_icon (even when app inactive)
		self.assertEqual(_resolve_square_icon(p1, {"is_active": False, "custom_favicon": "/files/app-fav.png"}), "/files/sq.png")
		# Tier 3: configured pwa_icon
		p3 = {"brand_name": "Nova", "assets": {"pwa_icon": "/files/pwa.png"}}
		self.assertEqual(_resolve_square_icon(p3, None), "/files/pwa.png")
		# Tier 4: generated neutral monogram (never stretches wide logo!)
		p4 = {"brand_name": "Nova Retail", "assets": {"logo": "/files/wide-320x80.png"}, "theme": {"vars": {"--wl-primary": "#C2410C"}}}
		mono = _resolve_square_icon(p4, None)
		self.assertTrue(mono.startswith("data:image/svg+xml;utf8,"))
		self.assertIn("%23C2410C", mono)
		self.assertIn("%3EN%3C", mono)
		# Tier 5: neutral bundled fallback
		self.assertEqual(_resolve_square_icon({"assets": {}}, None), DEFAULT_FALLBACK_LOGO)

	def test_monogram_sanitizes_color_and_letter(self):
		url = generate_monogram_data_url("@bad", "javascript:alert(1)")
		self.assertTrue(url.startswith("data:image/svg+xml;utf8,"))
		self.assertIn("%23475569", url)
		self.assertIn("%3EA%3C", url)

	def test_framework_label_overridable_via_app_branding_config(self):
		meta = {"app_name": "frappe", "app_title": "Framework", "app_logo_url": "/assets/frappe/images/framework.png"}
		payload = {"brand_name": "Alpha", "assets": {"square_icon": "/files/alpha-sq.png"}}
		# Disabled App Branding Config preserves upstream title while replacing vendor logo with square icon
		out_inactive = _mutate_app_entry(meta, {"frappe": {"is_active": False, "custom_title": "Ignored"}}, None, payload=payload)
		self.assertEqual(out_inactive["app_title"], "Framework")
		self.assertEqual(out_inactive["app_logo_url"], "/files/alpha-sq.png")
		# Active App Branding Config overrides display title without altering app_name identifier
		out_active = _mutate_app_entry(meta, {"frappe": {"is_active": True, "custom_title": "Alpha Core"}}, None, payload=payload)
		self.assertEqual(out_active["app_name"], "frappe")
		self.assertEqual(out_active["app_title"], "Alpha Core")

	def test_email_logo_rewrites_upstream_only_preserves_customer_images(self):
		html = (
			'<img src="https://example.com/assets/erpnext/images/erpnext-logo.svg">'
			'<img src="/files/customer-invoice-photo.png">'
		)
		out = _rewrite_email_logo(html, "/files/nova-email-logo.png")
		self.assertIn('src="/files/nova-email-logo.png"', out)
		self.assertIn('src="/files/customer-invoice-photo.png"', out)
		self.assertNotIn("erpnext-logo.svg", out)

	def test_print_logo_rewrites_upstream_print_html(self):
		html = '<img src="/assets/frappe/images/frappe-framework-logo.svg"><img src="/files/client-letterhead.png">'
		with mock.patch("white_label.print_overrides._print_logo_url", return_value="/files/nova-print-logo.png"), \
			mock.patch("white_label.print_overrides.apply_replacements_html", side_effect=lambda x: x):
			out = _apply_print_branding(html)
		self.assertIn('src="/files/nova-print-logo.png"', out)
		self.assertIn('src="/files/client-letterhead.png"', out)

	def test_otp_sync_respects_disabled_toggle(self):
		from white_label.white_label.doctype.white_label_settings.white_label_settings import WhiteLabelSettings
		calls = []
		fake_db = types.SimpleNamespace(
			get_single_value=lambda dt, fn: "Custom Corp OTP",
			set_single_value=lambda dt, fn, val, **kw: calls.append((dt, fn, val)),
		)
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		inst.enabled = 1
		inst.sync_otp_issuer = 0
		inst.brand_name = "Nova Retail"
		with mock.patch("frappe.db", fake_db):
			inst._sync_otp_issuer()
		self.assertEqual(calls, [])

	def test_otp_sync_preserves_custom_issuer_even_when_enabled(self):
		from white_label.white_label.doctype.white_label_settings.white_label_settings import WhiteLabelSettings
		calls = []
		fake_db = types.SimpleNamespace(
			get_single_value=lambda dt, fn: "Custom Corp 2FA",
			set_single_value=lambda dt, fn, val, **kw: calls.append((dt, fn, val)),
		)
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		inst.enabled = 1
		inst.sync_otp_issuer = 1
		inst.brand_name = "Nova Retail"
		inst.product_name = "Nova Suite"
		with mock.patch("frappe.db", fake_db):
			inst._sync_otp_issuer()
		self.assertEqual(calls, [])

	def test_otp_sync_updates_when_brand_changed_from_previous(self):
		from white_label.white_label.doctype.white_label_settings.white_label_settings import WhiteLabelSettings
		calls = []
		fake_db = types.SimpleNamespace(
			get_single_value=lambda dt, fn: "Old Brand",
			set_single_value=lambda dt, fn, val, **kw: calls.append((dt, fn, val)),
		)
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		inst.enabled = 1
		inst.sync_otp_issuer = 1
		inst.brand_name = "New Brand"
		inst.product_name = ""
		inst.get_doc_before_save = lambda: types.SimpleNamespace(brand_name="Old Brand", product_name="")
		with mock.patch("frappe.db", fake_db):
			inst._sync_otp_issuer()
		self.assertEqual(calls, [("System Settings", "otp_issuer_name", "New Brand")])

	def test_email_logo_rewrites_inside_quoted_printable_mime(self):
		import email.encoders
		from email.mime.multipart import MIMEMultipart
		from email.mime.text import MIMEText
		from white_label.email import _transform_mime_message

		msg = MIMEMultipart("alternative")
		html_part = MIMEText("", "html", "utf-8")
		del html_part["Content-Transfer-Encoding"]
		html_part.set_payload(
			b'<html><body><img src="https://nova.localhost/assets/erpnext/images/erpnext-logo.svg"><p>Hello</p></body></html>'
		)
		email.encoders.encode_quopri(html_part)
		msg.attach(html_part)

		out = _transform_mime_message(
			msg.as_string(),
			strip_footer=True,
			replace_enabled=False,
			email_logo="https://nova.localhost/files/nova-email.png",
		)
		parsed = email.message_from_string(out)
		decoded = next(p.get_payload(decode=True).decode("utf-8") for p in parsed.walk() if p.get_content_type() == "text/html")
		self.assertIn("https://nova.localhost/files/nova-email.png", decoded)
		self.assertNotIn("erpnext-logo.svg", decoded)

	def test_as_payload_keeps_square_icon_independent_from_wide_logo(self):
		from white_label.white_label.doctype.white_label_settings.white_label_settings import WhiteLabelSettings
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		for k, v in dict(
			enabled=1, brand_name="Acme", product_name="Acme Cloud", company_name="Acme Ltd",
			tagline="", browser_title_format="{app} | {brand}", support_email="", support_url="",
			docs_url="", website_url="", global_logo="/files/wide-320x80.png", square_icon="",
			dark_logo="/files/dark.png", login_logo="/files/login.png", navbar_logo="/files/nav.png",
			global_favicon="", pwa_icon="", email_logo="", print_logo="", splash_image="",
			login_background="", hide_about_dialog=1, hide_help_menu=0, hide_setup_wizard=1,
			hide_onboarding_tours=1, hide_keyboard_shortcuts=0, hide_powered_by=1,
			hide_release_notes=1, allow_telemetry_prompts=0, hide_promotional_integrations=1,
			theme_enabled=0, url_policy_enabled=1, blocked_url_patterns=[],
			text_replacement_enabled=1, scan_text_nodes=1, scan_attributes=1,
			scan_titles_and_meta=1, global_text_replacements=[],
			extra_app_include_js="", extra_app_include_css="", custom_css="", debug_logging=0,
		).items():
			setattr(inst, k, v)
		payload = inst.as_payload()
		self.assertEqual(payload["product_name"], "Acme Cloud")
		self.assertEqual(payload["company_name"], "Acme Ltd")
		self.assertEqual(payload["browser_title_format"], "{app} | {brand}")
		self.assertIsNone(payload["assets"]["square_icon"])
		self.assertIsNone(payload["assets"]["pwa_icon"])
		self.assertEqual(payload["assets"]["dark_logo"], "/files/dark.png")
		self.assertEqual(payload["assets"]["login_logo"], "/files/login.png")
		self.assertEqual(payload["assets"]["navbar_logo"], "/files/nav.png")

	def test_sync_installed_apps_requires_system_manager(self):
		from white_label.api import apps as wl_apps
		with mock.patch("frappe.only_for") as only_for_mock, \
			mock.patch.object(wl_apps, "_sync_installed_apps_internal", return_value={"created": [], "updated": [], "total_installed": 0}):
			wl_apps.sync_installed_apps()
			only_for_mock.assert_called_once_with("System Manager")

	def test_text_replacer_derives_brand_defaults_and_respects_explicit_disable(self):
		from white_label.utils import text_replacer
		fake_settings = types.SimpleNamespace(
			enabled=1,
			text_replacement_enabled=1,
			brand_name="Nova Retail",
			product_name="Nova Cloud",
			global_text_replacements=[
				types.SimpleNamespace(find="ERPNext", replace="Ignored", enabled=0, case_sensitive=1, whole_word=1, is_regex=0),
			],
		)
		frappe_mod = sys.modules["frappe"]
		if hasattr(frappe_mod.local, "_white_label_rules"):
			delattr(frappe_mod.local, "_white_label_rules")
		with mock.patch.object(frappe_mod, "get_cached_doc", return_value=fake_settings, create=True):
			self.assertEqual(text_replacer.apply_replacements("Welcome to Frappe Framework"), "Welcome to Nova Cloud")
			self.assertEqual(text_replacer.apply_replacements("Frappe CRM"), "CRM")
			# Explicit disabled row suppresses derived fallback!
			self.assertEqual(text_replacer.apply_replacements("ERPNext Invoice"), "ERPNext Invoice")
		if hasattr(frappe_mod.local, "_white_label_rules"):
			delattr(frappe_mod.local, "_white_label_rules")


if __name__ == "__main__":
	unittest.main()
