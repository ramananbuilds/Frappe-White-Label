# Staging Cleanup Plan — Legacy Persisted Site Settings

A source-code update alone does **not** clear legacy values already saved inside `White Label Settings` or `App Branding Config` on an existing site database. Review and apply this cleanup on **staging first** after taking a full backup (`bench --site <site> backup --with-files`).

## 1. `White Label Settings`

| Field | Before (Legacy) | After (Clean) | Reason |
| --- | --- | --- | --- |
| `extra_app_include_js` | `/assets/white_label/js/fix-spa-logos.js` | *(blank)* | Retired in favor of built bundles; shim prevents errors until cleared. |
| `custom_css` | Broad rules hiding `img.app-logo`, `img[src*='/frappe/images/']`, `img[src*='/erpnext/images/']`, or `svg[viewBox="0 0 118 118"]` / `svg[viewBox="0 0 300 300"]` | Remove only those broad logo-hiding rules; preserve unrelated customer theme rules. | Broad hiding produced blank login space and hid legitimate illustrations/icons. |
| `support_url` | Empty, or any upstream `frappe.io` / `support.frappe.io` / `frappecloud.com` URL | Blank (omits menu item) **or** approved non-upstream BizSmith support URL | Ensures menu shows either zero support entries or exactly one `BizSmith Support` entry. |
| `global_text_replacements` | Rows replacing `frappe.io` -> `""` or `erpnext.com` -> `""` | Remove blank domain-stripping rows; keep exact brand replacements (e.g., `Frappe Framework` -> `BizSmith`, `ERPNext` -> `BizSmith`). | Prevents broken URLs and empty holes in sentences. |

## 2. `App Branding Config`

| Row | Field | Before (Legacy) | After (Clean) |
| --- | --- | --- | --- |
| `crm` | `spa_hide_about_selectors` | `.dialog[role='dialog'] .font-semibold:has-text('Frappe CRM')` | `[data-modal='about']` |
| `crm` | `spa_logo_replace_selectors` | Overly broad `img[alt*='CRM' i]` or `.sidebar img[alt*='logo' i]` | `img[src*='/crm/images/logo.svg']` / `img[src*='/crm/images/logo.png']` |
| `helpdesk` | `spa_logo_replace_selectors` | Overly broad `img[alt*='Helpdesk' i]` | `img[src*='/helpdesk/desk/favicon.svg']` |
| `crm`, `helpdesk`, `drive`, etc. | `spa_hide_extra_selectors` | Bare `a[href*='frappe.io']` | `a[href*='github.com/frappe']` (optional marketing only; never blanket-hide legal/customer links) |

## 3. Verification & Rollback

1. Export current `White Label Settings` and all `App Branding Config` docs to JSON before editing (keep backup outside Git — never commit site data).
2. Apply changes via Desk UI or a reviewed bench console script.
3. Run `bench --site <site> clear-cache` (also calls `white_label.boot.clear_cache()`).
4. Verify `/login`, `/desk`, `/crm`, `/helpdesk`, and the avatar dropdown.
5. **Rollback**: Re-import the exported JSON snapshot into `White Label Settings` and `App Branding Config`, then run `bench --site <site> clear-cache`.
