frappe.ui.form.on("White Label Settings", {
	refresh(frm) {
		if (!frappe.user.has_role("System Manager")) return;

		// Show concise production asset warnings (non-blocking).
		const imgFields = [
			"global_logo",
			"square_icon",
			"dark_logo",
			"login_logo",
			"navbar_logo",
			"global_favicon",
			"pwa_icon",
			"splash_image",
			"login_background",
			"email_logo",
			"print_logo",
		];
		const svgWarn = imgFields.filter((f) => {
			const v = String(frm.doc[f] || "").trim().toLowerCase();
			return v.startsWith("/files/") && (v.endsWith(".svg") || v.endsWith(".svgz"));
		});
		const privWarn = imgFields.filter((f) => String(frm.doc[f] || "").trim().toLowerCase().startsWith("/private/"));
		if (privWarn.length) {
			frm.dashboard.set_headline_alert(
				`Private image files detected (${privWarn.join(", ")}). Guests and login screens cannot load /private/ files.`,
				"red"
			);
		} else if (svgWarn.length) {
			frm.dashboard.set_headline_alert(
				`SVG under /files/ detected (${svgWarn.join(", ")}). Prefer PNG or WebP for reliable Nginx rendering.`,
				"orange"
			);
		}

		frm.add_custom_button(__("Diagnostics"), () => {
			frappe.call({
				method: "white_label.api.apps.diagnose",
				callback(r) {
					const d = r.message || {};
					const appsHtml = (d.apps || [])
						.map(
							(a) =>
								`<tr><td>${frappe.utils.escape_html(a.app_name)}</td><td>${a.is_active ? "Yes" : "No"}</td><td>${a.is_spa ? "Yes" : "No"}</td><td>${frappe.utils.escape_html(a.route_prefix || "-")}</td></tr>`
						)
						.join("");
					frappe.msgprint({
						title: __("White Label Diagnostics"),
						indicator: d.enabled ? "green" : "gray",
						message:
							`<p><b>Version:</b> ${frappe.utils.escape_html(d.version || "-")}<br>` +
							`<b>Enabled:</b> ${d.enabled ? "Yes" : "No"}<br>` +
							`<b>Brand / Product:</b> ${frappe.utils.escape_html(d.product_name || d.brand_name || "-")}<br>` +
							`<b>OTP Issuer:</b> ${frappe.utils.escape_html(d.otp_issuer_name || "-")}<br>` +
							`<b>SVG Warnings:</b> ${frappe.utils.escape_html((d.svg_warnings || []).join(", ") || "None")}<br>` +
							`<b>Private File Warnings:</b> ${frappe.utils.escape_html((d.private_file_warnings || []).join(", ") || "None")}</p>` +
							`<table class="table table-bordered table-sm"><thead><tr><th>App</th><th>Active</th><th>SPA</th><th>Prefix</th></tr></thead><tbody>${appsHtml}</tbody></table>`,
					});
				},
			});
		}, __("Tools"));

		frm.add_custom_button(__("Sync Installed Apps"), () => {
			frappe.call({
				method: "white_label.api.apps.sync_installed_apps",
				callback(r) {
					const d = r.message || {};
					frappe.show_alert({
						message: __("Synced apps: {0} created, {1} updated", [(d.created || []).length, (d.updated || []).length]),
						indicator: "green",
					});
				},
			});
		}, __("Tools"));

		frm.add_custom_button(__("Refresh Image Cache"), () => {
			frappe.call({
				method: "white_label.api.branding.refresh_asset_derivatives",
				callback() {
					frappe.show_alert({ message: __("Asset derivatives refreshed."), indicator: "green" });
				},
			});
		}, __("Tools"));

		frm.add_custom_button(__("Clear Branding Cache"), () => {
			frappe.call({
				method: "white_label.api.branding.clear",
				callback() {
					frappe.show_alert({ message: __("Branding cache cleared. Reload to see changes."), indicator: "green" });
				},
			});
		}, __("Tools"));

		frm.add_custom_button(__("Export Branding Profile"), () => {
			frappe.call({
				method: "white_label.api.profiles.export_branding_profile",
				args: { profile_id: (frm.doc.brand_name || "site-brand").toLowerCase().replace(/[^a-z0-9-]+/g, "-") },
				callback(r) {
					const d = r.message || {};
					if (!d.base64_zip) return;
					const bin = atob(d.base64_zip);
					const bytes = new Uint8Array(bin.length);
					for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
					const blob = new Blob([bytes], { type: "application/zip" });
					const url = URL.createObjectURL(blob);
					const a = document.createElement("a");
					a.href = url;
					a.download = d.filename || "branding-profile.zip";
					a.click();
					URL.revokeObjectURL(url);
				},
			});
		}, __("Tools"));
	},
});
