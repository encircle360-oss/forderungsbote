"""What other apps may call, looked up at call time with frappe.get_attr("forderungsbote.api.<name>") once
"forderungsbote" is among the installed apps. docs/en/interfaces.md describes each function; a change here
changes that page."""

import frappe

from forderungsbote import direct_debit


def is_sepa_direct_debit(mode_of_payment: str | None) -> bool:
	"""Whether the mode of payment is collected by SEPA direct debit. A yes or no about a declaration, which discloses
	no record, so it needs no right; apps call it while sending or printing as users without rights on Mode of
	Payment."""
	return direct_debit.is_debited(mode_of_payment)


def sepa_direct_debit_modes() -> list[str]:
	"""The names of all modes of payment collected by SEPA direct debit, sorted; names only, so it needs no right."""
	return direct_debit.debited_modes()


def creditor_identifier(company: str) -> str | None:
	"""The SEPA creditor identifier of the company, or None. Needs read on the company."""
	if company:
		frappe.has_permission("Company", "read", company, throw=True)
	return direct_debit.creditor_identifier(company)


def sepa_mandate(name: str | None) -> dict | None:
	"""The SEPA mandate as it reads now, with the codes of a collection file, or None. Needs read on the mandate."""
	if name and frappe.db.exists("SEPA Mandate", name):
		frappe.has_permission("SEPA Mandate", "read", name, throw=True)
	return direct_debit.mandate(name)
