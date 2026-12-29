"""Versioned, security-hardened branding profile import, export, preview, and rollback.

Format: self-contained deterministic ZIP archive (schema_version = "1.0"):
- manifest.json       (metadata, schema_version, asset checksums/dimensions/MIME, missing_assets)
- branding.json       (allow-listed global White Label Settings fields)
- applications.json   (allow-listed per-app App Branding Config defaults + pending apps)
- assets/<sha16>.ext  (deduplicated validated raster images: PNG, JPEG, WebP, GIF, ICO)

Security & correctness guarantees:
- Treats imported archives as untrusted input (path traversal, symlinks, duplicate entries,
  archive size/count/ratio limits, magic bytes, Pillow dimensions, SHA-256 verification,
  strict field allow-lists, strict field types, URL/CSS/selector checks, forbidden keys).
- True portable export: bundles local public `/files/...` assets referenced by global settings,
  installed apps, AND pending defaults; NEVER reads `/private/` files or fetches remote URLs.
- Complete rollback: restores global settings, existing app rows, deletes newly created app rows,
  restores pending defaults + field provenance metadata, and removes newly introduced profile
  assets ONLY when unreferenced elsewhere. No-op imports never overwrite the rollback snapshot.
- Explicit override preservation: distinguishes unconfigured/default/profile vs explicit admin
  override/disabled(0)/cleared("") via `wl:branding_field_meta`.
"""
from __future__ import annotations

import hashlib
import io
import json
import mimetypes
import os
import posixpath
import re
import stat
import zipfile
from datetime import datetime, timezone
from urllib.parse import unquote, urlparse

from white_label.inheritance import (
	PROTECTED_STATES,
	STATE_PROFILE,
	STATE_UNCONFIGURED,
	get_field_meta,
	get_field_state,
	is_protected_override,
	set_field_meta,
	set_field_state,
)

SCHEMA_VERSION = "1.0"
MAX_RAW_ZIP_BYTES = 30 * 1024 * 1024  # 30 MB
MAX_ARCHIVE_FILES = 100
MAX_SINGLE_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_TOTAL_UNCOMPRESSED_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_COMPRESSION_RATIO = 100
MAX_IMAGE_DIMENSION = 4096

ROLLBACK_KEY = "wl:profile_rollback_snapshot"
_DETERMINISTIC_ZIP_DATE = (2026, 1, 1, 0, 0, 0)

ALLOWED_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"})
_EXT_BY_FORMAT = {"png": ".png", "jpeg": ".jpg", "webp": ".webp", "gif": ".gif", "ico": ".ico"}
_MIME_BY_FORMAT = {
	"png": "image/png",
	"jpeg": "image/jpeg",
	"webp": "image/webp",
	"gif": "image/gif",
	"ico": "image/x-icon",
}
FORBIDDEN_EXTS = frozenset({
	".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".sh",
	".py", ".js", ".mjs", ".cjs", ".ts", ".php", ".rb", ".pl", ".html", ".htm", ".xml", ".svg", ".svgz",
})

GLOBAL_BOOL_FIELDS = frozenset({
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

ALLOWED_GLOBAL_FIELDS = GLOBAL_BOOL_FIELDS | ALLOWED_GLOBAL_ASSET_FIELDS | frozenset({
	"brand_name",
	"product_name",
	"company_name",
	"tagline",
	"browser_title_format",
	"support_email",
	"support_url",
	"docs_url",
	"website_url",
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
})

APP_BOOL_FIELDS = frozenset({
	"is_active",
	"hide_about",
	"hide_help",
	"hide_setup_wizard",
	"hide_onboarding_tours",
	"hide_module_in_apps_screen",
	"hide_in_navbar",
	"is_spa",
	"spa_inject_bundle",
})

ALLOWED_APP_ASSET_FIELDS = frozenset({
	"custom_logo",
	"custom_dark_logo",
	"custom_square_icon",
	"custom_compact_symbol",
	"custom_dark_compact_symbol",
	"custom_favicon",
	"custom_pwa_icon",
})

ALLOWED_APP_FIELDS = APP_BOOL_FIELDS | ALLOWED_APP_ASSET_FIELDS | frozenset({
	"custom_title",
	"custom_publisher",
	"custom_description",
	"custom_home_route",
	"spa_route_prefix",
	"spa_hide_about_selectors",
	"spa_hide_help_selectors",
	"spa_hide_onboarding_selectors",
	"spa_hide_extra_selectors",
	"spa_logo_replace_selectors",
})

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


def _inspect_image_dimensions(data: bytes) -> tuple[int | None, int | None, str | None]:
	try:
		from PIL import Image

		with Image.open(io.BytesIO(data)) as im:
			w, h = im.size
			if w <= 0 or h <= 0 or w > MAX_IMAGE_DIMENSION or h > MAX_IMAGE_DIMENSION:
				return w, h, f"Image dimensions out of allowed range: {w}x{h}"
			return w, h, None
	except ImportError:
		return None, None, None
	except Exception as exc:
		return None, None, f"Corrupt image: {exc}"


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


def _check_field_type(val, *, is_bool: bool, label: str) -> str | None:
	if val is None:
		return None
	if is_bool:
		if isinstance(val, bool) or val in (0, 1):
			return None
		return f"Expected boolean (0/1/true/false) for {label}, got {type(val).__name__}."
	if not isinstance(val, str):
		return f"Expected string for {label}, got {type(val).__name__}."
	return None


def _parse_archive(zip_bytes: bytes) -> tuple[dict | None, dict[str, bytes], list[str], list[str]]:
	errors: list[str] = []
	warnings: list[str] = []
	assets: dict[str, bytes] = {}
	docs: dict[str, dict] = {}
	seen_paths: set[str] = set()

	if len(zip_bytes) > MAX_RAW_ZIP_BYTES:
		return None, {}, [f"Archive exceeds maximum raw size ({len(zip_bytes)} > {MAX_RAW_ZIP_BYTES})."], []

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
			norm = posixpath.normpath(name)
			if norm in seen_paths:
				errors.append(f"Duplicate archive entry rejected: {norm!r}")
				continue
			seen_paths.add(norm)

			mode = (info.external_attr >> 16) & 0xFFFF
			if mode and stat.S_ISLNK(mode):
				errors.append(f"Symlink entry rejected: {name!r}")
				continue
			if info.file_size > MAX_SINGLE_FILE_BYTES:
				errors.append(f"File too large: {norm} ({info.file_size} bytes > {MAX_SINGLE_FILE_BYTES})")
				continue
			total_size += info.file_size
			if total_size > MAX_TOTAL_UNCOMPRESSED_BYTES:
				errors.append(f"Archive uncompressed size exceeds limit ({MAX_TOTAL_UNCOMPRESSED_BYTES} bytes).")
				break
			if info.compress_size > 0 and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO:
				errors.append(f"Suspicious compression ratio (zip bomb guard) on: {norm}")
				continue

			_, ext = os.path.splitext(norm)
			ext = ext.lower()

			if norm in ("manifest.json", "branding.json", "applications.json"):
				try:
					parsed = json.loads(zf.read(info).decode("utf-8"))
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
				_, _, dim_err = _inspect_image_dimensions(data)
				if dim_err:
					errors.append(f"{norm}: {dim_err}")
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

	# Verify declared SHA-256 checksums for every manifest asset entry
	manifest_assets = docs["manifest.json"].get("assets") or []
	if isinstance(manifest_assets, list):
		for entry in manifest_assets:
			if not isinstance(entry, dict):
				continue
			ap = entry.get("path")
			expected_sha = (entry.get("sha256") or "").strip().lower()
			if ap and ap in assets and expected_sha:
				actual_sha = hashlib.sha256(assets[ap]).hexdigest().lower()
				if actual_sha != expected_sha:
					errors.append(f"Checksum mismatch for {ap}: expected {expected_sha}, got {actual_sha}")

	if errors:
		return None, assets, errors, warnings

	return (
		{
			"manifest": docs["manifest.json"],
			"branding": docs["branding.json"],
			"applications": docs["applications.json"],
		},
		assets,
		errors,
		warnings,
	)


def validate_profile(source: bytes | dict) -> dict:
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

	errors.extend(_check_forbidden_keys(bundle))

	for key, val in branding.items():
		if key not in ALLOWED_GLOBAL_FIELDS:
			errors.append(f"Disallowed global branding field: {key!r}")
			continue
		if terr := _check_field_type(val, is_bool=(key in GLOBAL_BOOL_FIELDS), label=f"branding.{key}"):
			errors.append(terr)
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
			if terr := _check_field_type(val, is_bool=(field in APP_BOOL_FIELDS), label=f"applications.{app_key}.{field}"):
				errors.append(terr)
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


def _read_public_local_asset(url: str) -> tuple[bytes | None, str | None, str | None]:
	"""Read a public local `/files/...` asset safely. Never reads `/private/` or remote URLs."""
	import frappe

	if not url or not isinstance(url, str):
		return None, None, "empty"
	raw = url.strip()
	parsed = urlparse(raw)
	if parsed.scheme in ("http", "https"):
		return None, None, "external_not_fetched"
	path = unquote(parsed.path or "")
	if path.lower().startswith("/private/"):
		return None, None, "private_blocked"
	if not path.startswith("/files/"):
		return None, None, "non_local_public"
	rel = path[len("/files/"):].lstrip("/")
	if not rel or ".." in rel.split("/") or "\\" in rel:
		return None, None, "unsafe_path"
	try:
		base = os.path.normpath(frappe.get_site_path("public", "files"))
		full = os.path.normpath(os.path.join(base, rel))
		if not full.startswith(base + os.sep):
			return None, None, "path_escape"
		if not os.path.isfile(full):
			return None, None, "missing_file"
		if os.path.islink(full):
			return None, None, "symlink_blocked"
		size = os.path.getsize(full)
		if size > MAX_SINGLE_FILE_BYTES:
			return None, None, "too_large"
		_, ext = os.path.splitext(full)
		if ext.lower() in FORBIDDEN_EXTS:
			return None, None, "forbidden_ext"
		with open(full, "rb") as f:
			data = f.read()
		fmt = _detect_image_format(data)
		if not fmt:
			return None, None, "invalid_image_magic"
		return data, fmt, None
	except Exception as exc:
		return None, None, f"read_error:{exc}"


def _extract_current_state() -> tuple[dict, dict]:
	"""Read current allow-listed White Label Settings & App Branding Config values (preserving explicit 0)."""
	import frappe

	branding: dict = {}
	wls = frappe.get_cached_doc("White Label Settings")
	for field in sorted(ALLOWED_GLOBAL_FIELDS):
		val = getattr(wls, field, None)
		if val is None or val == "":
			continue
		if field in GLOBAL_BOOL_FIELDS:
			branding[field] = int(bool(val))
		else:
			branding[field] = val

	apps: dict[str, dict] = {}
	rows = frappe.get_all("App Branding Config", pluck="name")
	for name in sorted(rows or []):
		doc = frappe.get_doc("App Branding Config", name)
		entry: dict = {}
		for field in sorted(ALLOWED_APP_FIELDS):
			val = getattr(doc, field, None)
			if val is None or val == "":
				continue
			if field in APP_BOOL_FIELDS:
				entry[field] = int(bool(val))
			else:
				entry[field] = val
		if entry:
			apps[doc.app_name] = entry
	return branding, apps


def _collect_portable_assets(
	branding: dict,
	apps: dict[str, dict],
) -> tuple[dict, dict[str, dict], dict[str, bytes], list[dict], list[dict]]:
	"""Collect, verify, and deduplicate local public assets, rewriting references to `assets/<sha16>.<ext>`."""
	out_branding = dict(branding)
	out_apps = {k: dict(v) for k, v in apps.items()}
	assets_by_path: dict[str, bytes] = {}
	sha_to_path: dict[str, str] = {}
	manifest_assets: list[dict] = []
	missing_assets: list[dict] = []

	def _bundle_url(url: str, ref_label: str) -> str:
		if not url or not isinstance(url, str):
			return url
		raw = url.strip()
		if raw.startswith("assets/"):
			return raw
		if raw.lower().startswith("/private/"):
			missing_assets.append({"field": ref_label, "url": "[redacted-private-file]", "reason": "private_blocked"})
			return ""
		data, fmt, err = _read_public_local_asset(raw)
		if err or data is None or fmt is None:
			if err in ("external_not_fetched", "non_local_public"):
				return raw
			missing_assets.append({"field": ref_label, "url": raw, "reason": err or "unreadable"})
			return ""
		w, h, dim_err = _inspect_image_dimensions(data)
		if dim_err:
			missing_assets.append({"field": ref_label, "url": raw, "reason": dim_err})
			return ""
		digest = hashlib.sha256(data).hexdigest()
		if digest in sha_to_path:
			return sha_to_path[digest]
		ext = _EXT_BY_FORMAT.get(fmt, ".png")
		rel = f"assets/{digest[:16]}{ext}"
		sha_to_path[digest] = rel
		assets_by_path[rel] = data
		manifest_assets.append({
			"path": rel,
			"sha256": digest,
			"mime_type": _MIME_BY_FORMAT.get(fmt) or mimetypes.guess_type(rel)[0] or "application/octet-stream",
			"size_bytes": len(data),
			"width": w,
			"height": h,
		})
		return rel

	for field in sorted(ALLOWED_GLOBAL_ASSET_FIELDS):
		if field in out_branding and out_branding[field]:
			rewritten = _bundle_url(out_branding[field], f"branding.{field}")
			if rewritten:
				out_branding[field] = rewritten
			else:
				out_branding.pop(field, None)

	for app_name in sorted(out_apps.keys()):
		cfg = out_apps[app_name]
		for field in sorted(ALLOWED_APP_ASSET_FIELDS):
			if field in cfg and cfg[field]:
				rewritten = _bundle_url(cfg[field], f"applications.{app_name}.{field}")
				if rewritten:
					cfg[field] = rewritten
				else:
					cfg.pop(field, None)

	manifest_assets.sort(key=lambda e: e["path"])
	return out_branding, out_apps, assets_by_path, manifest_assets, missing_assets


def _write_deterministic_zip_entry(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
	info = zipfile.ZipInfo(filename=arcname, date_time=_DETERMINISTIC_ZIP_DATE)
	info.compress_type = zipfile.ZIP_DEFLATED
	info.external_attr = 0o644 << 16
	zf.writestr(info, data)


def export_profile(
	*,
	profile_id: str = "exported-profile",
	profile_name: str | None = None,
	description: str = "",
	include_assets: bool = True,
	include_pending: bool = True,
	deterministic: bool = True,
) -> bytes:
	"""Export current site branding configuration as a truly portable self-contained ZIP."""
	from white_label import __version__ as wl_version
	from white_label.discovery import get_pending_profile_defaults

	branding, apps = _extract_current_state()
	if include_pending:
		pending = get_pending_profile_defaults()
		for app_name, cfg in pending.items():
			if app_name not in apps and isinstance(cfg, dict):
				apps[app_name] = {k: v for k, v in cfg.items() if k in ALLOWED_APP_FIELDS}

	if include_assets:
		branding, apps, assets_by_path, manifest_assets, missing_assets = _collect_portable_assets(branding, apps)
	else:
		assets_by_path, manifest_assets, missing_assets = {}, [], []

	manifest = {
		"schema_version": SCHEMA_VERSION,
		"profile_id": profile_id,
		"profile_name": profile_name or branding.get("product_name") or branding.get("brand_name") or "Exported Branding Profile",
		"description": description,
		"created_at": "2026-01-01T00:00:00+00:00" if deterministic else datetime.now(timezone.utc).isoformat(),
		"exported_from_version": wl_version,
		"supported_apps": sorted(apps.keys()),
		"assets": manifest_assets,
		"missing_assets": missing_assets,
		"contains_customer_data": False,
		"sanitized": True,
	}

	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
		_write_deterministic_zip_entry(zf, "manifest.json", json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8"))
		_write_deterministic_zip_entry(zf, "branding.json", json.dumps(branding, indent=2, sort_keys=True).encode("utf-8"))
		_write_deterministic_zip_entry(zf, "applications.json", json.dumps(apps, indent=2, sort_keys=True).encode("utf-8"))
		for rel in sorted(assets_by_path.keys()):
			_write_deterministic_zip_entry(zf, rel, assets_by_path[rel])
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


def _asset_checksum_map(source: bytes | dict, assets: dict[str, bytes]) -> dict[str, str]:
	out: dict[str, str] = {}
	for rel, raw in assets.items():
		digest = hashlib.sha256(raw).hexdigest()[:16]
		_, ext = os.path.splitext(rel)
		out[rel] = f"/files/wl-profiles/{digest}{ext.lower()}"
	return out


def _plan_changes(
	incoming_global: dict,
	incoming_apps: dict[str, dict],
	cur_global: dict,
	cur_apps: dict[str, dict],
	installed: set[str],
	prev_pending: dict[str, dict],
	field_meta: dict,
	*,
	preserve_overrides: bool,
	asset_url_map: dict[str, str] | None = None,
) -> dict:
	url_map = asset_url_map or {}

	def _resolve_val(field: str, val):
		if isinstance(val, str) and val in url_map:
			return url_map[val]
		return val

	global_changes: dict[str, dict] = {}
	preserved_global: list[str] = []
	for key, raw_val in sorted(incoming_global.items()):
		val = _resolve_val(key, raw_val)
		cur_val = cur_global.get(key)
		if key in GLOBAL_BOOL_FIELDS and cur_val is not None:
			if int(bool(cur_val)) == int(bool(val)):
				continue
		elif cur_val == val:
			continue
		if preserve_overrides and is_protected_override(field_meta, "global", key, cur_val):
			preserved_global.append(key)
			continue
		global_changes[key] = {"from": cur_val, "to": val}

	app_changes: dict[str, dict] = {}
	preserved_apps: dict[str, list[str]] = {}
	skipped_uninstalled: list[str] = []
	pending_changes: dict[str, dict] = {}

	for app_name in sorted(incoming_apps.keys()):
		cfg = incoming_apps[app_name]
		if app_name not in installed:
			skipped_uninstalled.append(app_name)
			resolved_cfg = {k: _resolve_val(k, v) for k, v in cfg.items()}
			if prev_pending.get(app_name) != resolved_cfg:
				pending_changes[app_name] = resolved_cfg
			continue
		cur_cfg = cur_apps.get(app_name) or {}
		diff: dict[str, dict] = {}
		kept: list[str] = []
		for field, raw_val in sorted(cfg.items()):
			val = _resolve_val(field, raw_val)
			cur_val = cur_cfg.get(field)
			if field in APP_BOOL_FIELDS and cur_val is not None:
				if int(bool(cur_val)) == int(bool(val)):
					continue
			elif cur_val == val:
				continue
			if app_name in cur_apps and preserve_overrides:
				is_untouched_stub_activation = (
					field == "is_active"
					and int(bool(cur_val)) == 0
					and get_field_state(field_meta, "app", "is_active", app_name=app_name) == STATE_UNCONFIGURED
					and not any(
						st in PROTECTED_STATES
						for st in ((field_meta.get("apps") or {}).get(app_name) or {}).values()
					)
					and not any(
						cur_cfg.get(k) not in (None, "")
						for k in (
							"custom_title",
							"custom_publisher",
							"custom_description",
							"custom_logo",
							"custom_dark_logo",
							"custom_square_icon",
							"custom_compact_symbol",
							"custom_dark_compact_symbol",
							"custom_favicon",
							"custom_pwa_icon",
							"custom_home_route",
						)
					)
				)
				if not is_untouched_stub_activation and is_protected_override(field_meta, "app", field, cur_val, app_name=app_name):
					kept.append(field)
					continue
			diff[field] = {"from": cur_val, "to": val}
		if diff:
			app_changes[app_name] = diff
		if kept:
			preserved_apps[app_name] = kept

	return {
		"global_changes": global_changes,
		"preserved_global_overrides": preserved_global,
		"app_changes": app_changes,
		"preserved_app_overrides": preserved_apps,
		"skipped_uninstalled_apps": skipped_uninstalled,
		"pending_changes": pending_changes,
	}


def preview_profile(source: bytes | dict, *, preserve_overrides: bool = True) -> dict:
	import frappe

	from white_label.discovery import get_pending_profile_defaults

	validation = validate_profile(source)
	if not validation["valid"]:
		return {"valid": False, "errors": validation["errors"], "warnings": validation["warnings"]}

	bundle, assets = _load_bundle_and_assets(source)
	url_map = _asset_checksum_map(source, assets)
	cur_global, cur_apps = _extract_current_state()
	installed = set(frappe.get_installed_apps() or [])
	prev_pending = get_pending_profile_defaults()
	field_meta = get_field_meta()

	plan = _plan_changes(
		bundle.get("branding") or {},
		bundle.get("applications") or {},
		cur_global,
		cur_apps,
		installed,
		prev_pending,
		field_meta,
		preserve_overrides=preserve_overrides,
		asset_url_map=url_map,
	)
	manifest = bundle.get("manifest") or {}
	return {
		"valid": True,
		"schema_version": manifest.get("schema_version"),
		"profile_id": manifest.get("profile_id"),
		"profile_name": manifest.get("profile_name"),
		"missing_assets": manifest.get("missing_assets") or [],
		"warnings": validation["warnings"],
		**plan,
		"pending_defaults_count": len(plan["skipped_uninstalled_apps"]),
		"is_no_op": not (plan["global_changes"] or plan["app_changes"] or plan["pending_changes"]),
	}


def _persist_asset_bytes(rel_path: str, data: bytes) -> tuple[str, str | None]:
	"""Save a validated profile image into `public/files/wl-profiles/`. Returns `(url, created_path_or_None)`."""
	import frappe

	digest = hashlib.sha256(data).hexdigest()[:16]
	_, ext = os.path.splitext(rel_path)
	fname = f"{digest}{ext.lower()}"
	base = frappe.get_site_path("public", "files", "wl-profiles")
	os.makedirs(base, exist_ok=True)
	target = os.path.join(base, fname)
	created_path = None
	if not os.path.isfile(target):
		tmp = target + ".tmp"
		with open(tmp, "wb") as f:
			f.write(data)
		os.replace(tmp, target)
		created_path = target
	return f"/files/wl-profiles/{fname}", created_path


def _collect_all_referenced_urls(global_cfg: dict, apps_cfg: dict, pending_cfg: dict) -> set[str]:
	refs: set[str] = set()
	for field in ALLOWED_GLOBAL_ASSET_FIELDS:
		val = global_cfg.get(field)
		if isinstance(val, str) and val.strip():
			refs.add(val.strip())
	for source in (apps_cfg, pending_cfg):
		for cfg in (source or {}).values():
			if not isinstance(cfg, dict):
				continue
			for field in ALLOWED_APP_ASSET_FIELDS:
				val = cfg.get(field)
				if isinstance(val, str) and val.strip():
					refs.add(val.strip())
	return refs


def _cleanup_unreferenced_files(file_paths: list[str], active_refs: set[str]) -> tuple[list[str], list[str]]:
	"""Delete newly introduced profile files ONLY if nothing still references them.
	Returns (removed_urls, removal_errors) so failures are observable instead of swallowed."""
	import frappe

	removed: list[str] = []
	errors: list[str] = []
	if not file_paths:
		return removed, errors
	try:
		allowed_dir = os.path.normpath(frappe.get_site_path("public", "files", "wl-profiles")) + os.sep
	except Exception as exc:
		msg = f"file_cleanup_path_error: {exc}"
		try:
			frappe.log_error(title="white_label.profiles cleanup error", message=msg)
		except Exception:
			pass
		return removed, [msg]
	for fp in file_paths or []:
		norm = os.path.normpath(fp)
		if not norm.startswith(allowed_dir):
			continue
		url = f"/files/wl-profiles/{os.path.basename(norm)}"
		if url in active_refs:
			continue
		try:
			if os.path.isfile(norm):
				os.remove(norm)
				removed.append(url)
		except Exception as exc:
			msg = f"file_remove_failed({url}): {exc}"
			errors.append(msg)
			try:
				frappe.log_error(title="white_label.profiles file remove failed", message=msg)
			except Exception:
				pass
	return removed, errors


def apply_profile(source: bytes | dict, *, preserve_overrides: bool = True) -> dict:
	"""Validate and apply a branding profile atomically with complete rollback snapshot."""
	import frappe

	from white_label.boot import clear_cache
	from white_label.discovery import get_pending_profile_defaults, set_pending_profile_defaults

	validation = validate_profile(source)
	if not validation["valid"]:
		return {"applied": False, "errors": validation["errors"], "warnings": validation["warnings"]}

	bundle, assets = _load_bundle_and_assets(source)
	cur_global, cur_apps = _extract_current_state()
	installed = set(frappe.get_installed_apps() or [])
	prev_pending = get_pending_profile_defaults()
	prev_meta = get_field_meta()

	planned_urls = _asset_checksum_map(source, assets)
	plan = _plan_changes(
		bundle.get("branding") or {},
		bundle.get("applications") or {},
		cur_global,
		cur_apps,
		installed,
		prev_pending,
		prev_meta,
		preserve_overrides=preserve_overrides,
		asset_url_map=planned_urls,
	)

	# Repeated no-op imports MUST NOT destroy the last meaningful rollback point!
	if not (plan["global_changes"] or plan["app_changes"] or plan["pending_changes"]):
		return {
			"applied": True,
			"no_op": True,
			"updated_global_fields": [],
			"updated_apps": [],
			"created_apps": [],
			"skipped_uninstalled_apps": plan["skipped_uninstalled_apps"],
			"pending_defaults_saved": sorted(prev_pending.keys()),
			"preserved_overrides": {
				"global": plan["preserved_global_overrides"],
				"apps": plan["preserved_app_overrides"],
			},
			"warnings": validation["warnings"],
			"has_rollback": bool(frappe.db.get_default(ROLLBACK_KEY)),
		}

	created_files: list[str] = []
	created_apps: list[str] = []
	updated_global: list[str] = []
	updated_apps: list[str] = []

	# Capture exact pre-mutation DB snapshot BEFORE persisting any files or mutating docs
	snapshot = {
		"branding": cur_global,
		"applications": cur_apps,
		"created_apps": [],
		"applied_global": {},
		"applied_apps": {},
		"applied_pending": {},
		"pending": prev_pending,
		"meta": prev_meta,
		"created_files": created_files,
	}
	frappe.db.set_default(ROLLBACK_KEY, json.dumps(snapshot, sort_keys=True))

	# Persist assets & apply DB changes; rollback cleanly on ANY failure without swallowing errors
	try:
		url_map: dict[str, str] = {}
		for rel, raw in sorted(assets.items()):
			url, created_path = _persist_asset_bytes(rel, raw)
			url_map[rel] = url
			if created_path:
				created_files.append(created_path)
				snapshot["created_files"] = created_files
				frappe.db.set_default(ROLLBACK_KEY, json.dumps(snapshot, sort_keys=True))

		new_meta = {
			"global": dict(prev_meta.get("global") or {}),
			"apps": {k: dict(v) for k, v in (prev_meta.get("apps") or {}).items()},
		}

		if plan["global_changes"]:
			wls = frappe.get_doc("White Label Settings")
			wls._wl_profile_apply = True
			for field, diff in plan["global_changes"].items():
				val = diff["to"]
				if isinstance(val, str) and val in url_map:
					val = url_map[val]
				final_val = int(bool(val)) if field in GLOBAL_BOOL_FIELDS else val
				setattr(wls, field, final_val)
				snapshot["applied_global"][field] = final_val
				set_field_state(new_meta, "global", field, STATE_PROFILE)
				updated_global.append(field)
			wls.save(ignore_permissions=True)

		for app_name, diff_map in plan["app_changes"].items():
			exists = frappe.db.exists("App Branding Config", app_name)
			if exists:
				doc = frappe.get_doc("App Branding Config", app_name)
			else:
				doc = frappe.new_doc("App Branding Config")
				doc.app_name = app_name
			doc._wl_profile_apply = True
			snapshot["applied_apps"][app_name] = {}
			for field, diff in diff_map.items():
				val = diff["to"]
				if isinstance(val, str) and val in url_map:
					val = url_map[val]
				final_val = int(bool(val)) if field in APP_BOOL_FIELDS else val
				setattr(doc, field, final_val)
				snapshot["applied_apps"][app_name][field] = final_val
				set_field_state(new_meta, "app", field, STATE_PROFILE, app_name=app_name)
			if not exists:
				doc.insert(ignore_permissions=True)
				created_apps.append(app_name)
				snapshot["created_apps"] = created_apps
			else:
				doc.save(ignore_permissions=True)
			updated_apps.append(app_name)

		new_pending = dict(prev_pending)
		for app_name, cfg in plan["pending_changes"].items():
			resolved = {
				k: (url_map[v] if isinstance(v, str) and v in url_map else v)
				for k, v in cfg.items()
			}
			new_pending[app_name] = resolved
			snapshot["applied_pending"][app_name] = resolved
		set_pending_profile_defaults(new_pending)
		set_field_meta(new_meta)

		# Persist complete snapshot (including applied_* values for admin-edit preservation on rollback)
		frappe.db.set_default(ROLLBACK_KEY, json.dumps(snapshot, sort_keys=True))
		clear_cache()

		return {
			"applied": True,
			"no_op": False,
			"updated_global_fields": sorted(updated_global),
			"updated_apps": sorted(updated_apps),
			"created_apps": sorted(created_apps),
			"created_files_count": len(created_files),
			"skipped_uninstalled_apps": plan["skipped_uninstalled_apps"],
			"pending_defaults_saved": sorted(new_pending.keys()),
			"preserved_overrides": {
				"global": plan["preserved_global_overrides"],
				"apps": plan["preserved_app_overrides"],
			},
			"warnings": validation["warnings"],
			"has_rollback": True,
		}
	except Exception as exc:
		rollback_err = None
		try:
			snapshot["created_apps"] = created_apps
			snapshot["created_files"] = created_files
			frappe.db.set_default(ROLLBACK_KEY, json.dumps(snapshot, sort_keys=True))
			rollback_res = rollback_profile()
			if not rollback_res.get("restored"):
				rollback_err = f"rollback returned restored=False: {rollback_res}"
		except Exception as rb_exc:
			rollback_err = str(rb_exc)
		if rollback_err:
			raise RuntimeError(f"Profile apply failed ({exc}); rollback ALSO reported an error ({rollback_err})") from exc
		raise RuntimeError(f"Profile apply failed and was rolled back: {exc}") from exc


def _collect_external_file_refs() -> tuple[set[str], str | None]:
	"""Return (`refs`, `error`). If the lookup fails, return a non-None `error` so rollback
	refuses to delete potentially shared asset files instead of swallowing the failure."""
	import frappe

	refs: set[str] = set()
	try:
		rows = frappe.get_all(
			"File",
			filters={"file_url": ["like", "/files/wl-profiles/%"]},
			pluck="file_url",
		)
		for url in rows or []:
			if isinstance(url, str) and url.strip():
				refs.add(url.strip())
		return refs, None
	except Exception as exc:
		msg = f"external_file_ref_lookup_failed: {exc}"
		try:
			frappe.log_error(title="white_label.profiles ref lookup failed", message=msg)
		except Exception:
			pass
		return refs, msg


def rollback_profile() -> dict:
	"""Restore global settings, existing app rows, delete created app rows, restore pending/meta,
	preserve any subsequent administrator modifications, and remove newly introduced profile files
	ONLY when unreferenced everywhere."""
	import frappe

	from white_label.boot import clear_cache
	from white_label.discovery import get_pending_profile_defaults, set_pending_profile_defaults

	raw = frappe.db.get_default(ROLLBACK_KEY)
	if not raw:
		return {"restored": False, "reason": "No rollback snapshot available."}
	snap = json.loads(raw) if isinstance(raw, str) else raw
	if not isinstance(snap, dict):
		raise ValueError("Corrupt rollback snapshot: expected JSON object.")

	errors: list[str] = []
	preserved_admin_edits: dict[str, list[str]] = {"global": [], "apps": {}}

	# 1. Restore global settings (preserving any field modified by admin AFTER apply!)
	applied_global = snap.get("applied_global") or {}
	prev_branding = snap.get("branding") or {}
	try:
		wls = frappe.get_doc("White Label Settings")
		wls._wl_profile_apply = True
		for field in ALLOWED_GLOBAL_FIELDS:
			if applied_global:
				if field not in applied_global:
					continue
				cur_val = getattr(wls, field, None)
				applied_val = applied_global[field]
				if field in GLOBAL_BOOL_FIELDS:
					if int(bool(cur_val)) != int(bool(applied_val)):
						preserved_admin_edits["global"].append(field)
						continue
				elif cur_val != applied_val:
					preserved_admin_edits["global"].append(field)
					continue
			if field in prev_branding:
				setattr(wls, field, prev_branding[field])
			elif getattr(wls, field, None) not in (None, ""):
				setattr(wls, field, 0 if field in GLOBAL_BOOL_FIELDS else None)
		wls.save(ignore_permissions=True)
	except Exception as exc:
		errors.append(f"global_restore_failed: {exc}")

	# 2. Delete newly created App Branding Config rows (unless admin edited them after apply)
	applied_apps = snap.get("applied_apps") or {}
	deleted_apps: list[str] = []
	for app_name in snap.get("created_apps") or []:
		try:
			if not frappe.db.exists("App Branding Config", app_name):
				continue
			if applied_apps.get(app_name):
				doc = frappe.get_doc("App Branding Config", app_name)
				admin_changed = False
				for field, applied_val in applied_apps[app_name].items():
					cur_val = getattr(doc, field, None)
					if field in APP_BOOL_FIELDS:
						if int(bool(cur_val)) != int(bool(applied_val)):
							admin_changed = True
							break
					elif cur_val != applied_val:
						admin_changed = True
						break
				if admin_changed:
					preserved_admin_edits["apps"][app_name] = ["<row-preserved-after-admin-edit>"]
					continue
			frappe.delete_doc("App Branding Config", app_name, ignore_permissions=True)
			deleted_apps.append(app_name)
		except Exception as exc:
			errors.append(f"delete_app_{app_name}_failed: {exc}")

	# 3. Restore previously existing App Branding Config rows (preserving subsequent admin edits)
	restored_apps: list[str] = []
	prev_apps = snap.get("applications") or {}
	for app_name, prev_cfg in prev_apps.items():
		try:
			if not frappe.db.exists("App Branding Config", app_name):
				continue
			doc = frappe.get_doc("App Branding Config", app_name)
			doc._wl_profile_apply = True
			app_applied = applied_apps.get(app_name) or {}
			for field in ALLOWED_APP_FIELDS:
				if applied_apps:
					if field not in app_applied:
						continue
					cur_val = getattr(doc, field, None)
					if field in APP_BOOL_FIELDS:
						if int(bool(cur_val)) != int(bool(app_applied[field])):
							preserved_admin_edits["apps"].setdefault(app_name, []).append(field)
							continue
					elif cur_val != app_applied[field]:
						preserved_admin_edits["apps"].setdefault(app_name, []).append(field)
						continue
				if field in prev_cfg:
					setattr(doc, field, prev_cfg[field])
				elif getattr(doc, field, None) not in (None, ""):
					setattr(doc, field, 0 if field in APP_BOOL_FIELDS else None)
			doc.save(ignore_permissions=True)
			restored_apps.append(app_name)
		except Exception as exc:
			errors.append(f"restore_app_{app_name}_failed: {exc}")

	# 4. Restore pending defaults & provenance metadata
	prev_pending = snap.get("pending") or {}
	try:
		cur_pending = get_pending_profile_defaults()
		applied_pending = snap.get("applied_pending") or {}
		if applied_pending:
			merged_pending = dict(prev_pending)
			for app_name, cur_cfg in cur_pending.items():
				if app_name in applied_pending and cur_cfg != applied_pending[app_name]:
					merged_pending[app_name] = cur_cfg
			set_pending_profile_defaults(merged_pending)
		else:
			set_pending_profile_defaults(prev_pending)
		set_field_meta(snap.get("meta") or {"global": {}, "apps": {}})
	except Exception as exc:
		errors.append(f"pending_meta_restore_failed: {exc}")

	# 5. Remove newly created profile asset files ONLY if unreferenced across ALL live state & File DocTypes.
	# Fail SAFE: if reference collection fails, skip deletion and surface the error!
	cur_global_now, cur_apps_now = _extract_current_state()
	pending_lookup_err: str | None = None
	try:
		cur_pending_now = get_pending_profile_defaults()
	except Exception as exc:
		cur_pending_now = prev_pending
		pending_lookup_err = f"pending_ref_lookup_failed: {exc}"
		errors.append(pending_lookup_err)

	ext_refs, ext_ref_err = _collect_external_file_refs()
	if ext_ref_err:
		errors.append(ext_ref_err)

	removed_files: list[str] = []
	if ext_ref_err or pending_lookup_err:
		# Do NOT delete any file when we cannot prove it is unreferenced!
		pass
	else:
		active_refs = (
			_collect_all_referenced_urls(cur_global_now, cur_apps_now, cur_pending_now)
			| _collect_all_referenced_urls(prev_branding, prev_apps, prev_pending)
			| ext_refs
		)
		removed_files, cleanup_errs = _cleanup_unreferenced_files(snap.get("created_files") or [], active_refs)
		errors.extend(cleanup_errs)

	if not errors:
		frappe.db.set_default(ROLLBACK_KEY, "")
	clear_cache()
	return {
		"restored": len(errors) == 0,
		"errors": errors,
		"restored_apps": sorted(restored_apps),
		"deleted_apps": sorted(deleted_apps),
		"removed_files": sorted(removed_files),
		"preserved_admin_edits": preserved_admin_edits,
	}
