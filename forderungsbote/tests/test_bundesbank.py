"""The base rate from the data interface of the Deutsche Bundesbank, read from the copy of its time series in
fixtures/: what the parser takes from it, every rule that keeps the fetched values from changing a stored series where
they should not, the half-year a series lacks and until when it is known. Nothing here goes to the network, and no test depends on the date it runs on."""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest import TestCase, mock

from forderungsbote.presets import bundesbank, germany
from forderungsbote.rates import Rate, Result, Unreadable, http

D = Decimal
TODAY = date(2026, 12, 29)
MINUS = chr(0x2212)
SERIES_TEXT = (Path(__file__).parent / "fixtures" / "bundesbank_basiszinssatz_zeitreihe.csv").read_text(
	encoding="utf-8"
)
SERIES_ROWS = bundesbank.parse_series(SERIES_TEXT)
HEAD_LINES = 9
# The series as it will read once it reaches January 2027.
JANUARY_2027 = "2027-01;2,02;\n"
FETCHED = bundesbank.parse_series(SERIES_TEXT + JANUARY_2027)
SECOND_HALF_2026 = re.compile(r"^2026-(07|08|09|10|11|12);1,52;.*\n", re.MULTILINE)
STORED = tuple(row for row in FETCHED if date(2023, 1, 1) <= row.valid_from <= date(2026, 7, 1))
WITHOUT_JULY_2026 = tuple(row for row in FETCHED if row.valid_from != date(2026, 7, 1))


def decide(stored, fetched, today=TODAY):
	return bundesbank.decide(stored, fetched, today)


class DecideTest(TestCase):
	def test_the_rate_of_a_new_half_year_is_appended(self):
		decision = decide(STORED, FETCHED)
		self.assertEqual(decision.result, Result.ADDED)
		self.assertEqual(decision.rows, (Rate(date(2027, 1, 1), D("2.02")),))

	def test_only_dates_after_the_newest_stored_one_are_appended(self):
		"""Older half-years of the series the table lacks are no business of the retrieval; the table of a company
		keeps what it was given."""
		self.assertEqual(decide(STORED[-2:], FETCHED).rows, (Rate(date(2027, 1, 1), D("2.02")),))

	def test_several_new_half_years_are_appended_in_their_order(self):
		decision = decide(STORED[:-2], FETCHED)
		self.assertEqual(decision.result, Result.ADDED)
		self.assertEqual(
			[row.valid_from for row in decision.rows], [date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1)]
		)

	def test_a_table_that_holds_the_newest_rate_gets_nothing(self):
		decision = decide((*STORED, FETCHED[-1]), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.NOTHING_NEW, ()))

	def test_an_empty_table_takes_every_half_year_of_the_series(self):
		decision = decide((), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.ADDED, FETCHED))

	def test_a_series_that_lacks_the_current_half_year_adds_nothing(self):
		"""The series carries a half-year only from its month on; until then a run adds nothing, and the check warns
		about the missing half-year."""
		on = date(2027, 1, 5)
		decision = decide(STORED, SERIES_ROWS, today=on)
		self.assertEqual((decision.result, decision.rows), (Result.NOTHING_NEW, ()))
		self.assertEqual(bundesbank.missing(STORED, on), date(2027, 1, 1))

	def test_a_rate_entered_by_hand_before_the_series_carries_it_is_nothing_new(self):
		"""Someone entered the announced rate before the series shows it; that is no reason for an entry in the Error
		Log, and once the series carries the same rate, still nothing new."""
		by_hand = (*STORED, Rate(date(2027, 1, 1), D("2.02")))
		self.assertEqual(decide(by_hand, SERIES_ROWS).result, Result.NOTHING_NEW)
		self.assertEqual(decide(by_hand, FETCHED).result, Result.NOTHING_NEW)

	def test_a_rate_entered_by_hand_that_the_series_contradicts_is_refused(self):
		by_hand = (*STORED, Rate(date(2027, 1, 1), D("2.12")))
		decision = decide(by_hand, FETCHED)
		self.assertEqual((decision.result, decision.reason), (Result.REFUSED, bundesbank.CONTRADICTS))
		self.assertEqual(decision.values, ((date(2027, 1, 1),),))

	def test_a_stored_rate_the_series_contradicts_refuses_the_whole_retrieval(self):
		"""The table is never overwritten: where the series and the table disagree on a date, someone has to look."""
		stored = (*STORED[:-1], Rate(date(2026, 7, 1), D("1.62")))
		decision = decide(stored, FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(decision.reason, bundesbank.CONTRADICTS)
		self.assertEqual(decision.values, ((date(2026, 7, 1),),))

	def test_every_contradicted_date_is_named(self):
		stored = (Rate(date(2025, 1, 1), D("2.37")), Rate(date(2026, 1, 1), D("1.17")))
		self.assertEqual(decide(stored, FETCHED).values, ((date(2025, 1, 1), date(2026, 1, 1)),))

	def test_a_stored_date_the_series_does_not_hold_contradicts_nothing(self):
		stored = (Rate(date(2001, 7, 1), D("3.62")), *STORED)
		self.assertEqual(decide(stored, FETCHED).result, Result.ADDED)

	def test_rows_with_two_rates_for_one_date_are_refused(self):
		decision = decide(STORED, (*FETCHED, Rate(date(2027, 1, 1), D("2.12"))))
		self.assertEqual((decision.result, decision.reason), (Result.REFUSED, bundesbank.TWICE))
		self.assertEqual(decision.values, ((date(2027, 1, 1),),))

	def test_fewer_rows_than_a_handful_are_refused(self):
		for count in range(bundesbank.MIN_ROWS):
			with self.subTest(count=count):
				decision = decide(STORED[:-1], FETCHED[len(FETCHED) - count :])
				self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
				self.assertEqual(decision.reason, bundesbank.TOO_FEW)
				self.assertEqual(decision.values, (count, bundesbank.MIN_ROWS))
		self.assertEqual(decide(STORED[:-1], FETCHED[-bundesbank.MIN_ROWS :]).result, Result.ADDED)

	def test_a_rate_valid_after_the_next_half_year_is_refused(self):
		"""An error such as 2072 would otherwise end every later warning about a missing half-year."""
		typo = bundesbank.parse_series(SERIES_TEXT + "2072-01;2,02;\n")
		decision = decide(STORED, typo)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.FUTURE, (date(2072, 1, 1), date(2027, 1, 1)))
		)
		early = decide(STORED, FETCHED, today=date(2026, 6, 30))
		self.assertEqual(
			(early.reason, early.values), (bundesbank.FUTURE, (date(2027, 1, 1), date(2026, 7, 1)))
		)
		self.assertEqual(decide(STORED, FETCHED, today=date(2026, 7, 1)).result, Result.ADDED)

	def test_a_half_year_missing_between_the_table_and_the_new_rows_is_refused(self):
		decision = decide(STORED[:-1], WITHOUT_JULY_2026)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.GAP, (date(2026, 1, 1), date(2027, 1, 1)))
		)
		from_series = bundesbank.parse_series(SECOND_HALF_2026.sub("", SERIES_TEXT) + JANUARY_2027)
		self.assertEqual(from_series, WITHOUT_JULY_2026)
		self.assertEqual(decide(STORED[:-1], from_series).reason, bundesbank.GAP)
		self.assertEqual(decide((), WITHOUT_JULY_2026).reason, bundesbank.GAP)

	def test_rows_older_than_the_table_by_more_than_one_half_year_are_refused(self):
		ahead = (*STORED, Rate(date(2027, 1, 1), D("2.02")), Rate(date(2027, 7, 1), D("2.02")))
		decision = decide(ahead, SERIES_ROWS, today=date(2027, 3, 1))
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.OLDER, (date(2026, 7, 1), date(2027, 7, 1)))
		)

	def test_the_parsed_copy_of_the_series_mutated_keeps_every_rule(self):
		"""The rules hold for what the parser reads from a changed series, not only for rows built by hand."""
		contradicting = bundesbank.parse_series(SERIES_TEXT.replace(";1,52;", ";1,62;"))
		self.assertEqual(decide(STORED, contradicting).reason, bundesbank.CONTRADICTS)
		self.assertEqual(decide(STORED, SERIES_ROWS).result, Result.NOTHING_NEW)


class TextsTest(TestCase):
	def test_the_warning_names_the_page_on_which_the_bundesbank_announces_the_rate(self):
		self.assertEqual(
			bundesbank.ANNOUNCEMENT,
			"https://www.bundesbank.de/de/bundesbank/organisation/agb-und-regelungen/basiszinssatz-607820",
		)

	def test_the_series_comes_from_the_documented_web_service(self):
		self.assertEqual(
			bundesbank.SERIES_SOURCE,
			"https://api.statistiken.bundesbank.de/rest/data/BBIN1/M.DE.BBK.BBKBAS2.EUR.ME?format=csv&lang=de",
		)

	def test_the_half_year_after_a_day(self):
		self.assertEqual(bundesbank.following(date(2026, 1, 1)), date(2026, 7, 1))
		self.assertEqual(bundesbank.following(date(2026, 7, 1)), date(2027, 1, 1))


class SeriesParseTest(TestCase):
	def refusal(self, text: str) -> Unreadable:
		with self.assertRaises(Unreadable) as raised:
			bundesbank.parse_series(text)
		return raised.exception

	def test_the_series_holds_every_half_year_from_january_2002_to_july_2026(self):
		self.assertEqual(len(SERIES_ROWS), 50)
		self.assertEqual(SERIES_ROWS[0], Rate(date(2002, 1, 1), D("2.57")))
		self.assertEqual(SERIES_ROWS[-1], Rate(date(2026, 7, 1), D("1.52")))
		self.assertTrue(
			all(row.valid_from.day == 1 and row.valid_from.month in (1, 7) for row in SERIES_ROWS)
		)

	def test_the_shipped_history_is_the_series_with_the_announced_rate_of_january_2027(self):
		self.assertEqual(germany.PUBLISHED[:-1], SERIES_ROWS)
		self.assertEqual(germany.PUBLISHED[-1], Rate(date(2027, 1, 1), D("2.02")))

	def test_the_series_agrees_with_every_shipped_rate_but_the_newest(self):
		"""On 29.12.2026 the series ended with December 2026: the rate from 1 January 2027 was announced, but the
		series carried it only from its month on."""
		by_series = {row.valid_from: row.rate for row in SERIES_ROWS}
		for shipped in germany.PUBLISHED[:-1]:
			with self.subTest(valid_from=shipped.valid_from):
				self.assertEqual(by_series[shipped.valid_from], shipped.rate)
		self.assertNotIn(date(2027, 1, 1), by_series)

	def test_the_series_reads_with_windows_line_ends_and_any_minus_sign(self):
		self.assertEqual(bundesbank.parse_series(SERIES_TEXT.replace("\n", "\r\n")), SERIES_ROWS)
		self.assertEqual(bundesbank.parse_series(SERIES_TEXT.replace(";-0,", f";{MINUS}0,")), SERIES_ROWS)

	def test_an_answer_that_is_not_the_series_of_the_base_rate_is_refused(self):
		for text in (
			"",
			"<html><body>Wartungsarbeiten</body></html>",
			SERIES_TEXT.replace("BBIN1.M.DE.BBK.BBKBAS2.EUR.ME;", "BBIN1.M.DE.BBK.BBKBAS1.EUR.ME;", 1),
			SERIES_TEXT.replace("Basiszinssatz gemäß BGB", "Basiszinssatz gemäß DÜG", 1),
		):
			with self.subTest(text=text[:40]):
				self.assertEqual(self.refusal(text).reason, bundesbank.SERIES_FOREIGN)

	def test_a_value_that_is_no_base_rate_is_refused(self):
		for line, values in (
			("2026-12;n. v.;", ("2026-12", "n. v.")),
			("2026-12;;", ("2026-12", "")),
			("2026-12;1,52 %;", ("2026-12", "1,52 %")),
			("2026-13;1,52;", ("2026-13", "1,52")),
			("2001-12;3,62;", ("2001-12", "3,62")),
		):
			with self.subTest(line=line):
				refusal = self.refusal(SERIES_TEXT.replace("2026-12;1,52;", line))
				self.assertEqual((refusal.reason, refusal.values), (bundesbank.SERIES_UNREADABLE, values))

	def test_a_value_outside_the_plausible_band_is_refused(self):
		refusal = self.refusal(SERIES_TEXT.replace("2026-12;1,52;", "2026-12;15,52;"))
		self.assertEqual(refusal.reason, bundesbank.SERIES_IMPLAUSIBLE)
		self.assertEqual(refusal.values, (D("15.52"), "2026-12", D(-5), D(15)))

	def test_months_of_one_half_year_with_different_rates_are_refused(self):
		for text in (
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;1,62;"),
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;1,52;\n2026-12;1,62;"),
		):
			with self.subTest(text=text[-30:]):
				refusal = self.refusal(text)
				self.assertEqual(
					(refusal.reason, refusal.values), (bundesbank.SERIES_MONTHS_DIFFER, (date(2026, 7, 1),))
				)

	def test_a_half_year_without_its_first_month_is_refused(self):
		refusal = self.refusal(SERIES_TEXT.replace("2026-07;1,52;Bemerkung\n", ""))
		self.assertEqual((refusal.reason, refusal.values), (bundesbank.SERIES_NO_START, ("2026-08",)))

	def test_a_series_with_too_few_months_is_refused(self):
		lines = SERIES_TEXT.splitlines()
		months = [line for line in lines if re.match(r"\d{4}-\d{2};", line)]
		short = "\n".join(lines[:HEAD_LINES] + months[-(bundesbank.MIN_MONTHS - 1) :])
		refusal = self.refusal(short)
		self.assertEqual(
			(refusal.reason, refusal.values), (bundesbank.SERIES_TOO_FEW, (29, bundesbank.MIN_MONTHS))
		)
		enough = "\n".join(lines[:HEAD_LINES] + months[-36:])
		self.assertEqual(len(bundesbank.parse_series(enough)), 6)


class HalfYearTest(TestCase):
	"""§ 247 Abs. 1 Satz 2 BGB: the base rate changes on 1 January and 1 July; the Bundesbank publishes it for each
	half-year, also when it stays the same."""

	RATES = (Rate(date(2026, 1, 1), D("1.27")), Rate(date(2026, 7, 1), D("1.52")))

	def test_a_series_whose_newest_value_is_older_than_the_half_year_of_today_lacks_that_half_year(self):
		self.assertEqual(bundesbank.missing(self.RATES, date(2027, 1, 1)), date(2027, 1, 1))
		self.assertEqual(bundesbank.missing(self.RATES, date(2027, 6, 30)), date(2027, 1, 1))
		self.assertEqual(bundesbank.missing(self.RATES[:1], date(2026, 7, 2)), date(2026, 7, 1))

	def test_a_series_with_the_value_of_the_half_year_of_today_or_a_later_one_lacks_none(self):
		self.assertIsNone(bundesbank.missing(self.RATES, date(2026, 7, 1)))
		self.assertIsNone(
			bundesbank.missing((*self.RATES, Rate(date(2027, 1, 1), D("2.02"))), date(2026, 12, 29))
		)

	def test_a_series_without_a_value_for_today_is_left_to_the_warning_that_no_value_covers_today(self):
		self.assertIsNone(bundesbank.missing((), date(2027, 1, 1)))
		self.assertIsNone(bundesbank.missing(self.RATES, date(2025, 12, 31)))

	def test_a_series_is_known_up_to_the_end_of_the_half_year_of_its_newest_value(self):
		self.assertEqual(bundesbank.known_until(self.RATES), date(2026, 12, 31))
		self.assertEqual(bundesbank.known_until(self.RATES[:1]), date(2026, 6, 30))
		self.assertIsNone(bundesbank.known_until(()))

	def test_the_shipped_values_start_each_on_a_first_of_january_or_july_since_2002(self):
		self.assertEqual(germany.PUBLISHED[0], Rate(date(2002, 1, 1), D("2.57")))
		for row in germany.PUBLISHED:
			with self.subTest(row=row):
				self.assertEqual((row.valid_from.day, row.valid_from.month in (1, 7)), (1, True))


class ProviderTest(TestCase):
	def test_the_provider_reads_the_series_from_the_data_interface(self):
		fetched = []

		def fetch(url):
			fetched.append(url)
			return SERIES_TEXT

		provider = bundesbank.Provider(fetch)
		self.assertEqual(provider.read(bundesbank.SERIES_KEY), SERIES_ROWS)
		self.assertEqual(fetched, [bundesbank.SERIES_SOURCE])
		self.assertEqual(provider.name, "Deutsche Bundesbank")

	def test_the_provider_reads_no_other_series(self):
		with self.assertRaises(Unreadable) as raised:
			bundesbank.Provider(lambda url: SERIES_TEXT).read("BBIN1.M.DE.BBK.BBKBAS1.EUR.ME")
		self.assertEqual(raised.exception.reason, bundesbank.OTHER_SERIES)

	def test_the_provider_decides_and_knows_the_half_years(self):
		self.assertEqual(bundesbank.PROVIDER.decide(STORED, FETCHED, TODAY).result, Result.ADDED)
		self.assertEqual(bundesbank.PROVIDER.missing(STORED, date(2027, 1, 5)), date(2027, 1, 1))
		self.assertEqual(bundesbank.PROVIDER.known_until(STORED), date(2026, 12, 31))

	def test_the_registered_provider_fetches_through_the_http_module(self):
		with mock.patch.object(http, "get_text", return_value=SERIES_TEXT) as get_text:
			self.assertEqual(bundesbank.PROVIDER.read(bundesbank.SERIES_KEY), SERIES_ROWS)
		get_text.assert_called_once_with(bundesbank.SERIES_SOURCE)
