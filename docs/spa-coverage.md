# SPA coverage

Frappe's first-party SPAs ship their own HTML and don't extend the
website base template. That means `web_include_js` doesn't reach them.
We inject the white-label bundle via the `after_request` hook, matching
the request path against the SPA route prefix configured on each
`App Branding Config` row.

## What ships out of the box

| App | Module | Route | Defaults seeded |
| --- | --- | --- | --- |
| Frappe CRM | `crm` | `/crm` | yes |
| Frappe Helpdesk | `helpdesk` | `/helpdesk` | yes |
| Frappe Drive | `drive` | `/drive` | yes |
| Gameplan | `gameplan` | `/g` | yes |
| Frappe Insights | `insights` | `/insights` | yes |
| Frappe Builder | `builder` | `/builder` | yes |
| Frappe Mail | `mail` | `/mail` | yes |
| Frappe Meet | `meet` | `/meet` | yes |
| Frappe LMS | `lms` | `/lms` | yes |

Defaults live in `white_label/spa_defaults.py`. They are applied to
`App Branding Config` rows only for blank fields, so editing a row in
the UI is never overwritten.

## What "covered" means

Once the bundle is injected, the SPA gets:

1. **Theme**. An inline `<style>` block applies the configured
   `--wl-*` CSS variables to `:root` before the SPA renders.
2. **Text rewriting**. Same engine as the Desk: TreeWalker on text
   nodes, attribute scan, `<title>` and `<meta>` rewriting,
   MutationObserver to keep up with Vue rerenders.
3. **Link policy**. Same engine: rewrites anchors, captures clicks,
   wraps `window.open`.
4. **Selector hiding**. About / Help / Onboarding components by CSS
   selector, with aggressive removal so the modal backdrop also goes
   away.
5. **Logo replacement**. `<img>` selectors get their `src` rewritten
   to the configured custom or global logo.

## Adding a new SPA (without editing code)

This is a configuration change, not a code change.

1. Make sure the app is installed and visible in
   `App Branding Config`.
2. Open its row. Tick **This App Is a SPA**.
3. Set **SPA Route Prefix** to the path where the SPA mounts. The
   middleware matches `prefix == path` or `path.startswith(prefix + "/")`,
   so put `/foo` not `/foo/*`.
4. Tick **Inject White Label Bundle**.
5. Save. The middleware will start injecting the bundle on the next
   request to that route.

To hide vendor UI inside the SPA, fill in the **SPA Selectors** fields.
You can find selectors by opening the SPA, opening DevTools, and
right-clicking the offending element. Each field accepts one selector
per line and `display: none` rules are generated automatically. The
selector also drives an aggressive removal pass on the same element so
modal backdrops disappear with their dialogs.

## Idempotency

The middleware writes an HTML comment marker before injection. If the
marker is already present in the body, the middleware returns without
mutation. That makes it safe to fire twice (which Frappe never does,
but we want the cheap guarantee).

## Limits

- The SPA bundle fetches `/api/method/white_label.api.branding.get_config`
  with `credentials: "same-origin"` and no CSRF token. The endpoint is
  whitelisted with `allow_guest=True` because it only ships branding
  data. If you customise it to include private fields, you must add
  proper authentication.
- We hide UI by CSS selector. Class names in Vue SPAs can change between
  upstream releases. If a default selector goes stale, edit the row in
  the UI - no code change needed.
- We do not touch native mobile apps. They have no DOM.
