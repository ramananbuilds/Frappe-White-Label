# Production Verification — BizSmith (`https://bizsmith.studiolite.in`)

- **Date (UTC)**: 2026-12-28
- **Frappe-White-Label (`main`)**:
  - Deployed code commit (inside prod image): `98cace0113781bea82da48ae8a981927de62495e` (includes `3e024fd` Vue Help menus + PWA 192/512 + generic defaults, `71168f4` MIME email footer stripper + `[tool.ruff]`, and `ci.yml` fix)
  - CI-verified commit (`lint` + 43/43 full Frappe bench tests GREEN): `95f986e` — [run 52195070220](https://github.com/ramananbuilds/Frappe-White-Label/actions/runs/52195070220)
- **bizsmith-image (`main`)**: `2817f900d18cc25d3e45ebf3b9b1eba637b76b8a` (default `INCLUDE_AGENCY_CORE=false`)
- **Production GH Actions run (`INCLUDE_AGENCY_CORE=false`)**: [run 52194239881](https://github.com/ramananbuilds/bizsmith-image/actions/runs/52194239881) (success, 21m13s)
- **Live GHCR digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:4d0fc46853d93517a19331425311aba19eb06839cc3df8f89374dd59c53fa992`
- **Rollback tag preserved on VM**: `bizsmith-rollback:pre-agency-retirement` (`sha256:ace0c12ee70c3a993ca97531e8aef67736a646b1bff5da7d52a8687734d3de6b`, WITH `agency_core`)

## Installed applications & versions (`BUILD_VERSIONS.txt`)

- `base_tag=v16.64.1` (`frappe=16.68.0`, `erpnext=16.64.1`)
- `hrms=e1cfb4c16c6370ef857a32c7898effe4c5387c2d`
- `crm=3f710ff8f656032a52e9ba7a582d760d78df0d2a`
- `helpdesk=251c77ee432d943c5bba371a517c7b3c858e8346`
- `telephony=ce3eed5283b4145c4d9fd9e79f3fc24aff0a5896`
- `white_label=98cace0113781bea82da48ae8a981927de62495e`
- **`agency_core=omitted`** (`apps/agency_core` absent)
- **Live installed apps**: `['frappe', 'erpnext', 'hrms', 'crm', 'telephony', 'helpdesk', 'white_label']`

## Agency Core retirement & database integrity

- Pre-retirement backup verified (`20261227T233904Z-pre-agency-retirement/`, `HAS_ENC_KEY: True`, `DB_GZIP_OK`, `PRIVATE_FILES_TAR_OK`).
- Uninstalled cleanly with **normal** `bench --site <site> uninstall-app agency_core --no-backup --yes` (no `--force`) while `apps/agency_core` was present on the prior image.
- Switched to `sha256:4d0fc468...`, regenerated `sites/apps.txt`, ran `migrate` and `clear-cache`.
- **Row counts identical before vs after**: `User: 3`, `Company: 1`, `Customer: 0`, `Employee: 0`, `Sales Invoice: 0`, `CRM Lead: 0`, `HD Ticket: 1`, `App Branding Config: 8`, `Scheduled Job Type: 121`, `File: 13`.
- `AGENCY_IN_SYS_MODULES: []`, `AGENCY_IN_HOOKS: {}`, `AGENCY_JOBS: []`, `AGENCY_MODULE_DEF: None`, `AGENCY_ERROR_LOGS: 0`.
- `assets.json` SHA-256 (`backend` == `frontend`): `125a8c165158ed3c0b8cb7f7cd271c1e9d6b875a14d5ba224e97ecef32faeae5` (`match=YES`).
- `PRINTVIEW_OK: True`, `PDF_OK: True` (13,725 B), `SCHEDULER_ENABLED: True`, `WL_ERROR_LOGS: 21` (zero new errors).
- `Company.default_bank_account` untouched (`None`).

## Live authenticated Playwright verification (production)

- **`/manifest.json`**: **PASSED** — HTTP `200`, `Content-Type: application/manifest+json`, `name: "Bizsmith"`, `short_name: "Bizsmith"`, `start_url: "/desk"`, `scope: "/"`, `theme_color: "#2D3748"`, `background_color: "#ffffff"`, `has_frappe_text: false`.
  - `192x192`: `/files/wl-cache/1d3b186339a4-192.png` (HTTP `200`, `image/png`, `21,811` B)
  - `512x512`: `/files/wl-cache/52ff55e9541c-512.png` (HTTP `200`, `image/png`, `185,676` B)
- **Realtime Socket.IO**: **PASSED** — `connected_before_emit: true`, `transport: "websocket"`, 28/28 `/socket.io/` HTTP `200`, nonce `181495bd3fd43b0a` delivered (`event_delivered: true`).
- **Login, Desktop 5 icons, navbar logo**: **PASSED** — all 5 tiles & login served from `/files/wl-cache/*-128.png`.
- **Avatar menu & About suppression**: **PASSED** — `["My Settings", "Toggle Theme", "Logout"]`; `about_call_opened_dialog: false`.
- **Dark mode & Mobile (390×844)**: **PASSED** — `data-theme="dark"` verified.
- **ERP & HR workspaces**: **PASSED** — dock logos from `/files/wl-cache/`, HR onboarding count `0`, `0` `docs.frappe.io` links.
- **CRM dropdown**: **PASSED** — `["Apps", "Settings"]` (empty `Help > Documentation` parent removed).
- **Helpdesk dropdown & notice**: **PASSED** — `["Apps", "Customer portal", "Shortcuts", "Settings"]` (`Help > Docs`/`Support` removed, local entries preserved), `helpdesk_has_fieldname_changed: false`.
- **Email branding**: **PASSED** — `System Settings.disable_standard_email_footer = 1` AND MIME-aware `white_label/email.py` verified **7/7** real DB emails (`Password Reset`, `Welcome`, `Notification`, `Direct Email`, `Workflow`, `Helpdesk`, `Invoice Receipt`) returned `leaks=[] bad_hrefs=[]`; live production MIME check returned `PROD_EMAIL_FOOTER_LEAKS: []`.
- **Console / failed requests**: Only pre-existing ERP Bank Balance HTTP `417` (`default_bank_account=None`).

Note: latest production screenshots were stored outside the public repository so no private business details are published.
