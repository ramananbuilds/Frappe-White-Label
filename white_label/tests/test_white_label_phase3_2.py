"""Phase 3.2 regression tests (standalone, shared stub — zero order dependence).

Covers:
1. Email attachment byte-for-byte preservation (text/plain, text/html, nested
   multipart, inline Content-ID, base64, quoted-printable, embedded rfc822,
   multipart/signed, customer-authored text) + body footer/logo rewrite.
2. Reversible persistent settings (Navbar Settings.app_logo & OTP issuer):
   first enable, repeated saves, brand changes, disable restore, re-enable,
   manual admin override preservation, legacy unrecorded safety, uninstall.
3. Existing-installation migration opt-out semantics for hide_promotional_integrations.
"""
from __future__ import annotations

import email
import email.encoders
import types
import unittest
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.message import MIMEMessage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import install as wl_install  # noqa: E402
from white_label.email import _transform_mime_message  # noqa: E402
from white_label.white_label.doctype.white_label_settings.white_label_settings import (  # noqa: E402
	_KEY_MANAGED_NAV,
	_KEY_PREV_NAV,
	_KEY_PROMO_OPT_OUT,
	_UNRECORDED,
	WhiteLabelSettings,
	_sync_reversible_single,
)


class _FakeDB:
	def __init__(self, singles=None, defaults=None):
		self.singles = dict(singles or {})
		self.defaults = dict(defaults or {})

	def get_single_value(self, dt, fn):
		return self.singles.get((dt, fn))

	def set_single_value(self, dt, fn, val, **kw):
		self.singles[(dt, fn)] = val

	def get_default(self, key, parent="__default"):
		return self.defaults.get(key)

	def set_default(self, key, val, parent="__default"):
		self.defaults[key] = val


class TestEmailAttachmentPreservation(unittest.TestCase):
	def _build_full_test_message(self):
		root = MIMEMultipart("mixed")
		root["Subject"] = "Monthly Report"

		alt = MIMEMultipart("alternative")
		plain_body = MIMEText("", "plain", "utf-8")
		del plain_body["Content-Transfer-Encoding"]
		plain_body.set_payload(
			b"Hello! Customer note: ERPNext export attached (ref #42).\r\n"
			b"Sent via ERPNext (https://erpnext.com?source=via_email_footer)\r\n(\r\n"
		)
		email.encoders.encode_quopri(plain_body)
		alt.attach(plain_body)

		html_body = MIMEText("", "html", "utf-8")
		del html_body["Content-Transfer-Encoding"]
		html_body.set_payload(
			b'<html><body>'
			b'<img src="https://nova.localhost/assets/erpnext/images/erpnext-logo.svg">'
			b'<p>Welcome to Frappe Framework</p>'
			b'<div class="default-mail-footer">Sent via <a href="https://erpnext.com?source=via_email_footer">ERPNext</a></div>'
			b'</body></html>'
		)
		email.encoders.encode_quopri(html_body)
		alt.attach(html_body)

		related = MIMEMultipart("related")
		related.attach(alt)
		# Inline image with Content-ID
		png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR-inline-img"
		inline_img = MIMEImage(png_bytes, _subtype="png")
		inline_img.add_header("Content-ID", "<logo-inline@customer.example>")
		inline_img.add_header("Content-Disposition", "inline", filename="customer-inline.png")
		related.attach(inline_img)
		root.attach(related)

		# 1. text/plain attachment containing ERPNext (quoted-printable)
		txt_bytes = b"ERPNext raw ledger line 1\r\nPowered by Frappe Framework\r\n"
		txt_att = MIMEText("", "plain", "utf-8")
		del txt_att["Content-Transfer-Encoding"]
		txt_att.set_payload(txt_bytes)
		email.encoders.encode_quopri(txt_att)
		txt_att.add_header("Content-Disposition", "attachment", filename="ledger-erpnext.txt")
		root.attach(txt_att)

		# 2. text/html attachment containing Frappe (base64)
		html_att_bytes = b"<html><body><h1>Frappe Framework Contract</h1><p>Do not alter.</p></body></html>"
		html_att = MIMEText("", "html", "utf-8")
		del html_att["Content-Transfer-Encoding"]
		html_att.set_payload(html_att_bytes)
		email.encoders.encode_base64(html_att)
		html_att.add_header("Content-Disposition", "attachment", filename="contract.html")
		root.attach(html_att)

		# 3. Binary attachment
		bin_bytes = b"%PDF-1.4\nERPNext Frappe binary payload\x00\xff"
		bin_att = MIMEApplication(bin_bytes, _subtype="pdf")
		bin_att.add_header("Content-Disposition", "attachment", filename="invoice.pdf")
		root.attach(bin_att)

		# 4. Embedded message/rfc822
		inner = MIMEText("Original Frappe Framework forwarded text\r\nSent via ERPNext (https://erpnext.com?source=via_email_footer)", "plain", "utf-8")
		inner["Subject"] = "Forwarded Frappe Note"
		embedded = MIMEMessage(inner)
		embedded.add_header("Content-Disposition", "attachment", filename="forwarded.eml")
		root.attach(embedded)

		# 5. multipart/signed subtree (must remain completely untouched!)
		signed = MIMEMultipart("signed", protocol="application/pgp-signature")
		signed_body = MIMEText("Signed Frappe Framework contract body.", "plain", "utf-8")
		signed_sig = MIMEApplication(b"-----BEGIN PGP SIGNATURE-----\nABC\n-----END PGP SIGNATURE-----", _subtype="pgp-signature")
		signed.attach(signed_body)
		signed.attach(signed_sig)
		root.attach(signed)

		return root, {
			"inline_img": png_bytes,
			"txt_att": txt_bytes,
			"html_att": html_att_bytes,
			"bin_att": bin_bytes,
			"signed_body": b"Signed Frappe Framework contract body.",
		}

	def test_attachments_inline_embedded_and_signed_preserved_byte_for_byte(self):
		msg, _ = self._build_full_test_message()
		raw_before = msg.as_string()
		parsed_before = email.message_from_string(raw_before)
		expected_before = {}
		for p in parsed_before.walk():
			fn = p.get_filename()
			if fn in ("customer-inline.png", "ledger-erpnext.txt", "contract.html", "invoice.pdf"):
				expected_before[fn] = p.get_payload(decode=True)
			elif fn == "forwarded.eml":
				expected_before["forwarded.eml"] = p.get_payload()[0].get_payload(decode=True)
			elif p.get_content_type() == "multipart/signed":
				expected_before["signed_body"] = p.get_payload()[0].get_payload(decode=True)

		fake_settings = types.SimpleNamespace(
			enabled=1,
			text_replacement_enabled=1,
			brand_name="Nova Retail",
			product_name="Nova Cloud",
			global_text_replacements=[],
		)
		if hasattr(frappe.local, "_white_label_rules"):
			delattr(frappe.local, "_white_label_rules")

		with mock.patch.object(frappe, "get_cached_doc", return_value=fake_settings):
			out_raw = _transform_mime_message(
				raw_before,
				strip_footer=True,
				replace_enabled=True,
				email_logo="https://nova.localhost/files/nova-email.png",
			)
		if hasattr(frappe.local, "_white_label_rules"):
			delattr(frappe.local, "_white_label_rules")

		parsed = email.message_from_string(out_raw)
		found = {}
		body_html = ""
		body_plain = ""
		for p in parsed.walk():
			fn = p.get_filename()
			if fn in ("customer-inline.png", "ledger-erpnext.txt", "contract.html", "invoice.pdf"):
				found[fn] = p.get_payload(decode=True)
			elif fn == "forwarded.eml":
				found["forwarded.eml"] = p.get_payload()[0].get_payload(decode=True)
				inner_text = found["forwarded.eml"].decode("utf-8")
				self.assertIn("Original Frappe Framework forwarded text", inner_text)
				self.assertIn("via_email_footer", inner_text)
			elif p.get_content_type() == "multipart/signed":
				found["signed_body"] = p.get_payload()[0].get_payload(decode=True)
			elif p.get_content_type() == "text/html" and not fn:
				body_html = p.get_payload(decode=True).decode("utf-8")
			elif p.get_content_type() == "text/plain" and not fn and "Signed Frappe" not in (p.get_payload(decode=True) or b"").decode("utf-8", "ignore") and "Original Frappe" not in (p.get_payload(decode=True) or b"").decode("utf-8", "ignore"):
				body_plain = p.get_payload(decode=True).decode("utf-8")

		self.assertEqual(len(expected_before), 6)
		for k, want in expected_before.items():
			self.assertEqual(found.get(k), want, f"Byte-for-byte mismatch for protected part: {k}")

		# Confirm body transformations STILL ran properly
		self.assertIn("https://nova.localhost/files/nova-email.png", body_html)
		self.assertNotIn("erpnext-logo.svg", body_html)
		self.assertIn("Welcome to Nova Cloud", body_html)
		self.assertNotIn("via_email_footer", body_html)
		self.assertNotIn("via_email_footer", body_plain)
		self.assertIn("(ref #42).", body_plain)
		self.assertNotIn("\n(\r\n", body_plain)


class TestReversibleSettingsAndMigration(unittest.TestCase):
	def test_navbar_logo_full_lifecycle_and_manual_override(self):
		db = _FakeDB({("Navbar Settings", "app_logo"): "/assets/orig/logo.svg"})
		with mock.patch.object(frappe, "db", db):
			# 1. First enable records original & writes managed value
			r1 = _sync_reversible_single("Navbar Settings", "app_logo", "/files/wl-a.png", _KEY_PREV_NAV, _KEY_MANAGED_NAV)
			self.assertEqual(r1, "applied")
			self.assertEqual(db.singles[("Navbar Settings", "app_logo")], "/files/wl-a.png")
			self.assertEqual(db.defaults[_KEY_PREV_NAV], "/assets/orig/logo.svg")
			# 2. Repeated save unchanged
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", "/files/wl-a.png", _KEY_PREV_NAV, _KEY_MANAGED_NAV), "unchanged")
			# 3. Brand change updates managed value while preserving original
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", "/files/wl-b.png", _KEY_PREV_NAV, _KEY_MANAGED_NAV), "applied")
			self.assertEqual(db.defaults[_KEY_PREV_NAV], "/assets/orig/logo.svg")
			# 4. Disable restores original
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", None, _KEY_PREV_NAV, _KEY_MANAGED_NAV, restore=True), "restored")
			self.assertEqual(db.singles[("Navbar Settings", "app_logo")], "/assets/orig/logo.svg")
			# 5. Re-enable reapplies
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", "/files/wl-b.png", _KEY_PREV_NAV, _KEY_MANAGED_NAV), "applied")
			# 6. Admin manually overrides -> neither save nor disable overwrites it!
			db.singles[("Navbar Settings", "app_logo")] = "/files/admin-custom.png"
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", "/files/wl-c.png", _KEY_PREV_NAV, _KEY_MANAGED_NAV), "skipped_admin_override")
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", None, _KEY_PREV_NAV, _KEY_MANAGED_NAV, restore=True), "preserved")
			self.assertEqual(db.singles[("Navbar Settings", "app_logo")], "/files/admin-custom.png")

	def test_legacy_unrecorded_value_restores_conservatively(self):
		db = _FakeDB(
			singles={("Navbar Settings", "app_logo"): "/files/legacy-wl.png"},
			defaults={_KEY_PREV_NAV: _UNRECORDED, _KEY_MANAGED_NAV: "/files/legacy-wl.png"},
		)
		with mock.patch.object(frappe, "db", db):
			self.assertEqual(_sync_reversible_single("Navbar Settings", "app_logo", None, _KEY_PREV_NAV, _KEY_MANAGED_NAV, restore=True), "preserved")
			self.assertEqual(db.singles[("Navbar Settings", "app_logo")], "/files/legacy-wl.png")

	def test_otp_restore_and_before_uninstall(self):
		db = _FakeDB(singles={
			("Navbar Settings", "app_logo"): "/assets/orig/nav.png",
			("System Settings", "otp_issuer_name"): "Frappe Framework",
		})
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		inst.enabled = 1
		inst.sync_otp_issuer = 1
		inst.brand_name = "Nova"
		inst.product_name = "Nova Cloud"
		inst.navbar_logo = "/files/nova-nav.png"
		inst.global_logo = "/files/nova-logo.png"
		inst.hide_promotional_integrations = 1

		with mock.patch.object(frappe, "db", db), mock.patch.object(frappe, "get_doc", return_value=inst):
			inst._sync_navbar_app_logo()
			inst._sync_otp_issuer()
			self.assertEqual(db.singles[("Navbar Settings", "app_logo")], "/files/nova-nav.png")
			self.assertEqual(db.singles[("System Settings", "otp_issuer_name")], "Nova Cloud")
			wl_install.before_uninstall()
			self.assertEqual(db.singles[("Navbar Settings", "app_logo")], "/assets/orig/nav.png")
			self.assertEqual(db.singles[("System Settings", "otp_issuer_name")], "Frappe Framework")

	def test_hide_promotional_integrations_migration_respects_explicit_opt_out(self):
		# Case A: legacy migrated 0 with NO opt-out marker -> upgraded to 1
		db_legacy = _FakeDB(singles={("White Label Settings", "hide_promotional_integrations"): 0})
		with mock.patch.object(frappe, "db", db_legacy):
			wl_install._migrate_new_defaults()
		self.assertEqual(db_legacy.singles[("White Label Settings", "hide_promotional_integrations")], 1)

		# Case B: admin explicitly saved 0 (wl:promo_explicit_opt_out=1) -> stays 0!
		db_optout = _FakeDB(
			singles={("White Label Settings", "hide_promotional_integrations"): 0},
			defaults={_KEY_PROMO_OPT_OUT: "1"},
		)
		with mock.patch.object(frappe, "db", db_optout):
			wl_install._migrate_new_defaults()
		self.assertEqual(db_optout.singles[("White Label Settings", "hide_promotional_integrations")], 0)


class TestSetupLoopAndWikiBranding(unittest.TestCase):
	def test_bootinfo_never_spoofs_setup_complete_and_respects_onboarding_toggle(self):
		from white_label import boot

		for setup_complete in (0, 1):
			for hide_setup in (False, True):
				for hide_tours in (False, True):
					bi = types.SimpleNamespace(
						setup_complete=setup_complete,
						onboarding_tours=[{"name": "Welcome Tour"}],
					)
					payload = {
						"enabled": True,
						"brand_name": "Nova Cloud",
						"visibility": {
							"hide_setup_wizard": hide_setup,
							"hide_onboarding_tours": hide_tours,
						},
					}
					with mock.patch.object(boot, "_get_bootinfo_payload", return_value=payload):
						boot.extend_bootinfo(bi)
					self.assertEqual(
						bi.setup_complete,
						setup_complete,
						f"boot.extend_bootinfo must never falsify setup_complete (in={setup_complete}, hide_setup={hide_setup})",
					)
					if hide_tours:
						self.assertEqual(bi.onboarding_tours, [])
					else:
						self.assertEqual(len(bi.onboarding_tours), 1)

	def test_bootinfo_disabled_preserves_tours_and_setup_state(self):
		from white_label import boot

		bi = types.SimpleNamespace(setup_complete=0, onboarding_tours=[{"name": "Tour"}])
		with mock.patch.object(boot, "_get_bootinfo_payload", return_value={"enabled": False}):
			boot.extend_bootinfo(bi)
		self.assertEqual(bi.setup_complete, 0)
		self.assertEqual(len(bi.onboarding_tours), 1)

	def test_wiki_welcome_rebrand_updates_untouched_demo_only(self):
		rows = [
			{"name": "demo1", "content": "# Welcome to Frappe Wiki!"},
			{"name": "edited", "content": "# Welcome to Frappe Wiki!\n\nOur custom company docs."},
		]
		set_calls = []
		fake_settings = types.SimpleNamespace(enabled=1, brand_name="Beta Corp", product_name="Beta Portal")
		fake_db = types.SimpleNamespace(
			exists=lambda dt, name=None: dt == "DocType" and name == "Wiki Document",
			set_value=lambda dt, name, vals, **kw: set_calls.append((dt, name, vals)),
		)
		with mock.patch.object(frappe, "db", fake_db), \
			mock.patch.object(frappe, "get_cached_doc", return_value=fake_settings), \
			mock.patch.object(frappe, "get_all", return_value=rows):
			count = wl_install._rebrand_default_wiki_welcome()
		self.assertEqual(count, 1)
		self.assertEqual(len(set_calls), 1)
		self.assertEqual(set_calls[0][1], "demo1")
		self.assertEqual(set_calls[0][2]["title"], "Welcome to Beta Portal")

	def test_wiki_welcome_rebrand_runs_on_late_branding_save(self):
		inst = WhiteLabelSettings.__new__(WhiteLabelSettings)
		with mock.patch.object(wl_install, "_rebrand_default_wiki_welcome", return_value=1) as rebrand_mock:
			inst._sync_wiki_welcome_demo()
			rebrand_mock.assert_called_once()

	def test_wiki_favicon_middleware_preserves_doc_content_and_respects_disable(self):
		from white_label import middleware

		html_in = (
			'<html><head>'
			'<title>My Custom Guide | Frappe Wiki</title>'
			'<link rel="icon" href="/assets/wiki/images/frappe-wiki-favicon.png">'
			'</head><body><h1>Customer Guide</h1><p>Welcome to Frappe Wiki note.</p></body></html>'
		)

		class _Resp:
			def __init__(self, body):
				self._b = body
				self.headers = {"Content-Type": "text/html; charset=utf-8"}

			def get_data(self, as_text=False):
				return self._b if as_text else self._b.encode("utf-8")

			def set_data(self, d):
				self._b = d

		cfg = {
			"enabled": True,
			"product_name": "Beta Portal",
			"assets": {"favicon": "/files/beta-square-icon.png"},
			"disabled_spa_apps": [],
		}
		r1 = _Resp(html_in)
		middleware._rewrite_wiki_page_favicon(r1, cfg)
		self.assertIn('href="/files/beta-square-icon.png"', r1._b)
		self.assertIn("<title>My Custom Guide | Beta Portal</title>", r1._b)
		# Customer body text MUST remain untouched!
		self.assertIn("<p>Welcome to Frappe Wiki note.</p>", r1._b)


if __name__ == "__main__":
	unittest.main()
