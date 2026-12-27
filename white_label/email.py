from __future__ import annotations

# Rewrites are applied to outgoing system Email Queue HTML text nodes only.
# Incoming customer communications and customer-authored messages are left
# untouched so business data, URLs, and quoted threads stay intact.

import frappe

from white_label.utils.text_replacer import apply_replacements, apply_replacements_html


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
			doc.message = apply_replacements_html(doc.message)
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
		frappe.log_error(title="white_label.email.apply_to_communication failed")


def _rewrite_sender(sender: str) -> str:
	if "<" not in sender:
		return sender
	display, _, rest = sender.partition("<")
	new_display = apply_replacements(display).rstrip()
	if new_display and not new_display.endswith(" "):
		new_display = new_display + " "
	return f"{new_display}<{rest}"
