# Agency Core Dependency Audit & Removal Runbook

- **Reference commit**: `ramananbuilds/agency_core@fe2388b0c75f2498d6f5d80bada52d00a93a9f74`
- **Production status**: **Still installed** (`INCLUDE_AGENCY_CORE=true`) pending explicit user approval.
- **Isolated staging status**: **VERIFIED REMOVABLE** on `ghcr.io/ramananbuilds/bizsmith:v16-no-agency` (`sha256:2b55dab5c4113d76c6de741dde32807cbf2f4d00f54f430552cf009300a88391`, [run 52180846972](https://github.com/ramananbuilds/bizsmith-image/actions/runs/52180846972)).

## Live database & hook audit

- **Owned DocTypes**: `[]` (0)
- **Custom Fields (`module='Agency Core'`)**: `[]` (0)
- **Property Setters (`module='Agency Core'`)**: `[]` (0)
- **Scheduled Job Types (`%agency_core%`)**: `[]` (0)
- **Active hooks in `agency_core/hooks.py`**:
  1. `before_request: agency_core.print_fix.fix_print_whitelist` — **Superseded** by `white_label.print_overrides.get_html_and_style` via `override_whitelisted_methods` (no whitelist registry mutation).
  2. `after_request: agency_core.spa_title.fix_spa_title` — **Superseded** by `white_label.middleware._rewrite_spa_head_metadata`.
  3. `after_install` / `patches.txt`: `agency_core.patches.declutter.execute` — **Inactive on prod** (all workspaces visible; `block_modules()` also contains a bug calling `frappe.get_doc()` repeatedly inside its loop so `append()` mutates a discarded copy).

## Isolated staging removal test results (`20261228_035052` backup)

- Image confirmed `agency_core=omitted` in `BUILD_VERSIONS.txt` and `apps/agency_core` absent.
- Restored fresh production backup into isolated `staging.local`.
- **Important finding**: Running `uninstall-app agency_core` *after* switching to the `INCLUDE_AGENCY_CORE=false` image requires `--force` (without `--force`, Frappe warns the app is absent from the bench and subsequent `migrate` raises `ModuleNotFoundError: No module named 'agency_core'`).
- With `--force --yes`, `uninstall-app` removed Module Def `'Agency Core'` cleanly and `migrate` succeeded with **zero errors**.
- **Row counts identical before vs after**: `User: 3`, `Company: 1`, `Customer: 0`, `Employee: 0`, `Sales Invoice: 0`, `CRM Lead: 0`, `HD Ticket: 1`, `App Branding Config: 8`, `Scheduled Job Type: 121`.
- **Installed apps after**: `['frappe', 'erpnext', 'hrms', 'crm', 'telephony', 'helpdesk', 'white_label']`.
- **Brand preserved**: `Bizsmith`.
- **Printview (no `agency_core.print_fix`)**: `PRINTVIEW_OK: True` (13,180 bytes), `/printview` HTTP `200` with zero leaks.
- **PDF generation**: `PDF_OK: True` (15,213 bytes); `Frappe ERPNext` → `Bizsmith ERP`.
- **Error Logs**: `WL_ERROR_LOGS: 21` (zero new), `AGENCY_ERROR_LOGS: 0`.
- **Note**: `App Branding Config` retains the inactive row `agency_core` (`is_active=0`), which is harmless and can be deleted after uninstall.

## Approved production removal runbook (DO NOT RUN without explicit approval)

### Recommended order (Option A — cleanest)
1. Take a fresh backup with files:
   `bench --site <site> backup --with-files`
2. Record current image digest (`ghcr.io/ramananbuilds/bizsmith@sha256:ace0c12e...`) and tag as rollback.
3. **While still on the image containing `agency_core`**, run:
   `bench --site <site> uninstall-app agency_core --yes`
4. Build/publish `:v16` with `INCLUDE_AGENCY_CORE=false` via workflow dispatch (or update Coolify to the verified digest `sha256:2b55dab5...`).
5. Recreate app containers, run `bench --site <site> migrate` and `clear-cache`.
6. Verify login, Desk, ERP, HR, CRM, Helpdesk, print preview, PDF, `/manifest.json`, and Socket.IO.

### Rollback procedure
1. Restore the pre-removal DB backup (which still lists `agency_core` in installed apps).
2. Switch containers back to the saved rollback image (`INCLUDE_AGENCY_CORE=true`).
3. Run `bench --site <site> clear-cache` and verify container health.
