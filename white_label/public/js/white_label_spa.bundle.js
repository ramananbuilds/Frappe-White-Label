// SPA entry. Injected by the after_request middleware into any HTML
// response served on a registered SPA route prefix (/crm, /helpdesk, etc.).

import { installTextReplacer } from "./modules/text_replacer";
import { installLinkBlocker } from "./modules/link_blocker";
import { installSpaOverrides } from "./modules/spa_overrides";
import { installTheme } from "./modules/theme";
import { ensureStyleTag } from "./modules/logo_map";
import { getJsAdapterForPrefix } from "./adapters/registry";

const CONFIG_URL = "/api/method/white_label.api.branding.get_config";
let historyHooked = false;

async function resolveConfig() {
	if (typeof window !== "undefined" && window.white_label && typeof window.white_label.enabled === "boolean") {
		return window.white_label;
	}
	try {
		const res = await fetch(CONFIG_URL, { credentials: "same-origin" });
		if (!res.ok) return null;
		const json = await res.json();
		return json.message || null;
	} catch (e) {
		return null;
	}
}

async function start() {
	const config = await resolveConfig();
	if (!config || !config.enabled) return;
	window.white_label = config;

	const spaPrefix = window.__white_label_spa_prefix || guessPrefix();

	installTheme(config.theme);
	installSpaOverrides(config, spaPrefix);

	const activeAdapter = getJsAdapterForPrefix(spaPrefix);
	const extraProtected = (activeAdapter && activeAdapter.protected_selectors) || [];
	if (!activeAdapter || !activeAdapter.skip_global_text_replacer) {
		installTextReplacer(getMergedTextReplacementsForSpa(config, spaPrefix), {
			scan_text_nodes: config.text_policy?.scan_text_nodes,
			scan_attributes: config.text_policy?.scan_attributes,
			scan_titles_and_meta: config.text_policy?.scan_titles_and_meta,
			protected_selectors: extraProtected,
		});
	}

	installLinkBlocker(config.url_policy || {}, { protected_selectors: extraProtected });

	const css = (config.advanced && config.advanced.custom_css) || "";
	ensureStyleTag("custom", css);

	// Hook history navigation exactly once (Vue Router pushState / replaceState / popstate).
	if (!historyHooked) {
		historyHooked = true;
		let lastPath = window.location.pathname;
		const onNav = () => {
			const cur = window.location.pathname;
			if (cur !== lastPath) {
				lastPath = cur;
				installSpaOverrides(config, window.__white_label_spa_prefix || guessPrefix());
			}
		};
		window.addEventListener("popstate", onNav);
		const origPush = history.pushState;
		history.pushState = function (...args) {
			const r = origPush.apply(this, args);
			setTimeout(onNav, 0);
			return r;
		};
		const origReplace = history.replaceState;
		history.replaceState = function (...args) {
			const r = origReplace.apply(this, args);
			setTimeout(onNav, 0);
			return r;
		};
	}
}

function guessPrefix() {
	const p = (window.location.pathname || "/").split("/").filter(Boolean);
	return p.length ? `/${p[0]}` : "/";
}

function getMergedTextReplacementsForSpa(config, spaPrefix) {
	const rules = [];
	const policy = config.text_policy || {};
	if (!policy.enabled) return rules;

	const seen = new Set();
	const addRule = (r) => {
		if (!r || !r.find) return;
		const key = `${r.find}\0${r.case_sensitive ? 1 : 0}\0${r.whole_word ? 1 : 0}\0${r.is_regex ? 1 : 0}`;
		if (seen.has(key)) return;
		seen.add(key);
		rules.push(r);
	};

	(policy.replacements || []).forEach(addRule);

	for (const [, app] of Object.entries(config.apps || {})) {
		const spa = app && app.spa;
		if (!spa || !spa.is_spa || !app.is_active) continue;
		if (spa.route_prefix && (spaPrefix === spa.route_prefix || (spaPrefix || "").startsWith(spa.route_prefix + "/"))) {
			(app.text_replacements || []).forEach(addRule);
			break;
		}
	}

	const displayBrand = config.product_name || config.brand_name;
	if (displayBrand) {
		const appTitle = (key, fallback) => {
			const cfg = (config.apps || {})[key];
			const ct = cfg && cfg.is_active && (cfg.custom_title || "").trim();
			return ct || fallback;
		};
		addRule({ find: "Frappe Framework", replace: displayBrand, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Technologies", replace: displayBrand, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Helpdesk", replace: appTitle("helpdesk", "Helpdesk"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe CRM", replace: appTitle("crm", "CRM"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe HR", replace: appTitle("hrms", "HR"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Wiki", replace: appTitle("wiki", "Wiki"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Insights", replace: appTitle("insights", "Insights"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Raven", replace: appTitle("raven", "Raven"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Learning", replace: appTitle("lms", "Learning"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe LMS", replace: appTitle("lms", "Learning"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Lending", replace: appTitle("lending", "Lending"), case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "ERPNext", replace: displayBrand, case_sensitive: true, whole_word: true, is_regex: false });
	}
	return rules;
}

if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", start);
} else {
	start();
}
