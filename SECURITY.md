# Security Policy

## Supported versions

The latest minor release on the `main` branch receives security fixes.
Older minors get fixes on a best-effort basis.

| Version | Supported |
| ------- | --------- |
| 1.x     | yes       |
| < 1.0   | no        |

## Reporting a vulnerability

Please do not open public issues for security problems. Email
`whoisshahab@gmail.com` with:

- a description of the issue and impact,
- the smallest reproduction you can produce,
- the version, Frappe version, and any affected apps,
- whether the issue is already public.

You can expect:

- an acknowledgement within five working days,
- a fix or mitigation plan within thirty days for confirmed reports,
- credit in the release notes if you want it.

## Scope

This project is a UI / branding overlay on top of Frappe. The security
surface is small but real:

- DocType field defaults are honoured by Frappe's permission system.
  Only System Manager can edit them.
- `get_config` is whitelisted with `allow_guest=True` because it only
  returns branding data intended for the client. If you customise that
  payload, make sure you don't put anything sensitive into it.
- The response middleware mutates HTML responses. It guards on
  `Content-Type` and the configured route prefix, but a malformed
  rule could theoretically inject markup into a page you didn't
  intend. Review the rules you save.
- The `get_pdf` and `printview.get_html_and_style` wrappers operate on
  HTML produced by your own print formats. They do not introduce a new
  injection point.

## Out of scope

- Compromise of the Frappe site itself (covered by upstream).
- Bugs in third-party apps whose branding you are overriding.
- Anything depending on running an older, unpatched Frappe.
