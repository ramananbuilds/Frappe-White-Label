import frappe
from frappe.model.document import Document

from white_label.utils.assets import (
	get_support_menu_label,
	is_safe_asset_url,
	is_svg_url,
	resolve_approved_support_url,
	safe_public_asset_url,
)

CACHE_KEY = "white_label:bootinfo"
_UNRECORDED = "__WL_UNRECORDED__"
_KEY_PREV_NAV = "wl:prev_navbar_app_logo"
_KEY_MANAGED_NAV = "wl:managed_navbar_app_logo"
_KEY_PREV_OTP = "wl:prev_otp_issuer_name"
_KEY_MANAGED_OTP = "wl:managed_otp_issuer_name"
_KEY_PROMO_OPT_OUT = "wl:promo_explicit_opt_out"


def _get_default(key: str):
	try:
		return frappe.db.get_default(key)
	except Exception:
		return None


def _set_default(key: str, val: str) -> None:
	try:
		frappe.db.set_default(key, val)
	except Exception:
		pass


def _sync_reversible_single(
	doctype: str,
	fieldname: str,
	desired: str | None,
	prev_key: str,
	managed_key: str,
	*,
	restore: bool = False,
	legacy_default_values: tuple[str, ...] = (),
) -> str:
	"""Apply or restore a persistent Single field conservatively.

	- Records original value BEFORE first modification.
	- Tracks last White Label-managed value so subsequent manual admin changes
	- are NEVER overwritten on save, disable, or uninstall.
	- Handles legacy/upgraded sites where original value was never recorded
	- conservatively (leaves unknown originals untouched on disable/uninstall).
	"""
	current_raw = frappe.db.get_single_value(doctype, fieldname)
	current = (current_raw or "").strip()
	prev = _get_default(prev_key)
	managed = _get_default(managed_key)

	if restore:
		if managed is not None and current == managed and prev is not None and prev != _UNRECORDED:
			frappe.db.set_single_value(doctype, fieldname, prev, update_modified=False)
			_set_default(managed_key, "")
			return "restored"
		# Clear managed marker when we still owned it or leave admin override alone
		if managed is not None and current == managed:
			_set_default(managed_key, "")
		return "preserved"

	if not desired:
		return "noop"
	if current == desired:
		if managed is None:
			# Legacy/already-matching value — record as unrecorded so we don't wipe it blindly
			_set_default(prev_key, _UNRECORDED)
			_set_default(managed_key, desired)
		return "unchanged"

	# Did an administrator manually override the value after White Label last set it?
	if managed and current != managed:
		return "skipped_admin_override"

	# Is this a fresh first-time write or a brand update?
	is_legacy_default = not current or current.lower() in legacy_default_values
	if prev is None:
		if not managed and (is_legacy_default or not legacy_default_values):
			_set_default(prev_key, current)
		elif not managed:
			# Existing non-default value on an upgraded install: preserve on later disable!
			return "skipped_existing_custom"
	frappe.db.set_single_value(doctype, fieldname, desired, update_modified=False)
	_set_default(managed_key, desired)
	return "applied"


class WhiteLabelSettings(Document):
	def validate(self):
		"""Validate URLs, regexes, and warn on SVG-under-/files or private assets."""
		import re

		from white_label.utils.assets import is_private_file_url

		for fname in ("support_url", "docs_url", "website_url", "font_import_url"):
			val = (getattr(self, fname, None) or "").strip()
			if val and not is_safe_asset_url(val, allow_external=True, allow_private=False):
				frappe.throw(f"Unsafe or invalid URL in '{fname}'. Use http(s):// or a site-relative /path.")

		for row in getattr(self, "global_text_replacements", None) or []:
			if getattr(row, "is_regex", 0) and getattr(row, "find", None):
				try:
					re.compile(row.find)
				except re.error as exc:
					frappe.throw(f"Invalid regex in Global Text Replacements ({row.find!r}): {exc}")

		for row in getattr(self, "blocked_url_patterns", None) or []:
			if getattr(row, "match_type", None) == "regex" and getattr(row, "pattern", None):
				try:
					re.compile(row.pattern)
				except re.error as exc:
					frappe.throw(f"Invalid regex in Blocked URL Patterns ({row.pattern!r}): {exc}")
			if getattr(row, "action", None) == "redirect":
				target = (getattr(row, "redirect_to", None) or "").strip()
				if target and not is_safe_asset_url(target, allow_external=True, allow_private=False):
					frappe.throw(f"Unsafe redirect_to URL in Blocked URL Patterns: {target!r}")

		for fname in (
			"global_logo", "square_icon", "dark_logo", "login_logo", "navbar_logo",
			"global_favicon", "pwa_icon", "splash_image", "login_background",
			"email_logo", "print_logo",
		):
			val = getattr(self, fname, None)
			if not val:
				continue
			if is_private_file_url(val):
				try:
					frappe.msgprint(
						f"'{fname}' points to a private file ({val}). Public branding assets should be stored under /files/ so guests and login pages can load them.",
						indicator="orange",
						alert=True,
					)
				except Exception:
					pass
			elif str(val).startswith("/files/") and is_svg_url(val):
				try:
					frappe.msgprint(
						f"'{fname}' uses an SVG under /files/ ({val}). Some production Nginx setups force download headers on /files/*.svg; prefer PNG or WebP.",
						indicator="orange",
						alert=True,
					)
				except Exception:
					pass

	def on_update(self):
		frappe.cache().delete_key(CACHE_KEY)
		if not getattr(self, "_wl_profile_apply", False):
			self._record_admin_field_provenance()
		# Distinguish intentional admin opt-out from missing/legacy migrated zero.
		if int(getattr(self, "hide_promotional_integrations", 1) or 0) == 0:
			_set_default(_KEY_PROMO_OPT_OUT, "1")
		else:
			_set_default(_KEY_PROMO_OPT_OUT, "0")
		self._generate_derivatives()
		if self.enabled:
			self._sync_otp_issuer()
			self._sync_navbar_app_logo()
			self._sync_wiki_welcome_demo()
		else:
			self.restore_persistent_settings()
		self._invalidate_text_rules()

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
			from white_label.profiles import ALLOWED_GLOBAL_FIELDS, GLOBAL_BOOL_FIELDS

			prev = self.get_doc_before_save() if hasattr(self, "get_doc_before_save") else None
			if prev is None:
				return
			meta = get_field_meta()
			dirty = False
			for field in ALLOWED_GLOBAL_FIELDS:
				old_v = getattr(prev, field, None)
				new_v = getattr(self, field, None)
				if old_v == new_v:
					continue
				if field in GLOBAL_BOOL_FIELDS and int(bool(new_v)) == 0:
					set_field_state(meta, "global", field, STATE_DISABLED)
				elif new_v in (None, ""):
					set_field_state(meta, "global", field, STATE_CLEARED)
				else:
					set_field_state(meta, "global", field, STATE_OVERRIDE)
				dirty = True
			if dirty:
				set_field_meta(meta)
		except Exception:
			pass

	def _sync_wiki_welcome_demo(self) -> None:
		try:
			from white_label.install import _rebrand_default_wiki_welcome

			_rebrand_default_wiki_welcome()
		except Exception:
			pass

	def restore_persistent_settings(self) -> dict[str, str]:
		"""Restore managed persistent fields only when admin has not overridden them."""
		results = {}
		try:
			results["navbar_app_logo"] = _sync_reversible_single(
				"Navbar Settings", "app_logo", None, _KEY_PREV_NAV, _KEY_MANAGED_NAV, restore=True
			)
		except Exception:
			results["navbar_app_logo"] = "error"
		try:
			results["otp_issuer_name"] = _sync_reversible_single(
				"System Settings", "otp_issuer_name", None, _KEY_PREV_OTP, _KEY_MANAGED_OTP, restore=True
			)
		except Exception:
			results["otp_issuer_name"] = "error"
		return results

	def _generate_derivatives(self) -> None:
		try:
			from white_label.utils.image_optimize import generate_all_derivatives

			generate_all_derivatives()
		except Exception:
			pass

	def _sync_navbar_app_logo(self) -> None:
		"""Keep Navbar Settings.app_logo reversibly in sync with navbar_logo or global_logo."""
		if not self.enabled:
			return
		logo = safe_public_asset_url(getattr(self, "navbar_logo", None)) or safe_public_asset_url(self.global_logo)
		if not logo:
			return
		try:
			_sync_reversible_single(
				"Navbar Settings",
				"app_logo",
				logo,
				_KEY_PREV_NAV,
				_KEY_MANAGED_NAV,
				legacy_default_values=(),
			)
		except Exception:
			try:
				frappe.log_error(title="white_label: Navbar Settings app_logo sync failed")
			except Exception:
				pass

	def _sync_otp_issuer(self) -> None:
		"""Reversibly sync System Settings.otp_issuer_name via db.set_single_value.

		Avoids ss.save() (crashes on fresh sites), preserves enrolled 2FA secrets,
		respects sync_otp_issuer=0, and never overwrites manually customized issuers.
		"""
		if not getattr(self, "sync_otp_issuer", 1):
			return
		if not self.enabled:
			return
		desired = (getattr(self, "product_name", None) or self.brand_name or "").strip()
		if not desired:
			return
		try:
			current = (frappe.db.get_single_value("System Settings", "otp_issuer_name") or "").strip()
			if current == desired:
				if _get_default(_KEY_MANAGED_OTP) is None:
					_set_default(_KEY_PREV_OTP, _UNRECORDED)
					_set_default(_KEY_MANAGED_OTP, desired)
				return
			prev_names = set()
			if hasattr(self, "get_doc_before_save"):
				try:
					prev_doc = self.get_doc_before_save()
					if prev_doc:
						for fn in ("product_name", "brand_name"):
							val = (getattr(prev_doc, fn, None) or "").strip()
							if val:
								prev_names.add(val)
				except Exception:
					pass
			managed = _get_default(_KEY_MANAGED_OTP)
			if managed:
				prev_names.add(managed)
			is_default = not current or current.lower() in ("frappe framework", "frappe", "erpnext")
			if is_default or current in prev_names:
				if _get_default(_KEY_PREV_OTP) is None:
					_set_default(_KEY_PREV_OTP, current)
				frappe.db.set_single_value("System Settings", "otp_issuer_name", desired, update_modified=False)
				_set_default(_KEY_MANAGED_OTP, desired)
		except Exception:
			try:
				frappe.log_error(title="white_label: OTP issuer sync failed")
			except Exception:
				pass

	def _theme_payload(self) -> dict:
		if not self.theme_enabled:
			return {"enabled": False}

		vars_map = {
			"--wl-primary": self.primary_color,
			"--wl-secondary": getattr(self, "secondary_color", None),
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

		font_url = self.font_import_url.strip() if self.font_import_url else None
		if font_url and not is_safe_asset_url(font_url, allow_external=True, allow_private=False):
			font_url = None

		return {
			"enabled": True,
			"vars": vars_map,
			"font_import_url": font_url,
			"extra_css_variables": self.extra_css_variables or None,
		}

	def _invalidate_text_rules(self) -> None:
		try:
			if hasattr(frappe.local, "_white_label_rules"):
				delattr(frappe.local, "_white_label_rules")
		except Exception:
			pass

	def as_payload(self) -> dict:
		"""Compact dict shipped to the client via bootinfo and public branding API."""
		brand = (self.brand_name or "").strip()
		product = (getattr(self, "product_name", None) or "").strip() or brand
		approved_support_url = resolve_approved_support_url(self.support_url)
		approved_docs_url = resolve_approved_support_url(getattr(self, "docs_url", None))
		approved_website_url = resolve_approved_support_url(getattr(self, "website_url", None))
		support_menu_label = get_support_menu_label(product or brand) if approved_support_url else None

		logo = safe_public_asset_url(self.global_logo)
		# Keep square_icon and pwa_icon strictly square — never silently fall back to
		# the wide horizontal logo, so the 5-tier square icon priority works properly.
		square_icon = safe_public_asset_url(getattr(self, "square_icon", None))
		pwa_icon = safe_public_asset_url(getattr(self, "pwa_icon", None))
		favicon = safe_public_asset_url(self.global_favicon) or square_icon or pwa_icon
		splash = safe_public_asset_url(self.splash_image) or square_icon or pwa_icon or logo

		all_image_fields = (
			("global_logo", self.global_logo),
			("square_icon", getattr(self, "square_icon", None)),
			("dark_logo", getattr(self, "dark_logo", None)),
			("login_logo", getattr(self, "login_logo", None)),
			("navbar_logo", getattr(self, "navbar_logo", None)),
			("global_favicon", self.global_favicon),
			("pwa_icon", getattr(self, "pwa_icon", None)),
			("splash_image", getattr(self, "splash_image", None)),
			("login_background", getattr(self, "login_background", None)),
			("email_logo", getattr(self, "email_logo", None)),
			("print_logo", getattr(self, "print_logo", None)),
		)
		svg_warning_fields = []
		private_warning_fields = []
		for fname, val in all_image_fields:
			if val and str(val).startswith("/files/") and is_svg_url(val):
				svg_warning_fields.append(fname)
			if val and str(val).strip().lower().startswith("/private/"):
				private_warning_fields.append(fname)

		try:
			_raw_nav_h = int(getattr(self, "navbar_logo_height", None) or 22)
		except Exception:
			_raw_nav_h = 22
		navbar_logo_height = max(12, min(48, _raw_nav_h))

		return {
			"enabled": bool(self.enabled),
			"navbar_logo_height": navbar_logo_height,
			"brand_name": brand or None,
			"product_name": product or None,
			"company_name": (getattr(self, "company_name", None) or "").strip() or None,
			"tagline": self.tagline or None,
			"browser_title_format": (getattr(self, "browser_title_format", None) or "").strip() or None,
			"support_email": self.support_email or None,
			"support_url": approved_support_url,
			"docs_url": approved_docs_url,
			"website_url": approved_website_url,
			"support_menu_label": support_menu_label,
			"assets": {
				"logo": logo,
				"square_icon": square_icon,
				"dark_logo": safe_public_asset_url(getattr(self, "dark_logo", None)) or logo,
				"login_logo": safe_public_asset_url(getattr(self, "login_logo", None)) or logo,
				"navbar_logo": safe_public_asset_url(getattr(self, "navbar_logo", None)) or logo,
				"favicon": favicon,
				"pwa_icon": pwa_icon,
				"email_logo": safe_public_asset_url(getattr(self, "email_logo", None)) or logo,
				"print_logo": safe_public_asset_url(getattr(self, "print_logo", None)) or logo,
				"splash": splash,
				"login_background": safe_public_asset_url(self.login_background),
				"svg_under_files": svg_warning_fields,
				"private_files": private_warning_fields,
			},
			"visibility": {
				"hide_about_dialog": bool(self.hide_about_dialog),
				"hide_help_menu": bool(self.hide_help_menu),
				"hide_setup_wizard": bool(self.hide_setup_wizard),
				"hide_onboarding_tours": bool(self.hide_onboarding_tours),
				"hide_keyboard_shortcuts": bool(self.hide_keyboard_shortcuts),
				"hide_powered_by": bool(self.hide_powered_by),
				"hide_release_notes": bool(self.hide_release_notes),
				"allow_telemetry_prompts": bool(getattr(self, "allow_telemetry_prompts", 0)),
				"hide_promotional_integrations": bool(getattr(self, "hide_promotional_integrations", 1)),
				"hide_flow_utility": bool(getattr(self, "hide_flow_utility", 0)),
			},
			"server_branding": {
				"email_branding_enabled": bool(getattr(self, "email_branding_enabled", 1)),
				"pdf_branding_enabled": bool(getattr(self, "pdf_branding_enabled", 1)),
				"sync_otp_issuer": bool(getattr(self, "sync_otp_issuer", 1)),
				"pwa_manifest_enabled": bool(getattr(self, "pwa_manifest_enabled", 1)),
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
