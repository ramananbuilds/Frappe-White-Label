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
	resolveSquareIcon,
	swapInlineBrandSvg,
} from "./logo_map";

let spaObserver = null;
let currentSpaContext = null;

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
		if (!cfg) continue;
		const spa = cfg.spa || {};
		if (!spa.is_spa || !spa.route_prefix) continue;
		const cfgPrefix = spa.route_prefix.replace(/\/+$/, "");
		if (prefix === cfgPrefix || prefix.startsWith(cfgPrefix + "/")) {
			return [appName, cfg];
		}
	}
	// Built-in SPA prefix fallback (covers /crm, /helpdesk, /hrms, /wiki-app, /wiki before sync runs).
	const builtIn = { "/crm": "crm", "/helpdesk": "helpdesk", "/hrms": "hrms", "/wiki-app": "wiki", "/wiki": "wiki" };
	for (const [p, name] of Object.entries(builtIn)) {
		if (prefix === p || prefix.startsWith(p + "/")) {
			return [name, ((config && config.apps) || {})[name] || { is_active: false, spa: { is_spa: true, route_prefix: p } }];
		}
	}
	return [null, null];
}

function isBrandLogoContainer(svg) {
	if (!svg || !svg.closest) return false;
	if (svg.closest(".ql-editor, article, [data-wl-skip], [data-wl-legal]")) return false;
	const inChrome = svg.closest("aside, nav, header, [class*='sidebar'], [class*='Sidebar'], [class*='setup'], [class*='Setup']");
	if (inChrome) return true;
	const onSetupPage = typeof window !== "undefined" && window.location && window.location.pathname.includes("/setup");
	if (onSetupPage && svg.getAttribute("viewBox") && /^(0 0 (300 300|118 118))$/.test(svg.getAttribute("viewBox"))) {
		return true;
	}
	const trigger = svg.closest("button, a");
	return Boolean(trigger && svg.getAttribute("viewBox") && /^(0 0 (300 300|118 118))$/.test(svg.getAttribute("viewBox")));
}

function scrubSetupWizards(root, config, appName) {
	if (!root || root.nodeType !== 1) return;
	const path = (typeof window !== "undefined" && window.location && window.location.pathname) || "";
	const isSetup = path.includes("/setup");
	if (!isSetup) return;

	const vis = (config && config.visibility) || {};
	const hideTelemetry = !vis.allow_telemetry_prompts;
	const hidePromos = vis.hide_promotional_integrations !== false;

	// 1. Respect operator telemetry preference honestly (hides ONLY the narrow opt-in
	//    checkbox row; never matches outer page wrappers and never checks the box).
	if (hideTelemetry) {
		root.querySelectorAll("label, .checkbox, [class*='checkbox'], div").forEach((el) => {
			if (el.closest("[data-wl-skip]")) return;
			const txt = (el.textContent || "").trim();
			if (!txt || txt.length > 140) return;
			const lower = txt.toLowerCase();
			if (
				lower.includes("sharing anonymous usage data") &&
				(lower.includes("help improve frappe") || lower.includes("help improve helpdesk") || lower.includes("help improve crm"))
			) {
				// Only hide if this element directly holds a checkbox or is a tight label row
				const hasInput = el.querySelector("input[type='checkbox']") || el.tagName === "LABEL";
				if (!hasInput) return;
				const row = el.closest("label") || el;
				if ((row.textContent || "").trim().length <= 160) {
					row.style.setProperty("display", "none", "important");
					row.setAttribute("aria-hidden", "true");
				}
			}
		});
	}

	// 2. Hide vendor-promoted integration cards (e.g. Frappe Mail in CRM setup) while
	//    keeping standard providers (Gmail, Outlook, Yahoo, Yandex, SendGrid, SparkPost, Custom).
	//    In CRM SetupEmail.vue, each card is a <button> whose textContent concatenates sibling
	//    <span> labels with no space ("Frappe MailAPI key").
	if (hidePromos && appName === "crm") {
		root.querySelectorAll("div, button, [role='button'], li, span").forEach((el) => {
			if (el.closest("[data-wl-skip]")) return;
			if (el.children.length > 4) return;
			const txt = (el.textContent || "").trim().replace(/\s+/g, " ");
			if (!txt || txt.length > 45) return;
			if (/^frappe\s+mail(\s*api\s*key)?$/i.test(txt)) {
				const card = el.closest("button, [role='button'], li, [class*='w-[70px]']") || el;
				if ((card.textContent || "").trim().length <= 60) {
					card.style.setProperty("display", "none", "important");
					card.setAttribute("aria-hidden", "true");
				}
			}
		});
	}
}

export function scrubDashboardPromotions(root, config, appName) {
	if (!root || root.nodeType !== 1) return;
	const vis = (config && config.visibility) || {};
	if (vis.hide_flow_utility) {
		root.querySelectorAll("aside button, nav button, [class*='sidebar'] button, [class*='Sidebar'] button").forEach((el) => {
			if (el.closest && el.closest("[data-wl-skip]")) return;
			const txt = (el.textContent || "").trim().replace(/\s+/g, " ");
			if (/^flow(\s*ctrl\s*\+\s*i)?$/i.test(txt)) {
				el.style.setProperty("display", "none", "important");
				el.setAttribute("aria-hidden", "true");
			}
		});
	}
	if (appName !== "crm") return;
	if (vis.hide_promotional_integrations === false) return;

	// Hide Frappe CRM's upstream "Install Insights" upsell button on the Dashboard header
	// (InstallInsightsButton.vue) without touching Refresh, Edit, or other controls.
	root.querySelectorAll("button, [role='button'], a").forEach((el) => {
		if (el.closest && el.closest("[data-wl-skip]")) return;
		const txt = (el.textContent || "").trim().replace(/\s+/g, " ");
		if (!txt || txt.length > 40) return;
		if (/^install\s+insights$/i.test(txt)) {
			el.style.setProperty("display", "none", "important");
			el.setAttribute("aria-hidden", "true");
		}
	});
}

function applySpaBrandLogos(config, appName, appCfg) {
	const spaLogo = resolveSquareIcon(config, appName) || resolveAppLogo(config, appName) || FALLBACK_LOGO;
	const brandLabel = (appCfg && appCfg.is_active && appCfg.custom_title) || (config && config.product_name) || (config && config.brand_name) || "Logo";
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

	// 2. Scoped inline SVG replacement for CRM (0 0 300 300) and Helpdesk (0 0 118 118),
	//    including their /setup wizards and portal previews.
	if (appName === "crm") {
		document.querySelectorAll('svg[viewBox="0 0 300 300"], svg[viewBox="0 0 24 24"][class*="text-ink"], svg[viewBox="0 0 20 20"]').forEach((svg) => {
			if (!isBrandLogoContainer(svg)) return;
			if (svg.getAttribute("viewBox") !== "0 0 300 300") return;
			swapInlineBrandSvg(svg, spaLogo, brandLabel);
		});
		// Also swap CRM setup purple logo icons (distinct square rounded SVG with path fill or inline img).
		document.querySelectorAll("img[src*='crm'], img[src*='frappe']").forEach((img) => {
			if (img.closest && img.closest("[data-wl-skip]")) return;
			const src = img.getAttribute("src") || "";
			if (/logo|icon|favicon/i.test(src) && !src.includes("/wl-cache/")) {
				img.setAttribute("src", spaLogo);
				img.style.objectFit = "contain";
			}
		});
	} else if (appName === "helpdesk") {
		document.querySelectorAll('svg[viewBox="0 0 118 118"]').forEach((svg) => {
			if (!isBrandLogoContainer(svg)) return;
			swapInlineBrandSvg(svg, spaLogo, brandLabel);
		});
		// Helpdesk setup wizard renders a ticket brand mark inside an img or rounded box SVG.
		document.querySelectorAll("img[src*='helpdesk'], img[src*='frappe']").forEach((img) => {
			if (img.closest && img.closest("[data-wl-skip]")) return;
			const src = img.getAttribute("src") || "";
			if (/logo|icon|favicon/i.test(src) && !src.includes("/wl-cache/")) {
				img.setAttribute("src", spaLogo);
				img.style.objectFit = "contain";
			}
		});
	} else if (appName === "hrms") {
		document.querySelectorAll("img[src*='hrms'], img[src*='frappe-hr']").forEach((img) => {
			if (img.closest && img.closest("[data-wl-skip]")) return;
			const src = img.getAttribute("src") || "";
			if (/logo|icon|favicon/i.test(src) && !src.includes("/wl-cache/")) {
				img.setAttribute("src", spaLogo);
				img.style.objectFit = "contain";
			}
		});
	} else if (appName === "wiki") {
		document.querySelectorAll("img[src*='/wiki/images/frappe-wiki-logo'], img[src*='/wiki/images/frappe-wiki-favicon']").forEach((img) => {
			if (img.closest && img.closest("[data-wl-skip]")) return;
			img.setAttribute("src", spaLogo);
			img.style.objectFit = "contain";
		});
	}

	// 3. Map every switcher icon across BOTH CRM and Helpdesk Apps menus by target key.
	document.querySelectorAll("img[src]").forEach((img) => {
		if (img.closest && img.closest("[data-wl-skip]")) return;
		const mapped = resolveLogoForSrc(config, img.getAttribute("src"));
		if (mapped && img.getAttribute("src") !== mapped) {
			img.setAttribute("src", mapped);
			img.style.objectFit = "contain";
		}
	});
}

function scrubSpaMenus(root, config, appCfg) {
	if (!root || root.nodeType !== 1) return;
	const hideAbout = isVisibilityHidden(config, appCfg, "about");
	const hideHelp = isVisibilityHidden(config, appCfg, "help");
	const urlPolicyEnabled = (config.url_policy || {}).enabled !== false;

	const menus = root.matches && root.matches("[role='menu'], [data-radix-popper-content-wrapper], [data-reka-popper-content-wrapper], .dropdown-menu")
		? [root]
		: root.querySelectorAll("[role='menu'], [data-radix-popper-content-wrapper], [data-reka-popper-content-wrapper], .dropdown-menu");

	menus.forEach((menu) => {
		menu.querySelectorAll("[role='menuitem'], a[href], button").forEach((item) => {
			const text = (item.textContent || "").trim();
			const lower = text.toLowerCase();
			const href = item.getAttribute("href") || "";
			const aria = (item.getAttribute("aria-label") || "").trim().toLowerCase();

			const isSupport = isUpstreamSupportLabel(text) || isUpstreamSupportLabel(aria) || isUpstreamSupportUrl(href);
			const isUpstreamCloud = lower === "frappe cloud" || lower === "login to frappe cloud";
			const isUpstreamDocs = urlPolicyEnabled && ((lower === "documentation" && isUpstreamVendorUrl(href)) || isUpstreamDocsAction(href));
			const isHiddenAbout = hideAbout && (lower === "about" || aria === "about");
			const isHiddenHelp = hideHelp && (lower === "help" || aria === "help");

			if (isSupport || isUpstreamCloud || isUpstreamDocs || isHiddenAbout || isHiddenHelp) {
				const row = item.closest("[role='menuitem']") || item;
				row.style.setProperty("display", "none", "important");
				row.setAttribute("aria-hidden", "true");
				row.setAttribute("tabindex", "-1");
			}
		});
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
	const customTitle = appCfg.is_active ? (appCfg.custom_title || "").trim() : "";
	const brand = ((config.product_name || config.brand_name) || "").trim();
	const appLabel = customTitle || ({ crm: "CRM", helpdesk: "Helpdesk", hrms: "HR", wiki: "Wiki" }[appName] || appName);
	const fmt = (config.browser_title_format || "").trim();
	const title = fmt && brand
		? fmt.replace(/\{app\}/g, appLabel).replace(/\{brand\}/g, brand)
		: (customTitle || (brand ? `${appLabel} · ${brand}` : appLabel));
	if (title && (document.title.includes("Frappe") || document.title === "Helpdesk" || document.title === "CRM" || document.title === "HR" || document.title === "Wiki")) {
		document.title = title;
	}
	const favicon = (config.assets && config.assets.favicon) || appCfg.custom_favicon || appCfg.custom_logo || (config.assets && config.assets.logo);
	if (favicon) {
		document.querySelectorAll("link[rel~='icon'], link[rel='apple-touch-icon']").forEach((l) => {
			if (l.getAttribute("href") !== favicon) l.setAttribute("href", favicon);
		});
	}

	applySpaBrandLogos(config, appName, appCfg);
	scrubSetupWizards(document.body, config, appName);
	scrubDashboardPromotions(document.body, config, appName);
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
				scrubSetupWizards(document.body, ctx.config, ctx.appName);
				scrubDashboardPromotions(document.body, ctx.config, ctx.appName);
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
