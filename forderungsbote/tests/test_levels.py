"""Dunning by level without a bench: the kind of a customer, the next level of a claim, when it is due, how the claims
of an invoice go into one Dunning and what holds a case back, the waiting days a set of levels must keep, the balance of
a claim over time, the rounding of the periods, the first day of interest of a row and the payment deadline."""

from datetime import date
from decimal import Decimal
from unittest import TestCase

from forderungsbote import levels
from forderungsbote.levels import Claim, Level

D = Decimal
DAY = date(2027, 3, 1)
REMINDER = Level("Zahlungserinnerung - MHG", 1, levels.ALL, 5, 14)
FIRST = Level("1. Mahnung - MHG", 2, levels.BUSINESS, 15, 14)
FIRST_CONSUMER = Level("1. Mahnung Verbraucher - MHG", 2, levels.CONSUMER, 15, 14)
SECOND = Level("2. Mahnung - MHG", 3, levels.ALL, 15, 14)
LEVELS = (REMINDER, FIRST, FIRST_CONSUMER, SECOND)


def claim(row="ROW-1", due=date(2027, 2, 20), outstanding="100", **values) -> Claim:
	return Claim(row, due, D(outstanding), **values)


class KindTest(TestCase):
	def test_a_customer_marked_as_consumer_is_a_consumer_and_every_other_a_business(self):
		self.assertEqual(levels.kind_of(True), levels.CONSUMER)
		self.assertEqual(levels.kind_of(False), levels.BUSINESS)


class NextLevelTest(TestCase):
	def test_the_lowest_level_above_the_one_reached_that_fits_the_customer(self):
		self.assertEqual(levels.next_level(LEVELS, levels.BUSINESS, 0), REMINDER)
		self.assertEqual(levels.next_level(LEVELS, levels.BUSINESS, 1), FIRST)
		self.assertEqual(levels.next_level(LEVELS, levels.CONSUMER, 1), FIRST_CONSUMER)
		self.assertEqual(levels.next_level(LEVELS, levels.CONSUMER, 2), SECOND)
		self.assertIsNone(levels.next_level(LEVELS, levels.BUSINESS, 3))

	def test_a_level_for_the_kind_comes_before_one_for_all_at_the_same_number(self):
		for_all = Level("Mahnung - MHG", 2, levels.ALL, 15)
		self.assertEqual(levels.next_level((for_all, FIRST), levels.BUSINESS, 1), FIRST)
		self.assertEqual(levels.next_level((for_all, FIRST), levels.CONSUMER, 1), for_all)


class DueTest(TestCase):
	def test_the_first_level_is_due_its_waiting_days_after_the_due_date(self):
		self.assertEqual(levels.due_since(REMINDER, claim(due=date(2027, 2, 20))), date(2027, 2, 25))

	def test_a_later_level_is_due_the_day_after_the_deadline_of_the_latest_dunning(self):
		reminded = claim(reached=1, last_reminder="DUNN-1", last_reminder_date=date(2027, 2, 25))
		self.assertEqual(levels.due_since(FIRST, reminded), date(2027, 3, 12))
		self.assertEqual(levels.payment_deadline(date(2027, 2, 25), REMINDER.payment_days), date(2027, 3, 11))


class CasesTest(TestCase):
	def test_a_claim_is_due_once_its_waiting_days_have_passed(self):
		self.assertEqual(levels.cases([claim(due=date(2027, 2, 25))], LEVELS, levels.BUSINESS, DAY), [])
		(case,) = levels.cases([claim(due=date(2027, 2, 24))], LEVELS, levels.BUSINESS, DAY)
		self.assertEqual(
			(case.level, case.rows, case.due_since, case.reached, case.state),
			(REMINDER, ("ROW-1",), date(2027, 3, 1), 0, levels.DUE),
		)

	def test_paid_claims_claims_not_yet_due_and_claims_past_the_last_level_are_no_case(self):
		self.assertEqual(levels.cases([claim(outstanding="0")], LEVELS, levels.BUSINESS, DAY), [])
		self.assertEqual(levels.cases([claim(due=DAY)], LEVELS, levels.BUSINESS, DAY), [])
		done = claim(reached=3, last_reminder="DUNN-3", last_reminder_date=date(2027, 1, 1))
		self.assertEqual(levels.cases([done], LEVELS, levels.BUSINESS, DAY), [])

	def test_a_case_below_the_minimum_is_left_out(self):
		self.assertEqual(
			levels.cases([claim(outstanding="0.99")], LEVELS, levels.BUSINESS, DAY, minimum=D(1)), []
		)
		self.assertEqual(
			len(levels.cases([claim(outstanding="1")], LEVELS, levels.BUSINESS, DAY, minimum=D(1))), 1
		)

	def test_a_written_off_invoice_and_a_dunning_resolved_by_hand_hold_the_case_back(self):
		(written,) = levels.cases([claim()], LEVELS, levels.BUSINESS, DAY, written_off=True)
		self.assertEqual(written.state, levels.WRITTEN_OFF)
		resolved = claim(
			reached=1, last_reminder="DUNN-1", last_reminder_date=date(2027, 1, 1), last_status="Resolved"
		)
		(held,) = levels.cases([resolved], LEVELS, levels.BUSINESS, DAY)
		self.assertEqual((held.state, held.level), (levels.RESOLVED_BY_HAND, FIRST))

	def test_rows_due_for_the_same_level_after_the_same_dunning_go_into_one_case(self):
		reminded = {"reached": 1, "last_reminder": "DUNN-1", "last_reminder_date": date(2027, 2, 1)}
		found = levels.cases(
			[
				claim("ROW-2", date(2027, 1, 20), "50", mode="Muster-Lastschrift", **reminded),
				claim("ROW-1", date(2027, 1, 10), "100", **reminded),
				claim("ROW-3", date(2027, 2, 10), "30"),
			],
			LEVELS,
			levels.BUSINESS,
			DAY,
		)
		self.assertEqual(
			[(case.level, case.rows, case.outstanding, case.due_date, case.modes) for case in found],
			[
				(FIRST, ("ROW-1", "ROW-2"), D(150), date(2027, 1, 10), ("Muster-Lastschrift",)),
				(REMINDER, ("ROW-3",), D(30), date(2027, 2, 10), ()),
			],
		)
		self.assertEqual((found[0].last_reminder, found[0].last_reminder_date), ("DUNN-1", date(2027, 2, 1)))


class WaitTest(TestCase):
	def test_a_level_waits_at_least_one_day_longer_than_the_level_before_gives_to_pay(self):
		self.assertEqual(levels.short_waits(LEVELS), [])
		short = Level("1. Mahnung - MHG", 2, levels.BUSINESS, 14, 14)
		self.assertEqual(levels.short_waits((REMINDER, short)), [(short, REMINDER)])

	def test_levels_for_different_customers_do_not_bind_each_other(self):
		consumer_reminder = Level("Erinnerung Verbraucher", 1, levels.CONSUMER, 5, 30)
		self.assertEqual(levels.short_waits((consumer_reminder, FIRST)), [])


class BalanceTest(TestCase):
	def test_payments_lower_the_oldest_row_first_from_their_day(self):
		found = levels.balances(
			[("ROW-1", D(100)), ("ROW-2", D(100))], [(date(2027, 2, 10), D(150)), (date(2027, 1, 5), D(20))]
		)
		self.assertEqual(
			found["ROW-1"], [(None, D(100)), (date(2027, 1, 5), D(80)), (date(2027, 2, 10), D(0))]
		)
		self.assertEqual(found["ROW-2"], [(None, D(100)), (date(2027, 2, 10), D(30))])

	def test_a_paid_row_takes_nothing_of_a_later_payment(self):
		found = levels.balances(
			[("ROW-1", D(100)), ("ROW-2", D(100))], [(date(2027, 1, 5), D(100)), (date(2027, 2, 5), D(50))]
		)
		self.assertEqual(found["ROW-1"], [(None, D(100)), (date(2027, 1, 5), D(0))])
		self.assertEqual(found["ROW-2"], [(None, D(100)), (date(2027, 2, 5), D(50))])

	def test_a_credit_note_lowers_the_rows_from_the_start_and_a_debit_note_raises_the_last_row_from_its_day(
		self,
	):
		found = levels.balances(
			[("ROW-1", D(100)), ("ROW-2", D(100))],
			[(date(2027, 3, 1), D(-30)), (None, D(120)), (date(2027, 2, 1), D(50))],
		)
		self.assertEqual(found["ROW-1"], [(None, D(0))])
		self.assertEqual(
			found["ROW-2"], [(None, D(80)), (date(2027, 2, 1), D(30)), (date(2027, 3, 1), D(60))]
		)
		self.assertEqual(levels.balances([], [(date(2027, 3, 1), D(-30))]), {})

	def test_the_days_of_default_are_split_where_the_balance_changes(self):
		timeline = [(None, D(100)), (date(2027, 2, 10), D(30))]
		self.assertEqual(
			levels.balance_segments(timeline, date(2027, 2, 1), date(2027, 2, 20)),
			[(date(2027, 2, 1), date(2027, 2, 9), D(100)), (date(2027, 2, 10), date(2027, 2, 20), D(30))],
		)
		self.assertEqual(
			levels.balance_segments(
				[(None, D(100)), (date(2027, 1, 5), D(0))], date(2027, 2, 1), date(2027, 2, 20)
			),
			[],
		)


class RoundingTest(TestCase):
	def test_the_rounded_periods_add_up_to_the_rounded_total(self):
		amounts = [D("0.005"), D("0.005"), D("0.005")]
		found = levels.rounded(amounts)
		self.assertEqual(sum(found), D("0.02"))
		self.assertEqual(found, [D("0.01"), D("0.01"), D("0.00")])
		self.assertEqual(levels.rounded([]), [])


class InterestDayTest(TestCase):
	def test_interest_starts_with_default_but_never_before_the_day_after_the_last_day_without_interest(self):
		self.assertEqual(levels.first_interest_day(date(2027, 2, 1), date(2027, 1, 20)), date(2027, 2, 1))
		self.assertEqual(levels.first_interest_day(date(2027, 2, 1), date(2027, 2, 10)), date(2027, 2, 11))
		self.assertIsNone(levels.first_interest_day(None, date(2027, 2, 10)))

	def test_the_payment_deadline_counts_from_the_date_of_the_dunning(self):
		self.assertEqual(levels.payment_deadline(date(2027, 3, 1), 14), date(2027, 3, 15))
		self.assertIsNone(levels.payment_deadline(date(2027, 3, 1), 0))
