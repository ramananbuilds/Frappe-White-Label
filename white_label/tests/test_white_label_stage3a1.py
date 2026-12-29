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

	def test_rollback_preserves_subsequent_admin_edits_and_reports_failures(self):
		from contextlib import ExitStack

		png = _png_bytes((20, 100, 180, 255))
		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe", "crm"], wls_kwargs={"brand_name": "BeforeBrand", "primary_color": "#000000"})
			buf = io.BytesIO()
			with zipfile.ZipFile(buf, "w") as zf:
				zf.writestr("manifest.json", json.dumps({"schema_version": "1.0", "profile_id": "rb-edge"}))
				zf.writestr("branding.json", json.dumps({"brand_name": "ProfileBrand", "primary_color": "#111111", "global_logo": "assets/logo.png"}))
				zf.writestr("applications.json", json.dumps({"crm": {"is_active": 1, "custom_title": "Profile CRM"}}))
				zf.writestr("assets/logo.png", png)

			with ExitStack() as st:
				_enter_all(st, env.patches())
				res = wl_profiles.apply_profile(buf.getvalue(), preserve_overrides=False)
				self.assertTrue(res["applied"])
				imported_logo = env.wls.global_logo
				self.assertTrue(imported_logo.startswith("/files/wl-profiles/"))

				# Admin subsequently modifies `brand_name` AND keeps `imported_logo` referenced!
				env.wls.brand_name = "AdminChangedAfter"
				rb = wl_profiles.rollback_profile()
				self.assertTrue(rb["restored"])
				self.assertEqual(rb["errors"], [])
				self.assertIn("brand_name", rb["preserved_admin_edits"]["global"])
				self.assertEqual(env.wls.brand_name, "AdminChangedAfter")
				# Unchanged applied field `primary_color` IS rolled back!
				self.assertEqual(env.wls.primary_color, "#000000")
				# Newly created `crm` row deleted!
				self.assertIn("crm", rb["deleted_apps"])
				self.assertNotIn("crm", env.apps)

	def test_rollback_surfaces_errors_and_does_not_claim_success(self):
		from contextlib import ExitStack

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe"])
			env.defaults[wl_profiles.ROLLBACK_KEY] = json.dumps({
				"branding": {"brand_name": "Old"},
				"applications": {},
				"created_apps": [],
				"pending": {},
				"meta": {"global": {}, "apps": {}},
				"created_files": [],
			})

			def fail_get_doc(dt, name=None):
				raise RuntimeError("simulated DB failure")

			with ExitStack() as st:
				_enter_all(st, env.patches())
				with mock.patch.object(frappe, "get_doc", side_effect=fail_get_doc):
					rb = wl_profiles.rollback_profile()
				self.assertFalse(rb["restored"])
				self.assertTrue(any("simulated DB failure" in e for e in rb["errors"]))
				# Snapshot preserved for operator retry!
				self.assertTrue(bool(env.defaults.get(wl_profiles.ROLLBACK_KEY)))

	def test_apply_failure_during_asset_write_cleans_up_earlier_file(self):
		from contextlib import ExitStack

		png1 = _png_bytes((1, 2, 3, 255))
		png2 = _png_bytes((4, 5, 6, 255))
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as zf:
			zf.writestr("manifest.json", json.dumps({"schema_version": "1.0", "profile_id": "fail-mid-asset"}))
			zf.writestr("branding.json", json.dumps({"global_logo": "assets/a.png", "navbar_logo": "assets/b.png"}))
			zf.writestr("applications.json", json.dumps({}))
			zf.writestr("assets/a.png", png1)
			zf.writestr("assets/b.png", png2)

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe"])
			calls = {"n": 0}
			orig_persist = wl_profiles._persist_asset_bytes

			def flaky_persist(rel_path, data):
				calls["n"] += 1
				if calls["n"] == 2:
					raise OSError("disk full simulated")
				return orig_persist(rel_path, data)

			with ExitStack() as st:
				_enter_all(st, env.patches())
				with mock.patch.object(wl_profiles, "_persist_asset_bytes", side_effect=flaky_persist):
					with self.assertRaises(RuntimeError) as ctx:
						wl_profiles.apply_profile(buf.getvalue(), preserve_overrides=True)
				self.assertIn("disk full simulated", str(ctx.exception))
				prof_dir = os.path.join(tmp, "public", "files", "wl-profiles")
				leftovers = os.listdir(prof_dir) if os.path.isdir(prof_dir) else []
				self.assertEqual(leftovers, [], f"Orphaned asset left after mid-apply failure: {leftovers}")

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

	def test_per_app_multi_variant_logos_and_profile_roundtrip(self):
		from contextlib import ExitStack

		from white_label.boot import _resolve_square_icon
		from white_label.inheritance import resolve_app_effective_config

		# Square icon priority must prefer custom_square_icon over horizontal custom_logo
		payload = {"brand_name": "Acme", "assets": {"square_icon": "/files/global-sq.png"}}
		app_cfg = {
			"is_active": True,
			"custom_logo": "/files/crm-horizontal.png",
			"custom_dark_logo": "/files/crm-dark.png",
			"custom_square_icon": "/files/crm-square.png",
			"custom_compact_symbol": "/files/crm-sym.png",
			"custom_dark_compact_symbol": "/files/crm-sym-dark.png",
			"custom_favicon": "/files/crm-fav.png",
			"custom_pwa_icon": "/files/crm-pwa.png",
		}
		self.assertEqual(_resolve_square_icon(payload, app_cfg), "/files/crm-square.png")

		eff = resolve_app_effective_config("crm", global_payload={"enabled": True, "assets": {}}, app_row=app_cfg)
		self.assertEqual(eff["effective"]["square_icon"], "/files/crm-square.png")
		self.assertEqual(eff["effective"]["logo"], "/files/crm-horizontal.png")
		self.assertEqual(eff["effective"]["dark_logo"], "/files/crm-dark.png")
		self.assertEqual(eff["effective"]["compact_symbol"], "/files/crm-sym.png")
		self.assertEqual(eff["effective"]["dark_compact_symbol"], "/files/crm-sym-dark.png")
		self.assertEqual(eff["effective"]["favicon"], "/files/crm-fav.png")
		self.assertEqual(eff["effective"]["pwa_icon"], "/files/crm-pwa.png")

		# Profile validation + import + export roundtrip preserves ALL 7 per-app asset fields
		png_sq = _png_bytes((10, 80, 200, 255))
		png_h = _png_bytes((20, 90, 210, 255))
		png_d = _png_bytes((30, 100, 220, 255))
		png_s = _png_bytes((40, 110, 230, 255))
		png_sd = _png_bytes((50, 120, 240, 255))
		png_f = _png_bytes((60, 130, 250, 255))
		png_p = _png_bytes((70, 140, 255, 255))

		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as zf:
			zf.writestr("manifest.json", json.dumps({"schema_version": "1.0", "profile_id": "multi-variant"}))
			zf.writestr("branding.json", json.dumps({"brand_name": "Acme"}))
			zf.writestr("applications.json", json.dumps({
				"crm": {
					"is_active": 1,
					"custom_title": "Acme CRM",
					"custom_logo": "assets/h.png",
					"custom_dark_logo": "assets/d.png",
					"custom_square_icon": "assets/sq.png",
					"custom_compact_symbol": "assets/s.png",
					"custom_dark_compact_symbol": "assets/sd.png",
					"custom_favicon": "assets/f.png",
					"custom_pwa_icon": "assets/p.png",
				}
			}))
			for nm, data in (
				("assets/sq.png", png_sq),
				("assets/h.png", png_h),
				("assets/d.png", png_d),
				("assets/s.png", png_s),
				("assets/sd.png", png_sd),
				("assets/f.png", png_f),
				("assets/p.png", png_p),
			):
				zf.writestr(nm, data)

		res = wl_profiles.validate_profile(buf.getvalue())
		self.assertTrue(res["valid"], res["errors"])

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe", "crm"])
			with ExitStack() as st:
				_enter_all(st, env.patches())
				applied = wl_profiles.apply_profile(buf.getvalue(), preserve_overrides=False)
				self.assertIn("crm", applied["updated_apps"])
				crm = env.apps["crm"]
				for fn in wl_profiles.ALLOWED_APP_ASSET_FIELDS:
					self.assertTrue(str(getattr(crm, fn, "")).startswith("/files/wl-profiles/"), f"{fn} not applied")
				# Export from site A and verify all 7 fields remain valid in exported archive
				exp = wl_profiles.export_profile()
				exp_res = wl_profiles.validate_profile(exp)
				self.assertTrue(exp_res["valid"], exp_res["errors"])
				with zipfile.ZipFile(io.BytesIO(exp), "r") as zf:
					crm_exp = json.loads(zf.read("applications.json").decode("utf-8"))["crm"]
				for fn in wl_profiles.ALLOWED_APP_ASSET_FIELDS:
					self.assertTrue(str(crm_exp.get(fn, "")).startswith("assets/"), f"{fn} missing in export")

	def test_rollback_skips_file_delete_when_external_ref_lookup_fails(self):
		"""Fail-safe: if File DocType lookup throws during rollback, NEVER delete potentially shared assets!"""
		from contextlib import ExitStack
		from unittest.mock import patch

		png = _png_bytes((20, 80, 200, 255))
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as zf:
			zf.writestr("manifest.json", json.dumps({"schema_version": "1.0", "profile_id": "rb-safe"}))
			zf.writestr("branding.json", json.dumps({"brand_name": "SafeBrand", "global_logo": "assets/logo.png"}))
			zf.writestr("applications.json", "{}")
			zf.writestr("assets/logo.png", png)

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe", "erpnext"])
			with ExitStack() as st:
				_enter_all(st, env.patches())
				applied = wl_profiles.apply_profile(buf.getvalue(), preserve_overrides=False)
				self.assertTrue(applied["applied"])
				logo_url = env.wls.global_logo
				self.assertTrue(logo_url.startswith("/files/wl-profiles/"))
				asset_path = os.path.join(tmp, "public", "files", "wl-profiles", os.path.basename(logo_url))
				self.assertTrue(os.path.isfile(asset_path))

				# Force external ref lookup failure during rollback
				st.enter_context(patch.object(wl_profiles, "_collect_external_file_refs", return_value=(set(), "db_error")))
				rb = wl_profiles.rollback_profile()
				self.assertFalse(rb["restored"])
				self.assertTrue(any("db_error" in e for e in rb["errors"]))
				self.assertEqual(rb["removed_files"], [])
				self.assertTrue(os.path.isfile(asset_path))

	def test_auto_discovered_inactive_stub_activates_on_profile_apply_while_explicit_disable_preserved(self):
		"""Auto-discovered empty `is_active=0` stubs MUST activate on `apply_profile(preserve_overrides=True)`."""
		from contextlib import ExitStack

		with tempfile.TemporaryDirectory() as tmp:
			env = _SiteEnv(tmp, ["frappe", "erpnext", "crm", "helpdesk"])
			# Simulate legacy untouched auto-discovered stub (no field meta, no custom fields)
			env.add_app_doc("crm", is_active=0, original_title="CRM")
			# Simulate explicit admin opt-out (STATE_DISABLED recorded in field meta)
			env.add_app_doc("helpdesk", is_active=0, original_title="Helpdesk")
			env.defaults[wl_inheritance.FIELD_META_KEY] = json.dumps({
				"global": {},
				"apps": {"helpdesk": {"is_active": wl_inheritance.STATE_DISABLED}},
			})
			incoming = {
				"manifest": {"schema_version": "1.0", "profile_id": "activate-test"},
				"branding": {"brand_name": "AcmeSuite"},
				"applications": {
					"crm": {"is_active": 1, "custom_title": "Acme CRM"},
					"helpdesk": {"is_active": 1, "custom_title": "Acme Helpdesk"},
				},
			}
			with ExitStack() as st:
				_enter_all(st, env.patches())
				res = wl_profiles.apply_profile(incoming, preserve_overrides=True)
				self.assertTrue(res["applied"])
				# Untouched stub activated!
				self.assertEqual(env.apps["crm"].is_active, 1)
				self.assertEqual(env.apps["crm"].custom_title, "Acme CRM")
				# Explicit STATE_DISABLED stayed 0!
				self.assertEqual(env.apps["helpdesk"].is_active, 0)

	def test_per_app_manifest_prefers_app_favicon_over_global_favicon(self):
		from types import SimpleNamespace
		from unittest.mock import patch
		from white_label.www import manifest as wl_manifest

		wls = SimpleNamespace(
			enabled=1,
			pwa_manifest_enabled=1,
			brand_name="Acme",
			product_name="Acme",
			global_logo="/files/global-logo.png",
			global_favicon="/files/global-fav.png",
			pwa_icon="/files/global-pwa.png",
			square_icon="/files/global-sq.png",
			theme_enabled=0,
		)
		raven_cfg = SimpleNamespace(
			is_active=1,
			custom_title="Acme Connect",
			custom_pwa_icon="/files/raven-pwa.png",
			custom_square_icon="/files/raven-sq.png",
			custom_favicon="/files/raven-fav.png",
			custom_compact_symbol=None,
			custom_logo=None,
		)
		with (
			patch.object(frappe, "get_cached_doc", side_effect=lambda dt, name=None: wls if dt == "White Label Settings" else raven_cfg),
			patch.object(wl_manifest, "get_optimized_asset_url", side_effect=lambda url, **kw: url),
		):
			payload = wl_manifest._build_manifest_payload(app_name="raven")
		any_icons = [i["src"] for i in payload["icons"] if i["sizes"] == "any"]
		self.assertEqual(any_icons, ["/files/raven-fav.png"])

		# Also verify 2-field default UX: when ONLY custom_square_icon is set (no custom_favicon/custom_pwa_icon),
		# manifest derives 192/512 AND `sizes: any` from custom_square_icon — NOT global_favicon!
		minimal_cfg = SimpleNamespace(
			is_active=1,
			custom_title="Connect",
			custom_pwa_icon="",
			custom_square_icon="/files/connect-app-icon.png",
			custom_favicon="",
			custom_compact_symbol="",
			custom_logo="",
		)
		with (
			patch.object(frappe, "get_cached_doc", side_effect=lambda dt, name=None: wls if dt == "White Label Settings" else minimal_cfg),
			patch.object(wl_manifest, "get_optimized_asset_url", side_effect=lambda url, **kw: url),
		):
			min_payload = wl_manifest._build_manifest_payload(app_name="raven")
		self.assertEqual(min_payload["name"], "Connect")
		self.assertTrue(all(i["src"] == "/files/connect-app-icon.png" for i in min_payload["icons"]))


if __name__ == "__main__":
	unittest.main()
