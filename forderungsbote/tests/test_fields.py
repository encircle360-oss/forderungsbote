"""The custom fields the app adds to ERPNext, read without a bench: the names other apps rely on
(docs/en/interfaces.md), each of the module of the app, each with a label and a description."""

from unittest import TestCase

from forderungsbote import fields


class CustomFieldsTest(TestCase):
	def test_the_fields_other_apps_rely_on(self):
		self.assertEqual(
			fields.names(),
			[
				"Company-sepa_creditor_identifier",
				"Mode of Payment-sepa_direct_debit",
				"Sales Invoice-sepa_mandate",
			],
		)

	def test_the_types_of_the_sepa_fields(self):
		found = {
			(doctype, field["fieldname"]): (field["fieldtype"], field.get("options"))
			for doctype, group in fields.custom_fields().items()
			for field in group
		}
		self.assertEqual(found[("Sales Invoice", "sepa_mandate")], ("Link", "SEPA Mandate"))
		self.assertEqual(found[("Company", "sepa_creditor_identifier")], ("Data", None))
		self.assertEqual(found[("Mode of Payment", "sepa_direct_debit")], ("Check", None))

	def test_each_field_belongs_to_the_module_and_says_what_it_is(self):
		for doctype, group in fields.custom_fields().items():
			for field in group:
				with self.subTest(field=f"{doctype}-{field['fieldname']}"):
					self.assertEqual(field["module"], "Forderungsbote")
					self.assertTrue(field["label"])
					self.assertTrue(field["description"])
					self.assertTrue(field["insert_after"])
