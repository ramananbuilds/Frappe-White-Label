// Scoped, Vue-safe SPA branding overrides for Frappe CRM (/crm), Helpdesk (/helpdesk),
// and other standalone Vue/SvelteKit apps.
// - Single idempotent MutationObserver with clean teardown.
// - Validates every CSS selector (never lets invalid :has-text() break siblings).
// - Scopes inline SVG replacement strictly to brand logo containers, preserving
//   Vue virtual DOM ownership, sizes, click targets, focus, and accessible names.
// - Maps Apps switcher icons by target key across both CRM and Helpdesk.

import {
	FALLBACK_LOGO,
	ensureStyleTag,
	isGenericSupportLabel,
	isUpstreamCommunityLabel,
	isUpstreamDocsAction,
	isUpstreamDocsLabel,
	isUpstreamSupportLabel,
	isUpstreamSupportUrl,
	isUpstreamVendorUrl,
	isValidCssSelector,
	isVisibilityHidden,
	removeWlStyles,
	resolveAppLogo,
	resolveApprovedDocs,
	resolveApprovedSupport,
	resolveLogoForSrc,
	swapInlineBrandSvg,
} from "./logo_map";

let spaObserver = null;
let currentSpaContext = null;
let spaClickBound = false;

function hideBySelectors(selectors, label) {
	if (!selectors || !selectors.length) {
		ensureStyleTag(`spa-${label}`, "");
		return;
	}
	const valid = selectors.filter(isValidCssSelector);
	if (!valid.length) {
		ensureStyleTag(`spa-${label}`, "");
		return;
	}
	// One rule per line so a browser quirk in one rule cannot abort the others.
	const css = valid.map((s) => `${s}{display:none !important;visibility:hidden !important;}`).join("\n");
	ensureStyleTag(`spa-${label}`, css);
}

function findMatchingApp(config, spaPrefix) {
	const prefix = (spaPrefix || "/").replace(/\/+$/, "") || "/";
	for (const [appName, cfg] of Object.entries((config && config.apps) || {})) {
		if (!cfg || !cfg.is_active) continue;
		const spa = cfg.spa || {};
		if (!spa.is_spa || !spa.route_prefix) continue;
		const cfgPrefix = spa.route_prefix.replace(/\/+$/, "");
		if (prefix === cfgPrefix || prefix.startsWith(cfgPrefix + "/")) {
			return [appName, cfg];
		}
	}
	return [null, null];
}

function isBrandLogoContainer(svg) {
	if (!svg || !svg.closest) return false;
	// Strictly match sidebar/header brand logo buttons, never unrelated SVGs
	// inside ticket descriptions, charts, or customer portal body content.
	const inSidebarOrHeader = svg.closest("aside, nav, header, [class*='sidebar'], [class*='Sidebar']");
	if (!inSidebarOrHeader) return false;
	// Avoid matching inside message/article/ticket content regions.
	if (svg.closest(".ql-editor, article, [data-wl-skip], [data-wl-legal]")) return false;
	const trigger = svg.closest("button, a");
	return Boolean(trigger);
}

function applySpaBrandLogos(config, appName, appCfg) {
	const spaLogo = resolveAppLogo(config, appName) || FALLBACK_LOGO;
	const brandLabel = (appCfg && appCfg.custom_title) || (config && config.brand_name) || "Logo";
	const spa = (appCfg && appCfg.spa) || {};

	// 1. Replace configured explicit CSS selectors (tagName checked case-insensitively).
	(spa.logo_replace || []).filter(isValidCssSelector).forEach((sel) => {
		try {
			document.querySelectorAll(sel).forEach((el) => {
				if (el.closest && el.closest("[data-wl-skip]")) return;
				const tag = (el.tagName || "").toLowerCase();
				if (tag === "img") {
					const mapped = resolveLogoForSrc(config, el.getAttribute("src"));
					const target = mapped || spaLogo;
					if (el.getAttribute("src") !== target) el.setAttribute("src", target);
				} else if (tag === "svg" && isBrandLogoContainer(el)) {
					swapInlineBrandSvg(el, spaLogo, brandLabel);
				}
			});
		} catch (e) {
			// ignore selector error
		}
	});

	// 2. Scoped inline SVG replacement for CRM (0 0 300 300) and Helpdesk (0 0 118 118).
	if (appName === "crm") {
		document.querySelectorAll('svg[viewBox="0 0 300 300"]').forEach((svg) => {
			if (!isBrandLogoContainer(svg)) return;
			swapInlineBrandSvg(svg, spaLogo, brandLabel);
		});
	} else if (appName === "helpdesk") {
		document.querySelectorAll('svg[viewBox="0 0 118 118"]').forEach((svg) => {
			if (!isBrandLogoContainer(svg)) return;
			swapInlineBrandSvg(svg, spaLogo, brandLabel);
		});
	}

	// 3. Map every switcher icon across BOTH CRM and Helpdesk Apps menus by target key.
	document.querySelectorAll("img[src]").forEach((img) => {
		if (img.closest && img.closest("[data-wl-skip]")) return;
		const mapped = resolveLogoForSrc(config, img.getAttribute("src"));
		if (mapped && img.getAttribute("src") !== mapped) {
			img.setAttribute("src", mapped);
		}
	});
}

function pruneMenuSeparators(menu) {
	if (!menu || !menu.querySelectorAll) return;
	const items = Array.from(menu.children || []).filter((el) => {
		if (!el || el.nodeType !== 1) return false;
		if (el.getAttribute("aria-hidden") === "true") return false;
		if (el.style && el.style.display === "none") return false;
		return true;
	});
	const isSep = (el) => {
		const role = (el.getAttribute("role") || "").toLowerCase();
		const cls = String(el.className || "").toLowerCase();
		return role === "separator" || el.tagName === "HR" || cls.includes("divider") || cls.includes("separator");
	};
	for (let i = 0; i < items.length; i++) {
		const el = items[i];
		if (!isSep(el)) continue;
		const prev = items[i - 1];
		const next = items[i + 1];
		if (!prev || !next || isSep(prev)) {
			el.style.setProperty("display", "none", "important");
			el.setAttribute("aria-hidden", "true");
		}
	}
}

function bindSpaMenuClickInterceptor() {
	if (spaClickBound || typeof document === "undefined") return;
	document.addEventListener(
		"click",
		(e) => {
			const ctx = currentSpaContext;
			if (!ctx || !ctx.config || !ctx.config.enabled) return;
			const urlPolicyEnabled = (ctx.config.url_policy || {}).enabled !== false;
			if (!urlPolicyEnabled) return;
			const target = e.target && e.target.closest && e.target.closest("[role='menuitem'], a, button");
			if (!target) return;
			const inMenu = target.closest("[role='menu'], [data-radix-popper-content-wrapper], [data-reka-popper-content-wrapper], .dropdown-menu");
			if (!inMenu) return;
			const label = (target.textContent || "").trim();
			const approvedDocs = resolveApprovedDocs(ctx.config);
			const approvedSupport = resolveApprovedSupport(ctx.config);
			if (isUpstreamDocsLabel(label) && approvedDocs) {
				e.preventDefault();
				e.stopImmediatePropagation();
				window.open(approvedDocs.url, "_blank", "noopener");
			} else if (isGenericSupportLabel(label) && approvedSupport) {
				e.preventDefault();
				e.stopImmediatePropagation();
				window.open(approvedSupport.url, "_blank", "noopener");
			}
		},
		true
	);
	spaClickBound = true;
}

function scrubSpaMenus(root, config, appCfg) {
	if (!root || root.nodeType !== 1) return;
	const hideAbout = isVisibilityHidden(config, appCfg, "about");
	const hideHelp = isVisibilityHidden(config, appCfg, "help");
	const urlPolicyEnabled = (config.url_policy || {}).enabled !== false;
	const approvedDocs = resolveApprovedDocs(config);
	const approvedSupport = resolveApprovedSupport(config);

	const menus = root.matches && root.matches("[role='menu'], [data-radix-popper-content-wrapper], [data-reka-popper-content-wrapper], .dropdown-menu")
		? [root]
		: root.querySelectorAll("[role='menu'], [data-radix-popper-content-wrapper], [data-reka-popper-content-wrapper], .dropdown-menu");

	menus.forEach((menu) => {
		const isHelpSubmenu = menu.getAttribute("data-wl-help-submenu") === "1";
		let visibleNonHelpItems = 0;

		menu.querySelectorAll("[role='menuitem'], a[href], button").forEach((item) => {
			const text = (item.textContent || "").trim();
			const lower = text.toLowerCase();
			const href = item.getAttribute("href") || "";
			const aria = (item.getAttribute("aria-label") || "").trim().toLowerCase();

			const isSupport = isUpstreamSupportLabel(text) || isUpstreamSupportLabel(aria) || isUpstreamSupportUrl(href) || (urlPolicyEnabled && isGenericSupportLabel(text));
			const isUpstreamCloud = urlPolicyEnabled && isUpstreamCommunityLabel(text);
			const isDocsLabel = isUpstreamDocsLabel(text) || isUpstreamDocsLabel(aria);
			const isUpstreamDocs = urlPolicyEnabled && ((isDocsLabel && !approvedDocs) || (isDocsLabel && isUpstreamVendorUrl(href)) || isUpstreamDocsAction(href));
			const isHiddenAbout = hideAbout && (lower === "about" || aria === "about");
			// For CRM/Helpdesk Vue dropdowns, Help only contains Docs/Documentation/Support.
			// When both approved URLs are absent and URL policy is enabled, hide the parent Help trigger too.
			const isEmptyHelpParent = lower === "help" && urlPolicyEnabled && !approvedDocs && !approvedSupport;
			const isHiddenHelp = (hideHelp && (lower === "help" || aria === "help")) || isEmptyHelpParent;

			if (isSupport && approvedSupport && !isUpstreamSupportUrl(href)) {
				// Keep visible — click interceptor opens approvedSupport.url.
				if (item.dataset) item.dataset.wlCustomSupport = "1";
				visibleNonHelpItems += 1;
				return;
			}
			if (isDocsLabel && approvedDocs) {
				if (item.dataset) item.dataset.wlCustomDocs = "1";
				visibleNonHelpItems += 1;
				return;
			}

			if ((isSupport && !approvedSupport) || isUpstreamCloud || isUpstreamDocs || isHiddenAbout || isHiddenHelp) {
				const row = item.closest("[role='menuitem']") || item;
				row.style.setProperty("display", "none", "important");
				row.setAttribute("aria-hidden", "true");
				row.setAttribute("tabindex", "-1");
				return;
			}

			if (lower !== "help") {
				visibleNonHelpItems += 1;
			}
		});

		if (isHelpSubmenu && visibleNonHelpItems === 0) {
			menu.style.setProperty("display", "none", "important");
		}
		pruneMenuSeparators(menu);
	});

	// Hide explicit upstream promo/onboarding elements only (never customer records).
	const spa = (appCfg && appCfg.spa) || {};
	const removeSelectors = [
		...(hideAbout ? spa.hide_about || [] : []),
		...(hideHelp ? spa.hide_help || [] : []),
		...(isVisibilityHidden(config, appCfg, "onboarding") ? spa.hide_onboarding || [] : []),
	].filter(isValidCssSelector);

	removeSelectors.forEach((sel) => {
		try {
			const targets = root.querySelectorAll ? root.querySelectorAll(sel) : [];
			targets.forEach((el) => {
				if (el.closest && el.closest("[data-wl-skip], [data-wl-legal]")) return;
				el.style.setProperty("display", "none", "important");
			});
		} catch (e) {
			// ignore invalid selector
		}
	});
}

// Backwards-compatible export for any caller referencing replaceSpaLogos.
export function replaceSpaLogos(selectors, logoUrl) {
	if (!selectors || !logoUrl) return;
	const list = Array.isArray(selectors)
		? selectors
		: String(selectors).split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
	list.filter(isValidCssSelector).forEach((sel) => {
		try {
			document.querySelectorAll(sel).forEach((el) => {
				const tag = (el.tagName || "").toLowerCase();
				if (tag === "img") {
					if (el.getAttribute("src") !== logoUrl) el.setAttribute("src", logoUrl);
				} else if (tag === "svg" && isBrandLogoContainer(el)) {
					swapInlineBrandSvg(el, logoUrl, "Logo");
				}
			});
		} catch (e) {
			// ignore bad selector
		}
	});
}

export function cleanupSpaOverrides() {
	if (spaObserver) {
		spaObserver.disconnect();
		spaObserver = null;
	}
	currentSpaContext = null;
	removeWlStyles("spa-");
}

export function installSpaOverrides(config, spaPrefix) {
	if (!config || !config.enabled) {
		cleanupSpaOverrides();
		return;
	}

	const [appName, appCfg] = findMatchingApp(config, spaPrefix);
	if (!appName || !appCfg) {
		cleanupSpaOverrides();
		return;
	}

	currentSpaContext = { config, appName, appCfg };
	const spa = appCfg.spa || {};

	// Inject valid CSS hide rules gated by actual visibility flags.
	hideBySelectors(isVisibilityHidden(config, appCfg, "about") ? spa.hide_about : [], "about");
	hideBySelectors(isVisibilityHidden(config, appCfg, "help") ? spa.hide_help : [], "help");
	hideBySelectors(isVisibilityHidden(config, appCfg, "onboarding") ? spa.hide_onboarding : [], "onboarding");
	hideBySelectors(spa.hide_extra || [], "extra");

	// Apply brand title, favicon, logos, and menu filtering immediately.
	const title = appCfg.custom_title || config.brand_name;
	if (title && (document.title.includes("Frappe") || document.title === "Helpdesk" || document.title === "CRM")) {
		document.title = title;
	}
	const favicon = (config.assets && config.assets.favicon) || appCfg.custom_favicon || appCfg.custom_logo || (config.assets && config.assets.logo);
	if (favicon) {
		document.querySelectorAll("link[rel~='icon'], link[rel='apple-touch-icon']").forEach((l) => {
			if (l.getAttribute("href") !== favicon) l.setAttribute("href", favicon);
		});
	}

	bindSpaMenuClickInterceptor();
	applySpaBrandLogos(config, appName, appCfg);
	scrubSpaMenus(document.body, config, appCfg);

	// Single idempotent MutationObserver with RAF batching (fixes observer leaks).
	if (!spaObserver) {
		let pending = false;
		const queue = new Set();
		spaObserver = new MutationObserver((mutations) => {
			for (const m of mutations) {
				if (m.type === "childList") {
					m.addedNodes.forEach((n) => {
						if (n.nodeType === 1) queue.add(n);
					});
				} else if (m.type === "attributes" && m.target && m.target.nodeType === 1) {
					queue.add(m.target);
				}
			}
			if (pending || !queue.size) return;
			pending = true;
			requestAnimationFrame(() => {
				pending = false;
				const nodes = [...queue];
				queue.clear();
				const ctx = currentSpaContext;
				if (!ctx) return;
				applySpaBrandLogos(ctx.config, ctx.appName, ctx.appCfg);
				nodes.forEach((n) => scrubSpaMenus(n, ctx.config, ctx.appCfg));
			});
		});
		spaObserver.observe(document.body, {
			subtree: true,
			childList: true,
			attributes: true,
			attributeFilter: ["src"],
		});
	}
}
