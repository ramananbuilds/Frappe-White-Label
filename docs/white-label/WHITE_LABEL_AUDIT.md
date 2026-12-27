# White-Label Branding Audit — `https://bizsmith.studiolite.in`

Status legend: **PASSED**, **FAILED**, **BLOCKED**, **NOT TESTED**.

| Surface / Route | Method | Result | Evidence |
| --- | --- | --- | --- |
| Login (`/login`) | Live Playwright Chrome (guest) | **PASSED** | `prod-v2-01-login.png` — `/files/App icon.png` (`768×768`, visible), zero `frappe-framework-logo`, zero `erpnext-logo` |
| Desk splash screen | Live `update_website_context` + template render | **PASSED** | `<img src="/files/App icon.png">` (no ERPNext logo) |
| Desktop launcher (`/desk`) — 5 app icons | Live Playwright Chrome (auth) | **PASSED** | `prod-v2-02-desktop.png`, `prod-v2-03-avatar-menu.png` — ERP (`App icon66d0c9.png`), HR (`App icon7a4a11.png`), CRM (`App iconf286f0.png`), Helpdesk (`App iconb408c5.png`), Framework (`App icon.png`) |
| Desktop top-left navbar logo | Live Playwright Chrome (auth) + DB sync | **PASSED** | `Navbar Settings.app_logo = '/files/App icon.png'`; visible in `prod-v2-03-avatar-menu.png` |
| Desktop avatar menu | Live Playwright Chrome (auth, clicked open) | **PASSED** | `prod-v2-03-avatar-menu.png` — `["My Settings", "Toggle Theme", "Logout"]`; zero `About`, zero `Frappe Support` |
| Original About dialog (`hide_about_dialog=1`) | Live Playwright Chrome (auth) | **PASSED** | `frappe.ui.toolbar.show_about()` and `frappe.ui.misc.about()` opened `0` dialogs |
| ERP workspace (`/desk/setup/home`) dock logo | Live Playwright Chrome (auth) | **PASSED** | `prod-v2-04-erp-workspace.png` — `/files/App icon66d0c9.png` |
| HR workspace (`/desk/hr-setup`) dock logo | Live Playwright Chrome (auth) | **PASSED** | `prod-v2-05-hr-workspace.png` — `/files/App icon7a4a11.png` |
| HR onboarding (`"Get to know Frappe HR"`, `docs.frappe.io`) | Live Playwright Chrome (auth) | **PASSED** | `hr_onboarding_visible_count=0`, `hr_has_get_to_know_frappe_hr=false`, `hr_visible_docs_frappe_links=0` |
| CRM sidebar (`/crm`) | Live Playwright Chrome (auth) | **PASSED** | `prod-v2-06-crm.png` — `/files/App iconf286f0.png` |
| Helpdesk sidebar (`/helpdesk`) | Live Playwright Chrome (auth) | **PASSED** | `prod-v2-07-helpdesk.png` — `/files/App iconb408c5.png` |
| CRM & Helpdesk app switchers | Live `frappe.apps.get_apps` + unit/fixture E2E | **PASSED** | Distinct icons returned for ERP, HR, CRM, Helpdesk; dropdown click untested interactively on live prod |
| Mobile layout (`/desk` at `390×844`) | Live Playwright Chrome (auth) | **PASSED** | `prod-v2-08-mobile-desk.png` — top-left logo + all 5 custom icons rendered cleanly |
| Socket.IO realtime (`/socket.io/`) | Live Playwright Chrome + curl | **PASSED** | 28/28 live responses returned HTTP `200`; `websocket` container `running (healthy)` |
| Print preview permissions | Live curl (Guest) + backend (Admin) | **PASSED** | Guest HTTP `403`; Admin renders HTML; `agency_core` coexistence verified |
| Legacy settings cleanup | Live DB + JSON backup | **PASSED** | `extra_app_include_js`, broad `custom_css`, square `login_background`, `:has-text()` cleared; rollback saved |
| PWA `/manifest.json` | Live curl | **FAILED (fix committed, awaiting rebuild)** | Currently HTTP `404` on live image `sha256:b7eb682d...`; root cause (`"manifest"` rewritten path in `_MANIFEST_PATHS`) fixed in `white_label/www/manifest.py` |
| ERP Bank Balance chart | Live Playwright Chrome (auth) | **BLOCKED (business config)** | HTTP `417` because `Company 'Studio Lite'` has `default_bank_account=None`; untouched |
| Non-admin employee live browser pass | Not executed (no test user created) | **NOT TESTED** | Avoided creating production users without approval |
| Forgot/reset/email-link/2FA/email/PDF interactive UI | Unit tested only | **NOT TESTED** | Covered by unit tests (`test_white_label_unit.py`); no real emails sent |

## Performance & Minor Observations
- **Icon file sizes**: Uploaded icons (`App icon*.png`) are `730×730`–`768×768` (~360–400 KB each). Optimizing them to `128×128` PNG/WebP (~10 KB) will eliminate brief progressive painting on cold Desktop load (`prod-v2-02-desktop.png` vs fully painted `prod-v2-03-avatar-menu.png`).
- **Helpdesk bottom-left notice**: `prod-v2-07-helpdesk.png` shows an upstream `"Fieldname changed"` notice inside Helpdesk (unrelated to branding).
- **CRM tab title**: Shows `"Home"` (generic router page title, no upstream branding).
