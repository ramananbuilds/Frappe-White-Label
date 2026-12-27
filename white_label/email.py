from __future__ import annotations

import re

# Rewrites are applied to outgoing system Email Queue HTML text nodes only.
# Incoming customer communications and customer-authored messages are left
# untouched so business data, URLs, and quoted threads stay intact.

import frappe

from white_label.utils.text_replacer import apply_replacements, apply_replacements_html

# Matches Frappe's standard promotional "Sent via ERPNext / Frappe" footer
# (identified strictly by the vendor marketing query parameter so
# customer-authored content and functional auth links are never touched).
_HTML_VIA_FOOTER_TD_RE = re.compile(
	r"<tr\b[^>]*>(?:(?!</tr>).)*?source=via_email_footer(?:(?!</tr>).)*?</tr>",
	re.IGNORECASE | re.DOTALL,
)
_HTML_VIA_FOOTER_DIV_RE = re.compile(
	r"<(?:div|p|span|small)\b[^>]*>[^<]{0,60}?(?:sent\s+via|powered\s+by)?\s*<a\b[^>]*source=via_email_footer[^>]*>.*?</a>\s*</(?:div|p|span|small)>",
	re.IGNORECASE | re.DOTALL,
)
_HTML_VIA_FOOTER_LINK_RE = re.compile(
	r"(?:sent\s+via\s*(?:<[^>]+>\s*)*)?<a\b[^>]*href=[\"'][^\"']*source=via_email_footer[^\"']*[\"'][^>]*>.*?</a>",
	re.IGNORECASE | re.DOTALL,
)
_PLAIN_VIA_FOOTER_RE = re.compile(
	r"(?im)^[ \t]*sent[ \t]+via[ \t]*(?:\r?\n[ \t]*|[ \t]+)(?:erpnext|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk))?|[^\r\n]{1,40})\s*$"
)
# Quoted-printable soft line wrap variant of source=via_email_footer in raw MIME.
_QP_VIA_FOOTER_LINK_RE = re.compile(
	r"(?:sent\s+via\s*)?<a\b[^>]*source=3Dvia_email_footer[^>]*>.*?</a>",
	re.IGNORECASE | re.DOTALL,
)


def strip_standard_email_footer(message: str | None) -> str:
	"""Remove Frappe's promotional `via_email_footer` block while preserving content."""
	if not message:
		return message or ""
	out = message
	has_marker = (
		"via_email_footer" in out.lower()
		or "sent via" in out.lower()
	)
	if not has_marker:
		return out

	if "via_email_footer" in out.lower():
		out = _HTML_VIA_FOOTER_TD_RE.sub("", out)
		out = _HTML_VIA_FOOTER_DIV_RE.sub("", out)
		out = _HTML_VIA_FOOTER_LINK_RE.sub("", out)
		out = _QP_VIA_FOOTER_LINK_RE.sub("", out)

	# Only strip plain-text "Sent via <product>" when it matches Frappe's footer
	# line format and never touch inline customer sentences.
	out = re.sub(
		r"(?im)^[ \t]*sent[ \t]+via[ \t]*\r?\n[ \t]*(?:erpnext|frappe[^\r\n]*|https?://[^\s]*via_email_footer[^\s]*)[ \t]*\r?\n?",
		"",
		out,
	)
	out = re.sub(
		r"(?im)^[ \t]*sent[ \t]+via[ \t]+(?:erpnext|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk))?)[ \t]*\r?\n?",
		"",
		out,
	)
	# Also remove orphaned standalone "Sent via" line directly left after stripping the <a>.
	out = re.sub(r"(?im)^[ \t]*sent[ \t]+via[ \t]*\r?\n?", "", out)
	return out


def _enabled() -> bool:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		return bool(s.enabled and s.text_replacement_enabled and getattr(s, "email_branding_enabled", 1))
	except Exception:
		return False


def _strip_footer_enabled() -> bool:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		return bool(
			s.enabled
			and getattr(s, "email_branding_enabled", 1)
			and getattr(s, "url_policy_enabled", 1)
		)
	except Exception:
		return False


def apply_to_email_queue(doc, method=None) -> None:
	strip_footer = _strip_footer_enabled()
	replace_enabled = _enabled()
	if not strip_footer and not replace_enabled:
		return
	try:
		if doc.message:
			msg = doc.message
			if strip_footer:
				msg = strip_standard_email_footer(msg)
			if replace_enabled:
				msg = apply_replacements_html(msg)
			doc.message = msg
		if replace_enabled:
			if doc.sender:
				# Sender contains "Display Name <addr>". Only rewrite the display.
				doc.sender = _rewrite_sender(doc.sender)
			if hasattr(doc, "subject") and doc.subject:
				doc.subject = apply_replacements(doc.subject)
	except Exception:
		try:
			frappe.log_error(title="white_label.email.apply_to_email_queue failed")
		except Exception:
			pass


def apply_to_communication(doc, method=None) -> None:
	if not _enabled():
		return
	# Never alter incoming customer emails or explicit user-authored communications.
	if getattr(doc, "sent_or_received", None) == "Received":
		return
	if getattr(doc, "communication_medium", None) in ("Email", "Chat", "Phone"):
		return
	try:
		if doc.subject:
			doc.subject = apply_replacements(doc.subject)
		if doc.content:
			doc.content = apply_replacements_html(doc.content)
	except Exception:
		try:
			frappe.log_error(title="white_label.email.apply_to_communication failed")
		except Exception:
			pass


def _rewrite_sender(sender: str) -> str:
	if "<" not in sender:
		return sender
	display, _, rest = sender.partition("<")
	new_display = apply_replacements(display).rstrip()
	if new_display and not new_display.endswith(" "):
		new_display = new_display + " "
	return f"{new_display}<{rest}"
