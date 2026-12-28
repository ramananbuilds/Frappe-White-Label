from __future__ import annotations

import email
import email.encoders
import email.message
import re

# Rewrites are applied to outgoing system Email Queue MIME text parts only.
# Incoming customer communications and customer-authored messages are left
# untouched so business data, URLs, and quoted threads stay intact.

import frappe

from white_label.utils.text_replacer import apply_replacements, apply_replacements_html

# ERPNext injects `<div class="default-mail-footer">...source=via_email_footer...</div>`
# via hooks even when System Settings.disable_standard_email_footer = 1.
# We match strictly on the promotional footer marker so customer-authored
# content, functional authentication links, and legal notices stay intact.
_DEFAULT_FOOTER_DIV_RE = re.compile(
	r"<div\b[^>]*class=[\"'][^\"']*default-mail-footer[^\"']*[\"'][^>]*>.*?</div>\s*</div>\s*</div>"
	r"|<div\b[^>]*class=[\"'][^\"']*default-mail-footer[^\"']*[\"'][^>]*>(?:(?!<!--).)*?source=via_email_footer.*?</div>",
	re.IGNORECASE | re.DOTALL,
)
_HTML_VIA_FOOTER_TR_RE = re.compile(
	r"<tr\b[^>]*>(?:(?!</tr>).)*?source=via_email_footer(?:(?!</tr>).)*?</tr>",
	re.IGNORECASE | re.DOTALL,
)
_HTML_VIA_FOOTER_BLOCK_RE = re.compile(
	r"<(?:div|p|span|small)\b[^>]*>\s*(?:sent\s+via|powered\s+by)?\s*<a\b[^>]*source=via_email_footer[^>]*>.*?</a>\s*</(?:div|p|span|small)>",
	re.IGNORECASE | re.DOTALL,
)
_HTML_VIA_FOOTER_LINK_RE = re.compile(
	r"(?:sent\s+via\s*(?:<[^>]+>\s*)*)?<a\b[^>]*href=[\"'][^\"']*source=via_email_footer[^\"']*[\"'][^>]*>.*?</a>",
	re.IGNORECASE | re.DOTALL,
)
_QP_VIA_FOOTER_LINK_RE = re.compile(
	r"(?:sent\s+via\s*)?<a\b[^>]*source=3Dvia_em(?:=\r?\n)?ail_footer[^>]*>.*?</a>",
	re.IGNORECASE | re.DOTALL,
)


def strip_standard_email_footer(message: str | None) -> str:
	"""Remove Frappe/ERPNext's promotional `via_email_footer` block while preserving content."""
	if not message:
		return message or ""
	out = message
	low = out.lower()
	if "via_email_footer" not in low and "via_em" not in low and "default-mail-footer" not in low and "sent via" not in low:
		return out

	if "default-mail-footer" in low and ("via_email_footer" in low or "frappe.io" in low or "erpnext.com" in low):
		# Strip the innermost default-mail-footer div (ERPNext wraps it with one nested div + span).
		def _drop_default_footer(m: re.Match) -> str:
			chunk = m.group(0).lower()
			return "" if ("via_email_footer" in chunk or "frappe.io" in chunk or "erpnext.com" in chunk) else m.group(0)

		out = re.sub(
			r"<!--\s*default_mail_footer\s*-->\s*<div\b[^>]*class=[\"'][^\"']*default-mail-footer[^\"']*[\"'][^>]*>.*?</span>\s*</div>\s*</div>",
			_drop_default_footer,
			out,
			flags=re.IGNORECASE | re.DOTALL,
		)
		out = _DEFAULT_FOOTER_DIV_RE.sub(_drop_default_footer, out)

	if "via_email_footer" in out.lower():
		out = _HTML_VIA_FOOTER_TR_RE.sub("", out)
		out = _HTML_VIA_FOOTER_BLOCK_RE.sub("", out)
		out = _HTML_VIA_FOOTER_LINK_RE.sub("", out)
	if "via_em" in out.lower():
		out = _QP_VIA_FOOTER_LINK_RE.sub("", out)

	# Strip plain-text "Sent via\nERPNext" / "Sent via Frappe" and bare via_email_footer URL lines.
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
	out = re.sub(r"(?im)https?://[^\s<>\"']*source=via_email_footer[^\s<>\"']*", "", out)
	out = re.sub(r"(?im)^[ \t]*sent[ \t]+via[ \t]*\r?\n?", "", out)
	return out


def _transform_mime_message(raw: str, *, strip_footer: bool, replace_enabled: bool) -> str:
	"""Decode MIME text/plain and text/html parts (handles quoted-printable/base64 wraps)."""
	if "\n\n" not in raw and "\r\n\r\n" not in raw:
		out = strip_standard_email_footer(raw) if strip_footer else raw
		return apply_replacements_html(out) if replace_enabled else out

	try:
		msg = email.message_from_string(raw)
	except Exception:
		out = strip_standard_email_footer(raw) if strip_footer else raw
		return apply_replacements_html(out) if replace_enabled else out

	if not msg.is_multipart() and msg.get_content_type() not in ("text/plain", "text/html"):
		return raw

	changed = False
	for part in msg.walk():
		if part.is_multipart():
			continue
		ct = part.get_content_type()
		if ct not in ("text/plain", "text/html"):
			continue
		payload_bytes = part.get_payload(decode=True)
		if payload_bytes is None:
			continue
		charset = part.get_content_charset() or "utf-8"
		try:
			text = payload_bytes.decode(charset, errors="replace")
		except LookupError:
			charset = "utf-8"
			text = payload_bytes.decode("utf-8", errors="replace")

		updated = text
		if strip_footer:
			updated = strip_standard_email_footer(updated)
		if replace_enabled:
			updated = apply_replacements_html(updated) if ct == "text/html" else apply_replacements(updated)

		if updated != text:
			orig_cte = (part.get("Content-Transfer-Encoding") or "").lower()
			del part["Content-Transfer-Encoding"]
			part.set_payload(updated.encode(charset))
			if orig_cte == "base64":
				email.encoders.encode_base64(part)
			else:
				email.encoders.encode_quopri(part)
			changed = True

	if not changed:
		return raw

	# Preserve CRLF line endings when original message used CRLF.
	serialized = msg.as_string()
	if "\r\n" in raw and "\r\n" not in serialized:
		serialized = serialized.replace("\n", "\r\n")
	return serialized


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
			doc.message = _transform_mime_message(
				doc.message,
				strip_footer=strip_footer,
				replace_enabled=replace_enabled,
			)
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
