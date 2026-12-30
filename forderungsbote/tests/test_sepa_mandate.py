"""The SEPA mandates of the customers on a site: what they accept, and who may read a mandate."""

import frappe

from forderungsbote import sepa
from forderungsbote.tests import data

REFERENCE = "MDT-2026-0001"


def setUpModule():
	data.make()


class SepaMandateTest(data.SiteTestCase):
	def test_a_mandate_keeps_company_customer_reference_scheme_sequence_and_the_iban_of_its_account(self):
		account = data.customer_bank_account()
		saved = data.mandate(bank_account=account, scheme=sepa.B2B, sequence_type=sepa.ONE_OFF).insert()
		self.assertEqual(
			(
				saved.company,
				saved.customer,
				saved.mandate_reference,
				saved.scheme,
				saved.sequence_type,
				saved.iban,
			),
			(data.COMPANY, data.CUSTOMER, REFERENCE, sepa.B2B, sepa.ONE_OFF, data.CUSTOMER_IBAN),
		)

	def test_a_mandate_is_core_and_recurring_unless_chosen(self):
		saved = data.mandate().insert()
		self.assertEqual((saved.scheme, saved.sequence_type), (sepa.CORE, sepa.RECURRING))

	def test_company_customer_reference_and_account_are_required(self):
		for field in ("company", "customer", "mandate_reference", "bank_account"):
			with self.subTest(field=field):
				mandate = data.mandate()
				mandate.set(field, None)
				self.assertRaises(frappe.MandatoryError, mandate.insert)

	def test_a_reference_outside_the_rule_of_sepa_is_refused(self):
		for reference in ("X" * 36, "MDT_1", "/MDT1", "MDT//1"):
			with self.subTest(reference=reference):
				self.assertRaises(frappe.ValidationError, data.mandate(reference).insert)

	def test_a_reference_is_unique_per_company_without_regard_to_case(self):
		data.mandate().insert()
		self.assertRaises(
			frappe.ValidationError, data.mandate(customer=data.OTHER_CUSTOMER, disabled=1).insert
		)
		self.assertRaises(
			frappe.ValidationError, data.mandate(REFERENCE.lower(), customer=data.OTHER_CUSTOMER).insert
		)
		data.mandate(company=data.OTHER_COMPANY).insert()

	def test_a_customer_may_give_a_company_several_enabled_mandates(self):
		data.mandate().insert()
		data.mandate("MDT-2026-0002", scheme=sepa.B2B).insert()
		data.mandate("MDT-2026-0003").insert()
		self.assertEqual(
			frappe.db.count(
				"SEPA Mandate", {"company": data.COMPANY, "customer": data.CUSTOMER, "disabled": 0}
			),
			3,
		)

	def test_a_customer_has_at_most_one_default_among_the_enabled_mandates_of_a_company(self):
		data.mandate(is_default=1).insert()
		self.assertRaises(frappe.ValidationError, data.mandate("MDT-2026-0002", is_default=1).insert)
		data.mandate("MDT-2026-0003", is_default=1, disabled=1).insert()
		data.mandate("MDT-2026-0004", is_default=1, company=data.OTHER_COMPANY).insert()
		data.mandate("MDT-2026-0005", is_default=1, customer=data.OTHER_CUSTOMER).insert()

	def test_enabling_a_second_default_is_refused(self):
		data.mandate(is_default=1).insert()
		second = data.mandate("MDT-2026-0002", is_default=1, disabled=1).insert()
		second.disabled = 0
		self.assertRaises(frappe.ValidationError, second.save)

	def test_the_account_must_be_one_of_the_customer(self):
		other = data.customer_bank_account(data.OTHER_CUSTOMER, data.OTHER_IBAN)
		self.assertRaises(frappe.ValidationError, data.mandate(bank_account=other).insert)
		self.assertRaises(frappe.ValidationError, data.mandate(bank_account=data.COMPANY_ACCOUNT).insert)

	def test_the_account_must_have_an_iban(self):
		without = frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": "Konto ohne IBAN",
				"bank": data.BANK,
				"party_type": "Customer",
				"party": data.CUSTOMER,
			}
		).insert()
		self.assertRaises(frappe.ValidationError, data.mandate(bank_account=without.name).insert)

	def test_the_doctype_belongs_to_the_module_of_the_app(self):
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "module"), "Forderungsbote")
