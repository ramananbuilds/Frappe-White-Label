// Website / login / portal entry.
// Server-side update_website_context already renders the logo, splash_image,
// favicon, and brand_html before first paint; this enhances dynamic surfaces.
import { getConfig, getMergedTextReplacements } from "./modules/config";
import { installTextReplacer } from "./modules/text_replacer";
import { installLinkBlocker } from "./modules/link_blocker";
import { installTheme } from "./modules/theme";
import { ensureStyleTag, isSafeAssetUrl } from "./modules/logo_map";

async function start() {
	let config = getConfig();
	if (!config || !config.enabled) {
		try {
			const res = await fetch("/api/method/white_label.api.branding.get_config", { credentials: "same-origin" });
			if (!res.ok) return;
			const json = await res.json();
			config = json.message || { enabled: false };
			window.white_label = config;
		} catch (e) {
			return;
		}
	}
	if (!config.enabled) return;

	installTheme(config.theme);

	installTextReplacer(getMergedTextReplacements(config), {
		scan_text_nodes: config.text_policy?.scan_text_nodes,
		scan_attributes: config.text_policy?.scan_attributes,
		scan_titles_and_meta: config.text_policy?.scan_titles_and_meta,
	});

	installLinkBlocker(config.url_policy || {});

	const assets = config.assets || {};
	if (isSafeAssetUrl(assets.favicon)) {
		document.querySelectorAll("link[rel~='icon'], link[rel='shortcut icon']").forEach((l) => {
			if (l.getAttribute("href") !== assets.favicon) l.setAttribute("href", assets.favicon);
		});
	}
	if (isSafeAssetUrl(assets.logo)) {
		document.querySelectorAll(".navbar-brand img, .website-logo img, img.brand-image, img.app-logo").forEach((img) => {
			if (img.getAttribute("src") !== assets.logo) img.setAttribute("src", assets.logo);
			img.style.visibility = "visible";
		});
	}

	const css = (config.advanced && config.advanced.custom_css) || "";
	ensureStyleTag("custom", css);
}

if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", start);
} else {
	start();
}
