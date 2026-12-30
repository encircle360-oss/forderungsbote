"""What installing, migrating and removing the app do beyond what Frappe does with the module.

Installing and migrating make the custom fields of the app (fields.py) or bring them up to date, and give the preset
of the German base rate every value the app ships that it lacks (reference_rates.py). Installing also takes
over what a site kept for SEPA direct debit in the settings of the print app of the family, Business Document Settings,
where that table exists: the creditor identifier of each company goes to the company where it has none, and the mode
of payment named for direct debit is marked as collected by SEPA direct debit. The print app is not imported; its
table is read by name.

Installing and migrating take ownership of what the app shares with the print app (ownership.py) before Frappe syncs
the files of the apps and again after, since the app that syncs last would otherwise own it; removing the
app first hands it back while that app still ships it, and then keeps its records, custom field and history.

Removing the app takes away what it made: Frappe drops the tables of its DocTypes and removes the module with its
workspace and sidebar; this module removes the custom fields, the rail entry, the block, the history and timeline
entries of the app's DocTypes and the scheduled job of the retrieval with its log."""

from datetime import date
from decimal import Decimal

import frappe
from frappe.utils import flt, getdate

from forderungsbote import (
	checks,
	direct_debit,
	dunning_levels,
	fields,
	ownership,
	reference_rates,
	requirements,
	sepa,
)
from forderungsbote.about import BLOCK
from forderungsbote.presets import bundesbank, germany
from forderungsbote.rates import Rate

APP = "forderungsbote"
SIDEBAR = "Forderungsbote"
DOCTYPES = ("SEPA Mandate", "Reference Interest Rate")
PRINT_SETTINGS = "Business Document Settings"
PRINT_BASE_RATES = "Business Document Base Rate"


def require_erpnext() -> None:
	"""Install and migrate are refused on an ERPNext older than the app needs, with one sentence naming the minimum,
	instead of failing when a Dunning is computed."""
	import erpnext

	for name, version, minimum, too_old in (
		("Frappe", frappe.__version__, requirements.MINIMUM_FRAPPE, requirements.FRAPPE_TOO_OLD),
		("ERPNext", erpnext.__version__, requirements.MINIMUM_ERPNEXT, requirements.TOO_OLD),
	):
		found = requirements.problem(version, minimum)
		if found == requirements.UNREADABLE:
			frappe.throw(frappe._(requirements.UNREADABLE_TEXT).format(name, version, minimum))
		if found == requirements.OLD:
			frappe.throw(frappe._(too_old).format(minimum, version))


def before_install():
	require_erpnext()
	ownership.take()


def before_migrate():
	require_erpnext()
	ownership.take()


REMOVE_RECORDS = "forderungsbote_remove_records"


def records_at_risk() -> tuple[int, int]:
	"""The SEPA mandates (unless another installed app still ships their DocType, which keeps the table) and the
	Dunnings with interest periods that removing the app would delete with the tables of its module."""
	from frappe.query_builder.functions import Count

	mandates = 0 if ownership.shipping_module("SEPA Mandate") else frappe.db.count("SEPA Mandate")
	period = frappe.qb.DocType("Dunning Interest Period")
	dunnings = frappe.qb.from_(period).select(Count(period.parent).distinct()).run()[0][0]
	return mandates, int(dunnings or 0)


def before_uninstall():
	"""Removing the app is refused while it would delete mandates or the interest periods of Dunnings, which are records
	a company has to keep, unless the site configuration sets REMOVE_RECORDS. The hand-back to another app that still
	ships the DocType stays as it is. Nothing here commits or changes a table, so that a dry run deletes nothing."""
	mandates, dunnings = records_at_risk()
	if (mandates or dunnings) and not frappe.conf.get(REMOVE_RECORDS):
		frappe.throw(frappe._(sepa.UNINSTALL_REFUSED).format(mandates, dunnings, REMOVE_RECORDS))
	ownership.hand_back()


def after_install():
	ownership.take()
	make_custom_fields()
	make_properties()
	reference_rates.ensure_presets()
	take_over_print_settings()
	direct_debit.mark_all_collected()
	dunning_levels.ensure_invoice_index()
	dunning_levels.mark_individuals_as_consumers()
	checks.print_takeover_gaps()


def after_migrate():
	ownership.take()
	make_custom_fields()
	make_properties()
	reference_rates.ensure_presets()
	direct_debit.mark_all_collected()
	dunning_levels.ensure_invoice_index()
	checks.print_takeover_gaps()


PROPERTIES = (
	("Dunning Type", "rate_of_interest", "depends_on", "eval:!doc.dunning_level", "Data"),
	("Dunning Type", "rate_of_interest", "in_list_view", "0", "Check"),
	("Dunning", "superseded_by", "hidden", "0", "Check"),
)
"""How the forms of ERPNext show what a level uses: a level's interest is the reference rate plus its spread, so
ERPNext's own rate of the Dunning Type is shown only for a type without a level; the successor of a Dunning is
shown."""


def make_properties():
	"""The PROPERTIES as property setters of the app's module; a setter not marked as the app's for the same property
	stays as it is, whatever its value."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for doctype, fieldname, prop, value, kind in PROPERTIES:
		found = frappe.db.get_value(
			"Property Setter",
			{"doc_type": doctype, "field_name": fieldname, "property": prop},
			["name", "module", "value"],
			as_dict=True,
		)
		if found and found.module != ownership.MODULE:
			continue
		if not found:
			found = make_property_setter(
				doctype,
				fieldname,
				prop,
				value,
				kind,
				validate_fields_for_doctype=False,
				is_system_generated=False,
			)
		frappe.db.set_value("Property Setter", found.name, "module", ownership.MODULE, update_modified=False)


def remove_properties():
	"""The app's own property setters; those a person set stay."""
	for doctype, fieldname, prop, _value, _kind in PROPERTIES:
		frappe.db.delete(
			"Property Setter",
			{"doc_type": doctype, "field_name": fieldname, "property": prop, "module": ownership.MODULE},
		)


def make_custom_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	names = tuple(rule.name for rule in reference_rates.rules())
	create_custom_fields(fields.custom_fields(names), update=True)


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
				and sepa.creditor_identifier_valid(identifier)
				and frappe.db.exists("Company", company)
				and not frappe.db.get_value("Company", company, "sepa_creditor_identifier")
			):
				frappe.db.set_value(
					"Company",
					company,
					"sepa_creditor_identifier",
					sepa.normalized_creditor_identifier(identifier),
				)
	if "base_rate_auto_update" in columns and any(
		frappe.qb.from_(table).select(table.base_rate_auto_update).run(pluck=True)
	):
		_keep_automatic_retrieval()
	if "direct_debit_mode_of_payment" in columns:
		modes = frappe.qb.from_(table).select(table.direct_debit_mode_of_payment).distinct().run(pluck=True)
		for mode in modes:
			if mode and frappe.db.exists("Mode of Payment", mode):
				frappe.db.set_value("Mode of Payment", mode, "sepa_direct_debit", 1)
	take_over_base_rates()


def _keep_automatic_retrieval() -> None:
	"""A site whose print app fetched the base rate automatically keeps fetching it: the series of the German base rate
	gets its automatic retrieval switched on; it is never switched off here."""
	if not frappe.db.exists(reference_rates.DOCTYPE, germany.BASE_RATE_TITLE):
		return
	doc = frappe.get_doc(reference_rates.DOCTYPE, germany.BASE_RATE_TITLE)
	if not doc.automatic_retrieval:
		doc.automatic_retrieval = 1
		doc.save(ignore_permissions=True)


def take_over_base_rates(series: str = germany.BASE_RATE_TITLE):
	"""The base rates entered in the tables of Business Document Settings, where they exist, into the series of the
	German base rate (or the series named): a value for a 1 January or 1 July within the plausible band of the Bundesbank, for a date the
	series does not hold; a date the companies gave different rates is left out."""
	if not frappe.db.table_exists(PRINT_BASE_RATES):
		return
	if not frappe.db.exists(reference_rates.DOCTYPE, series):
		return
	table = frappe.qb.DocType(PRINT_BASE_RATES)
	found: dict[date, set[Decimal]] = {}
	for day, value in frappe.qb.from_(table).select(table.valid_from, table.rate).run():
		if not day or value is None:
			continue
		day, rate = getdate(day), Decimal(str(flt(value, 4)))
		if day.day == 1 and day.month in (1, 7) and bundesbank.LOWEST <= rate <= bundesbank.HIGHEST:
			found.setdefault(day, set()).add(rate)
	doc = frappe.get_doc(reference_rates.DOCTYPE, series)
	held = {row.valid_from for row in reference_rates.rows_of(doc)}
	lacking = [
		Rate(day, next(iter(rates)))
		for day, rates in sorted(found.items())
		if day not in held and len(rates) == 1
	]
	for row in lacking:
		doc.append("values", {"valid_from": row.valid_from, "rate": float(row.rate)})
	if lacking:
		doc.save(ignore_permissions=True)


def after_uninstall():
	"""Frappe removes the module with its workspace and sidebar, but deletes the sidebar without its on_trash, which
	would drop the rows of the rail that lead to it; the dock, the block and the custom fields have no module of their
	own that Frappe removes."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	remove_custom_fields()
	remove_properties()
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	for doctype in DOCTYPES:
		if doctype in ownership.SHARED_DOCTYPES and ownership.shipping_module(doctype):
			continue
		frappe.db.delete("Version", {"ref_doctype": doctype})
		frappe.db.delete("Comment", {"reference_doctype": doctype})
	for job in frappe.get_all("Scheduled Job Type", filters={"method": ["like", f"{APP}.%"]}, pluck="name"):
		frappe.db.delete("Scheduled Job Log", {"scheduled_job_type": job})
		frappe.delete_doc("Scheduled Job Type", job, ignore_permissions=True, force=True)
	frappe.clear_cache()
