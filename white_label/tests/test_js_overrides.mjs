import assert from "node:assert/strict";
import { filterDropdownOptions, installUiOverrides, cleanupUiOverrides, resolveDeskIconAppKey } from "../public/js/modules/ui_overrides.js";
import { installExtraAssets } from "../public/js/modules/config.js";
import { installTheme, cleanupTheme } from "../public/js/modules/theme.js";
import { scrubDashboardPromotions } from "../public/js/modules/spa_overrides.js";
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

// 5. Regression (RC3): resolveDeskIconAppKey handles Frappe v16 desktop_icons_item.html
//    (data-id + data-logo, no data-app) and never overwrites custom /files/* logos with monogram.
const deskCfg = {
	enabled: true,
	brand_name: "Acme",
	assets: {},
	apps: {
		erpnext: { is_active: true, custom_title: "ERP", custom_logo: "/files/erp-icon.png" },
		hrms: { is_active: true, custom_title: "HR", custom_logo: "/files/hr-icon.png" },
	},
};
const makeTileImg = (holderAttrs, imgSrc) => {
	const holder = {
		getAttribute: (k) => (k in holderAttrs ? holderAttrs[k] : null),
	};
	return {
		getAttribute: (k) => (k === "src" ? imgSrc : null),
		closest: (sel) => (sel.includes(".desktop-icon") ? holder : null),
	};
};
assert.equal(resolveDeskIconAppKey(makeTileImg({ "data-id": "ERP", "data-logo": "/files/erp-icon.png" }, "/files/erp-icon.png"), deskCfg), "erpnext");
assert.equal(resolveDeskIconAppKey(makeTileImg({ "data-id": "HR" }, "/assets/hrms/images/hrms-logo.svg"), deskCfg), "hrms");
assert.equal(resolveDeskIconAppKey(makeTileImg({ "data-app": "crm" }, "/assets/crm/images/logo.svg"), deskCfg), "crm");
assert.equal(resolveDeskIconAppKey(makeTileImg({ "data-id": "CustomApp" }, "/files/custom-app.png"), deskCfg), null);

// 6. Regression (RC3): CRM Dashboard "Install Insights" upsell hidden only when hide_promotional_integrations !== false.
const makeBtn = (text) => {
	const styles = {};
	const attrs = {};
	return {
		textContent: text,
		styles,
		attrs,
		closest: () => null,
		style: { setProperty: (k, v) => { styles[k] = v; } },
		setAttribute: (k, v) => { attrs[k] = v; },
	};
};
const btnInsights = makeBtn("Install Insights");
const btnRefresh = makeBtn("Refresh");
const btnEdit = makeBtn("Edit");
const fakeRoot = { nodeType: 1, querySelectorAll: () => [btnInsights, btnRefresh, btnEdit] };
scrubDashboardPromotions(fakeRoot, { visibility: { hide_promotional_integrations: true } }, "crm");
assert.equal(btnInsights.styles.display, "none", "Install Insights must be hidden when hide_promotional_integrations is enabled");
assert.equal(btnInsights.attrs["aria-hidden"], "true");
assert.equal(btnRefresh.styles.display, undefined, "Refresh button must remain visible");
assert.equal(btnEdit.styles.display, undefined, "Edit button must remain visible");

const btnInsightsOptOut = makeBtn("Install Insights");
scrubDashboardPromotions({ nodeType: 1, querySelectorAll: () => [btnInsightsOptOut] }, { visibility: { hide_promotional_integrations: false } }, "crm");
assert.equal(btnInsightsOptOut.styles.display, undefined, "Install Insights must remain visible when explicitly opted out");

// 7. Regression (Stage 2E.1): installExtraAssets loads valid JS/CSS and rejects unsafe/private URLs.
const appended = [];
const prevDoc = globalThis.document;
const prevWin = globalThis.window;
globalThis.window = { location: { origin: "https://tenant.example" } };
globalThis.document = {
	head: {
		querySelector: () => null,
		appendChild: (el) => appended.push(el),
	},
	createElement: (tag) => ({ tag, setAttribute(k, v) { this[k] = v; } }),
};
try {
	installExtraAssets({
		enabled: true,
		advanced: {
			extra_css: ["/files/custom.css", "javascript:alert(1)", "/private/files/secret.css"],
			extra_js: ["https://cdn.example/helper.js", "/private/files/secret.js"],
		},
	});
	assert.equal(appended.length, 2, "Only safe public CSS and JS URLs must be appended");
	assert.equal(appended[0].tag, "link");
	assert.equal(appended[0].href, "/files/custom.css");
	assert.equal(appended[1].tag, "script");
	assert.equal(appended[1].src, "https://cdn.example/helper.js");
} finally {
	globalThis.document = prevDoc;
	globalThis.window = prevWin;
}

// 8. Regression (RC5): installTheme injects style and cleanupTheme removes it when disabled.
let themeStyleEl = null;
const prevDoc2 = globalThis.document;
globalThis.document = {
	getElementById: (id) => (id === "wl-theme-style" ? themeStyleEl : null),
	head: { appendChild: (el) => { if (el.id === "wl-theme-style") themeStyleEl = el; } },
	createElement: (tag) => ({ tag, id: "", textContent: "", remove() { themeStyleEl = null; } }),
	querySelectorAll: () => [],
};
try {
	installTheme({
		enabled: true,
		vars: {
			"--wl-primary": "#0F766E",
			"--wl-bg": "#F5F3FF",
			"--wl-surface": "#FFFFFF",
			"--wl-navbar-bg": "#4C1D95",
			"--wl-sidebar-bg": "#F5F3FF",
		},
	});
	assert.ok(themeStyleEl && themeStyleEl.textContent.includes("#0F766E"), "Theme style must be applied");
	const darkIdx = themeStyleEl.textContent.indexOf(':root:not([data-theme="dark"])');
	assert.ok(darkIdx !== -1, "Light polarity tokens must be scoped outside data-theme=dark");
	const neutralPart = themeStyleEl.textContent.slice(0, darkIdx);
	const lightPart = themeStyleEl.textContent.slice(darkIdx);
	assert.ok(neutralPart.includes("--wl-primary: #0F766E"), "Neutral accent token must stay in :root");
	assert.ok(!neutralPart.includes("--wl-bg:"), "Light background token must NOT leak into unscoped :root");
	assert.ok(!neutralPart.includes("--wl-surface:"), "Light surface token must NOT leak into unscoped :root");
	assert.ok(lightPart.includes("--wl-bg: #F5F3FF"), "Light background token must apply in light mode");
	assert.ok(lightPart.includes("--wl-surface: #FFFFFF"), "Light surface token must apply in light mode");
	assert.ok(lightPart.includes(':root:not([data-theme="dark"]) .navbar'), "Navbar bg rule must be scoped outside dark mode");
	cleanupTheme();
	assert.equal(themeStyleEl, null, "cleanupTheme must remove theme style tag");
} finally {
	globalThis.document = prevDoc2;
}

// 9. Regression (RC6): JS text replacer preserves emails, URLs, and asset paths.
const { applyToString } = await import("../public/js/modules/text_replacer.js");
const rc6Rules = [
	{ re: /Frappe Framework/g, replace: "AcmeCloud" },
	{ re: /\bFrappe\b/gi, replace: "AcmeCloud" },
];
assert.equal(applyToString("admin@frappe.invalid", rc6Rules), "admin@frappe.invalid");
assert.equal(applyToString("support@frappe.io", rc6Rules), "support@frappe.io");
assert.equal(applyToString("https://example.com/frappe?ref=frappe", rc6Rules), "https://example.com/frappe?ref=frappe");
assert.equal(applyToString("/assets/frappe/images/logo.svg", rc6Rules), "/assets/frappe/images/logo.svg");
assert.equal(applyToString("Welcome to Frappe Framework", rc6Rules), "Welcome to AcmeCloud");

// 10. Regression (v0.3.0): Modular JS adapter registry covers Insights, Raven, LMS, Lending,
//     protects customer-authored content selectors, and keeps Raven lightweight.
const { getJsAdapter, getJsAdapterForPrefix, buildSwitcherLogoMap, buildLabelAliasMap } = await import("../public/js/adapters/registry.js");
const { GLOBAL_PROTECTED_SELECTORS } = await import("../public/js/adapters/shared.js");
assert.equal(getJsAdapter("insights").display_label, "Insights");
assert.equal(getJsAdapter("raven").framework, "react");
assert.equal(getJsAdapter("raven").skip_global_text_replacer, true, "Raven must skip global text-node MutationObserver");
assert.equal(getJsAdapterForPrefix("/lms/courses").app_name, "lms");
assert.equal(getJsAdapter("lending").route_prefix, null);
const logoMap = buildSwitcherLogoMap();
assert.equal(logoMap["/assets/insights/frontend/insights-logo.png"], "insights");
assert.equal(logoMap["/assets/raven/raven_logo.svg"], "raven");
assert.equal(logoMap["/assets/lms/frontend/learning.svg"], "lms");
assert.equal(logoMap["/assets/lending/images/frappe-lending-logo.svg"], "lending");
const aliases = buildLabelAliasMap();
assert.equal(aliases["intelligence"], "insights");
assert.equal(aliases["connect"], "raven");
assert.equal(aliases["learning"], "lms");
assert.ok(GLOBAL_PROTECTED_SELECTORS.includes(".cm-editor"), "Insights SQL editor must be protected");
assert.ok(GLOBAL_PROTECTED_SELECTORS.includes("[data-message-id]"), "Raven messages must be protected");
assert.ok(GLOBAL_PROTECTED_SELECTORS.includes(".lms-certificate"), "LMS certificates must be protected");
assert.ok(GLOBAL_PROTECTED_SELECTORS.includes("[data-doctype^='Loan ']"), "Lending loan forms must be protected");

// 11. Regression (Stage 3A.1): isProtectedElement enforces global + per-adapter extraSelectors.
const { isProtectedElement } = await import("../public/js/adapters/shared.js");
const mockElWithClosest = (matched) => ({
	nodeType: 1,
	closest: (sel) => (matched.some((m) => sel.includes(m)) ? {} : null),
});
assert.equal(isProtectedElement(mockElWithClosest([".cm-editor"])), true, "Global protected SQL editor must match");
assert.equal(isProtectedElement(mockElWithClosest([".custom-protected-zone"]), [".custom-protected-zone"]), true, "Extra adapter protected selector must match");
assert.equal(isProtectedElement(mockElWithClosest(["nav"])), false, "Navigation chrome must remain brandable");

// 12. Regression (v0.3.2): Insights WorkbookNavbar.vue / GeneralSettings.vue /
//     UpgradeStepView.vue / LoginBox.vue inline data URI logo MUST match regardless
//     of parent tag (<router-link> inside <div>, no aside/nav/header/sidebar),
//     while unrelated data URI SVG UI icons MUST NOT be replaced.
const { isInsightsBrandLogoSrc } = await import("../public/js/adapters/insights.js");
const insightsDataUri =
	"data:image/svg+xml,%3csvg%20width='118'%20height='118'%20viewBox='0%200%20118%20118'%20fill='none'%20xmlns='http://www.w3.org/2000/svg'%3e%3cpath%20fill='%231C2925'/%3e%3cpath%20fill='%23FFDE32'/%3e%3c/svg%3e";
const insightsFullDataUri =
	"data:image/svg+xml,%3csvg%20width='171'%20height='38'%20viewBox='0%200%20171%2038'%20fill='none'%3e%3cpath%20fill='%231C2925'/%3e%3cpath%20fill='%23FFDE32'/%3e%3c/svg%3e";
const unrelatedUiIcon =
	"data:image/svg+xml,%3csvg%20width='24'%20height='24'%20viewBox='0%200%2024%2024'%20fill='none'%3e%3cpath%20fill='%23333333'/%3e%3c/svg%3e";
const unrelated118Chart =
	"data:image/svg+xml,%3csvg%20width='118'%20height='118'%20viewBox='0%200%20118%20118'%20fill='none'%3e%3cpath%20fill='%232563EB'/%3e%3c/svg%3e";
assert.equal(isInsightsBrandLogoSrc(insightsDataUri), true, "Insights 118x118 brand mark data URI must match");
assert.equal(isInsightsBrandLogoSrc(insightsFullDataUri), true, "Insights 171x38 full wordmark data URI must match");
assert.equal(getJsAdapter("insights").logo_match(insightsDataUri, { closest: () => null }), true, "WorkbookNavbar <div><a><img> must match even outside aside/nav/header");
assert.equal(isInsightsBrandLogoSrc(unrelatedUiIcon), false, "Unrelated 24x24 UI icon must NOT match");
assert.equal(isInsightsBrandLogoSrc(unrelated118Chart), false, "Unrelated 118x118 non-Insights SVG must NOT match");
assert.deepEqual(getJsAdapter("hrms").inline_svg_viewboxes, ["0 0 117 117", "0 0 116 30"], "HRMS FrappeHRLogo & FrappeHRLogoType viewBoxes must be registered");

// 13. Regression (v0.3.3):
//     a) theme.js must NOT emit unscoped global `a, .text-primary` rule (breaks LMS dark cards).
//     b) applySpaTitle must normalize leading-separator titles ("| Raven", "| Brand").
//     c) applySpaSidebarLabel must replace exact standalone chrome label ("Insights" -> "Intelligence").
const themeHead = [];
const prevDoc3 = globalThis.document;
let styleObj = null;
const mockInsightLabel = { textContent: "Insights", children: [], closest: () => null };
const mockProtectedLabel = { textContent: "Insights", children: [], closest: (s) => (s.includes("table") || s.includes(".cm-editor") ? {} : null) };
globalThis.document = {
	title: "| Acme",
	head: {
		appendChild: (el) => { if (el.id === "wl-theme-style") styleObj = el; themeHead.push(el); },
		querySelector: () => null,
	},
	getElementById: (id) => (id === "wl-theme-style" ? styleObj : null),
	createElement: (tag) => ({ tagName: tag.toUpperCase(), id: "", textContent: "", setAttribute: () => {}, remove: () => { styleObj = null; } }),
	querySelectorAll: (sel) => {
		if (sel.includes("aside")) return [{ nodeType: 1, closest: () => null, querySelectorAll: () => [mockInsightLabel, mockProtectedLabel] }];
		return [];
	},
};
installTheme({ enabled: true, vars: { "--wl-primary": "#2563EB" } });
assert.ok(styleObj && !/(^|\n)a,\s*\.text-primary\b/.test(styleObj.textContent), "theme.js must not inject unscoped `a { color: ... }` rule");
cleanupTheme();

const { applySpaTitle, applySpaSidebarLabel } = await import("../public/js/modules/spa_overrides.js");
const v033Cfg = {
	product_name: "Acme",
	browser_title_format: "{app} · {brand}",
	apps: { raven: { is_active: true, custom_title: "Connect" }, insights: { is_active: true, custom_title: "Intelligence" } },
};
globalThis.document.title = "| Acme";
applySpaTitle(v033Cfg, "raven", v033Cfg.apps.raven);
assert.equal(globalThis.document.title, "Connect · Acme", "Leading-separator title '| Acme' must normalize to 'Connect · Acme'");

globalThis.document.title = "| Insights";
applySpaTitle(v033Cfg, "insights", v033Cfg.apps.insights);
assert.equal(globalThis.document.title, "Intelligence · Acme", "Leading-separator title '| Insights' must normalize to 'Intelligence · Acme'");

globalThis.document.title = "Workbooks | Insights";
applySpaTitle(v033Cfg, "insights", v033Cfg.apps.insights);
assert.equal(globalThis.document.title, "Workbooks | Intelligence", "Trailing upstream suffix must still rewrite cleanly");

applySpaSidebarLabel(v033Cfg, "insights", v033Cfg.apps.insights);
assert.equal(mockInsightLabel.textContent, "Intelligence", "Insights sidebar header brand label must rewrite to 'Intelligence'");
assert.equal(mockProtectedLabel.textContent, "Insights", "Protected table/editor cell must NEVER be rewritten");
assert.equal(getJsAdapter("helpdesk").skip_global_text_replacer, true, "Helpdesk must skip global text replacer to protect ticket subjects/replies");
assert.equal(getJsAdapter("crm").skip_global_text_replacer, true, "CRM must skip global text replacer to protect leads/deals/notes");
assert.equal(getJsAdapter("insights").skip_global_text_replacer, true, "Insights must skip global text replacer to protect SQL/dashboards");
assert.equal(getJsAdapter("lms").skip_global_text_replacer, true, "LMS must skip global text replacer to protect courses/lessons");

// 14. Regression (v0.3.4): Non-semantic SPA brand-switcher button (Insights v3 UserDropdown.vue:
//     <button><img alt="logo"><div>Insights</div></button> with NO <aside>/sidebar ancestor).
const mockBtnLabel = { textContent: "Insights", children: [], closest: () => null };
const mockBrandBtn = {
	nodeType: 1,
	closest: (s) => (s.includes("button") ? mockBrandBtn : null),
	querySelectorAll: () => [mockBtnLabel],
};
globalThis.document.querySelectorAll = (sel) => {
	if (sel.includes("button img[alt='logo']")) return [{ closest: (s) => (s === "button" ? mockBrandBtn : null) }];
	return [];
};
applySpaSidebarLabel(v033Cfg, "insights", v033Cfg.apps.insights);
assert.equal(mockBtnLabel.textContent, "Intelligence", "Insights UserDropdown.vue non-semantic button label must rewrite to 'Intelligence'");

// 15. Regression (v0.3.5 / DEF-008): LMS "Getting started" onboarding heading
//     ("Welcome to Frappe Learning") must rewrite to "Welcome to <custom_title|Learning>"
//     without mutating instructor-authored course cards, descriptions, or lessons.
const { applySpaOnboardingLabels } = await import("../public/js/modules/spa_overrides.js");
const mockOnboardHeading = { textContent: "Welcome to Frappe Learning", children: [], closest: () => null };
const mockProtectedCourseHeading = { textContent: "Welcome to Frappe Learning", children: [], closest: (s) => (s.includes(".course-card") ? {} : null) };
const mockCourseGuideTitle = { textContent: "A guide to Frappe Learning", children: [], closest: () => null };
globalThis.document.querySelectorAll = (sel) => {
	if (sel === "div, h1, h2, h3, h4, p, span") {
		return [mockOnboardHeading, mockProtectedCourseHeading, mockCourseGuideTitle];
	}
	return [];
};
const v035Cfg = {
	product_name: "Acme",
	apps: { lms: { is_active: true, custom_title: "Academy" } },
};
applySpaOnboardingLabels(v035Cfg, "lms", v035Cfg.apps.lms);
assert.equal(mockOnboardHeading.textContent, "Welcome to Academy", "LMS onboarding heading must use configured custom_title");
assert.equal(mockProtectedCourseHeading.textContent, "Welcome to Frappe Learning", "Protected .course-card content must NEVER be rewritten");
assert.equal(mockCourseGuideTitle.textContent, "A guide to Frappe Learning", "Course titles containing 'Frappe Learning' must remain untouched");
mockOnboardHeading.textContent = "Welcome to Frappe Learning";
applySpaOnboardingLabels({ product_name: "Acme", apps: { lms: { is_active: false } } }, "lms", { is_active: false });
assert.equal(mockOnboardHeading.textContent, "Welcome to Learning", "LMS onboarding heading must fall back to adapter display_label 'Learning'");
globalThis.document = prevDoc3;

console.log("test_js_overrides.mjs: ALL PASSED");
