# Installation

## Requirements

- Frappe Framework v15 or v16
- Python 3.10+
- A bench you can install apps into

The app has no Python dependencies beyond Frappe itself. The bundles are
built with the standard Frappe esbuild pipeline.

## Install

From the bench root:

```bash
bench get-app white_label https://github.com/whoisshahab/Frappe-White-Label
bench --site <site> install-app white_label
bench build --app white_label
bench --site <site> clear-cache
bench restart
```

That's it. The install hook does three things:

1. Seeds default text replacement rules for "Frappe", "ERPNext",
   "Frappe Framework".
2. Seeds default URL blocking patterns for `frappe.io`, `erpnext.com`,
   docs and forum hosts, GitHub and social handles.
3. Creates one `App Branding Config` row per installed app, with SPA
   defaults pre-filled for known SPAs (CRM, Helpdesk, Drive, Gameplan,
   Insights, Builder, Mail, Meet, LMS).

## Upgrade

```bash
bench update --apps white_label
bench --site <site> migrate
bench build --app white_label
bench --site <site> clear-cache
bench restart
```

The migrate step reruns `sync_installed_apps` and refreshes the SPA
defaults for any new SPAs that landed in the upstream Frappe ecosystem.
It does not overwrite values you have set.

## Uninstall

```bash
bench --site <site> uninstall-app white_label
```

The uninstall hook clears the payload cache. DocType rows are removed by
Frappe's normal uninstall flow. If you reinstall the app later, you will
get a fresh seeding.

## Verifying

After install, visit `/app/white-label-settings`. You should land on a
form with sections for Master, Global Assets, Visibility, URL Policy,
Text Policy, Theme, Server-Side Branding and Advanced.

The `App Branding Config` list at `/app/app-branding-config` should
show one row per installed app, none active by default. Open ERPNext or
your app of choice, tick Apply Branding, set a Custom Title and save.
Reload the Desk and the apps switcher should reflect the new title.
