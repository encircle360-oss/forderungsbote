"""The custom fields Forderungsbote adds to DocTypes of ERPNext, without Frappe: install.py makes them on every install
and migrate and removes them with the app. Each belongs to the module Forderungsbote."""

from forderungsbote.claim import DUE_DATE, FIRST_REMINDER

MODULE = "Forderungsbote"

SEPA = {
	"Sales Invoice": [
		{
			"fieldname": "sepa_mandate",
			"fieldtype": "Link",
			"label": "SEPA Mandate",
			"options": "SEPA Mandate",
			"insert_after": "payment_terms_template",
			"print_hide": 1,
			"description": "The SEPA mandate the invoice is collected under when its payment schedule uses a mode of payment collected by SEPA direct debit. A draft without one gets the only enabled mandate of the customer for the company, or the default of several.",
		}
	],
	"Company": [
		{
			"fieldname": "sepa_creditor_identifier",
			"fieldtype": "Data",
			"label": "SEPA Creditor Identifier",
			"insert_after": "tax_id",
			"length": 35,
			"description": "The identifier under which the company collects SEPA direct debits, such as DE98ZZZ09999999999. Stored without spaces in capitals.",
		}
	],
	"Mode of Payment": [
		{
			"fieldname": "sepa_direct_debit",
			"fieldtype": "Check",
			"label": "Collected by SEPA Direct Debit",
			"insert_after": "type",
			"default": "0",
			"description": "The company collects instalments with this mode of payment from the customer's account under a SEPA mandate. Every app reads this mark.",
		},
		{
			"fieldname": "collected_by_creditor",
			"fieldtype": "Check",
			"label": "Collected by the Creditor",
			"insert_after": "sepa_direct_debit",
			"default": "0",
			"description": "The company collects payments with this mode itself, such as by card or through a payment service, so no reminder is needed for it. A mode collected by SEPA direct debit is always collected by the creditor.",
		},
	],
}


DUNNING = {
	"Dunning Type": [
		{
			"fieldname": "level_section",
			"fieldtype": "Section Break",
			"label": "Dunning Level",
			"insert_after": "column_break_13",
		},
		{
			"fieldname": "dunning_level",
			"fieldtype": "Int",
			"label": "Level",
			"insert_after": "level_section",
			"description": "The number of the level, 1 for the payment reminder. A Dunning Type without a level is left as ERPNext has it.",
		},
		{
			"fieldname": "customer_kind",
			"fieldtype": "Select",
			"label": "Customer Kind",
			"options": "All\nBusiness\nConsumer",
			"default": "All",
			"insert_after": "dunning_level",
			"description": "Which customers the level is for, by the field Consumer of the customer. A Dunning of this type for a customer of another kind is refused.",
		},
		{
			"fieldname": "wait_days",
			"fieldtype": "Int",
			"label": "Days to Wait",
			"insert_after": "customer_kind",
			"description": "Days after the due date (first level) or after the previous Dunning before this level is due; at least the days to pay of the previous level plus one.",
		},
		{
			"fieldname": "payment_days",
			"fieldtype": "Int",
			"label": "Days to Pay",
			"insert_after": "wait_days",
			"description": "Days the letter gives the customer to pay, counted from the date of the Dunning. The Dunning stores the deadline as Payment Deadline, which its letter text can print.",
		},
		{"fieldname": "level_column", "fieldtype": "Column Break", "insert_after": "payment_days"},
		{
			"fieldname": "reference_interest_rate",
			"fieldtype": "Link",
			"label": "Reference Interest Rate",
			"options": "Reference Interest Rate",
			"insert_after": "level_column",
			"description": "The series default interest is computed from, split at every change of its rate. Empty: no interest.",
		},
		{
			"fieldname": "interest_spread",
			"fieldtype": "Float",
			"label": "Spread (Percentage Points)",
			"insert_after": "reference_interest_rate",
			"description": "Percentage points above the reference rate. A level for all customers or for consumers carries at most the highest consumer spread of the series.",
		},
		{
			"fieldname": "interest_start",
			"fieldtype": "Select",
			"label": "Start of Default",
			"insert_after": "interest_spread",
			"description": "From when interest runs and a fee may be claimed: the rules of the site and of its presets.",
		},
		{
			"fieldname": "flat_sum_basis",
			"fieldtype": "Select",
			"label": "Flat Sum",
			"options": "Once per Invoice\nOnce per Instalment",
			"default": "Once per Invoice",
			"insert_after": "interest_start",
			"description": "The Dunning Fee counts as damages: claimed only once the claim is in default and never from a consumer, and repeated by a later Dunning only as far as it is unpaid, once per invoice or once per instalment.",
		},
		{
			"fieldname": "actions_section",
			"fieldtype": "Section Break",
			"label": "Actions",
			"insert_after": "flat_sum_basis",
		},
		{
			"fieldname": "dunning_actions",
			"fieldtype": "Table",
			"label": "Actions",
			"options": "Dunning Type Action",
			"insert_after": "actions_section",
			"description": "What happens with a Dunning of this level. The app that sends performs the actions and records each sending; Forderungsbote lists them.",
		},
	],
	"Dunning": [
		{
			"fieldname": "letter_outdated",
			"fieldtype": "Check",
			"label": "Letter Text Not Renewed",
			"insert_after": "language",
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"depends_on": "letter_outdated",
			"description": "What this Dunning claims changed after its letter text was edited by hand; the text was kept. It cannot be submitted until its words are changed, it is marked with Letter Text Checked, or it is rendered again.",
		},
		{
			"fieldname": "letter_fingerprint",
			"fieldtype": "Data",
			"label": "Letter Fingerprint",
			"insert_after": "letter_outdated",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
			"description": "The words of the letter text as it was last rendered, by which a hand edit is recognised.",
		},
		{
			"fieldname": "letter_title",
			"fieldtype": "Data",
			"label": "Printed Title",
			"insert_after": "letter_fingerprint",
			"read_only": 1,
			"description": "The title of the letter text in the language of this Dunning, stored when it is made; a print format prints it as the heading of the letter.",
		},
		{
			"fieldname": "payment_deadline",
			"fieldtype": "Date",
			"label": "Payment Deadline",
			"insert_after": "posting_date",
			"read_only": 1,
			"description": "The date of the Dunning plus the days to pay of its level. The letter text prints it.",
		},
		{
			"fieldname": "without_charges",
			"fieldtype": "Check",
			"label": "Without Charges",
			"insert_after": "payment_deadline",
			"default": "0",
			"description": "Waives for good the interest and fee accrued up to and including the date of this Dunning: a later level claims no flat sum for these rows and interest only from the day after. It never raises them.",
		},
		{
			"fieldname": "waiver_reason",
			"fieldtype": "Small Text",
			"label": "Reason for the Waiver",
			"insert_after": "without_charges",
			"depends_on": "without_charges",
			"mandatory_depends_on": "without_charges",
			"description": "Why this Dunning claims no charges.",
		},
		{
			"fieldname": "interest_problem",
			"fieldtype": "Small Text",
			"label": "Interest Not Computable",
			"insert_after": "waiver_reason",
			"read_only": 1,
			"depends_on": "interest_problem",
			"description": "Why the interest of a row cannot be computed; the Dunning cannot be submitted until it can.",
		},
		{
			"fieldname": "charges_note",
			"fieldtype": "Small Text",
			"label": "Notes on the Charges",
			"insert_after": "interest_problem",
			"read_only": 1,
			"depends_on": "charges_note",
			"description": "What a person should look at: an earlier Dunning whose charges are not carried forward, or a balance the payments do not explain.",
		},
		{
			"fieldname": "charges_not_carried",
			"fieldtype": "Table",
			"label": "Earlier Charges Not Carried",
			"options": "Dunning Charges Not Carried",
			"insert_after": "charges_note",
			"read_only": 1,
			"depends_on": "charges_not_carried",
			"description": "Each earlier Dunning whose unpaid charges this Dunning does not carry forward, with the reason.",
		},
		{
			"fieldname": "interest_series",
			"fieldtype": "Link",
			"options": "Reference Interest Rate",
			"label": "Reference Interest Rate Used",
			"insert_after": "charges_not_carried",
			"read_only": 1,
			"description": "The series of the level when this Dunning was computed.",
		},
		{
			"fieldname": "applied_spread",
			"fieldtype": "Float",
			"label": "Spread Used",
			"insert_after": "interest_series",
			"read_only": 1,
			"description": "The spread this Dunning computed with, towards a consumer at most the highest consumer spread of the series.",
		},
		{
			"fieldname": "applied_flat_sum_basis",
			"fieldtype": "Data",
			"label": "Flat Sum Basis Used",
			"insert_after": "applied_spread",
			"read_only": 1,
			"description": "Once per invoice or once per instalment, as the level said when this Dunning was computed.",
		},
		{
			"fieldname": "customer_kind",
			"fieldtype": "Select",
			"options": "\nBusiness\nConsumer",
			"label": "Customer Kind at the Date",
			"insert_after": "applied_flat_sum_basis",
			"read_only": 1,
			"description": "Business or Consumer, as the customer was marked when the Dunning was made.",
		},
		{
			"fieldname": "interest_periods_section",
			"fieldtype": "Section Break",
			"label": "Interest Periods",
			"insert_after": "overdue_payments",
			"collapsible": 1,
		},
		{
			"fieldname": "interest_periods",
			"fieldtype": "Table",
			"label": "Interest Periods",
			"options": "Dunning Interest Period",
			"insert_after": "interest_periods_section",
			"read_only": 1,
			"description": "The interest of each row by balance and reference rate, as the level of the Dunning Type computes it.",
		},
	],
	"Dunning Letter Text": [
		{
			"fieldname": "letter_title",
			"fieldtype": "Data",
			"label": "Printed Title",
			"insert_after": "language",
			"in_list_view": 1,
			"description": "The title a letter of this level prints in this language, such as Zahlungserinnerung or Payment Reminder.",
		}
	],
	"Customer": [
		{
			"fieldname": "consumer",
			"fieldtype": "Check",
			"label": "Consumer",
			"insert_after": "customer_type",
			"default": "0",
			"description": "The customer is a consumer: dunning charges no fee and the consumer levels apply. Set from the customer type Individual when the customer is created, and changeable.",
		},
		{
			"fieldname": "consumer_set_by_hand",
			"fieldtype": "Check",
			"label": "Consumer Set by Hand",
			"insert_after": "consumer",
			"default": "0",
			"hidden": 1,
			"read_only": 1,
			"description": "Set when a person saves the customer with a changed mark Consumer; the mark is then never changed for them.",
		},
	],
}
LAYOUT = ("Section Break", "Column Break")


def custom_fields(rules: tuple[str, ...] = (FIRST_REMINDER.name, DUE_DATE.name)) -> dict[str, list[dict]]:
	"""Every custom field of the app by DocType, each with its module; the field Start of Default offers the names of
	the rules the site knows, the first as its default."""
	found: dict[str, list[dict]] = {}
	for group in (SEPA, DUNNING):
		for doctype, fields in group.items():
			for field in fields:
				field = {**field, "module": MODULE}
				if field["fieldname"] == "interest_start":
					field |= {"options": "\n".join(rules), "default": rules[0]}
				found.setdefault(doctype, []).append(field)
	return found


def names() -> list[str]:
	"""The names of the custom fields as Frappe gives them: DocType-fieldname."""
	return sorted(
		f"{doctype}-{field['fieldname']}" for doctype, fields in custom_fields().items() for field in fields
	)
