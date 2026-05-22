import re

import frappe
from frappe.model.document import Document


class BrandingTextReplacement(Document):
	def validate(self):
		if not self.find:
			frappe.throw("'Find' is required.")
		if self.is_regex:
			try:
				re.compile(self.find)
			except re.error as e:
				frappe.throw(f"Invalid regex pattern: {e}")
