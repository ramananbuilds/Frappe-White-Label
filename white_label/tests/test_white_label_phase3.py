"""Phase 3 regression tests (standalone, zero Frappe bench required)."""
from __future__ import annotations

import os
import tempfile
import types
import unittest
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

from white_label.email import strip_standard_email_footer  # noqa: E402
from white_label.middleware import _match_spa, _rewrite_spa_head_metadata  # noqa: E402
from white_label.spa_defaults import SPA_DEFAULTS  # noqa: E402
from white_label.utils import assets, image_optimize  # noqa: E402
from white_label.www.manifest import _short_name  # noqa: E402


class TestPhase3Regressions(unittest.TestCase):
	def test_all_required_derivative_sizes_present(self):
		sizes = set(image_optimize.DERIVATIVE_SIZES.values())
		for required in (16, 32, 48, 64, 128, 192, 512):
			self.assertIn(required, sizes)

	def test_square_padding_preserves_wide_logo_aspect_ratio(self):
		try:
			from PIL import Image
		except ImportError:
			self.skipTest("Pillow not installed")

		with tempfile.TemporaryDirectory() as tmp:
			pub_dir = os.path.join(tmp, "public", "files")
			os.makedirs(pub_dir)
			src_path = os.path.join(pub_dir, "wide.png")
			# Create a 320x80 opaque teal wide logo
			img = Image.new("RGBA", (320, 80), (15, 118, 110, 255))
			img.save(src_path)

			with mock.patch.object(image_optimize, "_public_files_dir", return_value=pub_dir):
				for kind, target in (("icon_16", 16), ("icon_32", 32), ("icon_48", 48), ("favicon", 64), ("icon", 128), ("pwa_192", 192), ("pwa_512", 512)):
					out_url = image_optimize.get_optimized_asset_url("/files/wide.png", kind=kind, generate=True)
					self.assertIsNotNone(out_url)
					self.assertIn("/files/wl-cache/", out_url)
					out_file = os.path.join(pub_dir, "wl-cache", os.path.basename(out_url))
					with Image.open(out_file) as out_img:
						self.assertEqual(out_img.size, (target, target), f"{kind} must be exact square {target}x{target}")
						self.assertEqual(out_img.mode, "RGBA")
						# Top corner must be transparent padding (not stretched teal!)
						self.assertEqual(out_img.getpixel((0, 0))[3], 0)
						# Center must remain opaque teal
						self.assertEqual(out_img.getpixel((target // 2, target // 2))[3], 255)

	def test_email_footer_strip_removes_dangling_parens_preserves_customer_text(self):
		raw = (
			"Hello from Acme (Enterprise Plan)!\r\n"
			"We noted your request (ref #42).\r\n"
			"Sent via ERPNext (https://erpnext.com?source=via_email_footer)\r\n"
			"(\r\n"
			"(\r\n"
		)
		cleaned = strip_standard_email_footer(raw)
		self.assertIn("Acme (Enterprise Plan)!", cleaned)
		self.assertIn("(ref #42).", cleaned)
		self.assertNotIn("via_email_footer", cleaned)
		self.assertNotIn("\n(\r\n", cleaned)
		self.assertNotIn("\n(\n", cleaned)

	def test_short_name_avoids_mid_word_cut(self):
		self.assertEqual(_short_name("BizSmith Alpha"), "BizSmith")
		self.assertEqual(_short_name("Nova Retail"), "Nova Retail")
		self.assertEqual(_short_name("Supercalifragilistic"), "Supercalifra")

	def test_middleware_matches_spa_even_when_per_app_inactive(self):
		cfg = {
			"enabled": True,
			"brand_name": "Nova Retail",
			"apps": {
				"crm": {"is_active": False, "spa": {"is_spa": True, "route_prefix": "/crm"}},
			},
		}
		for path in ("/crm", "/crm/setup", "/helpdesk/setup", "/hrms", "/wiki-app"):
			match = _match_spa(path, cfg)
			self.assertIsNotNone(match, f"Expected SPA match for {path}")

	def test_rewrite_spa_head_metadata_replaces_title_theme_and_icons(self):
		html_in = (
			'<html><head>'
			'<title>Frappe CRM</title>'
			'<meta name="apple-mobile-web-app-title" content="Frappe CRM">'
			'<meta name="theme-color" content="#fff">'
			'<link rel="icon" href="/assets/crm/manifest/apple-icon-180.png">'
			'<link rel="mask-icon" href="/assets/helpdesk/desk/manifest/manifest-icon-192.maskable.png">'
			'</head><body></body></html>'
		)
		cfg = {
			"brand_name": "Nova Retail",
			"product_name": "Nova Suite",
			"browser_title_format": "{app} · {brand}",
			"assets": {"favicon": "/files/nova-fav.png"},
			"theme": {"vars": {"--wl-primary": "#C2410C"}},
		}
		out = _rewrite_spa_head_metadata(html_in, cfg, {"is_active": False}, app_name="crm")
		self.assertIn("<title>CRM · Nova Suite</title>", out)
		self.assertIn('content="CRM · Nova Suite"', out)
		self.assertIn('content="#C2410C"', out)
		self.assertIn('href="/files/nova-fav.png"', out)
		self.assertNotIn("Frappe CRM", out)
		self.assertNotIn("apple-icon-180.png", out)

	def test_spa_defaults_cover_crm_helpdesk_hrms_wiki(self):
		for app in ("crm", "helpdesk", "hrms", "wiki"):
			self.assertIn(app, SPA_DEFAULTS)
			self.assertTrue(SPA_DEFAULTS[app]["route_prefix"].startswith("/"))

	def test_no_hardcoded_bizsmith_in_defaults(self):
		self.assertEqual(assets.DEFAULT_BRAND_NAME, "")
		self.assertEqual(assets.get_support_menu_label(None), "Support")
		self.assertEqual(assets.get_support_menu_label("Acme"), "Acme Support")
		self.assertTrue(assets.is_svg_url("/files/logo.svg"))
		self.assertFalse(assets.is_svg_url("/files/logo.png"))

	def test_otp_sync_uses_set_single_value_not_save(self):
		from white_label.white_label.doctype.white_label_settings.white_label_settings import WhiteLabelSettings
		calls = []
		fake_db = types.SimpleNamespace(
			get_single_value=lambda dt, fn: "Frappe Framework",
			set_single_value=lambda dt, fn, val, **kw: calls.append((dt, fn, val)),
		)
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		inst.enabled = 1
		inst.sync_otp_issuer = 1
		inst.brand_name = "Nova Retail"
		inst.product_name = ""
		with mock.patch("frappe.db", fake_db):
			inst._sync_otp_issuer()
		self.assertEqual(calls, [("System Settings", "otp_issuer_name", "Nova Retail")])


if __name__ == "__main__":
	unittest.main()
