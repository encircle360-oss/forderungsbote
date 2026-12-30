"""The documents the browser tests open, on the CI's site after the Frappe tests: the German levels of the company of
the tests, an overdue invoice, a draft whose hand-edited text no longer follows its claim, an invoice with an
untouched draft of the same day, a draft with a saved hand edit and another untouched draft. Committed; their names go as JSON into the file `path` for the browser tests.

	bench --site test_site execute forderungsbote.tests.e2e_data.make --kwargs "{'path': 'e2e.json'}"
"""

from pathlib import Path

import frappe

from forderungsbote import dunning_levels
from forderungsbote.tests import data


def make(path: str) -> None:
	data.make()
	# The desk sends a person to the setup wizard until every app counts as set up.
	frappe.db.set_value(
		"Installed Application", {"app_name": ("in", ["frappe", "erpnext"])}, "is_setup_complete", 1
	)
	frappe.db.set_single_value("System Settings", "setup_complete", 1)
	names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
	reminder = frappe.db.get_value("Dunning Type", {"name": ("in", names), "dunning_level": 1}, "name")
	open_invoice = data.invoice(1000, due=-40, language="de", submit=True)
	marked = frappe.get_doc(
		"Dunning",
		dunning_levels.make_dunning(
			data.invoice(1000, due=-40, language="de", submit=True).name, [], reminder
		),
	)
	marked.body_text += "<p>Muster-Zusatz von Hand.</p>"
	marked.save()
	marked.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
	marked.save()
	drafted = data.invoice(1000, due=-40, language="de", submit=True)
	draft = dunning_levels.make_dunning(drafted.name, [], reminder)
	edited = frappe.get_doc(
		"Dunning",
		dunning_levels.make_dunning(
			data.invoice(1000, due=-40, language="de", submit=True).name, [], reminder
		),
	)
	edited.body_text += "<p>Muster-Zusatz von Hand.</p>"
	edited.save()
	untouched = dunning_levels.make_dunning(
		data.invoice(1000, due=-40, language="de", submit=True).name, [], reminder
	)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the browser reads in requests of its own
	Path(path).write_text(
		frappe.as_json(
			{
				"company": data.COMPANY,
				"reminder": reminder,
				"open_invoice": open_invoice.name,
				"marked": marked.name,
				"drafted_invoice": drafted.name,
				"draft": draft,
				"edited": edited.name,
				"untouched": untouched,
			}
		),
		encoding="utf-8",
	)
