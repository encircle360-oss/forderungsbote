"""The SEPA direct debit in the e-invoice of an invoice the company collects as a whole: the hook that eu_einvoice
calls after building its document (after_einvoice_generation), first on a document of drafthorse, the library of
eu_einvoice, where the bench has it, then through eu_einvoice itself, checked by its own rules. CI runs the module
again after installing eu_einvoice; without it the tests that need it skip."""

import unittest
from xml.etree import ElementTree

import frappe

from forderungsbote import direct_debit, hooks
from forderungsbote.tests import data

RAM = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"
REFERENCE = "MDT-2026-0001"
# The rules of EN 16931 and of XRechnung about payment means, credit transfer and direct debit.
PAYMENT_RULES = ("BR-49", "BR-50", "BR-61", "BR-62", "BR-63", "BR-64", "BR-DE-25", "BR-DE-30", "BR-DE-31")


def setUpModule():
	data.make()


def drafthorse_document():
	"""A document as eu_einvoice writes it for an invoice of two instalments: a transfer to the account of the company
	(BG-16, BG-17) and a term for each instalment (BT-20)."""
	from drafthorse.models.document import Document
	from drafthorse.models.payment import PaymentMeans, PaymentTerms

	document = Document()
	means = PaymentMeans()
	means.type_code = "58"
	means.payee_account.iban = data.COMPANY_IBAN
	means.payee_account.account_name = data.COMPANY
	means.payee_institution.bic = "MUSTDEB1XXX"
	document.trade.settlement.payment_means.add(means)
	for _ in range(2):
		document.trade.settlement.terms.add(PaymentTerms())
	return document


def settlement_xml(document) -> ElementTree.Element:
	return ElementTree.fromstring(ElementTree.tostring(document.trade.settlement.to_etree()))


class EInvoiceDebitCase(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_value("Company", data.COMPANY, "sepa_creditor_identifier", data.CREDITOR_IDENTIFIER)
		self.mandate = data.mandate(REFERENCE).insert()


class DrafthorseDebitTest(EInvoiceDebitCase):
	@classmethod
	def setUpClass(cls):
		try:
			import drafthorse  # noqa: F401
		except ImportError:
			raise unittest.SkipTest("drafthorse comes with eu_einvoice, which this bench lacks") from None
		super().setUpClass()

	def written(self, invoice):
		document = drafthorse_document()
		direct_debit.write_einvoice_debit(invoice, "after_einvoice_generation", document)
		return settlement_xml(document)

	def test_a_debited_invoice_carries_code_59_mandate_identifier_and_the_debited_account(self):
		settlement = self.written(data.invoice(due=(14, 44), modes=(data.DEBIT, data.DEBIT)))
		self.assertEqual(settlement.findtext(f"{RAM}CreditorReferenceID"), data.CREDITOR_IDENTIFIER)
		(means,) = settlement.findall(f"{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "59")
		self.assertEqual(
			means.findtext(f"{RAM}PayerPartyDebtorFinancialAccount/{RAM}IBANID"), data.CUSTOMER_IBAN
		)
		self.assertIsNone(means.find(f"{RAM}PayeePartyCreditorFinancialAccount"))
		self.assertIsNone(means.find(f"{RAM}PayeeSpecifiedCreditorFinancialInstitution"))
		self.assertEqual(
			[
				term.findtext(f"{RAM}DirectDebitMandateID")
				for term in settlement.findall(f"{RAM}SpecifiedTradePaymentTerms")
			],
			[REFERENCE, REFERENCE],
		)

	def test_a_mixed_schedule_stays_as_eu_einvoice_wrote_it(self):
		self.assert_untouched(self.written(data.invoice(due=(14, 44), modes=(data.TRANSFER, data.DEBIT))))

	def test_without_creditor_identifier_nothing_is_written(self):
		frappe.db.set_value("Company", data.COMPANY, "sepa_creditor_identifier", None)
		self.assert_untouched(self.written(data.invoice(modes=(data.DEBIT,))))

	def test_an_invoice_that_names_no_mandate_is_left_alone(self):
		data.mandate("MDT-2026-0002").insert()
		invoice = data.invoice(modes=(data.DEBIT,))
		self.assertFalse(invoice.get("sepa_mandate"))
		self.assert_untouched(self.written(invoice))

	def test_the_e_invoice_carries_the_mandate_the_invoice_names_with_its_account(self):
		other = data.mandate("MDT-2026-0002").insert()
		settlement = self.written(data.invoice(modes=(data.DEBIT,), sepa_mandate=other.name))
		self.assertEqual(settlement.findtext(f".//{RAM}DirectDebitMandateID"), "MDT-2026-0002")
		(means,) = settlement.findall(f"{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "59")
		self.assertEqual(
			means.findtext(f"{RAM}PayerPartyDebtorFinancialAccount/{RAM}IBANID"), data.CUSTOMER_IBAN
		)

	def test_a_mode_no_longer_marked_as_direct_debit_writes_nothing(self):
		invoice = data.invoice(modes=(data.DEBIT,))
		frappe.db.set_value("Mode of Payment", data.DEBIT, "sepa_direct_debit", 0)
		self.assert_untouched(self.written(invoice))

	def assert_untouched(self, settlement: ElementTree.Element):
		self.assertIsNone(settlement.find(f"{RAM}CreditorReferenceID"))
		(means,) = settlement.findall(f"{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "58")
		self.assertEqual(
			means.findtext(f"{RAM}PayeePartyCreditorFinancialAccount/{RAM}IBANID"), data.COMPANY_IBAN
		)
		self.assertIsNone(settlement.find(f".//{RAM}DirectDebitMandateID"))


class EuEInvoiceDebitTest(EInvoiceDebitCase):
	"""The XML eu_einvoice generates for a debited invoice, with the hook of Forderungsbote in its place."""

	@classmethod
	def setUpClass(cls):
		if "eu_einvoice" not in frappe.get_installed_apps():
			raise unittest.SkipTest(
				"eu_einvoice is not installed; CI runs this module again after installing it"
			)
		super().setUpClass()

	def xml(self, invoice, profile: str) -> str:
		from eu_einvoice.european_e_invoice.einvoice import get_einvoice

		invoice.einvoice_profile = profile
		return get_einvoice(invoice).decode()

	def payment_errors(self, xml: str, profile: str) -> list[str]:
		from eu_einvoice.schematron import get_validation_errors
		from eu_einvoice.utils import EInvoiceProfile

		errors, _warnings = get_validation_errors(xml, EInvoiceProfile(profile))
		return [error for error in errors if any(rule in error for rule in PAYMENT_RULES)]

	def test_the_e_invoice_of_a_debited_invoice_carries_the_debit_and_meets_the_payment_rules_of_en_16931(
		self,
	):
		xml = self.xml(data.invoice(modes=(data.DEBIT,), submit=True), "EN 16931")
		root = ElementTree.fromstring(xml)
		self.assertEqual(root.findtext(f".//{RAM}CreditorReferenceID"), data.CREDITOR_IDENTIFIER)
		(means,) = root.findall(f".//{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "59")
		self.assertEqual(
			means.findtext(f"{RAM}PayerPartyDebtorFinancialAccount/{RAM}IBANID"), data.CUSTOMER_IBAN
		)
		self.assertIsNone(means.find(f"{RAM}PayeePartyCreditorFinancialAccount"))
		self.assertEqual(root.findtext(f".//{RAM}DirectDebitMandateID"), REFERENCE)
		self.assertEqual(self.payment_errors(xml, "EN 16931"), [])

	def test_the_xrechnung_of_a_debited_invoice_meets_the_national_rules_of_the_direct_debit(self):
		"""BR-DE-25-a/b, BR-DE-30 and BR-DE-31: a SEPA direct debit carries creditor identifier and debited account
		and no credit transfer."""
		xml = self.xml(data.invoice(modes=(data.DEBIT,), submit=True), "XRECHNUNG")
		errors = self.payment_errors(xml, "XRECHNUNG")
		self.assertEqual(errors, [])
		self.assertEqual([error for error in errors if "BR-DE-31" in error], [])
		root = ElementTree.fromstring(xml)
		(means,) = root.findall(f".//{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(
			means.findtext(f"{RAM}PayerPartyDebtorFinancialAccount/{RAM}IBANID"), data.CUSTOMER_IBAN
		)

	def test_an_invoice_paid_by_transfer_carries_no_debit(self):
		root = ElementTree.fromstring(self.xml(data.invoice(modes=(data.TRANSFER,), submit=True), "EN 16931"))
		self.assertIsNone(root.find(f".//{RAM}DirectDebitMandateID"))
		self.assertIsNone(root.find(f".//{RAM}CreditorReferenceID"))


class DirectDebitHookTest(unittest.TestCase):
	def test_the_debit_is_hooked_into_the_e_invoice_of_a_sales_invoice(self):
		self.assertEqual(
			hooks.doc_events["Sales Invoice"]["after_einvoice_generation"],
			"forderungsbote.direct_debit.write_einvoice_debit",
		)

	def test_the_app_does_not_ask_for_eu_einvoice(self):
		self.assertEqual(hooks.required_apps, ["frappe/erpnext"])
