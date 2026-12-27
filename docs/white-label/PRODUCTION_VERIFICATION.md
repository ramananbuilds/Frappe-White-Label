# Production Verification — `https://bizsmith.studiolite.in`

- **Timestamp**: `2026-12-28T03:25+05:30`
- **Deployed `Frappe-White-Label` SHA**: `15d73a554c803537dbe8d192ec33e7be6a2d660d`
- **Deployed `bizsmith-image` SHA**: `d97aafa45f81dc0b2e7bf6611ebc5f45e7b4db37`
- **GitHub Actions Run**: [52172958988](https://github.com/ramananbuilds/bizsmith-image/actions/runs/52172958988) (`success`, `17m45s`)
- **Deployed GHCR Digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:b7eb682ddef590f709e4e7b70179c3bb41ae9f186655772bc284a6ffe3bf36ac`

## Actual Installed Versions (`BUILD_VERSIONS.txt`)
```text
base_tag=v16.64.1
frappe=16.68.0
erpnext=16.64.1
hrms=e1cfb4c16c6370ef857a32c7898effe4c5387c2d   (16.62.0)
crm=3f710ff8f656032a52e9ba7a582d760d78df0d2a    (16.10.0)
helpdesk=251c77ee432d943c5bba371a517c7b3c858e8346 (16.4.0)
telephony=ce3eed5283b4145c4d9fd9e79f3fc24aff0a5896 (0.0.1)
white_label=15d73a554c803537dbe8d192ec33e7be6a2d660d (0.1.0)
agency_core=fe2388b0c75f2498d6f5d80bada52d00a93a9f74 (0.0.1)
```

## Container Health & Asset Parity
| Service | Status | Image ID Prefix |
| --- | --- | --- |
| `backend` | `running (healthy)` | `sha256:b7eb682ddef5` |
| `frontend` | `running (healthy)` | `sha256:b7eb682ddef5` |
| `websocket` | `running (healthy)` | `sha256:b7eb682ddef5` |
| `queue-short` | `running` | `sha256:b7eb682ddef5` |
| `queue-long` | `running` | `sha256:b7eb682ddef5` |
| `scheduler` | `running` | `sha256:b7eb682ddef5` |
| `db` | `running (healthy)` | `sha256:2b25eed044d8` |
| `redis-cache` | `running (healthy)` | `sha256:5624857f9a20` |
| `redis-queue` | `running (healthy)` | `sha256:5624857f9a20` |

Both `backend` and `frontend` serve `white_label/dist/js/white_label.bundle.VKAGZ4E4.js`.

## Authenticated Playwright Production Results
Run via ephemeral `Administrator` session (revoked immediately in `finally:`).
- `boot.white_label.enabled`: **`true`**
- `Navbar Settings.app_logo`: **`/files/App icon.png`**
- Zero new `white_label` `Error Log` rows after deploy (latest entry is pre-fix `2026-12-28 02:43:46`).
- `avatar_menu_items`: **`["My Settings", "Toggle Theme", "Logout"]`**
- `about_call_opened_dialog`: **`false`**
- `erp_visible_imgs`: **`["/files/App icon66d0c9.png"]`**
- `hr_visible_imgs`: **`["/files/App icon7a4a11.png"]`**
- `hr_onboarding_visible_count`: **`0`**, `hr_has_get_to_know_frappe_hr`: **`false`**, `hr_visible_docs_frappe_links`: **`0`**
- `crm_visible_imgs`: **`["/files/App iconf286f0.png"]`**
- `helpdesk_visible_imgs`: **`["/files/App iconb408c5.png"]`**
- `socketio_responses`: **28/28 HTTP `200`**
- `failed_requests`: Only `417` on ERP `account_balance_timeline.get` (missing `default_bank_account` on `Company 'Studio Lite'`).

## Screenshots
- [prod-v2-01-login.png](screenshots/prod-v2-01-login.png)
- [prod-v2-02-desktop.png](screenshots/prod-v2-02-desktop.png)
- [prod-v2-03-avatar-menu.png](screenshots/prod-v2-03-avatar-menu.png)
- [prod-v2-04-erp-workspace.png](screenshots/prod-v2-04-erp-workspace.png)
- [prod-v2-05-hr-workspace.png](screenshots/prod-v2-05-hr-workspace.png)
- [prod-v2-06-crm.png](screenshots/prod-v2-06-crm.png)
- [prod-v2-07-helpdesk.png](screenshots/prod-v2-07-helpdesk.png)
- [prod-v2-08-mobile-desk.png](screenshots/prod-v2-08-mobile-desk.png)
