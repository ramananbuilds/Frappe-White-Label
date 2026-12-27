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
	swapInlineBrandSvg,
} from "./logo_map";

let uiObserver = null;
let routerBound = false;
let dropdownPatched = false;
let desktopAvatarPatched = false;
let latestConfig = null;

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
	ensureStyleTag("visibility", rules.join("\n"));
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
	const out = [];

	for (const raw of options) {
		if (!raw || typeof raw !== "object") {
			out.push(raw);
			continue;
		}
		const item = { ...raw };
		const label = String(item.label || item.item_label || "").trim();
		const lowerLabel = label.toLowerCase();
		const href = item.href || item.route || "";
		const action = item.onclick || item.onClick || item.action || "";

		// Upstream support entries: redirect if approved custom URL exists, else drop.
		if (isUpstreamSupportLabel(label) || isUpstreamSupportUrl(href) || isUpstreamSupportAction(action)) {
			if (approvedSupport) {
				if (hasApprovedSupport) continue;
				hasApprovedSupport = true;
				item.label = approvedSupport.label;
				if (item.item_label !== undefined) item.item_label = approvedSupport.label;
				item.href = approvedSupport.url;
				item.route = approvedSupport.url;
				item.onclick = () => window.open(approvedSupport.url, "_blank", "noopener");
				delete item.onClick;
				out.push(item);
			}
			continue;
		}
		// Upstream docs/marketing/community actions: redirect docs if approved, else drop.
		if (urlPolicyEnabled && (isUpstreamVendorUrl(href) || isUpstreamDocsAction(action) || isUpstreamCommunityLabel(label))) {
			if (approvedDocs && isUpstreamDocsLabel(label)) {
				item.href = approvedDocs.url;
				item.route = approvedDocs.url;
				item.onclick = () => window.open(approvedDocs.url, "_blank", "noopener");
				delete item.onClick;
				out.push(item);
			}
			continue;
		}
		// Handle bare Docs/Documentation/Support labels without href/action when URL policy is active.
		if (urlPolicyEnabled && isUpstreamDocsLabel(label) && !href && !action) {
			if (approvedDocs) {
				item.href = approvedDocs.url;
				item.onclick = () => window.open(approvedDocs.url, "_blank", "noopener");
				out.push(item);
			}
			continue;
		}
		if (urlPolicyEnabled && isGenericSupportLabel(label) && !href && !action) {
			if (approvedSupport) {
				if (hasApprovedSupport) continue;
				hasApprovedSupport = true;
				item.label = approvedSupport.label;
				item.href = approvedSupport.url;
				item.onclick = () => window.open(approvedSupport.url, "_blank", "noopener");
				out.push(item);
			}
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

		// Recursively filter nested options / submenus (e.g. SidebarHeader Help > ...).
		if (Array.isArray(item.options)) {
			item.options = filterDropdownOptions(item.options, config);
			if ((item.group !== undefined || lowerLabel === "help") && item.options.length === 0) continue;
		}
		if (Array.isArray(item.submenu)) {
			item.submenu = filterDropdownOptions(item.submenu, config);
			if (item.submenu.length === 0 && lowerLabel === "help") continue;
		}

		out.push(item);
	}

	// Remove leading, trailing, and consecutive separators left behind after filtering.
	const cleaned = [];
	const isSep = (x) => Boolean(x && typeof x === "object" && (x.type === "separator" || x.divider === true || x.is_divider === 1));
	for (const entry of out) {
		if (isSep(entry)) {
			if (!cleaned.length || isSep(cleaned[cleaned.length - 1])) continue;
		}
		cleaned.push(entry);
	}
	while (cleaned.length && isSep(cleaned[cleaned.length - 1])) {
		cleaned.pop();
	}

	if (insertSupportAtEnd && approvedSupport && !hasApprovedSupport) {
		const supportRow = {
			icon: "life-buoy",
			label: approvedSupport.label,
			onclick: () => window.open(approvedSupport.url, "_blank", "noopener"),
		};
		const logoutIdx = cleaned.findIndex((i) => String(i && (i.label || i.item_label) || "").trim().toLowerCase() === "logout");
		if (logoutIdx >= 0) {
			cleaned.splice(logoutIdx, 0, supportRow);
		} else {
			cleaned.push(supportRow);
		}
	}

	return cleaned;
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
				title: config.brand_name || "About",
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
	const brand = (config && config.brand_name) || "";
	const tagline = (config && config.tagline) || "";
	const supportEmail = (config && config.support_email) || "";
	const approvedSupport = resolveApprovedSupport(config);
	const rawLogo = (config && config.assets && config.assets.logo) || "";
	const logo = isSafeAssetUrl(rawLogo) ? rawLogo : "";

	const lines = [];
	if (logo) {
		lines.push(`<div style="text-align:center;margin-bottom:12px"><img src="${escapeAttr(logo)}" alt="${escapeAttr(brand || "Logo")}" style="max-height:64px"></div>`);
	}
	if (brand) lines.push(`<h4 style="text-align:center;margin:0">${escapeHtml(brand)}</h4>`);
	if (tagline) lines.push(`<p style="text-align:center;color:var(--text-muted,#6c757d)">${escapeHtml(tagline)}</p>`);

	const support = [];
	if (supportEmail) support.push(`<a href="mailto:${escapeAttr(supportEmail)}">${escapeHtml(supportEmail)}</a>`);
	if (approvedSupport) {
		support.push(`<a href="${escapeAttr(approvedSupport.url)}" target="_blank" rel="noopener">${escapeHtml(approvedSupport.label)}</a>`);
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
			if (frappe.boot) {
				frappe.boot.onboarding_tours = [];
				frappe.boot.setup_complete = 1;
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
	if (!config.visibility || !config.visibility.hide_setup_wizard) return;
	try {
		if (typeof frappe !== "undefined" && frappe.boot) {
			frappe.boot.setup_complete = 1;
		}
		if (typeof frappe !== "undefined" && frappe.setup && typeof frappe.setup.show === "function") {
			frappe.setup.show = () => {};
		}
	} catch (e) {
		// ignore
	}
}

function scrubRenderedMenus(root, config) {
	if (!root || root.nodeType !== 1 || !config || !config.enabled) return;
	const menus = root.matches && root.matches("[role='menu'], .dropdown-menu, .es-dropdown-menu")
		? [root]
		: root.querySelectorAll("[role='menu'], .dropdown-menu, .es-dropdown-menu");
	const visibility = config.visibility || {};
	const urlPolicyEnabled = (config.url_policy || {}).enabled !== false;
	const approvedDocs = resolveApprovedDocs(config);
	const approvedSupport = resolveApprovedSupport(config);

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
				isUpstreamSupportAction(onclick) ||
				(urlPolicyEnabled && isGenericSupportLabel(text));

			const isDocs =
				urlPolicyEnabled &&
				(isUpstreamDocsLabel(text) || isUpstreamDocsAction(onclick) || (isUpstreamDocsLabel(aria) && isUpstreamVendorUrl(href)));

			const isCommunity = urlPolicyEnabled && isUpstreamCommunityLabel(text);
			const isHiddenAbout = visibility.hide_about_dialog && (lower === "about" || aria === "about" || onclick.includes("show_about"));
			const isHiddenShortcuts = visibility.hide_keyboard_shortcuts && (lower.includes("keyboard shortcut") || onclick.includes("show_shortcuts"));
			const isHiddenRelease = visibility.hide_release_notes && (lower.includes("release note") || onclick.includes("change_log"));

			if (isSupport && approvedSupport) {
				if (item.tagName === "A") item.setAttribute("href", approvedSupport.url);
				if (item.dataset) item.dataset.wlChecked = "1";
				return;
			}
			if (isDocs && approvedDocs) {
				if (item.tagName === "A") item.setAttribute("href", approvedDocs.url);
				if (item.dataset) item.dataset.wlChecked = "1";
				return;
			}

			if (isSupport || isDocs || isCommunity || isHiddenAbout || isHiddenShortcuts || isHiddenRelease) {
				const li = item.closest("li");
				if (li && li.children.length === 1) li.remove();
				else item.remove();
				return;
			}
			if (item.dataset) item.dataset.wlChecked = "1";
		});

		// Clean up leading, trailing, and consecutive separators.
		const children = Array.from(menu.children || []);
		const isSep = (el) => {
			if (!el || el.nodeType !== 1) return false;
			const cls = String(el.className || "").toLowerCase();
			return el.tagName === "HR" || (el.getAttribute("role") || "") === "separator" || cls.includes("divider");
		};
		for (let i = children.length - 1; i >= 0; i--) {
			if (!isSep(children[i])) continue;
			const prev = children[i - 1];
			const next = children[i + 1];
			if (!prev || !next || isSep(prev)) children[i].remove();
		}
	});
}

function applyLogos(config) {
	const globalLogo = isSafeAssetUrl(config.assets && config.assets.logo) ? config.assets.logo : FALLBACK_LOGO;
	const favicon = isSafeAssetUrl(config.assets && config.assets.favicon) ? config.assets.favicon : null;

	if (favicon) {
		document.querySelectorAll("link[rel~='icon'], link[rel='shortcut icon']").forEach((l) => {
			if (l.getAttribute("href") !== favicon) l.setAttribute("href", favicon);
		});
	}

	// 1. Desk navbar / header / desktop brand / splash logos (never hide them!).
	const headerSelectors = [
		".navbar-brand img",
		".desktop-header img",
		".desktop-brand-logo img",
		".app-brand img",
		"img.app-logo",
		"img#brand-logo",
		".splash img",
		".app-dock img",
		".icon-link img",
	];
	document.querySelectorAll(headerSelectors.join(",")).forEach((img) => {
		const mapped = resolveLogoForSrc(config, img.getAttribute("src"));
		const target = mapped || (img.getAttribute("src") && !img.getAttribute("src").includes("/frappe/") && !img.getAttribute("src").includes("/erpnext/") ? null : globalLogo);
		if (target && img.getAttribute("src") !== target) {
			img.setAttribute("src", target);
		}
		img.style.setProperty("display", "inline-block", "important");
		img.style.setProperty("visibility", "visible", "important");
	});

	// 2. Replace switcher images by explicit target-key mapping.
	document.querySelectorAll("img[src]").forEach((img) => {
		if (img.closest && img.closest("[data-wl-skip]")) return;
		const mapped = resolveLogoForSrc(config, img.getAttribute("src"));
		if (mapped && img.getAttribute("src") !== mapped) {
			img.setAttribute("src", mapped);
			img.style.visibility = "visible";
		}
	});

	// 3. Per-app tiles on the Desk Apps screen.
	Object.entries(config.apps || {}).forEach(([app, cfg]) => {
		if (!cfg || !cfg.is_active) return;
		const appLogo = resolveAppLogo(config, app);
		if (!appLogo) return;
		const escaped = typeof CSS !== "undefined" && CSS.escape ? CSS.escape(app) : app;
		document.querySelectorAll(`[data-app='${escaped}'] img, .app-${escaped} img`).forEach((img) => {
			if (img.getAttribute("src") !== appLogo) img.setAttribute("src", appLogo);
		});
	});

	// 4. Empty .header-logo slots in sidebar header.
	document.querySelectorAll(".header-logo").forEach((el) => {
		if (el.children.length === 0 && !el.querySelector("img")) {
			const img = document.createElement("img");
			img.src = globalLogo;
			img.alt = config.brand_name || "Logo";
			img.className = "wl-brand-replacement-img";
			img.style.width = "100%";
			img.style.height = "100%";
			el.appendChild(img);
		}
	});

	// 5. Optional custom brand inline SVGs scoped inside navbar/sidebar headers only.
	document.querySelectorAll(".navbar-brand svg, .sidebar-header svg").forEach((svg) => {
		const vb = svg.getAttribute("viewBox");
		if (vb === "0 0 118 118" || vb === "0 0 300 300") {
			const appKey = vb === "0 0 118 118" ? "helpdesk" : "crm";
			swapInlineBrandSvg(svg, resolveAppLogo(config, appKey), config.brand_name || "Logo");
		}
	});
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
			meta.app_logo_url = resolveAppLogo(config, meta.app_name);
			if (cfg.custom_home_route) meta.app_home = cfg.custom_home_route;
		}
	});
}

export function cleanupUiOverrides() {
	if (uiObserver) {
		uiObserver.disconnect();
		uiObserver = null;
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
	overrideAboutDialog(config);
	hideOnboardingTours(config);
	hideSetupWizard(config);
	applyLogos(config);
	scrubRenderedMenus(document.body, config);
	hideAppsOnAppsScreen(config);
	applyCustomCss(config);
	updateBootAppData(config);

	if (!routerBound && typeof frappe !== "undefined" && frappe.router && frappe.router.on) {
		frappe.router.on("change", () => {
			if (!latestConfig || !latestConfig.enabled) return;
			patchFrappeDropdown();
			patchDesktopAvatar();
			overrideAboutDialog(latestConfig);
			applyLogos(latestConfig);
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
