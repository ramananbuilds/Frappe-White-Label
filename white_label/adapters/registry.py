"""Site-safe application adapter registry with declarative hook extension support."""
from __future__ import annotations

import re

from white_label.adapters import (
	crm,
	erpnext,
	frappe as frappe_adapter,
	helpdesk,
	hrms,
	insights,
	lending,
	lms,
	raven,
	telephony,
	wiki,
)
from white_label.adapters.base import AppAdapterSpec
from white_label.adapters.generic import build_generic_adapter

_SAFE_APP_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

BUILTIN_ADAPTERS: dict[str, AppAdapterSpec] = {
	spec.app_name: spec
	for spec in (
		frappe_adapter.ADAPTER,
		erpnext.ADAPTER,
		hrms.ADAPTER,
		crm.ADAPTER,
		helpdesk.ADAPTER,
		insights.ADAPTER,
		raven.ADAPTER,
		lms.ADAPTER,
		lending.ADAPTER,
		wiki.ADAPTER,
		telephony.ADAPTER,
	)
}

# Preserve compatibility with previously declared SPA default keys that do not
# yet have full dedicated adapters (e.g. drive, gameplan, builder, mail, meet).
LEGACY_SPA_FALLBACKS: dict[str, dict] = {
	"drive": {
		"route_prefix": "/drive",
		"hide_about": ["[data-modal='about']"],
		"hide_help": ["a[href*='docs.frappe.io/drive']"],
		"hide_extra": [".powered-by", "a[href*='github.com/frappe']"],
		"logo_replace": ["img[src*='/drive/'][src*='logo']"],
	},
	"gameplan": {
		"route_prefix": "/g",
		"hide_about": ["[data-modal='about']"],
		"hide_help": [],
		"hide_onboarding": [".onboarding"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [],
	},
	"builder": {
		"route_prefix": "/builder",
		"hide_about": ["[data-modal='about']"],
		"hide_help": ["a[href*='docs.frappe.io/builder']"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [],
	},
	"mail": {
		"route_prefix": "/mail",
		"hide_about": ["[data-modal='about']"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [],
	},
	"meet": {
		"route_prefix": "/meet",
		"hide_about": ["[data-modal='about']"],
		"hide_extra": ["a[href*='github.com/frappe']"],
		"logo_replace": [],
	},
}


def _safe_str_tuple(value) -> tuple[str, ...]:
	if not value or not isinstance(value, (list, tuple, set)):
		return ()
	return tuple(str(x).strip() for x in value if isinstance(x, str) and str(x).strip())


def _spec_from_hook_dict(raw: dict) -> AppAdapterSpec | None:
	"""Parse a declarative adapter dict registered via trusted `white_label_adapters` hook.

	Strictly rejects non-dicts, unsafe app names, or invalid route prefixes.
	Never executes arbitrary callables or code strings.
	"""
	if not isinstance(raw, dict):
		return None
	app_name = str(raw.get("app_name") or "").strip().lower()
	if not _SAFE_APP_NAME_RE.match(app_name):
		return None
	prefix = raw.get("route_prefix")
	if prefix is not None:
		prefix = str(prefix).strip()
		if not prefix.startswith("/") or ".." in prefix or "\n" in prefix or "\r" in prefix:
			prefix = None
	kind = str(raw.get("adapter_kind") or ("spa" if prefix else "desk")).strip().lower()
	if kind not in ("desk", "spa", "hybrid", "supporting", "generic"):
		kind = "generic"
	support = str(raw.get("support_level") or ("partial" if prefix else "desk_only")).strip().lower()
	if support not in ("full", "partial", "desk_only", "generic_fallback"):
		support = "generic_fallback"
	raw_caps = raw.get("capabilities")
	caps = {str(k): bool(v) for k, v in raw_caps.items()} if isinstance(raw_caps, dict) else {}
	raw_spa = raw.get("spa_defaults")
	spa_defaults = dict(raw_spa) if isinstance(raw_spa, dict) else ({"route_prefix": prefix} if prefix else {})
	return AppAdapterSpec(
		app_name=app_name,
		display_label=str(raw.get("display_label") or app_name.replace("_", " ").title()).strip(),
		adapter_kind=kind,
		support_level=support,
		frontend_framework=str(raw.get("frontend_framework") or "unknown").strip(),
		supported_versions=str(raw.get("supported_versions") or "*").strip(),
		required_apps=_safe_str_tuple(raw.get("required_apps")),
		route_prefix=prefix,
		home_route=str(raw.get("home_route")).strip() if isinstance(raw.get("home_route"), str) and str(raw.get("home_route")).startswith("/") else None,
		public_route_patterns=_safe_str_tuple(raw.get("public_route_patterns")),
		manifest_supported=bool(raw.get("manifest_supported", False)),
		service_worker_path=str(raw.get("service_worker_path")).strip() if isinstance(raw.get("service_worker_path"), str) else None,
		upstream_logo_paths=_safe_str_tuple(raw.get("upstream_logo_paths")),
		upstream_logo_prefixes=_safe_str_tuple(raw.get("upstream_logo_prefixes")),
		apple_splash_prefixes=_safe_str_tuple(raw.get("apple_splash_prefixes")),
		inline_svg_viewboxes=_safe_str_tuple(raw.get("inline_svg_viewboxes")),
		spa_defaults=spa_defaults,
		capabilities=caps,
		protected_content_notes=_safe_str_tuple(raw.get("protected_content_notes")),
		limitations=_safe_str_tuple(raw.get("limitations")),
		label_aliases=_safe_str_tuple(raw.get("label_aliases")),
	)


def _load_external_hook_adapters() -> dict[str, AppAdapterSpec]:
	"""Load declarative `white_label_adapters` dicts from currently installed trusted apps."""
	external: dict[str, AppAdapterSpec] = {}
	try:
		import frappe

		if not hasattr(frappe, "get_hooks"):
			return external
		entries = frappe.get_hooks("white_label_adapters") or []
		for entry in entries:
			spec = _spec_from_hook_dict(entry)
			if spec and spec.app_name not in BUILTIN_ADAPTERS:
				external[spec.app_name] = spec
	except Exception:
		pass
	return external


def get_all_adapters(*, include_external: bool = True) -> dict[str, AppAdapterSpec]:
	"""Return all registered adapters (built-ins + optional declarative external hooks)."""
	adapters = dict(BUILTIN_ADAPTERS)
	if include_external:
		adapters.update(_load_external_hook_adapters())
	return adapters


def get_adapter(app_name: str | None, *, include_external: bool = True) -> AppAdapterSpec:
	"""Return the adapter spec for `app_name`, or a safe generic fallback adapter."""
	key = (app_name or "").strip().lower()
	if not key:
		return build_generic_adapter("unknown")
	adapters = get_all_adapters(include_external=include_external)
	if key in adapters:
		return adapters[key]
	if key in LEGACY_SPA_FALLBACKS:
		defaults = LEGACY_SPA_FALLBACKS[key]
		return AppAdapterSpec(
			app_name=key,
			display_label=key.replace("_", " ").title(),
			adapter_kind="spa",
			support_level="partial",
			frontend_framework="vue",
			route_prefix=defaults.get("route_prefix"),
			home_route=defaults.get("route_prefix"),
			spa_defaults=dict(defaults),
			capabilities={"app_switcher": True, "browser_title": True, "favicon": True, "sidebar_logo": True},
		)
	return build_generic_adapter(key)


def get_spa_defaults_map(*, include_external: bool = False) -> dict[str, dict]:
	"""Return combined `{app_name: spa_defaults}` map for SPA-enabled adapters."""
	out: dict[str, dict] = {}
	for name, spec in get_all_adapters(include_external=include_external).items():
		if spec.spa_defaults:
			out[name] = dict(spec.spa_defaults)
	for name, defaults in LEGACY_SPA_FALLBACKS.items():
		out.setdefault(name, dict(defaults))
	return out


def get_all_upstream_logo_paths(*, include_external: bool = True) -> dict[str, str]:
	"""Return `{upstream_asset_path: app_name}` across all adapters."""
	out: dict[str, str] = {}
	for name, spec in get_all_adapters(include_external=include_external).items():
		for path in spec.upstream_logo_paths:
			out[path] = name
	return out


def get_all_upstream_logo_prefixes(*, include_external: bool = True) -> tuple[str, ...]:
	"""Return deduplicated tuple of upstream logo path prefixes."""
	seen: list[str] = []
	for spec in get_all_adapters(include_external=include_external).values():
		for prefix in spec.upstream_logo_prefixes:
			if prefix not in seen:
				seen.append(prefix)
	return tuple(seen)


def get_all_apple_splash_prefixes(*, include_external: bool = True) -> tuple[str, ...]:
	"""Return deduplicated tuple of upstream apple-touch-startup-image prefixes."""
	seen: list[str] = [
		"/assets/helpdesk/desk/manifest/apple-splash-",
		"/assets/crm/frontend/manifest/apple-splash-",
		"/assets/hrms/frontend/manifest/apple-splash-",
		"/assets/wiki/frontend/manifest/apple-splash-",
		"/assets/frappe/",
	]
	for spec in get_all_adapters(include_external=include_external).values():
		for prefix in spec.apple_splash_prefixes:
			if prefix not in seen:
				seen.append(prefix)
	return tuple(seen)


def get_manifest_apps(*, include_external: bool = True) -> dict[str, dict]:
	"""Return manifest metadata for all manifest-enabled adapters."""
	out: dict[str, dict] = {}
	for name, spec in get_all_adapters(include_external=include_external).items():
		if spec.manifest_supported and spec.route_prefix:
			meta = {
				"label": spec.display_label,
				"start_url": spec.route_prefix,
				"scope": spec.route_prefix,
			}
			if name == "raven":
				meta["share_target"] = {
					"action": "/raven/share-target",
					"method": "GET",
					"params": {"title": "title", "text": "text", "url": "url"},
				}
			out[name] = meta
	return out


def get_native_brand_targets() -> dict[str, dict]:
	"""Return native settings DocType brand-sync targets from adapters."""
	out: dict[str, dict] = {}
	for name, spec in BUILTIN_ADAPTERS.items():
		if spec.native_brand_target:
			out[name] = dict(spec.native_brand_target)
	return out


def get_installed_client_adapters(installed_apps: list[str] | set[str]) -> dict[str, dict]:
	"""Return compact client-facing adapter descriptors strictly for installed apps."""
	out: dict[str, dict] = {}
	for app in sorted(set(installed_apps or [])):
		spec = get_adapter(app)
		out[app] = spec.to_client_descriptor()
	return out
