# White-Label Branding Audit

- **Production target**: `https://bizsmith.studiolite.in`
- **Production commit / digest**: `white_label@bbc7846fe2cffd1da64610803be902308d49338e` / `sha256:ace0c12ee70c3a993ca97531e8aef67736a646b1bff5da7d52a8687734d3de6b`
- **Staging target**: Isolated Docker stack on `:v16-no-agency` (`sha256:2b55dab5c4113d76c6de741dde32807cbf2f4d00f54f430552cf009300a88391`, `agency_core` uninstalled)

| Surface / Check | Environment | Status | Evidence / Notes |
| --- | --- | --- | --- |
| Login logo (`/login`) | Live prod + staging | **PASSED** | `/files/wl-cache/a2f504410f78-128.png` (`128x128`) |
| Forgot password (`/login#forgot`) | Isolated staging | **PASSED** | Custom logo, zero upstream text/img leaks |
| Set/Update password (`/update-password`) | Isolated staging | **PASSED** | Custom logo, zero upstream text/img leaks |
| Login with Email Link screen | Isolated staging | **PASSED** | Custom logo, zero upstream text/img leaks |
| Error `404` page | Isolated staging | **PASSED** | Generic `"Page not found"`, zero upstream branding |
| Permission denied (`403`) dialog | Isolated staging (non-admin) | **PASSED** | `"Not permitted"` dialog, zero upstream branding |
| Desktop 5 app icons (`/desk`) | Live prod + staging (non-admin) | **PASSED** | All served from `/files/wl-cache/*-128.png`; instant paint |
| Desktop navbar top-left logo | Live prod + staging | **PASSED** | `/files/App icon.png` (`Navbar Settings.app_logo`) |
| Desktop avatar menu | Live prod + staging (non-admin) | **PASSED** | `["My Settings", "Toggle Theme", "Logout"]` (no `About` / `Frappe Support`) |
| About dialog suppression | Live prod | **PASSED** | `show_about()` and `misc.about()` open `0` dialogs |
| Dark mode (`/desk`) | Live prod | **PASSED** | `data-theme="dark"` verified in `prod-v3-09-dark-desk.png` |
| Mobile layout (`/desk`, 390×844) | Live prod + staging | **PASSED** | `prod-v3-08-mobile-desk.png` |
| ERP workspace dock logo (`/desk/setup/home`) | Live prod + staging | **PASSED** | `/files/wl-cache/95bd48dec804-128.png` |
| HR workspace dock logo & onboarding (`/desk/hr-setup`) | Live prod + staging | **PASSED** | `/files/wl-cache/3d64404bddd4-128.png`; onboarding count `0`, 0 `docs.frappe.io` links |
| CRM sidebar & top dropdown (`/crm`) | Live prod + staging (non-admin) | **PASSED** | `/files/wl-cache/1e56243060c8-128.png`; dropdown `["Apps", "Settings", "Help"]` |
| Helpdesk sidebar & top dropdown (`/helpdesk`) | Live prod + staging (Agent) | **PASSED** | `/files/wl-cache/348b32b7b209-128.png`; dropdown `["Apps", "Customer portal", "Shortcuts", "Settings", "Help"]` |
| Helpdesk `"Fieldname changed"` notice | Live prod + staging | **PASSED** | Confirmed `scripts=[]`, dismissed via `helpdesk.api.banners.dismiss_banner("ticket_source")` |
| Print preview (`/printview`) | Isolated staging (`no agency_core`) | **PASSED** | HTTP `200`, `PRINTVIEW_OK: True`, zero upstream text |
| PDF generation (`get_pdf`) | Isolated staging (`no agency_core`) | **PASSED** | Valid `%PDF-` (15,213 bytes); `Frappe ERPNext` → `Bizsmith ERP` |
| PWA manifest (`/manifest.json`) | Live prod + staging | **PASSED** | HTTP `200`, `application/manifest+json`, `name: "Bizsmith"`, no upstream text |
| Manifest icon URL encoding | Live prod | **FOLLOW-UP** | `icons[].src` emits unencoded `/files/App icon.png` (HTTP `200` when encoded); consider emitting cached URL |
| Socket.IO / Realtime event delivery | Live prod | **PASSED** | `transport: "websocket"`, `wl_verify_ping` nonce delivered (`event_delivered: true`), 28/28 HTTP `200` |
| Per-app metadata fault isolation | Unit tests (24/24) | **PASSED** | `test_per_app_fault_isolation_with_malformed_metadata` |
| Asset derivative optimization | Live prod + unit tests | **PASSED** | `400,978 B` → `12,560 B` (`96.9%` reduction); originals preserved |
| Outgoing email footer (`Email Queue`) | Isolated staging (inspected) | **FOLLOW-UP** | `System Settings.disable_standard_email_footer` is `0` on prod & staging; link `href="https://frappe.io/erpnext?source=via_email_footer"` remains even though text is replaced |
| CRM `Help > Documentation` & Helpdesk `Help > Docs`/`Support` | Isolated staging | **FOLLOW-UP** | Vue submenu items use JS click handlers (no `href`); verify/suppress if external links are unwanted |
| Helpdesk customer portal (`/help/`) | Isolated staging | **NOT TESTED (404)** | Route returned `404`; customer portal is not configured on this site |
| ERP Bank Balance chart | Live prod | **BLOCKED (business config)** | HTTP `417` because configured Company has `default_bank_account=None`; untouched |
| Uninstalling `agency_core` in production | Live prod | **BLOCKED (awaiting approval)** | Tested & passed in isolated staging only |
| Privacy/PII review of committed assets | Public repos | **PASSED (with note)** | Zero passwords, tokens, cookies, API keys, or private emails committed. Superseded `prod-v2-02` and `prod-v2-07` removed; `prod-v3-04` shows empty `₹ 0.00` ERP dashboard with Company name in the Bank Balance warning. Raw SSH user and Coolify UUID redacted from `DEPLOYMENT_AND_ROLLBACK.md` / `ROOT_CAUSE_ANALYSIS.md`. |
