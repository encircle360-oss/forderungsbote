"""The base rate of § 247 BGB from the data interface of the Deutsche Bundesbank: the provider `Deutsche Bundesbank`
of reference interest rates, which the German preset registers (forderungsbote/presets/germany.py).

The only source is the documented time series BBIN1.M.DE.BBK.BBKBAS2.EUR.ME of the statistics web service of the
Bundesbank, with one value per month; a series that cannot be read safely is refused as a whole. The series carries a
half-year only from its first month on, so for a while after the Bundesbank has announced a new rate it holds nothing
newer than the stored series: that is nothing new, and the warning about a missing half-year tells the user, who can
enter the rate by hand. The page on which the Bundesbank announces the rate is named to the user but not read.

A stored series is never overwritten: the values change it only by appending the half-years after its newest value,
one after the other up to the half-year after today, and only where they agree with every value it holds for a date
they name. § 247 Abs. 1 Satz 2 BGB changes the rate on each 1 January and 1 July, so a series is known up to the end of
the half-year of its newest value. Fetching is left to forderungsbote/rates/http.py, saving to
forderungsbote/reference_rates.py.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from datetime import date, timedelta
from decimal import Decimal

from forderungsbote.rates import Decision, Rate, Result, Unreadable

# Where the Bundesbank announces each new rate; named in the warning of the check, never fetched.
ANNOUNCEMENT = "https://www.bundesbank.de/de/bundesbank/organisation/agb-und-regelungen/basiszinssatz-607820"
SERIES_KEY = "BBIN1.M.DE.BBK.BBKBAS2.EUR.ME"
SERIES_SOURCE = f"https://api.statistiken.bundesbank.de/rest/data/BBIN1/{SERIES_KEY[6:]}?format=csv&lang=de"
SERIES_TITLE = "Basiszinssatz gemäß BGB"
# The series holds every month since January 2002; fewer months than this are a changed answer, not the series.
MIN_MONTHS = 30
# The series holds every half-year since January 2002; fewer than this are a changed answer, not the series.
MIN_ROWS = 5
# The base rate of § 247 BGB exists since 1 January 2002, as the Bundesbank notes on its time series; since then it has
# stayed between -0.88 % and 3.62 %. A rate outside this band is an error of the answer, not a base rate.
FIRST_YEAR = 2002
LOWEST = Decimal(-5)
HIGHEST = Decimal(15)

SERIES_FOREIGN = "The data interface of the Deutsche Bundesbank did not answer with the series of the base rate but with “{0}”; nothing was changed."
SERIES_UNREADABLE = "The data interface of the Deutsche Bundesbank holds a value for {0} that is no base rate: “{1}”; nothing was changed."
SERIES_IMPLAUSIBLE = "The data interface of the Deutsche Bundesbank names {0} % for {1}, outside the plausible range from {2} % to {3} %; nothing was changed."
SERIES_MONTHS_DIFFER = "The data interface of the Deutsche Bundesbank names different base rates within the half-year from {0}; nothing was changed."
SERIES_NO_START = "The data interface of the Deutsche Bundesbank names {0} without the first month of its half-year; nothing was changed."
SERIES_TOO_FEW = "The data interface of the Deutsche Bundesbank holds {0} months instead of at least {1}; nothing was changed."
OTHER_SERIES = "The provider Deutsche Bundesbank reads only the series {0}, not {1}; nothing was changed."
FUTURE = "The Deutsche Bundesbank names a base rate valid from {0}, later than the next half-year from {1}; nothing was changed."
GAP = "The Deutsche Bundesbank names a base rate from {1} but none for the half-year after {0}; nothing was changed."
TOO_FEW = "The Deutsche Bundesbank names {0} base rates instead of at least {1}; nothing was changed."
TWICE = "The Deutsche Bundesbank names two base rates for {0}; nothing was changed."
CONTRADICTS = "The Deutsche Bundesbank names another base rate than the series for {0}; nothing was changed. Compare the values of the series with the rates of the Bundesbank and correct them by hand where they are wrong."
OLDER = "The newest base rate of the Deutsche Bundesbank is valid from {0}, before the newest value of the series from {1}; nothing was changed."
TEXTS = (
	SERIES_FOREIGN,
	SERIES_UNREADABLE,
	SERIES_IMPLAUSIBLE,
	SERIES_MONTHS_DIFFER,
	SERIES_NO_START,
	SERIES_TOO_FEW,
	OTHER_SERIES,
	FUTURE,
	GAP,
	TOO_FEW,
	TWICE,
	CONTRADICTS,
	OLDER,
)


MINUS_SIGNS = (0x2212, 0x2012, 0x2013, 0x2014, 0xFE63, 0xFF0D)
NUMBER = re.compile(r"[+-]?\d+(?:[.,]\d+)?")
MONTH = re.compile(r"(\d{4})-(\d{2})")


def _compact(text: str) -> str:
	"""The text without spaces and invisible format characters, every typographic minus sign the hyphen."""
	kept = "".join(char for char in text if not char.isspace() and unicodedata.category(char) != "Cf")
	return kept.translate(dict.fromkeys(MINUS_SIGNS, "-"))


def _cells(line: str) -> list[str]:
	return [cell.strip().strip('"') for cell in line.split(";")]


def _half_year(day: date) -> date:
	return date(day.year, 1 if day.month < 7 else 7, 1)


def _series_month(cells: list[str]) -> tuple[date, Decimal] | None:
	"""The month and value of a data line of the series; None for a line of its head or its remarks."""
	found = MONTH.fullmatch(cells[0])
	if not found:
		return None
	label, value = cells[0], cells[1] if len(cells) > 1 else ""
	month = int(found[2])
	number = NUMBER.fullmatch(_compact(value))
	if int(found[1]) < FIRST_YEAR or not 1 <= month <= 12 or not number:
		raise Unreadable(SERIES_UNREADABLE, label, value)
	rate = Decimal(number[0].replace(",", "."))
	if not LOWEST <= rate <= HIGHEST:
		raise Unreadable(SERIES_IMPLAUSIBLE, rate, label, LOWEST, HIGHEST)
	return date(int(found[1]), month, 1), rate


def parse_series(text: str) -> tuple[Rate, ...]:
	"""The half-years of the time series in the CSV of the statistics web service, by date: the value of January is
	valid from 1 January, that of July from 1 July. Unreadable where the answer is not this series, a value is no
	plausible base rate, the months of a half-year differ or lack its first month, or there are too few months."""
	lines = [_cells(line) for line in text.lstrip("\ufeff").splitlines() if line.strip()]
	key = lines[0][1] if lines and len(lines[0]) > 1 else ""
	title = lines[1][1] if len(lines) > 1 and len(lines[1]) > 1 else ""
	if key != SERIES_KEY or not title.startswith(SERIES_TITLE):
		raise Unreadable(SERIES_FOREIGN, f"{key} {title}".strip()[:120])
	months: dict[date, Decimal] = {}
	for cells in lines:
		found = _series_month(cells)
		if found and months.setdefault(found[0], found[1]) != found[1]:
			raise Unreadable(SERIES_MONTHS_DIFFER, _half_year(found[0]))
	if len(months) < MIN_MONTHS:
		raise Unreadable(SERIES_TOO_FEW, len(months), MIN_MONTHS)
	for month, rate in sorted(months.items()):
		start = _half_year(month)
		if start not in months:
			raise Unreadable(SERIES_NO_START, month.strftime("%Y-%m"))
		if rate != months[start]:
			raise Unreadable(SERIES_MONTHS_DIFFER, start)
	return tuple(Rate(month, rate) for month, rate in sorted(months.items()) if month.month in (1, 7))


def following(day: date) -> date:
	"""The 1 January or 1 July after the half-year that starts on day."""
	return date(day.year, 7, 1) if day.month < 7 else date(day.year + 1, 1, 1)


def _gap(previous: date | None, rows: Sequence[Rate]) -> tuple[date, date] | None:
	for row in rows:
		if previous is not None and row.valid_from != following(previous):
			return previous, row.valid_from
		previous = row.valid_from
	return None


def decide(stored: Iterable[Rate], fetched: Sequence[Rate], today: date) -> Decision:
	"""What the table of a company takes from the rows of the series: the half-years after its newest row, each right
	after the one before, up to the half-year after today; or nothing, with the reason, where the rows are implausible
	or contradict the table. Rows that lack only the next half-year, which the table already holds by hand, are
	nothing new, not a refusal: the series carries a half-year only from its first month on."""
	stored = list(stored)
	fetched = sorted(fetched, key=lambda row: row.valid_from)
	if len(fetched) < MIN_ROWS:
		return Decision(Result.REFUSED, reason=TOO_FEW, values=(len(fetched), MIN_ROWS))
	published: dict[date, Decimal] = {}
	twice = set()
	for row in fetched:
		if published.setdefault(row.valid_from, row.rate) != row.rate:
			twice.add(row.valid_from)
	if twice:
		return Decision(Result.REFUSED, reason=TWICE, values=(tuple(sorted(twice)),))
	contradicted = sorted(
		row.valid_from for row in stored if published.get(row.valid_from, row.rate) != row.rate
	)
	if contradicted:
		return Decision(Result.REFUSED, reason=CONTRADICTS, values=(tuple(contradicted),))
	limit = following(date(today.year, 1 if today.month < 7 else 7, 1))
	newest_fetched = max(published)
	if newest_fetched > limit:
		return Decision(Result.REFUSED, reason=FUTURE, values=(newest_fetched, limit))
	newest_stored = max((row.valid_from for row in stored), default=None)
	if newest_stored is not None and newest_fetched < newest_stored:
		if newest_stored == following(newest_fetched):
			return Decision(Result.NOTHING_NEW)
		return Decision(Result.REFUSED, reason=OLDER, values=(newest_fetched, newest_stored))
	new = tuple(row for row in fetched if newest_stored is None or row.valid_from > newest_stored)
	gap = _gap(newest_stored, new)
	if gap:
		return Decision(Result.REFUSED, reason=GAP, values=gap)
	return Decision(Result.ADDED, rows=new) if new else Decision(Result.NOTHING_NEW)


def missing(stored: Iterable[Rate], today: date) -> date | None:
	"""The 1 January or 1 July that starts the half-year of today, where the series knows a rate for today but none
	valid from that day or later: § 247 Abs. 1 Satz 2 BGB changes the rate then, and the Bundesbank publishes it for
	every half-year, also when it stays the same. None where the series has no rate for today at all."""
	stored = list(stored)
	if not any(row.valid_from <= today for row in stored):
		return None
	start = _half_year(today)
	return start if max(row.valid_from for row in stored) < start else None


def known_until(stored: Iterable[Rate]) -> date | None:
	"""The last day the series knows the rate of: the end of the half-year of its newest value, since the rate changes
	only on 1 January and 1 July and a later one is known only once it is published. None for an empty series."""
	newest = max((row.valid_from for row in stored), default=None)
	return None if newest is None else following(_half_year(newest)) - timedelta(days=1)


class Provider:
	"""The provider Deutsche Bundesbank as the hook forderungsbote_reference_rate_providers names it. `fetch` returns
	the text of an address or raises forderungsbote.rates.Unreachable."""

	name = "Deutsche Bundesbank"

	def __init__(self, fetch: Callable[[str], str]):
		self.fetch = fetch

	def read(self, series_key: str) -> tuple[Rate, ...]:
		if series_key != SERIES_KEY:
			raise Unreadable(OTHER_SERIES, SERIES_KEY, series_key)
		return parse_series(self.fetch(SERIES_SOURCE))

	decide = staticmethod(decide)
	missing = staticmethod(missing)
	known_until = staticmethod(known_until)


def _fetch(url: str) -> str:
	from forderungsbote.rates import http

	return http.get_text(url)


PROVIDER = Provider(_fetch)
