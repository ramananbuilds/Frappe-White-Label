// CRM (/crm) Vue SPA adapter descriptor.
export const crmAdapter = {
	app_name: "crm",
	display_label: "CRM",
	route_prefix: "/crm",
	framework: "vue",
	inline_svg_viewboxes: ["0 0 300 300"],
	logo_match: (src) => /(?:\/crm\/|\/frappe\/).*(?:logo|icon|favicon)/i.test(src),
	upstream_logo_paths: ["/assets/crm/images/logo.svg"],
	label_aliases: ["crm", "frappe crm"],
	supports_setup_scrub: true,
	supports_promo_scrub: true,
};
