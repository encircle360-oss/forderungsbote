"""A period of the interest of a row of a Dunning with one reference rate: its first and last day, its days, the amount
the interest is computed on, the rates and the interest (forderungsbote/dunning_levels.py fills it)."""

from frappe.model.document import Document


class DunningInterestPeriod(Document):
	pass
