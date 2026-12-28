from __future__ import annotations

import mimetypes
from urllib.parse import quote, unquote, urlparse, urlunparse

DEFAULT_FALLBACK_LOGO = "/assets/white_label/images/white-label-logo.svg"
DEFAULT_BRAND_NAME = ""

# Known upstream vendor hosts (exact domain or subdomain match only).
UPSTREAM_VENDOR_HOSTS = (
	"frappe.io",
	"frappeframework.com",
	"frappecloud.com",
	"erpnext.com",
	"frappecrm.com",
	"frappehelpdesk.com",
	"frappeinsights.com",
)

UPSTREAM_GITHUB_PREFIXES = (
	"/frappe",
)

UPSTREAM_SUPPORT_HOSTS = (
	"support.frappe.io",
	"frappecloud.com",
)

UPSTREAM_SUPPORT_PATHS = (
	"/support",
	"/help",
)

UPSTREAM_SUPPORT_LABELS = frozenset({
	"frappe support",
	"erpnext support",
	"support.frappe.io",
})

# Observed switcher asset paths mapped to their target app technical key.
SWITCHER_IMAGE_APP_MAP: dict[str, str] = {
	"/assets/frappe/images/framework.png": "frappe",
	"/assets/frappe/images/frappe-framework-logo.svg": "frappe",
	"/assets/helpdesk/desk/desk.png": "frappe",
	"/assets/erpnext/images/erpnext-logo.svg": "erpnext",
	"/assets/hrms/images/frappe-hr-logo.svg": "hrms",
	"/assets/crm/images/logo.svg": "crm",
	"/assets/helpdesk/desk/favicon.svg": "helpdesk",
	"/assets/wiki/images/frappe-wiki-logo.svg": "wiki",
	"/assets/wiki/images/frappe-wiki-favicon.png": "wiki",
}

_MIME_BY_EXT = {
	".svg": "image/svg+xml",
	".png": "image/png",
	".jpg": "image/jpeg",
	".jpeg": "image/jpeg",
	".webp": "image/webp",
	".ico": "image/x-icon",
	".gif": "image/gif",
}


def is_private_file_url(url: str | None) -> bool:
	if not url or not isinstance(url, str):
		return False
	parsed = urlparse(url.strip())
	path = (parsed.path or "").lower()
	return path.startswith("/private/")


def is_safe_asset_url(url: str | None, *, allow_external: bool = True, allow_private: bool = False) -> bool:
	"""Validate an image/asset/stylesheet URL is safe for HTML rendering."""
	if not url or not isinstance(url, str):
		return False
	raw = url.strip()
	if not raw or any(ch in raw for ch in ("\r", "\n", "\x00")):
		return False
	if not allow_private and is_private_file_url(raw):
		return False
	# Site-relative paths (reject protocol-relative '//' unless external allowed)
	if raw.startswith("/") and not raw.startswith("//"):
		return True
	parsed = urlparse(raw)
	if parsed.scheme in ("https", "http"):
		return allow_external and bool(parsed.netloc)
	return False


def safe_public_asset_url(url: str | None, fallback: str | None = None) -> str | None:
	"""Return a guest-safe public asset URL, or fallback if missing/private/unsafe."""
	if is_safe_asset_url(url, allow_external=True, allow_private=False):
		return url.strip()  # type: ignore[union-attr]
	return fallback


def get_image_mime_type(url: str | None, default: str = "image/png") -> str:
	if not url:
		return default
	path = urlparse(url).path.lower()
	for ext, mime in _MIME_BY_EXT.items():
		if path.endswith(ext):
			return mime
	guessed, _ = mimetypes.guess_type(path)
	return guessed or default


def _host_matches(host: str, domain: str) -> bool:
	host = host.lower().rstrip(".")
	domain = domain.lower().rstrip(".")
	return host == domain or host.endswith("." + domain)


def is_upstream_url(url: str | None) -> bool:
	"""Return True if parsed URL points to a known upstream Frappe/ERPNext vendor host."""
	if not url or not isinstance(url, str):
		return False
	raw = url.strip()
	if raw.startswith("/") and not raw.startswith("//"):
		return False
	try:
		parsed = urlparse(raw)
	except Exception:
		return False
	host = (parsed.hostname or "").lower()
	if not host:
		return False
	for vendor in UPSTREAM_VENDOR_HOSTS:
		if _host_matches(host, vendor):
			return True
	if _host_matches(host, "github.com"):
		path = (parsed.path or "").lower()
		if any(path == p or path.startswith(p + "/") for p in UPSTREAM_GITHUB_PREFIXES):
			return True
	return False


def is_upstream_support_url(url: str | None) -> bool:
	"""Return True if URL points to Frappe/ERPNext upstream support portals."""
	if not url or not isinstance(url, str):
		return False
	raw = url.strip()
	if raw.startswith("/") and not raw.startswith("//"):
		return False
	try:
		parsed = urlparse(raw)
	except Exception:
		return False
	host = (parsed.hostname or "").lower()
	path = (parsed.path or "").lower()
	if not host:
		return False
	if any(_host_matches(host, h) for h in UPSTREAM_SUPPORT_HOSTS):
		return any(path == p or path.startswith(p + "/") for p in UPSTREAM_SUPPORT_PATHS) or host == "support.frappe.io"
	if _host_matches(host, "frappe.io") and (path == "/support" or path.startswith("/support/") or path == "/help" or path.startswith("/help/")):
		return True
	if _host_matches(host, "erpnext.com") and (path == "/support" or path.startswith("/support/")):
		return True
	return False


def resolve_approved_support_url(url: str | None) -> str | None:
	"""Validate an explicitly configured customer support URL.

	Rejects empty values, unsafe schemes (e.g. javascript:), and upstream vendor
	destinations so a renamed entry can never silently open Frappe's portal.
	"""
	if not url or not isinstance(url, str):
		return None
	raw = url.strip()
	if not raw:
		return None
	if any(ch in raw for ch in ("\r", "\n", "\x00")):
		return None
	if raw.startswith("/") and not raw.startswith("//"):
		return raw
	try:
		parsed = urlparse(raw)
	except Exception:
		return None
	if parsed.scheme not in ("https", "http") or not parsed.netloc:
		return None
	if is_upstream_url(raw):
		return None
	return raw


def is_svg_url(url: str | None) -> bool:
	if not url or not isinstance(url, str):
		return False
	path = urlparse(url.strip()).path.lower()
	return path.endswith(".svg") or path.endswith(".svgz")


def generate_monogram_data_url(brand_name: str | None, bg_color: str | None = None) -> str:
	"""Generate a neutral, crisp 1:1 square SVG monogram data URL.

	Used strictly as tier-4 fallback when no square/app/PWA icon is configured,
	so wide horizontal logos are never squished into tiny square Desk icons.
	"""
	import html
	import re
	from urllib.parse import quote

	text = (brand_name or "").strip()
	letter = (text[0].upper() if text else "A")
	if not re.match(r"^[A-Z0-9]$", letter):
		letter = "A"
	color = (bg_color or "").strip()
	if not re.match(r"^#[0-9a-fA-F]{3,8}$", color):
		color = "#475569"
	svg = (
		f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">'
		f'<rect width="64" height="64" rx="14" fill="{color}"/>'
		f'<text x="32" y="34" text-anchor="middle" dominant-baseline="central" '
		f'font-family="system-ui,-apple-system,sans-serif" font-size="34" font-weight="700" fill="#FFFFFF">'
		f'{html.escape(letter)}</text></svg>'
	)
	return "data:image/svg+xml;utf8," + quote(svg)


def get_support_menu_label(brand_name: str | None) -> str:
	name = (brand_name or "").strip()
	return f"{name} Support" if name else "Support"


def encode_asset_url(url: str | None) -> str | None:
	"""Percent-encode path segments safely without double-encoding or altering origin/query."""
	if not url or not isinstance(url, str):
		return None
	raw = url.strip()
	if not raw:
		return None
	parsed = urlparse(raw)
	encoded_path = quote(unquote(parsed.path), safe="/:@!$&'()*+,;=-._~")
	return urlunparse((parsed.scheme, parsed.netloc, encoded_path, parsed.params, parsed.query, parsed.fragment))


def is_upstream_support_item(item: dict | None) -> bool:
	"""Identify upstream support rows in Navbar Settings / dropdown menus."""
	if not isinstance(item, dict):
		return False
	label = str(item.get("item_label") or item.get("label") or "").strip().lower()
	if label in UPSTREAM_SUPPORT_LABELS:
		return True
	route = str(item.get("route") or item.get("href") or "").strip()
	if route and is_upstream_support_url(route):
		return True
	action = str(item.get("action") or "").strip().lower()
	if any(
		token in action
		for token in ("frappe.io/support", "support.frappe.io", "frappecloud.com/support", "erpnext.com/support")
	):
		return True
	return False


def is_upstream_docs_or_marketing_item(item: dict | None) -> bool:
	"""Identify upstream documentation, forum, or marketplace promotion rows."""
	if not isinstance(item, dict):
		return False
	route = str(item.get("route") or item.get("href") or "").strip()
	if route and is_upstream_url(route):
		return True
	action = str(item.get("action") or "").strip().lower()
	if any(
		token in action
		for token in (
			"frappe.io",
			"frappeframework.com",
			"erpnext.com",
			"frappecloud.com",
			"github.com/frappe",
		)
	):
		return True
	return False


def normalize_logo_url(value) -> str:
	"""Safely normalize an app_logo_url that may be str, list, tuple, dict, int, or None."""
	if not value:
		return ""
	if isinstance(value, (list, tuple)):
		first = value[0] if value else None
		return first.strip() if isinstance(first, str) else ""
	if isinstance(value, str):
		return value.strip()
	return ""


def sanitize_css_block(css: str | None) -> str:
	"""Prevent premature </style> tag breakout in inline style injection."""
	if not css:
		return ""
	return css.replace("</style", "<\\/style").replace("</STYLE", "<\\/STYLE")
