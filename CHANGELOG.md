# Changelog

All notable changes to this project will be documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-05-23

Initial public release.

### Added

- `White Label Settings` (Single DocType) with global brand name, logos,
  favicon, splash, support contact, visibility toggles, URL policy, text
  policy, theme tokens, and advanced CSS/JS injection slots.
- `App Branding Config` DocType (one row per installed app) with custom
  title, publisher, description, logo, favicon, home route, visibility
  flags, and a per-app text replacement table.
- SPA injection via `after_request` for `/crm`, `/helpdesk`, `/drive`,
  `/g`, `/insights`, `/builder`, `/mail`, `/meet`, `/lms`. Selector
  defaults seeded per app.
- Live DOM text rewrite (TreeWalker + MutationObserver), attribute scan,
  `<title>` and `<meta>` updates.
- URL policy that blocks, removes or redirects anchors, captures click
  events, and wraps `window.open`. Defaults strip `frappe.io`,
  `erpnext.com`, `docs.erpnext.com`, `discuss.frappe.io`,
  `github.com/frappe`, and social handles.
- Theme tokens (colours, fonts, radius, shadow, navbar/sidebar geometry)
  mapped onto Frappe's CSS variables so component-specific knowledge
  is not required.
- Server-side coverage: outgoing emails (`Email Queue` and
  `Communication` `before_insert` hooks), generated PDFs (wrapper around
  `frappe.utils.pdf.get_pdf`), print preview HTML, OTP issuer name sync,
  dynamic `/manifest.json` for PWA installs.
- First-paint fix: server-side mutation of `bootinfo.app_data`,
  `bootinfo.navbar_settings.app_logo`, `bootinfo.setup_complete` and
  `bootinfo.onboarding_tours`.
- Unit tests for the text replacer, SPA middleware and apps sync.
- GitHub Actions workflow (lint, JSON validation, JS syntax, Frappe test
  run).

[Unreleased]: https://github.com/whoisshahab/Frappe-White-Label/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/whoisshahab/Frappe-White-Label/releases/tag/v1.0.0
