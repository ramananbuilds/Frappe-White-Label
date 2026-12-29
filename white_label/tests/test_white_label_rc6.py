"""White Label v0.2.0-rc.6 regression tests.

Covers Stage 2G fixes:
- 2G.1 Safe text replacement (emails, URLs, paths, inputs, contenteditable, data-wl-skip, legal)
- 2G.2 Complete promotional footer removal in email & PDF before generic text replacement
- 2G.3 Upstream apple-touch-startup-image stripping (Helpdesk/CRM/HRMS/Wiki) while keeping custom links
- 2G.4 Mobile Desktop 3-column responsive grid CSS guardrails
- 2G.5 Optional hide_flow_utility field default & serialization
"""

from __future__ import annotations

import email
import pathlib
import unittest
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from types import SimpleNamespace
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import email as wl_email  # noqa: E402
from white_label import middleware as wl_mw  # noqa: E402
from white_label import print_overrides as wl_print  # noqa: E402
from white_label.utils import text_replacer as wl_tr  # noqa: E402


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
		hide_flow_utility=0,
		global_logo="/files/acme-logo.png",
		email_logo=None,
		print_logo=None,
		global_text_replacements=[
			SimpleNamespace(find="Frappe Framework", replace="AcmeCloud", case_sensitive=1, whole_word=0, is_regex=0, enabled=1),
			SimpleNamespace(find="ERPNext", replace="ERP", case_sensitive=0, whole_word=1, is_regex=0, enabled=1),
			SimpleNamespace(find="Frappe", replace="AcmeCloud", case_sensitive=0, whole_word=1, is_regex=0, enabled=1),
		],
	)
	base.update(overrides)
	return SimpleNamespace(**base)


class TestRC6SafeTextReplacement(unittest.TestCase):
	def setUp(self):
		frappe.local._white_label_rules = None

	def test_preserves_emails_urls_paths_and_protected_html(self):
		s = _make_settings()
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			self.assertEqual(wl_tr.apply_replacements("admin@frappe.invalid"), "admin@frappe.invalid")
			self.assertEqual(wl_tr.apply_replacements("support@frappe.io"), "support@frappe.io")
			self.assertEqual(
				wl_tr.apply_replacements("Visit https://example.com/frappe?token=frappe123"),
				"Visit https://example.com/frappe?token=frappe123",
			)
			self.assertEqual(
				wl_tr.apply_replacements("Logo /assets/frappe/images/logo.svg stays"),
				"Logo /assets/frappe/images/logo.svg stays",
			)
			self.assertEqual(
				wl_tr.apply_replacements("Welcome to Frappe Framework!"),
				"Welcome to AcmeCloud!",
			)
			html_in = (
				'<p>Contact admin@frappe.invalid for Frappe Framework help.</p>'
				'<div data-wl-skip="1">Frappe Manufacturing Invoice</div>'
				'<div data-wl-legal="1">Copyright Frappe Technologies</div>'
				'<div contenteditable="true">User typed Frappe here</div>'
				'<input value="Frappe" />'
				'<textarea>ERPNext note</textarea>'
				'<a href="https://example.com/frappe?a=1">https://example.com/frappe</a>'
				'<p>தமிழ் மற்றும் Frappe உள்ளடக்கம்</p>'
			)
			out = wl_tr.apply_replacements_html(html_in)
			self.assertIn("admin@frappe.invalid", out)
			self.assertIn("AcmeCloud help.", out)
			self.assertIn("Frappe Manufacturing Invoice", out)
			self.assertIn("Copyright Frappe Technologies", out)
			self.assertIn("User typed Frappe here", out)
			self.assertIn('value="Frappe"', out)
			self.assertIn("<textarea>ERPNext note</textarea>", out)
			self.assertIn('href="https://example.com/frappe?a=1"', out)
			self.assertIn(">https://example.com/frappe</a>", out)
			self.assertIn("தமிழ் மற்றும் AcmeCloud உள்ளடக்கம்", out)

	def test_disabled_replacement_rule_is_respected(self):
		s = _make_settings(
			global_text_replacements=[
				SimpleNamespace(find="Frappe Framework", replace="AcmeCloud", case_sensitive=1, whole_word=0, is_regex=0, enabled=0),
			]
		)
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			self.assertEqual(wl_tr.apply_replacements("Frappe Framework"), "Frappe Framework")


class TestRC6FooterRemoval(unittest.TestCase):
	def setUp(self):
		frappe.local._white_label_rules = None

	def test_pdf_removes_powered_by_instead_of_rebranding_it(self):
		s = _make_settings()
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			html_in = (
				'<div><h1>Quotation</h1>'
				'<img src="/assets/erpnext/images/erpnext-logo.svg">'
				'<p>Customer prose: we evaluated powered by Frappe in Q1.</p>'
				'<p>Powered by Frappe Framework</p>'
				'</div>'
			)
			out = wl_print._apply_print_branding(html_in)
			self.assertNotIn("Powered by AcmeCloud", out)
			self.assertNotIn("Powered by Frappe", out)
			self.assertNotIn("erpnext-logo.svg", out)
			self.assertIn("/files/acme-logo.png", out)
			self.assertIn("we evaluated powered by", out)

	def test_email_removes_sent_via_and_preserves_attachments_byte_for_byte(self):
		s = _make_settings()
		msg = MIMEMultipart("mixed")
		msg["Subject"] = "Invoice INV-1"
		msg["From"] = "ERPNext Billing <billing@example.com>"
		msg["To"] = "user@example.com"
		html_body = (
			'<html><body>'
			'<img src="/assets/erpnext/images/erpnext-logo.svg">'
			'<p>Reset: https://app.example.com/update-password?key=abc123</p>'
			'<p>Contact admin@frappe.invalid</p>'
			'<p>Sent via Frappe</p>'
			'<p>Powered by ERPNext</p>'
			'</body></html>'
		)
		msg.attach(MIMEText(html_body, "html"))
		raw_att = b"Contract referencing ERPNext and Frappe."
		att = MIMEApplication(raw_att, _subtype="octet-stream")
		att.add_header("Content-Disposition", "attachment", filename="contract.txt")
		msg.attach(att)
		txt_att = MIMEText("Notes mentioning Frappe Framework.", "plain")
		txt_att.add_header("Content-Disposition", "attachment", filename="notes.txt")
		msg.attach(txt_att)

		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			out = wl_email._transform_mime_message(
				msg.as_string(),
				strip_footer=True,
				replace_enabled=True,
				email_logo="https://app.example.com/files/acme-logo.png",
			)
		parsed = email.message_from_string(out)
		got_html = got_bin = got_txt = None
		for part in parsed.walk():
			fn = part.get_filename()
			if fn == "contract.txt":
				got_bin = part.get_payload(decode=True)
			elif fn == "notes.txt":
				got_txt = part.get_payload(decode=True)
			elif part.get_content_type() == "text/html" and not fn:
				got_html = part.get_payload(decode=True).decode("utf-8")
		self.assertEqual(got_bin, raw_att)
		self.assertEqual(got_txt, b"Notes mentioning Frappe Framework.")
		self.assertNotIn("Sent via AcmeCloud", got_html)
		self.assertNotIn("Sent via Frappe", got_html)
		self.assertNotIn("Powered by", got_html)
		self.assertIn("admin@frappe.invalid", got_html)
		self.assertIn("https://app.example.com/update-password?key=abc123", got_html)
		self.assertIn("https://app.example.com/files/acme-logo.png", got_html)

	def test_plain_text_email_strips_sent_via(self):
		s = _make_settings()
		with mock.patch.object(frappe, "get_cached_doc", return_value=s):
			out = wl_email.strip_standard_email_footer("Hello\nSent via Frappe\nRegards\n")
		self.assertNotIn("Sent via", out)
		self.assertIn("Hello", out)
		self.assertIn("Regards", out)


class TestRC6SplashAndFlowAndCss(unittest.TestCase):
	def test_strip_upstream_apple_splash_links_preserves_custom_and_comments(self):
		html_in = (
			"<head>"
			'<!-- <link rel="apple-touch-startup-image" href="/assets/helpdesk/desk/manifest/apple-splash-1.jpg"> -->'
			'<link rel="apple-touch-startup-image" href="/assets/helpdesk/desk/manifest/apple-splash-2048-2732.jpg">'
			'<link href="/assets/crm/frontend/manifest/apple-splash-1242-2688.jpg" rel=\'apple-touch-startup-image\'>'
			'<link rel="apple-touch-startup-image" href="/files/custom-splash.png">'
			'<link rel="icon" href="/files/favicon.png">'
			"</head>"
		)
		out = wl_mw._strip_upstream_apple_splash_links(html_in)
		self.assertNotIn("apple-splash-2048-2732.jpg", out)
		self.assertNotIn("apple-splash-1242-2688.jpg", out)
		self.assertIn("/files/custom-splash.png", out)
		self.assertIn("/files/favicon.png", out)
		self.assertIn("<!-- ", out)

	def test_mobile_desktop_grid_css_present(self):
		css = (pathlib.Path(__file__).resolve().parent.parent / "public" / "css" / "white_label.bundle.css").read_text(encoding="utf-8")
		self.assertIn("minmax(0, 1fr)", css)
		self.assertIn("max-width: 570px", css)
		self.assertIn("max-width: 340px", css)

	def test_hide_flow_utility_field_in_schema(self):
		import json

		schema = json.loads(
			(
				pathlib.Path(__file__).resolve().parent.parent
				/ "white_label"
				/ "doctype"
				/ "white_label_settings"
				/ "white_label_settings.json"
			).read_text(encoding="utf-8")
		)
		matches = [f for f in schema["fields"] if f.get("fieldname") == "hide_flow_utility"]
		self.assertEqual(len(matches), 1)
		self.assertEqual(matches[0]["default"], "0")


if __name__ == "__main__":
	unittest.main()
