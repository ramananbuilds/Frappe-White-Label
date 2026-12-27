# Root Cause Analysis — BizSmith Production White-Label Regressions

## Summary

After deployment `5fd1cba8ac1a9d10f69f3d4514dc491355ce3b95` / `f70c33aaf3fb08e27da12ffc19206ce620975cb6`, an authenticated browser check against `https://bizsmith.studiolite.in` revealed five P0/P1 branding regressions plus two infrastructure failures. Live container inspection established the exact root cause of every single issue with direct stack-trace and config evidence.

## Findings

### 1. All Desk Overrides Disabled Silently (P0 — Desktop Icons, Top-Left Logo, Avatar Menu, About Dialog, ERP/HR Workspace Logos, HR Onboarding)
- **Root cause**: `white_label/boot.py` line 174 executed:
  ```python
  elif global_logo and meta.get("app_logo_url", "").startswith(("/assets/frappe/", "/assets/erpnext/")):
  ```
  In real Frappe `16.68.0`, `telephony` and `agency_core` return `app_logo_url: None` (explicit `None`, bypassing `.get(..., "")` default) and `white_label` itself returns `app_logo_url: ['/assets/white_label/images/white-label-logo.svg']` (a `list`). Calling `.startswith(...)` on `None` raised `AttributeError`, captured in live `Error Log` (`2026-12-28 02:43:46.384487`). The `except Exception:` block wrote `bootinfo.white_label = {"enabled": False}`, causing `white_label.bundle.js` to return early on every `/desk` load.
- **Secondary root cause**: `bootinfo.navbar_settings` is a `NavbarSettings` **Document** in real Frappe `16.68.0`, not a `dict`. The `isinstance(nav, dict)` guard was always `False`, so server-side dropdown filtering and `app_logo` override never ran.
- **Tertiary root cause**: `frappe/desk/page/desktop/desktop.py:12` reads `Navbar Settings.app_logo` directly from the database for the server-rendered top-left Desktop logo, falling back to `frappe`'s `app_logo_url` hook when empty.
- **Affected files**: `white_label/utils/assets.py`, `white_label/boot.py`, `white_label/white_label/doctype/white_label_settings/white_label_settings.py`, `white_label/install.py`.
- **Fix**: Added `normalize_logo_url()` (handles `None`, `list`, `tuple`, `str`), updated `_mutate_bootinfo()` to handle `NavbarSettings` Documents via `.as_dict()`, also mutated `boot.apps_data["apps"]`, and synced `Navbar Settings.app_logo` from `White Label Settings.global_logo` on save and `after_migrate`. Added regression tests in `test_white_label_unit.py` reproducing the exact crash.

### 2. HR Onboarding Widget Still Visible (P1)
- **Root cause**: `HR Setup` workspace renders `Module Onboarding` `"HR Onboarding"` (`title: "Get to know Frappe HR"`) with `docs.frappe.io/hr/...` links inside `.onboarding-widget-box` (`frappe/public/js/frappe/widgets/onboarding_widget.js:492`), which was missing from the CSS hide rule in `ui_overrides.js`.
- **Affected files**: `white_label/public/js/modules/ui_overrides.js`, `white_label/public/js/modules/config.js`.
- **Fix**: Added `.onboarding-widget-box,.widget.onboarding-widget-box,.module-onboarding` to `hideOnboardingTours()`, re-bound `overrideAboutDialog` / `patchFrappeDropdown` on `router.on("change")`, and added `"Frappe HR" -> "HR"`, `"Frappe CRM" -> "CRM"`, and `"Frappe Helpdesk" -> "Helpdesk"` product-label defaults in `config.js`.

### 3. Socket.IO HTTP 502 → Fixed Live (`HTTP/2 200`)
- **Root cause (two layers)**:
  1. `sites/common_site_config.json` lacked `webserver_host` and `webserver_port`, causing `websocket` to crash-loop with `Socket.IO requires Frappe v16.53.0+ and valid webserver_host and webserver_port settings matching the internal backend`.
  2. Behind Cloudflare Tunnel + Coolify Traefik, Traefik received HTTP on entrypoint `http` and forwarded `X-Forwarded-Proto: http`, while nginx's `$socketio_origin` map required `https` to match the browser `Origin: https://bizsmith.studiolite.in` — and `frontend` defaulted `TRUST_UPSTREAM_FORWARDED_PROTO=off` (causing HTTP 403).
- **Fix**:
  - Set `webserver_host="backend"` and `webserver_port=8000` in `common_site_config.json` (and added to `configurator` command in compose).
  - Set `TRUST_UPSTREAM_FORWARDED_PROTO=on` on `frontend`.
  - Added scoped Traefik middleware `<xfp-middleware>` setting `X-Forwarded-Proto=https` on the HTTP router (`bizsmith.studiolite.in`); persisted reusable copy at `/data/coolify/proxy/dynamic/bizsmith-socketio.yml`.
- **Verification**: `websocket` container is `running (healthy)` listening on `ws://0.0.0.0:9000`; live authenticated Playwright recorded **28/28 `/socket.io/` responses returning HTTP 200**.
- **Durability note**: Mirror `TRUST_UPSTREAM_FORWARDED_PROTO=on`, `webserver_host`/`webserver_port`, and the `X-Forwarded-Proto=https` middleware in Coolify's UI compose definition so UI-triggered redeploys preserve them.

### 4. PWA `/manifest.json` Returning HTTP 404
- **Root cause**: `white_label/www/manifest.py` had no HTML/JSON template, so `PathResolver` returned `NotFoundPage`. In the follow-up commit we registered `ManifestPageRenderer` (`page_renderer` hook in `hooks.py`), **and** discovered Frappe's `website_route_rules` rewrote `"manifest.json"` → `"manifest"` before calling `can_render()`.
- **Affected files**: `white_label/www/manifest.py`, `white_label/hooks.py`.
- **Fix**: Expanded `_MANIFEST_PATHS` to `frozenset({"manifest.json", "wl-manifest.json", "manifest"})` and added `ManifestPageRenderer` unit test. **Status**: fixed on `main` pending the next image rebuild (current live prod image `sha256:b7eb682d...` still had `{"manifest.json", "wl-manifest.json"}`).

### 5. Framework Version Discrepancy (`16.68.0` vs `16.64.1`)
- **Root cause**: The official Docker base image `frappe/erpnext:v16.64.1` itself ships **Frappe `16.68.0`** and **ERPNext `16.64.1`**. Additionally, `ARG BASE_TAG` declared before `FROM` went out of scope after `FROM`, leaving `base_tag=` empty in the earlier `BUILD_VERSIONS.txt`.
- **Fix**: Re-declared `ARG BASE_TAG` after `FROM` in `bizsmith-image/Dockerfile` and recorded actual `frappe.__version__` and `erpnext.__version__` into `BUILD_VERSIONS.txt`. Verified in deployed image `sha256:b7eb682d...`.

### 6. ERP Bank Balance Chart HTTP 417 (Separate Business Config Issue)
- **Root cause**: `Company` record **`Studio Lite`** has `default_bank_account: None` (`default_cash_account: 'Cash - SL'`). `account_balance_timeline.py` raises `ValidationError` by design.
- **Action**: Left untouched per instructions (no accounting/bank records created).
