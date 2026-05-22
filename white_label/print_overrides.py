from __future__ import annotations

import frappe

from white_label.utils.text_replacer import apply_replacements

# By the time after_request runs, the PDF is already a binary blob. We have
# to intercept at the HTML stage, which is what frappe.utils.pdf.get_pdf
# takes as input. Wrapping it once per worker keeps the change local.

_PATCHED = False
_FLAG = "_wl_pdf_patched"


def install_once(*args, **kwargs) -> None:
	global _PATCHED
	if _PATCHED or getattr(frappe.local, _FLAG, False):
		return
	try:
		_install_pdf_patch()
		_install_printview_patch()
		_PATCHED = True
		frappe.local.__setattr__(_FLAG, True)
	except Exception:
		frappe.log_error(title="white_label.print_overrides.install_once failed")


def _enabled() -> bool:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		return bool(s.enabled and s.text_replacement_enabled and getattr(s, "pdf_branding_enabled", 1))
	except Exception:
		return False


def _install_pdf_patch() -> None:
	import frappe.utils.pdf as pdfmod

	if getattr(pdfmod, "_wl_wrapped", False):
		return
	original = pdfmod.get_pdf

	def wrapped(html, options=None, output=None):
		try:
			if _enabled() and html:
				html = apply_replacements(html)
		except Exception:
			frappe.log_error(title="white_label.print_overrides.get_pdf_wrapper failed")
		return original(html, options=options, output=output)

	wrapped.__wrapped__ = original  # type: ignore[attr-defined]
	pdfmod.get_pdf = wrapped
	pdfmod._wl_wrapped = True


def _install_printview_patch() -> None:
	# Headless conversions sometimes grab the print preview before the
	# client text replacer has had a chance to mutate it. Apply server-side
	# so the rebrand is baked into the HTML returned to the browser.
	try:
		import frappe.www.printview as pv
	except Exception:
		return

	if getattr(pv, "_wl_wrapped", False):
		return
	if not hasattr(pv, "get_html_and_style"):
		return

	original = pv.get_html_and_style

	def wrapped(*args, **kwargs):
		result = original(*args, **kwargs)
		try:
			if _enabled() and isinstance(result, dict) and result.get("html"):
				result["html"] = apply_replacements(result["html"])
		except Exception:
			frappe.log_error(title="white_label.print_overrides.printview_wrapper failed")
		return result

	wrapped.__wrapped__ = original  # type: ignore[attr-defined]
	pv.get_html_and_style = wrapped
	pv._wl_wrapped = True
