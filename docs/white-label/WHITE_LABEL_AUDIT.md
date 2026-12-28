# White-Label Branding Coverage Matrix

- **Production digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:4d0fc46853d93517a19331425311aba19eb06839cc3df8f89374dd59c53fa992` (`agency_core=omitted`)
- **CI suite**: [run 52195070220](https://github.com/ramananbuilds/Frappe-White-Label/actions/runs/52195070220) (`lint` + 43/43 full Frappe bench tests GREEN)

| Surface / Requirement | Environment | Status | Evidence / Notes |
| --- | --- | --- | --- |
| Login / Forgot / Update Password / Email Link | Prod + staging | **PASSED** | Cached logo, zero upstream leaks |
| Error `404` & Permission denied (`403`) | Staging (non-admin) | **PASSED** | Zero upstream branding |
| Desktop 5 icons & top-left navbar logo | Prod + staging (non-admin) | **PASSED** | `/files/wl-cache/*-128.png` + `Navbar Settings.app_logo` |
| Desktop avatar menu & About suppression | Prod + staging (non-admin) | **PASSED** | `["My Settings", "Toggle Theme", "Logout"]`; `0` dialogs |
| Dark mode & Mobile (`390×844`) | Prod + staging | **PASSED** | `data-theme="dark"` verified |
| ERP & HR workspace dock logos + HR onboarding | Prod + staging | **PASSED** | Onboarding count `0`, `0` `docs.frappe.io` links |
| CRM sidebar & Help submenu removal | Prod + staging | **PASSED** | Dropdown `["Apps", "Settings"]`; empty `Help` parent removed |
| Helpdesk sidebar, Help submenu, `"Fieldname changed"` | Prod + staging (Agent) | **PASSED** | Dropdown `["Apps", "Customer portal", "Shortcuts", "Settings"]`; notice dismissed |
| Outgoing emails (MIME + `default_mail_footer` + plain text) | Staging (7/7 real DB emails) + prod check | **PASSED** | `disable_standard_email_footer=1` + MIME decoder; `leaks=[]`, `bad_hrefs=[]` |
| Print preview & PDF (`agency_core`-free) | Prod + staging | **PASSED** | `PRINTVIEW_OK: True`, `PDF_OK: True` (13,725 B) |
| PWA `/manifest.json` (`192x192`, `512x512`, URL encoding) | Prod + staging | **PASSED** | HTTP `200`, `application/manifest+json`, zero spaces, both PNGs HTTP `200` |
| Realtime Socket.IO WebSocket event delivery | Prod | **PASSED** | `transport: "websocket"`, `wl_verify_ping` delivered, 28/28 HTTP `200` |
| Per-app metadata fault isolation | CI + unit tests | **PASSED** | Malformed/null/list/int/dict metadata covered |
| Generic multi-tenant defaults | Codebase + CI | **PASSED** | Zero hardcoded `"BizSmith"` in reusable runtime code |
| `agency_core` retirement | Prod + staging rehearsal | **PASSED** | Normal uninstall (no `--force`), identical row counts, `INCLUDE_AGENCY_CORE=false` default |
| Coolify UI compose persistence | External control plane | **BLOCKED (access)** | VM-side `common_site_config.json` & `/data/coolify/proxy/dynamic/bizsmith-socketio.yml` persisted; external Coolify API/UI credentials required to mirror & test UI-triggered redeploy |
| Helpdesk customer portal (`/help/`) | Staging | **NOT TESTED (unconfigured)** | Returned `404`; intentionally NOT enabled |
| ERP Bank Balance chart | Prod | **BLOCKED (business config)** | HTTP `417` (`default_bank_account=None`); intentionally untouched |
| Public repo screenshot hygiene | Public repo | **PASSED** | `prod-v3-04-erp-workspace.png` removed; latest prod shots kept in private local scratch |
