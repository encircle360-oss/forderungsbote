"""The German preset: the base rate of § 247 BGB as a series with the values the Deutsche Bundesbank published since
2002, its provider, and the rule for the start of default of § 286 Abs. 3 BGB. Data and rules only; nothing here is
applied until a site loads it.

**Base rate.** The values from 1 January 2002 to 1 July 2026 are those of the time series BBIN1.M.DE.BBK.BBKBAS2.EUR.ME
of the statistics web service of the Deutsche Bundesbank as read on 29.12.2026, the value from 1 January 2027 the one
the Bundesbank announced on its page about the base rate; old invoices compute from them.

**Start of default.** REMINDER_OR_30_DAYS: the earlier of the built-in rule "Day After the First Reminder" and the day
after the 30 days of § 286 Abs. 3 Satz 1 BGB: 30 days after the due date and the receipt of the invoice, the day of
that event not counted (§ 187 Abs. 1 BGB), the period ending with its last day (§ 188 Abs. 1 BGB) or the next working
day (§ 193 BGB, without public holidays, which depend on the place of performance). The day of the invoice stands for
its receipt. Towards a consumer the 30 days count only where the invoice pointed them out (Halbsatz 2)."""

from datetime import date, timedelta
from decimal import Decimal

from forderungsbote.claim import ONE_DAY, Reminder, Rule, after_first_reminder
from forderungsbote.presets import Preset, SeriesPreset
from forderungsbote.presets.bundesbank import SERIES_KEY, SERIES_SOURCE, Provider
from forderungsbote.rates import Rate

BASE_RATE_TITLE = "Basiszinssatz § 247 BGB"
DAYS_TO_DEFAULT = 30
_PUBLISHED = (
	(2002, 1, "2.57"),
	(2002, 7, "2.47"),
	(2003, 1, "1.97"),
	(2003, 7, "1.22"),
	(2004, 1, "1.14"),
	(2004, 7, "1.13"),
	(2005, 1, "1.21"),
	(2005, 7, "1.17"),
	(2006, 1, "1.37"),
	(2006, 7, "1.95"),
	(2007, 1, "2.70"),
	(2007, 7, "3.19"),
	(2008, 1, "3.32"),
	(2008, 7, "3.19"),
	(2009, 1, "1.62"),
	(2009, 7, "0.12"),
	(2010, 1, "0.12"),
	(2010, 7, "0.12"),
	(2011, 1, "0.12"),
	(2011, 7, "0.37"),
	(2012, 1, "0.12"),
	(2012, 7, "0.12"),
	(2013, 1, "-0.13"),
	(2013, 7, "-0.38"),
	(2014, 1, "-0.63"),
	(2014, 7, "-0.73"),
	(2015, 1, "-0.83"),
	(2015, 7, "-0.83"),
	(2016, 1, "-0.83"),
	(2016, 7, "-0.88"),
	(2017, 1, "-0.88"),
	(2017, 7, "-0.88"),
	(2018, 1, "-0.88"),
	(2018, 7, "-0.88"),
	(2019, 1, "-0.88"),
	(2019, 7, "-0.88"),
	(2020, 1, "-0.88"),
	(2020, 7, "-0.88"),
	(2021, 1, "-0.88"),
	(2021, 7, "-0.88"),
	(2022, 1, "-0.88"),
	(2022, 7, "-0.88"),
	(2023, 1, "1.62"),
	(2023, 7, "3.12"),
	(2024, 1, "3.62"),
	(2024, 7, "3.37"),
	(2025, 1, "2.27"),
	(2025, 7, "1.27"),
	(2026, 1, "1.27"),
	(2026, 7, "1.52"),
	(2027, 1, "2.02"),
)
PUBLISHED = tuple(Rate(date(year, month, 1), Decimal(rate)) for year, month, rate in _PUBLISHED)


def _workday(day: date) -> date:
	while day.weekday() >= 5:
		day += ONE_DAY
	return day


def _reminder_or_30_days(
	due: date, issued: date, consumer: bool, notice: bool, reminders: tuple[Reminder, ...]
) -> date | None:
	found = [day for day in (after_first_reminder(reminders, due),) if day is not None]
	if not consumer or notice:
		found.append(_workday(max(due, issued) + timedelta(days=DAYS_TO_DEFAULT)) + ONE_DAY)
	return min(found) if found else None


REMINDER_OR_30_DAYS = Rule("First Reminder or 30 Days After Due Date and Receipt", _reminder_or_30_days)

BASE_RATE = SeriesPreset(
	title=BASE_RATE_TITLE,
	country="Germany",
	issuer=Provider.name,
	provider=Provider.name,
	series_key=SERIES_KEY,
	day_count="Actual/365",
	values=PUBLISHED,
	source=SERIES_SOURCE,
)

PRESET = Preset("Germany", series=(BASE_RATE,), rules=(REMINDER_OR_30_DAYS,))
