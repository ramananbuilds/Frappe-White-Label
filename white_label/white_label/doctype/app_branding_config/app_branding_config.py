import frappe
from frappe.model.document import Document


class AppBrandingConfig(Document):
	def validate(self):
		if self.app_name and self.app_name not in frappe.get_installed_apps():
			frappe.throw(
				f"App '{self.app_name}' is not installed on this site. "
				"Only installed apps can have branding configuration."
			)

	def on_update(self):
		frappe.cache().delete_key("white_label:bootinfo")
		try:
			from white_label.utils.image_optimize import get_optimized_asset_url

			if self.custom_logo:
				get_optimized_asset_url(self.custom_logo, kind="icon", generate=True)
			if self.custom_favicon:
				get_optimized_asset_url(self.custom_favicon, kind="favicon", generate=True)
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
			"custom_favicon": self.custom_favicon or None,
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
