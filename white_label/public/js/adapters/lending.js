// Lending (Desk) adapter descriptor — no standalone SPA frontend.
export const lendingAdapter = {
	app_name: "lending",
	display_label: "Lending",
	route_prefix: null,
	framework: "frappe_desk",
	inline_svg_viewboxes: [],
	logo_match: (src) => /\/lending\/images\/frappe-lending-logo/i.test(src),
	upstream_logo_paths: ["/assets/lending/images/frappe-lending-logo.svg"],
	label_aliases: ["lending", "frappe lending"],
	protected_selectors: ["[data-doctype^='Loan ']"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
};
