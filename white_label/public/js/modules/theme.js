// Apply colour + typography tokens by injecting a single idempotent <style> tag at :root.
import { isSafeAssetUrl, sanitizeCss } from "./logo_map";

const FRAPPE_VAR_ALIASES = {
	"--wl-primary": ["--primary", "--primary-color", "--text-on-blue", "--btn-primary-bg"],
	"--wl-secondary": ["--secondary-color"],
	"--wl-text": ["--text-color"],
	"--wl-link": ["--link-color"],
	"--wl-bg": ["--bg-color", "--gray-50"],
	"--wl-surface": ["--card-bg", "--fg-color"],
	"--wl-border": ["--border-color", "--gray-200"],
	"--wl-muted": ["--text-muted", "--text-light", "--gray-500"],
	"--wl-navbar-bg": ["--navbar-bg"],
	"--wl-sidebar-bg": ["--sidebar-bg", "--sidebar-select-color"],
	"--wl-success": ["--green-500", "--success"],
	"--wl-warning": ["--yellow-500", "--warning"],
	"--wl-danger": ["--red-500", "--danger"],
	"--wl-info": ["--blue-500", "--info"],
	"--wl-radius": ["--border-radius"],
	"--wl-font-body": ["--font-family", "--font-stack"],
	"--wl-font-mono": ["--font-stack-monospace"],
};

// Polarity-sensitive surface/chrome tokens that MUST NOT override Frappe's
// native dark theme (`[data-theme="dark"]`). When dark mode is active,
// native dark surface/text/border/navbar/sidebar tokens remain intact so
// forms, tables, dialogs, inputs, and dark_logo stay high-contrast.
const LIGHT_ONLY_TOKENS = new Set([
	"--wl-text",
	"--wl-bg",
	"--wl-surface",
	"--wl-border",
	"--wl-muted",
	"--wl-navbar-bg",
	"--wl-navbar-text",
	"--wl-sidebar-bg",
	"--wl-sidebar-text",
]);

function buildVarLines(entries) {
	const lines = [];
	for (const [token, value] of entries) {
		if (!token || !value) continue;
		lines.push(`${token}: ${value};`);
		for (const alias of FRAPPE_VAR_ALIASES[token] || []) {
			lines.push(`${alias}: ${value};`);
		}
	}
	return lines;
}

function buildRootBlock(vars) {
	const entries = Object.entries(vars);
	const neutralLines = buildVarLines(entries.filter(([k]) => !LIGHT_ONLY_TOKENS.has(k)));
	const lightLines = buildVarLines(entries.filter(([k]) => LIGHT_ONLY_TOKENS.has(k)));
	const blocks = [];
	if (neutralLines.length) blocks.push(`:root { ${neutralLines.join(" ")} }`);
	if (lightLines.length) blocks.push(`:root:not([data-theme="dark"]) { ${lightLines.join(" ")} }`);
	return blocks.join("\n");
}

function buildComponentRules(vars) {
	const rules = [];
	const lightScope = `:root:not([data-theme="dark"])`;
	if (vars["--wl-font-body"]) {
		rules.push(`body, .frappe-app, .desk-page { font-family: var(--wl-font-body) !important; }`);
	}
	if (vars["--wl-font-size"]) {
		rules.push(`body { font-size: var(--wl-font-size) !important; }`);
	}
	if (vars["--wl-font-heading"]) {
		rules.push(`h1, h2, h3, h4, h5, h6, .heading { font-family: var(--wl-font-heading) !important; }`);
	}
	if (vars["--wl-heading-weight"]) {
		rules.push(`h1, h2, h3, h4, h5, h6 { font-weight: var(--wl-heading-weight) !important; }`);
	}
	if (vars["--wl-font-mono"]) {
		rules.push(`code, pre, kbd, samp { font-family: var(--wl-font-mono) !important; }`);
	}
	if (vars["--wl-radius"]) {
		rules.push(`.btn, .form-control, .card, .modal-content, input, select, textarea { border-radius: var(--wl-radius) !important; }`);
	}
	if (vars["--wl-shadow"]) {
		rules.push(`${lightScope} .card, ${lightScope} .widget, ${lightScope} .modal-content, ${lightScope} .dropdown-menu { box-shadow: var(--wl-shadow) !important; }`);
	}
	if (vars["--wl-navbar-bg"]) {
		rules.push(`${lightScope} .navbar, ${lightScope} header.navbar, ${lightScope} .navbar-default { background-color: var(--wl-navbar-bg) !important; }`);
	}
	if (vars["--wl-navbar-text"]) {
		rules.push(`${lightScope} .navbar, ${lightScope} .navbar a, ${lightScope} .navbar-nav > li > a { color: var(--wl-navbar-text) !important; }`);
	}
	if (vars["--wl-sidebar-bg"]) {
		rules.push(`${lightScope} .sidebar, ${lightScope} .layout-side-section, ${lightScope} .standard-sidebar { background-color: var(--wl-sidebar-bg) !important; }`);
	}
	if (vars["--wl-sidebar-text"]) {
		rules.push(`${lightScope} .sidebar a, ${lightScope} .layout-side-section a, ${lightScope} .standard-sidebar a { color: var(--wl-sidebar-text) !important; }`);
	}
	if (vars["--wl-navbar-height"]) {
		rules.push(`.navbar, header.navbar { height: var(--wl-navbar-height) !important; min-height: var(--wl-navbar-height) !important; }`);
	}
	if (vars["--wl-sidebar-width"]) {
		rules.push(`.layout-side-section, .standard-sidebar { width: var(--wl-sidebar-width) !important; }`);
	}
	if (vars["--wl-primary"]) {
		rules.push(`.btn-primary, .btn-primary:focus { background-color: var(--wl-primary) !important; border-color: var(--wl-primary) !important; }`);
		// Do NOT override global `a` tags: unscoped `a { color: ... }` bleeds into
		// dark-background cards (e.g. LMS `text-white` course thumbnails) and SPA sidebar navs.
		rules.push(`.text-primary, .wl-link, a.btn-link, .form-control-static a.underline { color: var(--wl-link, var(--wl-primary)); }`);
	}
	if (vars["--wl-secondary"]) {
		rules.push(`.wl-secondary, .nav-tabs .nav-link.active { border-bottom-color: var(--wl-secondary); }`);
	}
	return rules.join("\n");
}

function ensureFontLink(url) {
	if (!url || !isSafeAssetUrl(url)) return;
	const existing = [...document.querySelectorAll('link[data-wl="font"]')].find((el) => el.getAttribute("href") === url);
	if (existing) return;
	const link = document.createElement("link");
	link.rel = "stylesheet";
	link.href = url;
	link.dataset.wl = "font";
	document.head.appendChild(link);
}

export function cleanupTheme() {
	if (typeof document === "undefined") return;
	const style = document.getElementById("wl-theme-style");
	if (style) style.remove();
	document.querySelectorAll('link[data-wl="font"]').forEach((el) => el.remove());
}

export function installTheme(theme) {
	if (!theme || !theme.enabled) {
		cleanupTheme();
		return;
	}
	const vars = theme.vars || {};
	if (!Object.keys(vars).length && !theme.extra_css_variables && !theme.font_import_url) return;

	ensureFontLink(theme.font_import_url);

	let css = buildRootBlock(vars);
	if (theme.extra_css_variables) {
		css += `\n:root { ${theme.extra_css_variables} }`;
	}
	css += "\n" + buildComponentRules(vars);

	const id = "wl-theme-style";
	let style = document.getElementById(id);
	if (!style) {
		style = document.createElement("style");
		style.id = id;
		document.head.appendChild(style);
	}
	style.textContent = sanitizeCss(css);
}
