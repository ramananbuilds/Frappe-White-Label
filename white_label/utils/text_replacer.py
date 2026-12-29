from __future__ import annotations

# Mirrors the rules the client text replacer applies so server-rendered
# output (print preview, PDFs, system emails) lands consistent while
# preserving HTML tags, URLs, attributes, scripts, styles, and code blocks.

import html
import re
from html.parser import HTMLParser

import frappe

_SKIP_HTML_TAGS = frozenset({"script", "style", "noscript", "textarea", "input", "select", "option", "code", "pre"})
_SKIP_ATTR_FLAGS = frozenset({"data-wl-skip", "data-wl-legal"})

# Protect emails, URLs, and asset/file paths so branding rules never corrupt
# addresses like `admin@frappe.invalid`, links like `https://example.com/frappe`,
# or paths like `/assets/frappe/images/logo.png`.
_PROTECTED_SPAN_RE = re.compile(
	r"(?:https?://|mailto:|ftp://)[^\s<>\"')]+|"
	r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b|"
	r"(?<!\w)/(?:assets|files|private)/[^\s<>\"')]+",
	re.IGNORECASE,
)


def _apply_rules_safely(text: str, rules: list[tuple[re.Pattern[str], str]]) -> str:
	if not text or not rules:
		return text
	placeholders: list[str] = []

	def _mask(match: re.Match[str]) -> str:
		idx = len(placeholders)
		placeholders.append(match.group(0))
		return f"\x00WL_PROTECT_{idx}\x00"

	masked = _PROTECTED_SPAN_RE.sub(_mask, text)
	for pattern, repl in rules:
		masked = pattern.sub(repl, masked)
	if placeholders:
		for idx, orig in enumerate(placeholders):
			masked = masked.replace(f"\x00WL_PROTECT_{idx}\x00", orig)
	return masked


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
	return _apply_rules_safely(text, rules)


class _SafeTextHTMLRewriter(HTMLParser):
	"""Rewrite only visible text nodes, leaving tags, attributes, emails, URLs, and protected regions untouched."""

	def __init__(self, rules: list[tuple[re.Pattern[str], str]]):
		super().__init__(convert_charrefs=False)
		self._rules = rules
		self._skip_stack: list[str] = []
		self._parts: list[str] = []

	def _should_skip_tag(self, tag: str, attrs) -> bool:
		t = tag.lower()
		if t in _SKIP_HTML_TAGS:
			return True
		for k, v in attrs or []:
			kl = (k or "").lower()
			if kl in _SKIP_ATTR_FLAGS:
				return True
			if kl == "contenteditable" and (v is None or str(v).lower() in ("", "true", "plaintext-only")):
				return True
		return False

	def handle_starttag(self, tag: str, attrs):
		if self._skip_stack or self._should_skip_tag(tag, attrs):
			self._skip_stack.append(tag.lower())
		self._parts.append(self.get_starttag_text() or f"<{tag}>")

	def handle_startendtag(self, tag: str, attrs):
		self._parts.append(self.get_starttag_text() or f"<{tag}/>")

	def handle_endtag(self, tag: str):
		t = tag.lower()
		if self._skip_stack and self._skip_stack[-1] == t:
			self._skip_stack.pop()
		elif t in self._skip_stack:
			while self._skip_stack and self._skip_stack.pop() != t:
				pass
		self._parts.append(f"</{tag}>")

	def handle_data(self, data: str):
		if not self._skip_stack and data:
			data = _apply_rules_safely(data, self._rules)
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
				("Frappe Insights", "Insights", False),
				("Frappe Raven", "Raven", False),
				("Frappe Learning", "Learning", False),
				("Frappe LMS", "Learning", False),
				("Frappe Lending", "Lending", False),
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
