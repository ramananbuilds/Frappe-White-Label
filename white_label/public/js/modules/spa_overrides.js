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

// Replace inline SVG logos (e.g. Helpdesk viewBox='0 0 118 118', CRM
// viewBox='0 0 300 300') with an image (src set to the app's custom logo).
// Selectors come from App Branding Config.spa_logo_replace_selectors
// (newline-separated). Idempotent: once an SVG is swapped it no longer
// matches the selector, so re-applying on route changes is safe.
export function replaceSpaLogos(selectors, logoUrl) {
	if (!selectors || !logoUrl) return;
	const list = Array.isArray(selectors)
		? selectors
		: String(selectors).split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
	if (!list.length) return;
	const apply = () => {
			list.forEach((sel) => {
				try {
					document.querySelectorAll(sel).forEach((el) => {
						if (el.tagName === "IMG") {
							if (el.getAttribute("src") !== logoUrl) el.setAttribute("src", logoUrl);
						} else if (el.tagName === "SVG") {
							const img = document.createElement("img");
							img.src = logoUrl;
							img.alt = el.getAttribute("aria-label") || el.getAttribute("title") || "logo";
							img.style.display = "inline-block";
							const width = el.getAttribute("width") || el.clientWidth;
							const height = el.getAttribute("height") || el.clientHeight;
							if (width) img.setAttribute("width", width);
							if (height) img.setAttribute("height", height);
							try {
								el.parentNode.replaceChild(img, el);
							} catch (e) {
								// ignore
							}
						} else {
							el.style.backgroundImage = `url('${logoUrl}')`;
						}
					});
				} catch (e) {
					// ignore bad selector
				}
			});
		};
	apply();
	const obs = new MutationObserver(() => apply());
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

	// Swap inline SVG logos (viewBox-based) that src replacement can't touch
	const spaSelectors = app.spa_logo_replace_selectors || (app.spa && app.spa.logo_replace) || null;
	replaceSpaLogos(spaSelectors, logo);

	// Fallback: replace known inline logo SVGs by viewBox when selectors don't match
	// (Helpdesk uses viewBox="0 0 118 118", CRM uses viewBox="0 0 300 300")
	const viewBoxLogoMap = {
		'0 0 118 118': logo,
		'0 0 300 300': logo,
	};
	Object.entries(viewBoxLogoMap).forEach(([vb, logoUrl]) => {
		if (!logoUrl) return;
		document.querySelectorAll(`svg[viewBox="${vb}"]`).forEach((svg) => {
			const img = document.createElement("img");
			img.src = logoUrl;
			img.alt = "Logo";
			img.style.display = "inline-block";
			img.style.width = "100%";
			img.style.height = "100%";
			try {
				svg.parentNode.replaceChild(img, svg);
			} catch (e) {
				// ignore
			}
		});
	});
}
