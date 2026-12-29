"""White Label v0.2.0-rc.7 regression tests.

Covers Stage 2G.5 mandatory fixes:
- 3A Customer content preservation in outgoing emails (HTML, plain-text, subjects, quotes)
  while preserving generated chrome/boilerplate/logo/sender/footer branding.
- 3B Dark-mode theme scoping (light polarity tokens scoped to :root:not([data-theme="dark"])).
- 3C Genuine favicon_16 (16x16) and favicon_32 (32x32) raster derivatives verified via Pillow.
"""

from __future__ import annotations

import email
import os
import pathlib
import tempfile
import unittest
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from types import SimpleNamespace
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import boot as wl_boot  # noqa: E402
from white_label import email as wl_email  # noqa: E402
from white_label.utils import image_optimize as wl_img  # noqa: E402


def _make_settings(**overrides):
	base = dict(
		enabled=1,
		brand_name="AcmeCloud",
		product_name="AcmeCloud",
		text_replacement_enabled=1,
		email_branding_enabled=1,
		pdf_branding_enabled=1,
		url_policy_enabled=1,
		hide_powered_by=1,
		global_logo="/files/acme-logo.png",
		email_logo=None,
		print_logo=None,
		global_text_replacements=[],
	)
	base.update(overrides)
	return SimpleNamespace(**base)


class TestRC7CustomerEmailPreservation(unittest.TestCase):
	def setUp(self):
		frappe.local._white_label_rules = None

	def test_html_preserves_customer_prose_while_rebranding_generated_chrome(self):
		s = _make_settings()
		msg = MIMEMultipart("mixed")
		msg["Subject"] = "Renewal discussion for ERPNext and Frappe CRM"
		msg["From"] = "ERPNext <noreply@example.com>"
		msg["To"] = "customer@example.com"
		html_body = (
			"<html><head><title>ERPNext System Mail</title></head><body>"
			'<div class="email-header"><img src="/assets/erpnext/images/erpnext-logo.svg"><span>ERPNext Portal</span></div>'
			"<h2>Welcome to ERPNext!</h2>"
			"<p>Hi Team, we currently use ERPNext, Frappe, Frappe CRM, and Frappe Helpdesk across our branches.</p>"
			'<p>Reset link: <a href="https://acme.example.com/update-password?key=TOK123">https://acme.example.com/update-password?key=TOK123</a></p>'
			"<p>Reach admin@frappe.invalid for technical queries.</p>"
			"<blockquote>On Monday the client wrote: Frappe Helpdesk works great with ERPNext.</blockquote>"
			'<div data-wl-legal="1">Legal notice: ERPNext trademark notice.</div>'
			"<p>--<br>Priya Nair, ERPNext Specialist</p>"
			'<div class="default-mail-footer"><a href="https://frappe.io/erpnext?source=via_email_footer">ERPNext</a></div>'
			"<p>Sent via Frappe</p>"
			"</body></html>"
		)
		msg.attach(MIMEText(html_body, "html", "utf-8"))
		raw_att = b"Schedule: Migrate ERPNext, Frappe CRM, and Frappe Helpdesk.\n"
		att = MIMEApplication(raw_att, _subtype="octet-stream")
		att.add_header("Content-Disposition", "attachment", filename="schedule.txt")
		msg.attach(att)

		doc = SimpleNamespace(
			message=msg.as_string(),
			sender=msg["From"],
			subject=msg["Subject"],
		)
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			wl_email.apply_to_email_queue(doc)

		# Customer-authored subject preserved; generated sender display rewritten
		self.assertEqual(doc.subject, "Renewal discussion for ERPNext and Frappe CRM")
		self.assertEqual(doc.sender, "AcmeCloud <noreply@example.com>")

		parsed = email.message_from_string(doc.message)
		got_html = got_att = None
		for part in parsed.walk():
			if part.get_filename() == "schedule.txt":
				got_att = part.get_payload(decode=True)
			elif part.get_content_type() == "text/html" and not part.get_filename():
				got_html = part.get_payload(decode=True).decode("utf-8")

		# Attachments byte-for-byte intact
		self.assertEqual(got_att, raw_att)
		# Generated branding applied
		self.assertIn("<title>AcmeCloud System Mail</title>", got_html)
		self.assertIn("<span>AcmeCloud Portal</span>", got_html)
		self.assertIn("Welcome to AcmeCloud!", got_html)
		self.assertNotIn("erpnext-logo.svg", got_html)
		self.assertNotIn("via_email_footer", got_html)
		self.assertNotIn("Sent via Frappe", got_html)
		self.assertNotIn("Sent via AcmeCloud", got_html)
		# Customer-authored content, quotes, signatures, legal notices, emails, URLs preserved verbatim
		self.assertIn("we currently use ERPNext, Frappe, Frappe CRM, and Frappe Helpdesk across our branches.", got_html)
		self.assertIn("TOK123", got_html)
		self.assertIn("admin@frappe.invalid", got_html)
		self.assertIn("<blockquote>On Monday the client wrote: Frappe Helpdesk works great with ERPNext.</blockquote>", got_html)
		self.assertIn("Legal notice: ERPNext trademark notice.", got_html)
		self.assertIn("Priya Nair, ERPNext Specialist", got_html)

	def test_plain_text_preserves_customer_prose_and_rewrites_boilerplate(self):
		s = _make_settings()
		plain = (
			"Welcome to ERPNext\n"
			"We compared Frappe CRM and Frappe Helpdesk with ERPNext.\n"
			"Your ERPNext account is ready.\n"
			"Sent via ERPNext\n"
		)
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			out = wl_email._transform_mime_message(
				f"Content-Type: text/plain; charset=utf-8\n\n{plain}",
				strip_footer=True,
				replace_enabled=True,
			)
		decoded = email.message_from_string(out).get_payload(decode=True).decode("utf-8")
		self.assertIn("Welcome to AcmeCloud", decoded)
		self.assertIn("Your AcmeCloud account is ready.", decoded)
		self.assertIn("We compared Frappe CRM and Frappe Helpdesk with ERPNext.", decoded)
		self.assertNotIn("Sent via", decoded)

	def test_generated_subject_prefix_rewritten(self):
		s = _make_settings()
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			self.assertEqual(
				wl_email._rewrite_generated_email_subject("ERPNext: Daily Digest"),
				"AcmeCloud: Daily Digest",
			)
			self.assertEqual(
				wl_email._rewrite_generated_email_subject("ERPNext Notification - Account Created"),
				"AcmeCloud Notification - Account Created",
			)
			self.assertEqual(
				wl_email._rewrite_generated_email_subject("Q4 rollout of ERPNext and Frappe CRM"),
				"Q4 rollout of ERPNext and Frappe CRM",
			)
			self.assertEqual(
				wl_email._rewrite_generated_email_subject(
					"Our training includes \u201cWelcome to ERPNext\u201d and \u201cReset your Frappe password\u201d."
				),
				"Our training includes \u201cWelcome to ERPNext\u201d and \u201cReset your Frappe password\u201d.",
			)

	def test_reviewer_boilerplate_phrases_inside_customer_prose_preserved(self):
		s = _make_settings()
		sentence = "Our training includes \u201cWelcome to ERPNext\u201d and \u201cReset your Frappe password\u201d."
		quoted_line = "\u201cWelcome to ERPNext\u201d"
		html_in = (
			f"<html><body><p>{sentence}</p>"
			f"<p>{quoted_line}</p>"
			"<p>Welcome to ERPNext</p>"
			"<p>Sent via Frappe</p></body></html>"
		)
		plain_in = f"{sentence}\n{quoted_line}\nWelcome to ERPNext\nSent via Frappe\n"
		msg_html = MIMEText(html_in, "html", "utf-8")
		msg_plain = MIMEText(plain_in, "plain", "utf-8")
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			out_html = wl_email._transform_mime_message(
				msg_html.as_string(),
				strip_footer=True,
				replace_enabled=True,
			)
			out_plain = wl_email._transform_mime_message(
				msg_plain.as_string(),
				strip_footer=True,
				replace_enabled=True,
			)
		dec_html = email.message_from_string(out_html).get_payload(decode=True).decode("utf-8")
		dec_plain = email.message_from_string(out_plain).get_payload(decode=True).decode("utf-8")
		self.assertIn(sentence, dec_html)
		self.assertIn(quoted_line, dec_html)
		self.assertIn("<p>Welcome to AcmeCloud</p>", dec_html)
		self.assertNotIn("Sent via", dec_html)
		self.assertIn(sentence, dec_plain)
		self.assertIn(quoted_line, dec_plain)
		self.assertIn("\nWelcome to AcmeCloud\n", dec_plain)
		self.assertNotIn("Sent via", dec_plain)

	def test_communication_email_queue_preserves_even_standalone_boilerplate(self):
		s = _make_settings()
		doc = SimpleNamespace(
			reference_doctype="Communication",
			communication="COMM-0001",
			sender="ERPNext <noreply@example.com>",
			subject="Welcome to ERPNext",
			message=(
				"Content-Type: text/html; charset=utf-8\n\n"
				"<html><body><p>Welcome to ERPNext</p><p>Sent via Frappe</p></body></html>"
			),
		)
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			wl_email.apply_to_email_queue(doc)
		self.assertEqual(doc.subject, "Welcome to ERPNext")
		self.assertEqual(doc.sender, "AcmeCloud <noreply@example.com>")
		dec_msg = email.message_from_string(doc.message).get_payload(decode=True).decode("utf-8")
		self.assertIn("<p>Welcome to ERPNext</p>", dec_msg)
		self.assertNotIn("Sent via", dec_msg)


class TestRC7DarkModeScoping(unittest.TestCase):
	def test_theme_js_scopes_polarity_tokens_outside_dark_mode(self):
		src = (pathlib.Path(__file__).resolve().parent.parent / "public" / "js" / "modules" / "theme.js").read_text(encoding="utf-8")
		self.assertIn('const LIGHT_ONLY_TOKENS = new Set(', src)
		self.assertIn(':root:not([data-theme="dark"])', src)
		for tok in ("--wl-bg", "--wl-surface", "--wl-border", "--wl-text", "--wl-navbar-bg", "--wl-sidebar-bg"):
			self.assertIn(f'"{tok}"', src)


class TestRC7FaviconDerivatives(unittest.TestCase):
	def test_favicon_16_and_32_presets_and_actual_dimensions(self):
		self.assertEqual(wl_img.DERIVATIVE_SIZES.get("favicon_16"), 16)
		self.assertEqual(wl_img.DERIVATIVE_SIZES.get("favicon_32"), 32)
		self.assertIn("favicon_16", wl_img.SQUARE_PAD_KINDS)
		self.assertIn("favicon_32", wl_img.SQUARE_PAD_KINDS)

		try:
			from PIL import Image
		except ImportError:
			self.skipTest("Pillow not installed in standalone env")

		with tempfile.TemporaryDirectory() as tmp:
			src_path = os.path.join(tmp, "wide-brand.png")
			Image.new("RGBA", (320, 80), (15, 118, 110, 255)).save(src_path)
			with mock.patch.object(wl_img, "_public_files_dir", return_value=tmp):
				for kind, expected in (
					("favicon_16", (16, 16)),
					("favicon_32", (32, 32)),
					("icon_48", (48, 48)),
					("favicon", (64, 64)),
					("icon", (128, 128)),
					("pwa_192", (192, 192)),
					("pwa_512", (512, 512)),
				):
					url = wl_img.get_optimized_asset_url("/files/wide-brand.png", kind=kind, generate=True)
					self.assertTrue(url and url.startswith("/files/wl-cache/"), f"Expected derivative for {kind}, got {url}")
					out_path = os.path.join(tmp, url[len("/files/"):])
					with Image.open(out_path) as im:
						self.assertEqual(im.size, expected, f"{kind} size mismatch")

	def test_boot_apply_asset_derivatives_adds_favicon_16_and_32(self):
		gp = {"assets": {"favicon": "/files/icon.png", "square_icon": "/files/icon.png"}}
		calls = []
		def fake_opt(url, kind="icon", square_pad=None):
			calls.append((url, kind, square_pad))
			return f"/files/wl-cache/{kind}.png"
		with mock.patch.object(wl_boot, "get_optimized_asset_url", side_effect=fake_opt):
			wl_boot._apply_asset_derivatives(gp, {})
		self.assertEqual(gp["assets"]["favicon_16"], "/files/wl-cache/favicon_16.png")
		self.assertEqual(gp["assets"]["favicon_32"], "/files/wl-cache/favicon_32.png")
		self.assertIn(("/files/icon.png", "favicon_16", True), calls)
		self.assertIn(("/files/icon.png", "favicon_32", True), calls)


if __name__ == "__main__":
	unittest.main()
