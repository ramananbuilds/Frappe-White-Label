# Configuration

Two DocTypes drive everything: `White Label Settings` for globals,
`App Branding Config` for per-app overrides.

## White Label Settings

Single DocType at `/app/white-label-settings`.

### Master

- **White Label Enabled** - master kill switch. When off, no overrides
  are applied anywhere.
- **Brand Name** - default replacement for "Frappe" and "ERPNext" in
  rewrites that don't specify a replacement, and the name used by the
  About dialog, PWA manifest and OTP issuer.
- **Tagline**, **Support Email**, **Support URL** - shown in the
  custom About dialog.

### Global Assets

- **Global Logo** - used as fallback for any app that has no custom
  logo, and as the PWA manifest icon.
- **Global Favicon** - shipped to the client and used by the PWA
  manifest.
- **Splash Image**, **Login Background** - cosmetic.

### Global Visibility Controls

Toggles for About dialog, Help menu, Setup Wizard, Onboarding Tours,
Keyboard Shortcuts, "Powered by" footer, Release Notes. Each is a single
boolean; on means hide.

### URL & Link Policy

- **Enforce URL Policy** - master switch for the link blocker.
- **Blocked URL Patterns** - child table. Columns:
  - *Pattern*: the host or substring or regex
  - *Match Type*: `contains`, `host`, `regex`
  - *Action*: `remove` (strip the anchor), `block` (disable the click)
    or `redirect` (rewrite href to *Redirect To*)
  - *Enabled*: per-row switch
  - *Note*: free-form label

### Global Text Replacements

- **Enable Text Replacement** - master switch.
- **Scan Text Nodes** / **Scan Attributes** / **Scan `<title>` and
  `<meta>`** - controls the scope of the DOM walker.
- **Global Text Replacements** - child table. Columns:
  - *Find*: literal string or regex
  - *Replace With*: optional. Blank means delete the match.
  - *Case Sensitive*, *Whole Word Only*, *Is Regex*: per-row flags
  - *Enabled*: per-row switch

### Theme - Colors

Tokens are emitted as `--wl-*` CSS variables on `:root`, and a curated
set are aliased to Frappe's own variables so component-level styles pick
them up automatically. Leave a field blank to fall back to Frappe's
default.

| Field | CSS variable | Aliased to |
| --- | --- | --- |
| Primary Color | `--wl-primary` | `--primary`, `--primary-color`, `--btn-primary-bg` |
| Text Color | `--wl-text` | `--text-color` |
| Link Color | `--wl-link` | `--link-color` |
| Background | `--wl-bg` | `--bg-color`, `--gray-50` |
| Surface | `--wl-surface` | `--card-bg`, `--fg-color` |
| Border | `--wl-border` | `--border-color`, `--gray-200` |
| Muted Text | `--wl-muted` | `--text-muted`, `--gray-500` |
| Navbar Background | `--wl-navbar-bg` | `--navbar-bg` |
| Sidebar Background | `--wl-sidebar-bg` | `--sidebar-bg` |
| Success / Warning / Danger / Info | `--wl-success` etc. | `--green-500`, `--yellow-500`, `--red-500`, `--blue-500` |

### Typography

- **Body Font Stack** - CSS font-family value.
- **Heading Font Stack** - applied to `h1..h6`.
- **Monospace Font Stack** - applied to `code`, `pre`, `kbd`, `samp`.
- **Base Font Size** - e.g. `14px`, `0.95rem`.
- **Heading Weight** - e.g. `600`.
- **Font Import URL** - any stylesheet URL that defines `@font-face`.
  Use the standard Google Fonts URL for example.

### Shape & Layout

- **Border Radius** - applied to `.btn`, `.form-control`, `.card`,
  `.modal-content`, inputs.
- **Card Shadow** - full `box-shadow` value applied to cards, widgets,
  modals, dropdowns.
- **Navbar Height** - applied to `.navbar` and `header.navbar`.
- **Sidebar Width** - applied to the layout side section.

### Advanced - Extra CSS Variables

A `Code` field. Put `--my-token: 12px;` declarations one per line.
Appended to `:root`. Use this for variables not on the form above.

### Server-Side Branding

- **Apply To Outgoing Emails** - runs replacements on
  `Email Queue.before_insert` and `Communication.before_insert`.
- **Apply To Generated PDFs** - HTML passes through the rewrite path
  before wkhtmltopdf converts it.
- **Sync OTP Issuer Name** - on save, pushes Brand Name into
  `System Settings.otp_issuer_name`. Visible on 2FA QR codes.
- **Serve Dynamic PWA Manifest** - replaces the default
  `/manifest.json`.

### Advanced

- **Extra JS URLs** / **Extra CSS URLs** - one per line. Loaded after
  the white-label bundles.
- **Custom CSS** - inline stylesheet injected globally.
- **Debug Logging** - logs config events to the browser console.

## App Branding Config

Auto-populated by `sync_installed_apps`. One row per installed app, keyed
on the app's module name.

### App Identity

- **App Name (technical)** - read-only, internal module name.
- **Original Title** - read-only, scraped from the app's `hooks.py`.
- **Apply Branding** - per-app master switch. Required for any override
  on this row to take effect.

### Branding

- **Custom Title**, **Custom Publisher**, **Custom Description** -
  override the app's identity in the apps switcher and apps screen.
- **Custom Logo**, **Custom Favicon** - override the global asset.
- **Custom Home Route** - where the app icon click takes the user.

### Visibility Controls

Per-app overrides for About, Help, Setup Wizard, Onboarding, plus:

- **Hide From Apps Screen** - the app disappears from the main apps
  grid.
- **Hide From Navbar Switcher** - the app disappears from the navbar
  app switcher dropdown.

### App-Specific Text Replacements

Same child table as the global one. These are layered on top of the
global rules and only run when the user is inside this app.

### SPA Settings

Only relevant for apps with a standalone frontend.

- **This App Is a SPA**
- **SPA Route Prefix** - the URL path where the SPA mounts. The
  response middleware injects the white-label bundle on this prefix
  and everything below it.
- **Inject White Label Bundle** - per-app toggle.

### SPA Selectors

CSS selectors, one per line.

- **About - Selectors to Hide**
- **Help - Selectors to Hide**
- **Onboarding / Tours - Selectors to Hide**
- **Extra Selectors to Hide** - for "Powered by" badges, vendor links
  in footers, etc.
- **Logo - Selectors to Replace** - `<img>` selectors whose `src` will
  be replaced with the configured Custom Logo (or the global logo).

## Cache

The merged payload is cached in Redis under `white_label:bootinfo` for
five minutes. Saving any of the four DocTypes clears it. `bench
clear-cache` clears everything.

## What gets saved where

| Concern | Where |
| --- | --- |
| Brand name, theme tokens, URL policy, global rewrites | `White Label Settings` |
| Per-app title / logo / SPA selectors / per-app rewrites | `App Branding Config` row for that app |
| Custom CSS larger than a few rules | `Custom CSS` field on `White Label Settings` or a separate CSS file referenced via Extra CSS URLs |
| OTP issuer name | `System Settings.otp_issuer_name` (auto-synced from Brand Name) |
| PWA manifest icons | `White Label Settings.global_logo` and `global_favicon` |
