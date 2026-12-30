"""Default interest on an amount between two days at a reference rate plus a spread, without Frappe: split at every
change of the rate, with the day-count convention as a parameter, returning the sub-periods.

The conventions are Actual/365, Actual/Actual, 30E/365, 30E/360 and Actual/360. "Actual" counts the days of the
calendar, "30E" counts each month as 30 days with the 31st as the 30th (the method also called the German one); the second part is the days of a year, where "Actual" is the 365 or 366 days of the year
of the sub-period, so that Actual/Actual splits at each year end as well. Both days of the whole period count: the
first day of default and the last day interest is claimed for. Nothing is rounded; whoever books the interest rounds
it once, to the precision of its currency."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from forderungsbote.rates import Rate, changes, rate_on

ACTUAL_365 = "Actual/365"
ACTUAL_ACTUAL = "Actual/Actual"
THIRTY_365 = "30E/365"
THIRTY_360 = "30E/360"
ACTUAL_360 = "Actual/360"
CONVENTIONS = (ACTUAL_365, ACTUAL_ACTUAL, THIRTY_365, THIRTY_360, ACTUAL_360)
DEFAULT_CONVENTION = ACTUAL_365
ONE_DAY = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class Period:
	"""A sub-period of the interest: its first and last day, both counted, its days as the convention counts them,
	the reference rate, the spread, their sum and the interest of the sub-period."""

	from_date: date
	to_date: date
	days: int
	reference_rate: Decimal
	spread: Decimal
	rate: Decimal
	amount: Decimal


def _thirty(day: date) -> tuple[int, int, int]:
	return day.year, day.month, min(day.day, 30)


def days(first_day: date, last_day: date, convention: str) -> int:
	"""The days from first_day to last_day, both counted, as the convention counts them."""
	if not convention.startswith("30E/"):
		return (last_day - first_day).days + 1
	start_year, start_month, start_day = _thirty(first_day - ONE_DAY)
	end_year, end_month, end_day = _thirty(last_day)
	return 360 * (end_year - start_year) + 30 * (end_month - start_month) + (end_day - start_day)


def year_basis(convention: str, year: int) -> int:
	"""The days of a year under the convention, for a sub-period within the year given."""
	basis = convention.split("/")[1]
	if basis == "Actual":
		return (date(year + 1, 1, 1) - date(year, 1, 1)).days
	return int(basis)


def _boundaries(rates: list[Rate], first_day: date, last_day: date, convention: str) -> list[date]:
	"""The first days of the sub-periods after the first: each change of the rate, and each 1 January for
	Actual/Actual."""
	found = set(changes(rates, first_day, last_day))
	if convention == ACTUAL_ACTUAL:
		found |= {date(year, 1, 1) for year in range(first_day.year + 1, last_day.year + 1)}
	return sorted(found)


def periods(
	amount: Decimal,
	first_day: date,
	last_day: date,
	rates: Iterable[Rate],
	spread: Decimal,
	convention: str = DEFAULT_CONVENTION,
	known_until: date | None = None,
) -> tuple[Period, ...] | None:
	"""The interest on the amount for every day from first_day to last_day, both counted, at the rate of the series
	plus the spread in percentage points, one Period for each part with one rate (and one year for Actual/Actual).
	An empty tuple where first_day is after last_day; None where the series does not know the rate of every day: no
	value before first_day, or last_day after known_until, the last day the provider of the series knows the rate of.
	An unknown convention raises ValueError."""
	if convention not in CONVENTIONS:
		raise ValueError(convention)
	if first_day > last_day:
		return ()
	rates = list(rates)
	if rate_on(rates, first_day) is None or (known_until is not None and last_day > known_until):
		return None
	found = []
	starts = [first_day, *_boundaries(rates, first_day, last_day, convention)]
	ends = [day - ONE_DAY for day in starts[1:]] + [last_day]
	for start, end in zip(starts, ends, strict=True):
		reference = rate_on(rates, start)
		rate = reference + spread
		counted = days(start, end, convention)
		value = amount * rate * counted / 100 / year_basis(convention, start.year)
		found.append(Period(start, end, counted, reference, spread, rate, value))
	return tuple(found)


def total(found: Iterable[Period]) -> Decimal:
	return sum((period.amount for period in found), Decimal(0))
