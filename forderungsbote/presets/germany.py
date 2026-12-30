"""The German preset: the base rate of § 247 BGB as a series with the values the Deutsche Bundesbank published since
2002, its provider, the rule for the start of default of § 286 Abs. 3 BGB, and the German dunning levels. Data and
rules only; nothing here is applied until a site loads it.

**Base rate.** The values from 1 January 2002 to 1 July 2026 are those of the time series BBIN1.M.DE.BBK.BBKBAS2.EUR.ME
of the statistics web service of the Deutsche Bundesbank as read on 29.12.2026, the value from 1 January 2027 the one
the Bundesbank announced on its page about the base rate; old invoices compute from them.

**Start of default.** REMINDER_OR_30_DAYS: the earlier of the built-in rule "Day After the First Reminder" and the day
after the 30 days of § 286 Abs. 3 Satz 1 BGB: 30 days after the due date and the receipt of the invoice, the day of
that event not counted (§ 187 Abs. 1 BGB), the period ending with its last day (§ 188 Abs. 1 BGB) or the next working
day (§ 193 BGB, without public holidays, which depend on the place of performance). The day of the invoice stands for
its receipt. Towards a consumer the 30 days count only where the invoice pointed them out (Halbsatz 2).

**Spread.** Towards a consumer the spread is 5 percentage points above the base rate (§ 288 Abs. 1 Satz 2 BGB), towards
a business 9 points for a claim for payment (§ 288 Abs. 2 BGB); a level for consumers carries at most 5.

**Levels.** A payment reminder five days after the due date, without fee or interest, fourteen days to pay, sent by
e-mail automatically; a first dunning letter due the day after the reminder's deadline (fifteen days after the
reminder), fourteen days to pay, with the flat sum of 40 euros of § 288 Abs. 5 BGB and interest at 9 points towards
businesses and without flat sum at 5 points towards consumers, sent after confirmation; a second dunning letter the day
after the first letter's deadline, fourteen days to pay, the flat sum once in total and the interest running on, after
confirmation. Every letter states its deadline as a date."""

from datetime import date, timedelta
from decimal import Decimal

from forderungsbote import levels
from forderungsbote.claim import ONE_DAY, Reminder, Rule, after_first_reminder
from forderungsbote.presets import Action, LevelPreset, Preset, SeriesPreset, Text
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

BASE_RATE_TITLES = {
	"de": "Basiszinssatz nach § 247 BGB",
	"en": "base rate under section 247 of the German Civil Code",
}
BASE_RATE = SeriesPreset(
	title=BASE_RATE_TITLE,
	country="Germany",
	issuer=Provider.name,
	provider=Provider.name,
	series_key=SERIES_KEY,
	day_count="Actual/365",
	values=PUBLISHED,
	source=SERIES_SOURCE,
	consumer_spread_limit=Decimal(5),
	titles=tuple(BASE_RATE_TITLES.items()),
)

DEADLINE = "{{ frappe.utils.formatdate(payment_deadline) | e }}"
EMPTY_LINE = "<p><br></p>"
"""An empty line as Frappe's letter-text editor writes it; ERPNext's print, the print app and an e-mail show it as one."""
BUSINESS_DE = "<p>Sehr geehrte Damen und Herren,</p>" + EMPTY_LINE
BUSINESS_EN = "<p>Dear Sir or Madam,</p>" + EMPTY_LINE
CONSUMER_DE = "<p>Guten Tag {{ customer_name | e }},</p>" + EMPTY_LINE
CONSUMER_EN = "<p>Dear {{ customer_name | e }},</p>" + EMPTY_LINE
EITHER_DE = (
	'<p>{% if customer_kind == "Consumer" %}Guten Tag {{ customer_name | e }},'
	"{% else %}Sehr geehrte Damen und Herren,{% endif %}</p>" + EMPTY_LINE
)
EITHER_EN = (
	'<p>{% if customer_kind == "Consumer" %}Dear {{ customer_name | e }},{% else %}Dear Sir or Madam,{% endif %}</p>'
	+ EMPTY_LINE
)
CLOSING_DE = EMPTY_LINE + "<p>Mit freundlichen Grüßen</p>"
CLOSING_EN = EMPTY_LINE + "<p>Kind regards</p>"
REMINDER_TEXTS = (
	Text(
		"de",
		EITHER_DE
		+ "<p>sicher ist es Ihrer Aufmerksamkeit entgangen: Die folgenden Beträge sind noch offen. Bitte überweisen Sie "
		"sie bis zum "
		+ DEADLINE
		+ ". Haben Sie in den letzten Tagen bereits gezahlt, betrachten Sie dieses Schreiben "
		"bitte als gegenstandslos.</p>",
		CLOSING_DE,
		"Zahlungserinnerung",
	),
	Text(
		"en",
		EITHER_EN
		+ "<p>The amounts below are still open, which may have escaped your attention. Please transfer them by "
		+ DEADLINE
		+ ". If you have paid in the last few days, please disregard this letter.</p>",
		CLOSING_EN,
		"Payment Reminder",
	),
)


def _first(salutation_de: str, salutation_en: str, charges_de: str, charges_en: str) -> tuple[Text, ...]:
	return (
		Text(
			"de",
			salutation_de
			+ "<p>trotz unserer Zahlungserinnerung sind die folgenden Beträge noch offen. Bitte überweisen Sie sie"
			+ charges_de
			+ " bis zum "
			+ DEADLINE
			+ ".</p>",
			CLOSING_DE,
			"Mahnung",
		),
		Text(
			"en",
			salutation_en
			+ "<p>Despite our payment reminder, the amounts below are still open. Please transfer them"
			+ charges_en
			+ " by "
			+ DEADLINE
			+ ".</p>",
			CLOSING_EN,
			"Reminder",
		),
	)


def _second(salutation_de: str, salutation_en: str, charges_de: str, charges_en: str) -> tuple[Text, ...]:
	return (
		Text(
			"de",
			salutation_de
			+ "<p>trotz unserer Mahnung sind die folgenden Beträge weiterhin offen. Bitte überweisen Sie sie"
			+ charges_de
			+ " bis zum "
			+ DEADLINE
			+ ". Danach behalten wir uns weitere Schritte vor.</p>",
			CLOSING_DE,
			"2. Mahnung",
		),
		Text(
			"en",
			salutation_en
			+ "<p>Despite our reminder, the amounts below are still open. Please transfer them"
			+ charges_en
			+ " by "
			+ DEADLINE
			+ ". After that we reserve further steps.</p>",
			CLOSING_EN,
			"Second Reminder",
		),
	)


FINAL_TITLES = {"de": "Letzte Mahnung", "en": "Final Reminder"}
VERBRAUCHER = " (Verbraucher)"
PRINT_APP_TITLES = frozenset(
	{
		"Payment Reminder",
		"Reminder",
		"Second Reminder",
		"Final Reminder",
		"Zahlungserinnerung",
		"Mahnung",
		"2. Mahnung",
		"Letzte Mahnung",
	}
)
"""The titles the print app printed by default, in English and German; a level that kept one of them keeps the
titles of the preset per language."""
CHARGES_DE = (
	"{% if dunning_fee and total_interest %} mit den angegebenen Zinsen und Kosten"
	"{% elif dunning_fee %} mit den angegebenen Kosten"
	"{% elif total_interest %} mit den angegebenen Zinsen{% endif %}"
)
CHARGES_EN = (
	"{% if dunning_fee and total_interest %} with the interest and charges stated"
	"{% elif dunning_fee %} with the charges stated"
	"{% elif total_interest %} with the interest stated{% endif %}"
)
"""The charges a letter names, chosen by what the Dunning claims, so that the text is true with or without a fee or
interest."""
FIRST_TEXTS = _first(BUSINESS_DE, BUSINESS_EN, CHARGES_DE, CHARGES_EN)
FIRST_CONSUMER_TEXTS = _first(CONSUMER_DE, CONSUMER_EN, CHARGES_DE, CHARGES_EN)
SECOND_TEXTS = _second(BUSINESS_DE, BUSINESS_EN, CHARGES_DE, CHARGES_EN)
SECOND_CONSUMER_TEXTS = _second(CONSUMER_DE, CONSUMER_EN, CHARGES_DE, CHARGES_EN)
FLAT_SUM = Decimal(40)
PAYMENT_DAYS = 14
AUTOMATIC_EMAIL = (Action(levels.SEND_BY_EMAIL, levels.AUTOMATIC),)
CONFIRMED_EMAIL = (Action(levels.SEND_BY_EMAIL, levels.BY_CONFIRMATION),)


def _letter(
	title: str, number: int, kind: str, fee: Decimal, spread: Decimal, texts: tuple[Text, ...]
) -> LevelPreset:
	return LevelPreset(
		title=title,
		number=number,
		customer_kind=kind,
		wait_days=PAYMENT_DAYS + 1,
		payment_days=PAYMENT_DAYS,
		fee=fee,
		series=BASE_RATE_TITLE,
		spread=spread,
		interest_start=REMINDER_OR_30_DAYS.name,
		flat_sum_basis=levels.PER_INVOICE,
		actions=CONFIRMED_EMAIL,
		texts=texts,
	)


LEVELS = (
	LevelPreset(
		title="Zahlungserinnerung",
		number=1,
		customer_kind=levels.ALL,
		wait_days=5,
		payment_days=PAYMENT_DAYS,
		interest_start=REMINDER_OR_30_DAYS.name,
		flat_sum_basis=levels.PER_INVOICE,
		actions=AUTOMATIC_EMAIL,
		texts=REMINDER_TEXTS,
	),
	_letter("1. Mahnung", 2, levels.BUSINESS, FLAT_SUM, Decimal(9), FIRST_TEXTS),
	_letter("1. Mahnung (Verbraucher)", 2, levels.CONSUMER, Decimal(0), Decimal(5), FIRST_CONSUMER_TEXTS),
	_letter("2. Mahnung", 3, levels.BUSINESS, FLAT_SUM, Decimal(9), SECOND_TEXTS),
	_letter("2. Mahnung (Verbraucher)", 3, levels.CONSUMER, Decimal(0), Decimal(5), SECOND_CONSUMER_TEXTS),
)

PRESET = Preset("Germany", series=(BASE_RATE,), rules=(REMINDER_OR_30_DAYS,), levels=LEVELS)
