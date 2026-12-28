"""Shared, idempotent standalone Frappe stub for unit tests outside a Bench.

Never replaces or mutates a real installed `frappe` package — safe during both
plain `python -m unittest discover` and real `bench run-tests`.
"""
from __future__ import annotations

import json
import sys
import types
from unittest.mock import MagicMock


def ensure_frappe_stub() -> bool:
	"""Ensure a complete fake `frappe` package exists if real Frappe is absent.

	Returns True if a fake stub is active, False if real Frappe is loaded.
	"""
	existing = sys.modules.get("frappe")
	if existing is not None:
		if not getattr(existing, "_wl_is_stub", False):
			# Real Frappe is installed — never touch it!
			return False
		# Already our complete shared stub.
		return True

	fake_frappe = types.ModuleType("frappe")
	fake_frappe._wl_is_stub = True  # type: ignore[attr-defined]
	fake_local = types.SimpleNamespace()
	fake_cache_store: dict = {}
	fake_defaults: dict = {}

	class FakeCache:
		def get_value(self, key):
			return fake_cache_store.get(key)

		def set_value(self, key, value, expires_in_sec=None):
			fake_cache_store[key] = value

		def delete_key(self, key):
			fake_cache_store.pop(key, None)

	def whitelist(allow_guest=False, xss_safe=False, methods=None):
		if not methods:
			allowed = ("GET", "POST", "PUT", "DELETE", "QUERY")
		elif isinstance(methods, str):
			allowed = (methods,)
		else:
			allowed = tuple(methods)
		if "GET" in allowed and "QUERY" not in allowed:
			allowed = (*allowed, "QUERY")

		def deco(fn):
			fake_frappe.whitelisted.add(fn)
			fake_frappe.allowed_http_methods_for_whitelisted_func[fn] = allowed
			if allow_guest:
				fake_frappe.guest_methods.add(fn)
			return fn

		return deco

	fake_frappe.local = fake_local
	fake_frappe.response = {}
	fake_frappe.whitelisted = set()
	fake_frappe.guest_methods = set()
	fake_frappe.allowed_http_methods_for_whitelisted_func = {}
	fake_frappe.whitelist = whitelist
	fake_frappe.cache = lambda: FakeCache()
	fake_frappe.log_error = MagicMock()
	fake_frappe.only_for = MagicMock()
	fake_frappe.get_cached_doc = MagicMock()
	fake_frappe.get_doc = MagicMock()
	fake_frappe.get_single = MagicMock()
	fake_frappe.get_all = MagicMock(return_value=[])
	fake_frappe.get_installed_apps = MagicMock(
		return_value=["frappe", "erpnext", "hrms", "crm", "helpdesk", "white_label"]
	)
	fake_frappe.get_website_settings = MagicMock(return_value=None)
	fake_frappe.get_system_settings = MagicMock(return_value=None)
	fake_frappe.as_json = json.dumps
	fake_frappe.db = types.SimpleNamespace(
		exists=MagicMock(return_value=True),
		commit=MagicMock(),
		get_single_value=MagicMock(return_value=None),
		set_single_value=MagicMock(),
		get_default=lambda key, parent="__default": fake_defaults.get((parent, key)),
		set_default=lambda key, val, parent="__default": fake_defaults.__setitem__((parent, key), val),
	)

	class FakeDocument:
		pass

	fake_model = types.ModuleType("frappe.model")
	fake_doc = types.ModuleType("frappe.model.document")
	fake_doc.Document = FakeDocument
	fake_utils = types.ModuleType("frappe.utils")
	fake_utils.get_assets_json = MagicMock(
		return_value={
			"white_label_spa.bundle.js": "white_label/dist/js/white_label_spa.bundle.ABC123.js",
			"white_label.bundle.css": "/assets/white_label/dist/css/white_label.bundle.DEF456.css",
		}
	)

	sys.modules["frappe"] = fake_frappe
	sys.modules["frappe.model"] = fake_model
	sys.modules["frappe.model.document"] = fake_doc
	sys.modules["frappe.utils"] = fake_utils
	return True
