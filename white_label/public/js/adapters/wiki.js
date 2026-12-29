// Wiki (/wiki-app) Vue SPA adapter descriptor.
export const wikiAdapter = {
	app_name: "wiki",
	display_label: "Wiki",
	route_prefix: "/wiki-app",
	framework: "vue",
	inline_svg_viewboxes: [],
	logo_match: (src) => /\/wiki\/images\/frappe-wiki-(?:logo|favicon)/i.test(src),
	upstream_logo_paths: ["/assets/wiki/images/frappe-wiki-logo.svg", "/assets/wiki/images/frappe-wiki-favicon.png"],
	label_aliases: ["wiki", "frappe wiki"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
};
