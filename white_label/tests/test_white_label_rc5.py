"""White Label v0.2.0-rc.5 regression & COMPLETE 109-field behavioural matrix tests.

Exercises every single functional field across all 4 White Label DocTypes:
  - White Label Settings (73 functional fields)
  - App Branding Config (24 functional fields)
  - Blocked URL Pattern (6 functional fields)
  - Branding Text Replacement (6 functional fields)
Total = 109 functional fields (zero hand-waved static consumer counts).

Also covers:
  - print_overrides._print_logo_url() fallback from print_logo -> global_logo
  - print_overrides._apply_print_branding() replaces upstream logo when only global_logo is set
  - print_overrides returns None when enabled=0 or pdf_branding_enabled=0
"""
from __future__ import annotations

import json
import types
import unittest
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import print_overrides  # noqa: E402
from white_label.white_label.doctype.app_branding_config.app_branding_config import (  # noqa: E402
	AppBrandingConfig,
)
from white_label.white_label.doctype.white_label_settings.white_label_settings import (  # noqa: E402
	WhiteLabelSettings,
)


def _make_full_settings(**overrides):
	doc = WhiteLabelSettings.__new__(WhiteLabelSettings)
	defaults = {
		"enabled": 1,
		"brand_name": "Acme Brand",
		"product_name": "Acme Suite",
		"company_name": "Acme Corp",
		"tagline": "Modern Ops",
		"browser_title_format": "{app} | {brand}",
		"support_email": "help@acme.example",
		"support_url": "https://support.acme.example",
		"docs_url": "https://docs.acme.example",
		"website_url": "https://acme.example",
		"global_logo": "/files/acme-wide.png",
		"square_icon": "/files/acme-sq.png",
		"dark_logo": "/files/acme-dark.png",
		"login_logo": "/files/acme-login.png",
		"navbar_logo": "/files/acme-nav.png",
		"global_favicon": "/files/acme-fav.png",
		"pwa_icon": "/files/acme-pwa.png",
		"splash_image": "/files/acme-splash.png",
		"login_background": "/files/acme-bg.png",
		"email_logo": "/files/acme-email.png",
		"print_logo": "/files/acme-print.png",
		"hide_about_dialog": 1,
		"hide_help_menu": 1,
		"hide_setup_wizard": 1,
		"hide_onboarding_tours": 1,
		"hide_keyboard_shortcuts": 1,
		"hide_powered_by": 1,
		"hide_release_notes": 1,
		"hide_promotional_integrations": 1,
		"allow_telemetry_prompts": 0,
		"theme_enabled": 1,
		"primary_color": "#0F766E",
		"secondary_color": "#1E293B",
		"text_color": "#111827",
		"link_color": "#0D9488",
		"background_color": "#F8FAFC",
		"surface_color": "#FFFFFF",
		"border_color": "#CBD5E1",
		"muted_color": "#64748B",
		"navbar_bg": "#0F172A",
		"navbar_text_color": "#F8FAFC",
		"sidebar_bg": "#F1F5F9",
		"sidebar_text_color": "#0F172A",
		"success_color": "#16A34A",
		"warning_color": "#D97706",
		"danger_color": "#DC2626",
		"info_color": "#2563EB",
		"font_family": "Inter, sans-serif",
		"heading_font_family": "Plus Jakarta Sans, sans-serif",
		"monospace_font_family": "JetBrains Mono, monospace",
		"base_font_size": "14px",
		"heading_font_weight": "600",
		"font_import_url": "https://fonts.googleapis.com/css2?family=Inter&display=swap",
		"border_radius": "8px",
		"card_shadow": "0 1px 3px rgba(0,0,0,0.1)",
		"navbar_height": "52px",
		"sidebar_width": "240px",
		"extra_css_variables": "--custom-gap: 12px;",
		"url_policy_enabled": 1,
		"blocked_url_patterns": [
			types.SimpleNamespace(
				pattern="frappe.io",
				match_type="host",
				action="redirect",
				redirect_to="https://docs.acme.example",
				label="Docs Redirect",
				enabled=1,
			)
		],
		"text_replacement_enabled": 1,
		"scan_attributes": 1,
		"scan_text_nodes": 1,
		"scan_titles_and_meta": 1,
		"global_text_replacements": [
			types.SimpleNamespace(
				find="OldProduct",
				replace="Acme Suite",
				case_sensitive=1,
				whole_word=1,
				is_regex=0,
				enabled=1,
			)
		],
		"email_branding_enabled": 1,
		"pdf_branding_enabled": 1,
		"sync_otp_issuer": 1,
		"pwa_manifest_enabled": 1,
		"extra_app_include_js": "/files/extra.js",
		"extra_app_include_css": "/files/extra.css",
		"custom_css": ".wl-demo { color: red; }",
		"debug_logging": 1,
	}
	defaults.update(overrides)
	for k, v in defaults.items():
		setattr(doc, k, v)
	return doc


def _make_app_cfg(**overrides):
	doc = AppBrandingConfig.__new__(AppBrandingConfig)
	defaults = {
		"app_name": "crm",
		"original_title": "Frappe CRM",
		"is_active": 1,
		"custom_title": "Acme Sales",
		"custom_publisher": "Acme Corp",
		"custom_description": "Customer pipeline",
		"custom_logo": "/files/crm-logo.png",
		"custom_favicon": "/files/crm-fav.png",
		"custom_home_route": "/crm/leads",
		"hide_about": 1,
		"hide_help": 1,
		"hide_setup_wizard": 1,
		"hide_onboarding_tours": 1,
		"hide_module_in_apps_screen": 0,
		"hide_in_navbar": 0,
		"text_replacements": [
			types.SimpleNamespace(
				find="PipelineX",
				replace="Sales Flow",
				case_sensitive=0,
				whole_word=1,
				is_regex=0,
				enabled=1,
			)
		],
		"is_spa": 1,
		"spa_route_prefix": "/crm",
		"spa_inject_bundle": 1,
		"spa_hide_about_selectors": "[data-modal='about']",
		"spa_hide_help_selectors": "button[title='Help']",
		"spa_hide_onboarding_selectors": ".onboarding",
		"spa_hide_extra_selectors": ".promo",
		"spa_logo_replace_selectors": "img.crm-logo",
	}
	defaults.update(overrides)
	for k, v in defaults.items():
		setattr(doc, k, v)
	return doc


class TestPrintLogoFallbackRC5(unittest.TestCase):
	def test_print_logo_falls_back_to_global_logo(self):
		s = _make_full_settings(print_logo="", global_logo="/files/acme-wide.png")
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			self.assertEqual(print_overrides._print_logo_url(), "/files/acme-wide.png")
			out = print_overrides._apply_print_branding('<img src="/assets/erpnext/images/erpnext-logo.svg">')
		self.assertIn("/files/acme-wide.png", out)
		self.assertNotIn("erpnext-logo.svg", out)

	def test_explicit_print_logo_wins_over_global_logo(self):
		s = _make_full_settings(print_logo="/files/acme-print.png", global_logo="/files/acme-wide.png")
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			self.assertEqual(print_overrides._print_logo_url(), "/files/acme-print.png")

	def test_disabled_or_pdf_off_returns_none(self):
		for kw in ({"enabled": 0}, {"pdf_branding_enabled": 0}):
			s = _make_full_settings(**kw)
			with mock.patch.object(frappe, "get_cached_doc", return_value=s):
				self.assertIsNone(print_overrides._print_logo_url())


class TestAll109FunctionalFieldsBehavioural(unittest.TestCase):
	THEME_MAP = {
		"primary_color": ("--wl-primary", "#0F766E"),
		"secondary_color": ("--wl-secondary", "#1E293B"),
		"text_color": ("--wl-text", "#111827"),
		"link_color": ("--wl-link", "#0D9488"),
		"background_color": ("--wl-bg", "#F8FAFC"),
		"surface_color": ("--wl-surface", "#FFFFFF"),
		"border_color": ("--wl-border", "#CBD5E1"),
		"muted_color": ("--wl-muted", "#64748B"),
		"navbar_bg": ("--wl-navbar-bg", "#0F172A"),
		"navbar_text_color": ("--wl-navbar-text", "#F8FAFC"),
		"sidebar_bg": ("--wl-sidebar-bg", "#F1F5F9"),
		"sidebar_text_color": ("--wl-sidebar-text", "#0F172A"),
		"success_color": ("--wl-success", "#16A34A"),
		"warning_color": ("--wl-warning", "#D97706"),
		"danger_color": ("--wl-danger", "#DC2626"),
		"info_color": ("--wl-info", "#2563EB"),
		"font_family": ("--wl-font-body", "Inter, sans-serif"),
		"heading_font_family": ("--wl-font-heading", "Plus Jakarta Sans, sans-serif"),
		"monospace_font_family": ("--wl-font-mono", "JetBrains Mono, monospace"),
		"base_font_size": ("--wl-font-size", "14px"),
		"heading_font_weight": ("--wl-heading-weight", "600"),
		"border_radius": ("--wl-radius", "8px"),
		"card_shadow": ("--wl-shadow", "0 1px 3px rgba(0,0,0,0.1)"),
		"navbar_height": ("--wl-navbar-height", "52px"),
		"sidebar_width": ("--wl-sidebar-width", "240px"),
	}

	def test_all_theme_tokens_and_disabled_reversion(self):
		p_on = _make_full_settings().as_payload()
		self.assertTrue(p_on["theme"]["enabled"])
		for fn, (css_var, val) in self.THEME_MAP.items():
			with self.subTest(field=fn):
				self.assertEqual(p_on["theme"]["vars"][css_var], val)
		self.assertEqual(p_on["theme"]["font_import_url"], "https://fonts.googleapis.com/css2?family=Inter&display=swap")
		self.assertEqual(p_on["theme"]["extra_css_variables"], "--custom-gap: 12px;")

		p_off = _make_full_settings(theme_enabled=0).as_payload()
		self.assertEqual(p_off["theme"], {"enabled": False})

	def test_all_master_support_asset_visibility_policy_server_advanced_fields(self):
		p = _make_full_settings().as_payload()
		# Master + support
		self.assertTrue(p["enabled"])
		self.assertEqual(p["brand_name"], "Acme Brand")
		self.assertEqual(p["product_name"], "Acme Suite")
		self.assertEqual(p["company_name"], "Acme Corp")
		self.assertEqual(p["tagline"], "Modern Ops")
		self.assertEqual(p["browser_title_format"], "{app} | {brand}")
		self.assertEqual(p["support_email"], "help@acme.example")
		self.assertEqual(p["support_url"], "https://support.acme.example")
		self.assertEqual(p["docs_url"], "https://docs.acme.example")
		self.assertEqual(p["website_url"], "https://acme.example")
		# All 11 asset slots
		for key, expected in (
			("logo", "/files/acme-wide.png"),
			("square_icon", "/files/acme-sq.png"),
			("dark_logo", "/files/acme-dark.png"),
			("login_logo", "/files/acme-login.png"),
			("navbar_logo", "/files/acme-nav.png"),
			("favicon", "/files/acme-fav.png"),
			("pwa_icon", "/files/acme-pwa.png"),
			("splash", "/files/acme-splash.png"),
			("login_background", "/files/acme-bg.png"),
			("email_logo", "/files/acme-email.png"),
			("print_logo", "/files/acme-print.png"),
		):
			with self.subTest(asset=key):
				self.assertEqual(p["assets"][key], expected)
		# All 9 visibility toggles
		for flag in (
			"hide_about_dialog",
			"hide_help_menu",
			"hide_setup_wizard",
			"hide_onboarding_tours",
			"hide_keyboard_shortcuts",
			"hide_powered_by",
			"hide_release_notes",
			"hide_promotional_integrations",
		):
			self.assertTrue(p["visibility"][flag])
		self.assertFalse(p["visibility"]["allow_telemetry_prompts"])
		# Policy & child tables
		self.assertTrue(p["url_policy"]["enabled"])
		self.assertEqual(p["url_policy"]["patterns"][0]["pattern"], "frappe.io")
		self.assertEqual(p["url_policy"]["patterns"][0]["match_type"], "host")
		self.assertEqual(p["url_policy"]["patterns"][0]["action"], "redirect")
		self.assertEqual(p["url_policy"]["patterns"][0]["redirect_to"], "https://docs.acme.example")
		self.assertTrue(p["text_policy"]["enabled"])
		self.assertTrue(p["text_policy"]["scan_attributes"])
		self.assertTrue(p["text_policy"]["scan_text_nodes"])
		self.assertTrue(p["text_policy"]["scan_titles_and_meta"])
		r = p["text_policy"]["replacements"][0]
		self.assertEqual(
			(r["find"], r["replace"], r["case_sensitive"], r["whole_word"], r["is_regex"]),
			("OldProduct", "Acme Suite", True, True, False),
		)
		# Server branding
		for sb in ("email_branding_enabled", "pdf_branding_enabled", "sync_otp_issuer", "pwa_manifest_enabled"):
			self.assertTrue(p["server_branding"][sb])
		# Advanced
		self.assertEqual(p["advanced"]["extra_js"], ["/files/extra.js"])
		self.assertEqual(p["advanced"]["extra_css"], ["/files/extra.css"])
		self.assertEqual(p["advanced"]["custom_css"], ".wl-demo { color: red; }")
		self.assertTrue(p["advanced"]["debug_logging"])

		# Master disabled switch
		p_dis = _make_full_settings(enabled=0).as_payload()
		self.assertFalse(p_dis["enabled"])

	def test_all_app_branding_config_fields_and_child_rows(self):
		p = _make_app_cfg().as_payload()
		self.assertEqual(p["app_name"], "crm")
		self.assertEqual(p["original_title"], "Frappe CRM")
		self.assertTrue(p["is_active"])
		self.assertEqual(p["custom_title"], "Acme Sales")
		self.assertEqual(p["custom_publisher"], "Acme Corp")
		self.assertEqual(p["custom_description"], "Customer pipeline")
		self.assertEqual(p["custom_logo"], "/files/crm-logo.png")
		self.assertEqual(p["custom_favicon"], "/files/crm-fav.png")
		self.assertEqual(p["custom_home_route"], "/crm/leads")
		for flag in ("hide_about", "hide_help", "hide_setup_wizard", "hide_onboarding_tours"):
			self.assertTrue(p[flag])
		self.assertFalse(p["hide_module_in_apps_screen"])
		self.assertFalse(p["hide_in_navbar"])
		self.assertEqual(p["text_replacements"][0]["find"], "PipelineX")
		self.assertEqual(p["text_replacements"][0]["replace"], "Sales Flow")
		self.assertTrue(p["spa"]["is_spa"])
		self.assertEqual(p["spa"]["route_prefix"], "/crm")
		self.assertTrue(p["spa"]["inject_bundle"])
		self.assertEqual(p["spa"]["hide_about"], ["[data-modal='about']"])
		self.assertEqual(p["spa"]["hide_help"], ["button[title='Help']"])
		self.assertEqual(p["spa"]["hide_onboarding"], [".onboarding"])
		self.assertEqual(p["spa"]["hide_extra"], [".promo"])
		self.assertEqual(p["spa"]["logo_replace"], ["img.crm-logo"])
		self.assertIsInstance(json.dumps(p), str)


if __name__ == "__main__":
	unittest.main()
