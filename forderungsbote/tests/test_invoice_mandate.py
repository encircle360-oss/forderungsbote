"""The SEPA mandate a Sales Invoice names on a site: which one a draft gets when it names none, which one it may
name, and that a copy keeps it."""

import frappe

from forderungsbote import direct_debit
from forderungsbote.tests import data


def setUpModule():
	data.make()


class InvoiceMandateTest(data.SiteTestCase):
	def saved(self, doc):
		"""The invoice as the event validate leaves it when a draft is saved."""
		direct_debit.set_mandate(doc, "validate")
		return doc

	def debited(self):
		return data.invoice(modes=(data.DEBIT,))

	def test_the_sales_invoice_has_the_field(self):
		field = frappe.get_meta("Sales Invoice").get_field("sepa_mandate")
		self.assertEqual((field.fieldtype, field.options), ("Link", "SEPA Mandate"))

	def test_saving_a_draft_gives_it_the_only_enabled_mandate_of_its_company_and_customer(self):
		only = data.mandate().insert()
		data.mandate("MDT-2026-0002", disabled=1).insert()
		data.mandate("MDT-2026-0003", company=data.OTHER_COMPANY).insert()
		self.assertEqual(self.debited().sepa_mandate, only.name)

	def test_of_several_enabled_mandates_a_draft_gets_the_default(self):
		data.mandate().insert()
		default = data.mandate("MDT-2026-0002", is_default=1).insert()
		self.assertEqual(self.debited().sepa_mandate, default.name)

	def test_of_several_enabled_mandates_without_a_default_a_draft_gets_none(self):
		data.mandate().insert()
		data.mandate("MDT-2026-0002").insert()
		self.assertFalse(self.debited().get("sepa_mandate"))

	def test_a_mandate_chosen_on_the_invoice_stays(self):
		data.mandate(is_default=1).insert()
		chosen = data.mandate("MDT-2026-0002").insert()
		doc = data.invoice(modes=(data.DEBIT,), sepa_mandate=chosen.name)
		self.assertEqual(doc.sepa_mandate, chosen.name)

	def test_an_invoice_that_debits_nothing_gets_no_mandate(self):
		data.mandate().insert()
		self.assertFalse(data.invoice(modes=(data.TRANSFER,)).get("sepa_mandate"))
		self.assertFalse(data.invoice().get("sepa_mandate"))

	def test_a_mixed_schedule_gets_the_mandate_for_its_debited_rows(self):
		only = data.mandate().insert()
		self.assertEqual(
			data.invoice(due=(14, 44), modes=(data.TRANSFER, data.DEBIT)).sepa_mandate, only.name
		)

	def test_a_mandate_of_another_company_or_customer_is_refused(self):
		for other in (
			data.mandate("MDT-2026-0002", company=data.OTHER_COMPANY).insert(),
			data.mandate("MDT-2026-0003", customer=data.OTHER_CUSTOMER).insert(),
		):
			with self.subTest(mandate=other.mandate_reference):
				self.assertRaises(
					frappe.ValidationError, data.invoice, modes=(data.DEBIT,), sepa_mandate=other.name
				)

	def test_a_disabled_mandate_is_refused(self):
		disabled = data.mandate(disabled=1).insert()
		self.assertRaises(
			frappe.ValidationError, data.invoice, modes=(data.DEBIT,), sepa_mandate=disabled.name
		)

	def test_a_submitted_invoice_keeps_a_mandate_disabled_since(self):
		"""Only saving a draft or submitting it checks the mandate; cancelling a submitted invoice does not."""
		mandate = data.mandate().insert()
		doc = data.invoice(modes=(data.DEBIT,), submit=True)
		frappe.db.set_value("SEPA Mandate", mandate.name, "disabled", 1)
		doc._action = "cancel"
		self.saved(doc)
		self.assertEqual(doc.sepa_mandate, mandate.name)

	def test_a_copy_of_the_invoice_keeps_its_mandate(self):
		"""An amendment, a duplicate and the copies of a recurring invoice are made with frappe.copy_doc."""
		data.mandate().insert()
		chosen = data.mandate("MDT-2026-0002").insert()
		doc = data.invoice(modes=(data.DEBIT,), sepa_mandate=chosen.name)
		self.assertEqual(frappe.copy_doc(doc).sepa_mandate, chosen.name)
