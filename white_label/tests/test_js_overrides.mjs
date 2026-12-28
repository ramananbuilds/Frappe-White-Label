import assert from "node:assert/strict";
import { filterDropdownOptions, installUiOverrides, cleanupUiOverrides } from "../public/js/modules/ui_overrides.js";
import {
	isGenericSupportLabel,
	isUpstreamCommunityLabel,
	isUpstreamDocsLabel,
	resolveApprovedDocs,
	resolveApprovedSupport,
} from "../public/js/modules/logo_map.js";

// Note: ui_overrides imports "./logo_map" without extension (esbuild style).
// When run directly under Node ESM, this script tests via a tiny data check or loader.
const baseCfg = {
	enabled: true,
	brand_name: "Acme Suite",
	support_url: "",
	docs_url: "",
	visibility: {
		hide_about_dialog: true,
		hide_help_menu: false,
		hide_keyboard_shortcuts: false,
		hide_release_notes: true,
	},
	url_policy: { enabled: true },
};

// 1. Bare Vue-style Help submenu (no href) gets hidden and empty parent Help removed.
const filtered = filterDropdownOptions(
	[
		{ label: "Apps" },
		{ type: "separator" },
		{
			label: "Help",
			submenu: [{ label: "Docs" }, { label: "Support" }, { label: "Documentation" }],
		},
		{ type: "separator" },
		{ label: "Keyboard Shortcuts" },
		{ label: "About" },
		{ label: "Frappe Support" },
		{ label: "User Forum" },
		{ label: "Release Notes" },
		{ label: "Logout" },
	],
	baseCfg,
	{ insertSupportAtEnd: true }
);
assert.deepEqual(
	filtered.filter((i) => i.type !== "separator").map((i) => i.label),
	["Apps", "Keyboard Shortcuts", "Logout"],
	"Empty Help parent, About, Frappe Support, Forum, and Release Notes must be removed while preserving Apps/Shortcuts/Logout"
);
assert.equal(filtered.filter((i) => i.type === "separator").length, 1, "Duplicate separators must be collapsed");

// 2. Approved custom docs_url and support_url replace upstream items instead of hiding them.
const customCfg = {
	...baseCfg,
	docs_url: "https://docs.acme.example",
	support_url: "https://support.acme.example",
};
const withCustom = filterDropdownOptions(
	[
		{
			label: "Help",
			submenu: [{ label: "Docs" }, { label: "Support" }],
		},
		{ label: "Logout" },
	],
	customCfg,
	{ insertSupportAtEnd: true }
);
const help = withCustom.find((i) => i.label === "Help");
assert.ok(help, "Help parent must stay when custom docs/support URLs are approved");
assert.equal(help.submenu[0].href, "https://docs.acme.example");
assert.equal(help.submenu[1].href, "https://support.acme.example");
assert.equal(help.submenu[1].label, "Acme Suite Support");

// 3. Upstream vendor URLs are rejected even if pasted into docs_url or support_url.
assert.equal(resolveApprovedDocs({ docs_url: "https://docs.frappe.io/crm" }), null);
assert.equal(resolveApprovedSupport({ support_url: "https://support.frappe.io" }), null);
assert.equal(isUpstreamDocsLabel("Documentation"), true);
assert.equal(isGenericSupportLabel("Support"), true);
assert.equal(isUpstreamCommunityLabel("Frappe Cloud"), true);

// 4. Regression: installUiOverrides must NEVER falsify frappe.boot.setup_complete
//    or overwrite frappe.setup.show (prevents infinite /desk <-> setup-wizard loop).
const origDocument = globalThis.document;
const origFrappe = globalThis.frappe;
const styleMap = new Map();
const noop = () => {};
const fakeEl = () => ({
	nodeType: 1,
	dataset: {},
	children: [],
	style: { setProperty: noop },
	textContent: "",
	matches: () => false,
	querySelectorAll: () => [],
	querySelector: () => null,
	closest: () => null,
	getAttribute: () => null,
	setAttribute: noop,
	remove: function () { styleMap.delete(this.dataset.wl); },
});
globalThis.document = {
	documentElement: { getAttribute: () => "light" },
	head: {
		querySelector: (sel) => {
			const m = sel.match(/data-wl="([^"]+)"/);
			return m ? styleMap.get(m[1]) || null : null;
		},
		appendChild: (el) => { if (el.dataset?.wl) styleMap.set(el.dataset.wl, el); },
	},
	body: fakeEl(),
	createElement: () => fakeEl(),
	querySelectorAll: () => [],
};
const origShow = function originalSetupShow() { return "shown"; };
globalThis.frappe = {
	boot: { setup_complete: 0, onboarding_tours: [{ name: "Tour" }], app_data: [] },
	setup: { show: origShow },
	ui: { toolbar: {}, misc: {} },
};
globalThis.MutationObserver = class { observe() {} disconnect() {} };
try {
	installUiOverrides({
		enabled: true,
		brand_name: "Test",
		visibility: { hide_setup_wizard: true, hide_onboarding_tours: true },
		assets: {},
	});
	assert.equal(globalThis.frappe.boot.setup_complete, 0, "setup_complete must remain 0");
	assert.equal(globalThis.frappe.setup.show, origShow, "frappe.setup.show must not be replaced");
	assert.deepEqual(globalThis.frappe.boot.onboarding_tours, [], "onboarding_tours should be cleared independently");
} finally {
	cleanupUiOverrides();
	globalThis.document = origDocument;
	globalThis.frappe = origFrappe;
}

console.log("test_js_overrides.mjs: ALL PASSED");
