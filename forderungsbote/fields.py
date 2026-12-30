"""The custom fields Forderungsbote adds to DocTypes of ERPNext, without Frappe: install.py makes them on every install
and migrate and removes them with the app. Each belongs to the module Forderungsbote."""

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
		}
	],
}


def custom_fields() -> dict[str, list[dict]]:
	"""Every custom field of the app by DocType, each with its module."""
	found: dict[str, list[dict]] = {}
	for group in (SEPA,):
		for doctype, fields in group.items():
			found.setdefault(doctype, []).extend({**field, "module": MODULE} for field in fields)
	return found


def names() -> list[str]:
	"""The names of the custom fields as Frappe gives them: DocType-fieldname."""
	return sorted(
		f"{doctype}-{field['fieldname']}" for doctype, fields in custom_fields().items() for field in fields
	)
