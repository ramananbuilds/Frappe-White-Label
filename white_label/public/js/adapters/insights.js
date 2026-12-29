// Insights (/insights) Vue 3 BI SPA adapter descriptor.
export const insightsAdapter = {
	app_name: "insights",
	display_label: "Insights",
	route_prefix: "/insights",
	framework: "vue",
	inline_svg_viewboxes: [],
	logo_match: (src, img) => {
		if (/\/insights\/.*(?:insights-logo|logo|favicon)/i.test(src)) return true;
		// Insights v3 Vite build inlines its 118x118 sidebar brand mark as a data URI SVG.
		if (/^data:image\/svg\+xml/i.test(src) && /118/.test(src)) {
			return Boolean(!img || !img.closest || img.closest("aside, nav, header, button, [class*='sidebar']"));
		}
		return false;
	},
	upstream_logo_paths: ["/assets/insights/frontend/insights-logo.png"],
	label_aliases: ["insights", "frappe insights", "intelligence"],
	protected_selectors: [".cm-editor", ".cm-content", "[data-insights-query]"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
};
