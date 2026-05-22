# Contributing

Thanks for considering a contribution.

## Before you start

For non-trivial changes please open an issue first. Bug fixes that come with
a failing test we can run, or features with a clear use case, are the
easiest to merge.

## Ground rules

1. No core patching. Use documented Frappe hooks. The two existing monkey
   patches (`get_pdf`, `printview.get_html_and_style`) are wrappers that
   delegate to the originals - that pattern is fine, fork-and-edit is not.
2. Branding is data-driven. New rebrand surfaces go behind DocType fields,
   not hard-coded.
3. The Desk must keep loading if branding fails. Wrap risky calls in
   `try / except`, log via `frappe.log_error`, return a safe default.
4. Per-app, not per-page. If a setting could reasonably live on
   `App Branding Config` rather than `White Label Settings`, put it there.
5. Cache invalidation is the implementor's job. Any DocType that ends up
   in the boot payload must clear `white_label:bootinfo` on save and
   delete.

## Code style

Python: tabs for indentation, 100-character lines, `ruff check` clean.
Type hints encouraged but not required.

JavaScript: ES modules, no jQuery in new files. Existing code uses `$`
for events that Frappe still triggers via jQuery - that is fine, do not
rewrite for the sake of it.

JSON DocType definitions: keep them deterministic. No timestamps that
change on every save.

## Adding a new branding surface

1. Add the field to `White Label Settings` or `App Branding Config` JSON.
2. Mirror it in `as_payload()` so it flows to the client.
3. If it is a JS-driven override, add a module under `public/js/modules/`
   and wire it in the relevant bundle entry.
4. If it is a server-side override, add the hook in `hooks.py` and the
   handler in a new top-level module.
5. Update `CHANGELOG.md` and the relevant doc under `docs/`.

## Local development

```bash
bench --site dev.localhost set-config developer_mode 1
bench --site dev.localhost install-app white_label
bench --site dev.localhost migrate
bench build --app white_label --watch
```

Run the tests:

```bash
bench --site dev.localhost run-tests --app white_label
```

The `test_middleware.py` module is pure unit tests with mocks - you can
run it without a bench:

```bash
python -m unittest white_label.tests.test_middleware
```

## Pull requests

- One logical change per PR.
- Include the test you added or the manual reproduction you ran.
- Reference the issue if there is one.
- Update the changelog under `[Unreleased]`.

## License

By contributing you agree your work is released under the MIT license.
