"""The ERPNext version Forderungsbote needs, without Frappe. 16.64.1 is the first release with the field
`Overdue Payment.interest_from` and the function `get_paid_dunning_amounts`, both of which the charges of a Dunning
read (forderungsbote/dunning_levels.py)."""

import re

MINIMUM_ERPNEXT = "16.64.1"
MINIMUM_FRAPPE = "16.63.0"
"""The first Frappe that accepts the HTTP method QUERY for whitelisted methods, which the invoice form of ERPNext 16.64.1
uses, although that ERPNext declares Frappe 16.60.0; the dock and sidebar the app ships need 16.52.0."""
TOO_OLD = "Forderungsbote needs ERPNext {0} or later; this site has ERPNext {1}. Update ERPNext first."
FRAPPE_TOO_OLD = (
	"Forderungsbote needs Frappe {0} or later, the first that accepts the requests (HTTP method QUERY) of ERPNext's "
	"invoice form; this site has Frappe {1}. Update Frappe first."
)


OLD = "old"
UNREADABLE = "unreadable"
UNREADABLE_TEXT = (
	"Forderungsbote could not read the version of {0} on this site ({1}); it needs {0} {2} or later. Install a "
	"released version, or one whose version names its numbers."
)


def problem(version: str, minimum: str = MINIMUM_ERPNEXT) -> str | None:
	"""OLD where a version is older than the minimum, UNREADABLE where it names no number, else None. The leading
	digits of each part count (16.60.0rc1, 16.60.0.dev0 and v16.60.0 are 16.60.0); a development form such as
	16.x.x-develop counts as new enough only where its leading number reaches the minimum's major version."""
	wanted = tuple(int(part) for part in minimum.split("."))
	numbers: list[int] = []
	for part in version.strip().lstrip("vV").split("-")[0].split("."):
		digits = re.match(r"\d+", part)
		if not digits:
			if not numbers:
				return UNREADABLE
			if part.lower() == "x":
				return None if numbers[0] >= wanted[0] else OLD
			break
		numbers.append(int(digits.group()))
	return OLD if tuple(numbers) < wanted else None


TEXTS = (TOO_OLD, FRAPPE_TOO_OLD, UNREADABLE_TEXT)
