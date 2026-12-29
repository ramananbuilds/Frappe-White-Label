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

	# Strip plain-text "Sent via\nERPNext" / "Sent via Frappe", bare via_email_footer URL lines,
	# and stray empty parentheses left behind when HTML links are flattened to text/plain.
	out = re.sub(
		r"(?im)^[ \t]*sent[ \t]+via[ \t]*\r?\n[ \t]*(?:erpnext|frappe[^\r\n]*|https?://[^\s]*via_email_footer[^\s]*)[ \t]*\r?\n?",
		"",
		out,
	)
	# Remove standalone generated promotional blocks ("<p>Sent via Frappe</p>",
	# "<small>Powered by ERPNext</small>", etc.) BEFORE generic text replacement runs,
	# while preserving mid-sentence customer-authored prose.
	out = re.sub(
		r"<(?:div|p|span|small|footer|td)\b[^>]*>\s*(?:sent\s+via|powered\s+by)\s+(?:erpnext|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk|wiki))?)\s*[.!]?\s*</(?:div|p|span|small|footer|td)>\s*",
		"",
		out,
		flags=re.IGNORECASE,
	)
	out = re.sub(
		r"(?im)^[ \t]*(?:sent[ \t]+via|powered[ \t]+by)[ \t]+(?:erpnext|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk|wiki))?)(?:[ \t]*\(\s*https?://[^\s)]*via_email_footer[^\s)]*\s*\))?[ \t]*[.!]?[ \t]*\r?\n?",
		"",
		out,
	)
	out = re.sub(r"(?im)^[ \t]*sent[ \t]+via[ \t]*\r?\n?", "", out)
	# Remove empty / dangling lone "(" lines produced strictly after stripping a promotional footer.
	out = re.sub(r"(?m)^[ \t]*\(\s*\)[ \t]*\r?\n?", "", out)
	out = re.sub(r"(?m)^[ \t]*\([ \t]*\r?\n?", "", out)
	return out


def _is_protected_attachment_or_embedded(part: email.message.Message) -> bool:
	"""Return True for any attachment, inline asset, named part, or embedded message."""
	ct = (part.get_content_type() or "").lower()
	if ct.startswith(("message/", "application/", "image/", "audio/", "video/", "font/")):
		return True
	disp = (part.get_content_disposition() or "").lower()
	if disp == "attachment":
		return True
	if part.get_filename():
		return True
	if part.get_param("name", header="Content-Type"):
		return True
	if part.get("Content-ID"):
		return True
	return False


def _is_protected_multipart(part: email.message.Message) -> bool:
	"""Return True for signed/encrypted containers whose bytes must never be altered."""
	ct = (part.get_content_type() or "").lower()
	return ct in ("multipart/signed", "multipart/encrypted", "multipart/report")


def _transform_mime_part(
	part: email.message.Message,
	*,
	strip_footer: bool,
	replace_enabled: bool,
	email_logo: str | None = None,
) -> bool:
	"""Recursively rewrite ONLY intended outgoing email body parts.

	Preserves attachments (text/html/binary/inline), embedded messages,
	signed/encrypted subtrees, filenames, Content-IDs, and original encodings
	byte-for-byte.
	"""
	if _is_protected_attachment_or_embedded(part) or _is_protected_multipart(part):
		return False

	if part.is_multipart():
		payload = part.get_payload()
		if not isinstance(payload, list):
			return False
		changed = False
		for child in payload:
			if isinstance(child, email.message.Message):
				if _transform_mime_part(
					child,
					strip_footer=strip_footer,
					replace_enabled=replace_enabled,
					email_logo=email_logo,
				):
					changed = True
		return changed

	ct = (part.get_content_type() or "").lower()
	if ct not in ("text/plain", "text/html"):
		return False

	payload_bytes = part.get_payload(decode=True)
	if payload_bytes is None:
		return False
	charset = part.get_content_charset() or "utf-8"
	try:
		text = payload_bytes.decode(charset, errors="replace")
	except LookupError:
		charset = "utf-8"
		text = payload_bytes.decode("utf-8", errors="replace")

	updated = text
	if strip_footer:
		updated = strip_standard_email_footer(updated)
	if email_logo and ct == "text/html":
		updated = _rewrite_email_logo(updated, email_logo)
	if replace_enabled:
		updated = apply_replacements_html(updated) if ct == "text/html" else apply_replacements(updated)

	if updated == text:
		return False

	orig_cte = (part.get("Content-Transfer-Encoding") or "").lower()
	del part["Content-Transfer-Encoding"]
	part.set_payload(updated.encode(charset))
	if orig_cte == "base64":
		email.encoders.encode_base64(part)
	else:
		email.encoders.encode_quopri(part)
	return True


def _transform_mime_message(raw: str, *, strip_footer: bool, replace_enabled: bool, email_logo: str | None = None) -> str:
	"""Decode MIME body parts only; preserve attachments, inline parts, and signed subtrees byte-for-byte."""
	if "\n\n" not in raw and "\r\n\r\n" not in raw:
		out = strip_standard_email_footer(raw) if strip_footer else raw
		if email_logo:
			out = _rewrite_email_logo(out, email_logo)
		return apply_replacements_html(out) if replace_enabled else out

	try:
		msg = email.message_from_string(raw)
	except Exception:
		out = strip_standard_email_footer(raw) if strip_footer else raw
		if email_logo:
			out = _rewrite_email_logo(out, email_logo)
		return apply_replacements_html(out) if replace_enabled else out

	if not _transform_mime_part(
		msg,
		strip_footer=strip_footer,
		replace_enabled=replace_enabled,
		email_logo=email_logo,
	):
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


def _email_logo_url() -> str | None:
	try:
		from white_label.utils.assets import safe_public_asset_url

		s = frappe.get_cached_doc("White Label Settings")
		if not s.enabled or not getattr(s, "email_branding_enabled", 1):
			return None
		logo = safe_public_asset_url(getattr(s, "email_logo", None)) or safe_public_asset_url(getattr(s, "global_logo", None))
		if logo and logo.startswith("/"):
			try:
				from frappe.utils import get_url

				return get_url(logo)
			except Exception:
				return logo
		return logo
	except Exception:
		return None


_UPSTREAM_EMAIL_LOGO_RE = re.compile(
	r'(<img\b[^>]*\bsrc=["\'])(?:https?://[^"\']+)?/assets/(?:frappe|erpnext|hrms|crm|helpdesk)/[^"\']*(?:logo|favicon|framework|desk)[^"\']*(["\'])',
	re.IGNORECASE,
)


def _rewrite_email_logo(markup: str, logo_url: str | None) -> str:
	if not logo_url or not markup or "<img" not in markup.lower():
		return markup
	return _UPSTREAM_EMAIL_LOGO_RE.sub(rf"\g<1>{logo_url}\g<2>", markup)


def apply_to_email_queue(doc, method=None) -> None:
	strip_footer = _strip_footer_enabled()
	replace_enabled = _enabled()
	email_logo = _email_logo_url()
	if not strip_footer and not replace_enabled and not email_logo:
		return
	try:
		if doc.message:
			doc.message = _transform_mime_message(
				doc.message,
				strip_footer=strip_footer,
				replace_enabled=replace_enabled,
				email_logo=email_logo,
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
