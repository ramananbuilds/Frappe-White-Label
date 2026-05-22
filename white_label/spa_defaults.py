from __future__ import annotations

# Applied at install and migrate. Only fills blank fields, so editing a row
# in the UI is never overwritten. If a selector ages out, fix it in the row
# rather than this file - changes here only affect fresh installs.
#
# app_name -> defaults dict
SPA_DEFAULTS: dict[str, dict] = {
	"crm": {
		"route_prefix": "/crm",
		"hide_about": [
			".dialog[role='dialog'] .font-semibold:has-text('Frappe CRM')",
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappecrm.com']",
			"a[href*='frappe.io/crm']",
			"button[title='Help']",
		],
		"hide_onboarding": [
			".onboarding",
			".onboarding-tour",
			".driver-popover",
			"[data-onboarding]",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
			"img[alt*='CRM' i]",
			"img[src*='/crm/'][src*='logo']",
			".sidebar img[alt*='logo' i]",
		],
	},
	"helpdesk": {
		"route_prefix": "/helpdesk",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappehelpdesk.com']",
			"a[href*='frappe.io/helpdesk']",
		],
		"hide_onboarding": [
			".onboarding",
			".driver-popover",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Helpdesk' i]",
			"img[src*='/helpdesk/'][src*='logo']",
		],
	},
	"drive": {
		"route_prefix": "/drive",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappe.io/drive']",
		],
		"hide_extra": [
			".powered-by",
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Drive' i]",
			"img[src*='/drive/'][src*='logo']",
		],
	},
	"gameplan": {
		"route_prefix": "/g",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [],
		"hide_onboarding": [
			".onboarding",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Gameplan' i]",
		],
	},
	"insights": {
		"route_prefix": "/insights",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappeinsights.com']",
			"a[href*='frappe.io/insights']",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Insights' i]",
			"img[src*='/insights/'][src*='logo']",
		],
	},
	"builder": {
		"route_prefix": "/builder",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappe.io/builder']",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Builder' i]",
		],
	},
	"mail": {
		"route_prefix": "/mail",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Mail' i]",
		],
	},
	"meet": {
		"route_prefix": "/meet",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='Meet' i]",
		],
	},
	"lms": {
		"route_prefix": "/lms",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_extra": [
			"a[href*='frappe.io']",
		],
		"logo_replace": [
			"img[alt*='LMS' i]",
		],
	},
}


def get_defaults(app_name: str) -> dict | None:
	return SPA_DEFAULTS.get(app_name)
