# Production Verification — `<prod-domain>` (`bizsmith.studiolite.in`)

- **Date (UTC)**: 2026-12-27
- **Frappe-White-Label (`main`)**: `bbc7846fe2cffd1da64610803be902308d49338e` (includes `75e5e42` manifest alias fix, per-app fault isolation, and Pillow `/files/wl-cache/` asset derivatives)
- **bizsmith-image (`main`)**: `4a23b85` (`[skip ci]` dispatch workflow enhancement; prod image built from `d97aafa` Dockerfile)
- **Production GH Actions run (`INCLUDE_AGENCY_CORE=true`)**: `https://github.com/ramananbuilds/bizsmith-image/actions/runs/52180500472` (success, 17m44s)
- **Deployed GHCR digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:ace0c12ee70c3a993ca97531e8aef67736a646b1bff5da7d52a8687734d3de6b`
- **No-agency staging GH Actions run (`INCLUDE_AGENCY_CORE=false`)**: `https://github.com/ramananbuilds/bizsmith-image/actions/runs/52180846972` (success, 22m56s)
- **No-agency staging digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:2b55dab5c4113d76c6de741dde32807cbf2f4d00f54f430552cf009300a88391`

## Installed versions (`BUILD_VERSIONS.txt`)

```text
base_tag=v16.64.1
frappe=16.68.0
erpnext=16.64.1
hrms=e1cfb4c16c6370ef857a32c7898effe4c5387c2d
crm=3f710ff8f656032a52e9ba7a582d760d78df0d2a
helpdesk=251c77ee432d943c5bba371a517c7b3c858e8346
telephony=ce3eed5283b4145c4d9fd9e79f3fc24aff0a5896
white_label=bbc7846fe2cffd1da64610803be902308d49338e
agency_core=fe2388b0c75f2498d6f5d80bada52d00a93a9f74  (omitted in :v16-no-agency)
```

Note: official `frappe/erpnext:v16.64.1` ships Frappe `16.68.0` and ERPNext `16.64.1`.

## Container health & asset parity

All 9 stack containers are up; `backend`, `frontend`, `websocket`, `db`, `redis-cache`, and `redis-queue` report `(healthy)`.

- `assets.json` SHA-256 (`backend` == `frontend`): `12f5028bd66cf01ddf605742265ef642057b2f8d956b26a0aad102cb23b1f898` (`match=YES`).
- `white_label` Error Log count remained `21` (latest row from `2026-12-28 02:43:46`, prior to `15d73a5`; zero new errors).

## Optimized branding derivatives (`/files/wl-cache/`)

Auto-generated on `bench migrate` via Pillow while preserving all original `/files/App icon*.png` uploads untouched:

- Original `/files/App%20icon.png`: HTTP `200`, `image/png`, `400,978` bytes.
- Cached icon `/files/wl-cache/a2f504410f78-128.png`: HTTP `200`, `image/png`, `12,560` bytes (~96.9% smaller).
- All 5 Desktop tiles (`ERP`, `HR`, `CRM`, `Helpdesk`, `Framework`), login logo, workspace docks, and CRM/Helpdesk sidebars serve `/files/wl-cache/*-128.png` and paint instantaneously (`prod-v3-02-desktop.png`).

## Live authenticated Playwright results (production)

- **`/manifest.json`**: **PASSED** — HTTP `200`, `Content-Type: application/manifest+json`, `name: "Bizsmith"`, `short_name: "Bizsmith"`, `start_url: "/desk"`, `scope: "/"`, `theme_color: "#2D3748"`, `background_color: "#ffffff"`, `has_frappe_text: false`.
  - Minor note: `icons[0].src` uses the unencoded uploaded path `/files/App icon.png` (returns HTTP `200` when percent-encoded as `/files/App%20icon.png`).
- **Realtime Socket.IO**: **PASSED** — `connected_before_emit: true`, `transport: "websocket"`, 28/28 `/socket.io/` HTTP `200`; backend `frappe.publish_realtime("wl_verify_ping", {"ok": True, "nonce": "8c99dc92ebef15a4"})` delivered to the live browser (`event_delivered: true`).
- **Login (`prod-v3-01-login.png`)**: **PASSED** — `/files/wl-cache/a2f504410f78-128.png`, `128x128`.
- **Desktop launcher (`prod-v3-02-desktop.png`)**: **PASSED** — all 5 custom icons loaded cleanly from `/files/wl-cache/*-128.png`; top-left navbar logo `/files/App icon.png`.
- **Avatar menu (`prod-v3-03-avatar-menu.png`)**: **PASSED** — `["My Settings", "Toggle Theme", "Logout"]` (no `About`, no `Frappe Support`).
- **About dialog suppression**: **PASSED** — `show_about()` and `misc.about()` open `0` dialogs.
- **Dark mode (`prod-v3-09-dark-desk.png`)**: **PASSED** — `data-theme="dark"` renders all 5 custom icons cleanly.
- **ERP workspace (`prod-v3-04-erp-workspace.png`)**: **PASSED** — dock logo `/files/wl-cache/95bd48dec804-128.png`.
- **HR workspace (`prod-v3-05-hr-workspace.png`)**: **PASSED** — dock logo `/files/wl-cache/3d64404bddd4-128.png`, onboarding count `0`, `"Get to know Frappe HR"` `false`, `docs.frappe.io` links `0`.
- **CRM (`prod-v3-06-crm.png`, `prod-v3-10-crm-dropdown.png`)**: **PASSED** — sidebar logo `/files/wl-cache/1e56243060c8-128.png`, dropdown `["Apps", "Settings", "Help"]`.
- **Helpdesk (`prod-v3-07-helpdesk.png`, `prod-v3-11-helpdesk-dropdown.png`)**: **PASSED** — sidebar logo `/files/wl-cache/348b32b7b209-128.png`, `helpdesk_has_fieldname_changed: false` (`ticket_source` banner confirmed `scripts=[]` and dismissed via official API), dropdown `["Apps", "Customer portal", "Shortcuts", "Settings", "Help"]`.
- **Mobile `/desk` (`prod-v3-08-mobile-desk.png`, 390×844)**: **PASSED**.
- **Console / failed requests**: Only the pre-existing ERP Bank Balance `417` (`default_bank_account=None` on configured Company; intentionally untouched).

## Isolated staging results (`:v16-no-agency`, `agency_core` uninstalled)

Tested on an ephemeral isolated Docker network restored from backup `20261228_035052`:

- Guest `/login`, `/login#forgot`, `/update-password`, email-link sign-in, `404`: **PASSED** (0 img/text leaks).
- Non-admin Employee (`Sales User`, `Support Team`, `Desk User`, `Agent`): `/desk`, `/desk/setup/home`, `/desk/hr-setup`, `/crm`, `/helpdesk`, avatar menu, permission-denied `403` dialog, `/printview?doctype=Company`: **PASSED** (0 img/text leaks).
- Print & PDF without `agency_core.print_fix`: `PRINTVIEW_OK: True` (13,180 bytes), `PDF_OK: True` (15,213 bytes), `apply_replacements_html` rewrote `Frappe ERPNext` → `Bizsmith ERP`.
- **Remaining items identified**:
  1. Outgoing `Email Queue` rows retain `href="https://frappe.io/erpnext?source=via_email_footer"` (`System Settings.disable_standard_email_footer = 0` on both staging and production).
  2. CRM `Help > Documentation` and Helpdesk `Help > Docs` / `Support` Vue submenu items still render (JS click handlers without `href` attributes).
  3. Helpdesk customer portal `/help/` returned `404` on staging (portal not configured on this site).
  4. ERP Bank Balance chart HTTP `417` (business configuration — `default_bank_account=None`).
