from __future__ import annotations

import hashlib
import os
from urllib.parse import unquote, urlparse

import frappe

from white_label.utils.assets import is_private_file_url, safe_public_asset_url

DERIVATIVE_SUBDIR = "wl-cache"
DERIVATIVE_SIZES: dict[str, int] = {
	"icon": 128,
	"favicon": 64,
	"splash": 256,
	"pwa_192": 192,
	"pwa_512": 512,
}

_RASTER_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})


def _public_files_dir() -> str | None:
	try:
		return frappe.get_site_path("public", "files")
	except Exception:
		return None


def _file_url_to_local_path(url: str | None) -> str | None:
	if not url or not isinstance(url, str):
		return None
	if is_private_file_url(url):
		return None
	parsed = urlparse(url.strip())
	path = unquote(parsed.path or "")
	if not path.startswith("/files/"):
		return None
	rel = path[len("/files/"):].lstrip("/")
	if not rel or ".." in rel.split("/"):
		return None
	base = _public_files_dir()
	if not base:
		return None
	full = os.path.normpath(os.path.join(base, rel))
	if not full.startswith(os.path.normpath(base) + os.sep):
		return None
	return full


def _derivative_filename(local_path: str, size: int) -> str:
	st = os.stat(local_path)
	key = f"{os.path.basename(local_path)}:{st.st_size}:{int(st.st_mtime)}:{size}"
	digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
	return f"{digest}-{size}.png"


def get_optimized_asset_url(url: str | None, kind: str = "icon", *, generate: bool = False) -> str | None:
	"""Return a sized PNG derivative URL under /files/wl-cache/ while preserving originals.

	Falls back cleanly to the original guest-safe URL for SVGs, external URLs,
	private URLs, missing files, or when Pillow is unavailable.
	"""
	safe_url = safe_public_asset_url(url)
	if not safe_url:
		return None

	# Already a generated derivative.
	if f"/{DERIVATIVE_SUBDIR}/" in safe_url:
		return safe_url

	size = DERIVATIVE_SIZES.get(kind, 128)
	local_path = _file_url_to_local_path(safe_url)
	if not local_path or not os.path.isfile(local_path):
		return safe_url

	_, ext = os.path.splitext(local_path)
	if ext.lower() not in _RASTER_EXTS:
		return safe_url

	try:
		base = _public_files_dir()
		if not base:
			return safe_url
		cache_dir = os.path.join(base, DERIVATIVE_SUBDIR)
		fname = _derivative_filename(local_path, size)
		out_path = os.path.join(cache_dir, fname)
		out_url = f"/files/{DERIVATIVE_SUBDIR}/{fname}"

		if os.path.isfile(out_path):
			return out_url

		if not generate:
			return safe_url

		from PIL import Image

		with Image.open(local_path) as img:
			# Only create a derivative when the source is meaningfully larger
			# than the target size or bigger than 40 KB.
			w, h = img.size
			fsize = os.path.getsize(local_path)
			if max(w, h) <= size and fsize <= 40 * 1024:
				return safe_url

			os.makedirs(cache_dir, exist_ok=True)
			mode = "RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB"
			converted = img.convert(mode)
			converted.thumbnail((size, size), Image.Resampling.LANCZOS)
			tmp_path = out_path + ".tmp"
			converted.save(tmp_path, format="PNG", optimize=True)
			os.replace(tmp_path, out_path)
		return out_url
	except Exception:
		return safe_url


def generate_all_derivatives() -> dict[str, str]:
	"""Generate derivatives for all configured public raster logos without altering originals."""
	generated: dict[str, str] = {}
	try:
		wls = frappe.get_cached_doc("White Label Settings")
		for field, kind in (
			("global_logo", "icon"),
			("global_logo", "pwa_192"),
			("global_logo", "pwa_512"),
			("global_favicon", "favicon"),
			("splash_image", "splash"),
		):
			orig = getattr(wls, field, None)
			if orig:
				der = get_optimized_asset_url(orig, kind=kind, generate=True)
				if der and der != orig:
					generated[f"White Label Settings.{field}:{kind}"] = der
	except Exception:
		pass

	try:
		for name in frappe.get_all("App Branding Config", pluck="name"):
			try:
				doc = frappe.get_cached_doc("App Branding Config", name)
				if doc.custom_logo:
					der = get_optimized_asset_url(doc.custom_logo, kind="icon", generate=True)
					if der and der != doc.custom_logo:
						generated[f"{name}.custom_logo"] = der
				if doc.custom_favicon:
					der = get_optimized_asset_url(doc.custom_favicon, kind="favicon", generate=True)
					if der and der != doc.custom_favicon:
						generated[f"{name}.custom_favicon"] = der
			except Exception:
				continue
	except Exception:
		pass

	return generated
