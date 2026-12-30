"""The setup check of Forderungsbote on a site: what keeps it from working as documented, as findings
(forderungsbote/findings.py), which the report Receivables Setup Check lists."""

import frappe

from forderungsbote import levels, ownership
from forderungsbote.dunning_levels import (
	ACTION,
	defaults_without_level,
	individuals_not_marked,
	rule_names,
	same_words,
	takeover_gaps,
)
from forderungsbote.findings import (
	DEFAULT_WITHOUT_LEVEL,
	DUPLICATE_HOOK,
	IDLE_TWIN,
	INDIVIDUAL_AS_BUSINESS,
	INTERNAL_NAME_PRINTED,
	NO_DISPATCH_RULE,
	NO_INCOME_ACCOUNT,
	NOT_CARRIED_OVER,
	SAME_WORDS,
	SEPA_NOT_COLLECTED,
	TEXTS_BY_CODE,
	UNKNOWN_DISPATCH_RULE,
	Finding,
)

TWINS = (
	("Sales Invoice", "validate", "forderungsbote.direct_debit.set_mandate"),
	("Sales Invoice", "after_einvoice_generation", "forderungsbote.direct_debit.write_einvoice_debit"),
)


def _dispatch_findings(dunning_type: str) -> list[Finding]:
	"""A sending action of the level without a dispatch rule, and a rule no app of the site offers for it."""
	offered = rule_names(dunning_type)
	found = []
	for row in frappe.get_all(
		ACTION,
		filters={"parenttype": "Dunning Type", "parent": dunning_type, "parentfield": "dunning_actions"},
		fields=["idx", "action", "dispatch_rule"],
		order_by="idx asc",
	):
		if row.dispatch_rule and (offered is None or row.dispatch_rule not in offered):
			found.append(Finding(UNKNOWN_DISPATCH_RULE, (dunning_type, row.idx, row.dispatch_rule)))
		elif not row.dispatch_rule and row.action in levels.SENDING:
			found.append(Finding(NO_DISPATCH_RULE, (dunning_type, row.idx, row.action)))
	return found


def translated_values() -> frozenset[str]:
	"""The values a finding puts into its sentence that are words of the app, not names of records: shown translated."""
	return frozenset((*levels.PARTS, *levels.SENDING, levels.HAND_OVER, "Standard", "Dunning Letter"))


def finding_text(finding: Finding) -> str:
	"""The sentence of a finding in the language of the session, with the app's own words among its values translated."""
	from forderungsbote.dunning_levels import language_name

	words = translated_values()
	values = [
		frappe._(value) if isinstance(value, str) and value in words else value for value in finding.values
	]
	if finding.code == SAME_WORDS:
		values = [values[0], language_name(values[1]), language_name(values[2])]
	return frappe._(TEXTS_BY_CODE[finding.code]).format(*values)


def print_takeover_gaps() -> None:
	"""What is not carried over from the print app's settings, as one line of the output of install and migrate."""
	gaps = takeover_gaps()
	if gaps:
		print(frappe._(levels.GAPS_SUMMARY).format(len(gaps)))  # noqa: T201 -- the output of install and migrate


SHOWS_INTERNAL_NAME = ("Standard", "Dunning Letter")
"""The print formats of Dunning that print the Dunning Type's name as the heading: Frappe's standard format and
ERPNext's Dunning Letter."""


def default_print_format() -> str | None:
	"""The default print format of Dunning as Frappe's print view reads it: the DocType's default print format, which
	Customize Form overrides with a property setter; empty means Standard."""
	return frappe.get_meta("Dunning").default_print_format or None


def _internal_name_printed() -> list[Finding]:
	"""A company with levels whose letters print with a format that shows the internal name of the level: the default
	print format of Dunning is one of SHOWS_INTERNAL_NAME, and an action of one of its levels names no other."""
	default = default_print_format() or "Standard"
	if default not in SHOWS_INTERNAL_NAME:
		return []
	found = []
	for company in sorted(
		set(frappe.get_all("Dunning Type", filters={"dunning_level": (">", 0)}, pluck="company"))
	):
		names = frappe.get_all(
			"Dunning Type", filters={"company": company, "dunning_level": (">", 0)}, pluck="name"
		)
		formats = frappe.get_all(
			ACTION, filters={"parenttype": "Dunning Type", "parent": ("in", names)}, pluck="print_format"
		)
		if not formats or any((format or default) in SHOWS_INTERNAL_NAME for format in formats):
			found.append(Finding(INTERNAL_NAME_PRINTED, (company, default)))
	return found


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
		found += _dispatch_findings(row.name)
	found += [Finding(NOT_CARRIED_OVER, gap) for gap in takeover_gaps()]
	found += _internal_name_printed()
	found += [Finding(DEFAULT_WITHOUT_LEVEL, (row.company, row.name)) for row in defaults_without_level()]
	found += [Finding(SAME_WORDS, values) for values in same_words()]
	for name in frappe.get_all(
		"Mode of Payment",
		filters={"sepa_direct_debit": 1, "collected_by_creditor": 0},
		pluck="name",
		order_by="name",
	):
		found.append(Finding(SEPA_NOT_COLLECTED, (name,)))
	for name in individuals_not_marked():
		found.append(Finding(INDIVIDUAL_AS_BUSINESS, (name,)))
	return found
