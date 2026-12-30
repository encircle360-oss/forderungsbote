"""The report Due Reminders: the cases of a company due for a level on a day, with what each Dunning would claim, and
those held back with the reason, from which a person selects the ones to dun by hand (forderungsbote/dunning_levels.py).
Only invoices the user may read are listed. The cases are read in one batched scan; the preview of what each would
claim builds its Dunning (about QUERIES_PER_PREVIEW queries each, as a test bounds), so the report shows one page of
PAGE_SIZE cases at a time and says which page of how many."""

import json
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import getdate

from forderungsbote import dunning_levels, levels

PAGE_SIZE = 20
QUERIES_PER_PREVIEW = 150


def columns() -> list[dict]:
	return [
		{
			"fieldname": "sales_invoice",
			"label": _("Sales Invoice"),
			"fieldtype": "Link",
			"options": "Sales Invoice",
			"width": 160,
		},
		{
			"fieldname": "customer",
			"label": _("Customer"),
			"fieldtype": "Link",
			"options": "Customer",
			"width": 160,
		},
		{"fieldname": "customer_kind", "label": _("Customer Kind"), "fieldtype": "Data", "width": 100},
		{
			"fieldname": "customer_disabled",
			"label": _("Customer Disabled"),
			"fieldtype": "Check",
			"width": 90,
		},
		{"fieldname": "due_date", "label": _("Due Date"), "fieldtype": "Date", "width": 100},
		{
			"fieldname": "outstanding",
			"label": _("Outstanding"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{"fieldname": "level_reached", "label": _("Level Reached"), "fieldtype": "Int", "width": 90},
		{
			"fieldname": "dunning_type",
			"label": _("Level Due"),
			"fieldtype": "Link",
			"options": "Dunning Type",
			"width": 180,
		},
		{"fieldname": "due_since", "label": _("Due Since"), "fieldtype": "Date", "width": 100},
		{
			"fieldname": "interest",
			"label": _("Interest"),
			"fieldtype": "Currency",
			"options": "dunning_currency",
			"width": 110,
		},
		{
			"fieldname": "flat_sum",
			"label": _("Flat Sum"),
			"fieldtype": "Currency",
			"options": "dunning_currency",
			"width": 100,
		},
		{
			"fieldname": "grand_total",
			"label": _("Total Claimed"),
			"fieldtype": "Currency",
			"options": "dunning_currency",
			"width": 120,
		},
		{"fieldname": "payment_deadline", "label": _("Payment Deadline"), "fieldtype": "Date", "width": 110},
		{"fieldname": "state", "label": _("State"), "fieldtype": "Data", "width": 160},
		{"fieldname": "charges_note", "label": _("Notes on the Charges"), "fieldtype": "Data", "width": 240},
		{
			"fieldname": "last_reminder",
			"label": _("Latest Dunning"),
			"fieldtype": "Link",
			"options": "Dunning",
			"width": 150,
		},
		{
			"fieldname": "collected_by_sepa_direct_debit",
			"label": _("Collected by SEPA Direct Debit"),
			"fieldtype": "Check",
			"width": 90,
		},
		{"fieldname": "draft", "label": _("Draft"), "fieldtype": "Link", "options": "Dunning", "width": 140},
		{"fieldname": "payment_schedules", "label": _("Payment Schedule"), "fieldtype": "Data", "width": 120},
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
		{
			"fieldname": "dunning_currency",
			"label": _("Currency of the Dunning"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		return columns(), []
	day = getdate(filters.date) if filters.date else getdate()
	minimum = (
		Decimal(str(filters.minimum)) if filters.get("minimum") not in (None, "") else dunning_levels.MINIMUM
	)
	page = max(int(filters.get("page") or 1), 1)
	cases = dunning_levels.due_reminders(filters.company, day, minimum, include_held=True)
	pages = max(-(-len(cases) // PAGE_SIZE), 1)
	shown = cases[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
	drafts = dunning_levels.drafts_of(
		{case["sales_invoice"] for case in shown}, {case["dunning_type"] for case in shown}
	)
	future = day > getdate()
	rows = []
	for case in shown:
		row = {
			**case,
			"outstanding": float(case["outstanding"]),
			"payment_schedules": json.dumps(case["payment_schedules"]),
		}
		row["state"] = _(levels.STATE_LABELS[case["state"]])
		row["customer_kind"] = _(case["customer_kind"])
		draft = dunning_levels.draft_of_case(
			drafts, case["sales_invoice"], case["dunning_type"], case["payment_schedules"]
		)
		if case["state"] == levels.DUE and future:
			row["state"] = _(levels.FUTURE).format(frappe.utils.formatdate(day))
		elif case["state"] == levels.DUE and draft:
			problem = dunning_levels.draft_problem(draft.name, day)
			row |= {
				"draft": draft.name,
				"draft_date": draft.posting_date,
				"grand_total": draft.grand_total,
				"dunning_currency": draft.currency,
				"payment_deadline": draft.payment_deadline,
				"due": 0 if problem else 1,
			}
			row["state"] = (problem[1] + " " if problem else "") + _(levels.DRAFT_STATE).format(draft.name)
		elif case["state"] == levels.DUE:
			try:
				with dunning_levels.quietly():
					preview = dunning_levels.preview_case(
						case["sales_invoice"], case["payment_schedules"], case["dunning_type"], day
					)
			except frappe.ValidationError as error:
				row["state"] = str(error)
				rows.append(row)
				continue
			row |= {
				"interest": float(preview["total_interest"]),
				"flat_sum": float(preview["flat_sum"]),
				"grand_total": float(preview["grand_total"]),
				"payment_deadline": preview["payment_deadline"],
				"dunning_currency": preview["currency"],
				"charges_note": preview["charges_note"],
				"due": 1,
			}
		rows.append(row)
	return columns(), rows, _(levels.PAGE_OF).format(page, pages, len(cases))
