from __future__ import annotations

# Applied at install and migrate. Only fills blank fields, so editing a row
# in the UI is never overwritten. All selectors MUST be valid standard browser
# CSS (never Playwright pseudo-selectors like :has-text()).
#
# app_name -> defaults dict
SPA_DEFAULTS: dict[str, dict] = {
	"crm": {
		"route_prefix": "/crm",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappecrm.com']",
			"a[href*='docs.frappe.io/crm']",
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
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
			"img[src*='/crm/images/logo.svg']",
			"img[src*='/crm/images/logo.png']",
		],
	},
	"helpdesk": {
		"route_prefix": "/helpdesk",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappehelpdesk.com']",
			"a[href*='docs.frappe.io/helpdesk']",
			"a[href*='frappe.io/helpdesk']",
		],
		"hide_onboarding": [
			".onboarding",
			".driver-popover",
		],
		"hide_extra": [
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
			"img[src*='/helpdesk/desk/favicon.svg']",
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
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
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
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [],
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
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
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
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [],
	},
	"mail": {
		"route_prefix": "/mail",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_extra": [
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [],
	},
	"meet": {
		"route_prefix": "/meet",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_extra": [
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [],
	},
	"hrms": {
		"route_prefix": "/hrms",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappe.io/hr']",
			"a[href*='frappe.io/hr']",
		],
		"hide_onboarding": [
			".onboarding",
			".driver-popover",
		],
		"hide_extra": [
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
			"img[src*='/hrms/images/frappe-hr-logo']",
		],
	},
	"wiki": {
		"route_prefix": "/wiki-app",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_help": [
			"a[href*='docs.frappe.io/wiki']",
		],
		"hide_extra": [
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [
			"img[src*='/wiki/images/frappe-wiki-logo']",
			"img[src*='/wiki/images/frappe-wiki-favicon']",
		],
	},
	"lms": {
		"route_prefix": "/lms",
		"hide_about": [
			"[data-modal='about']",
		],
		"hide_extra": [
			"a[href*='github.com/frappe']",
		],
		"logo_replace": [],
	},
}


def get_defaults(app_name: str) -> dict | None:
	return SPA_DEFAULTS.get(app_name)
