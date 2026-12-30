"""The setup check of Forderungsbote on a site: what keeps it from working as documented, as findings
(forderungsbote/findings.py), which the report Receivables Setup Check lists."""

from forderungsbote import ownership
from forderungsbote.findings import DUPLICATE_HOOK, IDLE_TWIN, Finding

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
	return found
