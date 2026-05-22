# White Label

A Frappe app for rebranding Frappe and ERPNext. Per-app settings, theme tokens,
text rewrites, link blocking, and works inside the Desk, the portal and the
standalone Vue SPAs (CRM, Helpdesk, Drive, Gameplan, Insights, Builder, Mail,
Meet, LMS).

## Why this exists

We kept finding ourselves grepping through `frappe/`, `erpnext/` and various
SPA frontends to strip the vendor name out of a deployment. Customer asks for
their logo in the navbar, the next one wants the "About" dialog gone, then
links to `frappe.io` to disappear. Doing it by hand is fragile and survives
exactly one `bench update`.

This app puts all of that behind a settings UI. One DocType for global
settings, one row per installed app for per-app overrides. No core patching.

## What it does

**Branding**

- App name, logo, favicon, publisher, description, home route - per installed app
- Global brand name, tagline, support contact
- Global logo and favicon as fallback

**Theme**

- Primary / text / link / background / surface / border colour tokens
- Navbar and sidebar background and text colours
- Status colours (success / warning / danger / info)
- Body, heading and monospace font stacks
- Base font size, heading weight, border radius, card shadow
- Navbar height, sidebar width
- Google Fonts import URL
- Free-form `--var: value` declarations for the long tail

**Visibility**

- Hide About dialog, Help menu, Keyboard Shortcuts, Release Notes
- Hide Setup Wizard, Onboarding Tours
- Hide "Powered by" footer
- Per-app: hide from Apps screen, hide from navbar switcher

**Text rewrite**

- Find / Replace pairs, plain or regex, case sensitive, whole word
- Runs over DOM text nodes, attributes (`title`, `alt`, `placeholder`,
  `aria-label`, `data-original-title`), `<title>`, `<meta>` and HTML emails
- Per-app rules layered on top of global rules
- Default rules strip "Frappe", "ERPNext", "Frappe Framework"

**URL policy**

- Patterns block, remove, or redirect outbound links
- Defaults cover `frappe.io`, `erpnext.com`, `docs.erpnext.com`,
  `discuss.frappe.io`, `github.com/frappe`, and the various social handles
- Acts on rendered anchors, click events (capture phase) and `window.open`

**SPA coverage**

- HTML response middleware injects a bundle on configured route prefixes
- Ships defaults for `/crm`, `/helpdesk`, `/drive`, `/g`, `/insights`,
  `/builder`, `/mail`, `/meet`, `/lms`
- Re-applies on `pushState` / `popstate` so client-side navigation can't
  miss it

**Server-side surfaces**

- Outgoing emails (subject, body, sender display name)
- Generated PDFs (HTML run through replacements before wkhtmltopdf)
- Print preview HTML
- OTP issuer name on 2FA QR codes
- `/manifest.json` for PWA installs

## Install

```bash
cd ~/frappe-bench
bench get-app white_label https://github.com/whoisshahab/Frappe-White-Label
bench --site <site> install-app white_label
bench build --app white_label
bench --site <site> clear-cache
bench restart
```

That's the whole setup. The install hook seeds default text rules and URL
patterns. A row is created for every installed app, with sensible SPA
defaults for the apps that ship a separate frontend.

## Configure

1. Open `White Label Settings`. Set Brand Name, upload logos, pick colours
   and fonts.
2. Open the `App Branding Config` list. You'll see one row per installed
   app. Open the apps you want to override, set custom title / logo /
   visibility flags, save.
3. Saving any settings doc clears the 5 minute payload cache. The next page
   load reflects the changes.

## How it works

```
DocTypes
  White Label Settings         - global, theme, URL policy, defaults
  App Branding Config          - per app, optional SPA overrides
  Branding Text Replacement    - child table (find/replace pairs)
  Blocked URL Pattern          - child table (host/regex patterns)

Server
  boot.py                      - extend_bootinfo, mutates app_data + navbar
  middleware.py                - after_request, injects SPA bundle + theme
  email.py                     - doc_events on Email Queue + Communication
  print_overrides.py           - wraps frappe.utils.pdf.get_pdf
  www/manifest.py              - dynamic /manifest.json
  utils/text_replacer.py       - shared rule compiler

Client
  white_label.bundle.js        - desk
  white_label_web.bundle.js    - portal / website
  white_label_spa.bundle.js    - injected into SPAs
  modules/
    text_replacer.js           - TreeWalker + MutationObserver
    link_blocker.js            - anchors + click capture + window.open
    ui_overrides.js            - About / Help / Tours / logos
    spa_overrides.js           - hide-by-selector + logo swap
    theme.js                   - CSS variables on :root
    config.js                  - payload + per-app rule merge
```

For the longer version see [docs/architecture.md](docs/architecture.md).

## Status

Frappe v15 and v16. Tested with ERPNext v15, HRMS, Lending, India
Compliance, Payments, Print Designer, CRM v2, Helpdesk v2, Drive, Gameplan,
Insights, Builder.

The app fails open. If reading the settings throws, the client gets
`{enabled: false}` and the Desk loads exactly as if this app were not
installed. There is no production fail mode where the Desk becomes
unreachable because branding broke.

Native mobile apps (Frappe HR mobile, Drive mobile) are out of scope.
They have no DOM to manipulate.

## Author

Shahab Alam &middot; <whoisshahab@gmail.com> &middot;
[github.com/whoisshahab](https://github.com/whoisshahab)

## License

MIT. See [license.txt](license.txt).

## Contributing

PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and
[docs/development.md](docs/development.md).
