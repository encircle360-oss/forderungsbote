"""The ERPNext version Forderungsbote needs, without Frappe. 16.64.1 is the first release with the field
`Overdue Payment.interest_from` and the function `get_paid_dunning_amounts`, both of which the charges of a Dunning
read (forderungsbote/dunning_levels.py)."""

import re

MINIMUM_ERPNEXT = "16.64.1"
MINIMUM_FRAPPE = "16.60.0"
"""The Frappe ERPNext 16.64.1 itself requires; the dock and sidebar the app ships need 16.52.0."""
TOO_OLD = "Forderungsbote needs ERPNext {0} or later; this site has ERPNext {1}. Update ERPNext first."
FRAPPE_TOO_OLD = "Forderungsbote needs Frappe {0} or later; this site has Frappe {1}. Update Frappe first."
TEXTS = (TOO_OLD, FRAPPE_TOO_OLD)


def too_old(version: str, minimum: str = MINIMUM_ERPNEXT) -> bool:
	"""Whether a version is older than the minimum, comparing the leading digits of each part (so 16.60.0rc1, a
	development 16.60.0.dev0 and v16.60.0 count as 16.60.0); a part without digits ends the number and counts as
	newer than any number (16.x.x-develop), and a version without any number (develop) counts as new enough."""
	numbers: list[int] = []
	for part in version.strip().lstrip("vV").split("-")[0].split("."):
		digits = re.match(r"\d+", part)
		if not digits:
			return False if not numbers or part.lower() == "x" else _older(numbers, minimum)
		numbers.append(int(digits.group()))
	return _older(numbers, minimum)


def _older(numbers: list[int], minimum: str) -> bool:
	return tuple(numbers) < tuple(int(part) for part in minimum.split("."))
