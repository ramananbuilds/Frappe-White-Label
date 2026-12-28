// Desk entry. Loaded by app_include_js inside /desk and /app/*.
import { getConfig, getMergedTextReplacements, debug, installExtraAssets } from "./modules/config";
import { installTextReplacer } from "./modules/text_replacer";
import { installLinkBlocker } from "./modules/link_blocker";
import { installUiOverrides } from "./modules/ui_overrides";
import { installTheme } from "./modules/theme";

let started = false;

function start() {
	if (started) return;
	const config = getConfig();
	if (!config || !config.enabled) return;
	started = true;

	debug(config, "starting", config);

	installTheme(config.theme);
	installUiOverrides(config);

	installTextReplacer(getMergedTextReplacements(config), {
		scan_text_nodes: config.text_policy?.scan_text_nodes,
		scan_attributes: config.text_policy?.scan_attributes,
		scan_titles_and_meta: config.text_policy?.scan_titles_and_meta,
	});

	installLinkBlocker(config.url_policy || {});
	installExtraAssets(config);

	// Re-apply idempotently when Desk refreshes toolbar or finishes booting.
	if (typeof $ !== "undefined") {
		$(document).off(".wl").on("toolbar_setup.wl app_ready.wl desktop_screen.wl", () => {
			installUiOverrides(config);
		});
	}
}

if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", start);
} else {
	start();
}
