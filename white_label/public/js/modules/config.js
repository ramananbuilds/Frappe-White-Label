// Resolve the active white-label payload from boot or website context.
export function getConfig() {
	if (typeof frappe !== "undefined" && frappe.boot && frappe.boot.white_label) {
		return frappe.boot.white_label;
	}
	if (typeof window !== "undefined" && window.white_label) {
		return window.white_label;
	}
	return { enabled: false };
}

export function getCurrentAppName() {
	try {
		const route = (typeof frappe !== "undefined" && frappe.get_route && frappe.get_route()) || [];
		if (route[0] === "modules" && route[1]) return route[1].toLowerCase();
		if (route[0] === "Workspaces" && route[1]) return route[1].toLowerCase();
		if (typeof frappe !== "undefined" && frappe.boot && frappe.boot.current_app) return frappe.boot.current_app;
	} catch (e) {
		// ignore
	}
	return null;
}

export function getMergedTextReplacements(config) {
	const rules = [];
	const policy = (config && config.text_policy) || {};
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

	const appCfg = (config.apps || {})[getCurrentAppName()];
	if (appCfg && appCfg.is_active) {
		(appCfg.text_replacements || []).forEach(addRule);
	}

	// Only add conservative product-label defaults when not already configured.
	const displayBrand = config.product_name || config.brand_name;
	if (displayBrand) {
		addRule({ find: "Frappe Framework", replace: displayBrand, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Technologies", replace: displayBrand, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Cloud", replace: `${displayBrand} Cloud`, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe HR", replace: "HR", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe CRM", replace: "CRM", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Helpdesk", replace: "Helpdesk", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Wiki", replace: "Wiki", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Insights", replace: "Insights", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Raven", replace: "Raven", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Learning", replace: "Learning", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe LMS", replace: "Learning", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Lending", replace: "Lending", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "ERPNext", replace: displayBrand, case_sensitive: true, whole_word: true, is_regex: false });
	}
	return rules;
}

export function debug(config, ...args) {
	if (config && config.advanced && config.advanced.debug_logging) {
		// eslint-disable-next-line no-console
		console.debug("[white_label]", ...args);
	}
}

export function installExtraAssets(config) {
	if (typeof document === "undefined" || !document.head) return;
	const adv = (config && config.enabled && config.advanced) || {};
	const jsUrls = Array.isArray(adv.extra_js) ? adv.extra_js : [];
	const cssUrls = Array.isArray(adv.extra_css) ? adv.extra_css : [];
	const safeUrl = (u) => {
		if (!u || typeof u !== "string") return false;
		const s = u.trim();
		if (!s || /[\r\n\0]/.test(s)) return false;
		if (s.startsWith("/") && !s.startsWith("//")) return !s.toLowerCase().startsWith("/private/");
		try {
			const p = new URL(s, window.location.origin);
			return (p.protocol === "https:" || p.protocol === "http:") && !p.pathname.toLowerCase().startsWith("/private/");
		} catch (e) {
			return false;
		}
	};
	for (const url of cssUrls) {
		if (!safeUrl(url)) continue;
		if (document.head.querySelector(`link[data-wl-extra-css="${url.replace(/"/g, '\\"')}"]`)) continue;
		const link = document.createElement("link");
		link.rel = "stylesheet";
		link.href = url;
		link.setAttribute("data-wl-extra-css", url);
		document.head.appendChild(link);
		debug(config, "loaded extra css", url);
	}
	for (const url of jsUrls) {
		if (!safeUrl(url)) continue;
		if (document.head.querySelector(`script[data-wl-extra-js="${url.replace(/"/g, '\\"')}"]`)) continue;
		const script = document.createElement("script");
		script.src = url;
		script.defer = true;
		script.setAttribute("data-wl-extra-js", url);
		document.head.appendChild(script);
		debug(config, "loaded extra js", url);
	}
}
