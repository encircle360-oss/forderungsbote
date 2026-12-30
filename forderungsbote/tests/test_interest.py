"""Default interest on an amount between two days at a reference rate plus a spread, split at every change of the
rate, with each day-count convention."""

from datetime import date
from decimal import Decimal
from unittest import TestCase

from forderungsbote import interest
from forderungsbote.interest import Period
from forderungsbote.rates import Rate

D = Decimal
RATES = (
	Rate(date(2026, 1, 1), D("1.27")),
	Rate(date(2026, 7, 1), D("1.52")),
	Rate(date(2027, 1, 1), D("2.02")),
)


def periods(amount, first, last, spread="9", convention=interest.ACTUAL_365, **kwargs):
	return interest.periods(D(amount), first, last, RATES, D(spread), convention, **kwargs)


class SplitTest(TestCase):
	def test_a_business_owes_nine_points_above_the_base_rate_split_at_each_half_year(self):
		"""§ 288 Abs. 2 BGB: 1.000 € from 18.06. to 25.11.2026: 13 days at 10,27 % and 148 days at 10,52 %."""
		found = periods(1000, date(2026, 6, 18), date(2026, 11, 25))
		self.assertEqual(
			found,
			(
				Period(
					date(2026, 6, 18),
					date(2026, 6, 30),
					13,
					D("1.27"),
					D(9),
					D("10.27"),
					D(1000) * D("10.27") * 13 / 100 / 365,
				),
				Period(
					date(2026, 7, 1),
					date(2026, 11, 25),
					148,
					D("1.52"),
					D(9),
					D("10.52"),
					D(1000) * D("10.52") * 148 / 100 / 365,
				),
			),
		)
		self.assertEqual(interest.total(found), found[0].amount + found[1].amount)
		self.assertEqual(interest.total(found).quantize(D("0.01")), D("46.31"))

	def test_a_consumer_owes_five_points(self):
		"""§ 288 Abs. 1 Satz 2 BGB."""
		(found,) = periods(365, date(2026, 7, 1), date(2026, 7, 10), spread="5")
		self.assertEqual(
			(found.days, found.rate, found.amount), (10, D("6.52"), D(365) * D("6.52") * 10 / 100 / 365)
		)

	def test_one_day_is_one_day(self):
		(found,) = periods(365, date(2026, 7, 1), date(2026, 7, 1), spread="0")
		self.assertEqual((found.days, found.amount), (1, D("1.52") / 100))

	def test_no_days_owe_nothing(self):
		self.assertEqual(periods(100, date(2026, 7, 11), date(2026, 7, 10)), ())
		self.assertEqual(interest.total(()), D(0))

	def test_without_the_rate_of_every_day_the_interest_is_not_known(self):
		self.assertIsNone(periods(100, date(2025, 12, 1), date(2026, 1, 10)))
		self.assertIsNone(periods(100, date(2027, 6, 1), date(2027, 7, 10), known_until=date(2027, 6, 30)))
		self.assertIsNotNone(periods(100, date(2027, 6, 1), date(2027, 6, 30), known_until=date(2027, 6, 30)))

	def test_an_unknown_convention_is_refused(self):
		self.assertRaises(
			ValueError, periods, 100, date(2026, 7, 1), date(2026, 7, 2), convention="Actual/364"
		)


class ConventionTest(TestCase):
	def test_actual_360_counts_the_days_of_the_calendar_over_360(self):
		(found,) = periods(
			360, date(2026, 7, 1), date(2026, 7, 31), spread="0", convention=interest.ACTUAL_360
		)
		self.assertEqual((found.days, found.amount), (31, D(360) * D("1.52") * 31 / 100 / 360))

	def test_thirty_360_counts_each_month_as_thirty_days(self):
		(found,) = periods(
			360, date(2026, 7, 1), date(2026, 7, 31), spread="0", convention=interest.THIRTY_360
		)
		self.assertEqual(found.days, 30)
		(february,) = periods(
			360, date(2026, 2, 1), date(2026, 2, 28), spread="0", convention=interest.THIRTY_360
		)
		self.assertEqual(february.days, 28)
		(whole,) = periods(
			360, date(2026, 1, 1), date(2026, 6, 30), spread="0", convention=interest.THIRTY_365
		)
		self.assertEqual((whole.days, whole.amount), (180, D(360) * D("1.27") * 180 / 100 / 365))

	def test_actual_actual_splits_at_the_year_end_and_counts_a_leap_year_with_366_days(self):
		rates = (Rate(date(2027, 7, 1), D("2")),)
		found = interest.periods(
			D(366), date(2027, 12, 31), date(2028, 1, 1), rates, D(0), interest.ACTUAL_ACTUAL
		)
		self.assertEqual(
			[(period.from_date, period.days, period.amount) for period in found],
			[
				(date(2027, 12, 31), 1, D(366) * 2 / 100 / 365),
				(date(2028, 1, 1), 1, D(366) * 2 / 100 / 366),
			],
		)

	def test_the_days_of_the_conventions(self):
		self.assertEqual(interest.days(date(2026, 1, 31), date(2026, 3, 1), interest.ACTUAL_365), 30)
		self.assertEqual(interest.days(date(2026, 1, 31), date(2026, 3, 1), interest.THIRTY_360), 31)
		self.assertEqual((interest.THIRTY_360, interest.THIRTY_365), ("30E/360", "30E/365"))
		self.assertEqual(interest.year_basis(interest.ACTUAL_ACTUAL, 2026), 365)
		self.assertEqual(interest.year_basis(interest.THIRTY_360, 2028), 360)
