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
	if (config.brand_name) {
		addRule({ find: "Frappe Framework", replace: config.brand_name, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Technologies", replace: config.brand_name, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Cloud", replace: `${config.brand_name} Cloud`, case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe HR", replace: "HR", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe CRM", replace: "CRM", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "Frappe Helpdesk", replace: "Helpdesk", case_sensitive: true, whole_word: false, is_regex: false });
		addRule({ find: "ERPNext", replace: config.brand_name, case_sensitive: true, whole_word: true, is_regex: false });
	}
	return rules;
}

export function debug(config, ...args) {
	if (config && config.advanced && config.advanced.debug_logging) {
		// eslint-disable-next-line no-console
		console.debug("[white_label]", ...args);
	}
}
