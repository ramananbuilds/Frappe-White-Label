import frappe
from frappe.model.document import Document

CACHE_KEY = "white_label:bootinfo"


class WhiteLabelSettings(Document):
	def on_update(self):
		frappe.cache().delete_key(CACHE_KEY)
		self._sync_otp_issuer()
		self._invalidate_text_rules()

	def _sync_otp_issuer(self) -> None:
		if not (self.enabled and self.sync_otp_issuer and self.brand_name):
			return
		try:
			ss = frappe.get_doc("System Settings")
			if getattr(ss, "otp_issuer_name", None) != self.brand_name:
				ss.otp_issuer_name = self.brand_name
				ss.save(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="white_label: OTP issuer sync failed")

	def _theme_payload(self) -> dict:
		if not self.theme_enabled:
			return {"enabled": False}

		vars_map = {
			"--wl-primary": self.primary_color,
			"--wl-text": self.text_color,
			"--wl-link": self.link_color,
			"--wl-bg": self.background_color,
			"--wl-surface": self.surface_color,
			"--wl-border": self.border_color,
			"--wl-muted": self.muted_color,
			"--wl-navbar-bg": self.navbar_bg,
			"--wl-navbar-text": self.navbar_text_color,
			"--wl-sidebar-bg": self.sidebar_bg,
			"--wl-sidebar-text": self.sidebar_text_color,
			"--wl-success": self.success_color,
			"--wl-warning": self.warning_color,
			"--wl-danger": self.danger_color,
			"--wl-info": self.info_color,
			"--wl-font-body": self.font_family,
			"--wl-font-heading": self.heading_font_family,
			"--wl-font-mono": self.monospace_font_family,
			"--wl-font-size": self.base_font_size,
			"--wl-heading-weight": self.heading_font_weight,
			"--wl-radius": self.border_radius,
			"--wl-shadow": self.card_shadow,
			"--wl-navbar-height": self.navbar_height,
			"--wl-sidebar-width": self.sidebar_width,
		}
		vars_map = {k: v for k, v in vars_map.items() if v}

		return {
			"enabled": True,
			"vars": vars_map,
			"font_import_url": self.font_import_url or None,
			"extra_css_variables": self.extra_css_variables or None,
		}

	def _invalidate_text_rules(self) -> None:
		# Per-request compiled rules cache lives on frappe.local - clearing
		# it here would have no effect across requests. The 5-min payload
		# cache is already cleared above, which is what matters.
		try:
			if hasattr(frappe.local, "_white_label_rules"):
				delattr(frappe.local, "_white_label_rules")
		except Exception:
			pass

	def as_payload(self) -> dict:
		"""Compact dict shipped to the client via bootinfo."""
		return {
			"enabled": bool(self.enabled),
			"brand_name": self.brand_name or None,
			"tagline": self.tagline or None,
			"support_email": self.support_email or None,
			"support_url": self.support_url or None,
			"assets": {
				"logo": self.global_logo or None,
				"favicon": self.global_favicon or None,
				"splash": self.splash_image or None,
				"login_background": self.login_background or None,
			},
			"visibility": {
				"hide_about_dialog": bool(self.hide_about_dialog),
				"hide_help_menu": bool(self.hide_help_menu),
				"hide_setup_wizard": bool(self.hide_setup_wizard),
				"hide_onboarding_tours": bool(self.hide_onboarding_tours),
				"hide_keyboard_shortcuts": bool(self.hide_keyboard_shortcuts),
				"hide_powered_by": bool(self.hide_powered_by),
				"hide_release_notes": bool(self.hide_release_notes),
			},
			"url_policy": {
				"enabled": bool(self.url_policy_enabled),
				"patterns": [
					{
						"pattern": p.pattern,
						"match_type": p.match_type,
						"action": p.action,
						"redirect_to": p.redirect_to or None,
					}
					for p in (self.blocked_url_patterns or [])
					if p.enabled and p.pattern
				],
			},
			"text_policy": {
				"enabled": bool(self.text_replacement_enabled),
				"scan_text_nodes": bool(self.scan_text_nodes),
				"scan_attributes": bool(self.scan_attributes),
				"scan_titles_and_meta": bool(self.scan_titles_and_meta),
				"replacements": [
					{
						"find": r.find,
						"replace": r.replace or "",
						"case_sensitive": bool(r.case_sensitive),
						"whole_word": bool(r.whole_word),
						"is_regex": bool(r.is_regex),
					}
					for r in (self.global_text_replacements or [])
					if r.enabled and r.find
				],
			},
			"theme": self._theme_payload(),
			"advanced": {
				"extra_js": [u.strip() for u in (self.extra_app_include_js or "").splitlines() if u.strip()],
				"extra_css": [u.strip() for u in (self.extra_app_include_css or "").splitlines() if u.strip()],
				"custom_css": self.custom_css or None,
				"debug_logging": bool(self.debug_logging),
			},
		}
