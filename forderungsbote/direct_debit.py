"""SEPA direct debit on a site: the one declaration of the modes of payment collected by direct debit, the creditor
identifier of a company, the SEPA mandate of a Sales Invoice and the SEPA direct debit in its e-invoice.

eu_einvoice calls the method after_einvoice_generation of a Sales Invoice with the document of drafthorse it has built,
before it writes the XML; Forderungsbote hooks into it in hooks.py. Without eu_einvoice nothing calls the hook, and
Forderungsbote imports neither eu_einvoice nor drafthorse: the debit is written by the fields of the document it is
handed (forderungsbote/sepa.py)."""

import frappe
from frappe import _
from frappe.utils import flt

from forderungsbote import ownership, sepa

MANDATE = "SEPA Mandate"
MODE_OF_PAYMENT = "Mode of Payment"
DIRECT_DEBIT_FIELD = "sepa_direct_debit"
COLLECTED_FIELD = "collected_by_creditor"
CREDITOR_FIELD = "sepa_creditor_identifier"
# Saving a draft and submitting it; cancelling or amending the fields allowed on submit leaves the mandate alone.
CHOOSING = ("save", "submit")


def is_debited(mode_of_payment: str | None) -> bool:
	"""Whether the mode of payment is collected by SEPA direct debit."""
	if not mode_of_payment:
		return False
	return bool(frappe.db.get_value(MODE_OF_PAYMENT, mode_of_payment, DIRECT_DEBIT_FIELD))


def is_collected(mode_of_payment: str | None) -> bool:
	"""Whether the company collects payments with the mode itself: marked so, or collected by SEPA direct debit."""
	if not mode_of_payment:
		return False
	values = frappe.db.get_value(
		MODE_OF_PAYMENT, mode_of_payment, [DIRECT_DEBIT_FIELD, COLLECTED_FIELD], as_dict=True
	)
	return bool(values and (values.get(DIRECT_DEBIT_FIELD) or values.get(COLLECTED_FIELD)))


def collected_modes() -> list[str]:
	"""The modes of payment the company collects itself, those collected by SEPA direct debit included."""
	return sorted(
		set(frappe.get_all(MODE_OF_PAYMENT, filters={COLLECTED_FIELD: 1}, pluck="name"))
		| set(debited_modes())
	)


def mark_collected(doc, method: str | None = None) -> None:
	"""The hook on saving a Mode of Payment: one collected by SEPA direct debit is collected by the creditor."""
	if doc.get(DIRECT_DEBIT_FIELD):
		doc.set(COLLECTED_FIELD, 1)


def mark_all_collected() -> None:
	"""Every mode collected by SEPA direct debit marked as collected by the creditor, on install and migrate."""
	for name in frappe.get_all(
		MODE_OF_PAYMENT, filters={DIRECT_DEBIT_FIELD: 1, COLLECTED_FIELD: 0}, pluck="name"
	):
		frappe.db.set_value(MODE_OF_PAYMENT, name, COLLECTED_FIELD, 1, update_modified=False)


def debited_modes() -> list[str]:
	return frappe.get_all(MODE_OF_PAYMENT, filters={DIRECT_DEBIT_FIELD: 1}, pluck="name", order_by="name")


def creditor_identifier(company: str | None) -> str | None:
	if not company:
		return None
	return frappe.db.get_value("Company", company, CREDITOR_FIELD) or None


def _rows(doc) -> list:
	return [row for row in doc.get("payment_schedule") or () if flt(row.get("payment_amount"))]


def set_mandate(doc, method: str) -> None:
	"""On saving: a draft whose payment schedule has a row collected by SEPA direct debit and that names no mandate
	gets the only enabled mandate of its company and customer, or the default of several (forderungsbote/sepa.py);
	a mandate the invoice names must be enabled and belong to its company and customer. Nothing happens while another
	app's method of the same name handles the event with direct-debit settings of its own (ownership.py)."""
	if getattr(doc, "_action", "save") not in CHOOSING:
		return
	if ownership.steps_aside("Sales Invoice", "validate", f"{__name__}.set_mandate"):
		return
	if not doc.get("sepa_mandate") and any(is_debited(row.get("mode_of_payment")) for row in _rows(doc)):
		enabled = frappe.get_all(
			MANDATE,
			filters={"company": doc.company, "customer": doc.customer, "disabled": 0},
			fields=["name", "is_default"],
			order_by="name",
		)
		doc.sepa_mandate = sepa.default_mandate([(row.name, bool(row.is_default)) for row in enabled])
	if doc.get("sepa_mandate"):
		_check(doc)


def _check(doc) -> None:
	mandate = frappe.db.get_value(
		MANDATE, doc.sepa_mandate, ["company", "customer", "disabled"], as_dict=True
	)
	if not mandate or mandate.company != doc.company or mandate.customer != doc.customer:
		frappe.throw(_(sepa.MANDATE_OF_OTHER).format(doc.sepa_mandate, doc.customer, doc.company))
	if mandate.disabled:
		frappe.throw(_(sepa.MANDATE_DISABLED).format(doc.sepa_mandate))


def mandate(name: str | None) -> dict | None:
	"""The mandate as it reads now, also when disabled, with the codes of a collection file and the IBAN of its bank
	account now."""
	if not name:
		return None
	found = frappe.db.get_value(
		MANDATE,
		name,
		[
			"name",
			"company",
			"customer",
			"mandate_reference",
			"scheme",
			"sequence_type",
			"date_of_signature",
			"bank_account",
			"is_default",
			"disabled",
		],
		as_dict=True,
	)
	if not found:
		return None
	iban = found.bank_account and frappe.db.get_value("Bank Account", found.bank_account, "iban")
	return {
		**found,
		"is_default": bool(found.is_default),
		"disabled": bool(found.disabled),
		"scheme_code": sepa.scheme_code(found.scheme),
		"sequence_code": sepa.sequence_code(found.sequence_type),
		"iban": sepa.compact_iban(iban),
	}


def write_einvoice_debit(doc, method: str, einvoice) -> None:
	"""Write the debit into the e-invoice of an invoice the company collects as a whole by SEPA direct debit, with
	its creditor identifier and the mandate the invoice names; leave every other e-invoice as eu_einvoice wrote it."""
	if ownership.steps_aside(
		"Sales Invoice", "after_einvoice_generation", f"{__name__}.write_einvoice_debit"
	):
		return
	found = mandate(doc.get("sepa_mandate"))
	debit = sepa.einvoice_debit(
		debited=[is_debited(row.get("mode_of_payment")) for row in _rows(doc)],
		creditor_identifier=creditor_identifier(doc.company),
		mandate_reference=found["mandate_reference"] if found else None,
		iban=found["iban"] if found else None,
	)
	if debit:
		sepa.write_debit(einvoice, debit)


def validate_creditor_identifier(doc, method: str) -> None:
	"""The creditor identifier of a Company is stored without spaces in capitals and only with valid check digits."""
	value = doc.get(CREDITOR_FIELD)
	if not value:
		return
	doc.set(CREDITOR_FIELD, sepa.normalized_creditor_identifier(value))
	if not sepa.creditor_identifier_valid(value):
		frappe.throw(_(sepa.INVALID_IDENTIFIER).format(value))
