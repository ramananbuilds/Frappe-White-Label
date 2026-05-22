// SPA entry. Injected by the after_request middleware into any HTML
// response served on a registered SPA route prefix.

import { getMergedTextReplacements } from "./modules/config";
import { installTextReplacer } from "./modules/text_replacer";
import { installLinkBlocker } from "./modules/link_blocker";
import { installSpaOverrides } from "./modules/spa_overrides";
import { installTheme } from "./modules/theme";

const CONFIG_URL = "/api/method/white_label.api.branding.get_config";

async function fetchConfig() {
	try {
		const res = await fetch(CONFIG_URL, { credentials: "same-origin", headers: { "X-Frappe-CSRF-Token": "" } });
		if (!res.ok) return null;
		const json = await res.json();
		return json.message || null;
	} catch (e) {
		return null;
	}
}

async function start() {
	const config = await fetchConfig();
	if (!config || !config.enabled) return;
	window.white_label = config;

	const spaPrefix = window.__white_label_spa_prefix || guessPrefix();

	installTheme(config.theme);

	installSpaOverrides(config, spaPrefix);

	installTextReplacer(getMergedTextReplacementsForSpa(config, spaPrefix), {
		scan_text_nodes: config.text_policy?.scan_text_nodes,
		scan_attributes: config.text_policy?.scan_attributes,
		scan_titles_and_meta: config.text_policy?.scan_titles_and_meta,
	});

	installLinkBlocker(config.url_policy || {});

	const css = (config.advanced && config.advanced.custom_css) || "";
	if (css) {
		const s = document.createElement("style");
		s.dataset.wl = "custom";
		s.textContent = css;
		document.head.appendChild(s);
	}

	// Vue Router uses pushState, which doesn't trigger DOMContentLoaded.
	// Hook history events to keep applying overrides as the user navigates.
	let lastPath = window.location.pathname;
	const onNav = () => {
		const cur = window.location.pathname;
		if (cur !== lastPath) {
			lastPath = cur;
			installSpaOverrides(config, spaPrefix);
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

function guessPrefix() {
	// Fall back: take the first path segment of the URL.
	const p = (window.location.pathname || "/").split("/").filter(Boolean);
	return p.length ? `/${p[0]}` : "/";
}

function getMergedTextReplacementsForSpa(config, spaPrefix) {
	const rules = [];
	const policy = config.text_policy || {};
	if (!policy.enabled) return rules;
	(policy.replacements || []).forEach((r) => rules.push(r));

	// Apply the matching SPA's per-app text replacements too
	for (const [, app] of Object.entries(config.apps || {})) {
		const spa = app && app.spa;
		if (!spa || !spa.is_spa || !app.is_active) continue;
		if (spa.route_prefix && (spaPrefix === spa.route_prefix || (spaPrefix || "").startsWith(spa.route_prefix))) {
			(app.text_replacements || []).forEach((r) => rules.push(r));
			break;
		}
	}

	if (config.brand_name) {
		rules.push({ find: "Frappe Framework", replace: config.brand_name, case_sensitive: true, whole_word: false, is_regex: false });
		rules.push({ find: "ERPNext", replace: config.brand_name, case_sensitive: true, whole_word: true, is_regex: false });
		rules.push({ find: "Frappe", replace: config.brand_name, case_sensitive: true, whole_word: true, is_regex: false });
	}
	return rules;
}

if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", start);
} else {
	start();
}
