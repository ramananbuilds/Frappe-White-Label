# White Label

A reusable, multi-tenant Frappe app for rebranding Frappe and ERPNext across
Desk, portal/auth pages, outgoing emails, print/PDF previews, PWA manifests,
and standalone Vue SPAs (CRM, Helpdesk, HRMS, Wiki, Drive, Gameplan, Insights,
Builder, Mail, Meet, LMS).

Maintained fork: [`ramananbuilds/Frappe-White-Label`](https://github.com/ramananbuilds/Frappe-White-Label)  
Original upstream: [`whoisshahab/Frappe-White-Label`](https://github.com/whoisshahab/Frappe-White-Label)

> **Current release candidate:** `v0.3.0-rc.1` (PEP 440 Python package version: `0.3.0rc1`; last stable: `v0.2.0`).
> Core Frappe `version-15` and `version-16` support is retained; optional apps are discovered per site without modifying upstream source.

## Features

- **Per-site multi-tenant branding:** Every Frappe site keeps independent
  settings, assets, cache entries, OTP issuer, and app overrides. Zero
  hardcoded tenant or company identities.
- **5-tier square icon priority:** Resolves square Desk/dock/switcher icons in
  order: app-specific icon → `square_icon` → `pwa_icon` → generated neutral SVG
  monogram → neutral bundled fallback. Wide horizontal logos are never
  stretched into square slots.
- **Auth, dark mode & Desk:** Server-rendered `login_logo`, `favicon`, and
  `splash_image`, live `dark_logo` swap via `themeObserver`, `48×48px` Desk
  icons with 2-line wrapped labels, and configurable `"Framework"` display
  title through `App Branding Config`.
- **Safe setup & onboarding:** Never falsifies `setup_complete` or overrides
  `frappe.setup.show`. `hide_onboarding_tours` clears tours independently, and
  **Suppress Post-Setup Prompts** (`hide_setup_wizard`) only hides optional
  prompts once initial setup is complete.
- **Reversible persistent settings:** Records original and managed values for
  `Navbar Settings.app_logo` and `System Settings.otp_issuer_name` so
  disabling or uninstalling restores originals **only** when an administrator
  has not subsequently overridden them. Legacy unrecorded values are left
  untouched conservatively.
- **Standalone Vue SPA adapters:** Built-in defaults for `/crm`, `/helpdesk`,
  `/hrms`, `/wiki-app`, `/drive`, `/g`, `/insights`, `/builder`, `/mail`,
  `/meet`, and `/lms` — including CRM setup promotional card hiding, Helpdesk
  setup logo preview replacement (with honest telemetry consent), and Wiki
  `/docs/*` favicon + untouched demo welcome page sync.
- **Email MIME preservation:** Recursive MIME rewriting touches **only** the
  intended outgoing body parts. Text, HTML, binary, inline (`Content-ID`),
  named, embedded (`message/rfc822`), and `multipart/signed`/`encrypted`/`report`
  attachments are preserved byte-for-byte.
- **Modular multi-app adapter registry:** Site-scoped Python (`white_label/adapters/`) and JavaScript (`white_label/public/js/adapters/`) adapters cover Frappe, ERPNext, HRMS, CRM, Helpdesk, Insights, Raven, LMS, Lending, Wiki, and Telephony, with a generic fallback and declarative `white_label_adapters` hook for third-party apps.
- **Automatic per-site discovery & inheritance:** Reconciles installed apps via Frappe lifecycle hooks (`after_app_install`, `after_app_uninstall`, `after_migrate`) with explicit field provenance (`unconfigured`, `default`, `profile`, `override`, `disabled`, `cleared`) so explicit administrator choices and `0`/disabled values are never overwritten.
- **Portable branding profiles & rollback:** Export/validate/preview/apply/rollback self-contained ZIP branding profiles directly inside **White Label Settings** (SHA-256 asset deduplication, MIME/dimension validation, path-traversal hardening, pending defaults for not-yet-installed apps, and safe rollback that preserves subsequent administrator edits and externally referenced files).
- **Customer content protection:** Adapters declare `protected_selectors` enforced across text replacement, logo replacement, mutation observers, and SPA navigation so chat messages, course content, SQL queries, certificates, emails, and financial documents remain untouched.
- **Explicit per-app PWA manifests:** Serves `/wl-manifest-<app>.json` for installed, enabled apps and returns HTTP `404` for uninstalled apps.
- **Diagnostics API:** `white_label.api.apps.diagnose()` (System Manager
  only) reports SPA adapter coverage, `disabled_spa_apps`, OTP issuer status,
  and `/files/*.svg` warnings.

## Compatibility Matrix

| Component | Tested Version / Target | Status |
|---|---|---|
| Frappe Framework | `version-15` (Python 3.11, Node 18, MariaDB 10.6) | CI verified |
| Frappe Framework | `version-16` (Python 3.14, Node 24, MariaDB 11.8) | CI + live lab verified |
| ERPNext | `v16` | Verified |
| Frappe HRMS | `v16` | Verified (desktop & mobile employee view) |
| Frappe CRM | `v16` | Verified (setup & list views) |
| Frappe Helpdesk | `v16` | Verified (setup, telemetry consent & tickets) |
| Frappe Wiki | `v3.7.0` (`/wiki-app` + `/docs/*`) | Verified (favicon, sidebar icon, untouched demo page) |
| Frappe Telephony | `v0.0.1` | Verified via integrated CRM Call Logs |
| Frappe Insights | `v3.52.2` | Adapter + staged verification (`version-16`) |
| Raven | `v3.3.0` | Adapter + staged verification (`version-16`, React 19/Vite 8) |
| Frappe Learning (LMS) | `v16.8.0` (requires `frappe/payments`) | Adapter + staged verification (`version-16`) |
| Frappe Lending | `v16.8.7` (requires `erpnext`) | Adapter + staged verification (`version-16`) |
| Frappe Payments | `v16.0.2` (LMS dependency) | Supporting dependency |
| Redis | `7-alpine` | CI verified |

## Installation

### 1. Standard Frappe Bench (pinned release)

```bash
cd ~/frappe-bench
bench get-app --branch v0.2.0 https://github.com/ramananbuilds/Frappe-White-Label
bench --site <site> install-app white_label
bench --site <site> migrate
bench build --app white_label
bench --site <site> clear-cache
bench restart
```

### 2. Docker Custom Applications (`apps.json` / `Dockerfile`)

Add the pinned ref to your image build (`apps.json` or `Dockerfile`):

```dockerfile
ARG WHITE_LABEL_REF=v0.2.0
RUN bench get-app --branch ${WHITE_LABEL_REF} https://github.com/ramananbuilds/Frappe-White-Label
```

Then run `bench build --app white_label` during the image build and
`bench --site <site> install-app white_label` + `migrate` per site.

### 3. Frappe Pilot

Install the app into your Pilot-managed bench from Git using the target tag
(repository `https://github.com/ramananbuilds/Frappe-White-Label`), then
install `white_label` on each tenant site individually. Prefer PNG or WebP for
uploaded logos and favicons because Pilot's production Nginx configuration
serves `/files/*.svg` with `Content-Disposition: attachment`.

#### Optional Apps & Nginx Asset-Route Regeneration on Frappe Pilot

Native Frappe Pilot generates explicit per-app `location ^~ /assets/<app>/`
blocks inside `<bench>/config/nginx/include.conf`. If you install or remove an
optional application via CLI (for example `frappe/wiki` `v3.7.0`, whose SPA
loads `/assets/wiki/frontend/assets/index-*.js` and CSS), **you must regenerate
Pilot's Nginx configuration afterward** — otherwise `/wiki-app/` returns HTTP
`200` with a blank white screen because its JS/CSS bundles return HTTP `404`:

```bash
# After CLI install-app / uninstall-app + frappe build --app <app>
sudo -u frappe -H env HOME=/home/frappe PYTHONPATH=/home/frappe/pilot \
  /home/frappe/pilot/.admin-venv/bin/python -m pilot.tasks.setup_nginx <bench_root>
sudo -u frappe -H env XDG_RUNTIME_DIR=/run/user/$(id -u frappe) \
  systemctl --user restart <bench>-web.service

# Verify asset route after install (expect HTTP 200) or removal (expect 0 matches)
grep -n '/assets/<app>/' <bench_root>/config/nginx/include.conf
curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' https://<site>/assets/<app>/<asset_path>
```

Also refresh editable Python package metadata after switching `white_label`
versions so Pilot's **Apps** tab reflects the new version:

```bash
sudo -u frappe -H env HOME=/home/frappe UV_CONFIG_FILE=/dev/null \
  uv pip install --python <bench_root>/env/bin/python --no-deps -e <bench_root>/apps/white_label
```

### 4. Upgrading Existing Sites

```bash
cd ~/frappe-bench/apps/white_label
git fetch --tags origin
git checkout v0.2.0
cd ~/frappe-bench
bench --site <site> migrate
bench build --app white_label
bench --site <site> clear-cache
bench --site <site> clear-website-cache
bench restart
```

Upgrade notes:
- Existing `White Label Settings` values and uploaded assets are preserved.
- `hide_promotional_integrations` migrates once to `1` unless an admin
  explicitly saved `0` (tracked via `wl:promo_explicit_opt_out`).
- On `after_migrate` and settings save, Wiki's demo welcome document is
  rebranded **only** if both title (`"Welcome to Frappe Wiki"`) and content
  (`"# Welcome to Frappe Wiki!"`) are completely untouched.

## Configuration

1. Open **White Label Settings** (Single DocType):
   - **Master:** `enabled`, `brand_name`, `product_name`, `company_name`,
     `tagline`, `browser_title_format` (e.g. `{app} · {brand}`).
   - **Help & Support:** `support_email`, `support_url`, `docs_url`,
     `website_url` (upstream vendor domains are rejected automatically).
   - **Logos & Icons:** `global_logo` (wide), `square_icon` (1:1), `dark_logo`,
     `login_logo`, `navbar_logo`, `global_favicon`, `pwa_icon`, `splash_image`,
     `login_background`, `email_logo`, `print_logo`. Prefer PNG or WebP.
   - **Visibility:** `hide_about_dialog`, `hide_help_menu`,
     `hide_setup_wizard` (*Suppress Post-Setup Prompts*),
     `hide_onboarding_tours`, `hide_keyboard_shortcuts`, `hide_powered_by`,
     `hide_release_notes`, `hide_promotional_integrations`,
     `allow_telemetry_prompts`.
   - **Theme & Policies:** colour tokens, typography, shape/layout, URL policy,
     global text replacements, email/PDF/OTP/PWA toggles, and custom CSS.
2. Open **App Branding Config** (one row per installed app) to set
   `custom_title` (including overriding `"Framework"`), `custom_logo`,
   `custom_favicon`, `custom_home_route`, or disable SPA injection per app.
3. Run diagnostics as System Manager:
   `GET /api/method/white_label.api.apps.diagnose`

## Testing & CI

```bash
# Standalone unit & regression tests (no bench required)
python -m unittest discover -s white_label/tests -p "test_white_label*.py" -v

# JavaScript override regression tests
npx esbuild white_label/tests/test_js_overrides.mjs --bundle --platform=node --format=esm --outfile=/tmp/test_js_overrides.bundle.mjs
node /tmp/test_js_overrides.bundle.mjs

# Linter
ruff check white_label
```

GitHub Actions (`.github/workflows/ci.yml`) runs Ruff, JSON validation, ES
module syntax checks, independent/explicit/reversed/`discover` Python test
orders, `esbuild` JS regression tests, and full Bench integration suites for
both `version-15` and `version-16`.

## Known Limitations & Operational Notes

Before rolling out `v0.2.0` to a new production environment, keep these notes in mind:

- Binary PDF generation via `wkhtmltopdf` (invoices, quotations, custom
  letterheads, `print_logo`).
- HTTPS PWA installation and service-worker cache refresh after changing
  `pwa_icon`.
- Production Nginx `/files/*.svg` download headers (use PNG/WebP; verify
  `diagnose()` returns `svg_warnings: []`).
- Production Gunicorn cross-tenant missing-file `404` responses.
- Fresh-site mandatory initial setup wizard walkthrough end-to-end.
- Full (non-sampled) encrypted credential recovery drill across all `__Auth`
  records during backup restoration.
- High-resolution production brand raster icons (no tiny bitmap test fonts).
- Native mobile apps (Frappe HR mobile, Drive mobile) are outside DOM scope.

## License

MIT. See [license.txt](license.txt).
