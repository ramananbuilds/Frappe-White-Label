from __future__ import annotations

import frappe

from white_label.boot import _get_bootinfo_payload, clear_cache


@frappe.whitelist(allow_guest=True)
def get_config() -> dict:
	# Public on purpose. The payload is the same data the client would
	# read from frappe.boot, and the SPAs need it before authentication.
	return _get_bootinfo_payload()


@frappe.whitelist()
def clear() -> None:
	frappe.only_for("System Manager")
	clear_cache()
