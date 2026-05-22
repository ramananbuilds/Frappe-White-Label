"""Unit tests for server-side text replacement rules.

These run via `bench --site <site> run-tests --module white_label.tests.test_text_replacer`
and exercise the same code path used by Jinja templates, the PDF wrapper,
and the Email Queue hook.
"""
from __future__ import annotations

import unittest

import frappe

from white_label.utils.text_replacer import apply_replacements, get_brand_name


class TestTextReplacer(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.settings = frappe.get_doc("White Label Settings")
		cls._original = cls.settings.as_dict()
		cls.settings.enabled = 1
		cls.settings.brand_name = "Acme"
		cls.settings.text_replacement_enabled = 1
		cls.settings.global_text_replacements = []
		cls.settings.append(
			"global_text_replacements",
			{"find": "ERPNext", "replace": "Acme ERP", "case_sensitive": 1, "whole_word": 1, "enabled": 1},
		)
		cls.settings.append(
			"global_text_replacements",
			{"find": "Frappe", "replace": "Acme", "case_sensitive": 1, "whole_word": 1, "enabled": 1},
		)
		cls.settings.save(ignore_permissions=True)
		# Drop the per-request compiled-rules cache
		if hasattr(frappe.local, "_white_label_rules"):
			delattr(frappe.local, "_white_label_rules")

	@classmethod
	def tearDownClass(cls):
		# Restore original settings
		doc = frappe.get_doc("White Label Settings")
		for key, value in cls._original.items():
			if key in ("name", "doctype", "owner", "creation", "modified", "modified_by"):
				continue
			try:
				doc.set(key, value)
			except Exception:
				pass
		doc.save(ignore_permissions=True)

	def test_replaces_whole_word(self):
		self.assertEqual(apply_replacements("Welcome to ERPNext"), "Welcome to Acme ERP")

	def test_does_not_replace_partial_words(self):
		# "Frappette" should NOT match because whole_word is on
		self.assertEqual(apply_replacements("Frappette"), "Frappette")

	def test_handles_empty_input(self):
		self.assertEqual(apply_replacements(""), "")
		self.assertEqual(apply_replacements(None), "")

	def test_brand_name_helper(self):
		self.assertEqual(get_brand_name(default="X"), "Acme")

	def test_disabled_short_circuits(self):
		s = frappe.get_doc("White Label Settings")
		s.text_replacement_enabled = 0
		s.save(ignore_permissions=True)
		if hasattr(frappe.local, "_white_label_rules"):
			delattr(frappe.local, "_white_label_rules")
		try:
			self.assertEqual(apply_replacements("Welcome to ERPNext"), "Welcome to ERPNext")
		finally:
			s.text_replacement_enabled = 1
			s.save(ignore_permissions=True)
			if hasattr(frappe.local, "_white_label_rules"):
				delattr(frappe.local, "_white_label_rules")
