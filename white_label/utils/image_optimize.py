from __future__ import annotations

import hashlib
import os
from urllib.parse import unquote, urlparse

import frappe

from white_label.utils.assets import is_private_file_url, safe_public_asset_url

DERIVATIVE_SUBDIR = "wl-cache"

# All standard icon/logo derivative sizes.
# Square-padded variants preserve aspect ratio on a transparent canvas so wide
# logos (e.g. 320x80) never distort inside square Desk, favicon, or PWA slots.
DERIVATIVE_SIZES: dict[str, int] = {
	"favicon_16": 16,
	"favicon_32": 32,
	"icon_16": 16,
	"icon_32": 32,
	"icon_48": 48,
	"favicon": 64,
	"icon_64": 64,
	"icon_96": 96,
	"icon": 128,
	"apple_touch_180": 180,
	"pwa_192": 192,
	"icon_256": 256,
	"splash": 256,
	"logo": 512,
	"pwa_512": 512,
}

SQUARE_PAD_KINDS = frozenset({
	"favicon_16",
	"favicon_32",
	"icon_16",
	"icon_32",
	"icon_48",
	"icon_64",
	"icon_96",
	"favicon",
	"icon",
	"apple_touch_180",
	"pwa_192",
	"icon_256",
	"pwa_512",
})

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


def _derivative_filename(local_path: str, size: int, *, square_pad: bool) -> str:
	st = os.stat(local_path)
	mode_tag = "sq" if square_pad else "fit"
	key = f"{os.path.basename(local_path)}:{st.st_size}:{int(st.st_mtime)}:{size}:{mode_tag}"
	digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
	return f"{digest}-{size}.png"


def get_optimized_asset_url(
	url: str | None,
	kind: str = "icon",
	*,
	generate: bool = False,
	square_pad: bool | None = None,
) -> str | None:
	"""Return a sized PNG derivative URL under /files/wl-cache/ while preserving originals.

	For square icon slots (16, 32, 48, 64, 128, 192, 512), non-square raster
	images are centered on a transparent square canvas (contain fit) so wide
	logos never distort. Falls back cleanly to the original guest-safe URL for
	SVGs, external URLs, private URLs, missing files, or when Pillow is unavailable.
	"""
	safe_url = safe_public_asset_url(url)
	if not safe_url:
		return None

	if f"/{DERIVATIVE_SUBDIR}/" in safe_url:
		return safe_url

	size = DERIVATIVE_SIZES.get(kind, 128)
	pad = (kind in SQUARE_PAD_KINDS) if square_pad is None else bool(square_pad)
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
		fname = _derivative_filename(local_path, size, square_pad=pad)
		out_path = os.path.join(cache_dir, fname)
		out_url = f"/files/{DERIVATIVE_SUBDIR}/{fname}"

		if os.path.isfile(out_path):
			return out_url

		if not generate:
			return safe_url

		from PIL import Image

		with Image.open(local_path) as img:
			w, h = img.size
			fsize = os.path.getsize(local_path)
			is_square = w == h
			# Skip redundant generation when already the right shape and size.
			if (not pad or is_square) and max(w, h) <= size and fsize <= 40 * 1024 and (not pad or w == size):
				return safe_url

			os.makedirs(cache_dir, exist_ok=True)
			mode = "RGBA" if (pad or img.mode in ("RGBA", "LA", "P")) else "RGB"
			converted = img.convert(mode)
			if pad:
				# Preserve aspect ratio, then center on a transparent square canvas.
				converted.thumbnail((size, size), Image.Resampling.LANCZOS)
				canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
				offset = ((size - converted.width) // 2, (size - converted.height) // 2)
				canvas.paste(converted, offset, converted if converted.mode == "RGBA" else None)
				out_img = canvas
			else:
				converted.thumbnail((size, size), Image.Resampling.LANCZOS)
				out_img = converted

			tmp_path = out_path + ".tmp"
			out_img.save(tmp_path, format="PNG", optimize=True)
			os.replace(tmp_path, out_path)
		return out_url
	except Exception:
		return safe_url


def generate_all_derivatives() -> dict[str, str]:
	"""Generate derivatives for all configured public raster logos without altering originals."""
	generated: dict[str, str] = {}
	try:
		wls = frappe.get_cached_doc("White Label Settings")
		icon_src = getattr(wls, "square_icon", None) or getattr(wls, "global_favicon", None) or getattr(wls, "global_logo", None)
		pwa_src = getattr(wls, "pwa_icon", None) or icon_src
		fav_src = getattr(wls, "global_favicon", None) or icon_src
		jobs = [
			(fav_src, "favicon_16", "favicon_16", True),
			(fav_src, "favicon_32", "favicon_32", True),
			(icon_src, "icon_16", "icon_16", True),
			(icon_src, "icon_32", "icon_32", True),
			(icon_src, "icon_48", "icon_48", True),
			(fav_src, "favicon", "favicon", True),
			(icon_src, "icon", "icon", True),
			(pwa_src, "pwa_192", "pwa_192", True),
			(pwa_src, "pwa_512", "pwa_512", True),
			(getattr(wls, "splash_image", None), "splash", "splash", False),
			(getattr(wls, "global_logo", None), "icon", "global_logo", False),
			(getattr(wls, "dark_logo", None), "icon", "dark_logo", False),
			(getattr(wls, "navbar_logo", None), "icon", "navbar_logo", False),
			(getattr(wls, "login_logo", None), "splash", "login_logo", False),
			(getattr(wls, "email_logo", None), "splash", "email_logo", False),
			(getattr(wls, "print_logo", None), "splash", "print_logo", False),
		]
		for orig, kind, label, sq in jobs:
			if orig:
				der = get_optimized_asset_url(orig, kind=kind, generate=True, square_pad=sq)
				if der and der != orig:
					generated[f"White Label Settings.{label}"] = der
	except Exception:
		pass

	try:
		for name in frappe.get_all("App Branding Config", pluck="name"):
			try:
				doc = frappe.get_cached_doc("App Branding Config", name)
				for field, kind, sq in (
					("custom_logo", "logo", False),
					("custom_dark_logo", "logo", False),
					("custom_square_icon", "icon", True),
					("custom_compact_symbol", "icon", True),
					("custom_dark_compact_symbol", "icon", True),
					("custom_favicon", "favicon", True),
					("custom_pwa_icon", "pwa_192", True),
				):
					val = getattr(doc, field, None)
					if val:
						der = get_optimized_asset_url(val, kind=kind, generate=True, square_pad=sq)
						if der and der != val:
							generated[f"{name}.{field}"] = der
			except Exception:
				continue
	except Exception:
		pass

	return generated
