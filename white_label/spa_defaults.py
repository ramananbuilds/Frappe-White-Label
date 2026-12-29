"""SPA selector defaults sourced from the modular application adapter registry.

Retains `SPA_DEFAULTS` and `get_defaults()` for full backward compatibility.
"""
from __future__ import annotations

from white_label.adapters.registry import get_adapter, get_spa_defaults_map

SPA_DEFAULTS: dict[str, dict] = get_spa_defaults_map(include_external=False)


def get_defaults(app_name: str) -> dict | None:
	spec = get_adapter(app_name, include_external=True)
	if spec.spa_defaults:
		return dict(spec.spa_defaults)
	return SPA_DEFAULTS.get(app_name)
