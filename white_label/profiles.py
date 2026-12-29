"""Versioned, security-hardened branding profile import, export, preview, and rollback.

Format: self-contained ZIP archive (schema_version = "1.0") containing:
- manifest.json       (metadata, schema_version, asset checksums)
- branding.json       (allow-listed global White Label Settings fields)
- applications.json   (allow-listed per-app App Branding Config defaults)
- assets/<...>        (validated raster image assets: PNG, JPEG, WebP, GIF, ICO)

Strictly treats imported archives as untrusted input:
- Blocks path traversal, symlinks, executables, scripts, HTML, and unknown fields.
- Never exports or imports credentials, tokens, cookies, users, or business data.
- Supports `preserve_overrides=True`, rollback snapshots, and pending defaults for
  supported applications installed at a later date.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import posixpath
import re
import stat
import zipfile
from datetime import datetime, timezone

SCHEMA_VERSION = "1.0"
MAX_ARCHIVE_FILES = 100
MAX_SINGLE_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_TOTAL_UNCOMPRESSED_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_COMPRESSION_RATIO = 100
MAX_IMAGE_DIMENSION = 4096

ROLLBACK_KEY = "wl:profile_rollback_snapshot"

ALLOWED_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"})
FORBIDDEN_EXTS = frozenset({
	".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".sh",
	".py", ".js", ".mjs", ".cjs", ".ts", ".php", ".rb", ".pl", ".html", ".htm", ".xml", ".svg", ".svgz",
})

# Explicit allow-list for global White Label Settings fields.
# Note: `extra_app_include_js`, `extra_app_include_css`, `custom_css` intentionally excluded!
ALLOWED_GLOBAL_FIELDS = frozenset({
	"brand_name",
	"product_name",
	"company_name",
	"tagline",
	"browser_title_format",
	"support_email",
	"support_url",
	"docs_url",
	"website_url",
	"global_logo",
	"square_icon",
	"dark_logo",
	"login_logo",
	"navbar_logo",
	"global_favicon",
	"pwa_icon",
	"splash_image",
	"login_background",
	"email_logo",
	"print_logo",
	"hide_about_dialog",
	"hide_help_menu",
	"hide_setup_wizard",
	"hide_onboarding_tours",
	"hide_keyboard_shortcuts",
	"hide_powered_by",
	"hide_release_notes",
	"hide_promotional_integrations",
	"allow_telemetry_prompts",
	"hide_flow_utility",
	"theme_enabled",
	"primary_color",
	"secondary_color",
	"text_color",
	"link_color",
	"background_color",
	"surface_color",
	"border_color",
	"muted_color",
	"navbar_bg",
	"navbar_text_color",
	"sidebar_bg",
	"sidebar_text_color",
	"success_color",
	"warning_color",
	"danger_color",
	"info_color",
	"font_family",
	"heading_font_family",
	"monospace_font_family",
	"base_font_size",
	"heading_font_weight",
	"font_import_url",
	"border_radius",
	"card_shadow",
	"navbar_height",
	"sidebar_width",
	"extra_css_variables",
	"url_policy_enabled",
	"text_replacement_enabled",
	"scan_attributes",
	"scan_text_nodes",
	"scan_titles_and_meta",
	"email_branding_enabled",
	"pdf_branding_enabled",
	"sync_otp_issuer",
	"pwa_manifest_enabled",
})

ALLOWED_GLOBAL_ASSET_FIELDS = frozenset({
	"global_logo",
	"square_icon",
	"dark_logo",
	"login_logo",
	"navbar_logo",
	"global_favicon",
	"pwa_icon",
	"splash_image",
	"login_background",
	"email_logo",
	"print_logo",
})

ALLOWED_APP_FIELDS = frozenset({
	"is_active",
	"custom_title",
	"custom_publisher",
	"custom_description",
	"custom_logo",
	"custom_favicon",
	"custom_home_route",
	"hide_about",
	"hide_help",
	"hide_setup_wizard",
	"hide_onboarding_tours",
	"hide_module_in_apps_screen",
	"hide_in_navbar",
	"is_spa",
	"spa_route_prefix",
	"spa_inject_bundle",
	"spa_hide_about_selectors",
	"spa_hide_help_selectors",
	"spa_hide_onboarding_selectors",
	"spa_hide_extra_selectors",
	"spa_logo_replace_selectors",
})

ALLOWED_APP_ASSET_FIELDS = frozenset({"custom_logo", "custom_favicon"})

ALLOWED_URL_FIELDS = frozenset({
	"support_url",
	"docs_url",
	"website_url",
	"font_import_url",
	"custom_home_route",
})

_FORBIDDEN_KEY_RE = re.compile(
	r"(?:^|_)(?:password|passwd|secret|api_key|api_secret|token|cookie|session|private_key|ssh_key|credential|credentials|script|scripts)(?:$|_)|extra_app_include_js|custom_css",
	re.IGNORECASE,
)

_SAFE_APP_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")


def _detect_image_format(data: bytes) -> str | None:
	"""Verify image magic bytes directly (never trust file extensions alone)."""
	if not data or len(data) < 4:
		return None
	if data.startswith(b"\x89PNG\r\n\x1a\n"):
		return "png"
	if data.startswith(b"\xff\xd8\xff"):
		return "jpeg"
	if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
		return "webp"
	if data.startswith((b"GIF87a", b"GIF89a")):
		return "gif"
	if data.startswith(b"\x00\x00\x01\x00"):
		return "ico"
	return None


def _is_safe_archive_path(name: str) -> bool:
	if not name or "\x00" in name or "\\" in name:
		return False
	if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
		return False
	norm = posixpath.normpath(name)
	if norm in ("", ".", "..") or norm.startswith("../") or "/../" in norm:
		return False
	return True


def _is_safe_url(value: str, *, allow_external: bool = True) -> bool:
	if not value or not isinstance(value, str):
		return False
	s = value.strip()
	if not s or any(ch in s for ch in ("\r", "\n", "\x00")):
		return False
	low = s.lower()
	if low.startswith(("javascript:", "vbscript:", "data:", "/private/", "//")):
		return False
	if s.startswith("/"):
		return True
	if allow_external and low.startswith(("https://", "http://")):
		return True
	return False


def _validate_css_fragment(css: str) -> list[str]:
	errors = []
	low = css.lower()
	for bad in ("</style", "<script", "javascript:", "expression(", "@import"):
		if bad in low:
			errors.append(f"Disallowed CSS token detected: {bad}")
	return errors


def _validate_selectors(val: str, field_name: str) -> list[str]:
	errors = []
	for ln in str(val or "").splitlines():
		s = ln.strip()
		if not s:
			continue
		if ":has-text(" in s or ":contains(" in s:
			errors.append(f"Invalid Playwright pseudo-selector in {field_name}: {s!r}")
	return errors


def _check_forbidden_keys(obj, prefix: str = "") -> list[str]:
	errors: list[str] = []
	if isinstance(obj, dict):
		for k, v in obj.items():
			full = f"{prefix}.{k}" if prefix else str(k)
			if _FORBIDDEN_KEY_RE.search(str(k)):
				errors.append(f"Forbidden key in profile: {full}")
			errors.extend(_check_forbidden_keys(v, full))
	elif isinstance(obj, list):
		for i, item in enumerate(obj):
			errors.extend(_check_forbidden_keys(item, f"{prefix}[{i}]"))
	return errors


def _parse_archive(zip_bytes: bytes) -> tuple[dict | None, dict[str, bytes], list[str], list[str]]:
	"""Safely read and validate an untrusted profile ZIP archive."""
	errors: list[str] = []
	warnings: list[str] = []
	assets: dict[str, bytes] = {}
	docs: dict[str, dict] = {}

	try:
		zf = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
	except Exception as exc:
		return None, {}, [f"Invalid ZIP archive: {exc}"], []

	with zf:
		infos = zf.infolist()
		if len(infos) > MAX_ARCHIVE_FILES:
			return None, {}, [f"Archive exceeds maximum file count ({len(infos)} > {MAX_ARCHIVE_FILES})."], []

		total_size = 0
		for info in infos:
			name = info.filename
			if not _is_safe_archive_path(name):
				errors.append(f"Unsafe archive path rejected: {name!r}")
				continue
			if name.endswith("/"):
				continue
			# Reject symlinks inside ZIP (Unix external_attr upper 16 bits)
			mode = (info.external_attr >> 16) & 0xFFFF
			if mode and stat.S_ISLNK(mode):
				errors.append(f"Symlink entry rejected: {name!r}")
				continue
			if info.file_size > MAX_SINGLE_FILE_BYTES:
				errors.append(f"File too large: {name} ({info.file_size} bytes > {MAX_SINGLE_FILE_BYTES})")
				continue
			total_size += info.file_size
			if total_size > MAX_TOTAL_UNCOMPRESSED_BYTES:
				errors.append(f"Archive uncompressed size exceeds limit ({MAX_TOTAL_UNCOMPRESSED_BYTES} bytes).")
				break
			if info.compress_size > 0 and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO:
				errors.append(f"Suspicious compression ratio (zip bomb guard) on: {name}")
				continue

			norm = posixpath.normpath(name)
			_, ext = os.path.splitext(norm)
			ext = ext.lower()

			if norm in ("manifest.json", "branding.json", "applications.json"):
				try:
					raw = zf.read(info)
					parsed = json.loads(raw.decode("utf-8"))
					if not isinstance(parsed, dict):
						errors.append(f"{norm} must contain a JSON object.")
					else:
						docs[norm] = parsed
				except Exception as exc:
					errors.append(f"Failed to parse {norm}: {exc}")
			elif norm.startswith("assets/"):
				if ext in FORBIDDEN_EXTS:
					errors.append(f"Forbidden asset extension rejected: {norm}")
					continue
				if ext not in ALLOWED_IMAGE_EXTS:
					errors.append(f"Unsupported asset extension: {norm}")
					continue
				data = zf.read(info)
				fmt = _detect_image_format(data)
				if not fmt:
					errors.append(f"Invalid or spoofed image magic bytes in: {norm}")
					continue
				try:
					from PIL import Image

					with Image.open(io.BytesIO(data)) as im:
						w, h = im.size
						if w <= 0 or h <= 0 or w > MAX_IMAGE_DIMENSION or h > MAX_IMAGE_DIMENSION:
							errors.append(f"Image dimensions out of allowed range for {norm}: {w}x{h}")
							continue
				except ImportError:
					pass
				except Exception as exc:
					errors.append(f"Corrupt image file {norm}: {exc}")
					continue
				assets[norm] = data
			else:
				warnings.append(f"Ignoring non-profile file: {norm}")

	if errors:
		return None, assets, errors, warnings

	for req in ("manifest.json", "branding.json", "applications.json"):
		if req not in docs:
			errors.append(f"Missing required file: {req}")

	if errors:
		return None, assets, errors, warnings

	bundle = {
		"manifest": docs["manifest.json"],
		"branding": docs["branding.json"],
		"applications": docs["applications.json"],
	}
	return bundle, assets, errors, warnings


def validate_profile(source: bytes | dict) -> dict:
	"""Validate a branding profile (ZIP bytes or dict bundle) thoroughly."""
	warnings: list[str] = []
	errors: list[str] = []
	assets: dict[str, bytes] = {}

	if isinstance(source, (bytes, bytearray)):
		bundle, assets, parse_errors, parse_warnings = _parse_archive(bytes(source))
		errors.extend(parse_errors)
		warnings.extend(parse_warnings)
		if not bundle:
			return {"valid": False, "errors": errors, "warnings": warnings, "stats": {}}
	elif isinstance(source, dict):
		bundle = source
	else:
		return {"valid": False, "errors": ["Profile source must be ZIP bytes or a dict."], "warnings": [], "stats": {}}

	manifest = bundle.get("manifest") or {}
	branding = bundle.get("branding") or {}
	applications = bundle.get("applications") or {}

	ver = str(manifest.get("schema_version") or "")
	if ver != SCHEMA_VERSION:
		errors.append(f"Unsupported schema_version {ver!r} (expected {SCHEMA_VERSION!r}).")

	# Reject forbidden secret/credential/code keys anywhere in payload
	errors.extend(_check_forbidden_keys(bundle))

	# Validate global fields
	for key, val in branding.items():
		if key not in ALLOWED_GLOBAL_FIELDS:
			errors.append(f"Disallowed global branding field: {key!r}")
			continue
		if key in ALLOWED_URL_FIELDS and isinstance(val, str) and val.strip():
			if not _is_safe_url(val, allow_external=True):
				errors.append(f"Unsafe URL in branding.{key}: {val!r}")
		if key in ALLOWED_GLOBAL_ASSET_FIELDS and isinstance(val, str) and val.strip():
			if val.startswith("assets/"):
				if val not in assets and isinstance(source, (bytes, bytearray)):
					errors.append(f"Referenced asset missing from archive: {val}")
			elif not _is_safe_url(val, allow_external=True):
				errors.append(f"Unsafe asset path in branding.{key}: {val!r}")
		if key == "extra_css_variables" and isinstance(val, str) and val.strip():
			errors.extend(_validate_css_fragment(val))
		if key.endswith("_color") and isinstance(val, str) and val.strip():
			if not _HEX_COLOR_RE.match(val.strip()):
				warnings.append(f"Non-hex color format in branding.{key}: {val!r}")

	# Validate per-application fields
	for app_key, app_cfg in applications.items():
		if not _SAFE_APP_KEY_RE.match(str(app_key)):
			errors.append(f"Invalid application key: {app_key!r}")
			continue
		if not isinstance(app_cfg, dict):
			errors.append(f"applications.{app_key} must be an object.")
			continue
		for field, val in app_cfg.items():
			if field not in ALLOWED_APP_FIELDS:
				errors.append(f"Disallowed app field: applications.{app_key}.{field}")
				continue
			if field in ALLOWED_URL_FIELDS and isinstance(val, str) and val.strip():
				if not _is_safe_url(val, allow_external=(field != "custom_home_route")):
					errors.append(f"Unsafe URL in applications.{app_key}.{field}: {val!r}")
			if field in ALLOWED_APP_ASSET_FIELDS and isinstance(val, str) and val.strip():
				if val.startswith("assets/"):
					if val not in assets and isinstance(source, (bytes, bytearray)):
						errors.append(f"Referenced asset missing from archive: {val}")
				elif not _is_safe_url(val, allow_external=True):
					errors.append(f"Unsafe asset path in applications.{app_key}.{field}: {val!r}")
			if field.endswith("_selectors") and isinstance(val, str):
				errors.extend(_validate_selectors(val, f"applications.{app_key}.{field}"))

	return {
		"valid": len(errors) == 0,
		"errors": errors,
		"warnings": warnings,
		"stats": {
			"schema_version": ver,
			"profile_id": manifest.get("profile_id"),
			"profile_name": manifest.get("profile_name"),
			"global_field_count": len(branding),
			"application_count": len(applications),
			"asset_count": len(assets),
		},
	}


def _extract_current_state() -> tuple[dict, dict]:
	"""Read current allow-listed White Label Settings & App Branding Config values."""
	import frappe

	branding: dict = {}
	try:
		wls = frappe.get_cached_doc("White Label Settings")
		for field in sorted(ALLOWED_GLOBAL_FIELDS):
			val = getattr(wls, field, None)
			if val not in (None, ""):
				branding[field] = val
	except Exception:
		pass

	apps: dict[str, dict] = {}
	try:
		rows = frappe.get_all("App Branding Config", pluck="name")
		for name in sorted(rows or []):
			doc = frappe.get_doc("App Branding Config", name)
			entry: dict = {}
			for field in sorted(ALLOWED_APP_FIELDS):
				val = getattr(doc, field, None)
				if val not in (None, ""):
					entry[field] = val
			if entry:
				apps[doc.app_name] = entry
	except Exception:
		pass
	return branding, apps


def export_profile(*, profile_id: str = "exported-profile", profile_name: str | None = None, description: str = "") -> bytes:
	"""Export current site branding configuration as a sanitized self-contained ZIP."""
	from white_label import __version__ as wl_version

	branding, apps = _extract_current_state()
	manifest = {
		"schema_version": SCHEMA_VERSION,
		"profile_id": profile_id,
		"profile_name": profile_name or branding.get("product_name") or branding.get("brand_name") or "Exported Branding Profile",
		"description": description,
		"created_at": datetime.now(timezone.utc).isoformat(),
		"exported_from_version": wl_version,
		"supported_apps": sorted(apps.keys()),
		"assets": [],
		"contains_customer_data": False,
		"sanitized": True,
	}

	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
		zf.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))
		zf.writestr("branding.json", json.dumps(branding, indent=2, sort_keys=True))
		zf.writestr("applications.json", json.dumps(apps, indent=2, sort_keys=True))
	return buf.getvalue()


def _load_bundle_and_assets(source: bytes | dict) -> tuple[dict, dict[str, bytes]]:
	if isinstance(source, (bytes, bytearray)):
		bundle, assets, errors, _ = _parse_archive(bytes(source))
		if errors or not bundle:
			raise ValueError(f"Invalid branding profile archive: {'; '.join(errors)}")
		return bundle, assets
	if isinstance(source, dict):
		return source, {}
	raise ValueError("Unsupported branding profile source type.")


def preview_profile(source: bytes | dict, *, preserve_overrides: bool = True) -> dict:
	"""Compute exact diff and skipped/pending apps without modifying site state."""
	import frappe

	validation = validate_profile(source)
	if not validation["valid"]:
		return {"valid": False, "errors": validation["errors"], "warnings": validation["warnings"]}

	bundle, _ = _load_bundle_and_assets(source)
	incoming_global = bundle.get("branding") or {}
	incoming_apps = bundle.get("applications") or {}

	cur_global, cur_apps = _extract_current_state()
	installed = set(frappe.get_installed_apps() or [])

	global_changes: dict[str, dict] = {}
	preserved_global: list[str] = []
	for key, val in incoming_global.items():
		cur_val = cur_global.get(key)
		if cur_val == val:
			continue
		if preserve_overrides and cur_val not in (None, ""):
			preserved_global.append(key)
			continue
		global_changes[key] = {"from": cur_val, "to": val}

	app_changes: dict[str, dict] = {}
	preserved_apps: dict[str, list[str]] = {}
	skipped_uninstalled: list[str] = []
	pending_defaults: dict[str, dict] = {}

	for app_name, cfg in incoming_apps.items():
		if app_name not in installed:
			skipped_uninstalled.append(app_name)
			pending_defaults[app_name] = dict(cfg)
			continue
		cur_cfg = cur_apps.get(app_name) or {}
		diff: dict[str, dict] = {}
		kept: list[str] = []
		for field, val in cfg.items():
			cur_val = cur_cfg.get(field)
			if cur_val == val:
				continue
			if preserve_overrides and cur_val not in (None, "", 0):
				kept.append(field)
				continue
			diff[field] = {"from": cur_val, "to": val}
		if diff:
			app_changes[app_name] = diff
		if kept:
			preserved_apps[app_name] = kept

	return {
		"valid": True,
		"warnings": validation["warnings"],
		"global_changes": global_changes,
		"preserved_global_overrides": sorted(preserved_global),
		"app_changes": app_changes,
		"preserved_app_overrides": preserved_apps,
		"skipped_uninstalled_apps": sorted(skipped_uninstalled),
		"pending_defaults_count": len(pending_defaults),
	}


def _persist_asset_bytes(rel_path: str, data: bytes) -> str:
	"""Save a validated profile image into public/files/wl-profiles/ with content hash."""
	import frappe

	digest = hashlib.sha256(data).hexdigest()[:16]
	_, ext = os.path.splitext(rel_path)
	fname = f"{digest}{ext.lower()}"
	base = frappe.get_site_path("public", "files", "wl-profiles")
	os.makedirs(base, exist_ok=True)
	target = os.path.join(base, fname)
	if not os.path.isfile(target):
		tmp = target + ".tmp"
		with open(tmp, "wb") as f:
			f.write(data)
		os.replace(tmp, target)
	return f"/files/wl-profiles/{fname}"


def _resolve_incoming_assets(bundle: dict, assets: dict[str, bytes]) -> tuple[dict, dict]:
	"""Replace relative `assets/...` references with persisted `/files/wl-profiles/...` URLs."""
	global_cfg = dict(bundle.get("branding") or {})
	apps_cfg = {k: dict(v) for k, v in (bundle.get("applications") or {}).items()}
	if not assets:
		return global_cfg, apps_cfg

	saved_urls: dict[str, str] = {}
	for rel, raw in assets.items():
		saved_urls[rel] = _persist_asset_bytes(rel, raw)

	for field in ALLOWED_GLOBAL_ASSET_FIELDS:
		val = global_cfg.get(field)
		if isinstance(val, str) and val in saved_urls:
			global_cfg[field] = saved_urls[val]
	for cfg in apps_cfg.values():
		for field in ALLOWED_APP_ASSET_FIELDS:
			val = cfg.get(field)
			if isinstance(val, str) and val in saved_urls:
				cfg[field] = saved_urls[val]
	return global_cfg, apps_cfg


def apply_profile(source: bytes | dict, *, preserve_overrides: bool = True) -> dict:
	"""Validate and apply a branding profile idempotently with rollback snapshot."""
	import frappe

	from white_label.boot import clear_cache
	from white_label.discovery import get_pending_profile_defaults, set_pending_profile_defaults

	validation = validate_profile(source)
	if not validation["valid"]:
		return {"applied": False, "errors": validation["errors"], "warnings": validation["warnings"]}

	bundle, assets = _load_bundle_and_assets(source)
	global_cfg, apps_cfg = _resolve_incoming_assets(bundle, assets)

	# Save rollback snapshot BEFORE any mutation
	prev_global, prev_apps = _extract_current_state()
	prev_pending = get_pending_profile_defaults()
	frappe.db.set_default(
		ROLLBACK_KEY,
		json.dumps({"branding": prev_global, "applications": prev_apps, "pending": prev_pending}, sort_keys=True),
	)

	installed = set(frappe.get_installed_apps() or [])
	updated_global: list[str] = []
	updated_apps: list[str] = []
	skipped_uninstalled: list[str] = []
	preserved_overrides: dict[str, list[str]] = {"global": [], "apps": {}}

	wls = frappe.get_doc("White Label Settings")
	dirty_wls = False
	for field, val in global_cfg.items():
		cur_val = getattr(wls, field, None)
		if cur_val == val:
			continue
		if preserve_overrides and cur_val not in (None, ""):
			preserved_overrides["global"].append(field)
			continue
		setattr(wls, field, val)
		updated_global.append(field)
		dirty_wls = True
	if dirty_wls:
		wls.save(ignore_permissions=True)

	# Merge pending defaults for uninstalled apps so future installs inherit automatically
	new_pending = dict(prev_pending)
	for app_name, cfg in apps_cfg.items():
		if app_name not in installed:
			skipped_uninstalled.append(app_name)
			new_pending[app_name] = dict(cfg)
			continue
		if frappe.db.exists("App Branding Config", app_name):
			doc = frappe.get_doc("App Branding Config", app_name)
		else:
			doc = frappe.new_doc("App Branding Config")
			doc.app_name = app_name
		dirty_app = False
		kept: list[str] = []
		for field, val in cfg.items():
			cur_val = getattr(doc, field, None)
			if cur_val == val:
				continue
			is_new_doc = bool(doc.is_new()) if hasattr(doc, "is_new") else False
			if preserve_overrides and not is_new_doc and cur_val not in (None, "", 0):
				kept.append(field)
				continue
			setattr(doc, field, val)
			dirty_app = True
		if kept:
			preserved_overrides["apps"][app_name] = kept
		if dirty_app:
			if hasattr(doc, "is_new") and doc.is_new():
				doc.insert(ignore_permissions=True)
			else:
				doc.save(ignore_permissions=True)
			updated_apps.append(app_name)

	set_pending_profile_defaults(new_pending)
	clear_cache()

	return {
		"applied": True,
		"updated_global_fields": sorted(updated_global),
		"updated_apps": sorted(updated_apps),
		"skipped_uninstalled_apps": sorted(skipped_uninstalled),
		"pending_defaults_saved": sorted(new_pending.keys()),
		"preserved_overrides": preserved_overrides,
		"warnings": validation["warnings"],
		"has_rollback": True,
	}


def rollback_profile() -> dict:
	"""Restore site branding state from the snapshot captured before the last `apply_profile`."""
	import frappe

	from white_label.boot import clear_cache
	from white_label.discovery import set_pending_profile_defaults

	raw = frappe.db.get_default(ROLLBACK_KEY)
	if not raw:
		return {"restored": False, "reason": "No rollback snapshot available."}
	snap = json.loads(raw) if isinstance(raw, str) else raw

	wls = frappe.get_doc("White Label Settings")
	prev_branding = snap.get("branding") or {}
	for field in ALLOWED_GLOBAL_FIELDS:
		if field in prev_branding:
			setattr(wls, field, prev_branding[field])
		elif getattr(wls, field, None) not in (None, ""):
			setattr(wls, field, None)
	wls.save(ignore_permissions=True)

	restored_apps = []
	prev_apps = snap.get("applications") or {}
	for app_name, prev_cfg in prev_apps.items():
		if not frappe.db.exists("App Branding Config", app_name):
			continue
		doc = frappe.get_doc("App Branding Config", app_name)
		for field in ALLOWED_APP_FIELDS:
			if field in prev_cfg:
				setattr(doc, field, prev_cfg[field])
			elif getattr(doc, field, None) not in (None, "", 0):
				setattr(doc, field, 0 if field.startswith(("is_", "hide_", "spa_inject")) else None)
		doc.save(ignore_permissions=True)
		restored_apps.append(app_name)

	set_pending_profile_defaults(snap.get("pending") or {})
	frappe.db.set_default(ROLLBACK_KEY, "")
	clear_cache()
	return {"restored": True, "restored_apps": sorted(restored_apps)}
