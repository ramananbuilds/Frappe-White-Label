from __future__ import annotations

import re

import frappe

from white_label.utils.text_replacer import apply_replacements_html

# By the time after_request runs, a PDF is already a binary blob. We intercept
# at the HTML stage in frappe.utils.pdf.get_pdf for PDFs, and use Frappe's
# sanctioned `override_whitelisted_methods` hook for printview HTTP requests
# so permission checks, guest restrictions, and allowed HTTP methods stay
# completely intact without modifying private Frappe registries.

_PATCHED = False


def install_once(*args, **kwargs) -> None:
	global _PATCHED
	if _PATCHED:
		return
	try:
		_install_pdf_patch()
		_PATCHED = True
	except Exception:
		frappe.log_error(title="white_label.print_overrides.install_once failed")


def _enabled() -> bool:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		return bool(s.enabled and s.text_replacement_enabled and getattr(s, "pdf_branding_enabled", 1))
	except Exception:
		return False


_UPSTREAM_PRINT_LOGO_RE = re.compile(
	r'(<img\b[^>]*\bsrc=["\'])(?:https?://[^"\']+)?/assets/(?:frappe|erpnext|hrms|crm|helpdesk|insights|raven|lms|lending|wiki)/[^"\']*(?:logo|framework|learning)[^"\']*(["\'])',
	re.IGNORECASE,
)


def _print_logo_url() -> str | None:
	try:
		from white_label.utils.assets import safe_public_asset_url

		s = frappe.get_cached_doc("White Label Settings")
		if not s.enabled or not getattr(s, "pdf_branding_enabled", 1):
			return None
		return safe_public_asset_url(getattr(s, "print_logo", None)) or safe_public_asset_url(getattr(s, "global_logo", None))
	except Exception:
		return None


_POWERED_BY_HTML_BLOCK_RE = re.compile(
	r"<(?:div|p|span|small|footer|td)\b[^>]*>\s*(?:powered\s+by|built\s+(?:with|on))\s+"
	r"(?:<a\b[^>]*>)?\s*(?:erpnext|raven|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk|wiki|insights|raven|learning|lms|lending))?)\s*(?:</a>)?\s*[.!]?\s*"
	r"</(?:div|p|span|small|footer|td)>\s*",
	re.IGNORECASE,
)


def strip_powered_by_footer(markup: str | None) -> str:
	"""Remove standalone generated 'Powered by Frappe/ERPNext' print footers before branding replacement."""
	if not markup:
		return markup or ""
	low = markup.lower()
	if "powered by" not in low and "built with" not in low and "built on" not in low:
		return markup
	return _POWERED_BY_HTML_BLOCK_RE.sub("", markup)


def _hide_powered_by() -> bool:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		return bool(s.enabled and getattr(s, "hide_powered_by", 1))
	except Exception:
		return True


def _apply_print_branding(html: str) -> str:
	if not html:
		return html
	out = html
	if _hide_powered_by():
		out = strip_powered_by_footer(out)
	out = apply_replacements_html(out)
	if print_logo := _print_logo_url():
		out = _UPSTREAM_PRINT_LOGO_RE.sub(rf"\g<1>{print_logo}\g<2>", out)
	return out


def _install_pdf_patch() -> None:
	import frappe.utils.pdf as pdfmod

	if getattr(pdfmod, "_wl_wrapped", False):
		return
	original = pdfmod.get_pdf

	def wrapped(html, options=None, output=None):
		try:
			if _enabled() and html:
				html = _apply_print_branding(html)
		except Exception:
			frappe.log_error(title="white_label.print_overrides.get_pdf_wrapper failed")
		return original(html, options=options, output=output)

	wrapped.__wrapped__ = original  # type: ignore[attr-defined]
	pdfmod.get_pdf = wrapped
	pdfmod._wl_wrapped = True


def _install_printview_patch() -> None:
	"""Retained as a safe no-op for coexistence with agency_core.print_fix.

	Print preview branding is registered via `override_whitelisted_methods`
	in hooks.py pointing at `white_label.print_overrides.get_html_and_style`,
	so monkeypatching frappe.www.printview.get_html_and_style is no longer
	needed and would risk dropping it from Frappe's whitelist set.
	"""
	return


@frappe.whitelist()
def get_html_and_style(
	doc: str | dict,
	name: str | None = None,
	print_format: str | None = None,
	no_letterhead: bool | None = None,
	letterhead: str | None = None,
	trigger_print: bool = False,
	style: str | None = None,
	settings: str | dict | None = None,
) -> dict[str, str | None]:
	"""Sanctioned override for frappe.www.printview.get_html_and_style.

	Delegates permission checks, document loading, and rendering to the
	upstream implementation, then applies HTML-safe text replacements to the
	rendered preview markup when enabled.
	"""
	from frappe.www.printview import get_html_and_style as upstream_get_html_and_style

	result = upstream_get_html_and_style(
		doc=doc,
		name=name,
		print_format=print_format,
		no_letterhead=no_letterhead,
		letterhead=letterhead,
		trigger_print=trigger_print,
		style=style,
		settings=settings,
	)

	if isinstance(result, dict) and result.get("html") and not getattr(frappe.local, "_wl_printview_applied", False):
		try:
			if _enabled():
				result["html"] = _apply_print_branding(result["html"])
				frappe.local._wl_printview_applied = True
		except Exception:
			frappe.log_error(title="white_label.print_overrides.get_html_and_style failed")

	return result
