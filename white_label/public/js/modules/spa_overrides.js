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
	resolveCompactSymbol,
	resolveLogoForSrc,
	resolveSquareIcon,
	swapInlineBrandSvg,
} from "./logo_map";
import { getJsAdapter, getJsAdapterForPrefix } from "../adapters/registry";
import { isProtectedElement, swapMatchingBrandImages } from "../adapters/shared";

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
	// Built-in SPA prefix fallback sourced from the JS adapter registry.
	const adapter = getJsAdapterForPrefix(prefix);
	if (adapter && adapter.app_name) {
		return [
			adapter.app_name,
			((config && config.apps) || {})[adapter.app_name] || {
				is_active: false,
				spa: { is_spa: true, route_prefix: adapter.route_prefix || prefix },
			},
		];
	}
	return [null, null];
}

function isBrandLogoContainer(svg, extraProtected) {
	if (!svg || !svg.closest) return false;
	if (isProtectedElement(svg, extraProtected) || svg.closest("article")) return false;
	const vb = svg.getAttribute("viewBox") || "";
	const inChrome = svg.closest("aside, nav, header, [class*='sidebar'], [class*='Sidebar'], [class*='setup'], [class*='Setup'], [class*='login'], [class*='Login']");
	if (inChrome) return true;
	const onSetupPage = typeof window !== "undefined" && window.location && window.location.pathname.includes("/setup");
	if (onSetupPage && /^(0 0 (300 300|118 118|117 117|116 30|80 79))$/.test(vb)) {
		return true;
	}
	if (vb === "0 0 80 79") return true;
	const trigger = svg.closest("button, a");
	return Boolean(trigger && /^(0 0 (300 300|118 118|117 117|116 30|80 79))$/.test(vb));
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
	const extraProt = (appName && getJsAdapter(appName)?.protected_selectors) || [];
	root.querySelectorAll("button, [role='button'], a").forEach((el) => {
		if (isProtectedElement(el, extraProt)) return;
		const txt = (el.textContent || "").trim().replace(/\s+/g, " ");
		if (!txt || txt.length > 40) return;
		if (/^install\s+insights$/i.test(txt)) {
			el.style.setProperty("display", "none", "important");
			el.setAttribute("aria-hidden", "true");
		}
	});
}

function isDarkModeActive() {
	if (typeof document === "undefined") return false;
	const root = document.documentElement;
	if (!root) return false;
	const theme = (root.getAttribute("data-theme") || root.getAttribute("data-theme-mode") || "").toLowerCase();
	if (theme === "dark") return true;
	return Boolean(root.classList && root.classList.contains("dark"));
}

function applySpaBrandLogos(config, appName, appCfg) {
	const dark = isDarkModeActive();
	const spaIcon = resolveSquareIcon(config, appName) || FALLBACK_LOGO;
	const hasExplicitAppLogo = Boolean(appCfg && appCfg.is_active && (appCfg.custom_logo || appCfg.custom_dark_logo));
	const spaHorizontal = hasExplicitAppLogo ? (resolveAppLogo(config, appName, { dark }) || spaIcon) : spaIcon;
	const spaCompact = resolveCompactSymbol(config, appName, { dark }) || spaIcon;
	const spaLogo = spaIcon;
	const brandLabel = (appCfg && appCfg.is_active && appCfg.custom_title) || (config && config.product_name) || (config && config.brand_name) || "Logo";
	const spa = (appCfg && appCfg.spa) || {};

	// Automatically apply each application's primary icon as its SPA browser favicon.
	const appFavicon = (appCfg && appCfg.is_active && (appCfg.custom_favicon || appCfg.custom_square_icon)) || spaIcon;
	if (appFavicon && typeof document !== "undefined") {
		document.querySelectorAll("link[rel~='icon'], link[rel='shortcut icon']").forEach((l) => {
			if (l.getAttribute("href") !== appFavicon) l.setAttribute("href", appFavicon);
		});
	}

	const adapter = getJsAdapter(appName);
	const extraProt = (adapter && adapter.protected_selectors) || [];

	// 1. Replace configured explicit CSS selectors (tagName checked case-insensitively).
	(spa.logo_replace || []).filter(isValidCssSelector).forEach((sel) => {
		try {
			document.querySelectorAll(sel).forEach((el) => {
				if (isProtectedElement(el, extraProt)) return;
				const tag = (el.tagName || "").toLowerCase();
				if (tag === "img") {
					const mapped = resolveLogoForSrc(config, el.getAttribute("src"));
					const rect = el.getBoundingClientRect ? el.getBoundingClientRect() : null;
					const isWide = Boolean(rect && rect.width > 0 && rect.height > 0 && rect.width / rect.height >= 1.8);
					const target = mapped || (isWide ? spaHorizontal : (el.closest && el.closest("aside, [class*='sidebar']") && el.width <= 40 ? spaCompact : spaLogo));
					if (el.getAttribute("src") !== target) el.setAttribute("src", target);
				} else if (tag === "svg" && isBrandLogoContainer(el, extraProt)) {
					swapInlineBrandSvg(el, spaCompact, brandLabel);
				}
			});
		} catch (e) {
			// ignore selector error
		}
	});

	// 2. Scoped inline SVG & brand-image replacement driven by the active JS adapter.
	if (adapter) {
		for (const vb of adapter.inline_svg_viewboxes || []) {
			document.querySelectorAll(`svg[viewBox="${vb}"]`).forEach((svg) => {
				if (!isBrandLogoContainer(svg, extraProt)) return;
				swapInlineBrandSvg(svg, spaLogo, brandLabel);
			});
		}
		if (typeof adapter.logo_match === "function") {
			swapMatchingBrandImages(document, appName, spaLogo, adapter.logo_match, extraProt);
		}
	}

	// 3. Map every switcher icon across BOTH CRM and Helpdesk Apps menus by target key.
	document.querySelectorAll("img[src]").forEach((img) => {
		if (isProtectedElement(img, extraProt)) return;
		const mapped = resolveLogoForSrc(config, img.getAttribute("src"));
		if (mapped && img.getAttribute("src") !== mapped) {
			img.setAttribute("src", mapped);
			img.style.objectFit = "contain";
		}
	});

	// 4. Hide Insights login footer upstream <FrappeLogo viewBox="0 0 102 30"> when hide_powered_by is active.
	if (appName === "insights" && (config.visibility || {}).hide_powered_by !== false) {
		document.querySelectorAll("div.fixed.bottom-4 svg[viewBox='0 0 102 30']").forEach((svg) => {
			if (isProtectedElement(svg, extraProt)) return;
			svg.style.setProperty("display", "none", "important");
			svg.setAttribute("aria-hidden", "true");
		});
	}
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
				if (isProtectedElement(el)) return;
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
				if (isProtectedElement(el)) return;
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

export function applySpaSidebarLabel(config, appName, appCfg) {
	if (typeof document === "undefined" || !config || !appCfg || !appCfg.is_active) return;
	const adapterMeta = getJsAdapter(appName);
	// Safe even when skip_global_text_replacer is true: only touches exact standalone
	// app-chrome brand labels inside sidebar/header elements, never body copy or records.
	const customTitle = (appCfg.custom_title || "").trim();
	const nativeLabel = ((adapterMeta && adapterMeta.display_label) || "").trim();
	if (!customTitle || !nativeLabel || customTitle.toLowerCase() === nativeLabel.toLowerCase()) return;

	const extraProt = (adapterMeta && adapterMeta.protected_selectors) || [];
	const candidates = [nativeLabel.toLowerCase(), `frappe ${nativeLabel.toLowerCase()}`];
	const roots = document.querySelectorAll("aside, nav, header, [class*='sidebar'], [class*='Sidebar']");
	roots.forEach((root) => {
		if (!root || isProtectedElement(root, extraProt)) return;
		root.querySelectorAll("div, span, p, a, h1, h2, h3").forEach((el) => {
			if (el.children && el.children.length > 0) return;
			if (isProtectedElement(el, extraProt)) return;
			// Only touch exact standalone app-chrome brand labels (never body copy/records).
			if (el.closest("table, article, main, .course-card, [role='grid'], [data-testid='query-result']")) return;
			const raw = (el.textContent || "").trim();
			if (!raw || raw.length > 40) return;
			if (candidates.includes(raw.toLowerCase())) {
				el.textContent = customTitle;
			}
		});
	});
	// Also handle non-semantic SPA brand-switcher buttons (e.g. Insights v3 UserDropdown.vue:
	// <button> containing the brand <img alt="logo"> + standalone "Insights" <div> label
	// with no <aside> or .sidebar ancestor).
	document.querySelectorAll("button img[alt='logo'], button img[data-wl-managed], button .wl-brand-replacement-img").forEach((img) => {
		const btn = img.closest && img.closest("button");
		if (!btn || isProtectedElement(btn, extraProt)) return;
		if (btn.closest("table, article, .course-card, [role='grid'], [data-testid='query-result']")) return;
		btn.querySelectorAll("div, span").forEach((el) => {
			if (el.children && el.children.length > 0) return;
			const raw = (el.textContent || "").trim();
			if (!raw || raw.length > 40) return;
			if (candidates.includes(raw.toLowerCase())) {
				el.textContent = customTitle;
			}
		});
	});
}

export function applySpaOnboardingLabels(config, appName, appCfg) {
	if (typeof document === "undefined" || !config || !appName) return;
	// Currently scoped specifically to exact upstream onboarding headings
	// inside SPAs that intentionally skip global text replacement (e.g. LMS
	// protects instructor-authored courses, lessons, quizzes, and certificates).
	if (appName !== "lms") return;
	const adapterMeta = getJsAdapter(appName);
	const extraProt = (adapterMeta && adapterMeta.protected_selectors) || [];
	const appLabel =
		(appCfg && appCfg.is_active && (appCfg.custom_title || "").trim()) ||
		(adapterMeta && adapterMeta.display_label) ||
		"Learning";
	const roots = document.querySelectorAll ? document.querySelectorAll("div, h1, h2, h3, h4, p, span") : [];
	roots.forEach((el) => {
		if (!el || (el.children && el.children.length > 0)) return;
		if (isProtectedElement(el, extraProt)) return;
		if (el.closest && el.closest("table, article, .course-card, .course-description, .course-lesson-content, .quiz-question, [role='grid'], [data-testid='query-result']")) return;
		const raw = (el.textContent || "").trim();
		if (!raw || raw.length > 60) return;
		if (/^Welcome to Frappe Learning$/i.test(raw)) {
			el.textContent = `Welcome to ${appLabel}`;
		}
	});
}

export function applySpaTitle(config, appName, appCfg) {
	if (typeof document === "undefined" || !config || !appCfg) return;
	const customTitle = appCfg.is_active ? (appCfg.custom_title || "").trim() : "";
	const brand = ((config.product_name || config.brand_name) || "").trim();
	const adapterMeta = getJsAdapter(appName);
	const nativeLabel = (adapterMeta && adapterMeta.display_label) || appName;
	const appLabel = customTitle || nativeLabel;
	const fmt = (config.browser_title_format || "").trim();
	const title = fmt && brand
		? fmt.replace(/\{app\}/g, appLabel).replace(/\{brand\}/g, brand)
		: (customTitle || (brand ? `${appLabel} · ${brand}` : appLabel));
	const cur = (document.title || "").trim();
	if (!cur) return;
	// Guard against degenerate leading-separator titles (e.g. "| Raven" or "| Brand")
	// emitted during SPA onboarding/loading when no channel/page prefix is present.
	if (/^[|\-·]\s*\S*/.test(cur)) {
		if (title && document.title !== title) document.title = title;
		return;
	}
	if (
		title &&
		(cur.includes("Frappe") ||
			cur === appLabel ||
			["Helpdesk", "CRM", "HR", "Wiki", "Insights", "Raven", "Learning", "Lending"].includes(cur))
	) {
		if (document.title !== title) document.title = title;
		return;
	}
	// Replace trailing upstream app suffix (e.g. "Workbooks | Insights" -> "Workbooks | Intelligence")
	// without modifying the customer page or workbook title prefix.
	if (customTitle && nativeLabel && customTitle.toLowerCase() !== nativeLabel.toLowerCase()) {
		const escaped = nativeLabel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
		const suffixRe = new RegExp(`(\\s*[|\\-·]\\s*)${escaped}$`, "i");
		if (suffixRe.test(cur)) {
			const next = cur.replace(suffixRe, `$1${customTitle}`).trim();
			if (/^[|\-·]/.test(next)) {
				if (title && document.title !== title) document.title = title;
			} else if (next !== cur) {
				document.title = next;
			}
		}
	}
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
	applySpaTitle(config, appName, appCfg);
	const favicon =
		(appCfg && appCfg.is_active && (appCfg.custom_favicon || appCfg.custom_square_icon || appCfg.custom_compact_symbol)) ||
		(config.assets && (config.assets.favicon || config.assets.square_icon)) ||
		(appCfg && appCfg.is_active && appCfg.custom_logo) ||
		(config.assets && config.assets.logo);
	if (favicon) {
		document.querySelectorAll("link[rel~='icon'], link[rel='apple-touch-icon']").forEach((l) => {
			if (l.getAttribute("href") !== favicon) l.setAttribute("href", favicon);
		});
	}

	applySpaBrandLogos(config, appName, appCfg);
	applySpaSidebarLabel(config, appName, appCfg);
	applySpaOnboardingLabels(config, appName, appCfg);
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
				applySpaTitle(ctx.config, ctx.appName, ctx.appCfg);
				applySpaBrandLogos(ctx.config, ctx.appName, ctx.appCfg);
				applySpaSidebarLabel(ctx.config, ctx.appName, ctx.appCfg);
				applySpaOnboardingLabels(ctx.config, ctx.appName, ctx.appCfg);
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
