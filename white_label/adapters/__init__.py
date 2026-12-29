"""Modular, declarative application adapters for White Label."""
from white_label.adapters.base import AppAdapterSpec
from white_label.adapters.registry import (
	BUILTIN_ADAPTERS,
	get_adapter,
	get_all_adapters,
	get_all_apple_splash_prefixes,
	get_all_upstream_logo_paths,
	get_all_upstream_logo_prefixes,
	get_installed_client_adapters,
	get_manifest_apps,
	get_native_brand_targets,
	get_spa_defaults_map,
)

__all__ = [
	"AppAdapterSpec",
	"BUILTIN_ADAPTERS",
	"get_adapter",
	"get_all_adapters",
	"get_all_apple_splash_prefixes",
	"get_all_upstream_logo_paths",
	"get_all_upstream_logo_prefixes",
	"get_installed_client_adapters",
	"get_manifest_apps",
	"get_native_brand_targets",
	"get_spa_defaults_map",
]
