"""An earlier Dunning whose unpaid charges a Dunning does not carry forward, with the code of the reason
(forderungsbote/dunning_levels.py fills it; a settled Dunning settles the earlier one without regard to the amount
only for a reason that means those charges are not owed any more)."""

from frappe.model.document import Document


class DunningChargesNotCarried(Document):
	pass
