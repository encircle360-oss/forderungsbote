"""What Forderungsbote shares with the print app of the family on a site: it takes the DocType SEPA Mandate and the
field SEPA Mandate of the Sales Invoice into its module before its files are synced, hands them back before it is
removed while the other app still ships them, keeps them then, and steps aside while the other app's event of the same
name is registered. The other app is stood in for by changing the module and the registered hooks."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from forderungsbote import checks, direct_debit, install, ownership
from forderungsbote.findings import DUPLICATE_HOOK, IDLE_TWIN
from forderungsbote.tests import data

OTHER_MODULE = "Accounts"
TWIN = "briefbote.briefbote.direct_debit.set_mandate"


def setUpModule():
	data.make()


def with_twin(event: str, path: str):
	real = frappe.get_hooks

	def hooks(name=None, *args, **kwargs):
		found = real(name, *args, **kwargs)
		if name == "doc_events":
			found = {
				**found,
				"Sales Invoice": {
					**found.get("Sales Invoice", {}),
					event: [*found["Sales Invoice"][event], path],
				},
			}
		return found

	return mock.patch.object(frappe, "get_hooks", side_effect=hooks)


class TakeTest(data.SiteTestCase):
	def test_the_shared_doctype_and_field_come_into_the_module_of_the_app_and_a_second_run_changes_nothing(
		self,
	):
		frappe.db.set_value("DocType", "SEPA Mandate", "module", OTHER_MODULE, update_modified=False)
		frappe.db.set_value(
			"Custom Field", "Sales Invoice-sepa_mandate", "module", OTHER_MODULE, update_modified=False
		)
		install.before_migrate()
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "module"), "Forderungsbote")
		self.assertEqual(
			frappe.db.get_value("Custom Field", "Sales Invoice-sepa_mandate", "module"), "Forderungsbote"
		)
		modified = frappe.db.get_value("DocType", "SEPA Mandate", "modified")
		ownership.take()
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "modified"), modified)

	def test_an_app_that_syncs_after_this_one_does_not_keep_them(self):
		"""Another app that ships the files re-imports them after Forderungsbote; the step after the migration
		takes them back."""
		frappe.db.set_value("DocType", "SEPA Mandate", "module", OTHER_MODULE, update_modified=False)
		frappe.db.set_value(
			"Custom Field", "Sales Invoice-sepa_mandate", "module", OTHER_MODULE, update_modified=False
		)
		install.after_migrate()
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "module"), "Forderungsbote")
		self.assertEqual(
			frappe.db.get_value("Custom Field", "Sales Invoice-sepa_mandate", "module"), "Forderungsbote"
		)

	def test_no_other_app_on_this_site_ships_them(self):
		self.assertIsNone(ownership.shipping_module("SEPA Mandate"))
		self.assertIsNone(ownership.shipping_app_of_field("Sales Invoice-sepa_mandate"))


class HandBackTest(data.SiteTestCase):
	def test_while_another_app_ships_them_they_go_to_its_module_and_stay(self):
		mandate = data.mandate().insert()
		with (
			mock.patch.object(ownership, "shipping_module", return_value=OTHER_MODULE),
			mock.patch.object(ownership, "shipping_app_of_field", return_value=OTHER_MODULE),
		):
			self.assertEqual(ownership.hand_back(), ({"SEPA Mandate"}, {"Sales Invoice-sepa_mandate"}))
			install.remove_custom_fields()
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "module"), OTHER_MODULE)
		self.assertEqual(
			frappe.db.get_value("Custom Field", "Sales Invoice-sepa_mandate", "module"), OTHER_MODULE
		)
		self.assertTrue(frappe.db.exists("SEPA Mandate", mandate.name))

	def test_without_another_app_nothing_is_handed_back(self):
		self.assertEqual(ownership.hand_back(), (set(), set()))
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "module"), "Forderungsbote")


class PropertyTest(data.SiteTestCase):
	def test_the_app_removes_its_own_property_setters_and_leaves_a_users(self):
		frappe.db.delete("Property Setter", {"doc_type": "Dunning Type", "field_name": "rate_of_interest"})
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocField",
				"doc_type": "Dunning Type",
				"field_name": "rate_of_interest",
				"property": "depends_on",
				"property_type": "Data",
				"value": "eval:1",
			}
		).insert()
		install.make_properties()
		self.assertEqual(
			frappe.db.get_value(
				"Property Setter",
				{"doc_type": "Dunning Type", "field_name": "rate_of_interest", "property": "depends_on"},
				"value",
			),
			"eval:1",
		)
		frappe.db.set_value(
			"Property Setter",
			{"doc_type": "Dunning Type", "field_name": "rate_of_interest", "property": "depends_on"},
			"value",
			"eval:!doc.dunning_level",
		)
		install.make_properties()
		self.assertFalse(
			frappe.db.get_value(
				"Property Setter",
				{"doc_type": "Dunning Type", "field_name": "rate_of_interest", "property": "depends_on"},
				"module",
			)
		)
		install.remove_properties()
		self.assertEqual(
			frappe.db.count(
				"Property Setter", {"doc_type": "Dunning Type", "field_name": "rate_of_interest"}
			),
			1,
		)
		self.assertFalse(
			frappe.db.exists("Property Setter", {"doc_type": "Dunning", "field_name": "superseded_by"})
		)
		frappe.clear_cache()


class UninstallTest(data.SiteTestCase):
	"""Removing the app drops the tables of its module; mandates and the interest periods of Dunnings are records a
	company has to keep."""

	def code(self):
		with self.assertRaises(frappe.ValidationError) as raised:
			install.before_uninstall()
		return str(raised.exception)

	def test_mandates_keep_the_app_from_being_removed_unless_the_site_configuration_allows_it(self):
		data.mandate().insert()
		self.assertIn(install.REMOVE_RECORDS, self.code())
		with mock.patch.dict(frappe.conf, {install.REMOVE_RECORDS: 1}):
			install.before_uninstall()

	def test_while_another_app_ships_the_mandates_they_are_handed_back_and_removal_goes_ahead(self):
		mandate = data.mandate().insert()
		with (
			mock.patch.object(ownership, "shipping_module", return_value=OTHER_MODULE),
			mock.patch.object(ownership, "shipping_app_of_field", return_value=OTHER_MODULE),
		):
			install.before_uninstall()
		self.assertEqual(frappe.db.get_value("DocType", "SEPA Mandate", "module"), OTHER_MODULE)
		self.assertTrue(frappe.db.exists("SEPA Mandate", mandate.name))

	def test_dunnings_with_interest_periods_keep_the_app_from_being_removed(self):
		frappe.get_doc(
			{
				"doctype": "Dunning Interest Period",
				"parent": "Muster-Mahnung-1",
				"parenttype": "Dunning",
				"parentfield": "interest_periods",
				"amount": 1,
			}
		).db_insert()
		self.assertIn(install.REMOVE_RECORDS, self.code())

	def test_the_steps_of_a_removal_commit_nothing_and_change_no_table_so_that_a_dry_run_deletes_nothing(
		self,
	):
		data.mandate().insert()
		with (
			mock.patch.dict(frappe.conf, {install.REMOVE_RECORDS: 1}),
			mock.patch.object(frappe.db, "commit", side_effect=AssertionError("commit")),
			mock.patch.object(frappe.db, "sql_ddl", side_effect=AssertionError("ddl")),
		):
			install.before_uninstall()
			install.after_uninstall()
		frappe.db.rollback()
		frappe.clear_cache()


class TwinTest(data.SiteTestCase):
	def invoice_doc(self):
		return frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": data.COMPANY,
				"customer": data.CUSTOMER,
				"payment_schedule": [{"mode_of_payment": data.DEBIT, "payment_amount": 100}],
			}
		)

	def test_the_mandate_hook_steps_aside_while_the_other_app_has_direct_debit_settings_and_the_check_says_so(
		self,
	):
		data.mandate().insert()
		with (
			with_twin("validate", TWIN),
			mock.patch.object(ownership, "foreign_settings_used", return_value=True),
		):
			self.assertEqual(
				ownership.foreign_twin(
					"Sales Invoice", "validate", "forderungsbote.direct_debit.set_mandate"
				),
				TWIN,
			)
			doc = self.invoice_doc()
			direct_debit.set_mandate(doc, "validate")
			self.assertFalse(doc.get("sepa_mandate"))
			found = checks.findings()
		self.assertEqual(
			[(finding.code, finding.values[0]) for finding in found], [(DUPLICATE_HOOK, "briefbote")]
		)
		self.assertEqual(checks.findings(), [])

	def test_without_its_settings_the_other_app_does_nothing_and_this_one_runs_while_the_check_reports_the_error(
		self,
	):
		mandate = data.mandate().insert()
		with with_twin("validate", TWIN):
			doc = self.invoice_doc()
			direct_debit.set_mandate(doc, "validate")
			self.assertEqual(doc.sepa_mandate, mandate.name)
			found = checks.findings()
		self.assertEqual([(finding.code, finding.values[0]) for finding in found], [(IDLE_TWIN, "briefbote")])

	def test_the_e_invoice_writer_steps_aside_too(self):
		with (
			with_twin("after_einvoice_generation", "briefbote.briefbote.direct_debit.write_einvoice_debit"),
			mock.patch.object(ownership, "foreign_settings_used", return_value=True),
		):
			document = mock.MagicMock()
			direct_debit.write_einvoice_debit(
				frappe._dict(company=data.COMPANY, payment_schedule=[]), "after_einvoice_generation", document
			)
		self.assertEqual(document.mock_calls, [])


class ForeignSettingsTest(IntegrationTestCase):
	"""Whether the print app still has direct-debit settings, read from its table. The table is made for the test as
	the print app has it, so the class commits and cleans up."""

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
		super().tearDownClass()

	def test_an_empty_setting_counts_as_none_and_a_named_mode_as_used(self):
		frappe.db.sql(f"insert into `{self.TABLE}` values (%s, %s, %s)", (data.COMPANY, None, ""))  # noqa: S608 -- the table of the test
		self.assertFalse(ownership.foreign_settings_used())
		frappe.db.sql(f"update `{self.TABLE}` set direct_debit_mode_of_payment = %s", (data.DEBIT,))  # noqa: S608 -- the table of the test
		self.assertTrue(ownership.foreign_settings_used())
