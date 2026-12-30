"""The setup check of Forderungsbote on a site: what keeps it from working as documented, as findings
(forderungsbote/findings.py), which the report Receivables Setup Check lists."""

import frappe

from forderungsbote import ownership
from forderungsbote.dunning_levels import individuals_not_marked
from forderungsbote.findings import (
	DUPLICATE_HOOK,
	IDLE_TWIN,
	INDIVIDUAL_AS_BUSINESS,
	NO_INCOME_ACCOUNT,
	Finding,
)

TWINS = (
	("Sales Invoice", "validate", "forderungsbote.direct_debit.set_mandate"),
	("Sales Invoice", "after_einvoice_generation", "forderungsbote.direct_debit.write_einvoice_debit"),
)


def findings() -> list[Finding]:
	found = []
	used = ownership.foreign_settings_used()
	for doctype, event, ours in TWINS:
		twin = ownership.foreign_twin(doctype, event, ours)
		if twin:
			found.append(Finding(DUPLICATE_HOOK if used else IDLE_TWIN, (twin.split(".")[0], event, doctype)))
	for row in frappe.get_all(
		"Dunning Type",
		filters={"dunning_level": (">", 0)},
		fields=["name", "dunning_fee", "reference_interest_rate", "income_account"],
		order_by="name",
	):
		if (row.dunning_fee or row.reference_interest_rate) and not row.income_account:
			found.append(Finding(NO_INCOME_ACCOUNT, (row.name,)))
	for name in individuals_not_marked():
		found.append(Finding(INDIVIDUAL_AS_BUSINESS, (name,)))
	return found
