"""What installing, migrating and removing the app do beyond what Frappe does with the module.

Removing the app takes away what it made: Frappe drops the tables of its DocTypes and removes the module with its
workspace and sidebar; this module removes the rail entry, the block and the history and timeline entries of the
app's DocTypes."""

import frappe

from forderungsbote.about import BLOCK

APP = "forderungsbote"
SIDEBAR = "Forderungsbote"
DOCTYPES: tuple[str, ...] = ()


def after_uninstall():
	"""Frappe removes the module with its workspace and sidebar, but deletes the sidebar without its on_trash, which
	would drop the rows of the rail that lead to it; the dock and the block have no module at all."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	for doctype in DOCTYPES:
		frappe.db.delete("Version", {"ref_doctype": doctype})
		frappe.db.delete("Comment", {"reference_doctype": doctype})
	frappe.clear_cache()
