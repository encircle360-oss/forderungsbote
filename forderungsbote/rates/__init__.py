"""Reference interest rates over time, without Frappe: the value of a series on a day, what a series lacks of the
values an app ships, and what a provider of values says when it refuses or cannot be reached.

A series is a sequence of values, each valid from its date until the next one. A provider (registered through the
hook forderungsbote_reference_rate_providers, docs/en/schnittstellen.md) reads the values of a series from its source,
decides which of them a stored series takes, and knows until when a series is known and which value it lacks."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class Rate:
	valid_from: date
	rate: Decimal


class Result(StrEnum):
	ADDED = "added"
	NOTHING_NEW = "nothing new"
	REFUSED = "refused"


@dataclass(frozen=True, slots=True)
class Decision:
	"""What a stored series takes from fetched values: the values to append, or nothing with the reason."""

	result: Result
	rows: tuple[Rate, ...] = ()
	reason: str = ""
	values: tuple = ()


class Unreadable(Exception):
	"""An answer of a source that cannot be read safely, with the reason for the user and its values."""

	def __init__(self, reason: str, *values):
		super().__init__(reason)
		self.reason, self.values = reason, values


class Unreachable(Exception):
	"""A source that could not be fetched, with what went wrong."""


def rate_on(rates: Iterable[Rate], day: date) -> Decimal | None:
	"""The rate of a day: that of the latest value valid from it or before; None where no value is."""
	valid = [row for row in rates if row.valid_from <= day]
	return max(valid, key=lambda row: row.valid_from).rate if valid else None


def lacking(rates: Iterable[Rate], shipped: Iterable[Rate]) -> tuple[Rate, ...]:
	"""The shipped values for dates the series does not hold; a value the series holds stays as it is."""
	held = {row.valid_from for row in rates}
	return tuple(row for row in shipped if row.valid_from not in held)


def half_year_end(day: date) -> date:
	"""The last day of the half-year of the day: 30 June or 31 December."""
	return date(day.year, 6, 30) if day.month < 7 else date(day.year, 12, 31)


def changes(rates: Iterable[Rate], first_day: date, last_day: date) -> tuple[date, ...]:
	"""The dates after first_day up to last_day on which the series names a new value, in their order."""
	return tuple(sorted({row.valid_from for row in rates if first_day < row.valid_from <= last_day}))


# The retrieval runs daily; a week without success means it fails, not that a run was missed.
OVERDUE_AFTER = timedelta(days=7)

UNREACHABLE = "{0} could not be fetched ({1}); nothing was changed."
ADDED_ROWS = "Added from {0}: {1}."
ADDED_ROW = "{0} % valid from {1}"
NOTHING_NEWER = "{0} names no value newer than those of the series; nothing was added."
SWITCHED_OFF = "The automatic retrieval is switched off for {0}. Switch it on and save the series first."
UNKNOWN_PROVIDER = "{0} is no provider of reference interest rates registered on this site."
NO_SERIES_KEY = "The automatic retrieval needs the series key the provider reads."
TWICE_IN_SERIES = "{0} holds two values valid from {1}."
OVERDUE_SINCE = "The values of {0} are to be fetched automatically, but no retrieval has succeeded since {1}; the Error Log says why."
OVERDUE_NEVER = "The values of {0} are to be fetched automatically, but no retrieval has succeeded since it was switched on on {1}; the Error Log says why, and Fetch Now tries at once."
NO_VALUE_TODAY = "No value of {0} covers {1}; interest for that day cannot be computed."
MISSING = "{0} holds no value valid from {1}, which its provider publishes by then; the newest value is valid from {2}. Until it is entered or fetched, interest after {3} cannot be computed."
NOT_KNOWN_AFTER = "{0} knows its rate only up to {1}; enter the newer values, or a later Valid Until where the last value still holds, before interest after that day can be computed."
RETRIEVAL_OFF = "The automatic retrieval of {0} from {1} is switched off; new values come only when they are entered by hand or fetched with Fetch Now."
TITLE_UNREACHABLE = "Reference rate: source not reachable"
TITLE_REFUSED = "Reference rate: retrieval refused"
TITLE_NOT_SAVED = "Reference rate: series not updated"
TEXTS = (
	UNREACHABLE,
	ADDED_ROWS,
	ADDED_ROW,
	NOTHING_NEWER,
	SWITCHED_OFF,
	UNKNOWN_PROVIDER,
	NO_SERIES_KEY,
	TWICE_IN_SERIES,
	OVERDUE_SINCE,
	OVERDUE_NEVER,
	NO_VALUE_TODAY,
	MISSING,
	NOT_KNOWN_AFTER,
	RETRIEVAL_OFF,
	TITLE_UNREACHABLE,
	TITLE_REFUSED,
	TITLE_NOT_SAVED,
)


def twice(rates: Iterable[Rate]) -> tuple[date, ...]:
	"""The dates a series holds more than one value for."""
	seen, found = set(), set()
	for row in rates:
		(found if row.valid_from in seen else seen).add(row.valid_from)
	return tuple(sorted(found))


def retrieval_overdue(
	enabled: bool, last_success: datetime | None, switched_on: datetime | None, now: datetime
) -> bool:
	"""Whether the automatic retrieval is switched on and has not succeeded for longer than OVERDUE_AFTER, counted
	from the last success or from when it was switched on, whichever is later."""
	since = max((moment for moment in (last_success, switched_on) if moment is not None), default=None)
	return enabled and (since is None or now - since > OVERDUE_AFTER)
