# Agency Core Dependency Audit — Retired

- **Reference repository** (retained for recovery): `https://github.com/ramananbuilds/agency_core` @ `fe2388b0c75f2498d6f5d80bada52d00a93a9f74`
- **Production status**: **RETIRED & UNINSTALLED** on 2026-12-28 (normal `uninstall-app agency_core --no-backup --yes`, no `--force`).
- **Default image build**: `INCLUDE_AGENCY_CORE=false` (`bizsmith-image@2817f90`).

## Pre-retirement audit

- 0 owned DocTypes, 0 Custom Fields, 0 Property Setters, 0 Scheduled Jobs, 0 uninstall hooks, 0 dependent apps (`REQUIRED_APPS_MAP`: `hrms→frappe/erpnext`, `helpdesk→frappe/telephony`).
- `print_fix.py` superseded by `white_label.print_overrides.get_html_and_style`.
- `spa_title.py` superseded by `white_label.middleware._rewrite_spa_head_metadata`.
- `patches/declutter.py` inactive on prod (contained a loop `get_doc()` bug).

## Post-retirement verification

- Installed apps: `['frappe', 'erpnext', 'hrms', 'crm', 'telephony', 'helpdesk', 'white_label']`.
- Row counts identical before vs after: `User: 3`, `Company: 1`, `Customer: 0`, `Employee: 0`, `Sales Invoice: 0`, `CRM Lead: 0`, `HD Ticket: 1`, `App Branding Config: 8`, `Scheduled Job Type: 121`, `File: 13`.
- `AGENCY_IN_SYS_MODULES: []`, `AGENCY_IN_HOOKS: {}`, `AGENCY_JOBS: []`, `AGENCY_MODULE_DEF: None`, `AGENCY_ERROR_LOGS: 0`.
- `PRINTVIEW_OK: True`, `PDF_OK: True`, `SCHEDULER_ENABLED: True`, `WL_ERROR_LOGS: 21` (zero new).

## Recovery / Rollback

- GitHub repo `ramananbuilds/agency_core` remains intact.
- Verified pre-retirement backup (`20261227T233904Z-pre-agency-retirement/`) with `HAS_ENC_KEY: True` preserved on VM.
- Rollback Docker tag `bizsmith-rollback:pre-agency-retirement` (`sha256:ace0c12e...`, includes `agency_core`) preserved on VM.
