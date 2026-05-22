from __future__ import annotations

# Mirrors the rules the client text replacer applies so server-rendered
# output (emails, PDFs, portal pages, print preview) lands consistent.


import re
from functools import lru_cache

import frappe


def get_brand_name(default: str = "") -> str:
	try:
		settings = frappe.get_cached_doc("White Label Settings")
		if settings.enabled and settings.brand_name:
			return settings.brand_name
	except Exception:
		pass
	return default


def apply_replacements(text: str | None) -> str:
	if not text:
		return text or ""
	rules = _compiled_rules()
	out = text
	for pattern, repl in rules:
		out = pattern.sub(repl, out)
	return out


@lru_cache(maxsize=1)
def _compiled_rules_cache_key() -> str:
	return "v1"


def _compiled_rules() -> list[tuple[re.Pattern[str], str]]:
	# Cached on frappe.local so we compile once per request, not once per call.
	cache = getattr(frappe.local, "_white_label_rules", None)
	if cache is not None:
		return cache

	rules: list[tuple[re.Pattern[str], str]] = []
	try:
		settings = frappe.get_cached_doc("White Label Settings")
		if not settings.enabled or not settings.text_replacement_enabled:
			frappe.local._white_label_rules = rules
			return rules
		for r in settings.global_text_replacements or []:
			if not r.enabled or not r.find:
				continue
			flags = 0 if r.case_sensitive else re.IGNORECASE
			if r.is_regex:
				pattern_src = r.find
			else:
				pattern_src = re.escape(r.find)
				if r.whole_word:
					pattern_src = rf"\b{pattern_src}\b"
			try:
				rules.append((re.compile(pattern_src, flags), r.replace or ""))
			except re.error:
				continue
	except Exception:
		pass

	frappe.local._white_label_rules = rules
	return rules
