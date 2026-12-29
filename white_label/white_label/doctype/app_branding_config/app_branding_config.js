frappe.ui.form.on("App Branding Config", {
	refresh(frm) {
		if (!frappe.user.has_role("System Manager")) return;
		const warns = [];
		for (const field of [
			"custom_logo",
			"custom_dark_logo",
			"custom_square_icon",
			"custom_compact_symbol",
			"custom_dark_compact_symbol",
			"custom_favicon",
			"custom_pwa_icon",
		]) {
			const v = String(frm.doc[field] || "").trim().toLowerCase();
			if (v.startsWith("/private/")) {
				warns.push(`${field} uses /private/`);
			} else if (v.startsWith("/files/") && (v.endsWith(".svg") || v.endsWith(".svgz"))) {
				warns.push(`${field} uses SVG under /files/ (prefer PNG/WebP)`);
			}
		}
		if (warns.length) {
			frm.dashboard.set_headline_alert(warns.join("; "), "orange");
		}
		if (frm.doc.is_spa) {
			frm.set_intro(__("Recommended icon size: 192×192 or 512×512 square PNG with transparent padding."), "blue");
		}
	},
});
