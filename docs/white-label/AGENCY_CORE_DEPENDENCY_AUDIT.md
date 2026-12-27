# Agency Core Dependency Audit (Live Production)

- **Reference commit**: `ramananbuilds/agency_core@fe2388b0c75f2498d6f5d80bada52d00a93a9f74`
- **Production site inspected**: `bizsmith.studiolite.in`

## Live Database & Hook Evidence
- **DocTypes owned by `Agency Core`**: `[]` (none)
- **Scheduled jobs / `doc_events` / `extend_bootinfo` / `override_whitelisted_methods`**: none
- **Active hooks**:
  - `before_request`: `agency_core.print_fix.fix_print_whitelist`
  - `after_request`: `agency_core.spa_title.fix_spa_title`
  - `after_install`: `agency_core.patches.declutter.execute`
- **Live declutter state on `bizsmith.studiolite.in`**:
  - `Workspace.is_hidden` (`Assets`, `Buying`, `Stock`, `Manufacturing`, `Quality`): all **`0`** (not hidden)
  - `Administrator.block_modules`: **`[]`** (none blocked)
  - `Sidebar Item` hidden under `Setup`: **`[]`** (none hidden)

## Feature Parity Assessment
| `agency_core` Feature | Status | Replacement |
| --- | --- | --- |
| `print_fix.py` | **Superseded** | `white_label.print_overrides.get_html_and_style` via `override_whitelisted_methods` (sanctioned `@frappe.whitelist()`, no registry mutation). `_install_printview_patch()` retained as a safe no-op for coexistence. |
| `spa_title.py` | **Superseded** | `white_label/middleware.py` (`_rewrite_spa_head_metadata()`). |
| `patches/declutter.py` | **Unused on prod** | Keep workspace visibility separate from branding via Role Profiles / User `block_modules` if ever desired. |

## Recommendation
`agency_core` is **100% redundant** for `bizsmith.studiolite.in` and owns zero data/DocTypes. It remains **installed** with `INCLUDE_AGENCY_CORE=true` in this deployment as instructed. To retire it safely in a future approved maintenance window:
1. Build an opt-out image (`INCLUDE_AGENCY_CORE=false`) via `bizsmith-image/scripts/build-local.ps1` or CI dispatch.
2. Test on a restored copy of the production backup.
3. Only after explicit approval, run `bench --site bizsmith.studiolite.in uninstall-app agency_core` and switch the Coolify image tag.
