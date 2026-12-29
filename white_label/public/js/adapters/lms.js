// Learning / LMS (/lms) Vue 3 SPA adapter descriptor.
// Protects instructor-authored course content, lessons, quizzes, and certificates.
export const lmsAdapter = {
	app_name: "lms",
	display_label: "Learning",
	route_prefix: "/lms",
	framework: "vue",
	inline_svg_viewboxes: ["0 0 80 79"],
	logo_match: (src) => /\/lms\/(?:frontend\/learning|images\/lms-logo|logo|favicon)/i.test(src),
	upstream_logo_paths: ["/assets/lms/frontend/learning.svg", "/assets/lms/images/lms-logo.png"],
	label_aliases: ["lms", "frappe_lms", "frappe lms", "learning", "frappe learning"],
	protected_selectors: [".lms-certificate", ".certificate-container", ".course-lesson-content", ".course-card", ".course-description", ".short-introduction", ".quiz-question"],
	supports_setup_scrub: false,
	supports_promo_scrub: false,
	// Protect instructor-authored courses, lessons, descriptions, quizzes, and certificates from global body text replacement.
	skip_global_text_replacer: true,
};
