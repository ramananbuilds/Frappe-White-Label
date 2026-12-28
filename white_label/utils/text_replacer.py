from __future__ import annotations

# Mirrors the rules the client text replacer applies so server-rendered
# output (print preview, PDFs, system emails) lands consistent while
# preserving HTML tags, URLs, attributes, scripts, styles, and code blocks.

import html
import re
from html.parser import HTMLParser

import frappe

_SKIP_HTML_TAGS = frozenset({"script", "style", "noscript", "textarea", "code", "pre"})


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
	if not rules:
		return text
	out = text
	for pattern, repl in rules:
		out = pattern.sub(repl, out)
	return out


class _SafeTextHTMLRewriter(HTMLParser):
	"""Rewrite only visible text nodes, leaving tags, attributes, and URLs untouched."""

	def __init__(self, rules: list[tuple[re.Pattern[str], str]]):
		super().__init__(convert_charrefs=False)
		self._rules = rules
		self._skip_depth = 0
		self._parts: list[str] = []

	def handle_starttag(self, tag: str, attrs):
		if tag.lower() in _SKIP_HTML_TAGS:
			self._skip_depth += 1
		self._parts.append(self.get_starttag_text() or f"<{tag}>")

	def handle_startendtag(self, tag: str, attrs):
		self._parts.append(self.get_starttag_text() or f"<{tag}/>")

	def handle_endtag(self, tag: str):
		if tag.lower() in _SKIP_HTML_TAGS and self._skip_depth > 0:
			self._skip_depth -= 1
		self._parts.append(f"</{tag}>")

	def handle_data(self, data: str):
		if self._skip_depth == 0 and data:
			for pattern, repl in self._rules:
				data = pattern.sub(repl, data)
		self._parts.append(data)

	def handle_entityref(self, name: str):
		self._parts.append(f"&{name};")

	def handle_charref(self, name: str):
		self._parts.append(f"&#{name};")

	def handle_comment(self, data: str):
		self._parts.append(f"<!--{data}-->")

	def handle_decl(self, decl: str):
		self._parts.append(f"<!{decl}>")

	def handle_pi(self, data: str):
		self._parts.append(f"<?{data}>")

	def unknown_decl(self, data: str):
		self._parts.append(f"<![{data}]>")

	def get_html(self) -> str:
		return "".join(self._parts)


def apply_replacements_html(markup: str | None) -> str:
	"""Apply text replacements only to HTML text nodes, preserving tags/URLs/scripts."""
	if not markup:
		return markup or ""
	rules = _compiled_rules()
	if not rules:
		return markup
	try:
		rewriter = _SafeTextHTMLRewriter(rules)
		rewriter.feed(markup)
		rewriter.close()
		return rewriter.get_html()
	except Exception:
		# Never corrupt markup on parser failure.
		return markup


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
		explicit_finds: set[str] = set()
		for r in settings.global_text_replacements or []:
			if r.find:
				explicit_finds.add(r.find.strip().lower())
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

		# Mirror client-side brand-derived defaults when an admin configures Brand/Product Name
		# without manually filling the global_text_replacements table. Any explicit row
		# (even disabled) takes precedence for that phrase.
		display_brand = (getattr(settings, "product_name", None) or getattr(settings, "brand_name", None) or "").strip()
		if display_brand:
			for find, repl, whole_word in (
				("Frappe Framework", display_brand, False),
				("Frappe Cloud", f"{display_brand} Cloud", False),
				("Frappe Technologies", display_brand, False),
				("Frappe Helpdesk", "Helpdesk", False),
				("Frappe CRM", "CRM", False),
				("Frappe HR", "HR", False),
				("Frappe Wiki", "Wiki", False),
				("ERPNext", display_brand, True),
			):
				if find.lower() in explicit_finds:
					continue
				pat = rf"\b{re.escape(find)}\b" if whole_word else re.escape(find)
				rules.append((re.compile(pat), repl))
	except Exception:
		pass

	frappe.local._white_label_rules = rules
	return rules


def escape_html_text(value: str | None) -> str:
	return html.escape(value or "", quote=True)
