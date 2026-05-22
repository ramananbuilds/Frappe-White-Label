// Desk entry. Loaded by app_include_js inside /app/*.
import { getConfig, getMergedTextReplacements, debug } from "./modules/config";
import { installTextReplacer } from "./modules/text_replacer";
import { installLinkBlocker } from "./modules/link_blocker";
import { installUiOverrides } from "./modules/ui_overrides";
import { installTheme } from "./modules/theme";

function start() {
	const config = getConfig();
	if (!config || !config.enabled) return;

	debug(config, "starting", config);

	installTheme(config.theme);

	installUiOverrides(config);

	installTextReplacer(getMergedTextReplacements(config), {
		scan_text_nodes: config.text_policy?.scan_text_nodes,
		scan_attributes: config.text_policy?.scan_attributes,
		scan_titles_and_meta: config.text_policy?.scan_titles_and_meta,
	});

	installLinkBlocker(config.url_policy || {});

	// Frappe re-renders the toolbar on route changes; re-apply when it does.
	if (typeof $ !== "undefined") {
		$(document).on("toolbar_setup", () => installUiOverrides(config));
		$(document).on("app_ready", () => installUiOverrides(config));
	}
}

if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", start);
} else {
	start();
}
