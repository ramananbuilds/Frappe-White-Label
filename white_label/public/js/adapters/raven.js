// Raven (/raven) React 19 SPA adapter descriptor.
// Intentionally lightweight to avoid interfering with virtualized message timelines,
// TipTap editors, Capacitor native CORS headers, or /raven/sw.js.
export const ravenAdapter = {
	app_name: "raven",
	display_label: "Raven",
	route_prefix: "/raven",
	framework: "react",
	inline_svg_viewboxes: [],
	logo_match: (src) => /\/raven\/(?:raven_logo|icons\/raven|logo|favicon)/i.test(src),
	upstream_logo_paths: ["/assets/raven/raven_logo.svg", "/assets/raven/icons/raven.svg"],
	label_aliases: ["raven", "frappe raven", "connect"],
	protected_selectors: ["[data-message-id]", "[data-raven-message]", ".ProseMirror", ".tiptap", ".raven-message-content"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
	// Message-heavy chat apps MUST NOT run global text-node MutationObservers on body.
	skip_global_text_replacer: true,
};
