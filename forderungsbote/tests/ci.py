"""Steps of the CI job around the Frappe tests: the parts of the app on the site after a migrate, and the site after
the app is removed.

bench execute runs only methods of installed apps, so the steps run from the directory sites of the bench as
`../env/bin/python -m forderungsbote.tests.ci <site> <step>`. A step fails with an AssertionError."""

import sys

import frappe

from forderungsbote import fields

APP = "forderungsbote"
MODULE = "Forderungsbote"
BLOCK = "Über Forderungsbote"
DOCTYPES = (
	"SEPA Mandate",
	"Reference Interest Rate",
	"Reference Interest Rate Value",
	"Reference Interest Rate Title",
	"Dunning Type Action",
	"Dunning Interest Period",
	"Dunning Charges Not Carried",
)
REPORTS = ("Receivables Setup Check", "Due Reminders")
GERMAN_BASE_RATE = "Basiszinssatz § 247 BGB"
DAILY = "forderungsbote.reference_rates.daily"


def check_the_site_with_the_app():
	"""After install and migrate: each part of the app exists once."""
	assert APP in frappe.get_installed_apps()
	assert frappe.db.exists("Module Def", MODULE)
	assert frappe.db.count("Workspace", {"module": MODULE}) == 1
	assert frappe.db.count("Sidebar", {"module": MODULE}) == 1
	assert frappe.db.count("Dock", {"app": APP}) == 1
	assert frappe.db.count("Custom HTML Block", {"name": BLOCK}) == 1
	assert sorted(frappe.get_all("DocType", filters={"module": MODULE}, pluck="name")) == sorted(DOCTYPES)
	for name in fields.names():
		assert frappe.db.count("Custom Field", {"name": name, "module": MODULE}) == 1, name
	assert sorted(frappe.get_all("Report", filters={"module": MODULE}, pluck="name")) == sorted(REPORTS)
	assert frappe.db.count("Reference Interest Rate", {"name": GERMAN_BASE_RATE}) == 1
	assert sorted(frappe.get_all("Report", filters={"module": MODULE}, pluck="name")) == sorted(REPORTS)
	assert frappe.db.count("Scheduled Job Type", {"method": DAILY}) == 1


def check_the_site_without_the_app():
	"""After bench uninstall-app forderungsbote: the module and what hangs on it are gone, the rest works."""
	assert APP not in frappe.get_installed_apps()
	assert not frappe.db.exists("Module Def", MODULE)
	assert not frappe.db.exists("Workspace", MODULE)
	assert not frappe.db.exists("Sidebar", MODULE)
	assert not frappe.db.exists("Custom HTML Block", BLOCK)
	assert not frappe.db.exists("Dock Item", {"link_type": "Sidebar", "link_to": MODULE})
	assert not frappe.db.exists("Dock", {"app": APP})
	for doctype in DOCTYPES:
		assert not frappe.db.exists("DocType", doctype), doctype
		assert not frappe.db.table_exists(doctype), doctype
	for name in fields.names():
		assert not frappe.db.exists("Custom Field", name), name
	assert not frappe.db.exists("Report", {"module": MODULE})
	assert not frappe.db.exists("Scheduled Job Type", {"method": ["like", "forderungsbote.%"]})
	assert not frappe.db.exists("Report", {"module": MODULE})

	from frappe.desk.doctype.dock.dock import resolve_app_dock

	rail = resolve_app_dock("erpnext")
	assert ("Sidebar", MODULE) not in [(item.get("link_type"), item.get("link_to")) for item in rail]


def main(site: str, step: str):
	frappe.init(site)
	frappe.connect()
	try:
		{
			"check_the_site_with_the_app": check_the_site_with_the_app,
			"check_the_site_without_the_app": check_the_site_without_the_app,
		}[step]()
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main(*sys.argv[1:])
