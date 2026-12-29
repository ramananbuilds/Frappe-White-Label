// Helpdesk (/helpdesk) Vue SPA adapter descriptor.
export const helpdeskAdapter = {
	app_name: "helpdesk",
	display_label: "Helpdesk",
	route_prefix: "/helpdesk",
	framework: "vue",
	inline_svg_viewboxes: ["0 0 118 118"],
	logo_match: (src) => /(?:\/helpdesk\/|\/frappe\/).*(?:logo|icon|favicon)/i.test(src),
	upstream_logo_paths: ["/assets/helpdesk/desk/favicon.svg"],
	label_aliases: ["helpdesk", "frappe helpdesk"],
	supports_setup_scrub: true,
	supports_promo_scrub: false,
};
