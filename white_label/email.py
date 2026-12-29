from __future__ import annotations

import email
import email.encoders
import email.message
import re

# Rewrites are applied to outgoing system Email Queue MIME text parts only.
# Incoming customer communications and customer-authored messages are left
# untouched so business data, URLs, and quoted threads stay intact.

import frappe

from white_label.utils.text_replacer import _apply_rules_safely, _compiled_rules, apply_replacements

# Generated email chrome classes whose text nodes belong to application templates
# rather than customer-authored prose.
_BRANDING_CONTAINER_CLASSES = frozenset({
	"email-header",
	"email-header-title",
	"email-footer",
	"email-footer-container",
	"default-mail-footer",
	"brand-name",
	"header-title",
	"powered-by",
	"wl-brand",
})
_PROTECTED_EMAIL_CLASSES = frozenset({
	"mail-content",
	"comment-box",
	"ql-editor",
	"gmail_quote",
	"frappe-quote",
})
_PROTECTED_EMAIL_TAGS = frozenset({
	"script", "style", "noscript", "textarea", "input", "select", "option", "code", "pre", "blockquote",
})
# Exact standalone system-generated greeting / boilerplate lines.
# Anchored to the ENTIRE trimmed text node / line so mid-sentence customer prose
# or quoted mentions (e.g. `Our training includes “Welcome to ERPNext” and
# “Reset your Frappe password”.`) are NEVER modified.
_STANDALONE_BOILERPLATE_RE = re.compile(
	r"^\s*(?:"
	r"Welcome\s+to\s+(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)|"
	r"Log\s+in\s+to\s+(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)|"
	r"Sign\s+in\s+to\s+(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)|"
	r"Your\s+(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)\s+account(?:\s+is\s+ready)?|"
	r"Reset\s+your\s+(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)\s+password|"
	r"(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)\s+(?:Notification|System\s+Notification|Account)"
	r")\s*[.!:]?\s*$",
	re.IGNORECASE,
)


def _rewrite_boilerplate_only(text: str, rules: list[tuple[re.Pattern[str], str]]) -> str:
	"""Rewrite vendor names ONLY when the entire trimmed line/node is standalone system boilerplate.

	Leaves mid-sentence prose, quoted phrases (straight or curly quotes), and customer notes untouched.
	"""
	if not text or not rules:
		return text
	# Preserve line endings when checking plain-text blocks line by line.
	lines = text.splitlines(keepends=True)
	changed = False
	out: list[str] = []
	for line in lines:
		stripped = line.strip()
		if stripped and stripped[0] not in ('"', "'", "\u201c", "\u2018") and _STANDALONE_BOILERPLATE_RE.match(stripped):
			rewritten = _apply_rules_safely(line, rules)
			if rewritten != line:
				changed = True
			out.append(rewritten)
		else:
			out.append(line)
	return "".join(out) if changed else text


def _is_customer_authored_email_queue(doc) -> bool:
	"""Return True when an Email Queue row originates from a user/customer Communication."""
	if getattr(doc, "communication", None):
		return True
	ref_dt = (getattr(doc, "reference_doctype", None) or "").strip()
	return ref_dt == "Communication"


def _rewrite_generated_email_html(markup: str) -> str:
	"""Rewrite branding ONLY inside generated chrome tags/classes and exact boilerplate phrases.

	Preserves customer-authored email prose (e.g. mentions of ERPNext, Frappe, Frappe CRM,
	Frappe Helpdesk), quoted replies (<blockquote>), legal notices, URLs, emails, and tokens.
	"""
	if not markup:
		return markup
	rules = _compiled_rules()
	if not rules:
		return markup

	from html.parser import HTMLParser

	class _EmailBrandingRewriter(HTMLParser):
		def __init__(self):
			super().__init__(convert_charrefs=False)
			self._skip_stack: list[str] = []
			self._brand_stack: list[str] = []
			self._parts: list[str] = []

		def _classes(self, attrs) -> set[str]:
			for k, v in attrs or []:
				if (k or "").lower() == "class" and v:
					return {c.strip().lower() for c in str(v).split() if c.strip()}
			return set()

		def _is_skip(self, tag: str, attrs) -> bool:
			t = tag.lower()
			if t in _PROTECTED_EMAIL_TAGS:
				return True
			classes = self._classes(attrs)
			if classes & _PROTECTED_EMAIL_CLASSES:
				return True
			for k, v in attrs or []:
				kl = (k or "").lower()
				if kl in ("data-wl-skip", "data-wl-legal"):
					return True
				if kl == "contenteditable" and (v is None or str(v).lower() in ("", "true", "plaintext-only")):
					return True
			return False

		def _is_brand_chrome(self, tag: str, attrs) -> bool:
			t = tag.lower()
			if t in ("title", "h1", "h2"):
				# Rewrite titles freely; h1/h2 only if boilerplate or marked, handled below for headings
				if t == "title":
					return True
			classes = self._classes(attrs)
			if classes & _BRANDING_CONTAINER_CLASSES:
				return True
			for k, _ in attrs or []:
				if (k or "").lower() == "data-wl-brand":
					return True
			return False

		def handle_starttag(self, tag: str, attrs):
			t = tag.lower()
			if self._skip_stack or self._is_skip(t, attrs):
				self._skip_stack.append(t)
			elif self._brand_stack or self._is_brand_chrome(t, attrs):
				self._brand_stack.append(t)
			self._parts.append(self.get_starttag_text() or f"<{tag}>")

		def handle_startendtag(self, tag: str, attrs):
			self._parts.append(self.get_starttag_text() or f"<{tag}/>")

		def handle_endtag(self, tag: str):
			t = tag.lower()
			if self._skip_stack:
				if self._skip_stack[-1] == t:
					self._skip_stack.pop()
				elif t in self._skip_stack:
					while self._skip_stack and self._skip_stack.pop() != t:
						pass
			elif self._brand_stack:
				if self._brand_stack[-1] == t:
					self._brand_stack.pop()
				elif t in self._brand_stack:
					while self._brand_stack and self._brand_stack.pop() != t:
						pass
			self._parts.append(f"</{tag}>")

		def handle_data(self, data: str):
			if not self._skip_stack and data:
				if self._brand_stack:
					data = _apply_rules_safely(data, rules)
				else:
					data = _rewrite_boilerplate_only(data, rules)
			self._parts.append(data)

		def handle_entityref(self, name: str):
			self._parts.append(f"&{name};")

		def handle_charref(self, name: str):
			self._parts.append(f"&#{name};")

		def handle_comment(self, data: str):
			self._parts.append(f"<!--{data}-->")

		def handle_decl(self, decl: str):
			self._parts.append(f"<!{decl}>")

		def handle_pi(self, data: str):
			self._parts.append(f"<?{data}>")

		def unknown_decl(self, data: str):
			self._parts.append(f"<![{data}]>")

		def get_html(self) -> str:
			return "".join(self._parts)

	try:
		rw = _EmailBrandingRewriter()
		rw.feed(markup)
		rw.close()
		return rw.get_html()
	except Exception:
		return markup


def _rewrite_generated_email_plain(text: str) -> str:
	"""Rewrite branding ONLY in exact system-generated boilerplate phrases for plain-text email."""
	if not text:
		return text
	rules = _compiled_rules()
	if not rules:
		return text
	return _rewrite_boilerplate_only(text, rules)


def _rewrite_generated_email_subject(subject: str) -> str:
	"""Rewrite branding ONLY in trusted system-generated subjects without altering customer prose."""
	if not subject:
		return subject
	rules = _compiled_rules()
	if not rules:
		return subject
	stripped = subject.strip()
	if not stripped or stripped[0] in ('"', "'", "\u201c", "\u2018"):
		return subject
	# Standalone generated subject matching exact system notification pattern.
	if _STANDALONE_BOILERPLATE_RE.match(stripped):
		return _apply_rules_safely(subject, rules)
	# Exact leading vendor prefix ("ERPNext: Daily Digest" or "ERPNext Notification - ...").
	m = re.match(
		r"^(\s*(?:Frappe(?:\s+(?:Framework|Cloud|HR|CRM|Helpdesk|Wiki|Insights|Raven|Learning|LMS|Lending))?|ERPNext|Raven)(?:\s+(?:Notification|System\s+Notification|Account))?\s*[:|\-–—]\s*)(.*)$",
		subject,
		re.IGNORECASE,
	)
	if m:
		return _apply_rules_safely(m.group(1), rules) + m.group(2)
	return subject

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
	if "via_email_footer" not in low and "via_em" not in low and "default-mail-footer" not in low and "sent via" not in low and "powered by" not in low:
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
		r"<(?:div|p|span|small|footer|td)\b[^>]*>\s*(?:sent\s+via|powered\s+by)\s+(?:erpnext|raven|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk|wiki|insights|raven|learning|lms|lending))?)\s*[.!]?\s*</(?:div|p|span|small|footer|td)>\s*",
		"",
		out,
		flags=re.IGNORECASE,
	)
	out = re.sub(
		r"(?im)^[ \t]*(?:sent[ \t]+via|powered[ \t]+by)[ \t]+(?:erpnext|raven|frappe(?:\s+(?:framework|cloud|hr|crm|helpdesk|wiki|insights|raven|learning|lms|lending))?)(?:[ \t]*\(\s*https?://[^\s)]*via_email_footer[^\s)]*\s*\))?[ \t]*[.!]?[ \t]*\r?\n?",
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
		updated = _rewrite_generated_email_html(updated) if ct == "text/html" else _rewrite_generated_email_plain(updated)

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
		return _rewrite_generated_email_html(out) if replace_enabled else out

	try:
		msg = email.message_from_string(raw)
	except Exception:
		out = strip_standard_email_footer(raw) if strip_footer else raw
		if email_logo:
			out = _rewrite_email_logo(out, email_logo)
		return _rewrite_generated_email_html(out) if replace_enabled else out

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
	r'(<img\b[^>]*\bsrc=["\'])(?:https?://[^"\']+)?/assets/(?:frappe|erpnext|hrms|crm|helpdesk|insights|raven|lms|lending|wiki)/[^"\']*(?:logo|favicon|framework|desk|learning)[^"\']*(["\'])',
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
	is_customer_authored = _is_customer_authored_email_queue(doc)
	if not strip_footer and not replace_enabled and not email_logo:
		return
	try:
		if doc.message:
			doc.message = _transform_mime_message(
				doc.message,
				strip_footer=strip_footer,
				replace_enabled=(replace_enabled and not is_customer_authored),
				email_logo=email_logo,
			)
		if replace_enabled:
			if doc.sender:
				# Sender contains "Display Name <addr>". Only rewrite the display.
				doc.sender = _rewrite_sender(doc.sender)
			if not is_customer_authored and hasattr(doc, "subject") and doc.subject:
				doc.subject = _rewrite_generated_email_subject(doc.subject)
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
			doc.subject = _rewrite_generated_email_subject(doc.subject)
		if doc.content:
			doc.content = _rewrite_generated_email_html(doc.content)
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
