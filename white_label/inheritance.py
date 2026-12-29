"""Explicit branding inheritance resolution semantics.

Effective priority (highest to lowest):
1. Explicit application-specific override (App Branding Config when active)
2. Explicit site-level override (White Label Settings)
3. Imported branding profile default (`wl:pending_profile_defaults` / snapshot)
4. Generic White Label fallback (monogram / neutral fallback asset)
5. Native upstream behavior (when disabled or explicitly opted out)

Every resolved field includes its source tag:
  "override" | "site_inherited" | "profile_default" | "fallback" | "disabled" | "unset"
"""
from __future__ import annotations

from white_label.adapters.registry import get_adapter
from white_label.utils.assets import DEFAULT_FALLBACK_LOGO, safe_public_asset_url

SOURCE_OVERRIDE = "override"
SOURCE_SITE_INHERITED = "site_inherited"
SOURCE_PROFILE_DEFAULT = "profile_default"
SOURCE_FALLBACK = "fallback"
SOURCE_DISABLED = "disabled"
SOURCE_UNSET = "unset"


def _resolve_chain(*candidates: tuple[str, object]) -> tuple[object, str]:
	"""Return the first non-empty `(value, source)` tuple, or `(None, 'unset')`."""
	for source, val in candidates:
		if val is None:
			continue
		if isinstance(val, str):
			if val.strip():
				return val.strip(), source
			continue
		return val, source
	return None, SOURCE_UNSET


def resolve_app_effective_config(
	app_name: str,
	*,
	global_payload: dict | None,
	app_row: dict | None = None,
	profile_default: dict | None = None,
) -> dict:
	"""Resolve effective branding fields and provenance for a single application."""
	spec = get_adapter(app_name)
	gp = global_payload if isinstance(global_payload, dict) else {}
	row = app_row if isinstance(app_row, dict) else {}
	prof = profile_default if isinstance(profile_default, dict) else {}

	globally_enabled = bool(gp.get("enabled"))
	app_active = bool(row.get("is_active"))

	if not globally_enabled:
		return {
			"app_name": spec.app_name,
			"adapter_kind": spec.adapter_kind,
			"support_level": spec.support_level,
			"state": SOURCE_DISABLED,
			"effective": {
				"title": row.get("original_title") or spec.display_label,
				"logo": None,
				"favicon": None,
				"home_route": spec.home_route,
				"manifest_url": None,
			},
			"sources": {
				"title": SOURCE_DISABLED,
				"logo": SOURCE_DISABLED,
				"favicon": SOURCE_DISABLED,
				"home_route": SOURCE_DISABLED,
				"manifest_url": SOURCE_DISABLED,
			},
			"explicit_overrides": [],
			"inherited_fields": [],
		}

	assets = gp.get("assets") if isinstance(gp.get("assets"), dict) else {}
	site_brand = gp.get("product_name") or gp.get("brand_name")
	site_icon = safe_public_asset_url(assets.get("square_icon")) or safe_public_asset_url(assets.get("pwa_icon"))
	site_fav = safe_public_asset_url(assets.get("favicon")) or site_icon

	title, title_src = _resolve_chain(
		(SOURCE_OVERRIDE, row.get("custom_title") if app_active else None),
		(SOURCE_PROFILE_DEFAULT, prof.get("custom_title")),
		(SOURCE_SITE_INHERITED, f"{spec.display_label} · {site_brand}" if site_brand else None),
		(SOURCE_FALLBACK, row.get("original_title") or spec.display_label),
	)
	logo, logo_src = _resolve_chain(
		(SOURCE_OVERRIDE, safe_public_asset_url(row.get("custom_logo")) if app_active else None),
		(SOURCE_PROFILE_DEFAULT, safe_public_asset_url(prof.get("custom_logo"))),
		(SOURCE_SITE_INHERITED, site_icon),
		(SOURCE_FALLBACK, DEFAULT_FALLBACK_LOGO),
	)
	favicon, fav_src = _resolve_chain(
		(SOURCE_OVERRIDE, safe_public_asset_url(row.get("custom_favicon")) if app_active else None),
		(SOURCE_PROFILE_DEFAULT, safe_public_asset_url(prof.get("custom_favicon"))),
		(SOURCE_SITE_INHERITED, site_fav),
		(SOURCE_FALLBACK, DEFAULT_FALLBACK_LOGO),
	)
	home_route, route_src = _resolve_chain(
		(SOURCE_OVERRIDE, row.get("custom_home_route") if app_active else None),
		(SOURCE_PROFILE_DEFAULT, prof.get("custom_home_route")),
		(SOURCE_FALLBACK, row.get("spa_route_prefix") or spec.home_route),
	)
	manifest_url = spec.manifest_url if gp.get("pwa_manifest_enabled", True) else None
	manifest_src = SOURCE_SITE_INHERITED if manifest_url else SOURCE_UNSET

	sources = {
		"title": title_src,
		"logo": logo_src,
		"favicon": fav_src,
		"home_route": route_src,
		"manifest_url": manifest_src,
	}
	explicit_overrides = [k for k, s in sources.items() if s == SOURCE_OVERRIDE]
	inherited_fields = [k for k, s in sources.items() if s in (SOURCE_SITE_INHERITED, SOURCE_PROFILE_DEFAULT)]

	return {
		"app_name": spec.app_name,
		"adapter_kind": spec.adapter_kind,
		"support_level": spec.support_level,
		"state": SOURCE_OVERRIDE if app_active and explicit_overrides else SOURCE_SITE_INHERITED,
		"effective": {
			"title": title,
			"logo": logo,
			"favicon": favicon,
			"home_route": home_route,
			"manifest_url": manifest_url,
		},
		"sources": sources,
		"explicit_overrides": explicit_overrides,
		"inherited_fields": inherited_fields,
	}
