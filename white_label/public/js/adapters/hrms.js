// HRMS (/hrms) Vue PWA adapter descriptor.
export const hrmsAdapter = {
	app_name: "hrms",
	display_label: "HR",
	route_prefix: "/hrms",
	framework: "vue",
	inline_svg_viewboxes: ["0 0 117 117", "0 0 116 30"],
	logo_match: (src) => /(?:hrms|frappe-hr).*(?:logo|icon|favicon)/i.test(src),
	upstream_logo_paths: ["/assets/hrms/images/frappe-hr-logo.svg"],
	label_aliases: ["hr", "hrms", "frappe hr"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
};
