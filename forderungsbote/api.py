"""What other apps may call, looked up at call time with frappe.get_attr("forderungsbote.api.<name>") once
"forderungsbote" is among the installed apps. docs/en/interfaces.md describes each function; a change here
changes that page."""

from datetime import date
from decimal import Decimal

import frappe

from forderungsbote import direct_debit
from forderungsbote import reference_rates as series_store
from forderungsbote.presets import germany

GERMAN_BASE_RATE = germany.BASE_RATE_TITLE
SERIES = "Reference Interest Rate"


def is_sepa_direct_debit(mode_of_payment: str | None) -> bool:
	"""Whether the mode of payment is collected by SEPA direct debit. A yes or no about a declaration, which discloses
	no record, so it needs no right; apps call it while sending or printing as users without rights on Mode of
	Payment."""
	return direct_debit.is_debited(mode_of_payment)


def sepa_direct_debit_modes() -> list[str]:
	"""The names of all modes of payment collected by SEPA direct debit, sorted; names only, so it needs no right."""
	return direct_debit.debited_modes()


def creditor_identifier(company: str) -> str | None:
	"""The SEPA creditor identifier of the company, or None. Needs read on the company."""
	if company:
		frappe.has_permission("Company", "read", company, throw=True)
	return direct_debit.creditor_identifier(company)


def sepa_mandate(name: str | None) -> dict | None:
	"""The SEPA mandate as it reads now, with the codes of a collection file, or None. Needs read on the mandate."""
	if name and frappe.db.exists("SEPA Mandate", name):
		frappe.has_permission("SEPA Mandate", "read", name, throw=True)
	return direct_debit.mandate(name)


def _can_read(series: str) -> None:
	if series and frappe.db.exists(SERIES, series):
		frappe.has_permission(SERIES, "read", series, throw=True)


def reference_rates(series: str) -> list[tuple[date, Decimal]]:
	"""The values of the series by date, oldest first; empty for an unknown series. Needs read on the series."""
	_can_read(series)
	return [(row.valid_from, row.rate) for row in series_store.stored(series)]


def reference_rate_on(series: str, day: date) -> Decimal | None:
	"""The rate of the series on the day, or None where no value covers it. Needs read on the series."""
	_can_read(series)
	from forderungsbote.rates import rate_on

	return rate_on(series_store.stored(series), day)


def default_interest(
	amount: Decimal,
	first_day: date,
	last_day: date,
	series: str,
	spread: Decimal,
	day_count: str | None = None,
) -> list[dict] | None:
	"""The interest on the amount for every day from first_day to last_day, both counted, at the rate of the series
	plus the spread, one dict per sub-period; an empty list where first_day is after last_day; None where the series
	does not know the rate of every day. Needs read on the series."""
	_can_read(series)
	found = series_store.default_interest(amount, first_day, last_day, series, spread, day_count)
	if found is None:
		return None
	return [
		{
			"from_date": period.from_date,
			"to_date": period.to_date,
			"days": period.days,
			"reference_rate": period.reference_rate,
			"spread": period.spread,
			"rate": period.rate,
			"amount": period.amount,
		}
		for period in found
	]


def reference_rate_warnings(series: str) -> list[str]:
	"""The warnings of the series today in the language of the user. Needs read on the series."""
	_can_read(series)
	return series_store.warnings(series)
