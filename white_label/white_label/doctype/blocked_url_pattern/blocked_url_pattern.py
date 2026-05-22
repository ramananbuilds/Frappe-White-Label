import re

import frappe
from frappe.model.document import Document


class BlockedURLPattern(Document):
	def validate(self):
		if self.match_type == "regex":
			try:
				re.compile(self.pattern)
			except re.error as e:
				frappe.throw(f"Invalid regex pattern: {e}")
		if self.action == "redirect" and not self.redirect_to:
			frappe.throw("'Redirect To' is required when action is 'redirect'.")
