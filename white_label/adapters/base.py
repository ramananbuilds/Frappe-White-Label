"""Base contract for declarative, zero-import White Label application adapters."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AppAdapterSpec:
	"""Declarative branding descriptor for a Frappe application.

	Adapters NEVER import the target application package, so missing optional
	apps cannot break installation, migration, rendering, or tests.
	No customer-specific brand names belong in adapter definitions.
	"""

	app_name: str
	display_label: str
	adapter_kind: str = "desk"  # desk | spa | hybrid | supporting | generic
	support_level: str = "desk_only"  # full | partial | desk_only | generic_fallback
	frontend_framework: str = "frappe_desk"  # frappe_desk | vue | react | jinja | none | unknown
	supported_versions: str = ">=15.0.0"
	required_apps: tuple[str, ...] = ()
	route_prefix: str | None = None
	home_route: str | None = None
	public_route_patterns: tuple[str, ...] = ()
	manifest_supported: bool = False
	service_worker_path: str | None = None
	upstream_logo_paths: tuple[str, ...] = ()
	upstream_logo_prefixes: tuple[str, ...] = ()
	apple_splash_prefixes: tuple[str, ...] = ()
	inline_svg_viewboxes: tuple[str, ...] = ()
	native_brand_target: dict | None = None
	spa_defaults: dict = field(default_factory=dict)
	capabilities: dict[str, bool] = field(default_factory=dict)
	protected_content_notes: tuple[str, ...] = ()
	limitations: tuple[str, ...] = ()
	label_aliases: tuple[str, ...] = ()

	@property
	def is_spa(self) -> bool:
		return self.adapter_kind in ("spa", "hybrid") and bool(self.route_prefix)

	@property
	def manifest_url(self) -> str | None:
		if not self.manifest_supported:
			return None
		return f"/wl-manifest-{self.app_name}.json"

	def to_dict(self) -> dict:
		return {
			"app_name": self.app_name,
			"display_label": self.display_label,
			"adapter_kind": self.adapter_kind,
			"support_level": self.support_level,
			"frontend_framework": self.frontend_framework,
			"supported_versions": self.supported_versions,
			"required_apps": list(self.required_apps),
			"route_prefix": self.route_prefix,
			"home_route": self.home_route,
			"public_route_patterns": list(self.public_route_patterns),
			"manifest_supported": self.manifest_supported,
			"manifest_url": self.manifest_url,
			"service_worker_path": self.service_worker_path,
			"upstream_logo_paths": list(self.upstream_logo_paths),
			"upstream_logo_prefixes": list(self.upstream_logo_prefixes),
			"apple_splash_prefixes": list(self.apple_splash_prefixes),
			"inline_svg_viewboxes": list(self.inline_svg_viewboxes),
			"capabilities": dict(self.capabilities),
			"protected_content_notes": list(self.protected_content_notes),
			"limitations": list(self.limitations),
		}

	def to_client_descriptor(self) -> dict:
		"""Compact metadata exposed to browser JS bundles (no server internals)."""
		return {
			"app_name": self.app_name,
			"display_label": self.display_label,
			"adapter_kind": self.adapter_kind,
			"support_level": self.support_level,
			"frontend_framework": self.frontend_framework,
			"route_prefix": self.route_prefix,
			"home_route": self.home_route,
			"manifest_url": self.manifest_url,
			"upstream_logo_paths": list(self.upstream_logo_paths),
			"inline_svg_viewboxes": list(self.inline_svg_viewboxes),
			"label_aliases": list(self.label_aliases),
			"capabilities": dict(self.capabilities),
		}
