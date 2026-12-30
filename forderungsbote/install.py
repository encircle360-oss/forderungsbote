"""What installing, migrating and removing the app do beyond what Frappe does with the module.

Installing and migrating make the custom fields of the app (fields.py) or bring them up to date. Installing also takes
over what a site kept for SEPA direct debit in the settings of the print app of the family, Business Document Settings,
where that table exists: the creditor identifier of each company goes to the company where it has none, and the mode
of payment named for direct debit is marked as collected by SEPA direct debit. The print app is not imported; its
table is read by name.

Installing and migrating take ownership of what the app shares with the print app (ownership.py) before Frappe syncs
the files of the apps and again after, since the app that syncs last would otherwise own it; removing the
app first hands it back while that app still ships it, and then keeps its records, custom field and history.

Removing the app takes away what it made: Frappe drops the tables of its DocTypes and removes the module with its
workspace and sidebar; this module removes the custom fields, the rail entry, the block and the history and timeline
entries of the app's DocTypes."""

import frappe

from forderungsbote import fields, ownership
from forderungsbote.about import BLOCK

APP = "forderungsbote"
SIDEBAR = "Forderungsbote"
DOCTYPES = ("SEPA Mandate",)
PRINT_SETTINGS = "Business Document Settings"


def before_install():
	ownership.take()


def before_migrate():
	ownership.take()


def before_uninstall():
	ownership.hand_back()


def after_install():
	ownership.take()
	make_custom_fields()
	take_over_print_settings()


def after_migrate():
	ownership.take()
	make_custom_fields()


def make_custom_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(fields.custom_fields(), update=True)


def remove_custom_fields():
	"""Every custom field of the app, apart from a shared one another installed app still ships."""
	for name in fields.names():
		if name in ownership.SHARED_FIELDS and ownership.shipping_app_of_field(name):
			continue
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)


def take_over_print_settings():
	"""The creditor identifiers and the direct-debit mode of payment from Business Document Settings, where the site
	has that table: a company keeps an identifier it already has, and a mode of payment that is gone is skipped."""
	if not frappe.db.table_exists(PRINT_SETTINGS):
		return
	columns = set(frappe.db.get_table_columns(PRINT_SETTINGS))
	table = frappe.qb.DocType(PRINT_SETTINGS)
	if "creditor_identifier" in columns:
		rows = frappe.qb.from_(table).select(table.name, table.creditor_identifier).run()
		for company, identifier in rows:
			if (
				identifier
				and frappe.db.exists("Company", company)
				and not frappe.db.get_value("Company", company, "sepa_creditor_identifier")
			):
				frappe.db.set_value("Company", company, "sepa_creditor_identifier", identifier)
	if "direct_debit_mode_of_payment" in columns:
		modes = frappe.qb.from_(table).select(table.direct_debit_mode_of_payment).distinct().run(pluck=True)
		for mode in modes:
			if mode and frappe.db.exists("Mode of Payment", mode):
				frappe.db.set_value("Mode of Payment", mode, "sepa_direct_debit", 1)


def after_uninstall():
	"""Frappe removes the module with its workspace and sidebar, but deletes the sidebar without its on_trash, which
	would drop the rows of the rail that lead to it; the dock, the block and the custom fields have no module of their
	own that Frappe removes."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	remove_custom_fields()
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	for doctype in DOCTYPES:
		if doctype in ownership.SHARED_DOCTYPES and ownership.shipping_module(doctype):
			continue
		frappe.db.delete("Version", {"ref_doctype": doctype})
		frappe.db.delete("Comment", {"reference_doctype": doctype})
	frappe.clear_cache()
