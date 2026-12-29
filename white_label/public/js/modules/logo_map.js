// Shared helpers for asset validation, switcher app-key mapping,
// upstream URL/support detection, and safe CSS selector checks.
import { buildSwitcherLogoMap } from "../adapters/registry";
import { isProtectedElement } from "../adapters/shared";

export const FALLBACK_LOGO = "/assets/white_label/images/white-label-logo.svg";

// Observed switcher image paths mapped to their target app technical key,
// sourced from the JS adapter registry.
export const SWITCHER_IMAGE_MAP = buildSwitcherLogoMap();

const UPSTREAM_VENDOR_HOSTS = [
	"frappe.io",
	"frappeframework.com",
	"frappecloud.com",
	"erpnext.com",
	"frappecrm.com",
	"frappehelpdesk.com",
	"frappeinsights.com",
];

const UPSTREAM_SUPPORT_LABELS = new Set([
	"frappe support",
	"erpnext support",
	"support.frappe.io",
]);

export function escapeHtml(s) {
	return String(s ?? "").replace(/[&<>"']/g, (c) => ({
		"&": "&amp;",
		"<": "&lt;",
		">": "&gt;",
		'"': "&quot;",
		"'": "&#39;",
	}[c]));
}

export function escapeAttr(s) {
	return escapeHtml(s);
}

export function sanitizeCss(css) {
	if (!css) return "";
	return String(css).replace(/<\/style/gi, "<\\/style");
}

export function isValidCssSelector(selector) {
	if (!selector || typeof selector !== "string") return false;
	const trimmed = selector.trim();
	if (!trimmed) return false;
	try {
		// Standard browser CSS check — rejects Playwright pseudo-selectors like :has-text()
		document.createDocumentFragment().querySelector(trimmed);
		return true;
	} catch (e) {
		return false;
	}
}

export function isSafeAssetUrl(url) {
	if (!url || typeof url !== "string") return false;
	const raw = url.trim();
	if (!raw || /[\r\n\0]/.test(raw)) return false;
	if (raw.startsWith("/") && !raw.startsWith("//")) {
		return !raw.toLowerCase().startsWith("/private/");
	}
	try {
		const parsed = new URL(raw, window.location.origin);
		if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return false;
		if (parsed.pathname.toLowerCase().startsWith("/private/")) return false;
		return true;
	} catch (e) {
		return false;
	}
}

function hostMatches(host, domain) {
	const h = String(host || "").toLowerCase().replace(/\.$/, "");
	const d = String(domain || "").toLowerCase().replace(/\.$/, "");
	return h === d || h.endsWith(`.${d}`);
}

function parseUrlSafe(raw) {
	const base = typeof window !== "undefined" && window.location ? window.location.origin : "https://localhost";
	return new URL(raw, base);
}

export function isUpstreamVendorUrl(url) {
	if (!url || typeof url !== "string") return false;
	const raw = url.trim();
	if (!raw || (raw.startsWith("/") && !raw.startsWith("//"))) return false;
	try {
		const parsed = parseUrlSafe(raw);
		const host = (parsed.hostname || "").toLowerCase();
		if (UPSTREAM_VENDOR_HOSTS.some((v) => hostMatches(host, v))) return true;
		if (hostMatches(host, "github.com")) {
			const path = (parsed.pathname || "").toLowerCase();
			if (path === "/frappe" || path.startsWith("/frappe/")) return true;
		}
		return false;
	} catch (e) {
		return false;
	}
}

export function isUpstreamSupportUrl(url) {
	if (!url || typeof url !== "string") return false;
	const raw = url.trim();
	if (!raw || (raw.startsWith("/") && !raw.startsWith("//"))) return false;
	try {
		const parsed = parseUrlSafe(raw);
		const host = (parsed.hostname || "").toLowerCase();
		const path = (parsed.path || parsed.pathname || "").toLowerCase();
		if (host === "support.frappe.io" || hostMatches(host, "support.frappe.io")) return true;
		if (hostMatches(host, "frappe.io") && (path === "/support" || path.startsWith("/support/") || path === "/help" || path.startsWith("/help/"))) {
			return true;
		}
		if (hostMatches(host, "frappecloud.com") && (path === "/support" || path.startsWith("/support/"))) {
			return true;
		}
		if (hostMatches(host, "erpnext.com") && (path === "/support" || path.startsWith("/support/"))) {
			return true;
		}
		return false;
	} catch (e) {
		return false;
	}
}

export function isUpstreamSupportLabel(label) {
	if (!label) return false;
	return UPSTREAM_SUPPORT_LABELS.has(String(label).trim().toLowerCase());
}

export function isUpstreamSupportAction(fnOrString) {
	if (!fnOrString) return false;
	const src = typeof fnOrString === "function" ? Function.prototype.toString.call(fnOrString) : String(fnOrString);
	const lower = src.toLowerCase();
	return (
		lower.includes("support.frappe.io") ||
		lower.includes("frappe.io/support") ||
		lower.includes("frappecloud.com/support") ||
		lower.includes("erpnext.com/support")
	);
}

export function isUpstreamDocsAction(fnOrString) {
	if (!fnOrString) return false;
	const src = typeof fnOrString === "function" ? Function.prototype.toString.call(fnOrString) : String(fnOrString);
	const lower = src.toLowerCase();
	return (
		lower.includes("docs.frappe.io") ||
		lower.includes("docs.frappecrm.com") ||
		lower.includes("docs.frappehelpdesk.com") ||
		lower.includes("docs.frappeinsights.com") ||
		lower.includes("docs.erpnext.com") ||
		lower.includes("frappeframework.com") ||
		lower.includes("discuss.frappe.io")
	);
}

const UPSTREAM_DOCS_LABELS = new Set([
	"documentation",
	"docs",
	"user documentation",
	"frappe documentation",
	"erpnext documentation",
	"helpdesk documentation",
	"crm documentation",
]);

const UPSTREAM_COMMUNITY_LABELS = new Set([
	"user forum",
	"discuss",
	"community",
	"report an issue",
	"frappe cloud",
	"login to frappe cloud",
]);

export function isUpstreamDocsLabel(label) {
	if (!label) return false;
	return UPSTREAM_DOCS_LABELS.has(String(label).trim().toLowerCase());
}

export function isGenericSupportLabel(label) {
	if (!label) return false;
	const l = String(label).trim().toLowerCase();
	return l === "support" || UPSTREAM_SUPPORT_LABELS.has(l);
}

export function isUpstreamCommunityLabel(label) {
	if (!label) return false;
	return UPSTREAM_COMMUNITY_LABELS.has(String(label).trim().toLowerCase());
}

export function resolveApprovedDocs(config) {
	if (!config || !config.docs_url) return null;
	const url = String(config.docs_url).trim();
	if (!url || isUpstreamVendorUrl(url)) return null;
	if (!url.startsWith("/") || url.startsWith("//")) {
		try {
			const parsed = new URL(url);
			if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return null;
		} catch (e) {
			return null;
		}
	}
	return { url, label: "Documentation" };
}

export function resolveApprovedSupport(config) {
	if (!config || !config.support_url) return null;
	const url = String(config.support_url).trim();
	if (!url || isUpstreamVendorUrl(url)) return null;
	if (!url.startsWith("/") || url.startsWith("//")) {
		try {
			const parsed = new URL(url);
			if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return null;
		} catch (e) {
			return null;
		}
	}
	const brand = config.brand_name && String(config.brand_name).trim();
	const label = (config.support_menu_label && String(config.support_menu_label).trim())
		|| (brand ? `${brand} Support` : "Support");
	return { url, label };
}

export function generateMonogramDataUrl(brandName, bgColor) {
	const text = String(brandName || "").trim();
	const raw = text ? text[0].toUpperCase() : "A";
	const letter = /^[A-Z0-9]$/.test(raw) ? raw : "A";
	const color = /^#[0-9a-fA-F]{3,8}$/.test(String(bgColor || "").trim()) ? String(bgColor).trim() : "#475569";
	const svg =
		`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">` +
		`<rect width="64" height="64" rx="14" fill="${color}"/>` +
		`<text x="32" y="34" text-anchor="middle" dominant-baseline="central" ` +
		`font-family="system-ui,-apple-system,sans-serif" font-size="34" font-weight="700" fill="#FFFFFF">${letter}</text>` +
		`</svg>`;
	return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

export function resolveSquareIcon(config, appKey) {
	if (!config) return FALLBACK_LOGO;
	const appCfg = (config.apps || {})[appKey];
	// 1. Application-specific square icon (prefer true square/symbol before wide logo)
	if (appCfg && appCfg.is_active) {
		if (isSafeAssetUrl(appCfg.custom_square_icon)) return appCfg.custom_square_icon;
		if (isSafeAssetUrl(appCfg.custom_compact_symbol)) return appCfg.custom_compact_symbol;
		if (isSafeAssetUrl(appCfg.custom_favicon)) return appCfg.custom_favicon;
		if (isSafeAssetUrl(appCfg.custom_logo)) return appCfg.custom_logo;
	}
	const assets = config.assets || {};
	// 2. Configured square brand icon
	if (isSafeAssetUrl(assets.square_icon)) return assets.square_icon;
	// 3. Configured PWA icon
	if (isSafeAssetUrl(assets.pwa_icon)) return assets.pwa_icon;
	// 4. Generated neutral branded monogram (never stretches wide horizontal logos!)
	const brand = config.product_name || config.brand_name;
	if (brand) {
		const primary = config.theme && config.theme.vars && config.theme.vars["--wl-primary"];
		return generateMonogramDataUrl(brand, primary);
	}
	// 5. Neutral bundled fallback
	return FALLBACK_LOGO;
}

export function resolveAppLogo(config, appKey, opts = {}) {
	if (!config) return FALLBACK_LOGO;
	const dark = Boolean(opts && opts.dark);
	const appCfg = (config.apps || {})[appKey];
	const assets = config.assets || {};
	if (dark) {
		if (appCfg && appCfg.is_active && isSafeAssetUrl(appCfg.custom_dark_logo)) {
			return appCfg.custom_dark_logo;
		}
		if (isSafeAssetUrl(assets.dark_logo)) return assets.dark_logo;
	}
	if (appCfg && appCfg.is_active && isSafeAssetUrl(appCfg.custom_logo)) {
		return appCfg.custom_logo;
	}
	if (isSafeAssetUrl(assets.navbar_logo)) return assets.navbar_logo;
	if (isSafeAssetUrl(assets.logo)) return assets.logo;
	return FALLBACK_LOGO;
}

export function resolveCompactSymbol(config, appKey, opts = {}) {
	if (!config) return FALLBACK_LOGO;
	const dark = Boolean(opts && opts.dark);
	const appCfg = (config.apps || {})[appKey];
	if (appCfg && appCfg.is_active) {
		if (dark && isSafeAssetUrl(appCfg.custom_dark_compact_symbol)) {
			return appCfg.custom_dark_compact_symbol;
		}
		if (isSafeAssetUrl(appCfg.custom_compact_symbol)) return appCfg.custom_compact_symbol;
		if (isSafeAssetUrl(appCfg.custom_square_icon)) return appCfg.custom_square_icon;
	}
	return resolveSquareIcon(config, appKey);
}

export function resolveAppKeyFromSrc(src) {
	if (!src || typeof src !== "string") return null;
	let pathname = src;
	try {
		pathname = new URL(src, window.location.origin).pathname;
	} catch (e) {
		pathname = src.split("?")[0].split("#")[0];
	}
	if (Object.prototype.hasOwnProperty.call(SWITCHER_IMAGE_MAP, pathname)) {
		return SWITCHER_IMAGE_MAP[pathname];
	}
	for (const [pattern, key] of Object.entries(SWITCHER_IMAGE_MAP)) {
		if (pathname.endsWith(pattern)) return key;
	}
	return null;
}

export function resolveLogoForSrc(config, src) {
	const appKey = resolveAppKeyFromSrc(src);
	if (!appKey) return null;
	return resolveSquareIcon(config, appKey);
}

export function isVisibilityHidden(config, appCfg, key) {
	const globalVis = (config && config.visibility) || {};
	if (key === "about") return Boolean(globalVis.hide_about_dialog || (appCfg && appCfg.hide_about));
	if (key === "help") return Boolean(globalVis.hide_help_menu || (appCfg && appCfg.hide_help));
	if (key === "onboarding") return Boolean(globalVis.hide_onboarding_tours || (appCfg && appCfg.hide_onboarding_tours));
	if (key === "setup") return Boolean(globalVis.hide_setup_wizard || (appCfg && appCfg.hide_setup_wizard));
	return false;
}

export function ensureStyleTag(dataKey, cssText) {
	const existing = document.head.querySelector(`style[data-wl="${dataKey}"]`);
	if (!cssText) {
		if (existing) existing.remove();
		return null;
	}
	const style = existing || document.createElement("style");
	style.dataset.wl = dataKey;
	style.textContent = sanitizeCss(cssText);
	if (!existing) document.head.appendChild(style);
	return style;
}

export function removeWlStyles(prefix) {
	document.head.querySelectorAll(`style[data-wl^="${prefix}"]`).forEach((el) => el.remove());
}

/**
 * Vue-safe replacement of an inline brand <svg>: hides the SVG in place
 * (preserving Vue's virtual DOM ownership) and inserts/updates a sibling <img>.
 */
export function swapInlineBrandSvg(svg, logoUrl, altText) {
	if (!svg || !logoUrl || !svg.parentNode || isProtectedElement(svg)) return false;
	const existing = svg.nextElementSibling;
	if (existing && existing.dataset && existing.dataset.wlBrandReplacement === "1") {
		if (existing.getAttribute("src") !== logoUrl) existing.setAttribute("src", logoUrl);
		if (altText && existing.getAttribute("alt") !== altText) existing.setAttribute("alt", altText);
		svg.classList.add("wl-hidden-brand-svg");
		svg.dataset.wlReplacedSvg = "1";
		return true;
	}

	const img = document.createElement("img");
	img.src = logoUrl;
	img.alt = altText || svg.getAttribute("aria-label") || "Logo";
	img.dataset.wlBrandReplacement = "1";
	img.className = "wl-brand-replacement-img";

	const rect = svg.getBoundingClientRect ? svg.getBoundingClientRect() : null;
	const w = (rect && rect.width) || svg.getAttribute("width");
	const h = (rect && rect.height) || svg.getAttribute("height");
	if (w && Number(w) > 0 && Number(w) <= 64) {
		img.style.width = `${Math.round(Number(w))}px`;
	} else {
		img.style.width = "100%";
	}
	if (h && Number(h) > 0 && Number(h) <= 64) {
		img.style.height = `${Math.round(Number(h))}px`;
	} else {
		img.style.height = "100%";
	}
	img.style.borderRadius = getComputedStyle(svg).borderRadius || "4px";

	svg.classList.add("wl-hidden-brand-svg");
	svg.dataset.wlReplacedSvg = "1";
	svg.setAttribute("aria-hidden", "true");
	svg.parentNode.insertBefore(img, svg.nextSibling);
	return true;
}
