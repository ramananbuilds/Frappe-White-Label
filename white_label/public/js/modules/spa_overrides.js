// Hide configured About / Help / Onboarding by CSS selector and swap logos.
// Re-applies on mutations because Vue / SvelteKit rerender often.

function hideBySelectors(selectors, label) {
	if (!selectors || !selectors.length) return null;
	const css = selectors.map((s) => `${s}{display:none !important;visibility:hidden !important;}`).join("\n");
	const style = document.createElement("style");
	style.dataset.wl = `spa-${label}`;
	style.textContent = css;
	document.head.appendChild(style);
	return style;
}

function replaceLogos(selectors, logoUrl) {
	if (!selectors || !selectors.length || !logoUrl) return;
	const apply = () => {
		selectors.forEach((sel) => {
			document.querySelectorAll(sel).forEach((el) => {
				if (el.tagName === "IMG") {
					if (el.getAttribute("src") !== logoUrl) el.setAttribute("src", logoUrl);
				} else {
					el.style.backgroundImage = `url('${logoUrl}')`;
				}
			});
		});
	};
	apply();
	const obs = new MutationObserver(() => apply());
	obs.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["src"] });
}

// CSS hide isn't enough when a Vue dialog mounts a backdrop sibling, so we
// also remove the matched elements outright as soon as they appear.
function aggressiveRemove(selectors) {
	if (!selectors || !selectors.length) return;
	const remove = () => {
		selectors.forEach((sel) => {
			document.querySelectorAll(sel).forEach((el) => {
				try {
					el.remove();
				} catch (e) {
					// ignore
				}
			});
		});
	};
	remove();
	const obs = new MutationObserver(() => remove());
	obs.observe(document.body, { subtree: true, childList: true });
}

export function installSpaOverrides(config, spaPrefix) {
	if (!config || !config.enabled) return;

	// Find the matching App Branding Config by route prefix
	let app = null;
	for (const [, cfg] of Object.entries(config.apps || {})) {
		const spa = cfg && cfg.spa;
		if (!spa || !spa.is_spa) continue;
		if (spa.route_prefix && (spaPrefix === spa.route_prefix || (spaPrefix || "").startsWith(spa.route_prefix))) {
			app = cfg;
			break;
		}
	}
	if (!app || !app.is_active) return;

	const spa = app.spa || {};

	// Hide About / Help / Onboarding / Extras via CSS first (instant)
	hideBySelectors(spa.hide_about, "about");
	hideBySelectors(spa.hide_help, "help");
	hideBySelectors(spa.hide_onboarding, "onboarding");
	hideBySelectors(spa.hide_extra, "extra");

	// Then aggressively remove them as soon as Vue mounts them
	aggressiveRemove([...(spa.hide_about || []), ...(spa.hide_help || []), ...(spa.hide_onboarding || [])]);

	// Replace logos with the per-app custom logo (or global logo as fallback)
	const logo = app.custom_logo || (config.assets && config.assets.logo) || null;
	replaceLogos(spa.logo_replace, logo);
}
