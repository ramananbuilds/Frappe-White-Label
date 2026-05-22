# Architecture

The app sits on top of Frappe's hook system. There is no monkey-patching
of Frappe itself except for two function wrappers that delegate to the
originals (PDF generation and print preview HTML).

## Data model

```
White Label Settings  (Single)
  global_text_replacements -> Branding Text Replacement[]
  blocked_url_patterns     -> Blocked URL Pattern[]

App Branding Config  (one row per installed app)
  text_replacements        -> Branding Text Replacement[]
```

`Branding Text Replacement` and `Blocked URL Pattern` are child tables.
They are reused across both parents so the same rule format works
everywhere.

## Payload assembly

`white_label.boot._build_payload()` produces a single dict that contains
everything the client and the server need. It is cached in Redis under
`white_label:bootinfo` with a five-minute TTL.

```
{
  enabled, brand_name, tagline, support_email, support_url,
  assets:      { logo, favicon, splash, login_background },
  visibility:  { hide_about_dialog, hide_help_menu, ... },
  url_policy:  { enabled, patterns: [...] },
  text_policy: { enabled, replacements: [...], scan_* },
  theme:       { enabled, vars: { --wl-*: ... }, font_import_url, extra_css_variables },
  apps:        { app_name: { custom_title, custom_logo, ..., spa: {...}, text_replacements: [...] } },
  installed_apps: ["frappe", "erpnext", ...],
  advanced:    { extra_js, extra_css, custom_css, debug_logging }
}
```

Saving any of the contributing DocTypes deletes the cache key.

## Server-side surfaces

| Hook | Module | Effect |
| --- | --- | --- |
| `extend_bootinfo` | `boot.py` | Attaches the payload to `bootinfo.white_label`. Mutates `bootinfo.app_data[]`, `bootinfo.navbar_settings.app_logo`, `bootinfo.setup_complete`, `bootinfo.onboarding_tours` so the Desk first paint matches. |
| `update_website_context` | `boot.py` | Same payload on `context.white_label` and sets `brand_html`, `brand_image`, `favicon` for portal templates. |
| `after_request` | `middleware.py` | Matches the request path against registered SPA prefixes. If matched and the response is HTML, injects an inline theme `<style>`, the SPA prefix global, the SPA bundle and the bundle CSS before `</body>`. Idempotent via `INJECTION_MARKER`. |
| `before_request` | `print_overrides.py` | Idempotent installer. Wraps `frappe.utils.pdf.get_pdf` and `frappe.www.printview.get_html_and_style` to run text rewrites before PDF generation or HTML preview. |
| `doc_events.Email Queue.before_insert` | `email.py` | Rewrites subject, body and sender display name on every outgoing email. |
| `doc_events.Communication.before_insert` | `email.py` | Same for stored Communications. |
| `website_route_rules` | `hooks.py` | Routes `/manifest.json` to `www/manifest.py`. |
| `after_install`, `after_migrate`, `scheduler_events.daily` | `install.py`, `api/apps.py` | Reconcile `App Branding Config` rows with `frappe.get_installed_apps()`. Apply SPA defaults to blank fields only. |

## Client-side surfaces

Three bundles, all built by Frappe's standard esbuild via the
`*.bundle.js` naming convention in `public/js/`.

| Bundle | Loaded by | Where it runs |
| --- | --- | --- |
| `white_label.bundle.js` | `app_include_js` | The Desk (`/app/*`) |
| `white_label_web.bundle.js` | `web_include_js` | Portal and website pages |
| `white_label_spa.bundle.js` | `after_request` injection | SPA route prefixes (`/crm`, `/helpdesk`, ...) |

Each entry imports the same modules:

- `config.js` reads `frappe.boot.white_label` if available, otherwise
  fetches `/api/method/white_label.api.branding.get_config`. Merges
  global rules with the current app's rules.
- `theme.js` builds a `:root { --wl-*: ... }` block and aliases the
  tokens onto Frappe's variables, then writes component overrides for
  navbar, sidebar, buttons, radius and shadow.
- `text_replacer.js` walks the DOM (`TreeWalker` for text nodes,
  attribute scan for `title` / `alt` / `placeholder` / `aria-label` /
  `data-original-title`), and re-runs on mutations.
- `link_blocker.js` rewrites existing anchors, handles clicks in
  capture phase, and wraps `window.open`.
- `ui_overrides.js` is Desk-specific: hides About / Help / Tours,
  overrides `frappe.ui.toolbar.show_about`, swaps logos in the navbar
  and apps screen.
- `spa_overrides.js` is SPA-specific: hides components by CSS selector,
  removes them on mount, swaps `<img src>` for configured logos. The
  bundle re-applies these on `pushState` and `popstate` so client-side
  navigation doesn't bypass them.

## Why this layering

Three reasons one config drives multiple surfaces.

1. The Desk has `frappe.boot` and a stable DOM, so the Desk bundle can
   do precise overrides at known points (`frappe.ui.toolbar.show_about`,
   `bootinfo.app_data`).
2. SPAs do not have `frappe.boot` and rerender on navigation. They need
   the rules in a form that survives client-side routing, plus selectors
   tuned to each SPA's Vue tree.
3. Server-side surfaces (emails, PDFs, the PWA manifest) need the same
   text rules but cannot run JavaScript. The same `apply_replacements`
   function is shared via `utils/text_replacer.py`.

## Failure mode

The Desk must keep loading if the branding layer fails. Every entry
point in `boot.py` and `middleware.py` is wrapped in `try / except`,
logs to Frappe's error log, and returns an empty payload or the
unchanged response. The client treats `{enabled: false}` as "do nothing"
and goes back to the vendor default.
