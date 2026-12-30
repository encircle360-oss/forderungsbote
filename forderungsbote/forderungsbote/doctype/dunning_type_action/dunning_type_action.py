"""An action of a dunning level: what happens with a Dunning of the level, through which channel, with which print
format, and whether it runs on its own or after a person confirms it. The app that sends performs it."""

from frappe.model.document import Document


class DunningTypeAction(Document):
	pass
