"""What Forderungsbote owns that another app of the family shipped before it, and how it takes and hands back that
ownership on a site where both are installed.

Frappe re-imports the DocType of an app's file when the file has changed, and removing an app drops the DocTypes of its
module. A DocType that two installed apps ship under one name therefore belongs to whichever app synced it last, and
removing that app drops its table with every record. So Forderungsbote sets the module of the DocType and of the
custom field it shares to its own before Frappe syncs its files (before_install, before_migrate), and hands them to the
other app's module before it is removed itself while that app still ships them (before_uninstall). Its document events
step aside while the other app's event of the same name is still registered, so that nothing runs twice, as long as that app still has direct-debit settings of its own; without them its event finds nothing to do, and Forderungsbote's runs."""

import json
import os
from pathlib import Path

import frappe

MODULE = "Forderungsbote"
APP = "forderungsbote"
SHARED_DOCTYPES = ("SEPA Mandate",)
SHARED_FIELDS = ("Sales Invoice-sepa_mandate",)
PRINT_SETTINGS = "Business Document Settings"


def _folder(doctype: str) -> str:
	return frappe.scrub(doctype)


def shipping_module(doctype: str) -> str | None:
	"""The module of another installed app that ships the DocType as a file, or None."""
	folder = _folder(doctype)
	for app in frappe.get_installed_apps():
		if app == APP:
			continue
		for module in frappe.get_module_list(app):
			path = frappe.get_app_path(app, frappe.scrub(module), "doctype", folder, f"{folder}.json")
			if os.path.exists(path):
				return module
	return None


def shipping_app_of_field(name: str) -> str | None:
	"""The module of another installed app whose fixtures ship the custom field, or None."""
	for app in frappe.get_installed_apps():
		if app == APP:
			continue
		path = frappe.get_app_path(app, "fixtures", "custom_field.json")
		if os.path.exists(path):
			for row in json.loads(Path(path).read_text(encoding="utf-8")) or ():
				if row.get("name") == name:
					return row.get("module") or (frappe.get_module_list(app) or [None])[0]
	return None


def take() -> None:
	"""The shared DocType and custom field in the module of Forderungsbote; nothing changes where they are already."""
	for doctype in SHARED_DOCTYPES:
		if (
			frappe.db.exists("DocType", doctype)
			and frappe.db.get_value("DocType", doctype, "module") != MODULE
		):
			frappe.db.set_value("DocType", doctype, "module", MODULE, update_modified=False)
			frappe.clear_cache(doctype=doctype)
	for name in SHARED_FIELDS:
		if (
			frappe.db.exists("Custom Field", name)
			and frappe.db.get_value("Custom Field", name, "module") != MODULE
		):
			frappe.db.set_value("Custom Field", name, "module", MODULE, update_modified=False)


def hand_back() -> tuple[set[str], set[str]]:
	"""Before Forderungsbote is removed: each shared DocType and custom field that another installed app still ships
	goes to that app's module, so that removing Forderungsbote drops neither. Returns the DocTypes and fields handed."""
	doctypes, names = set(), set()
	for doctype in SHARED_DOCTYPES:
		module = shipping_module(doctype)
		if module and frappe.db.exists("DocType", doctype):
			frappe.db.set_value("DocType", doctype, "module", module, update_modified=False)
			doctypes.add(doctype)
	for name in SHARED_FIELDS:
		module = shipping_app_of_field(name)
		if module and frappe.db.exists("Custom Field", name):
			frappe.db.set_value("Custom Field", name, "module", module, update_modified=False)
			names.add(name)
	return doctypes, names


def foreign_twin(doctype: str, event: str, ours: str) -> str | None:
	"""The method of another app registered for the same event of the DocType under the same name as ours, or None."""
	registered = frappe.get_hooks("doc_events").get(doctype, {}).get(event) or []
	if isinstance(registered, str):
		registered = [registered]
	name = ours.rsplit(".", 1)[1]
	return next(
		(
			path
			for path in registered
			if path != ours and not path.startswith(f"{APP}.") and path.rsplit(".", 1)[1] == name
		),
		None,
	)


def foreign_settings_used() -> bool:
	"""Whether the print app still names a mode of payment for direct debit in its settings, where its table exists."""
	if not frappe.db.table_exists(PRINT_SETTINGS):
		return False
	if "direct_debit_mode_of_payment" not in frappe.db.get_table_columns(PRINT_SETTINGS):
		return False
	table = frappe.qb.DocType(PRINT_SETTINGS)
	return bool(
		frappe.qb.from_(table)
		.select(table.name)
		.where(table.direct_debit_mode_of_payment.isnotnull())
		.where(table.direct_debit_mode_of_payment != "")
		.limit(1)
		.run()
	)


def steps_aside(doctype: str, event: str, ours: str) -> bool:
	"""Whether our method of the event leaves it to the other app: its method of the same name is registered and it
	still has direct-debit settings to act on."""
	return bool(foreign_twin(doctype, event, ours)) and foreign_settings_used()
