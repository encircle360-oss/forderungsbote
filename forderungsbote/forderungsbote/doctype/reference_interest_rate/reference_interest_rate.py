"""A named series of a reference interest rate for the whole site, with its dated values (forderungsbote/reference_rates.py
fetches and reads them)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import formatdate

from forderungsbote import rates, reference_rates


class ReferenceInterestRate(Document):
	def validate(self):
		self.values = sorted(self.values, key=lambda row: str(row.valid_from))
		for index, row in enumerate(self.values, start=1):
			row.idx = index
		duplicate = rates.twice(reference_rates.rows_of(self))
		if duplicate:
			frappe.throw(
				_(rates.TWICE_IN_SERIES).format(self.title, ", ".join(formatdate(day) for day in duplicate))
			)
		if self.provider and self.provider not in reference_rates.providers():
			frappe.throw(_(rates.UNKNOWN_PROVIDER).format(self.provider))
		if self.automatic_retrieval and not self.series_key:
			frappe.throw(_(rates.NO_SERIES_KEY))
