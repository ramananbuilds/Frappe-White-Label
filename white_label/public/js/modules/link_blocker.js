// Acts on UI anchors (skipping customer-authored content and legal notices),
// click events on matching anchors, and window.open ONLY for matched policy URLs.
// Uses strict parsed hostname matching for `host` rules.

const SKIP_LINK_CONTEXT = [
	"[data-wl-skip]",
	"[data-wl-legal]",
	".ql-editor",
	".timeline-item .content",
	".comment-box",
	".mail-content",
	"[data-message-id]",
	"[data-raven-message]",
	".ProseMirror",
	".tiptap",
	".raven-message-content",
	".lms-certificate",
	".certificate-container",
	".course-lesson-content",
	".cm-editor",
].join(",");

function hostMatches(host, domain) {
	const h = String(host || "").toLowerCase().replace(/\.$/, "");
	const d = String(domain || "").toLowerCase().replace(/\.$/, "");
	return h === d || h.endsWith(`.${d}`);
}

function compilePatterns(patterns) {
	return patterns
		.filter((p) => p && p.pattern)
		.map((p) => {
			let test;
			if (p.match_type === "regex") {
				try {
					const re = new RegExp(p.pattern, "i");
					test = (url) => re.test(url);
				} catch (e) {
					test = () => false;
				}
			} else if (p.match_type === "host") {
				const needle = p.pattern.toLowerCase().trim();
				test = (url) => {
					if (!url || (String(url).trim().startsWith("/") && !String(url).trim().startsWith("//"))) return false;
					try {
						const parsed = new URL(url, window.location.href);
						return hostMatches(parsed.hostname, needle);
					} catch (e) {
						return false;
					}
				};
			} else {
				const needle = p.pattern.toLowerCase();
				test = (url) => (url || "").toLowerCase().includes(needle);
			}
			return { ...p, test };
		});
}

function matchUrl(url, rules) {
	if (!url) return null;
	for (const rule of rules) if (rule.test(url)) return rule;
	return null;
}

function stripLink(a) {
	const span = document.createElement("span");
	span.className = "wl-stripped";
	while (a.firstChild) span.appendChild(a.firstChild);
	if (a.parentNode) a.parentNode.replaceChild(span, a);
}

function shouldSkipAnchor(a) {
	return Boolean(a && a.closest && a.closest(SKIP_LINK_CONTEXT));
}

function scrubAnchors(root, rules) {
	if (!root || root.nodeType !== 1) return;
	const anchors = [...root.querySelectorAll("a[href]"), ...(root.matches && root.matches("a[href]") ? [root] : [])];
	anchors.forEach((a) => {
		if (shouldSkipAnchor(a)) return;
		const href = a.getAttribute("href");
		const rule = matchUrl(href, rules);
		if (!rule) return;
		if (rule.action === "remove") {
			// Remove standalone menu rows if the anchor is the only action inside a dropdown item
			const menuItem = a.closest("[role='menuitem'], .dropdown-item");
			if (menuItem && menuItem === a) {
				menuItem.remove();
			} else {
				stripLink(a);
			}
		} else if (rule.action === "redirect" && rule.redirect_to) {
			a.setAttribute("href", rule.redirect_to);
		} else if (rule.action === "block") {
			a.setAttribute("href", "#");
			a.setAttribute("aria-disabled", "true");
			a.dataset.wlBlocked = "1";
		}
	});
}

let activeCleanup = null;

export function installLinkBlocker(policy) {
	if (activeCleanup) {
		activeCleanup();
		activeCleanup = null;
	}
	if (!policy || !policy.enabled) return () => {};
	const rules = compilePatterns(policy.patterns || []);
	if (!rules.length) return () => {};

	scrubAnchors(document.body, rules);

	const onClick = (e) => {
		const a = e.target && e.target.closest && e.target.closest("a[href]");
		if (!a || shouldSkipAnchor(a)) return;
		const rule = matchUrl(a.getAttribute("href"), rules);
		if (!rule) return;
		if (rule.action === "block" || rule.action === "remove") {
			e.preventDefault();
			e.stopPropagation();
		} else if (rule.action === "redirect" && rule.redirect_to) {
			e.preventDefault();
			e.stopPropagation();
			window.location.href = rule.redirect_to;
		}
	};
	document.addEventListener("click", onClick, true);

	const origOpen = window.open;
	const wrappedOpen = function (url, ...rest) {
		const rule = matchUrl(url, rules);
		if (rule && (rule.action === "block" || rule.action === "remove")) return null;
		if (rule && rule.action === "redirect" && rule.redirect_to) return origOpen.call(window, rule.redirect_to, ...rest);
		return origOpen.call(window, url, ...rest);
	};
	window.open = wrappedOpen;

	const observer = new MutationObserver((muts) => {
		for (const m of muts) {
			m.addedNodes.forEach((n) => {
				if (n.nodeType === 1) scrubAnchors(n, rules);
			});
			if (m.type === "attributes" && m.attributeName === "href" && m.target.nodeType === 1) {
				scrubAnchors(m.target, rules);
			}
		}
	});
	observer.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["href"] });

	activeCleanup = () => {
		document.removeEventListener("click", onClick, true);
		observer.disconnect();
		if (window.open === wrappedOpen) window.open = origOpen;
	};
	return activeCleanup;
}
