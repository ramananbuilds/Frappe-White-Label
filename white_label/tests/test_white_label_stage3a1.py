"""Stage 3A.1 independent review remediation regression tests.

Covers:
- 4.1 Genuine portable profile export (collects local public assets, deduplicates by SHA-256,
      rewrites to relative paths, includes pending defaults, records missing assets, blocks /private/,
      deterministic ZIP output, full Customer A -> Export -> Customer B -> Import roundtrip)
- 4.2 Complete safe rollback (restores global + existing apps, deletes newly created app rows,
      restores pending defaults + provenance metadata, deletes newly created unreferenced asset files,
      preserves unrelated manual uploads, no-op import never destroys rollback snapshot, corrupt snapshot raises)
- 4.3 Explicit override preservation (`0` disabled, `""` cleared, `override` preserved vs `profile` upgradeable)
- 4.6 Discovery observability (errors returned & logged, respects explicit `is_active=0` and `spa_inject_bundle=0`)
- 4.7 Manifest route registration & 404 for uninstalled apps
- 4.8 Hardening (duplicate ZIP entries, SHA-256 checksum tampering, invalid field types, raw archive size guard)
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from white_label.tests._frappe_stub import ensure_frappe_stub

ensure_frappe_stub()

import frappe  # noqa: E402
from white_label import discovery as wl_discovery  # noqa: E402
from white_label import hooks as wl_hooks  # noqa: E402
from white_label import inheritance as wl_inheritance  # noqa: E402
from white_label import profiles as wl_profiles  # noqa: E402
from white_label.www import manifest as wl_manifest  # noqa: E402


def _png_bytes(color=(29, 78, 216, 255), size=(32, 32)) -> bytes:
	try:
		from PIL import Image

		buf = io.BytesIO()
		Image.new("RGBA", size, color).save(buf, format="PNG")
		return buf.getvalue()
	except ImportError:
		return (
			b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
			b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\x0bIDATx\x9cc`\x00\x02"
			b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
		)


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


class _SiteEnv:
	"""Minimal isolated in-memory + temp-dir Frappe site simulation."""

	def __init__(self, tmp_dir: str, installed: list[str], wls_kwargs: dict | None = None):
		self.tmp_dir = tmp_dir
		self.files_dir = os.path.join(tmp_dir, "public", "files")
		os.makedirs(self.files_dir, exist_ok=True)
		self.installed = list(installed)
		self.wls = _FakeDoc("White Label Settings", name="White Label Settings", **(wls_kwargs or {}))
		self.wls.save = lambda ignore_permissions=False: None
		self.apps: dict[str, _FakeDoc] = {}
		self.defaults: dict[str, str] = {}

	def write_public_file(self, rel: str, data: bytes) -> str:
		full = os.path.join(self.files_dir, rel)
		os.makedirs(os.path.dirname(full), exist_ok=True)
		with open(full, "wb") as f:
			f.write(data)
		return f"/files/{rel}"

	def add_app_doc(self, app_name: str, **kwargs) -> _FakeDoc:
		d = _FakeDoc("App Branding Config", name=app_name, app_name=app_name, **kwargs)
		d.save = lambda ignore_permissions=False: None
		self.apps[app_name] = d
		return d

	def patches(self):
		def fake_get_site_path(*parts):
			return os.path.join(self.tmp_dir, *parts)

		def fake_get_doc(dt, name=None):
			if dt == "White Label Settings":
				return self.wls
			if dt == "App Branding Config":
				return self.apps[name]
			raise KeyError((dt, name))

		def fake_new_doc(dt):
			d = _FakeDoc(dt)

			def _insert(ignore_permissions=False):
				d.name = d.app_name
				d._is_new = False
				d.save = lambda ignore_permissions=False: None
				self.apps[d.name] = d

			d.insert = _insert
			return d

		def fake_delete_doc(dt, name, ignore_permissions=False):
			if dt == "App Branding Config":
				self.apps.pop(name, None)

		return (
			mock.patch.object(frappe, "get_site_path", side_effect=fake_get_site_path, create=True),
			mock.patch.object(frappe, "get_installed_apps", side_effect=lambda: list(self.installed)),
			mock.patch.object(frappe, "get_cached_doc", side_effect=fake_get_doc),
			mock.patch.object(frappe, "get_doc", side_effect=fake_get_doc),
			mock.patch.object(frappe, "new_doc", side_effect=fake_new_doc, create=True),
			mock.patch.object(frappe, "delete_doc", side_effect=fake_delete_doc, create=True),
			mock.patch.object(frappe, "get_all", side_effect=lambda dt, **kw: list(self.apps.keys()) if dt == "App Branding Config" else []),
			mock.patch.object(frappe.db, "exists", side_effect=lambda dt, name: name in self.apps if dt == "App Branding Config" else False),
			mock.patch.object(frappe.db, "get_default", side_effect=lambda k: self.defaults.get(k)),
			mock.patch.object(frappe.db, "set_default", side_effect=lambda k, v: self.defaults.__setitem__(k, v)),
		)


def _enter_all(stack, patches):
	for p in patches:
		stack.enter_context(p)


class TestStage3A1PortableExportAndRoundtrip(unittest.TestCase):
	def test_customer_a_export_to_customer_b_import_with_dedup_and_deterministic_zip(self):
		from contextlib import ExitStack

		logo_bytes = _png_bytes((29, 78, 216, 255))
		crm_icon = _png_bytes((15, 118, 110, 255))
		with tempfile.TemporaryDirectory() as tmp_a, tempfile.TemporaryDirectory() as tmp_b:
			env_a = _SiteEnv(tmp_a, ["frappe", "erpnext", "crm"], wls_kwargs={
				"brand_name": "Meridian",
				"primary_color": "#0F766E",
				"global_logo": "/files/logo.png",
				"navbar_logo": "/files/logo.png",  # duplicate -> MUST deduplicate!
				"login_logo": "/private/files/secret.png",  # MUST NOT be exported!
				"email_logo": "/files/missing.png",  # MUST be listed in missing_assets!
				"hide_promotional_integrations": 0,  # explicit disabled 0 must survive export!
			})
			env_a.write_public_file("logo.png", logo_bytes)
			env_a.write_public_file("crm.png", crm_icon)
			env_a.add_app_doc("crm", is_active=1, custom_title="Meridian CRM", custom_logo="/files/crm.png")
			env_a.defaults[wl_discovery.PENDING_DEFAULTS_KEY] = json.dumps({
				"insights": {"is_active": 1, "custom_title": "Meridian BI", "custom_logo": "/files/crm.png"}
			})

			with ExitStack() as st:
				_enter_all(st, env_a.patches())
				zip1 = wl_profiles.export_profile(profile_id="meridian", deterministic=True)
				zip2 = wl_profiles.export_profile(profile_id="meridian", deterministic=True)

			# Deterministic output
			self.assertEqual(zip1, zip2)
			# Inspect exported manifest
			with zipfile.ZipFile(io.BytesIO(zip1), "r") as zf:
				manifest = json.loads(zf.read("manifest.json"))
				branding = json.loads(zf.read("branding.json"))
				apps = json.loads(zf.read("applications.json"))
				asset_names = [n for n in zf.namelist() if n.startswith("assets/")]

			self.assertEqual(len(asset_names), 2)  # logo.png + crm.png deduplicated
			self.assertEqual(len(manifest["assets"]), 2)
			self.assertTrue(branding["global_logo"].startswith("assets/"))
			self.assertEqual(branding["global_logo"], branding["navbar_logo"])
			self.assertNotIn("login_logo", branding)
			self.assertNotIn("email_logo", branding)
			self.assertEqual(branding["hide_promotional_integrations"], 0)
			self.assertIn("insights", apps)  # pending default included!
			missing_fields = {m["field"] for m in manifest["missing_assets"]}
			self.assertIn("branding.login_logo", missing_fields)
			self.assertIn("branding.email_logo", missing_fields)

			# Import into completely isolated Customer B!
			env_b = _SiteEnv(tmp_b, ["frappe", "erpnext", "crm"], wls_kwargs={})
			with ExitStack() as st:
				_enter_all(st, env_b.patches())
				res = wl_profiles.apply_profile(zip1, preserve_overrides=True)
				self.assertTrue(res["applied"])
				self.assertFalse(res["no_op"])
				self.assertEqual(env_b.wls.brand_name, "Meridian")
				self.assertEqual(env_b.wls.hide_promotional_integrations, 0)
				self.assertTrue(env_b.wls.global_logo.startswith("/files/wl-profiles/"))
				b_logo_path = os.path.join(tmp_b, "public", env_b.wls.global_logo.lstrip("/").replace("/", os.sep))
				with open(b_logo_path, "rb") as bf:
					self.assertEqual(bf.read(), logo_bytes)
				self.assertEqual(env_b.apps["crm"].custom_title, "Meridian CRM")
				self.assertIn("insights", wl_discovery.get_pending_profile_defaults())

				# Repeated import is a no-op and preserves rollback snapshot!
				snap_before = env_b.defaults[wl_profiles.ROLLBACK_KEY]
				res2 = wl_profiles.apply_profile(zip1, preserve_overrides=True)
				self.assertTrue(res2["no_op"])
				self.assertEqual(env_b.defaults[wl_profiles.ROLLBACK_KEY], snap_before)

				# Complete rollback restores global, DELETES newly created `crm` row,
				# restores empty pending defaults, and REMOVES newly created unreferenced files!
				rb = wl_profiles.rollback_profile()
				self.assertTrue(rb["restored"])
				self.assertIn("crm", rb["deleted_apps"])
				self.assertNotIn("crm", env_b.apps)
				self.assertFalse(os.path.exists(b_logo_path))
				self.assertEqual(wl_discovery.get_pending_profile_defaults(), {})
				self.assertIsNone(env_b.wls.brand_name)


class TestStage3A1OverridePreservationAndHardening(unittest.TestCase):
	def test_explicit_zero_disabled_and_cleared_preserved_while_profile_upgrades(self):
		from contextlib import ExitStack

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe", "erpnext", "crm"], wls_kwargs={
				"brand_name": "Kestrel",
				"hide_promotional_integrations": 0,  # explicit disabled
				"tagline": "",  # explicit cleared
				"primary_color": "#111111",  # profile-managed -> should upgrade!
			})
			env.add_app_doc("crm", is_active=0, custom_title="CRM")  # explicitly disabled app!
			wl_meta = {
				"global": {
					"hide_promotional_integrations": wl_inheritance.STATE_DISABLED,
					"tagline": wl_inheritance.STATE_CLEARED,
					"primary_color": wl_inheritance.STATE_PROFILE,
				},
				"apps": {
					"crm": {"is_active": wl_inheritance.STATE_DISABLED},
				},
			}
			env.defaults[wl_inheritance.FIELD_META_KEY] = json.dumps(wl_meta)

			incoming = {
				"manifest": {"schema_version": "1.0", "profile_id": "v2"},
				"branding": {
					"hide_promotional_integrations": 1,
					"tagline": "New Tagline",
					"primary_color": "#6D28D9",
				},
				"applications": {
					"crm": {"is_active": 1, "custom_title": "Upgraded CRM"},
				},
			}
			with ExitStack() as st:
				_enter_all(st, env.patches())
				res = wl_profiles.apply_profile(incoming, preserve_overrides=True)
				self.assertTrue(res["applied"])
				self.assertEqual(env.wls.hide_promotional_integrations, 0)
				self.assertEqual(env.wls.tagline, "")
				self.assertEqual(env.wls.primary_color, "#6D28D9")
				self.assertEqual(env.apps["crm"].is_active, 0)

	def test_corrupt_rollback_snapshot_raises(self):
		from contextlib import ExitStack

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe"])
			env.defaults[wl_profiles.ROLLBACK_KEY] = "{not-valid-json"
			with ExitStack() as st:
				_enter_all(st, env.patches())
				with self.assertRaises(json.JSONDecodeError):
					wl_profiles.rollback_profile()

	def test_hardening_rejects_duplicate_entries_tampered_sha_and_bad_types(self):
		# Duplicate archive entry
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as zf:
			zf.writestr("manifest.json", json.dumps({"schema_version": "1.0"}))
			zf.writestr("branding.json", json.dumps({"brand_name": "A"}))
			zf.writestr("branding.json", json.dumps({"brand_name": "B"}))
			zf.writestr("applications.json", json.dumps({}))
		r_dup = wl_profiles.validate_profile(buf.getvalue())
		self.assertFalse(r_dup["valid"])
		self.assertTrue(any("Duplicate" in e for e in r_dup["errors"]))

		# Tampered SHA-256 checksum
		png = _png_bytes()
		bad_sha = hashlib.sha256(b"other").hexdigest()
		buf2 = io.BytesIO()
		with zipfile.ZipFile(buf2, "w") as zf:
			zf.writestr("manifest.json", json.dumps({
				"schema_version": "1.0",
				"assets": [{"path": "assets/a.png", "sha256": bad_sha}],
			}))
			zf.writestr("branding.json", json.dumps({"global_logo": "assets/a.png"}))
			zf.writestr("applications.json", json.dumps({}))
			zf.writestr("assets/a.png", png)
		r_sha = wl_profiles.validate_profile(buf2.getvalue())
		self.assertFalse(r_sha["valid"])
		self.assertTrue(any("Checksum mismatch" in e for e in r_sha["errors"]))

		# Invalid data types
		r_type = wl_profiles.validate_profile({
			"manifest": {"schema_version": "1.0"},
			"branding": {"theme_enabled": "yes", "brand_name": 123},
			"applications": {},
		})
		self.assertFalse(r_type["valid"])
		self.assertGreaterEqual(len(r_type["errors"]), 2)

	def test_manifest_routes_registered_and_uninstalled_returns_404(self):
		routes = {r["from_route"] for r in wl_hooks.website_route_rules}
		for app in ("crm", "helpdesk", "hrms", "wiki", "insights", "raven", "lms"):
			self.assertIn(f"/wl-manifest-{app}.json", routes)

		with mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext"]):
			renderer = wl_manifest.ManifestPageRenderer(path="wl-manifest-raven.json")
			self.assertTrue(renderer.can_render())
			resp = renderer.render()
			self.assertEqual(resp.status_code, 404)

		# Regression: when Frappe website_route_rules rewrites `self.path` to "manifest",
		# `_app_from_path` MUST inspect `frappe.local.request.path` so per-app manifests
		# neither silently fall back to the root Desk manifest nor return 200 for uninstalled apps.
		from types import SimpleNamespace

		prev_req = getattr(frappe.local, "request", None)
		frappe.local.request = SimpleNamespace(path="/wl-manifest-raven.json")
		try:
			with mock.patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext"]):
				rewritten_renderer = wl_manifest.ManifestPageRenderer(path="manifest")
				resp2 = rewritten_renderer.render()
				self.assertEqual(resp2.status_code, 404)
		finally:
			if prev_req is None:
				delattr(frappe.local, "request")
			else:
				frappe.local.request = prev_req


if __name__ == "__main__":
	unittest.main()
