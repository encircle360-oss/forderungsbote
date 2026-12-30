"""Reference interest rates over time: the rate of a day, the shipped values a series lacks, and the changes in a
period."""

from datetime import date, datetime
from decimal import Decimal
from unittest import TestCase

from forderungsbote import rates
from forderungsbote.rates import Rate

D = Decimal
RATES = (Rate(date(2026, 1, 1), D("1.27")), Rate(date(2026, 7, 1), D("1.52")))


class RateTest(TestCase):
	def test_the_rate_of_a_day_is_that_of_the_latest_value_before_it(self):
		self.assertEqual(rates.rate_on(RATES, date(2026, 6, 30)), D("1.27"))
		self.assertEqual(rates.rate_on(RATES, date(2026, 7, 1)), D("1.52"))
		self.assertIsNone(rates.rate_on(RATES, date(2025, 12, 31)))

	def test_a_series_lacks_each_shipped_value_whose_date_it_does_not_hold(self):
		"""A value the series holds for a date stays as it is, also where it differs from the shipped one."""
		held = (Rate(date(2026, 1, 1), D("9.99")),)
		self.assertEqual(rates.lacking(held, RATES), RATES[1:])
		self.assertEqual(rates.lacking(RATES, RATES), ())

	def test_the_changes_after_the_first_day_up_to_the_last(self):
		self.assertEqual(
			rates.changes(RATES, date(2025, 12, 1), date(2026, 7, 1)), (date(2026, 1, 1), date(2026, 7, 1))
		)
		self.assertEqual(rates.changes(RATES, date(2026, 1, 1), date(2026, 6, 30)), ())

	def test_a_refusal_keeps_its_reason_and_values(self):
		refusal = rates.Unreadable("{0} and {1}", 1, 2)
		self.assertEqual(
			(refusal.reason, refusal.values, str(refusal)), ("{0} and {1}", (1, 2), "{0} and {1}")
		)


class TwiceTest(TestCase):
	def test_the_dates_a_series_holds_twice(self):
		self.assertEqual(rates.twice((*RATES, Rate(date(2026, 7, 1), D("1.62")))), (date(2026, 7, 1),))
		self.assertEqual(rates.twice(RATES), ())


class RetrievalOverdueTest(TestCase):
	NOW = datetime(2027, 1, 20, 9, 0)
	LONG_AGO = datetime(2026, 1, 1)

	def test_a_retrieval_that_has_not_succeeded_for_more_than_a_week_is_overdue(self):
		self.assertTrue(rates.retrieval_overdue(True, datetime(2027, 1, 13, 8, 59), self.LONG_AGO, self.NOW))
		self.assertTrue(rates.retrieval_overdue(True, None, self.LONG_AGO, self.NOW))
		self.assertTrue(rates.retrieval_overdue(True, None, None, self.NOW))

	def test_a_retrieval_within_the_week_is_not(self):
		self.assertFalse(rates.retrieval_overdue(True, datetime(2027, 1, 13, 9, 0), self.LONG_AGO, self.NOW))
		self.assertFalse(rates.retrieval_overdue(True, self.NOW, None, self.NOW))

	def test_the_week_counts_from_switching_on_where_that_is_later(self):
		yesterday = datetime(2027, 1, 19, 9, 0)
		self.assertFalse(rates.retrieval_overdue(True, None, yesterday, self.NOW))
		self.assertFalse(rates.retrieval_overdue(True, self.LONG_AGO, yesterday, self.NOW))

	def test_without_the_automatic_retrieval_nothing_is_overdue(self):
		self.assertFalse(rates.retrieval_overdue(False, None, None, self.NOW))


class HalfYearEndTest(TestCase):
	def test_the_last_day_of_the_half_year_of_a_day(self):
		self.assertEqual(rates.half_year_end(date(2026, 3, 1)), date(2026, 6, 30))
		self.assertEqual(rates.half_year_end(date(2026, 7, 1)), date(2026, 12, 31))
