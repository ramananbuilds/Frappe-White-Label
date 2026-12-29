"""Whitelisted System Manager APIs for versioned branding profile import/export."""
from __future__ import annotations

import base64
import json

import frappe

from white_label.profiles import (
	apply_profile,
	export_profile,
	preview_profile,
	rollback_profile,
	validate_profile,
)


def _decode_source(profile_payload: str | dict, *, is_base64_zip: bool = False) -> bytes | dict:
	if isinstance(profile_payload, dict):
		return profile_payload
	if not isinstance(profile_payload, str):
		raise ValueError("profile_payload must be a JSON string, dict, or base64-encoded ZIP.")
	if is_base64_zip:
		return base64.b64decode(profile_payload.encode("ascii"))
	return json.loads(profile_payload)


@frappe.whitelist(methods=["POST"])
def export_branding_profile(profile_id: str = "exported-profile", profile_name: str | None = None, description: str = "") -> dict:
	frappe.only_for("System Manager")
	data = export_profile(profile_id=profile_id, profile_name=profile_name, description=description)
	return {
		"filename": f"{profile_id}.zip",
		"content_type": "application/zip",
		"base64_zip": base64.b64encode(data).decode("ascii"),
		"size_bytes": len(data),
	}


@frappe.whitelist(methods=["POST"])
def validate_branding_profile(profile_payload: str | dict, is_base64_zip: int | bool = 0) -> dict:
	frappe.only_for("System Manager")
	src = _decode_source(profile_payload, is_base64_zip=bool(int(is_base64_zip)))
	return validate_profile(src)


@frappe.whitelist(methods=["POST"])
def preview_branding_profile(profile_payload: str | dict, is_base64_zip: int | bool = 0, preserve_overrides: int | bool = 1) -> dict:
	frappe.only_for("System Manager")
	src = _decode_source(profile_payload, is_base64_zip=bool(int(is_base64_zip)))
	return preview_profile(src, preserve_overrides=bool(int(preserve_overrides)))


@frappe.whitelist(methods=["POST"])
def apply_branding_profile(profile_payload: str | dict, is_base64_zip: int | bool = 0, preserve_overrides: int | bool = 1) -> dict:
	frappe.only_for("System Manager")
	src = _decode_source(profile_payload, is_base64_zip=bool(int(is_base64_zip)))
	return apply_profile(src, preserve_overrides=bool(int(preserve_overrides)))


@frappe.whitelist(methods=["POST"])
def rollback_branding_profile() -> dict:
	frappe.only_for("System Manager")
	return rollback_profile()
