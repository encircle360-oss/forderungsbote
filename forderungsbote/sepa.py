"""SEPA direct debit: the creditor identifier of the company, the mandate reference, the codes of a mandate's scheme
and sequence type, the mandate an invoice names when it names none, and what the e-invoice of an invoice collected by
direct debit carries.

Creditor identifier: EPC262-08 Creditor Identifier Overview of the European Payments Council. Positions 1 and 2 are
the ISO country code, 3 and 4 the check digits, 5 to 7 the creditor business code, from position 8 the national
identifier; at most 35 characters. The check digits are those of ISO 7064 MOD 97-10, computed as for an IBAN
(ISO 13616) over the national identifier followed by the country code and „00“, without the creditor business code.
A German identifier has exactly 18 characters (Deutsche Bundesbank, Gläubiger-Identifikationsnummer); its example
DE98ZZZ09999999999 has valid check digits.

Mandate reference: at most 35 characters (EPC016-06 SEPA Core Direct Debit Scheme Rulebook, attribute AT-01) of the
Latin character set of SEPA (EPC217-08): a-z, A-Z, 0-9, space and / - ? : ( ) . , ' +. As an identifier it neither
begins nor ends with „/“ and holds no „//“. Banks compare references without regard to case.

E-invoice: payment means code 59 is SEPA direct debit (UNTDID 4461, BT-81); EN 16931 names the mandate reference
BT-89, the creditor identifier BT-90 and the debited account BT-91. XRechnung asks for BT-90 and BT-91 with code 59
and forbids the credit transfer group BG-17 then (BR-DE-25-a/b, BR-DE-30, BR-DE-31).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

# The schemes of a mandate as the DocType SEPA Mandate stores them, with the code a collection file gives each
# (pain.008, PaymentTypeInformation/LocalInstrument/Code).
CORE = "SEPA Core Direct Debit"
B2B = "SEPA B2B Direct Debit"
SCHEMES = {CORE: "CORE", B2B: "B2B"}
# The sequence types of a mandate, with the code of a collection (pain.008, PaymentTypeInformation/SequenceType).
RECURRING = "Recurring"
ONE_OFF = "One-Off"
SEQUENCES = {RECURRING: "RCUR", ONE_OFF: "OOFF"}
DIRECT_DEBIT_CODE = "59"
GERMAN_IDENTIFIER_LENGTH = 18
CREDITOR_IDENTIFIER = re.compile(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{3}[A-Z0-9]{1,28}")
REFERENCE_LENGTH = 35
REFERENCE = re.compile(r"[A-Za-z0-9/\-?:().,'+ ]+")

INVALID_REFERENCE = "The mandate reference {0} does not follow the rule of SEPA: at most 35 characters, letters, digits, spaces and / - ? : ( ) . , ' +, neither beginning nor ending with / and without //."
REFERENCE_TAKEN = "{0} already has the mandate reference {1}."
NOT_OF_CUSTOMER = "{0} is no bank account of {1}."
NO_IBAN = "{0} has no IBAN; a SEPA direct debit needs the IBAN of the debited account."
UNINSTALL_REFUSED = "Forderungsbote cannot be removed: {0} SEPA mandates and {1} Dunnings with interest periods would be deleted with it, and they are records a company has to keep. Export them first; to remove the app anyway, set {2} to 1 in the site configuration."
SECOND_DEFAULT = "{0} already has the default mandate {1} for {2}; take the mark off it first."
INVALID_IDENTIFIER = "{0} is no valid SEPA creditor identifier: its structure or its check digits are wrong."
MANDATE_OF_OTHER = "The SEPA mandate {0} is no mandate of {1} for {2}."
MANDATE_DISABLED = "The SEPA mandate {0} is disabled."
TEXTS = (
	INVALID_REFERENCE,
	REFERENCE_TAKEN,
	NOT_OF_CUSTOMER,
	NO_IBAN,
	UNINSTALL_REFUSED,
	SECOND_DEFAULT,
	INVALID_IDENTIFIER,
	MANDATE_OF_OTHER,
	MANDATE_DISABLED,
)


def _compact(value: str | None) -> str:
	return re.sub(r"\s+", "", value or "").upper()


def normalized_creditor_identifier(value: str | None) -> str:
	"""The identifier as it is stored and printed: without spaces, in capitals."""
	return _compact(value)


def compact_iban(value: str | None) -> str:
	return _compact(value)


def _digits(value: str) -> str:
	"""Letters as numbers, A = 10 to Z = 35, as ISO 13616 computes the check digits of an IBAN."""
	return "".join(str(int(char, 36)) for char in value)


def creditor_identifier_valid(value: str | None) -> bool:
	identifier = normalized_creditor_identifier(value)
	if not CREDITOR_IDENTIFIER.fullmatch(identifier):
		return False
	if identifier.startswith("DE") and len(identifier) != GERMAN_IDENTIFIER_LENGTH:
		return False
	return int(_digits(identifier[7:] + identifier[:4])) % 97 == 1


def mandate_reference_valid(value: str | None) -> bool:
	reference = value or ""
	return (
		0 < len(reference) <= REFERENCE_LENGTH
		and bool(REFERENCE.fullmatch(reference))
		and reference == reference.strip()
		and not reference.startswith("/")
		and not reference.endswith("/")
		and "//" not in reference
	)


def scheme_code(scheme: str | None) -> str:
	"""The code of a collection file for the scheme of a mandate; a mandate without one is a core mandate."""
	return SCHEMES.get(scheme or CORE, SCHEMES[CORE])


def sequence_code(sequence_type: str | None) -> str:
	"""The code of a collection for the sequence type of a mandate; a mandate without one is recurring."""
	return SEQUENCES.get(sequence_type or RECURRING, SEQUENCES[RECURRING])


def default_mandate(mandates: Sequence[tuple[str, bool]]) -> str | None:
	"""The mandate an invoice names when it names none, of the enabled mandates of its company and customer (name,
	marked as default): the only one, else the one marked as default; none where several are and none is marked."""
	if len(mandates) == 1:
		return mandates[0][0]
	defaults = [name for name, is_default in mandates if is_default]
	return defaults[0] if len(defaults) == 1 else None


@dataclass(frozen=True, slots=True)
class EInvoiceDebit:
	"""What the e-invoice of a debited invoice carries: BT-89, BT-90 and, where the mandate names an account, BT-91."""

	mandate_reference: str
	creditor_identifier: str
	iban: str


def einvoice_debit(
	debited: Sequence[bool],
	creditor_identifier: str | None,
	mandate_reference: str | None,
	iban: str | None,
) -> EInvoiceDebit | None:
	"""The debit for the e-invoice of an invoice whose every instalment (whether the mode of payment of each row of
	its payment schedule with an amount is collected by direct debit, debited) is collected by direct debit, with a
	valid creditor identifier and a mandate; None otherwise. A mixed schedule keeps the payment means its e-invoice
	was written with: the XML names one payment means for the whole invoice."""
	if not debited or not all(debited) or not mandate_reference:
		return None
	if not creditor_identifier_valid(creditor_identifier):
		return None
	return EInvoiceDebit(
		mandate_reference, normalized_creditor_identifier(creditor_identifier), _compact(iban)
	)


def write_debit(einvoice, debit: EInvoiceDebit) -> None:
	"""Write the debit into a document of drafthorse, the library eu_einvoice builds its XML with, by its fields:
	the first payment means becomes code 59 with the debited account and without the account of the company, and is the
	only one, as one debit has one means; each payment term names the mandate. Empty fields are left out of the XML."""
	settlement = einvoice.trade.settlement
	settlement.creditor_reference_id = debit.creditor_identifier
	means = settlement.payment_means
	if not means.children:
		means.add(means.empty_element())
	del means.children[1:]
	for item in means.children:
		item.type_code = DIRECT_DEBIT_CODE
		item.payee_account.iban = ""
		item.payee_account.account_name = ""
		item.payee_account.proprietary_id = ""
		item.payee_institution.bic = ""
		if debit.iban:
			item.payer_account.iban = debit.iban
	terms = settlement.terms
	if not terms.children:
		terms.add(terms.empty_element())
	for item in terms.children:
		item.debit_mandate_id = debit.mandate_reference
