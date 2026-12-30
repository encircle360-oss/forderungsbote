"""The report Receivables Setup Check: each finding of the setup check with its code and what it means."""

from frappe import _

from forderungsbote import checks


def execute(filters=None):
	columns = [
		{"fieldname": "code", "label": _("Code"), "fieldtype": "Data", "width": 180},
		{"fieldname": "finding", "label": _("Finding"), "fieldtype": "Data", "width": 700},
	]
	rows = [
		{"code": finding.code, "finding": _(finding.text).format(*finding.values)}
		for finding in checks.findings()
	]
	return columns, rows
