# Development

## Setup

A standard Frappe bench is enough. Clone into `apps/`:

```bash
cd ~/frappe-bench
git clone https://github.com/whoisshahab/Frappe-White-Label apps/white_label
bench setup requirements
bench --site dev.localhost install-app white_label
bench --site dev.localhost set-config developer_mode 1
```

Watch the bundles while you work:

```bash
bench build --app white_label --watch
```

## Project layout

```
white_label/
  __init__.py                 version
  hooks.py                    all Frappe wiring
  boot.py                     bootinfo extension + payload cache
  middleware.py               after_request: inject SPA bundle
  email.py                    doc_events handlers
  print_overrides.py          before_request: install PDF wrappers
  install.py                  after_install + after_migrate
  spa_defaults.py             default SPA selectors per Frappe app
  modules.txt                 module declarations
  patches.txt
  api/
    branding.py               get_config (whitelisted, allow_guest)
    apps.py                   list_installed_apps, sync_installed_apps
  utils/
    text_replacer.py          server-side rule compiler + apply
  public/
    js/
      white_label.bundle.js
      white_label_web.bundle.js
      white_label_spa.bundle.js
      modules/
        config.js
        theme.js
        text_replacer.js
        link_blocker.js
        ui_overrides.js
        spa_overrides.js
    css/
      white_label.bundle.css
    images/
      white-label-logo.svg
  www/
    manifest.py               dynamic /manifest.json
  white_label/doctype/
    white_label_settings/
    app_branding_config/
    branding_text_replacement/
    blocked_url_pattern/
  tests/
    test_text_replacer.py
    test_middleware.py
    test_apps_sync.py
```

## Running tests

Full Frappe test run (uses a real bench site):

```bash
bench --site dev.localhost run-tests --app white_label
```

The middleware tests are pure unit tests with mocks. They don't need a
bench:

```bash
python -m unittest white_label.tests.test_middleware
```

## Adding a new SPA

When upstream Frappe ships a new SPA:

1. Add an entry to `white_label/spa_defaults.py`:

   ```python
   "yourapp": {
       "route_prefix": "/yourapp",
       "hide_about": ["..."],
       "hide_help": ["..."],
       "hide_onboarding": ["..."],
       "hide_extra": ["..."],
       "logo_replace": ["..."],
   },
   ```

2. Bump the version in `white_label/__init__.py` and the CHANGELOG.

The selectors are applied as defaults the next time
`sync_installed_apps` runs (on install or migrate). They never overwrite
values an admin has already set, so the file is safe to update.

## Adding a new theme token

1. Add the field to
   `white_label/doctype/white_label_settings/white_label_settings.json`.
2. Add it to `_theme_payload` in
   `white_label/doctype/white_label_settings/white_label_settings.py`,
   mapping to a `--wl-*` variable.
3. If you want it to drive a Frappe variable too, add the mapping to
   `FRAPPE_VAR_ALIASES` in `public/js/modules/theme.js`.
4. If you need it to affect a specific component class, add a rule in
   `buildComponentRules` in the same file.

## Building the bundle outside Frappe

The bundles are vanilla ES modules. You can syntax-check them with Node:

```bash
for f in white_label/public/js/*.bundle.js white_label/public/js/modules/*.js; do
  node --input-type=module --check < "$f"
done
```

Frappe handles the actual esbuild step. If you want a one-shot build of
only this app:

```bash
bench build --app white_label
```

## Releasing

1. Move `[Unreleased]` items in `CHANGELOG.md` under a new version
   heading.
2. Bump `__version__` in `white_label/__init__.py`.
3. Tag and push:

   ```bash
   git tag v1.x.y
   git push --tags
   ```

The GitHub Actions workflow runs lint, JSON validation, JS syntax
checks, and the full Frappe test suite on every push and PR.
