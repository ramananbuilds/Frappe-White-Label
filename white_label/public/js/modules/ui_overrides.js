import { replaceSpaLogos } from "./spa_overrides";

// Surgical UI overrides: hide About / Help / Tours / Setup Wizard, replace
// the About dialog content, and swap logos.

function applyVisibilityCss(visibility) {
	const rules = [];
	if (visibility.hide_help_menu) rules.push(".navbar .dropdown.help-dropdown, [data-original-title='Help']{display:none !important;}");
	if (visibility.hide_keyboard_shortcuts) rules.push(".dropdown-item[onclick*='show_shortcuts']{display:none !important;}");
	if (visibility.hide_powered_by) rules.push(".powered, .powered-by, [class*='powered-by']{display:none !important;}");
	if (visibility.hide_release_notes) rules.push("[data-original-title='Release Notes'], .release-notes{display:none !important;}");
	if (!rules.length) return;
	const style = document.createElement("style");
	style.dataset.wl = "visibility";
	style.textContent = rules.join("\n");
	document.head.appendChild(style);
}

function overrideAboutDialog(config) {
	if (typeof frappe === "undefined" || !frappe.ui || !frappe.ui.toolbar) return;
	if (config.visibility && config.visibility.hide_about_dialog) {
		frappe.ui.toolbar.show_about = function () {
			// no-op: about is hidden
		};
		return;
	}
	// Replace About dialog with a branded one.
	frappe.ui.toolbar.show_about = function () {
		try {
			const d = new frappe.ui.Dialog({
				title: config.brand_name || __("About"),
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
			// fallback if dialog fails
		}
	};
}

function buildAboutHtml(config) {
	const brand = (config && config.brand_name) || "";
	const tagline = (config && config.tagline) || "";
	const supportEmail = (config && config.support_email) || "";
	const supportUrl = (config && config.support_url) || "";
	const logo = (config && config.assets && config.assets.logo) || "";
	const lines = [];
	if (logo) lines.push(`<div style="text-align:center;margin-bottom:12px"><img src="${logo}" style="max-height:64px"></div>`);
	if (brand) lines.push(`<h4 style="text-align:center;margin:0">${escapeHtml(brand)}</h4>`);
	if (tagline) lines.push(`<p style="text-align:center;color:#6c757d">${escapeHtml(tagline)}</p>`);
	const support = [];
	if (supportEmail) support.push(`<a href="mailto:${escapeAttr(supportEmail)}">${escapeHtml(supportEmail)}</a>`);
	if (supportUrl) support.push(`<a href="${escapeAttr(supportUrl)}" target="_blank" rel="noopener">${escapeHtml(supportUrl)}</a>`);
	if (support.length) lines.push(`<p style="text-align:center">${support.join(" · ")}</p>`);
	if (!lines.length) lines.push(`<p style="text-align:center;color:#6c757d">${__("Custom application")}</p>`);
	return lines.join("");
}

function escapeHtml(s) {
	return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function escapeAttr(s) {
	return escapeHtml(s);
}

function hideOnboardingTours(config) {
	if (!config.visibility || !config.visibility.hide_onboarding_tours) return;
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
	const style = document.createElement("style");
	style.dataset.wl = "tour";
	style.textContent = ".onboarding-step,.onboarding-tour,.driver-popover,.tour-step{display:none !important;}";
	document.head.appendChild(style);
}

function hideSetupWizard(config) {
	if (!config.visibility || !config.visibility.hide_setup_wizard) return;
	try {
		if (typeof frappe !== "undefined" && frappe.boot) {
			frappe.boot.setup_complete = 1;
		}
		if (typeof frappe !== "undefined" && frappe.setup) {
			if (frappe.setup.show && typeof frappe.setup.show === "function") {
				frappe.setup.show = () => {};
			}
		}
	} catch (e) {
		// ignore
	}
}

function swapLogos(config) {
	const logo = (config.assets && config.assets.logo) || null;
	const favicon = (config.assets && config.assets.favicon) || null;

	if (favicon) {
		document.querySelectorAll("link[rel~='icon'], link[rel='shortcut icon']").forEach((l) => l.setAttribute("href", favicon));
	}

	if (!logo && !config.apps) return;

	const applyLogo = () => {
		// Generic navbar / sidebar logos
		const selectors = [
			".navbar-brand img",
			".app-logo img",
			".app-logo",
			".navbar-brand .app-logo",
			"img.app-logo",
			"img[src*='/erpnext/images/']",
			"img[src*='/frappe/images/']",
			"#brand-logo",
			"img#brand-logo",
		];
		document.querySelectorAll(selectors.join(",")).forEach((el) => {
			if (!logo) return;
			if (el.tagName === "IMG") el.setAttribute("src", logo);
			else el.style.backgroundImage = `url('${logo}')`;
			el.style.setProperty("display", "block", "important");
			el.style.setProperty("visibility", "visible", "important");
		});

		// Fill empty .header-logo divs with the logo img
		document.querySelectorAll(".header-logo").forEach((el) => {
			if (!logo) return;
			if (el.children.length === 0 && !el.querySelector("img")) {
				const img = document.createElement("img");
				img.setAttribute("src", logo);
				img.setAttribute("alt", "Logo");
				img.style.display = "block";
				img.style.width = "100%";
				img.style.height = "100%";
				el.appendChild(img);
			}
		});

		// Per-app logos on apps screen
		Object.entries(config.apps || {}).forEach(([app, cfg]) => {
			if (!cfg.is_active || !cfg.custom_logo) return;
			document.querySelectorAll(`[data-app='${CSS.escape(app)}'] img, .app-${CSS.escape(app)} img`).forEach((img) => {
				img.setAttribute("src", cfg.custom_logo);
			});
		});

		// spa_logo_replace_selectors: swap inline SVG logos (e.g. Helpdesk
		// viewBox='0 0 118 118', CRM viewBox='0 0 300 300') with an image
		// (src set to the app's custom logo). Re-applied on route change via
		// the observer inside replaceSpaLogos and the frappe.router.on('change')
		// hook below.
		Object.entries(config.apps || {}).forEach(([app, cfg]) => {
			if (!cfg.is_active) return;
			const logo = cfg.custom_logo || (config.assets && config.assets.logo) || null;
			replaceSpaLogos(cfg.spa_logo_replace_selectors, logo);
		});
	};

	applyLogo();
	// re-apply on route change since logos can re-render
	if (typeof frappe !== "undefined" && frappe.router && frappe.router.on) {
		frappe.router.on("change", applyLogo);
	}
	// MutationObserver for Vue-re-rendered header-logo divs and #brand-logo
	try {
		const mo = new MutationObserver(() => applyLogo());
		mo.observe(document.body, { childList: true, subtree: true });
	} catch (e) {
		// ignore
	}
}

function hideAppsOnAppsScreen(config) {
	if (!config.apps) return;
	const hidden = Object.entries(config.apps)
		.filter(([, c]) => c.is_active && c.hide_module_in_apps_screen)
		.map(([app]) => app);
	if (!hidden.length) return;
	const rules = hidden
		.map((app) => `.app-icon[data-app='${app}'], .app-${app}, [data-module='${app}'] {display:none !important;}`)
		.join("\n");
	const style = document.createElement("style");
	style.dataset.wl = "apps-hidden";
	style.textContent = rules;
	document.head.appendChild(style);
}

function applyCustomCss(config) {
	const css = (config.advanced && config.advanced.custom_css) || "";
	if (!css) return;
	const style = document.createElement("style");
	style.dataset.wl = "custom";
	style.textContent = css;
	document.head.appendChild(style);
}

export function installUiOverrides(config) {
	if (!config || !config.enabled) return;
	applyVisibilityCss(config.visibility || {});
	overrideAboutDialog(config);
	hideOnboardingTours(config);
	hideSetupWizard(config);
	swapLogos(config);
	hideAppsOnAppsScreen(config);
	applyCustomCss(config);

	// Per-app titles on the apps screen
	if (typeof frappe !== "undefined" && frappe.boot && Array.isArray(frappe.boot.app_data)) {
		frappe.boot.app_data.forEach((meta) => {
			const cfg = (config.apps || {})[meta.app_name];
			if (cfg && cfg.is_active) {
				if (cfg.custom_title) meta.app_title = cfg.custom_title;
				if (cfg.custom_logo) meta.app_logo_url = cfg.custom_logo;
				if (cfg.custom_home_route) meta.app_home = cfg.custom_home_route;
			}
		});
	}
}
