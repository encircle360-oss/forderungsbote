"""The start of default by the built-in rules and by the German rule of § 286 Abs. 3 BGB, with default by a reminder
beginning only the day after its payment period, and the flat sum claimed once, never from a consumer and only in
default."""

from datetime import date
from decimal import Decimal
from unittest import TestCase

from forderungsbote import claim
from forderungsbote.claim import Reminder, flat_sum
from forderungsbote.presets import germany

D = Decimal


def start(rule=germany.REMINDER_OR_30_DAYS, *, due, issued, consumer=False, notice=False, reminders=()):
	return claim.default_start(rule, due, issued, consumer, notice, reminders)


class ReminderOrThirtyDaysTest(TestCase):
	"""§ 286 Abs. 1 and Abs. 3 BGB, read cautiously: default by a reminder begins the day after its payment period."""

	def test_a_reminder_after_the_due_date_puts_the_debtor_in_default_after_its_payment_period(self):
		"""Reminded on 10.11. with fourteen days to pay until 24.11.: default from 25.11."""
		self.assertEqual(
			start(
				due=date(2026, 11, 3),
				issued=date(2026, 10, 20),
				consumer=True,
				reminders=(Reminder(date(2026, 11, 10), date(2026, 11, 24)),),
			),
			date(2026, 11, 25),
		)

	def test_a_reminder_on_or_before_the_due_date_counts_for_nothing(self):
		self.assertIsNone(
			start(
				due=date(2026, 11, 3),
				issued=date(2026, 10, 20),
				consumer=True,
				reminders=(Reminder(date(2026, 11, 3), date(2026, 11, 17)),),
			)
		)

	def test_a_business_is_in_default_thirty_days_after_due_date_and_receipt(self):
		"""Due on 18.05., the 30th day is 17.06., default from 18.06."""
		self.assertEqual(start(due=date(2026, 5, 18), issued=date(2026, 5, 4)), date(2026, 6, 18))

	def test_the_thirty_days_run_from_the_later_of_due_date_and_invoice(self):
		self.assertEqual(start(due=date(2026, 5, 1), issued=date(2026, 5, 18)), date(2026, 6, 18))

	def test_a_period_ending_on_a_weekend_ends_on_the_next_working_day(self):
		"""§ 193 BGB: the 30th day after 6.11.2026 is Sunday 6.12., so default begins on Tuesday 8.12."""
		self.assertEqual(start(due=date(2026, 11, 6), issued=date(2026, 11, 1)), date(2026, 12, 8))

	def test_a_consumer_falls_into_default_by_the_thirty_days_only_where_the_invoice_said_so(self):
		kwargs = {"due": date(2026, 5, 18), "issued": date(2026, 5, 4), "consumer": True}
		self.assertIsNone(start(notice=False, **kwargs))
		self.assertEqual(start(notice=True, **kwargs), date(2026, 6, 18))

	def test_the_earlier_of_reminder_and_thirty_days_counts(self):
		reminders = (
			Reminder(date(2026, 7, 1), date(2026, 7, 15)),
			Reminder(date(2026, 5, 25), date(2026, 6, 1)),
		)
		self.assertEqual(
			start(due=date(2026, 5, 18), issued=date(2026, 5, 4), reminders=reminders), date(2026, 6, 2)
		)


class BuiltInRulesTest(TestCase):
	def test_the_first_reminder_rule_knows_no_thirty_days(self):
		self.assertIsNone(start(claim.FIRST_REMINDER, due=date(2026, 5, 18), issued=date(2026, 5, 4)))
		self.assertEqual(
			start(
				claim.FIRST_REMINDER,
				due=date(2026, 5, 18),
				issued=date(2026, 5, 4),
				reminders=(Reminder(date(2026, 8, 1), date(2026, 8, 15)),),
			),
			date(2026, 8, 16),
		)

	def test_the_due_date_rule_starts_the_day_after_the_due_date_for_everyone(self):
		self.assertEqual(
			start(claim.DUE_DATE, due=date(2026, 5, 18), issued=date(2026, 5, 4), consumer=True),
			date(2026, 5, 19),
		)

	def test_a_rule_is_found_by_its_name(self):
		rules = (*claim.BUILT_IN, germany.REMINDER_OR_30_DAYS)
		self.assertIs(claim.rule_named(rules, "Due Date"), claim.DUE_DATE)
		self.assertRaises(ValueError, claim.rule_named, rules, "Whenever")

	def test_in_default_from_its_first_day(self):
		self.assertTrue(claim.in_default(date(2026, 5, 19), date(2026, 5, 19)))
		self.assertFalse(claim.in_default(date(2026, 5, 19), date(2026, 5, 18)))
		self.assertFalse(claim.in_default(None, date(2026, 5, 18)))


def charge(fee, claimed=0, paid=0, other=0, *, consumer=False, defaulted=True):
	return flat_sum(D(fee), D(claimed), D(paid), D(other), consumer=consumer, defaulted=defaulted)


class FlatSumTest(TestCase):
	def test_the_first_dunning_with_a_fee_claims_the_fee_of_its_level(self):
		self.assertEqual(charge(40), D(40))
		self.assertEqual(charge(-5), D(0))

	def test_a_later_dunning_of_the_same_rows_repeats_the_unpaid_flat_sum_and_never_adds_a_second(self):
		self.assertEqual(charge(40, 40), D(40))

	def test_a_paid_flat_sum_is_not_claimed_again_and_a_part_paid_one_only_in_its_rest(self):
		self.assertEqual(charge(40, 40, "45.10"), D(0))
		self.assertEqual(charge(40, 40, 15), D(25))
		self.assertEqual(charge(40, 40, -3), D(40))

	def test_a_later_dunning_claims_at_most_the_fee_of_its_own_level(self):
		self.assertEqual(charge(0, 40), D(0))
		self.assertEqual(charge(30, 40), D(30))

	def test_other_rows_of_an_invoice_with_a_flat_sum_claim_none(self):
		self.assertEqual(charge(40, 0, 0, 40), D(0))

	def test_never_from_a_consumer_and_never_before_default(self):
		self.assertEqual(charge(40, consumer=True), D(0))
		self.assertEqual(charge(40, defaulted=False), D(0))
