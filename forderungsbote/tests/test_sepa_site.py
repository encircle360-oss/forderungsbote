"""SEPA direct debit on a site beside the mandates: the custom fields the app adds, the creditor identifier of a
company, the functions other apps call (docs/en/interfaces.md), and what installing takes over from the settings of
the print app."""

import frappe
from frappe.tests import IntegrationTestCase

from forderungsbote import api, fields, install, sepa
from forderungsbote.tests import data


def setUpModule():
	data.make()


class CustomFieldsOnTheSiteTest(data.SiteTestCase):
	def test_every_custom_field_exists_once_in_the_module_of_the_app(self):
		for name in fields.names():
			with self.subTest(field=name):
				self.assertEqual(frappe.db.get_value("Custom Field", name, "module"), "Forderungsbote")

	def test_a_second_run_changes_nothing(self):
		install.make_custom_fields()
		self.assertEqual(
			frappe.db.count("Custom Field", {"name": ("in", fields.names())}), len(fields.names())
		)


class CreditorIdentifierTest(data.SiteTestCase):
	def save(self, value: str | None):
		company = frappe.get_doc("Company", data.COMPANY)
		company.sepa_creditor_identifier = value
		company.save()
		return company

	def test_a_valid_identifier_is_kept_without_spaces_in_capitals(self):
		self.assertEqual(
			self.save("de98 zzz0 9999 9999 99").sepa_creditor_identifier, data.CREDITOR_IDENTIFIER
		)
		self.assertEqual(api.creditor_identifier(data.COMPANY), data.CREDITOR_IDENTIFIER)

	def test_an_identifier_with_wrong_check_digits_is_refused(self):
		self.assertRaises(frappe.ValidationError, self.save, "DE97ZZZ09999999999")

	def test_no_identifier_is_allowed(self):
		self.assertFalse(self.save(None).sepa_creditor_identifier)
		self.assertIsNone(api.creditor_identifier(data.COMPANY))


class InterfaceTest(data.SiteTestCase):
	def test_the_mode_of_payment_declares_the_direct_debit(self):
		self.assertTrue(api.is_sepa_direct_debit(data.DEBIT))
		self.assertFalse(api.is_sepa_direct_debit(data.TRANSFER))
		self.assertFalse(api.is_sepa_direct_debit(None))
		self.assertFalse(api.is_sepa_direct_debit("Muster-Unbekannt"))
		self.assertIn(data.DEBIT, api.sepa_direct_debit_modes())
		self.assertNotIn(data.TRANSFER, api.sepa_direct_debit_modes())

	def test_the_declaration_is_answered_to_a_user_without_rights_on_mode_of_payment(self):
		user = "forderungsbote-sales@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": user,
					"first_name": "Muster",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert()
		frappe.set_user(user)
		try:
			self.assertFalse(frappe.has_permission("Mode of Payment", "read"))
			self.assertTrue(api.is_sepa_direct_debit(data.DEBIT))
			self.assertIn(data.DEBIT, api.sepa_direct_debit_modes())
		finally:
			frappe.set_user("Administrator")

	def test_a_mandate_reads_with_the_codes_of_a_collection_file_and_the_iban_now(self):
		mandate = data.mandate(
			bank_account=data.customer_bank_account(), scheme=sepa.B2B, sequence_type=sepa.ONE_OFF
		).insert()
		found = api.sepa_mandate(mandate.name)
		self.assertEqual(
			{
				key: found[key]
				for key in ("company", "customer", "mandate_reference", "scheme_code", "sequence_code")
			},
			{
				"company": data.COMPANY,
				"customer": data.CUSTOMER,
				"mandate_reference": "MDT-2026-0001",
				"scheme_code": "B2B",
				"sequence_code": "OOFF",
			},
		)
		self.assertEqual(
			(found["iban"], found["disabled"], found["is_default"]), (data.CUSTOMER_IBAN, False, False)
		)
		self.assertIsNone(api.sepa_mandate(None))
		self.assertIsNone(api.sepa_mandate("MDT-99999"))


class TakeOverPrintSettingsTest(IntegrationTestCase):
	"""Installing on a site that kept the creditor identifier and the direct-debit mode in Business Document Settings
	takes both over. The table is made for the test as the print app has it, so the class commits and cleans up."""

	TABLE = "tabBusiness Document Settings"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.sql_ddl(
			f"create table if not exists `{cls.TABLE}` (name varchar(140) primary key, "
			"creditor_identifier varchar(140), direct_debit_mode_of_payment varchar(140))"
		)

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.db.sql_ddl(f"drop table if exists `{cls.TABLE}`")
		frappe.db.set_value("Company", data.OTHER_COMPANY, "sepa_creditor_identifier", None)
		frappe.db.set_value("Mode of Payment", data.TRANSFER, "sepa_direct_debit", 0)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- undoes what the class committed with its table
		super().tearDownClass()

	def test_identifier_and_mode_are_taken_over_where_the_site_has_none(self):
		frappe.db.set_value("Company", data.COMPANY, "sepa_creditor_identifier", "DE98ABC09999999999")
		frappe.db.sql(
			f"insert into `{self.TABLE}` values (%s, %s, %s), (%s, %s, %s)",  # noqa: S608 -- the table of the test
			(
				data.COMPANY,
				data.CREDITOR_IDENTIFIER,
				data.TRANSFER,
				data.OTHER_COMPANY,
				data.CREDITOR_IDENTIFIER,
				None,
			),
		)
		install.take_over_print_settings()
		self.assertEqual(
			frappe.db.get_value("Company", data.COMPANY, "sepa_creditor_identifier"), "DE98ABC09999999999"
		)
		self.assertEqual(
			frappe.db.get_value("Company", data.OTHER_COMPANY, "sepa_creditor_identifier"),
			data.CREDITOR_IDENTIFIER,
		)
		self.assertEqual(frappe.db.get_value("Mode of Payment", data.TRANSFER, "sepa_direct_debit"), 1)
