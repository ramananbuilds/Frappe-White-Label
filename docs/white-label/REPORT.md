# BizSmith Customer-Facing White-Labelling — Verification & Change Report

## Baseline & Review Branches

| Repository | Baseline HEAD | Local Review Branch | Remote Push / Deploy |
| --- | --- | --- | --- |
| `Frappe-White-Label` | `1777e2b` (upstream `028dc74`) | `fix/bizsmith-white-label` | Not pushed |
| `bizsmith-image` | `579327b` | `fix/bizsmith-white-label` | Not pushed |
| `agency_core` (reference via GitHub API) | `fe2388b` | Read-only inspection | Unmodified |

Upstream sources inspected directly via GitHub API at pinned v16 tags:
`frappe/frappe@v16.63.0`, `frappe/erpnext@v16.63.0`, `frappe/hrms@v16.60.3`, `frappe/crm@v16.8.0`, `frappe/helpdesk@v16.3.0`.

## Root Causes Confirmed & Fixed

1. **Avatar dropdown `Frappe Support` entry (Priority #1)**:
   - *Cause*: `frappe/desk/page/desktop/desktop.js` (`DesktopPage.setup_avatar()`) hardcodes `My Settings`, `Toggle Theme`, `About`, `Frappe Support` (`window.open("https://support.frappe.io/help", "_blank")`), and `Logout` directly into `new frappe.ui.Dropdown({ options })`. In addition, `frappe/hooks.py` `standard_help_items` adds `Frappe Support` (`https://frappe.io/support`) to `Navbar Settings.help_dropdown`.
   - *Fix*:
     - Server-side `white_label.boot.filter_navbar_dropdown()` filters `navbar_settings.help_dropdown` and `settings_dropdown` without deleting DB rows.
     - Client-side `ui_overrides.js` wraps `frappe.ui.Dropdown` and `DesktopPage.prototype.setup_avatar` to filter options **before DOM rendering**, plus a scoped defense-in-depth menu check.
     - `white_label.utils.assets.resolve_approved_support_url()` validates any configured `support_url` and rejects all upstream vendor hosts (`frappe.io`, `support.frappe.io`, `frappecloud.com`, `erpnext.com`, etc.). When approved, at most one `BizSmith Support` (or `<Brand> Support`) entry is shown; otherwise omitted.
2. **Server-rendered Login Logo & Desk Splash**:
   - *Cause*: `frappe/www/login.py` sets `context["logo"] = get_app_logo()` and `login.html` renders `<img class="app-logo" src="{{ logo }}">`. `erpnext/hooks.py` sets `website_context["splash_image"] = "/assets/erpnext/images/erpnext-logo.svg"`, rendered by `splash_screen.html`. Previously `white_label/boot.py` only set `brand_image` and `favicon`.
   - *Fix*: `white_label.boot.update_website_context()` runs after `get_website_settings()` and `login.get_context()` (verified in `TemplatePage.post_process_context`), setting `logo`, `brand_image`, `splash_image` (with logo fallback), `favicon`, `favicon_type`, `login_background` (distinct from logo), `brand_html` (escaped), and `app_name`. Private `/private/files/` URLs are rejected for guest contexts and fall back safely to `/assets/white_label/images/white-label-logo.svg`. Disabled mode leaves `context` untouched.
   - `middleware.py` injects scoped `login_background` CSS strictly on `/login`, `/signup`, `/update-password`, `/forgot-password` while keeping `img.app-logo` visible.
3. **Apps Switcher API & Five-App Icons**:
   - *Cause*: CRM (`appMenu.js`) and Helpdesk (`useApps.ts`) call `frappe.apps.get_apps`, which reads `add_to_apps_screen` hooks directly rather than `boot.app_data`. CRM also hardcodes Desk to `/assets/frappe/images/framework.png`; Helpdesk hardcodes Desk to `/assets/helpdesk/desk/desk.png`.
   - *Fix*: Added `override_whitelisted_methods` for `frappe.apps.get_apps` -> `white_label.api.apps.get_apps` (preserving upstream permission checks and disabled passthrough). Added shared `logo_map.js` mapping all observed switcher paths (`/assets/frappe/images/framework.png`, `/assets/helpdesk/desk/desk.png`, `/assets/erpnext/images/erpnext-logo.svg`, `/assets/hrms/images/frappe-hr-logo.svg`, `/assets/crm/images/logo.svg`, `/assets/helpdesk/desk/favicon.svg`) to their target app key.
4. **CRM & Helpdesk Inline Brand SVGs (Vue-safe)**:
   - *Cause*: CRM renders `CRMLogo.vue` (`viewBox="0 0 300 300"`), Helpdesk renders `HDLogo.vue` (`viewBox="0 0 118 118"`). Legacy `replaceSpaLogos` checked `el.tagName === "SVG"` (always false in HTML DOM), and `fix-spa-logos.js` mutated Vue-owned nodes globally and crashed with `ReferenceError: replaceSvgLogo is not defined`.
   - *Fix*: Scoped replacement strictly to sidebar/header brand buttons (`aside, nav, header, [class*='sidebar']` + `button, a`, excluding content/articles/skip regions). Uses Vue-safe sibling `<img>` + CSS hiding (`.wl-hidden-brand-svg`), leaving Vue's DOM tree and unrelated SVGs intact.
5. **SPA Middleware, Manifest Resolution, Titles & Legacy Cleanup**:
   - *Fix*: `middleware.py` resolves hashed bundle paths via `frappe.utils.get_assets_json()` (no fragile `onerror` fallback to uncompiled ES modules), rewrites `<title>`, `apple-mobile-web-app-title`, and favicons before first paint (replacing `agency_core/spa_title.py`), injects sanitized inline `window.white_label`, skips redirects/compressed/non-HTML responses, and uses exact UTF-8 `Content-Length`.
   - Removed `white_label/js/fix-spa-logos.js` from `hooks.py` and converted the file to a harmless deprecation shim for sites with legacy DB entries.
   - Removed invalid Playwright selector `:has-text('Frappe CRM')` from `spa_defaults.py` and added `isValidCssSelector()` guards so no malformed persisted selector can abort sibling rules.
   - Consolidated Desk and SPA MutationObservers into single idempotent, RAF-batched observers with cleanup (zero observer leaks on pushState/replaceState/popstate).
6. **Print Preview & PDFs (`print_overrides.py`)**:
   - *Cause*: Monkeypatching `frappe.www.printview.get_html_and_style` dropped it from `frappe.whitelisted`; `frappe.local.__setattr__` caused Error Log rows on every request.
   - *Fix*: Uses sanctioned `override_whitelisted_methods` pointing to `@frappe.whitelist()` `white_label.print_overrides.get_html_and_style` (delegating to upstream with `check_permission=True`, guest restrictions, and default HTTP methods intact). Uses HTML-safe `apply_replacements_html()` so tags, URLs, attributes, code, and numeric values stay intact. Keeps `_install_printview_patch()` as a safe no-op for `agency_core` coexistence and guards against double-processing per request.
7. **Email & Customer Data Protection**:
   - `email.py` leaves incoming `Communication` rows and Email/Chat/Phone communications untouched; applies HTML text-node-only rewriting to outgoing `Email Queue` rows.
   - `text_replacer.js` skips inputs, textareas, code/pre, `.ql-editor`, `[contenteditable]`, `.frappe-control .control-value`, `.like-disabled-input`, `.timeline-item .content`, `.comment-box`, `.mail-content`, `[data-wl-skip]`, and `[data-wl-legal]`.
8. **CRM & Helpdesk Native Brand Sync (`api/brand_sync.py`)**:
   - Added System Manager-only `preview_brand_sync`, `apply_brand_sync` (with conflict guard), and `rollback_brand_sync` targeting `FCRM Settings` and `HD Settings`.
9. **Build Image (`bizsmith-image`)**:
   - Updated stale `Dockerfile` description, added opt-in `INCLUDE_AGENCY_CORE` (default `true` for full compatibility), recorded resolved SHAs in `BUILD_VERSIONS.txt`, preserved full `bench build` and symlink-preserving `cp -a sites/assets/. assets/`.
   - Added `Dockerfile.local` and `scripts/build-local.ps1` for isolated local review builds from edited source without modifying production CI or pushing to GHCR.

## Changed Files

### `Frappe-White-Label`
- Modified: `white_label/hooks.py`, `white_label/boot.py`, `white_label/middleware.py`, `white_label/print_overrides.py`, `white_label/api/apps.py`, `white_label/email.py`, `white_label/install.py`, `white_label/spa_defaults.py`, `white_label/www/manifest.py`, `white_label/utils/text_replacer.py`, `white_label/white_label/doctype/white_label_settings/white_label_settings.py`
- Modified JS/CSS: `white_label/public/css/white_label.bundle.css`, `white_label/public/js/fix-spa-logos.js`, `white_label/public/js/white_label.bundle.js`, `white_label/public/js/white_label_web.bundle.js`, `white_label/public/js/white_label_spa.bundle.js`, `white_label/public/js/modules/config.js`, `white_label/public/js/modules/link_blocker.js`, `white_label/public/js/modules/spa_overrides.js`, `white_label/public/js/modules/text_replacer.js`, `white_label/public/js/modules/theme.js`, `white_label/public/js/modules/ui_overrides.js`
- Added: `white_label/utils/assets.py`, `white_label/api/brand_sync.py`, `white_label/public/js/modules/logo_map.js`, `white_label/tests/test_white_label_unit.py`, `white_label/tests/playwright_e2e.py`, `scripts/run-tests.ps1`, `docs/white-label/{REPORT,STAGING_CLEANUP_PLAN,AGENCY_CORE_TRANSITION}.md`

### `bizsmith-image`
- Modified: `Dockerfile`
- Added: `Dockerfile.local`, `scripts/build-local.ps1`

## Field-to-Renderer Audit Table

### `White Label Settings`
| Field | Renderer / Consumer | Status |
| --- | --- | --- |
| `enabled` | Master gate in `boot.py`, `middleware.py`, `print_overrides.py`, `email.py`, `manifest.py`, `api/apps.py`, all JS bundles | Implemented & unit-tested |
| `brand_name` | `boot.py` (`app_name`, `brand_html`), `middleware.py` (`<title>` fallback), `manifest.py`, `ui_overrides.js` (About, support label), `config.js` | Implemented & tested |
| `tagline` | `ui_overrides.js` (`buildAboutHtml`) | Implemented |
| `support_email` | `ui_overrides.js` (`buildAboutHtml` `mailto:` link) | Implemented |
| `support_url` | `utils/assets.py` (upstream rejection), `boot.py` (`filter_navbar_dropdown`), `ui_overrides.js` (avatar menu & About) | Implemented & tested |
| `global_logo` | `boot.py` (`logo`, `brand_image`, `app_logo_url`, `navbar_settings.app_logo`, `splash` fallback), `api/apps.py`, `manifest.py`, `logo_map.js` | Implemented & tested |
| `global_favicon` | `boot.py` (`favicon`, `favicon_type`), `middleware.py` (login & SPA head), `manifest.py`, `ui_overrides.js`, `white_label_web.bundle.js` | Implemented & tested |
| `splash_image` | `boot.py` (`splash_image` for `splash_screen.html`, `bootinfo.splash_image`), `ui_overrides.js` | Implemented & tested |
| `login_background` | `boot.py` (`login_background`), `middleware.py` (scoped `<style data-wl="login-bg">` on auth routes) | Implemented & tested |
| `hide_about_dialog` | `boot.py` (`filter_navbar_dropdown`), `ui_overrides.js`, `spa_overrides.js` | Implemented & tested |
| `hide_help_menu` | `boot.py`, `ui_overrides.js`, `spa_overrides.js` | Implemented & tested |
| `hide_setup_wizard` | `boot.py` (`setup_complete = 1`), `ui_overrides.js` | Implemented |
| `hide_onboarding_tours` | `boot.py` (`onboarding_tours = []`), `ui_overrides.js`, `spa_overrides.js` | Implemented |
| `hide_keyboard_shortcuts` | `boot.py`, `ui_overrides.js` | Implemented |
| `hide_powered_by` | `ui_overrides.js` CSS rule | Implemented |
| `hide_release_notes` | `boot.py`, `ui_overrides.js` | Implemented |
| `theme_enabled` + color/typography/shape tokens + `font_import_url` + `extra_css_variables` | `white_label_settings.py`, `middleware.py` (`_theme_style_block`), `modules/theme.js` | Implemented |
| `url_policy_enabled`, `blocked_url_patterns` | `boot.py`, `ui_overrides.js`, `spa_overrides.js`, `modules/link_blocker.js` | Implemented & tested |
| `text_replacement_enabled`, `scan_text_nodes`, `scan_attributes`, `scan_titles_and_meta`, `global_text_replacements` | `utils/text_replacer.py`, `modules/text_replacer.js`, `modules/config.js` | Implemented & tested |
| `email_branding_enabled` | `email.py` (`Email Queue`, non-email outgoing `Communication`) | Implemented & unit-tested |
| `pdf_branding_enabled` | `print_overrides.py` (`get_pdf`, `get_html_and_style`) | Implemented & unit-tested |
| `sync_otp_issuer` | `white_label_settings.py` (`System Settings.otp_issuer_name`) | Implemented |
| `pwa_manifest_enabled` | `www/manifest.py` | Implemented & unit-tested |
| `extra_app_include_js` | Shipped in payload; **intentionally not auto-injected on login/guest pages** for security; see `STAGING_CLEANUP_PLAN.md` | Intentionally retained (audit-only) |
| `extra_app_include_css` | Shipped in payload; **inoperative in default Desk/SPA bundles** (pending explicit safe loader if ever needed) | Documented / inoperative |
| `custom_css` | `white_label.bundle.js`, `white_label_web.bundle.js`, `white_label_spa.bundle.js` (sanitized against `</style>` breakout) | Implemented |
| `debug_logging` | `modules/config.js` (`debug()`) | Implemented |

### `App Branding Config`
| Field | Renderer / Consumer | Status |
| --- | --- | --- |
| `app_name`, `original_title`, `is_active` | `boot.py`, `api/apps.py`, `middleware.py`, `spa_overrides.js`, `logo_map.js` | Implemented & tested |
| `custom_title`, `custom_publisher`, `custom_description` | `boot.py` (`boot.app_data`), `api/apps.py` (`get_apps`), `middleware.py` (`<title>`), `brand_sync.py` | Implemented & tested |
| `custom_logo`, `custom_favicon` | `boot.py`, `api/apps.py`, `middleware.py`, `logo_map.js`, `spa_overrides.js`, `brand_sync.py` | Implemented & tested |
| `custom_home_route` | `boot.py`, `api/apps.py`, `ui_overrides.js` | Implemented |
| `hide_about`, `hide_help`, `hide_onboarding_tours`, `hide_setup_wizard` | `spa_overrides.js` via `isVisibilityHidden()` | Implemented & tested |
| `hide_module_in_apps_screen`, `hide_in_navbar` | `boot.py`, `api/apps.py`, `ui_overrides.js` | Implemented & tested |
| `text_replacements` | `modules/config.js`, `white_label_spa.bundle.js` | Implemented |
| `is_spa`, `spa_route_prefix`, `spa_inject_bundle` | `middleware.py`, `spa_overrides.js` | Implemented & tested |
| `spa_hide_*_selectors`, `spa_logo_replace_selectors` | `spa_overrides.js` with `isValidCssSelector()` guard | Implemented & tested |

## Verification Status

| Area | Status | Notes |
| --- | --- | --- |
| JSON validation across `white_label/` | **Verified** | Passed via `scripts/run-tests.ps1` |
| Python unit tests (`test_white_label_unit.py`) | **Verified** | 20/20 passed (menu filtering, server-rendered login/splash/private fallback, SPA manifest injection & title rewrite, print whitelist & no double-processing, `get_apps` override, HTML-safe text replacer, incoming email preservation, manifest MIME types) |
| JS ES module syntax checks | **Verified** | Passed via `node --input-type=module --check` |
| Playwright E2E regression suite (headless Chrome) | **Verified** | See live run output below; screenshots in `docs/white-label/screenshots/` |
| `bizsmith-image` local build context staging | **Verified** | `scripts/build-local.ps1 -NoBuild` passed |
| Full Docker image build + live Bench v16 integration (`bench run-tests`, real MariaDB/Redis, real `bench build` `assets.json`, real login/recovery/OTP/printview PDF HTTP tests, live CRM/Helpdesk Vue runtime) | **Blocked (Docker daemon offline on host)** | Kiri Docker daemon (`\\.\pipe\kiri`) is stopped on this Windows machine. Code, tests, and local Docker build script are ready to run once Docker is started. |
| Production deployment (`bizsmith.studiolite.in`) | **Intentionally not performed** | Unauthorized by prompt scope |

## Rollback

Both repositories are on local branch `fix/bizsmith-white-label` branched directly from baseline commits (`1777e2b` and `579327b`). `main` is untouched. To discard local edits, switch back to `main` (without deleting any site data).
