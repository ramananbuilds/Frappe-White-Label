# Agency Core Dependency Inventory & Transition Plan

Inspected reference commit: `ramananbuilds/agency_core@fe2388b`.

## 1. Current Responsibilities of `agency_core`

| Module | Hook | Purpose | Replaced By |
| --- | --- | --- | --- |
| `agency_core/print_fix.py` | `before_request` | Re-added monkeypatched `frappe.www.printview.get_html_and_style` to `frappe.whitelisted` and bypassed `white_label.print_overrides.install_once()` (`frappe.local.__setattr__` bug) | `white_label.print_overrides.get_html_and_style` via `override_whitelisted_methods` (sanctioned `@frappe.whitelist()`, no registry mutation, no `frappe.local.__setattr__`). `_install_printview_patch()` retained as a safe no-op for coexistence. |
| `agency_core/spa_title.py` | `after_request` | Rewrote `<title>` on `/crm` and `/helpdesk` HTML responses before first paint | `white_label/middleware.py` (`_rewrite_spa_head_metadata()`), rewriting `<title>`, `apple-mobile-web-app-title`, and favicons once per response with HTML escaping. |
| `agency_core/patches/declutter.py` | `after_install`, `patches.txt [post_model_sync]` | Hides `Assets`, `Buying`, `Stock`, `Manufacturing`, `Quality`, `Quality Management` workspaces, blocks those modules on `Administrator`, and hides 10 Setup `Sidebar Item` rows | **Intentionally kept separate from branding.** Preserve each customer's own workspace/module visibility choices rather than enforcing one client's declutter globally. |

*(Note: `bizsmith-image/Dockerfile` previously stated `agency_core` held app-tile branding; that comment was stale — app-tile branding lives in `white_label`.)*

## 2. Coexistence Guarantees

- Default image build keeps `INCLUDE_AGENCY_CORE=true` so no existing site loses `agency_core`.
- When BOTH `white_label` and `agency_core` are installed:
  - `agency_core.print_fix.fix_print_whitelist()` calls `white_label.print_overrides._install_pdf_patch()` (idempotent) and `_install_printview_patch()` (safe no-op); `pv.get_html_and_style` remains in `frappe.whitelisted`.
  - Per-request flag `frappe.local._wl_printview_applied` prevents double text replacement.
  - `agency_core.spa_title.fix_spa_title()` sees the already-branded `<title>` (`new_body == body`) and performs no write.

## 3. Clean Staging Build Without `agency_core`

```powershell
# Opt-in build without agency_core (local only, does not alter production default):
powershell -ExecutionPolicy Bypass -File bizsmith-image/scripts/build-local.ps1 `
  -Tag bizsmith:no-agency-core-test `
  -IncludeAgencyCore:$false
```

## 4. Site-by-Site Transition Checklist (When Ready)

1. **Inventory**: On each bench/site, record `bench --site <site> list-apps` and export current `Workspace.is_hidden`, `User.block_modules`, and `Sidebar Item.hidden` values.
2. **Backup**: Run `bench --site <site> backup --with-files` and verify restore on an isolated staging container.
3. **Dry Run**: Test migrating a restored copy of the site on the `INCLUDE_AGENCY_CORE=true` image containing the updated `white_label` first. Verify print preview, PDF generation, SPA titles, and workspace visibility.
4. **Separate Declutter Policy**: For any client that still wants hidden ERPNext modules, apply those via Role Profiles / User `block_modules` / Workspace permissions rather than a global migration patch.
5. **Opt-Out Migration (only after explicit approval)**: Only on sites confirmed to have zero custom dependencies on `agency_core`, run `bench --site <site> uninstall-app agency_core --no-backup` *only after verified backup* and move to an `INCLUDE_AGENCY_CORE=false` image.
6. **Rollback**: Restore the pre-migration database/files backup and redeploy the previous image tag (with `INCLUDE_AGENCY_CORE=true`).
