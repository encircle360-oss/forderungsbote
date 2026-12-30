"""What other apps may call, looked up at call time with frappe.get_attr("forderungsbote.api.<name>") once
"forderungsbote" is among the installed apps. docs/en/interfaces.md describes each function; a change here
changes that page."""

from datetime import date
from decimal import Decimal

import frappe

from forderungsbote import __version__, direct_debit, dunning_levels
from forderungsbote import reference_rates as series_store
from forderungsbote.presets import germany

GERMAN_BASE_RATE = germany.BASE_RATE_TITLE
INTERFACE = 1
FUNCTIONS = (
	"collected_by_creditor_modes",
	"creditor_identifier",
	"default_interest",
	"describe",
	"due_reminders",
	"dunning_actions",
	"dunning_level",
	"is_collected_by_creditor",
	"is_sepa_direct_debit",
	"make_dunning",
	"payment_deadline",
	"preview_dunning",
	"reference_rate_on",
	"reference_rate_title",
	"reference_rate_warnings",
	"reference_rates",
	"sepa_direct_debit_modes",
	"sepa_mandate",
	"setup_findings",
)
SERIES = "Reference Interest Rate"


def describe() -> dict:
	"""The app, its version, the interface it speaks and the functions of this module, so that another app can check
	instead of probing signatures. Within one interface number a function or a key of a result may be added, none
	removed or changed."""
	return {
		"app": "forderungsbote",
		"version": __version__,
		"interface": INTERFACE,
		"functions": list(FUNCTIONS),
	}


def setup_findings() -> list[dict]:
	"""The findings of the setup check, as the report Receivables Setup Check lists them: per finding its stable
	`code`, its `values` and its `text` in the language of the session. Needs read on Dunning Type."""
	from forderungsbote import checks

	frappe.has_permission("Dunning Type", "read", throw=True)
	return [
		{
			"code": finding.code,
			"values": list(finding.values),
			"text": checks.finding_text(finding),
		}
		for finding in checks.findings()
	]


def is_sepa_direct_debit(mode_of_payment: str | None) -> bool:
	"""Whether the mode of payment is collected by SEPA direct debit. A yes or no about a declaration, which discloses
	no record, so it needs no right; apps call it while sending or printing as users without rights on Mode of
	Payment."""
	return direct_debit.is_debited(mode_of_payment)


def sepa_direct_debit_modes() -> list[str]:
	"""The names of all modes of payment collected by SEPA direct debit, sorted; names only, so it needs no right."""
	return direct_debit.debited_modes()


def is_collected_by_creditor(mode_of_payment: str | None) -> bool:
	"""Whether the company collects payments with the mode itself (marked so, or by SEPA direct debit), so that an
	invoice paid by it needs no reminder. A yes or no about a declaration, so it needs no right, as
	is_sepa_direct_debit."""
	return direct_debit.is_collected(mode_of_payment)


def collected_by_creditor_modes() -> list[str]:
	"""The names of all modes of payment the company collects itself, sorted; names only, so it needs no right."""
	return direct_debit.collected_modes()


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


def reference_rate_title(series: str, language: str | None = None) -> str:
	"""The title a letter prints for the series in the language (the first title where it has none, the name of the
	series where it has none at all). Needs read on the series."""
	_can_read(series)
	return series_store.printed_title(series, language)


def reference_rate_warnings(series: str) -> list[str]:
	"""The warnings of the series today in the language of the user. Needs read on the series."""
	_can_read(series)
	return series_store.warnings(series)


def due_reminders(
	company: str,
	day: date | None = None,
	minimum: Decimal = dunning_levels.MINIMUM,
	include_held: bool = False,
	sales_invoice: str | None = None,
) -> list[dict]:
	"""The cases due for a level on the day (default today), one dict per invoice and group of rows; with include_held
	also those held back. Needs read on Dunning; only invoices the user may read count."""
	return dunning_levels.due_reminders(company, day, minimum, include_held, sales_invoice)


def make_dunning(
	sales_invoice: str,
	payment_schedules: list[str],
	dunning_type: str,
	posting_date: date | None = None,
	submit: bool = False,
	expected_outstanding: Decimal | None = None,
	expected_level_reached: int | None = None,
) -> str:
	"""Makes the Dunning of the rows at the level due for them and returns its name, or the Dunning a first call for
	the same case made; refusals raise forderungsbote.dunning_levels.DunningRefused with a stable code and leave no
	message for the desk, the caller deciding what to show. Needs create (and submit) on Dunning."""
	with dunning_levels.quietly():
		return dunning_levels.make_dunning(
			sales_invoice,
			payment_schedules,
			dunning_type,
			posting_date,
			submit,
			expected_outstanding,
			expected_level_reached,
		)


def preview_dunning(
	sales_invoice: str,
	payment_schedules: list[str],
	dunning_type: str,
	posting_date: date | None = None,
	expected_outstanding: Decimal | None = None,
	expected_level_reached: int | None = None,
) -> dict:
	"""What the Dunning of the case would claim, without inserting anything, refusing what make_dunning refuses with
	the same codes and, as make_dunning, without a message for the desk. Needs read on the invoice."""
	with dunning_levels.quietly():
		return dunning_levels.preview_dunning(
			sales_invoice,
			payment_schedules,
			dunning_type,
			posting_date,
			expected_outstanding,
			expected_level_reached,
		)


def dunning_actions(dunning: str) -> list[dict]:
	"""The actions of the level of the Dunning in their order. Needs read on the Dunning."""
	return dunning_levels.dunning_actions(dunning)


def payment_deadline(dunning: str) -> date | None:
	"""The deadline the Dunning stores. Needs read on the Dunning."""
	return dunning_levels.payment_deadline(dunning)


def dunning_level(dunning_type: str) -> dict | None:
	"""The level fields of the Dunning Type with its name and company and its actions, or None. Needs read on the
	Dunning Type."""
	return dunning_levels.dunning_level(dunning_type)
