"""Integration tests for installed-app reconciliation."""
from __future__ import annotations

import unittest

import frappe

from white_label.api.apps import get_app_meta, sync_installed_apps


class TestAppsSync(unittest.TestCase):
	def test_get_app_meta_for_self(self):
		meta = get_app_meta("white_label")
		self.assertEqual(meta["app_name"], "white_label")
		self.assertEqual(meta["title"], "White Label")
		self.assertTrue(meta["logo_url"].endswith(".svg"))

	def test_sync_creates_rows_for_installed_apps(self):
		result = sync_installed_apps()
		self.assertIn("total_installed", result)
		installed = set(frappe.get_installed_apps())
		rows = {
			d.app_name
			for d in frappe.get_all("App Branding Config", fields=["app_name"])
		}
		# Every installed app must have a row after sync
		self.assertTrue(installed.issubset(rows), f"missing rows for: {installed - rows}")

	def test_sync_is_idempotent(self):
		r1 = sync_installed_apps()
		r2 = sync_installed_apps()
		self.assertEqual(r2["created"], [])  # nothing new the second time

	def test_validation_rejects_uninstalled_app(self):
		doc = frappe.new_doc("App Branding Config")
		doc.app_name = "definitely_not_installed_xyz"
		doc.original_title = "Nope"
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)
