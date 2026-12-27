"""Unit tests for the SPA injection middleware."""
from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from white_label import middleware


class FakeHeaders(dict):
	def get(self, key, default=None):
		return super().get(key, default)


class FakeResponse:
	def __init__(self, body: str, content_type: str = "text/html; charset=utf-8"):
		self._body = body.encode("utf-8")
		self.headers = FakeHeaders({"Content-Type": content_type})

	def get_data(self, as_text: bool = False):
		return self._body.decode("utf-8") if as_text else self._body

	def set_data(self, data):
		self._body = data.encode("utf-8") if isinstance(data, str) else data


class FakeRequest:
	def __init__(self, path: str):
		self.path = path


CONFIG = {
	"enabled": True,
	"apps": {
		"crm": {
			"is_active": True,
			"spa": {
				"is_spa": True,
				"route_prefix": "/crm",
				"inject_bundle": True,
			},
		},
		"erpnext": {
			"is_active": True,
			"spa": {"is_spa": False, "inject_bundle": False},
		},
	},
}


class TestSpaMiddleware(unittest.TestCase):
	def test_injects_on_matching_spa_path(self):
		with patch.object(middleware, "_get_bootinfo_payload", return_value=CONFIG), \
			patch.object(middleware, "_resolve_bundled_asset", side_effect=lambda name: f"/assets/white_label/dist/{name}"):
			res = FakeResponse("<html><body><div id='app'></div></body></html>")
			middleware.after_response(response=res, request=FakeRequest("/crm/leads"))
			body = res.get_data(as_text=True)
			self.assertIn(middleware.INJECTION_MARKER, body)
			self.assertIn("white_label_spa.bundle.js", body)
			self.assertIn("</body>", body)

	def test_idempotent_when_marker_present(self):
		with patch.object(middleware, "_get_bootinfo_payload", return_value=CONFIG):
			res = FakeResponse("<html><body>{m}<div id='app'></div></body></html>".format(m=middleware.INJECTION_MARKER))
			middleware.after_response(response=res, request=FakeRequest("/crm"))
			body = res.get_data(as_text=True)
			self.assertEqual(body.count(middleware.INJECTION_MARKER), 1)

	def test_skips_unrelated_path(self):
		with patch.object(middleware, "_get_bootinfo_payload", return_value=CONFIG):
			res = FakeResponse("<html><body></body></html>")
			middleware.after_response(response=res, request=FakeRequest("/app/desk"))
			self.assertNotIn(middleware.INJECTION_MARKER, res.get_data(as_text=True))

	def test_skips_non_html_content(self):
		with patch.object(middleware, "_get_bootinfo_payload", return_value=CONFIG):
			res = FakeResponse("{}", content_type="application/json")
			middleware.after_response(response=res, request=FakeRequest("/crm"))
			self.assertNotIn(middleware.INJECTION_MARKER, res.get_data(as_text=True))

	def test_failure_in_payload_swallowed(self):
		# Even if payload retrieval blows up, the middleware must not raise.
		with patch.object(middleware, "_get_bootinfo_payload", side_effect=RuntimeError("boom")):
			res = FakeResponse("<html><body></body></html>")
			try:
				middleware.after_response(response=res, request=FakeRequest("/crm"))
			except Exception as e:
				self.fail(f"middleware raised: {e}")
			self.assertNotIn(middleware.INJECTION_MARKER, res.get_data(as_text=True))
