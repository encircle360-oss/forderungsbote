"""The custom fields the app adds to ERPNext, read without a bench: the names other apps rely on
(docs/en/interfaces.md), each of the module of the app, each with a label and a description."""

import itertools
from unittest import TestCase

from forderungsbote import fields


class CustomFieldsTest(TestCase):
	def test_the_fields_other_apps_rely_on(self):
		self.assertEqual(
			fields.names(),
			[
				"Company-sepa_creditor_identifier",
				"Customer-consumer",
				"Customer-consumer_set_by_hand",
				"Dunning Letter Text-letter_title",
				"Dunning Type-actions_section",
				"Dunning Type-customer_kind",
				"Dunning Type-dunning_actions",
				"Dunning Type-dunning_level",
				"Dunning Type-flat_sum_basis",
				"Dunning Type-interest_spread",
				"Dunning Type-interest_start",
				"Dunning Type-level_column",
				"Dunning Type-level_section",
				"Dunning Type-payment_days",
				"Dunning Type-reference_interest_rate",
				"Dunning Type-wait_days",
				"Dunning-applied_flat_sum_basis",
				"Dunning-applied_spread",
				"Dunning-charges_not_carried",
				"Dunning-charges_note",
				"Dunning-customer_kind",
				"Dunning-interest_periods",
				"Dunning-interest_periods_section",
				"Dunning-interest_problem",
				"Dunning-interest_series",
				"Dunning-letter_fingerprint",
				"Dunning-letter_outdated",
				"Dunning-letter_title",
				"Dunning-payment_deadline",
				"Dunning-waiver_reason",
				"Dunning-without_charges",
				"Mode of Payment-collected_by_creditor",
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
					self.assertTrue(field["insert_after"])
					if field["fieldtype"] not in fields.LAYOUT:
						self.assertTrue(field["label"])
						self.assertTrue(field["description"])


class DunningFieldsTest(TestCase):
	def test_the_level_fields_follow_one_another_after_the_fields_of_erpnext(self):
		group = fields.DUNNING["Dunning Type"]
		self.assertEqual(group[0]["insert_after"], "column_break_13")
		for before, after in itertools.pairwise(group):
			with self.subTest(field=after["fieldname"]):
				self.assertEqual(after["insert_after"], before["fieldname"])

	def test_the_choices_of_kind_flat_sum_and_start_of_default(self):
		from forderungsbote import claim, levels

		found = {field["fieldname"]: field for field in fields.custom_fields()["Dunning Type"]}
		self.assertEqual(found["customer_kind"]["options"].split("\n"), list(levels.KINDS))
		self.assertEqual(found["flat_sum_basis"]["options"].split("\n"), list(levels.FLAT_SUM_BASES))
		self.assertEqual(
			found["interest_start"]["options"].split("\n"), [rule.name for rule in claim.BUILT_IN]
		)
		self.assertEqual(found["interest_start"]["default"], claim.FIRST_REMINDER.name)

	def test_the_start_of_default_offers_the_rules_of_the_site(self):
		found = {
			field["fieldname"]: field for field in fields.custom_fields(("Rule A", "Rule B"))["Dunning Type"]
		}
		self.assertEqual(
			(found["interest_start"]["options"], found["interest_start"]["default"]),
			("Rule A\nRule B", "Rule A"),
		)
