"""Invented data for the tests of the site: two companies with ERPNext's standard chart of accounts, a business and a
private customer, their bank accounts at an invented bank, an item, a price list, a mode of payment collected by SEPA
direct debit and one paid by transfer, and Sales Invoices with a payment schedule whose due dates are counted from
today. Every name is looked up before it is made, so a second run finds it; `make` commits, because the data stands
under every test class.

The creditor identifier is the example of the Deutsche Bundesbank and the IBANs are example IBANs of German banking
literature, all with valid check digits."""

from datetime import date, timedelta

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today
from frappe.utils.nestedset import get_root_of

COMPANY = "Muster Handel GmbH"
ABBR = "MHG"
OTHER_COMPANY = "Beispiel Werk GmbH"
OTHER_ABBR = "BWG"
CUSTOMER = "Muster Kunde AG"
OTHER_CUSTOMER = "Beispiel Bau GmbH"
CONSUMER = "Erika Mustermann"
BANK = "Musterbank"
CUSTOMER_IBAN = "DE89370400440532013000"
OTHER_IBAN = "DE75512108001245126199"
CONSUMER_IBAN = "DE12500105170648489890"
IBANS = {CUSTOMER: CUSTOMER_IBAN, OTHER_CUSTOMER: OTHER_IBAN, CONSUMER: CONSUMER_IBAN}
COMPANY_IBAN = "DE02120300000000202051"
CREDITOR_IDENTIFIER = "DE98ZZZ09999999999"
ITEM = "MUSTER-LEISTUNG"
PRICE_LIST = "Muster Verkauf"
DEBIT = "Muster-Lastschrift"
TRANSFER = "Muster-Überweisung"
COMPANY_ACCOUNT = f"Geschäftskonto - {BANK}"


class SiteTestCase(IntegrationTestCase):
	"""A test class whose tests each leave the site as they found it: Frappe rolls back only at the end of the class,
	so what a test makes is rolled back when it ends."""

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.rollback)


def days(count: int):
	return getdate(add_days(today(), count))


def account(name: str, abbr: str = ABBR) -> str:
	return f"{name} - {abbr}"


def leaf(doctype: str) -> str:
	"""A group of the tree that is no group itself, as a party or an item needs one."""
	found = frappe.db.get_value(doctype, {"is_group": 0}, "name", order_by="name")
	if found:
		return found
	field = frappe.scrub(doctype) + "_name"
	return (
		frappe.get_doc(
			{"doctype": doctype, field: "Muster", f"parent_{frappe.scrub(doctype)}": get_root_of(doctype)}
		)
		.insert(ignore_permissions=True)
		.name
	)


def ensure(doctype: str, name: str, values: dict) -> str:
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	return name


def make_account(name: str, parent: str, root_type: str, account_type: str = "", abbr: str = ABBR) -> str:
	if not frappe.db.exists("Account", account(name, abbr)):
		company = COMPANY if abbr == ABBR else OTHER_COMPANY
		parent_account = frappe.db.get_value(
			"Account", {"account_name": parent, "company": company, "is_group": 1}, "name"
		)
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": name,
				"parent_account": parent_account,
				"company": company,
				"root_type": root_type,
				"account_type": account_type,
			}
		).insert(ignore_permissions=True)
	return account(name, abbr)


def make_company(name: str, abbr: str) -> None:
	if frappe.db.exists("Company", name):
		return
	frappe.get_doc(
		{
			"doctype": "Company",
			"company_name": name,
			"abbr": abbr,
			"default_currency": "EUR",
			"country": "Germany",
			"create_chart_of_accounts_based_on": "Standard Template",
			"chart_of_accounts": "Standard",
		}
	).insert(ignore_permissions=True)


def make() -> None:
	"""Everything the tests of the site stand on; committed."""
	from erpnext.setup.setup_wizard.operations.install_fixtures import install
	from frappe.desk.page.setup_wizard.install_fixtures import update_genders

	if not frappe.db.exists("Company", COMPANY):
		update_genders()
		install("Germany")
	for year in sorted({days(-800).year, days(0).year, days(400).year}):
		if not frappe.db.exists("Fiscal Year", {"year_start_date": f"{year}-01-01"}):
			frappe.get_doc(
				{
					"doctype": "Fiscal Year",
					"year": f"Muster {year}",
					"year_start_date": f"{year}-01-01",
					"year_end_date": f"{year}-12-31",
				}
			).insert(ignore_permissions=True)
	make_company(COMPANY, ABBR)
	make_company(OTHER_COMPANY, OTHER_ABBR)
	make_account("Zinserträge", "Indirect Income", "Income", "Income Account")
	make_account("Geschäftskonto", "Bank Accounts", "Asset", "Bank")
	ensure("Bank", BANK, {"bank_name": BANK, "swift_number": "MUSTDEB1XXX"})
	ensure(
		"Bank Account",
		COMPANY_ACCOUNT,
		{
			"account_name": "Geschäftskonto",
			"bank": BANK,
			"account": account("Geschäftskonto"),
			"is_company_account": 1,
			"company": COMPANY,
			"iban": COMPANY_IBAN,
		},
	)
	for name, kind in ((CUSTOMER, "Company"), (OTHER_CUSTOMER, "Company"), (CONSUMER, "Individual")):
		ensure(
			"Customer",
			name,
			{
				"customer_name": name,
				"customer_type": kind,
				"customer_group": leaf("Customer Group"),
				"territory": leaf("Territory"),
			},
		)
	ensure(
		"Item",
		ITEM,
		{"item_code": ITEM, "item_group": leaf("Item Group"), "stock_uom": "Nos", "is_stock_item": 0},
	)
	ensure(
		"Price List",
		PRICE_LIST,
		{"price_list_name": PRICE_LIST, "currency": "EUR", "selling": 1, "buying": 0, "enabled": 1},
	)
	ensure("Mode of Payment", DEBIT, {"mode_of_payment": DEBIT, "type": "Bank", "sepa_direct_debit": 1})
	ensure("Mode of Payment", TRANSFER, {"mode_of_payment": TRANSFER, "type": "Bank"})
	if frappe.db.exists("Currency", "USD"):
		frappe.db.set_value("Currency", "USD", "enabled", 1)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the data stands under every test class


def customer_bank_account(customer: str = CUSTOMER, iban: str | None = None) -> str:
	"""The account of a customer at the invented bank."""
	iban = iban or IBANS[customer]
	name = frappe.db.get_value("Bank Account", {"party_type": "Customer", "party": customer, "iban": iban})
	if name:
		return name
	return (
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": f"Konto {customer}",
				"bank": BANK,
				"party_type": "Customer",
				"party": customer,
				"iban": iban,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def mandate(
	reference: str = "MDT-2026-0001",
	company: str = COMPANY,
	customer: str = CUSTOMER,
	**values,
):
	"""A new SEPA mandate with the account of its customer, not yet saved."""
	values.setdefault("bank_account", customer_bank_account(customer))
	return frappe.get_doc(
		{
			"doctype": "SEPA Mandate",
			"company": company,
			"customer": customer,
			"mandate_reference": reference,
			"date_of_signature": days(-100),
			**values,
		}
	)


def invoice(
	amount: float = 1000,
	*,
	due: int | date | tuple[int | date, ...] = 14,
	modes: tuple[str | None, ...] | None = None,
	customer: str = CUSTOMER,
	company: str = COMPANY,
	posted: int | date | None = None,
	submit: bool = False,
	**values,
):
	"""A Sales Invoice with one row of its payment schedule for each day of `due`, a date or counted from today, in equal
	parts, each with its mode of payment; posted 30 days before the first due date unless `posted` says otherwise.
	Inserted, and submitted when asked."""
	dues = tuple(
		day if isinstance(day, date) else days(day) for day in ((due,) if not isinstance(due, tuple) else due)
	)
	modes = modes or (None,) * len(dues)
	part = round(amount / len(dues), 2)
	parts = [part] * (len(dues) - 1) + [round(amount - part * (len(dues) - 1), 2)]
	abbr = ABBR if company == COMPANY else OTHER_ABBR
	document = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": company,
			"customer": customer,
			"posting_date": min(dues) - timedelta(days=30)
			if posted is None
			else posted
			if isinstance(posted, date)
			else days(posted),
			"set_posting_time": 1,
			"due_date": max(dues),
			"currency": "EUR",
			"conversion_rate": 1,
			"selling_price_list": PRICE_LIST,
			"plc_conversion_rate": 1,
			"ignore_pricing_rule": 1,
			"debit_to": frappe.db.get_value("Company", company, "default_receivable_account"),
			"items": [
				{
					"item_code": ITEM,
					"qty": 1,
					"rate": amount,
					"income_account": frappe.db.get_value("Company", company, "default_income_account")
					or account("Sales", abbr),
					"cost_center": frappe.db.get_value("Company", company, "cost_center"),
				}
			],
			"payment_schedule": [
				{
					"due_date": day,
					"invoice_portion": round(value * 100 / amount, 6),
					"payment_amount": value,
					"mode_of_payment": mode,
				}
				for day, value, mode in zip(dues, parts, modes, strict=True)
			],
			**values,
		}
	).insert(ignore_permissions=True)
	if submit:
		document.submit()
	return document
