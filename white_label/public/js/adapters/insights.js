// Insights (/insights) Vue 3 BI SPA adapter descriptor.
const INSIGHTS_DATA_URI_BRAND_RE = /^data:image\/svg\+xml/i;
const INSIGHTS_SIZE_RE = /(?:width=['"]?118['"]?|width%3D['"]?118|width='118'|viewBox=['"]?0(?:\s|%20)+0(?:\s|%20)+118(?:\s|%20)+118)/i;
const INSIGHTS_FULL_SIZE_RE = /(?:width=['"]?171['"]?|width='171'|viewBox=['"]?0(?:\s|%20)+0(?:\s|%20)+171(?:\s|%20)+38)/i;
const INSIGHTS_COLOR_RE = /(?:#|%23)(?:1C2925|FFDE32)/i;

export function isInsightsBrandLogoSrc(src) {
	if (!src || typeof src !== "string") return false;
	if (/\/insights\/.*(?:insights-logo|logo|favicon)/i.test(src)) return true;
	// Insights v3 Vite build inlines `insights-logo-new.svg` (118x118) and
	// `insights-logo-new-full.svg` (171x38) as data URI SVGs across sidebar,
	// WorkbookNavbar.vue (<router-link> inside <div>), GeneralSettings.vue,
	// UpgradeStepView.vue, and LoginBox.vue. Match the exact brand mark
	// fingerprint so unrelated UI icons or inline chart SVGs are never touched.
	if (INSIGHTS_DATA_URI_BRAND_RE.test(src) && INSIGHTS_COLOR_RE.test(src)) {
		return INSIGHTS_SIZE_RE.test(src) || INSIGHTS_FULL_SIZE_RE.test(src);
	}
	return false;
}

export const insightsAdapter = {
	app_name: "insights",
	display_label: "Insights",
	route_prefix: "/insights",
	framework: "vue",
	inline_svg_viewboxes: [],
	logo_match: (src) => isInsightsBrandLogoSrc(src),
	upstream_logo_paths: ["/assets/insights/frontend/insights-logo.png"],
	label_aliases: ["insights", "frappe insights", "intelligence"],
	protected_selectors: [".cm-editor", ".cm-content", "[data-insights-query]", "table", "[role='grid']", "[data-testid='query-result']"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
	// Protect SQL queries, workbook/dashboard titles, and query output tables from global body text replacement.
	skip_global_text_replacer: true,
};
