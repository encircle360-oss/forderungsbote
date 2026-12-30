"""The ERPNext version Forderungsbote needs, without Frappe. 16.64.1 is the first release with the field
`Overdue Payment.interest_from` and the function `get_paid_dunning_amounts`, both of which the charges of a Dunning
read (forderungsbote/dunning_levels.py)."""

MINIMUM_ERPNEXT = "16.64.1"
TOO_OLD = "Forderungsbote needs ERPNext {0} or later; this site has ERPNext {1}. Update ERPNext first."
TEXTS = (TOO_OLD,)


def too_old(version: str) -> bool:
	"""Whether an ERPNext version is older than MINIMUM_ERPNEXT; a development build (a part that is no number) counts
	as new enough."""
	found = []
	for part in version.split("-")[0].split("."):
		if not part.isdigit():
			return False
		found.append(int(part))
	return tuple(found) < tuple(int(part) for part in MINIMUM_ERPNEXT.split("."))
