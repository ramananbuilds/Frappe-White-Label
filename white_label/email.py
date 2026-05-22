from __future__ import annotations

# Rewrites are applied on the document, not on the SMTP payload, so the
# stored Email Queue / Communication record matches what the recipient sees.
# That keeps search, audits and reply threads consistent.


import frappe

from white_label.utils.text_replacer import apply_replacements


def _enabled() -> bool:
	try:
		s = frappe.get_cached_doc("White Label Settings")
		return bool(s.enabled and s.text_replacement_enabled and getattr(s, "email_branding_enabled", 1))
	except Exception:
		return False


def apply_to_email_queue(doc, method=None) -> None:
	if not _enabled():
		return
	try:
		if doc.message:
			doc.message = apply_replacements(doc.message)
		if doc.sender:
			# Sender contains "Display Name <addr>". Only rewrite the display.
			doc.sender = _rewrite_sender(doc.sender)
		if hasattr(doc, "subject") and doc.subject:
			doc.subject = apply_replacements(doc.subject)
	except Exception:
		frappe.log_error(title="white_label.email.apply_to_email_queue failed")


def apply_to_communication(doc, method=None) -> None:
	if not _enabled():
		return
	try:
		if doc.subject:
			doc.subject = apply_replacements(doc.subject)
		if doc.content:
			doc.content = apply_replacements(doc.content)
	except Exception:
		frappe.log_error(title="white_label.email.apply_to_communication failed")


def _rewrite_sender(sender: str) -> str:
	if "<" not in sender:
		return sender
	display, _, rest = sender.partition("<")
	new_display = apply_replacements(display).rstrip()
	if new_display and not new_display.endswith(" "):
		new_display = new_display + " "
	return f"{new_display}<{rest}"
