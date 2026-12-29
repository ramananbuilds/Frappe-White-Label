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
					const esc = frappe.utils.escape_html;
					const appsHtml = (d.apps || [])
						.map(
							(a) =>
								`<tr><td>${esc(a.app_name)}</td><td>${esc(a.detected_version || "-")}</td>` +
								`<td>${esc(a.adapter_name || "-")} (${esc(a.support_level || "-")})</td>` +
								`<td>${a.is_active ? "Yes" : "No"}</td>` +
								`<td>${esc(a.effective_brand_name || "-")}</td>` +
								`<td>${esc((a.explicit_overrides || []).join(", ") || "-")}</td>` +
								`<td>${esc((a.missing_assets || []).join(", ") || "-")}</td></tr>`
						)
						.join("");
					frappe.msgprint({
						title: __("White Label Diagnostics"),
						indicator: d.enabled ? "green" : "gray",
						wide: true,
						message:
							`<p><b>Version:</b> ${esc(d.version || "-")}<br>` +
							`<b>Enabled:</b> ${d.enabled ? "Yes" : "No"}<br>` +
							`<b>Brand / Product:</b> ${esc(d.product_name || d.brand_name || "-")}<br>` +
							`<b>OTP Issuer:</b> ${esc(d.otp_issuer_name || "-")}<br>` +
							`<b>Pending Profile Apps:</b> ${esc((d.pending_profile_apps || []).join(", ") || "None")}<br>` +
							`<b>Uninstalled Preserved Configs:</b> ${esc((d.uninstalled_preserved_configs || []).join(", ") || "None")}<br>` +
							`<b>SVG Warnings:</b> ${esc((d.svg_warnings || []).join(", ") || "None")}<br>` +
							`<b>Private File Warnings:</b> ${esc((d.private_file_warnings || []).join(", ") || "None")}</p>` +
							`<table class="table table-bordered table-sm"><thead><tr><th>App</th><th>Version</th><th>Adapter</th><th>Active</th><th>Effective Title</th><th>Overrides</th><th>Missing Assets</th></tr></thead><tbody>${appsHtml}</tbody></table>`,
					});
				},
			});
		}, __("Tools"));

		frm.add_custom_button(__("Sync Installed Apps"), () => {
			frappe.call({
				method: "white_label.api.apps.sync_installed_apps",
				callback(r) {
					const d = r.message || {};
					const errCount = (d.errors || []).length;
					frappe.show_alert({
						message: __("Synced apps: {0} created, {1} updated, {2} errors", [(d.created || []).length, (d.updated || []).length, errCount]),
						indicator: errCount ? "orange" : "green",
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
		}, __("Branding Profiles"));

		frm.add_custom_button(__("Import / Preview Profile"), () => {
			openImportProfileDialog(frm);
		}, __("Branding Profiles"));

		frm.add_custom_button(__("Rollback Last Applied Profile"), () => {
			frappe.confirm(
				__("Restore global branding, app configs, pending defaults, and unreferenced assets from the snapshot before the last profile apply?"),
				() => {
					frappe.call({
						method: "white_label.api.profiles.rollback_branding_profile",
						callback(r) {
							const d = r.message || {};
							if (!d.restored) {
								frappe.msgprint({ title: __("Rollback"), indicator: "orange", message: frappe.utils.escape_html(d.reason || __("Nothing to roll back.")) });
								return;
							}
							frappe.msgprint({
								title: __("Profile Rolled Back"),
								indicator: "green",
								message:
									`<p><b>Restored apps:</b> ${frappe.utils.escape_html((d.restored_apps || []).join(", ") || "None")}<br>` +
									`<b>Deleted newly created apps:</b> ${frappe.utils.escape_html((d.deleted_apps || []).join(", ") || "None")}<br>` +
									`<b>Removed unreferenced files:</b> ${frappe.utils.escape_html((d.removed_files || []).join(", ") || "None")}</p>`,
							});
							frm.reload_doc();
						},
					});
				}
			);
		}, __("Branding Profiles"));
	},
});

function openImportProfileDialog(frm) {
	let base64Zip = null;
	const esc = frappe.utils.escape_html;

	const d = new frappe.ui.Dialog({
		title: __("Import Branding Profile (.zip)"),
		size: "large",
		fields: [
			{
				fieldtype: "HTML",
				fieldname: "upload_html",
				options: `<div class="mb-3"><label class="control-label">${__("Select Branding Profile Archive (.zip)")}</label>` +
					`<input type="file" accept=".zip,application/zip" class="form-control wl-profile-file-input"></div>`,
			},
			{
				fieldtype: "Check",
				fieldname: "preserve_overrides",
				label: __("Preserve Explicit Admin Overrides & Disabled Settings"),
				default: 1,
			},
			{
				fieldtype: "HTML",
				fieldname: "result_html",
				options: `<div class="text-muted">${__("Choose a .zip profile, then Validate or Preview Changes before applying.")}</div>`,
			},
		],
		primary_action_label: __("Apply Profile"),
		primary_action(values) {
			if (!base64Zip) {
				frappe.msgprint(__("Please select a .zip branding profile first."));
				return;
			}
			frappe.call({
				method: "white_label.api.profiles.apply_branding_profile",
				args: {
					profile_payload: base64Zip,
					is_base64_zip: 1,
					preserve_overrides: values.preserve_overrides ? 1 : 0,
				},
				freeze: true,
				freeze_message: __("Applying branding profile..."),
				callback(r) {
					const res = r.message || {};
					if (!res.applied) {
						d.fields_dict.result_html.$wrapper.html(
							`<div class="alert alert-danger"><b>${__("Apply failed:")}</b><br>${(res.errors || []).map(esc).join("<br>")}</div>`
						);
						return;
					}
					frappe.show_alert({
						message: res.no_op ? __("Profile matched current configuration (no-op; rollback preserved).") : __("Branding profile applied successfully."),
						indicator: "green",
					});
					d.hide();
					frm.reload_doc();
				},
			});
		},
	});

	d.add_custom_action(__("Validate"), () => {
		if (!base64Zip) return frappe.msgprint(__("Please select a .zip branding profile first."));
		frappe.call({
			method: "white_label.api.profiles.validate_branding_profile",
			args: { profile_payload: base64Zip, is_base64_zip: 1 },
			callback(r) {
				const res = r.message || {};
				const st = res.stats || {};
				if (res.valid) {
					d.fields_dict.result_html.$wrapper.html(
						`<div class="alert alert-success"><b>${__("Profile valid")}</b> (schema ${esc(st.schema_version || "-")}, ` +
						`${esc(st.global_field_count || 0)} global fields, ${esc(st.application_count || 0)} apps, ${esc(st.asset_count || 0)} assets)</div>`
					);
				} else {
					d.fields_dict.result_html.$wrapper.html(
						`<div class="alert alert-danger"><b>${__("Validation errors:")}</b><br>${(res.errors || []).map(esc).join("<br>")}</div>`
					);
				}
			},
		});
	});

	d.add_custom_action(__("Preview Changes"), () => {
		if (!base64Zip) return frappe.msgprint(__("Please select a .zip branding profile first."));
		const preserve = d.get_value("preserve_overrides") ? 1 : 0;
		frappe.call({
			method: "white_label.api.profiles.preview_branding_profile",
			args: { profile_payload: base64Zip, is_base64_zip: 1, preserve_overrides: preserve },
			callback(r) {
				const res = r.message || {};
				if (!res.valid) {
					d.fields_dict.result_html.$wrapper.html(
						`<div class="alert alert-danger">${(res.errors || []).map(esc).join("<br>")}</div>`
					);
					return;
				}
				const rows = [];
				for (const [k, diff] of Object.entries(res.global_changes || {})) {
					rows.push(`<tr><td>Global</td><td>${esc(k)}</td><td>${esc(String(diff.from ?? ""))}</td><td>${esc(String(diff.to ?? ""))}</td><td><span class="text-primary">Update</span></td></tr>`);
				}
				for (const k of res.preserved_global_overrides || []) {
					rows.push(`<tr><td>Global</td><td>${esc(k)}</td><td colspan="2" class="text-muted">Existing override kept</td><td>Preserve</td></tr>`);
				}
				for (const [app, cmap] of Object.entries(res.app_changes || {})) {
					for (const [k, diff] of Object.entries(cmap)) {
						rows.push(`<tr><td>${esc(app)}</td><td>${esc(k)}</td><td>${esc(String(diff.from ?? ""))}</td><td>${esc(String(diff.to ?? ""))}</td><td><span class="text-primary">Update</span></td></tr>`);
					}
				}
				for (const [app, fields] of Object.entries(res.preserved_app_overrides || {})) {
					for (const k of fields) {
						rows.push(`<tr><td>${esc(app)}</td><td>${esc(k)}</td><td colspan="2" class="text-muted">Existing override kept</td><td>Preserve</td></tr>`);
					}
				}
				for (const app of res.skipped_uninstalled_apps || []) {
					rows.push(`<tr><td>${esc(app)}</td><td>*</td><td colspan="2" class="text-muted">Not installed yet</td><td>Save Pending Default</td></tr>`);
				}
				const missingHtml = (res.missing_assets || []).length
					? `<div class="alert alert-warning mt-2"><b>${__("Missing assets:")}</b> ${(res.missing_assets || []).map((m) => esc(m.field || "")).join(", ")}</div>`
					: "";
				d.fields_dict.result_html.$wrapper.html(
					`<p><b>${esc(res.profile_name || res.profile_id || "Profile")}</b> (schema ${esc(res.schema_version || "-")})</p>` +
					`<table class="table table-bordered table-sm"><thead><tr><th>Scope</th><th>Field</th><th>Current</th><th>Incoming</th><th>Action</th></tr></thead><tbody>${rows.join("") || '<tr><td colspan="5" class="text-muted">No changes (no-op).</td></tr>'}</tbody></table>` +
					missingHtml
				);
			},
		});
	});

	d.show();
	d.$wrapper.find(".wl-profile-file-input").on("change", function () {
		const file = this.files && this.files[0];
		if (!file) {
			base64Zip = null;
			return;
		}
		const reader = new FileReader();
		reader.onload = () => {
			const result = String(reader.result || "");
			base64Zip = result.includes(",") ? result.split(",", 2)[1] : result;
			d.fields_dict.result_html.$wrapper.html(
				`<div class="text-success">${esc(__("Loaded file:"))} <b>${esc(file.name)}</b> (${Math.round(file.size / 1024)} KB)</div>`
			);
		};
		reader.readAsDataURL(file);
	});
}
