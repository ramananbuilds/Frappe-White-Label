// TreeWalker for text nodes plus attribute scan plus a single MutationObserver
// to catch dynamic content. Skips scripts, styles, form inputs, editable areas,
// legal notices, and customer-authored document values.

const ATTRS = ["title", "alt", "placeholder", "aria-label", "aria-description", "data-original-title"];
const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "INPUT", "SELECT", "CODE", "PRE"]);
const SKIP_CONTAINER_SELECTOR = [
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
].join(",");

function shouldSkipElement(el) {
	if (!el || el.nodeType !== 1) return false;
	if (SKIP_TAGS.has(el.tagName)) return true;
	if (el.closest && el.closest(SKIP_CONTAINER_SELECTOR)) return true;
	return false;
}

function compile(rules) {
	const compiled = [];
	rules.forEach((r) => {
		if (!r.find) return;
		try {
			let src;
			const flags = r.case_sensitive ? "g" : "gi";
			if (r.is_regex) {
				src = r.find;
			} else {
				src = r.find.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
				if (r.whole_word) src = `\\b${src}\\b`;
			}
			compiled.push({ re: new RegExp(src, flags), replace: r.replace || "" });
		} catch (e) {
			// invalid pattern - skip
		}
	});
	return compiled;
}

const PROTECTED_SPAN_RE = /(?:https?:\/\/|mailto:|ftp:\/\/)[^\s<>"')]+|\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b|(?<!\w)\/(?:assets|files|private)\/[^\s<>"')]+/gi;

export function applyToString(s, rules) {
	if (!s || !rules || !rules.length) return s;
	const saved = [];
	let out = s.replace(PROTECTED_SPAN_RE, (m) => {
		const idx = saved.length;
		saved.push(m);
		return `\u0000WL_PROTECT_${idx}\u0000`;
	});
	for (const { re, replace } of rules) out = out.replace(re, replace);
	if (saved.length) {
		saved.forEach((orig, idx) => {
			out = out.replace(`\u0000WL_PROTECT_${idx}\u0000`, orig);
		});
	}
	return out;
}

function walkNode(root, rules, opts) {
	if (!root || shouldSkipElement(root)) return;
	if (opts.scan_text_nodes !== false) {
		const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
			acceptNode: (n) => {
				if (!n.nodeValue || !n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
				if (shouldSkipElement(n.parentElement)) return NodeFilter.FILTER_REJECT;
				return NodeFilter.FILTER_ACCEPT;
			},
		});
		let n;
		while ((n = walker.nextNode())) {
			const nv = applyToString(n.nodeValue, rules);
			if (nv !== n.nodeValue) n.nodeValue = nv;
		}
	}
	if (opts.scan_attributes !== false) {
		const els = root.nodeType === 1 ? [root, ...root.querySelectorAll("*")] : root.querySelectorAll("*");
		els.forEach((el) => {
			if (shouldSkipElement(el)) return;
			ATTRS.forEach((a) => {
				const v = el.getAttribute && el.getAttribute(a);
				if (!v) return;
				const nv = applyToString(v, rules);
				if (nv !== v) el.setAttribute(a, nv);
			});
		});
	}
}

function updateTitleAndMeta(rules) {
	if (document.title) {
		const t = applyToString(document.title, rules);
		if (t !== document.title) document.title = t;
	}
	document.querySelectorAll("meta[name='description'], meta[name='application-name'], meta[name='apple-mobile-web-app-title'], meta[property^='og:']").forEach((m) => {
		const v = m.getAttribute("content");
		if (!v) return;
		const nv = applyToString(v, rules);
		if (nv !== v) m.setAttribute("content", nv);
	});
}

let activeCleanup = null;

export function installTextReplacer(rules, opts = {}) {
	if (activeCleanup) {
		activeCleanup();
		activeCleanup = null;
	}
	if (!rules || !rules.length) return () => {};
	const compiled = compile(rules);
	if (!compiled.length) return () => {};

	const run = (root) => walkNode(root || document.body, compiled, opts);
	run(document.body);
	if (opts.scan_titles_and_meta !== false) updateTitleAndMeta(compiled);

	let pending = false;
	const queue = new Set();
	const observer = new MutationObserver((mutations) => {
		for (const m of mutations) {
			if (m.type === "childList") {
				m.addedNodes.forEach((n) => queue.add(n));
			} else if (m.type === "characterData" || m.type === "attributes") {
				queue.add(m.target);
			}
		}
		if (pending || !queue.size) return;
		pending = true;
		requestAnimationFrame(() => {
			pending = false;
			const nodes = [...queue];
			queue.clear();
			for (const n of nodes) {
				if (n.nodeType === 1) {
					walkNode(n, compiled, opts);
				} else if (n.nodeType === 3 && n.nodeValue && !shouldSkipElement(n.parentElement)) {
					const nv = applyToString(n.nodeValue, compiled);
					if (nv !== n.nodeValue) n.nodeValue = nv;
				}
			}
			if (opts.scan_titles_and_meta !== false) updateTitleAndMeta(compiled);
		});
	});
	observer.observe(document.body, {
		subtree: true,
		childList: true,
		characterData: true,
		attributes: true,
		attributeFilter: ATTRS,
	});

	activeCleanup = () => {
		observer.disconnect();
		queue.clear();
	};
	return activeCleanup;
}
