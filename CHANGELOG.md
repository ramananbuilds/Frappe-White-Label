# Changelog

All notable changes to this project will be documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Python package versions follow [PEP 440](https://peps.python.org/pep-0440/)
(for example, Git tag `v0.2.0-rc.1` maps to `__version__ = "0.2.0rc1"`).

## [Unreleased]

## [0.3.6] - 2026-12-30

Critical compatibility fix for Frappe Studio apps (including Helpdesk v16 `/help`
customer portal) and tablet `/desk` icon grid clipping.

### Fixed

- **Studio App `window.app_name` preservation (`white_label/boot.py`):**
  Stopped `update_website_context()` from overwriting `context["app_name"]` on
  Frappe Studio App pages (`app_pages`, `app_home`, or `doctype == "Studio App"`),
  which previously caused Helpdesk v16's `/help` and `/help/my-tickets` portal
  to query the wrong app key and render a client-side `404`.
- **Tablet Desktop grid clipping (`white_label/public/css/white_label.bundle.css`):**
  Added a scoped `@media (min-width: 571px) and (max-width: 960px)` rule so the
  Desktop icon grid reflows cleanly at `768×1024` without clipping left-edge icons.

## [0.3.5] - 2026-12-30

Patch release fixing the LMS "Getting started" onboarding panel heading leak
while keeping instructor-authored courses, lessons, quizzes, and certificates
strictly untouched.

### Fixed

- **LMS onboarding panel heading (`public/js/modules/spa_overrides.js`):**
  Added scoped `applySpaOnboardingLabels()` matching only exact leaf
  `"Welcome to Frappe Learning"` headings outside protected LMS content
  selectors (`.course-card`, `.course-description`, `.course-lesson-content`,
  `.quiz-question`, `article`, `table`, etc.), rewriting them to
  `"Welcome to <custom_title|Learning>"`.

## [0.3.4] - 2026-12-30

Patch release fixing the remaining non-semantic SPA brand-switcher label leak
inside Frappe Insights v3 (`UserDropdown.vue`).

### Fixed

- **Insights v3 sidebar brand label (`public/js/modules/spa_overrides.js`):**
  Extended `applySpaSidebarLabel()` to match standalone upstream brand labels
  inside `<button>` elements containing a managed brand logo (`img[alt='logo']`,
  `img[data-wl-managed]`, `.wl-brand-replacement-img`) even when the container
  has no `<aside>` or `.sidebar` ancestor (fixing Insights `UserDropdown.vue`
  `"Insights"` → configured `custom_title`).

## [0.3.3] - 2026-12-30

Patch release resolving visual acceptance defects found during multi-role
8-app internal-page testing (LMS card contrast, Insights sidebar brand label,
Raven onboarding title, and dynamic custom app titles in SPA text replacement).

### Fixed

- **Scoped link colour tokens (`public/js/modules/theme.js`):**
  Removed the unscoped `a { color: var(--wl-link, var(--wl-primary)); }` rule
  that bled brand primary colour onto dark-background LMS course thumbnails
  (`CourseCard.vue` `text-white` titles) and SPA sidebar navigation links.
  Restricted styling to `.text-primary`, `.wl-link`, `a.btn-link`, and
  `.form-control-static a.underline`.
- **Insights / SPA sidebar brand label (`public/js/modules/spa_overrides.js`):**
  Added scoped `applySpaSidebarLabel()` (skipped on chat/protected apps) to
  rewrite exact standalone upstream brand labels in sidebar/header chrome
  (such as `UserDropdown.vue` `"Insights"` → configured `custom_title`) without
  touching body copy, tables, queries, charts, or protected selectors.
- **Degenerate leading-separator SPA tab titles (`public/js/modules/spa_overrides.js`):**
  Normalized empty-prefix titles such as `"| Raven"` or `"| Brand"` emitted
  during onboarding/loading to the full formatted app title (`{app} · {brand}`).
- **Dynamic SPA app titles (`public/js/white_label_spa.bundle.js`):**
  Resolved configured `custom_title` from `config.apps[key]` for `"Frappe
  Insights"`, `"Frappe Raven"`, `"Frappe Helpdesk"`, `"Frappe CRM"`, etc.
  instead of hardcoding upstream names.
- **Customer-authored SPA content protection (`public/js/adapters/{helpdesk,crm,insights,lms}.js`):**
  Set `skip_global_text_replacer: true` and added list/table/editor protected
  selectors across Helpdesk, CRM, Insights, and LMS so customer-authored ticket
  subjects (e.g. `"ERPNext stock report question"`), CRM notes, SQL queries,
  and LMS course titles/lessons are never mutated by global body text rules
  while chrome titles, sidebar labels, logos, and menus remain branded.

## [0.3.2] - 2026-12-29

Patch release closing internal-page logo leaks inside Frappe Insights v3 and
HRMS, and rewriting trailing SPA page title suffixes on Vue router navigation.

### Fixed

- **Insights v3 internal page logo leak (`adapters/insights.js`, `spa_overrides.js`):**
  Matched the exact Vite-inlined `insights-logo-new.svg` (`118×118`) and
  `insights-logo-new-full.svg` (`171×38`) brand mark fingerprint (`#1C2925` / `#FFDE32`)
  regardless of parent container tag, fixing `WorkbookNavbar.vue` (`<router-link>` inside
  `<div>`), `GeneralSettings.vue`, `UpgradeStepView.vue`, and `LoginBox.vue` without
  matching unrelated UI icons or inline chart SVGs.
- **Insights login footer & trailing SPA title suffixes (`spa_overrides.js`):**
  Hidden `LoginBox.vue`'s bottom `<FrappeLogo viewBox="0 0 102 30">` when
  `hide_powered_by` is enabled, and replaced trailing upstream app suffixes such as
  `"Workbooks | Insights"` with the configured `custom_title` on load and route transitions.
- **HRMS inline SVG logo viewBoxes (`adapters/hrms.js`, `spa_overrides.js`):**
  Registered `FrappeHRLogo.vue` (`0 0 117 117`) and `FrappeHRLogoType.vue` (`0 0 116 30`)
  scoped to header/sidebar/login/setup containers.

## [0.3.1] - 2026-12-29

Patch release improving master horizontal navbar logo sharpness, sizing, and
alignment across Desktop and Mobile in light and dark modes.

### Fixed

- **Crisp HiDPI navbar & dark logos (`boot.py`, `utils/image_optimize.py`):**
  Generated `logo`, `navbar_logo`, and `dark_logo` derivatives using `kind="logo"`
  (`512px` max width, `square_pad=False`) instead of `kind="icon"` (`128px`),
  eliminating upscaled blurriness on wide horizontal logos.
- **Navbar logo sizing & exact `16px` left spacing (`ui_overrides.js`):**
  Defaulted Desktop height to `22px` (max width `120px`), Mobile height to `19px`
  (max width `110px`), `object-fit: contain`, vertical centering, preserved horizontal
  light/dark switching, and matched Frappe v16's `<div class="navbar-home">` so both
  Desktop and Mobile align at exact `16px` left spacing without altering native navbar height.

### Added

- **Configurable `navbar_logo_height` (`White Label Settings`):**
  Optional integer field (default `22px`, clamped `12–48px`) shipped in `as_payload()`.

## [0.3.0] - 2026-12-29

First stable `0.3.0` release adding modular multi-application adapters, automatic
per-site application discovery, explicit branding inheritance, portable ZIP
branding profiles, per-app PWA manifests, and live-verified 8-app fixes across
Frappe `version-15` and `version-16`.

### Fixed Since `0.3.0-rc.1`

- **Profile activation of untouched auto-discovered apps (`discovery.py`, `profiles.py`):**
  Recorded `STATE_DEFAULT` for `is_active=0` on newly discovered `App Branding Config`
  rows and allowed untouched empty stub rows to activate when applying a profile with
  `preserve_overrides=True`, while still preserving explicit `STATE_DISABLED` opt-outs.
- **Dark-mode navbar logo swap (`ui_overrides.js`):**
  Recognized `/files/wl-profiles/`, `/files/wl-cache/`, `.navbar-home img`, and
  `data-wl-managed` so switching between light and dark themes reliably swaps
  `navbar_logo` ↔ `dark_logo` even when Frappe rendered the raw `Navbar Settings.app_logo`.
- **Workspace sidebar icons (`ui_overrides.js`):**
  Used `resolveSquareIcon()` for `frappe.boot.app_data[].app_logo_url` so Frappe v16
  `28×28` sidebar `.header-logo` slots render crisp square icons instead of squishing
  wide horizontal wordmarks.
- **Mobile Desk header layout (`ui_overrides.js`):**
  Swapped `.desktop-header .navbar-home img` to the square icon on `<=640px` viewports
  and constrained max logo dimensions to eliminate overlap with the `"Desktop"` heading.
- **Insights v3 & LMS v16 logo replacement (`adapters/insights.js`, `adapters/lms.js`, `spa_overrides.js`):**
  Replaced Insights' Vite-inlined `data:image/svg+xml` `118×118` sidebar logo and LMS's
  inline `viewBox="0 0 80 79"` icon in both sidebar and onboarding card.
- **Customer-authored text protection (`adapters/shared.js`, `adapters/lms.js`):**
  Protected Desk form fields, child-table grid cells, list rows (`Link`, `Data`, `Text`,
  `.grid-body`, `.grid-row`, `.list-row-col`), and LMS course card descriptions
  (`.short-introduction`, `.course-card`, `.course-description`).
- **Per-app PWA manifest favicon (`www/manifest.py`):**
  Preferred `app_cfg.custom_favicon` over `global_favicon` for `/wl-manifest-<app>.json`.
- **Rollback fail-safe (`profiles.py`):**
  Refused file deletion on rollback if external `File` reference lookup fails and logged
  cleanup errors explicitly.

### Tests

- `128/128` standalone Python unit tests (`test_white_label_*.py`), `esbuild` JS
  regression suite (`ALL PASSED`), Ruff clean, GitHub CI green across `version-15`
  and `version-16`, plus live authenticated browser verification across 8 products
  (ERP, HR, CRM, Helpdesk, Insights, Raven, LMS, Lending).

## [0.3.0-rc.1] - 2026-12-29 (Prerelease)

Modular multi-application white-labelling release candidate supporting all major
Frappe ecosystem applications through declarative zero-import adapters, automatic
lifecycle discovery, explicit branding inheritance, and hardened portable profiles.

### Added

- **Modular Python & JS adapter registry (`white_label/adapters/`, `white_label/public/js/adapters/`):**
  Dedicated declarative adapters for `frappe`, `erpnext`, `hrms`, `crm`, `helpdesk`,
  `insights`, `raven`, `lms`, `lending`, `wiki`, and `telephony`, plus safe `generic`
  fallback and declarative `white_label_adapters` hook extension (no executable code).
- **Automatic site-scoped app discovery (`white_label/discovery.py`):**
  Reconciles `App Branding Config` on `after_app_install` and `after_app_uninstall`,
  applying saved pending profile defaults to newly installed/blank fields without
  overwriting explicit overrides or disabled (`0`) flags.
- **Explicit override provenance (`white_label/inheritance.py`):**
  Tracks `wl:branding_field_meta` states (`unconfigured`, `default`, `profile`,
  `override`, `disabled`, `cleared`) so explicit `0` and `""` survive profile upgrades.
- **Hardened portable branding profiles (`white_label/profiles.py`, `white_label/api/profiles.py`):**
  Self-contained deterministic ZIP export/import/validate/preview/apply/rollback
  with SHA-256 deduplication, magic-byte & dimension checks, duplicate/traversal/symlink
  rejection, unreferenced-file cleanup, subsequent-admin-edit preservation, and full
  `Branding Profiles` UI inside `White Label Settings`.
- **Per-app PWA manifests (`white_label/www/manifest.py`):**
  Explicit `/wl-manifest-<app>.json` routes for `crm`, `helpdesk`, `hrms`, `wiki`,
  `insights`, `raven` (preserving `share_target`), and `lms`, returning HTTP `404`
  for uninstalled applications.

### Fixed

- Resolved `email.py` early-exit guard missing `"powered by"` promotional footers.
- Fixed `profiles.py` forbidden-key regex false-positive on `description` and
  hardened rollback against mid-apply asset failure, suppressed exceptions, and
  overwriting subsequent administrator edits.
- Fixed `manifest.py` `_app_from_path()` reading `frappe.local.request.path` after
  Frappe `website_route_rules` rewrites `self.path` to `"manifest"`.
- Fixed Ruff `E402` import ordering in `white_label/utils/assets.py`.
- Enforced `isProtectedElement()` across all JS override consumers (protecting
  Insights SQL/CodeMirror editors, Raven chat/TipTap messages, LMS lessons &
  certificates, and Lending loan/audit DocTypes).

### Tests

- Added `white_label/tests/test_white_label_v030.py` and
  `white_label/tests/test_white_label_stage3a1.py` (`124/124` standalone Python,
  `128/128` real Frappe `v16.68.0` Bench tests, Ruff clean, JS regression `ALL PASSED`).

## [0.2.0] - 2026-12-29

First stable `0.2.0` release of the maintained multi-tenant Frappe v15 & v16
white-label application, promoted directly from verified prerelease
[`v0.2.0-rc.7`](https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.7)
with no functional code changes.

### Summary of Changes Since `1.0.0` (Upstream Baseline)

- **Multi-tenant branding & zero hardcoded identities:** Per-site settings,
  assets, cache keys, OTP issuer, browser title format, and `App Branding Config`
  overrides across Desk, portal/auth, email, print/PDF, PWA manifests, and
  standalone Vue SPAs (`/crm`, `/helpdesk`, `/hrms`, `/wiki-app`, `/drive`, `/g`,
  `/insights`, `/builder`, `/mail`, `/meet`, `/lms`).
- **Safe text & email content integrity:** Masks emails, URLs, and asset/file
  paths before branding replacement; protects attachments, signed/encrypted MIME
  subtrees, and customer-authored `Communication` bodies/subjects byte-for-byte;
  anchors boilerplate rewriting strictly to standalone lines while stripping
  generated `Sent via` / `Powered by` footers.
- **Dark mode, icons & mobile layout:** Scopes light polarity tokens to
  `:root:not([data-theme="dark"])`, enforces 5-tier square icon priority with
  exact `favicon_16` (`16×16`) / `favicon_32` (`32×32`) derivatives, strips
  upstream Apple splash links, and fixes mobile Desk icon grid overflow.
- **Self-hosted & Pilot compatibility:** Adds safe self-hosted `cloud_settings`
  guard, reversible `Navbar Settings.app_logo` and `System Settings.otp_issuer_name`
  management, optional `hide_flow_utility` toggle, non-falsifying setup-wizard
  handling, and documented Frappe Pilot optional-app Nginx regeneration guidance.
- **Full automated coverage:** Ruff lint, JSON & ES module syntax checks,
  `101/101` standalone Python tests (forward, reversed, and discovery),
  `esbuild` JS override regressions, and dual-branch Bench integration CI for
  both Frappe `version-15` and `version-16`.

## [0.2.0-rc.7] - 2026-12-29 (Prerelease)

Seventh release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release.**

### Fixed

- **Customer-authored email content integrity (`white_label/email.py`):**
  - Anchored boilerplate rewriting (`_STANDALONE_BOILERPLATE_RE`) to full standalone
    lines so customer prose containing phrases like `"Welcome to ERPNext"` or
    `"Reset your Frappe password"` is preserved verbatim.
  - Added `_is_customer_authored_email_queue(doc)` (`reference_doctype == "Communication"`
    or `doc.communication` set) so customer emails skip body/subject brand replacement
    while continuing to strip `Sent via` / `Powered by` footers and rewrite email logo
    and sender display name.
  - Tightened `_rewrite_generated_email_subject()` to reject quoted and mid-sentence
    customer subjects.
  - Removed unused `apply_replacements_html` import (clears Ruff `F401`).
- **Dark-mode token scoping (`white_label/public/js/modules/theme.js`):**
  Scoped light polarity tokens to `:root:not([data-theme="dark"])` so dark Desk,
  Form, and mobile views render true dark surfaces (`#171717`) while Light mode
  preserves configured light tokens.
- **Exact favicon derivatives (`white_label/utils/image_optimize.py`):**
  Added `favicon_16` (`16×16`) and `favicon_32` (`32×32`) raster outputs alongside
  existing icon sizes.

### Documentation

- **Frappe Pilot optional-app Nginx guidance (`README.md`):**
  Documented regenerating Pilot's Nginx configuration (`pilot.tasks.setup_nginx`)
  and restarting `<bench>-web.service` after CLI install/removal of optional apps
  (verified with Wiki `v3.7.0`), plus editable metadata refresh via `uv pip install --no-deps -e`.

### Tests

- Added `white_label/tests/test_white_label_rc7.py` covering customer prose
  preservation, `Communication`-backed email queue handling, dark-mode token
  scoping, and `favicon_16`/`favicon_32` derivatives; wired `test_white_label_rc6`
  and `test_white_label_rc7` explicitly into `.github/workflows/ci.yml`.

## [0.2.0-rc.6] - 2026-12-29 (Prerelease)

Sixth release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release.**

### Fixed

- **Safe text replacement (`white_label/utils/text_replacer.py`, `white_label/public/js/modules/text_replacer.js`):**
  Masks email addresses (`admin@frappe.invalid`), URLs (`https://example.com/frappe`),
  and `/assets/`, `/files/`, `/private/` paths before applying branding rules; HTML
  rewriter now also skips `<input>`, `<textarea>`, `<select>`, `<option>`,
  `contenteditable`, `data-wl-skip`, and `data-wl-legal` blocks.
- **Complete promotional footer removal (`white_label/email.py`, `white_label/print_overrides.py`):**
  Strips standalone generated `Sent via Frappe/ERPNext` and `Powered by Frappe/ERPNext`
  clauses *before* generic text replacement so they disappear cleanly instead of turning
  into `"Sent via <Brand>"` / `"Powered by <Brand>"`, while preserving customer prose
  and byte-for-byte attachments.
- **Upstream Apple splash removal (`white_label/middleware.py`):**
  Strips upstream `apple-touch-startup-image` `<link>` tags pointing at
  `/assets/(helpdesk|crm|hrms|wiki|frappe)/**/manifest/apple-splash-*` while keeping
  custom user-supplied startup links and respecting `disabled_spa_apps`.
- **Responsive mobile Desktop icon grid (`white_label/public/css/white_label.bundle.css`):**
  Eliminates horizontal overflow on `320px`-`570px` mobile screens where Frappe v16's
  fixed `117px` 3-column grid exceeded `354px` (`390px` viewport).

### Added

- **Optional `hide_flow_utility` toggle (`White Label Settings`, default `0`):**
  Allows operators to hide Frappe v16's Flow (`Ctrl+I`) utility button in Desk and CRM
  sidebars when Flow is not enabled for customers.

### Tests

- Added `white_label/tests/test_white_label_rc6.py` and JS masking assertions in
  `white_label/tests/test_js_overrides.mjs`.

## [0.2.0-rc.5] - 2026-12-29 (Prerelease)

Fifth release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release.**

### Fixed

- **Print / PDF logo fallback (`white_label/print_overrides.py`):** `_print_logo_url()`
  now falls back from `print_logo` to `global_logo` when `print_logo` is blank,
  matching `email.py` and `as_payload()`.
- **Theme teardown on disable (`white_label/public/js/modules/theme.js`):**
  Adds `cleanupTheme()` removing `#wl-theme-style` and `link[data-wl="font"]`
  when theme or White Label is disabled.

### Tests

- Adds `white_label/tests/test_white_label_rc5.py` exercising all 109
  functional fields across all 4 DocTypes plus `print_logo` fallback and
  disabled reversion.
- Adds `cleanupTheme()` assertion to `white_label/tests/test_js_overrides.mjs`.
- Wires `test_white_label_rc5` explicitly into `.github/workflows/ci.yml`.

## [0.2.0-rc.4] - 2026-12-28 (Prerelease)

Fourth release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release** until staging-only checks pass.

### Fixed

- **Self-hosted Pilot billing HTTP 417 guard (`white_label/boot.py`):** Suppresses
  `cloud_settings.enabled` on non-FC sites when `provider=frappe_cloud`,
  `account_url` is unset, and `server_url` is a local/loopback/RFC1918/placeholder
  endpoint (e.g. `http://pilot-admin.local`). Preserves genuine Frappe Cloud sites,
  custom providers, embeds with `account_url`, and explicit
  `site_config.white_label_allow_cloud_settings: 1` opt-in.
- **Desktop Icon identification & teardown (`ui_overrides.js`):** Extends
  `resolveDeskIconAppKey()` to check `original_title`, `boot.apps_data.apps`, and
  canonical app-label fallbacks while preserving custom uploaded URLs; removes
  injected `style[data-wl]` elements cleanly in `cleanupUiOverrides()`.
- **Settings audit fixes (`Stage 2E.1`):**
  - Wires `extra_app_include_js` and `extra_app_include_css` via deduplicated,
    URL-validated `installExtraAssets()` in `white_label.bundle.js` and
    `white_label_web.bundle.js`.
  - Applies `hide_powered_by` CSS on Login/Portal pages in `white_label_web.bundle.js`.
  - Optimizes `login_logo`, `navbar_logo`, `dark_logo`, `email_logo`, and
    `print_logo` derivatives with preserved aspect ratio (`square_pad=False`).
  - Expands `svg_under_files` warnings to all 11 image fields and adds
    `private_files` warnings in `as_payload()` and `diagnose()`.
  - Adds non-destructive `validate()` on `WhiteLabelSettings` and
    `AppBrandingConfig` (unsafe URL schemes, invalid regexes, SPA route prefixes,
    non-blocking SVG/private-file warnings).
- **Admin usability:** Adds `white_label_settings.js` (Tools menu: Diagnostics,
  Sync Installed Apps, Refresh Image Cache, Clear Branding Cache + live asset
  warning banners) and `app_branding_config.js` (icon guidance + warning banner).
- **Tests & CI:** Adds `test_white_label_stage2e.py`, updates
  `test_white_label_rc2.py` and `test_js_overrides.mjs`, and runs both `rc2` and
  `stage2e` modules explicitly in `.github/workflows/ci.yml`.

## [0.2.0-rc.3] - 2026-12-28 (Prerelease)

Third release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release** until staging-only checks pass.

### Fixed

- Preserved distinct per-app Desk icons on Frappe v16 (`ui_overrides.js`):
  added `resolveDeskIconAppKey()` resolving Frappe v16 `desktop_icons_item.html`
  attributes (`data-app` → `data-logo`/`src` → `data-id` → `boot.app_data`), and
  stopped overwriting already-resolved custom non-upstream image URLs with a
  generic monogram when `appKey` is unknown.
- Hidden Frappe CRM Dashboard's upstream `"Install Insights"` upsell button
  (`spa_overrides.js:scrubDashboardPromotions()`) when
  `hide_promotional_integrations !== false`, preserving `Refresh`, `Edit`, and
  explicit opt-out.
- Added runtime JS regression assertions for both fixes in
  `white_label/tests/test_js_overrides.mjs`.

## [0.2.0-rc.2] - 2026-12-28 (Prerelease)

Second release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release** until staging-only checks pass.

### Added

- Per-app dynamic tenant PWA manifests at `/wl-manifest-crm.json`,
  `/wl-manifest-helpdesk.json`, `/wl-manifest-hrms.json`, and
  `/wl-manifest-wiki.json` (also supported via `?app=<name>` on the whitelist
  endpoint) with distinct `id`, `start_url`, `scope`, `Vary: Host`,
  `Cache-Control: no-cache, must-revalidate`, and `App Branding Config`
  title/icon overrides.
- Regression suite `white_label/tests/test_white_label_rc2.py` covering
  per-app manifest isolation, reversed/quoted/whitespace/duplicate link
  rewrites, HTML comments, `<script>`, `<style>`, `<template>`, escaped HTML
  examples, and Frappe Cloud billing guard behavior.

### Changed

- Hardened `_rewrite_manifest_links()` in `white_label/middleware.py` with a
  single-pass HTML tokenizer that skips HTML comments, `<script>`, `<style>`,
  `<template>` blocks, and escaped HTML while collapsing duplicate active
  `<link rel="manifest">` tags into exactly one branded link.
- Suppressed `bootinfo.cloud_settings.enabled` on self-hosted sites when
  `is_fc_site` is falsy **and** either `server_url` targets
  `frappecloud.com`/`frappe.io` or no Pilot embed `bundle` is configured,
  preserving legitimate Pilot Cloud Settings embeds.

## [0.2.0-rc.1] - 2026-12-28 (Prerelease)

First release candidate for multi-tenant Frappe v15 & v16 white-label branding.
**Not marked as a stable production release** until staging-only checks pass.

### Added

- Expanded `White Label Settings` with optional fields: `product_name`,
  `company_name`, `browser_title_format`, `docs_url`, `website_url`,
  `secondary_color`, `square_icon`, `dark_logo`, `login_logo`, `navbar_logo`,
  `pwa_icon`, `email_logo`, `print_logo`, `hide_promotional_integrations`, and
  `allow_telemetry_prompts` (backward-compatible, zero hardcoded customer names).
- Strict 5-tier square icon priority across Python (`boot.py`, `api/apps.py`)
  and JS (`logo_map.js`, `ui_overrides.js`, `spa_overrides.js`):
  app icon → `square_icon` → `pwa_icon` → generated neutral SVG monogram →
  neutral bundled fallback (never distorts wide horizontal logos).
- Dark mode `themeObserver` swapping navbar logos automatically to `dark_logo`.
- Read-only `white_label.api.apps.diagnose()` endpoint (System Manager only)
  reporting SPA adapter coverage, `disabled_spa_apps`, OTP issuer, and
  `/files/*.svg` warnings.
- Wiki v3.7.0 support: `/wiki-app` SPA prefix, upstream logo/favicon
  replacement on `/wiki-app` and `/docs/*`, and selective rebranding of only
  untouched auto-seeded demo welcome pages on install, migrate, and settings
  save (customer-edited content is never modified).
- Image derivative generator supporting `16, 32, 48, 64, 128, 192, 512` px
  outputs with transparent aspect-ratio-preserving square padding.
- Shared idempotent test stub (`white_label/tests/_frappe_stub.py`),
  standalone regression suites (`test_white_label_phase3*.py`), runtime JS
  override assertions (`test_js_overrides.mjs` via `esbuild@0.25.0`), and a
  dual-branch GitHub Actions CI matrix (`version-15` and `version-16`).

### Changed

- Relabeled `hide_setup_wizard` to **Suppress Post-Setup Prompts**; removed all
  `setup_complete = 1` falsification and `frappe.setup.show` overrides to
  eliminate `/desk` ↔ `setup-wizard` redirect loops while keeping
  `hide_onboarding_tours` independent.
- Restricted email MIME rewriting (`_transform_mime_part()`) strictly to
  intended outgoing body parts — protects text, HTML, binary, inline
  (`Content-ID`), named, embedded (`message/rfc822`), and
  `multipart/signed`/`encrypted`/`report` subtrees byte-for-byte.
- Moved quoted-printable `email_logo` replacement inside MIME decoding and
  added brand-derived defaults in `text_replacer.py` (explicitly disabled rows
  still take precedence).
- Managed `Navbar Settings.app_logo` and `System Settings.otp_issuer_name`
  reversibly via `wl:prev_*` / `wl:managed_*` defaults so disabling or
  uninstalling restores originals without overwriting manual admin overrides.
- Fixed `white_label_web.bundle.js` overwriting server-rendered `login_logo`.
- Enforced `frappe.only_for("System Manager")` on `sync_installed_apps()`.
- Added opt-out-aware one-time migration (`wl:promo_explicit_opt_out`) for
  `hide_promotional_integrations`.

### Fixed

- CRM `/crm/setup` promotional card hiding (`Frappe MailAPI key` concatenated
  button label).
- Helpdesk `/helpdesk/setup` inline `HDLogo` replacement while preserving
  customer uploads and keeping telemetry consent opt-in honest.
- Desktop icon sizing (`48×48px`), 2-line wrapped labels, and configurable
  `"Framework"` display title via `App Branding Config`.
- Python `unittest discover` order-dependent mock pollution.

## [1.0.0] - 2026-05-23 (Original Upstream Baseline)

Initial public release from upstream [`whoisshahab/Frappe-White-Label`](https://github.com/whoisshahab/Frappe-White-Label).
(Note: this fork tracks its Python package version via PEP 440 starting at `0.2.0rc1` / tag `v0.2.0-rc.1`.)

[Unreleased]: https://github.com/ramananbuilds/Frappe-White-Label/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0
[0.2.0-rc.7]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.7
[0.2.0-rc.6]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.6
[0.2.0-rc.5]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.5
[0.2.0-rc.4]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.4
[0.2.0-rc.3]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.3
[0.2.0-rc.2]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.2
[0.2.0-rc.1]: https://github.com/ramananbuilds/Frappe-White-Label/releases/tag/v0.2.0-rc.1
[1.0.0]: https://github.com/whoisshahab/Frappe-White-Label/releases/tag/v1.0.0
