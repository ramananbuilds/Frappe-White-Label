// Shared adapter descriptor helpers and protected customer-content zones.
// Ensures no branding override ever modifies user-authored messages, SQL queries,
// course lessons, certificates, or financial/audit-trail records.

export const GLOBAL_PROTECTED_SELECTORS = [
	"[data-wl-skip]",
	"[data-wl-legal]",
	"[contenteditable='true']",
	"[contenteditable='']",
	".ql-editor",
	".ce-block",
	".frappe-control .control-value",
	".like-disabled-input",
	".timeline-item .content",
	".comment-box",
	".mail-content",
	// Customer-authored Desk form records, child-table grids, and list cells
	".form-grid",
	".grid-body",
	".grid-row",
	".data-row",
	"[data-fieldtype='Link']",
	"[data-fieldtype='Data']",
	"[data-fieldtype='Text']",
	"[data-fieldtype='Small Text']",
	"[data-fieldtype='Text Editor']",
	".frappe-list .list-row-col",
	// Insights: SQL / CodeMirror editors and query output tables
	".cm-editor",
	".cm-content",
	"[data-insights-query]",
	"[data-testid='query-result']",
	// Raven: chat messages, TipTap composer, thread content, code blocks
	"[data-message-id]",
	"[data-raven-message]",
	".ProseMirror",
	".tiptap",
	".raven-message-content",
	// LMS: course catalog cards, lessons, EditorJS blocks, quizzes, certificates
	".lms-certificate",
	".certificate-container",
	".course-lesson-content",
	".course-card",
	".course-description",
	".short-introduction",
	".quiz-question",
	".assignment-submission",
	// Lending: financial statements, audit logs, repayment schedules
	"[data-doctype^='Loan ']",
];

export function matchesPrefix(path, prefix) {
	if (!prefix) return false;
	const p = String(path || "/").replace(/\/+$/, "") || "/";
	const base = String(prefix).replace(/\/+$/, "");
	if (!base) return false;
	return p === base || p.startsWith(base + "/");
}

export function isProtectedElement(el, extraSelectors) {
	if (!el || el.nodeType !== 1) return false;
	const combined = Array.isArray(extraSelectors) && extraSelectors.length
		? [...GLOBAL_PROTECTED_SELECTORS, ...extraSelectors]
		: GLOBAL_PROTECTED_SELECTORS;
	const sel = combined.join(",");
	try {
		return Boolean(el.closest && el.closest(sel));
	} catch (e) {
		return false;
	}
}

export function swapMatchingBrandImages(root, appName, targetUrl, matcherFn, extraSelectors) {
	if (!root || !targetUrl) return;
	const imgs = root.querySelectorAll ? root.querySelectorAll("img[src]") : [];
	imgs.forEach((img) => {
		if (isProtectedElement(img, extraSelectors)) return;
		const src = img.getAttribute("src") || "";
		if (!src || src.includes("/wl-cache/")) return;
		if (matcherFn(src, img)) {
			if (img.getAttribute("src") !== targetUrl) {
				img.setAttribute("src", targetUrl);
			}
			if (img.style) img.style.objectFit = "contain";
		}
	});
}
