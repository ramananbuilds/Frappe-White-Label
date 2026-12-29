// Scoped JS adapter registry. Returns only the active adapter for a given app or prefix.
import { crmAdapter } from "./crm";
import { helpdeskAdapter } from "./helpdesk";
import { hrmsAdapter } from "./hrms";
import { insightsAdapter } from "./insights";
import { ravenAdapter } from "./raven";
import { lmsAdapter } from "./lms";
import { lendingAdapter } from "./lending";
import { wikiAdapter } from "./wiki";
import { matchesPrefix } from "./shared";

export const SPA_ADAPTERS = {
	crm: crmAdapter,
	helpdesk: helpdeskAdapter,
	hrms: hrmsAdapter,
	insights: insightsAdapter,
	raven: ravenAdapter,
	lms: lmsAdapter,
	lending: lendingAdapter,
	wiki: wikiAdapter,
};

export function getJsAdapter(appName) {
	if (!appName) return null;
	return SPA_ADAPTERS[String(appName).toLowerCase()] || null;
}

export function getJsAdapterForPrefix(prefix) {
	if (!prefix) return null;
	for (const adapter of Object.values(SPA_ADAPTERS)) {
		if (adapter.route_prefix && matchesPrefix(prefix, adapter.route_prefix)) {
			return adapter;
		}
	}
	// Legacy /wiki alias compatibility
	if (matchesPrefix(prefix, "/wiki")) return wikiAdapter;
	return null;
}

export function buildSwitcherLogoMap() {
	const map = {
		"/assets/frappe/images/framework.png": "frappe",
		"/assets/frappe/images/frappe-framework-logo.svg": "frappe",
		"/assets/helpdesk/desk/desk.png": "frappe",
		"/assets/erpnext/images/erpnext-logo.svg": "erpnext",
	};
	for (const adapter of Object.values(SPA_ADAPTERS)) {
		for (const p of adapter.upstream_logo_paths || []) {
			map[p] = adapter.app_name;
		}
	}
	return map;
}

export function buildLabelAliasMap() {
	const map = {
		erp: "erpnext",
		erpnext: "erpnext",
		framework: "frappe",
		"frappe framework": "frappe",
	};
	for (const adapter of Object.values(SPA_ADAPTERS)) {
		map[adapter.app_name] = adapter.app_name;
		for (const alias of adapter.label_aliases || []) {
			map[String(alias).toLowerCase()] = adapter.app_name;
		}
	}
	return map;
}
