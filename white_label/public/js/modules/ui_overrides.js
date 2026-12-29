// Surgical Desk & Apps-screen UI overrides:
// - Removes upstream "Frappe Support" (and renamed upstream support links)
//   BEFORE frappe.ui.Dropdown renders, plus defense-in-depth on rendered menus.
// - Respects global/per-app About, Help, Onboarding, and Setup Wizard flags.
// - Replaces switcher and header logos via explicit target-key mapping.
// - Uses one scoped, idempotent MutationObserver with clean teardown.

import {
	FALLBACK_LOGO,
	ensureStyleTag,
	escapeAttr,
	escapeHtml,
	isGenericSupportLabel,
	isSafeAssetUrl,
	isUpstreamCommunityLabel,
	isUpstreamDocsAction,
	isUpstreamDocsLabel,
	isUpstreamSupportAction,
	isUpstreamSupportLabel,
	isUpstreamSupportUrl,
	isUpstreamVendorUrl,
	resolveAppLogo,
	resolveApprovedDocs,
	resolveApprovedSupport,
	resolveLogoForSrc,
	resolveSquareIcon,
	swapInlineBrandSvg,
} from "./logo_map";
import { buildLabelAliasMap } from "../adapters/registry";
import { isProtectedElement } from "../adapters/shared";

const _LABEL_ALIAS_MAP = buildLabelAliasMap();

let uiObserver = null;
let themeObserver = null;
let routerBound = false;
let dropdownPatched = false;
let desktopAvatarPatched = false;
let latestConfig = null;

function formatBrowserTitle(config, appLabel) {
	const brand = String((config && (config.product_name || config.brand_name)) || "").trim();
	const fmt = String((config && config.browser_title_format) || "").trim();
	if (fmt && brand) {
		return fmt.replace(/\{app\}/g, appLabel || brand).replace(/\{brand\}/g, brand);
	}
	return brand || appLabel || "";
}

function applyDeskTitle(config) {
	if (typeof document === "undefined" || !config || !config.enabled) return;
	const cur = (document.title || "").trim();
	if (!cur) return;
	if (/frappe|erpnext/i.test(cur)) {
		const appPart = cur.replace(/\s*[-·|]\s*(frappe(\s+framework)?|erpnext)/gi, "").trim();
		const next = formatBrowserTitle(config, appPart && appPart.toLowerCase() !== cur.toLowerCase() ? appPart : "");
		if (next && next !== cur) document.title = next;
	}
}

function applyVisibilityCss(visibility) {
	const rules = [];
	if (visibility.hide_help_menu) {
		rules.push(".navbar .dropdown.help-dropdown, [data-original-title='Help']{display:none !important;}");
	}
	if (visibility.hide_keyboard_shortcuts) {
		rules.push(".dropdown-item[onclick*='show_shortcuts']{display:none !important;}");
	}
	if (visibility.hide_powered_by) {
		rules.push(".powered, .powered-by, [class*='powered-by']{display:none !important;}");
	}
	if (visibility.hide_release_notes) {
		rules.push("[data-original-title='Release Notes'], .release-notes{display:none !important;}");
	}
	if (visibility.hide_flow_utility) {
		rules.push("button.dock-item[aria-label='Flow'], button[aria-label='Flow'].dock-item{display:none !important;}");
	}
	ensureStyleTag("visibility", rules.join("\n"));
}

function applyNavbarLogoCss(config) {
	const raw = Number(config && config.navbar_logo_height);
	const desktopH = Number.isFinite(raw) && raw > 0 ? Math.max(12, Math.min(48, Math.round(raw))) : 22;
	const mobileH = Math.max(18, Math.min(20, Math.round(desktopH * 0.86)));
	const rules = [
		`.navbar-brand, .navbar-home, .desktop-navbar .navbar-home, .desktop-header .navbar-home { display: inline-flex !important; align-items: center !important; padding-left: 16px !important; margin-left: 0 !important; }`,
		`.navbar-brand > .navbar-home, .navbar-brand .navbar-home { padding-left: 0 !important; }`,
		`.desktop-navbar { padding-left: 0 !important; }`,
		`.navbar-brand img, .navbar-home img, .desktop-navbar .navbar-home img, .desktop-header .navbar-home img, header.navbar img.app-logo { height: ${desktopH}px !important; max-height: ${desktopH}px !important; max-width: 120px !important; width: auto !important; object-fit: contain !important; display: block !important; vertical-align: middle !important; }`,
		`@media (max-width: 640px) { .navbar-brand img, .navbar-home img, .desktop-navbar .navbar-home img, .desktop-header .navbar-home img, header.navbar img.app-logo { height: ${mobileH}px !important; max-height: 20px !important; max-width: 110px !important; width: auto !important; } }`,
	];
	ensureStyleTag("navbar-logo", rules.join("\n"));
}

/**
 * Filter dropdown option trees BEFORE Frappe renders them into the DOM.
 * Works for DesktopPage avatar menu (My Settings, Toggle Theme, About,
 * Frappe Support, Logout), SidebarHeader menus, and nested Help submenus.
 */
export function filterDropdownOptions(options, config, { insertSupportAtEnd = false } = {}) {
	if (!Array.isArray(options) || !config || !config.enabled) return options;
	const visibility = config.visibility || {};
	const approvedSupport = resolveApprovedSupport(config);
	const approvedDocs = resolveApprovedDocs(config);
	const urlPolicyEnabled = (config.url_policy || {}).enabled !== false;

	let hasApprovedSupport = false;
	const rawOut = [];

	for (const raw of options) {
		if (!raw || typeof raw !== "object") {
			rawOut.push(raw);
			continue;
		}
		const item = { ...raw };
		const label = String(item.label || item.item_label || "").trim();
		const lowerLabel = label.toLowerCase();
		const href = item.href || item.route || "";
		const action = item.onclick || item.onClick || item.action || "";

		// Upstream support (including bare "Support" without href/action).
		if (isUpstreamSupportLabel(label) || isUpstreamSupportUrl(href) || isUpstreamSupportAction(action) || isGenericSupportLabel(label)) {
			if (approvedSupport) {
				if (hasApprovedSupport) continue;
				hasApprovedSupport = true;
				item.label = approvedSupport.label;
				item.href = approvedSupport.url;
				delete item.onclick;
				delete item.onClick;
				rawOut.push(item);
			}
			continue;
		}
		// Upstream docs links/labels.
		if (urlPolicyEnabled && (isUpstreamDocsLabel(label) || isUpstreamDocsAction(action))) {
			if (approvedDocs) {
				item.href = approvedDocs.url;
				delete item.onclick;
				delete item.onClick;
				rawOut.push(item);
			}
			continue;
		}
		// Upstream community / Frappe Cloud promotions.
		if (urlPolicyEnabled && (isUpstreamCommunityLabel(label) || isUpstreamVendorUrl(href))) {
			continue;
		}
		// Visibility flags.
		if (visibility.hide_about_dialog && (lowerLabel === "about" || String(action).includes("show_about"))) {
			continue;
		}
		if (visibility.hide_keyboard_shortcuts && (lowerLabel.includes("keyboard shortcut") || String(action).includes("show_shortcuts"))) {
			continue;
		}
		if (visibility.hide_release_notes && (lowerLabel.includes("release note") || String(action).includes("change_log"))) {
			continue;
		}
		if (visibility.hide_help_menu && lowerLabel === "help") {
			continue;
		}

		if (approvedSupport && (href === approvedSupport.url || lowerLabel === approvedSupport.label.toLowerCase())) {
			if (hasApprovedSupport) continue;
			hasApprovedSupport = true;
		}

		if (Array.isArray(item.options)) {
			item.options = filterDropdownOptions(item.options, config);
			if (item.group !== undefined && item.options.length === 0) continue;
		}
		if (Array.isArray(item.submenu)) {
			item.submenu = filterDropdownOptions(item.submenu, config);
			if (item.submenu.length === 0 && lowerLabel === "help") continue;
		}

		rawOut.push(item);
	}

	// Collapse duplicate, leading, and trailing separators.
	const out = [];
	for (const item of rawOut) {
		const isSep = item && typeof item === "object" && item.type === "separator";
		if (isSep) {
			if (out.length === 0) continue;
			const prev = out[out.length - 1];
			if (prev && prev.type === "separator") continue;
		}
		out.push(item);
	}
	while (out.length && out[out.length - 1] && out[out.length - 1].type === "separator") {
		out.pop();
	}

	if (insertSupportAtEnd && approvedSupport && !hasApprovedSupport) {
		const supportRow = {
			icon: "life-buoy",
			label: approvedSupport.label,
			onclick: () => window.open(approvedSupport.url, "_blank", "noopener"),
		};
		const logoutIdx = out.findIndex((i) => String((i && (i.label || i.item_label)) || "").trim().toLowerCase() === "logout");
		if (logoutIdx >= 0) {
			out.splice(logoutIdx, 0, supportRow);
		} else {
			out.push(supportRow);
		}
	}

	return out;
}

function patchFrappeDropdown() {
	if (dropdownPatched || typeof frappe === "undefined" || !frappe.ui || typeof frappe.ui.Dropdown !== "function") {
		return;
	}
	const OriginalDropdown = frappe.ui.Dropdown;
	class BrandedDropdown extends OriginalDropdown {
		constructor(opts = {}, ...rest) {
			const cfg = latestConfig;
			if (cfg && cfg.enabled && opts && Array.isArray(opts.options)) {
				const isAvatarMenu = Boolean(
					opts.trigger &&
					((opts.trigger.jquery && opts.trigger.is(".desktop-avatar")) ||
						(opts.trigger.matches && opts.trigger.matches(".desktop-avatar")))
				);
				opts = {
					...opts,
					options: filterDropdownOptions(opts.options, cfg, { insertSupportAtEnd: isAvatarMenu }),
				};
			}
			super(opts, ...rest);
		}
	}
	frappe.ui.Dropdown = BrandedDropdown;
	dropdownPatched = true;
}

function patchDesktopAvatar() {
	if (desktopAvatarPatched || typeof frappe === "undefined" || !frappe.ui || !frappe.ui.DesktopPage) {
		return;
	}
	const proto = frappe.ui.DesktopPage.prototype;
	if (!proto || typeof proto.setup_avatar !== "function") return;
	const origSetupAvatar = proto.setup_avatar;
	proto.setup_avatar = function (...args) {
		// Dropdown constructor already filters menu items before render.
		patchFrappeDropdown();
		return origSetupAvatar.apply(this, args);
	};
	desktopAvatarPatched = true;
}

function overrideAboutDialog(config) {
	if (typeof frappe === "undefined" || !frappe.ui) return;
	const hide = Boolean(config.visibility && config.visibility.hide_about_dialog);
	const handler = function () {
		if (hide) return;
		try {
			const d = new frappe.ui.Dialog({
				title: config.product_name || config.brand_name || "About",
				fields: [
					{
						fieldtype: "HTML",
						fieldname: "about",
						options: buildAboutHtml(config),
					},
				],
			});
			d.show();
		} catch (e) {
			// ignore dialog error
		}
	};

	if (frappe.ui.toolbar) {
		frappe.ui.toolbar.show_about = handler;
	}
	if (frappe.ui.misc) {
		frappe.ui.misc.about = handler;
	}
}

function buildAboutHtml(config) {
	const brand = (config && (config.product_name || config.brand_name)) || "";
	const company = (config && config.company_name) || "";
	const tagline = (config && config.tagline) || "";
	const supportEmail = (config && config.support_email) || "";
	const websiteUrl = (config && config.website_url) || "";
	const approvedSupport = resolveApprovedSupport(config);
	const approvedDocs = resolveApprovedDocs(config);
	const rawLogo = (config && config.assets && config.assets.logo) || "";
	const logo = isSafeAssetUrl(rawLogo) ? rawLogo : "";

	const lines = [];
	if (logo) {
		lines.push(`<div style="text-align:center;margin-bottom:12px"><img src="${escapeAttr(logo)}" alt="${escapeAttr(brand || "Logo")}" style="max-height:64px;object-fit:contain"></div>`);
	}
	if (brand) lines.push(`<h4 style="text-align:center;margin:0">${escapeHtml(brand)}</h4>`);
	if (company && company !== brand) lines.push(`<p style="text-align:center;margin:4px 0 0;font-size:12px;color:var(--text-muted,#6c757d)">${escapeHtml(company)}</p>`);
	if (tagline) lines.push(`<p style="text-align:center;color:var(--text-muted,#6c757d)">${escapeHtml(tagline)}</p>`);

	const support = [];
	if (supportEmail) support.push(`<a href="mailto:${escapeAttr(supportEmail)}">${escapeHtml(supportEmail)}</a>`);
	if (approvedSupport) {
		support.push(`<a href="${escapeAttr(approvedSupport.url)}" target="_blank" rel="noopener">${escapeHtml(approvedSupport.label)}</a>`);
	}
	if (approvedDocs) {
		support.push(`<a href="${escapeAttr(approvedDocs.url)}" target="_blank" rel="noopener">${escapeHtml(approvedDocs.label)}</a>`);
	}
	if (websiteUrl && isSafeAssetUrl(websiteUrl)) {
		support.push(`<a href="${escapeAttr(websiteUrl)}" target="_blank" rel="noopener">Website</a>`);
	}
	if (support.length) lines.push(`<p style="text-align:center">${support.join(" · ")}</p>`);

	// Preserve accessible open-source license notice without vendor marketing links.
	lines.push(
		`<details data-wl-legal="1" style="margin-top:16px;font-size:12px;color:var(--text-muted,#6c757d)">` +
		`<summary style="cursor:pointer;text-align:center">Open Source Licenses &amp; Notices</summary>` +
		`<p style="margin:8px 0 0;text-align:center">This platform incorporates open-source software licensed under MIT and GPLv3. Copyright notices remain with their respective authors and contributors.</p>` +
		`</details>`
	);

	return lines.join("");
}

function hideOnboardingTours(config) {
	if (!config.visibility || !config.visibility.hide_onboarding_tours) {
		ensureStyleTag("tour", "");
		return;
	}
	try {
		if (typeof frappe !== "undefined") {
			// Clear ONLY optional onboarding tours — NEVER falsify frappe.boot.setup_complete.
			if (frappe.boot) {
				frappe.boot.onboarding_tours = [];
			}
			if (frappe.ui && frappe.ui.init_onboarding_tour) frappe.ui.init_onboarding_tour = () => {};
			if (frappe.tour && frappe.tour.init) frappe.tour.init = () => {};
		}
	} catch (e) {
		// ignore
	}
	ensureStyleTag(
		"tour",
		".onboarding-step,.onboarding-tour,.onboarding-widget-box,.widget.onboarding-widget-box,.module-onboarding,.driver-popover,.tour-step{display:none !important;}"
	);
}

function hideSetupWizard(config) {
	// Never falsify frappe.boot.setup_complete or suppress frappe.setup.show on
	// an incomplete site — doing so creates an infinite /desk <-> setup-wizard
	// redirect loop. Mandatory initial setup remains intact and branded via
	// Desk logos, theme, and title overrides.
	if (!config || !config.visibility || !config.visibility.hide_setup_wizard) return;
	if (typeof frappe !== "undefined" && frappe.boot && frappe.boot.setup_complete) {
		// Suppress only optional post-setup prompts on already-completed sites.
		ensureStyleTag("setup-prompt", ".setup-wizard-prompt,.onboarding-wizard-prompt{display:none !important;}");
	}
}

function scrubRenderedMenus(root, config) {
	if (!root || root.nodeType !== 1 || !config || !config.enabled) return;
	const menus = root.matches && root.matches("[role='menu'], .dropdown-menu, .es-dropdown-menu")
		? [root]
		: root.querySelectorAll("[role='menu'], .dropdown-menu, .es-dropdown-menu");
	const visibility = config.visibility || {};

	menus.forEach((menu) => {
		menu.querySelectorAll("[role='menuitem'], .dropdown-item, li > a, li > button").forEach((item) => {
			if (item.dataset && item.dataset.wlChecked === "1") return;
			const text = (item.textContent || "").trim();
			const lower = text.toLowerCase();
			const href = item.getAttribute("href") || "";
			const onclick = item.getAttribute("onclick") || "";
			const aria = (item.getAttribute("aria-label") || "").trim().toLowerCase();
			const title = (item.getAttribute("title") || "").trim().toLowerCase();

			const isSupport =
				isUpstreamSupportLabel(text) ||
				isUpstreamSupportLabel(aria) ||
				isUpstreamSupportLabel(title) ||
				isUpstreamSupportUrl(href) ||
				isUpstreamSupportAction(onclick);

			const isHiddenAbout = visibility.hide_about_dialog && (lower === "about" || aria === "about" || onclick.includes("show_about"));
			const isHiddenShortcuts = visibility.hide_keyboard_shortcuts && (lower.includes("keyboard shortcut") || onclick.includes("show_shortcuts"));
			const isHiddenRelease = visibility.hide_release_notes && (lower.includes("release note") || onclick.includes("change_log"));

			if (isSupport || isHiddenAbout || isHiddenShortcuts || isHiddenRelease) {
				const li = item.closest("li");
				if (li && li.children.length === 1) li.remove();
				else item.remove();
				return;
			}
			if (item.dataset) item.dataset.wlChecked = "1";
		});
	});
}

export function resolveDeskIconAppKey(img, config) {
	if (!img) return null;
	const holder = img.closest ? img.closest("[data-app], .desktop-icon, .app-icon, .app-dock, .app-switcher-menu") : null;
	if (holder && holder.getAttribute) {
		const explicitApp = holder.getAttribute("data-app");
		if (explicitApp) return explicitApp;
	}
	const candidates = [];
	if (holder && holder.getAttribute) {
		const dataLogo = holder.getAttribute("data-logo");
		if (dataLogo) candidates.push(dataLogo);
	}
	const imgSrc = img.getAttribute ? img.getAttribute("src") : "";
	if (imgSrc) candidates.push(imgSrc);

	const apps = (config && config.apps) || {};
	for (const url of candidates) {
		for (const [key, cfg] of Object.entries(apps)) {
			if (!cfg || !cfg.is_active) continue;
			if (cfg.custom_square_icon && url === cfg.custom_square_icon) return key;
			if (cfg.custom_compact_symbol && url === cfg.custom_compact_symbol) return key;
			if (cfg.custom_dark_compact_symbol && url === cfg.custom_dark_compact_symbol) return key;
			if (cfg.custom_pwa_icon && url === cfg.custom_pwa_icon) return key;
			if (cfg.custom_favicon && url === cfg.custom_favicon) return key;
			if (cfg.custom_dark_logo && url === cfg.custom_dark_logo) return key;
			if (cfg.custom_logo && url === cfg.custom_logo) return key;
		}
		const mapped = appKeyForSrc(url);
		if (mapped) return mapped;
	}

	// Frappe v16 desktop_icons_item.html puts the rendered label in `data-id` (no `data-app`).
	const dataId = holder && holder.getAttribute ? (holder.getAttribute("data-id") || "").trim().toLowerCase() : "";
	if (dataId) {
		for (const [key, cfg] of Object.entries(apps)) {
			if (!cfg) continue;
			if (key.toLowerCase() === dataId) return key;
			if (cfg.custom_title && String(cfg.custom_title).trim().toLowerCase() === dataId) return key;
			if (cfg.original_title && String(cfg.original_title).trim().toLowerCase() === dataId) return key;
		}
		const bootApps = (typeof frappe !== "undefined" && frappe && frappe.boot && Array.isArray(frappe.boot.app_data))
			? frappe.boot.app_data
			: [];
		for (const meta of bootApps) {
			if (!meta) continue;
			const title = String(meta.app_title || "").trim().toLowerCase();
			const name = String(meta.app_name || "").trim().toLowerCase();
			if (dataId === title || dataId === name) return meta.app_name || null;
		}
		const appsDataList = (typeof frappe !== "undefined" && frappe && frappe.boot && frappe.boot.apps_data && Array.isArray(frappe.boot.apps_data.apps))
			? frappe.boot.apps_data.apps
			: [];
		for (const item of appsDataList) {
			if (!item) continue;
			const title = String(item.title || "").trim().toLowerCase();
			const name = String(item.name || "").trim().toLowerCase();
			if (dataId === title || dataId === name) return item.name || null;
		}
		if (Object.prototype.hasOwnProperty.call(_LABEL_ALIAS_MAP, dataId)) {
			return _LABEL_ALIAS_MAP[dataId];
		}
	}
	return null;
}

function isCustomNonUpstreamUrl(src) {
	if (!src || typeof src !== "string") return false;
	const s = src.trim();
	if (!s || s.startsWith("data:image/svg+xml")) return false;
	if (/^\/assets\/(frappe|erpnext|hrms|crm|helpdesk|insights|raven|lending|drive|gameplan|builder|mail|meet|lms|wiki|telephony)\//i.test(s)) {
		return false;
	}
	return isSafeAssetUrl(s);
}

function applyLogos(config) {
	const assets = (config && config.assets) || {};
	const isDark = typeof document !== "undefined" && document.documentElement && document.documentElement.getAttribute("data-theme") === "dark";
	const navbarLogo = isSafeAssetUrl(isDark && assets.dark_logo ? assets.dark_logo : (assets.navbar_logo || assets.logo))
		? (isDark && assets.dark_logo ? assets.dark_logo : (assets.navbar_logo || assets.logo))
		: FALLBACK_LOGO;
	const squareIcon = resolveSquareIcon(config, null);
	const favicon = isSafeAssetUrl(assets.favicon) ? assets.favicon : null;

	if (favicon) {
		document.querySelectorAll("link[rel~='icon'], link[rel='shortcut icon']").forEach((l) => {
			if (l.getAttribute("href") !== favicon) l.setAttribute("href", favicon);
		});
	}

	// 1. Navbar / header / splash wide logos.
	const headerSelectors = [
		".navbar-brand img",
		".navbar-home img",
		".desktop-header img",
		".desktop-brand-logo img",
		".app-brand img",
		"img.app-logo",
		"img#brand-logo",
		".splash img",
		".icon-link img",
	];
	document.querySelectorAll(headerSelectors.join(",")).forEach((img) => {
		if (img.closest && img.closest(".desktop-icon, .app-icon, .app-switcher-menu, .apps-screen")) return;
		const src = img.getAttribute("src") || "";
		const isSplash = Boolean(img.closest && img.closest(".splash"));
		const target = isSplash && isSafeAssetUrl(assets.splash) ? assets.splash : navbarLogo;
		const isManagedBrandLogo = (
			!src
			|| src.includes("/frappe/")
			|| src.includes("/erpnext/")
			|| src.includes("/files/wl-profiles/")
			|| src.includes("/files/wl-cache/")
			|| src === assets.logo
			|| src === assets.navbar_logo
			|| src === assets.dark_logo
			|| (img.dataset && img.dataset.wlManaged === "1")
		);
		if (isManagedBrandLogo) {
			if (img.getAttribute("src") !== target) img.setAttribute("src", target);
			if (img.dataset) img.dataset.wlManaged = "1";
		}
		img.style.setProperty("display", "inline-block", "important");
		img.style.setProperty("visibility", "visible", "important");
		img.style.setProperty("object-fit", "contain", "important");
	});

	// 2. Desktop icons & app dock use the 5-tier SQUARE icon priority (never wide horizontal logo!).
	document.querySelectorAll(".desktop-icon img, .app-icon img, .app-dock img, .app-switcher-menu img").forEach((img) => {
		if (isProtectedElement(img)) return;
		const appKey = resolveDeskIconAppKey(img, config);
		const currentSrc = img.getAttribute("src") || "";
		// Never overwrite an already-resolved custom app icon with a generic monogram when appKey is unknown.
		if (appKey === null && isCustomNonUpstreamUrl(currentSrc)) {
			img.style.setProperty("display", "inline-block", "important");
			img.style.setProperty("visibility", "visible", "important");
			img.style.setProperty("object-fit", "contain", "important");
			return;
		}
		const target = resolveSquareIcon(config, appKey);
		if (target && currentSrc !== target) {
			img.setAttribute("src", target);
		}
		img.style.setProperty("display", "inline-block", "important");
		img.style.setProperty("visibility", "visible", "important");
		img.style.setProperty("object-fit", "contain", "important");
	});

	// 3. Replace remaining upstream switcher images by target-key using square icon priority.
	document.querySelectorAll("img[src]").forEach((img) => {
		if (isProtectedElement(img)) return;
		if (img.closest && img.closest(".navbar-brand, .splash")) return;
		const appKey = img.getAttribute("src") ? (() => {
			const mapped = resolveLogoForSrc(config, img.getAttribute("src"));
			return mapped ? (appKeyForSrc(img.getAttribute("src"))) : null;
		})() : null;
		if (appKey !== null) {
			const target = resolveSquareIcon(config, appKey);
			if (target && img.getAttribute("src") !== target) {
				img.setAttribute("src", target);
				img.style.setProperty("object-fit", "contain", "important");
				img.style.visibility = "visible";
			}
		}
	});

	// 4. Per-app tiles on the Desk Apps screen.
	Object.entries(config.apps || {}).forEach(([app, cfg]) => {
		if (!cfg || !cfg.is_active) return;
		const appIcon = resolveSquareIcon(config, app);
		if (!appIcon) return;
		const escaped = typeof CSS !== "undefined" && CSS.escape ? CSS.escape(app) : app;
		document.querySelectorAll(`[data-app='${escaped}'] img, .app-${escaped} img`).forEach((img) => {
			if (img.getAttribute("src") !== appIcon) img.setAttribute("src", appIcon);
			img.style.setProperty("object-fit", "contain", "important");
		});
	});

	// 5. Empty .header-logo slots in sidebar header.
	document.querySelectorAll(".header-logo").forEach((el) => {
		if (el.children.length === 0 && !el.querySelector("img")) {
			const img = document.createElement("img");
			img.src = squareIcon;
			img.alt = config.product_name || config.brand_name || "Logo";
			img.className = "wl-brand-replacement-img";
			img.style.width = "100%";
			img.style.height = "100%";
			el.appendChild(img);
		}
	});

	// 6. Optional custom brand inline SVGs scoped inside navbar/sidebar headers only.
	document.querySelectorAll(".navbar-brand svg, .sidebar-header svg").forEach((svg) => {
		const vb = svg.getAttribute("viewBox");
		if (vb === "0 0 118 118" || vb === "0 0 300 300") {
			const appKey = vb === "0 0 118 118" ? "helpdesk" : "crm";
			swapInlineBrandSvg(svg, resolveSquareIcon(config, appKey), config.brand_name || "Logo");
		}
	});
}

function appKeyForSrc(src) {
	if (!src) return null;
	if (src.includes("/erpnext/")) return "erpnext";
	if (src.includes("/hrms/")) return "hrms";
	if (src.includes("/crm/")) return "crm";
	if (src.includes("/helpdesk/desk/favicon")) return "helpdesk";
	if (src.includes("/insights/")) return "insights";
	if (src.includes("/raven/")) return "raven";
	if (src.includes("/lms/")) return "lms";
	if (src.includes("/lending/")) return "lending";
	if (src.includes("/wiki/")) return "wiki";
	if (src.includes("/helpdesk/desk/desk.png") || src.includes("/frappe/")) return "frappe";
	return null;
}

function hideAppsOnAppsScreen(config) {
	if (!config.apps) {
		ensureStyleTag("apps-hidden", "");
		return;
	}
	const hidden = Object.entries(config.apps)
		.filter(([, c]) => c && c.is_active && c.hide_module_in_apps_screen)
		.map(([app]) => app);
	if (!hidden.length) {
		ensureStyleTag("apps-hidden", "");
		return;
	}
	const rules = hidden
		.map((app) => `.app-icon[data-app='${app}'], .app-${app}, [data-module='${app}'] {display:none !important;}`)
		.join("\n");
	ensureStyleTag("apps-hidden", rules);
}

function applyCustomCss(config) {
	const css = (config.advanced && config.advanced.custom_css) || "";
	ensureStyleTag("custom", css);
}

function updateBootAppData(config) {
	if (typeof frappe === "undefined" || !frappe.boot || !Array.isArray(frappe.boot.app_data)) return;
	frappe.boot.app_data.forEach((meta) => {
		const cfg = (config.apps || {})[meta.app_name];
		if (cfg && cfg.is_active) {
			if (cfg.custom_title) meta.app_title = cfg.custom_title;
			meta.app_logo_url = resolveSquareIcon(config, meta.app_name) || resolveAppLogo(config, meta.app_name);
			if (cfg.custom_home_route) meta.app_home = cfg.custom_home_route;
		}
	});
}

export function cleanupUiOverrides() {
	if (uiObserver) {
		uiObserver.disconnect();
		uiObserver = null;
	}
	if (themeObserver) {
		themeObserver.disconnect();
		themeObserver = null;
	}
	if (typeof document !== "undefined" && document.head && document.head.querySelectorAll) {
		document.head.querySelectorAll("style[data-wl]").forEach((el) => el.remove());
	}
}

export function installUiOverrides(config) {
	if (!config || !config.enabled) {
		cleanupUiOverrides();
		return;
	}
	latestConfig = config;

	patchFrappeDropdown();
	patchDesktopAvatar();
	applyVisibilityCss(config.visibility || {});
	applyNavbarLogoCss(config);
	overrideAboutDialog(config);
	hideOnboardingTours(config);
	hideSetupWizard(config);
	applyLogos(config);
	applyDeskTitle(config);
	scrubRenderedMenus(document.body, config);
	hideAppsOnAppsScreen(config);
	applyCustomCss(config);
	updateBootAppData(config);

	if (!themeObserver && typeof document !== "undefined" && document.documentElement) {
		themeObserver = new MutationObserver(() => {
			if (latestConfig && latestConfig.enabled) applyLogos(latestConfig);
		});
		themeObserver.observe(document.documentElement, {
			attributes: true,
			attributeFilter: ["data-theme", "data-theme-mode"],
		});
	}

	if (!routerBound && typeof frappe !== "undefined" && frappe.router && frappe.router.on) {
		frappe.router.on("change", () => {
			if (!latestConfig || !latestConfig.enabled) return;
			patchFrappeDropdown();
			patchDesktopAvatar();
			overrideAboutDialog(latestConfig);
			applyLogos(latestConfig);
			applyDeskTitle(latestConfig);
			scrubRenderedMenus(document.body, latestConfig);
		});
		routerBound = true;
	}

	// Single idempotent observer with RAF batching.
	if (!uiObserver) {
		let pending = false;
		const added = new Set();
		uiObserver = new MutationObserver((mutations) => {
			for (const m of mutations) {
				m.addedNodes.forEach((n) => {
					if (n.nodeType === 1) added.add(n);
				});
			}
			if (pending || !added.size) return;
			pending = true;
			requestAnimationFrame(() => {
				pending = false;
				const nodes = [...added];
				added.clear();
				if (!latestConfig || !latestConfig.enabled) return;
				applyLogos(latestConfig);
				nodes.forEach((n) => scrubRenderedMenus(n, latestConfig));
			});
		});
		uiObserver.observe(document.body, { childList: true, subtree: true });
	}
}
