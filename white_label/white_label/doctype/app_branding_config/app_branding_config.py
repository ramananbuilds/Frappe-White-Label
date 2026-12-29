import frappe
from frappe.model.document import Document


class AppBrandingConfig(Document):
	def validate(self):
		from white_label.utils.assets import is_private_file_url, is_safe_asset_url, is_svg_url

		if self.app_name and self.app_name not in frappe.get_installed_apps():
			frappe.throw(
				f"App '{self.app_name}' is not installed on this site. "
				"Only installed apps can have branding configuration."
			)
		if getattr(self, "is_spa", 0) and getattr(self, "spa_route_prefix", None):
			prefix = self.spa_route_prefix.strip()
			if not prefix.startswith("/"):
				frappe.throw(f"SPA Route Prefix must start with '/' (got {prefix!r}).")
		home_route = (getattr(self, "custom_home_route", None) or "").strip()
		if home_route and not is_safe_asset_url(home_route, allow_external=False, allow_private=False):
			frappe.throw(f"Invalid Custom Home Route: {home_route!r}. Use a site-relative path starting with '/'.")
		for fname in (
			"custom_logo",
			"custom_dark_logo",
			"custom_square_icon",
			"custom_compact_symbol",
			"custom_dark_compact_symbol",
			"custom_favicon",
			"custom_pwa_icon",
		):
			val = getattr(self, fname, None)
			if not val:
				continue
			if is_private_file_url(val):
				try:
					frappe.msgprint(
						f"'{fname}' uses a private file ({val}). Use a public /files/ image for reliable icon rendering.",
						indicator="orange",
						alert=True,
					)
				except Exception:
					pass
			elif str(val).startswith("/files/") and is_svg_url(val):
				try:
					frappe.msgprint(
						f"'{fname}' uses an SVG under /files/ ({val}). Prefer PNG or WebP for production Nginx compatibility.",
						indicator="orange",
						alert=True,
					)
				except Exception:
					pass

	def on_update(self):
		frappe.cache().delete_key("white_label:bootinfo")
		if not getattr(self, "_wl_profile_apply", False):
			self._record_admin_field_provenance()
		try:
			from white_label.utils.image_optimize import get_optimized_asset_url

			if self.custom_logo:
				get_optimized_asset_url(self.custom_logo, kind="logo", generate=True, square_pad=False)
			if getattr(self, "custom_dark_logo", None):
				get_optimized_asset_url(self.custom_dark_logo, kind="logo", generate=True, square_pad=False)
			if getattr(self, "custom_square_icon", None):
				get_optimized_asset_url(self.custom_square_icon, kind="icon", generate=True, square_pad=True)
				get_optimized_asset_url(self.custom_square_icon, kind="favicon_16", generate=True, square_pad=True)
				get_optimized_asset_url(self.custom_square_icon, kind="favicon_32", generate=True, square_pad=True)
				get_optimized_asset_url(self.custom_square_icon, kind="favicon", generate=True, square_pad=True)
				get_optimized_asset_url(self.custom_square_icon, kind="pwa_192", generate=True, square_pad=True)
				get_optimized_asset_url(self.custom_square_icon, kind="pwa_512", generate=True, square_pad=True)
			if getattr(self, "custom_compact_symbol", None):
				get_optimized_asset_url(self.custom_compact_symbol, kind="icon", generate=True, square_pad=True)
			if getattr(self, "custom_dark_compact_symbol", None):
				get_optimized_asset_url(self.custom_dark_compact_symbol, kind="icon", generate=True, square_pad=True)
			if self.custom_favicon:
				get_optimized_asset_url(self.custom_favicon, kind="favicon", generate=True, square_pad=True)
			if getattr(self, "custom_pwa_icon", None):
				get_optimized_asset_url(self.custom_pwa_icon, kind="pwa_192", generate=True, square_pad=True)
		except Exception:
			pass

	def _record_admin_field_provenance(self) -> None:
		try:
			from white_label.inheritance import (
				STATE_CLEARED,
				STATE_DISABLED,
				STATE_OVERRIDE,
				get_field_meta,
				set_field_meta,
				set_field_state,
			)
			from white_label.profiles import ALLOWED_APP_FIELDS, APP_BOOL_FIELDS

			prev = self.get_doc_before_save() if hasattr(self, "get_doc_before_save") else None
			if prev is None or not self.app_name:
				return
			meta = get_field_meta()
			dirty = False
			app_key = str(self.app_name).strip().lower()
			for field in ALLOWED_APP_FIELDS:
				old_v = getattr(prev, field, None)
				new_v = getattr(self, field, None)
				if old_v == new_v:
					continue
				if field in APP_BOOL_FIELDS and int(bool(new_v)) == 0:
					set_field_state(meta, "app", field, STATE_DISABLED, app_name=app_key)
				elif new_v in (None, ""):
					set_field_state(meta, "app", field, STATE_CLEARED, app_name=app_key)
				else:
					set_field_state(meta, "app", field, STATE_OVERRIDE, app_name=app_key)
				dirty = True
			if dirty:
				set_field_meta(meta)
		except Exception:
			pass

	def on_trash(self):
		frappe.cache().delete_key("white_label:bootinfo")

	def as_payload(self) -> dict:
		"""Compact dict shipped to the client via bootinfo."""
		return {
			"app_name": self.app_name,
			"original_title": self.original_title,
			"is_active": bool(self.is_active),
			"custom_title": self.custom_title or None,
			"custom_publisher": self.custom_publisher or None,
			"custom_description": self.custom_description or None,
			"custom_logo": self.custom_logo or None,
			"custom_dark_logo": getattr(self, "custom_dark_logo", None) or None,
			"custom_square_icon": getattr(self, "custom_square_icon", None) or None,
			"custom_compact_symbol": getattr(self, "custom_compact_symbol", None) or None,
			"custom_dark_compact_symbol": getattr(self, "custom_dark_compact_symbol", None) or None,
			"custom_favicon": self.custom_favicon or None,
			"custom_pwa_icon": getattr(self, "custom_pwa_icon", None) or None,
			"custom_home_route": self.custom_home_route or None,
			"hide_about": bool(self.hide_about),
			"hide_help": bool(self.hide_help),
			"hide_setup_wizard": bool(self.hide_setup_wizard),
			"hide_onboarding_tours": bool(self.hide_onboarding_tours),
			"hide_module_in_apps_screen": bool(self.hide_module_in_apps_screen),
			"hide_in_navbar": bool(self.hide_in_navbar),
			"text_replacements": [
				{
					"find": r.find,
					"replace": r.replace or "",
					"case_sensitive": bool(r.case_sensitive),
					"whole_word": bool(r.whole_word),
					"is_regex": bool(r.is_regex),
				}
				for r in (self.text_replacements or [])
				if r.enabled and r.find
			],
			"spa": {
				"is_spa": bool(self.is_spa),
				"route_prefix": (self.spa_route_prefix or "").rstrip("/") or None,
				"inject_bundle": bool(self.spa_inject_bundle),
				"hide_about": _lines(self.spa_hide_about_selectors),
				"hide_help": _lines(self.spa_hide_help_selectors),
				"hide_onboarding": _lines(self.spa_hide_onboarding_selectors),
				"hide_extra": _lines(self.spa_hide_extra_selectors),
				"logo_replace": _lines(self.spa_logo_replace_selectors),
			},
		}


def _lines(value: str | None) -> list[str]:
	if not value:
		return []
	return [ln.strip() for ln in value.splitlines() if ln.strip()]
