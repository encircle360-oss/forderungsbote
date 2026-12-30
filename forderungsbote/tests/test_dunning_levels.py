"""Dunning by level on a site: the checks of a level, the consumer of a customer, which claims are due for which level
and what holds them back, the charges of a Dunning (interest by balance and rate, the flat sum as damages, the waiver,
the carry-forward of unpaid charges), the refusals of make_dunning with their codes, the preview, the German presets
and the report Due Reminders. Dates are counted from today, apart from the case of the 30 days, which has fixed ones."""

import json
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, getdate

from forderungsbote import api, checks, claim, dunning_levels, install, levels
from forderungsbote.dunning_levels import DunningRefused
from forderungsbote.findings import (
	DEFAULT_WITHOUT_LEVEL,
	INDIVIDUAL_AS_BUSINESS,
	INTERNAL_NAME_PRINTED,
	NO_DISPATCH_RULE,
	NOT_CARRIED_OVER,
	SAME_WORDS,
	SEPA_NOT_COLLECTED,
	UNKNOWN_DISPATCH_RULE,
)
from forderungsbote.patches import mark_individual_customers_as_consumers
from forderungsbote.presets import germany
from forderungsbote.tests import data

D = Decimal
SERIES = "Muster-Referenzzins"
RATE = D(2)
THIRTY = germany.REMINDER_OR_30_DAYS.name


def setUpModule():
	data.make()


FIRST_VALUE = date(2000, 1, 1)


def series(values=((FIRST_VALUE, "2.00"),), valid_until=400, consumer_limit=9) -> str:
	"""The series of the tests: its values from a date or counted from today, the first from a fixed date."""
	if frappe.db.exists("Reference Interest Rate", SERIES):
		frappe.delete_doc("Reference Interest Rate", SERIES, force=True)
	frappe.get_doc(
		{
			"doctype": "Reference Interest Rate",
			"title": SERIES,
			"valid_until": data.days(valid_until),
			"consumer_spread_limit": consumer_limit,
			"values": [
				{"valid_from": day if isinstance(day, date) else data.days(day), "rate": float(rate)}
				for day, rate in values
			],
		}
	).insert()
	return SERIES


def level(
	title: str,
	number: int,
	*,
	kind=levels.ALL,
	wait=5,
	pay=14,
	fee=0,
	spread=None,
	start=claim.DUE_DATE.name,
	basis=levels.PER_INVOICE,
	company=data.COMPANY,
	**values,
) -> str:
	own = company == data.COMPANY
	return (
		frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": title,
				"company": company,
				"dunning_fee": fee,
				"rate_of_interest": 0,
				"income_account": data.account("Zinserträge") if own else None,
				"cost_center": frappe.db.get_value("Company", company, "cost_center"),
				"dunning_level": number,
				"customer_kind": kind,
				"wait_days": wait,
				"payment_days": pay,
				"reference_interest_rate": (
					values.pop("rate_series", None)
					or (frappe.db.exists("Reference Interest Rate", SERIES) and SERIES)
					or series()
				)
				if spread is not None
				else None,
				"interest_spread": spread or 0,
				"interest_start": start,
				"flat_sum_basis": basis,
				**values,
			}
		)
		.insert()
		.name
	)


def by_hand(invoice: str, dunning_type: str, posting: int | date = 0, rows=None, submit=False):
	"""A Dunning made as a person makes one, with ERPNext's create_dunning and the type, dated `posting`."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

	dunning = create_dunning(invoice, args={"filtered_children": rows} if rows else None)
	dunning.posting_date = posting if isinstance(posting, date) else data.days(posting)
	dunning_levels._use_type(dunning, dunning_type)
	dunning.insert()
	if submit:
		dunning.submit()
	return dunning


def overdue(amount=1000, due=-40, **values):
	return data.invoice(amount, due=due, submit=True, **values)


def move_back(dunning: str, count: int) -> None:
	"""Stands for `count` days passing since a Dunning was made, its deadline with it."""
	doc = frappe.get_doc("Dunning", dunning)
	shift = (data.days(-count) - doc.posting_date).days
	frappe.db.set_value(
		"Dunning",
		dunning,
		{
			"posting_date": data.days(-count),
			"payment_deadline": doc.payment_deadline + timedelta(days=shift)
			if doc.payment_deadline
			else None,
		},
		update_modified=False,
	)


def credit(invoice: str, amount: float, day: int, debit_note: bool = False):
	"""A credit note (or a debit note) of `amount` against the invoice, dated `day`, that changes what the invoice owes."""
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	if debit_note:
		doc = frappe.copy_doc(frappe.get_doc("Sales Invoice", invoice))
		doc.update(
			{
				"is_debit_note": 1,
				"return_against": invoice,
				"payment_schedule": [],
				"payment_terms_template": None,
			}
		)
		doc.items[0].rate = amount
	else:
		doc = make_sales_return(invoice)
		doc.items[0].qty = -1
		doc.items[0].rate = amount
	doc.update({"posting_date": data.days(day), "set_posting_time": 1, "due_date": data.days(day)})
	if doc.meta.has_field("update_outstanding_for_self"):
		doc.update_outstanding_for_self = 0
	doc.insert()
	doc = frappe.get_doc(doc.doctype, doc.name)
	doc.submit()
	return doc


def pay(invoice: str, amount: float, day: int = 0, dunning=None, charges: float = 0):
	"""A payment of the customer on the invoice, and of the charges of a Dunning, as ERPNext books them."""
	doc = frappe.get_doc("Sales Invoice", invoice)
	entry = frappe.get_doc(
		{
			"doctype": "Payment Entry",
			"payment_type": "Receive",
			"company": doc.company,
			"posting_date": data.days(day),
			"party_type": "Customer",
			"party": doc.customer,
			"paid_from": doc.debit_to,
			"paid_to": data.account("Geschäftskonto"),
			"paid_amount": amount + charges,
			"received_amount": amount + charges,
			"reference_no": "MUSTER-ZAHLUNG",
			"reference_date": data.days(day),
			"references": [
				{"reference_doctype": "Sales Invoice", "reference_name": invoice, "allocated_amount": amount}
			]
			if amount
			else [],
			"deductions": [
				{
					"account": data.account("Zinserträge"),
					"cost_center": doc.cost_center
					or frappe.db.get_value("Company", doc.company, "cost_center"),
					"amount": -charges,
					"dunning": dunning,
				}
			]
			if charges
			else [],
		}
	)
	entry.insert()
	entry.submit()
	return entry


class LevelTest(data.SiteTestCase):
	def test_a_dunning_type_with_a_number_is_a_level(self):
		name = level("Muster-Stufe", 2, kind=levels.BUSINESS, spread=9, fee=40, wait=15)
		found = api.dunning_level(name)
		self.assertEqual(
			{
				key: found[key]
				for key in (
					"company",
					"dunning_level",
					"customer_kind",
					"wait_days",
					"payment_days",
					"reference_interest_rate",
					"flat_sum_basis",
				)
			},
			{
				"company": data.COMPANY,
				"dunning_level": 2,
				"customer_kind": levels.BUSINESS,
				"wait_days": 15,
				"payment_days": 14,
				"reference_interest_rate": SERIES,
				"flat_sum_basis": levels.PER_INVOICE,
			},
		)

	def test_a_plain_dunning_stays_as_erpnext_makes_it_and_counts_as_no_level(self):
		plain = (
			frappe.get_doc(
				{
					"doctype": "Dunning Type",
					"dunning_type": "Muster-ohne-Stufe",
					"company": data.COMPANY,
					"dunning_fee": 5,
					"rate_of_interest": 10,
					"income_account": data.account("Zinserträge"),
				}
			)
			.insert()
			.name
		)
		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue()
		dunning = by_hand(invoice.name, plain, submit=True)
		self.assertEqual(flt(dunning.overdue_payments[0].interest, 2), flt(1000 * 0.10 / 365 * 40, 2))
		self.assertEqual(
			(flt(dunning.dunning_fee), dunning.interest_periods, dunning.payment_deadline), (5, [], None)
		)
		(case,) = [case for case in api.due_reminders(data.COMPANY) if case["sales_invoice"] == invoice.name]
		self.assertEqual((case["dunning_type"], case["level_reached"]), (reminder, 0))


class TypeCheckTest(data.SiteTestCase):
	def test_a_level_waits_at_least_one_day_longer_than_the_level_before_gives_to_pay(self):
		level("Muster-Erinnerung", 1, pay=14)
		self.assertRaises(frappe.ValidationError, level, "Muster-Mahnung", 2, wait=14)
		level("Muster-Mahnung", 2, wait=15)

	def test_a_level_for_consumers_carries_no_more_than_the_consumer_spread_of_the_base_rate(self):
		for kind in (levels.ALL, levels.CONSUMER):
			with self.subTest(kind=kind):
				self.assertRaises(
					frappe.ValidationError,
					level,
					f"Muster-{kind}",
					1,
					kind=kind,
					spread=9,
					rate_series=api.GERMAN_BASE_RATE,
				)
		level("Muster-Geschäft", 1, kind=levels.BUSINESS, spread=9, rate_series=api.GERMAN_BASE_RATE)
		self.assertEqual(
			frappe.db.get_value("Reference Interest Rate", api.GERMAN_BASE_RATE, "consumer_spread_limit"), 5
		)

	def test_a_series_a_level_for_all_uses_needs_the_highest_consumer_spread_and_a_consumer_never_pays_more(
		self,
	):
		series(consumer_limit=0)
		self.assertRaises(frappe.ValidationError, level, "Muster-Alle", 2, spread=5, wait=15)
		frappe.db.set_value("Reference Interest Rate", SERIES, "consumer_spread_limit", 5)
		name = level("Muster-Alle", 2, spread=5, wait=15)
		doc = frappe.get_doc("Reference Interest Rate", SERIES)
		doc.consumer_spread_limit = 0
		self.assertRaises(frappe.ValidationError, doc.save)
		frappe.db.set_value("Reference Interest Rate", SERIES, "consumer_spread_limit", 3)
		consumer = by_hand(overdue(customer=data.CONSUMER).name, name)
		business = by_hand(overdue().name, name)
		self.assertEqual({flt(row.spread) for row in consumer.interest_periods}, {3})
		self.assertEqual({flt(row.spread) for row in business.interest_periods}, {5})

	def test_an_action_names_a_declared_channel_or_none(self):
		self.assertRaises(
			frappe.ValidationError,
			level,
			"Muster-Kanal",
			1,
			dunning_actions=[{"action": levels.SEND_BY_POST, "channel": "Muster-Post"}],
		)
		real = frappe.get_hooks

		def hooks(name=None, *args, **kwargs):
			return ["Muster-Post"] if name == dunning_levels.CHANNEL_HOOK else real(name, *args, **kwargs)

		with mock.patch.object(frappe, "get_hooks", side_effect=hooks):
			level(
				"Muster-Kanal", 1, dunning_actions=[{"action": levels.SEND_BY_POST, "channel": "Muster-Post"}]
			)


RULES_SEEN: list = []
MAIL = {"action": levels.SEND_BY_EMAIL, "execution": levels.AUTOMATIC}


def muster_rules(dunning_type: str | None = None) -> list[str]:
	"""A provider of dispatch rules as the dispatch app registers one."""
	RULES_SEEN.append(dunning_type)
	return ["Muster-Mahnbrief", "Muster-Mahnmail"]


def with_rules():
	real = frappe.get_hooks

	def hooks(name=None, *args, **kwargs):
		if name == dunning_levels.RULE_HOOK:
			return [f"{__name__}.muster_rules"]
		return real(name, *args, **kwargs)

	return mock.patch.object(frappe, "get_hooks", side_effect=hooks)


class DispatchRuleTest(data.SiteTestCase):
	def findings(self, dunning_type):
		return [
			(finding.code, finding.values)
			for finding in checks.findings()
			if finding.code in (NO_DISPATCH_RULE, UNKNOWN_DISPATCH_RULE) and finding.values[0] == dunning_type
		]

	def test_without_a_provider_a_rule_is_kept_unchecked_and_the_setup_check_reports_both_gaps(self):
		name = level(
			"Muster-Erinnerung",
			1,
			dunning_actions=[MAIL, {"action": levels.SEND_BY_POST, "dispatch_rule": "Muster-Mahnbrief"}],
		)
		self.assertEqual(dunning_levels.dispatch_rules(name), [])
		self.assertEqual(
			self.findings(name),
			[
				(NO_DISPATCH_RULE, (name, 1, levels.SEND_BY_EMAIL)),
				(UNKNOWN_DISPATCH_RULE, (name, 2, "Muster-Mahnbrief")),
			],
		)

	def test_with_a_provider_a_rule_must_be_one_it_names_and_is_offered_for_the_level(self):
		RULES_SEEN.clear()
		with with_rules():
			self.assertRaises(
				frappe.ValidationError,
				level,
				"Muster-Erinnerung",
				1,
				dunning_actions=[MAIL | {"dispatch_rule": "Muster-Unbekannt"}],
			)
			name = level(
				"Muster-Erinnerung", 1, dunning_actions=[MAIL | {"dispatch_rule": "Muster-Mahnmail"}]
			)
			self.assertEqual(dunning_levels.dispatch_rules(name), ["Muster-Mahnbrief", "Muster-Mahnmail"])
			self.assertEqual(self.findings(name), [])
		self.assertIn(name, RULES_SEEN)

	def test_the_actions_with_their_rule_before_and_after_a_dunning_exists(self):
		name = level("Muster-Erinnerung", 1, dunning_actions=[MAIL | {"dispatch_rule": "Muster-Mahnmail"}])
		default_format = frappe.get_meta("Dunning").default_print_format or "Standard"
		expected = [
			{
				"action": levels.SEND_BY_EMAIL,
				"channel": None,
				"dispatch_rule": "Muster-Mahnmail",
				"print_format": default_format,
				"execution": levels.AUTOMATIC,
			}
		]
		self.assertEqual(api.dunning_level(name)["actions"], expected)
		invoice = overdue()
		self.assertEqual(api.preview_dunning(invoice.name, [], name)["actions"], expected)
		self.assertEqual(api.dunning_actions(api.make_dunning(invoice.name, [], name)), expected)

	def test_the_german_levels_take_the_rule_chosen_for_each_level_and_none_otherwise(self):
		titles = [level.title for level in germany.LEVELS]
		self.assertEqual(dunning_levels.german_level_titles(), titles)
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		self.assertEqual(
			{
				row.dispatch_rule
				for name in names
				for row in frappe.get_doc("Dunning Type", name).dunning_actions
			},
			{None},
		)
		for name in names:
			frappe.delete_doc("Dunning Type", name, force=True)
		reminder = next(level.title for level in germany.LEVELS if level.number == 1)
		with with_rules():
			names = dunning_levels.load_german_presets(
				data.COMPANY, data.account("Zinserträge"), json.dumps({reminder: "Muster-Mahnmail"})
			)
		first = frappe.get_doc(
			"Dunning Type", {"name": ("in", names), "dunning_level": 1, "company": data.COMPANY}
		)
		self.assertEqual(
			{row.dispatch_rule for row in first.dunning_actions if row.action != levels.HAND_OVER},
			{"Muster-Mahnmail"},
		)
		self.assertEqual(
			{
				row.dispatch_rule
				for name in names
				if name != first.name
				for row in frappe.get_doc("Dunning Type", name).dunning_actions
			},
			{None},
		)


def queries(call):
	"""The number of database queries a call makes, and what it returns."""
	real = frappe.db.sql
	count = [0]

	def counting(*args, **kwargs):
		count[0] += 1
		return real(*args, **kwargs)

	with mock.patch.object(frappe.db, "sql", side_effect=counting):
		result = call()
	return count[0], result


class TypesTest(data.SiteTestCase):
	"""Money and rates cross the interface as Decimal, as the interfaces page promises, never as float."""

	def assert_no_float(self, value, where):
		if isinstance(value, dict):
			for key, item in value.items():
				self.assert_no_float(item, f"{where}.{key}")
		elif isinstance(value, list | tuple):
			for index, item in enumerate(value):
				self.assert_no_float(item, f"{where}[{index}]")
		else:
			self.assertNotIsInstance(value, float, where)

	def test_every_function_returns_money_and_rates_as_decimal(self):
		series()
		name = level("Muster-Erinnerung", 1, spread=9, fee=5, kind=levels.BUSINESS)
		invoice = overdue(due=-60)
		preview = api.preview_dunning(invoice.name, [], name)
		results = {
			"preview_dunning": preview,
			"due_reminders": api.due_reminders(data.COMPANY, include_held=True),
			"due_reminders of one invoice": api.due_reminders(data.COMPANY, sales_invoice=invoice.name),
			"dunning_level": api.dunning_level(name),
			"default_interest": api.default_interest(D(1000), data.days(-30), data.days(0), SERIES, D(9)),
			"reference_rates": api.reference_rates(SERIES),
			"reference_rate_on": api.reference_rate_on(SERIES, data.days(0)),
		}
		for key, value in results.items():
			self.assert_no_float(value, key)
		self.assertTrue(preview["periods"])
		for period in preview["periods"]:
			for key in ("outstanding", "reference_rate", "spread", "rate", "amount"):
				self.assertIsInstance(period[key], D, key)
		for key in ("flat_sum", "total_interest", "dunning_amount", "grand_total"):
			self.assertIsInstance(preview[key], D, key)


class SeriesTitleTest(data.SiteTestCase):
	def test_the_base_rate_prints_its_title_in_the_language_of_the_dunning(self):
		self.assertEqual(api.reference_rate_title(api.GERMAN_BASE_RATE, "de"), germany.BASE_RATE_TITLES["de"])
		self.assertEqual(api.reference_rate_title(api.GERMAN_BASE_RATE, "en"), germany.BASE_RATE_TITLES["en"])
		self.assertEqual(api.reference_rate_title(api.GERMAN_BASE_RATE, "fr"), germany.BASE_RATE_TITLES["de"])

	def test_the_interest_periods_carry_the_title_of_the_series_in_the_language_of_the_dunning(self):
		"""On a series of the test, which knows its rate for every day the test needs, whatever today is."""
		doc = frappe.get_doc("Reference Interest Rate", series())
		doc.extend(
			"printed_titles",
			[{"language": "de", "title": "Muster-Zins"}, {"language": "en", "title": "sample rate"}],
		)
		doc.save()
		name = level("Muster-Mahnung", 1, spread=9, kind=levels.BUSINESS)
		preview = api.preview_dunning(overdue(due=-60, language="en").name, [], name)
		self.assertEqual({row["series_title"] for row in preview["periods"]}, {"sample rate"})
		german = by_hand(overdue(due=-60, language="de").name, name)
		self.assertEqual({row.series_title for row in german.interest_periods}, {"Muster-Zins"})

	def test_a_series_without_titles_prints_its_name(self):
		series()
		self.assertEqual(api.reference_rate_title(SERIES, "en"), SERIES)


class BatchTest(data.SiteTestCase):
	def test_a_deadlock_ends_the_batch_and_says_what_was_lost_and_must_be_run_again(self):
		reminder = level("Muster-Erinnerung", 1)
		cases = [
			{"sales_invoice": overdue().name, "payment_schedules": [], "dunning_type": reminder},
			{"sales_invoice": overdue().name, "payment_schedules": [], "dunning_type": reminder},
			{"sales_invoice": overdue().name, "payment_schedules": [], "dunning_type": reminder},
		]
		deadlock = frappe.QueryDeadlockError(Exception(1213, "Deadlock found when trying to get lock"))
		with mock.patch.object(dunning_levels, "make_dunning", side_effect=["MUSTER-1", deadlock]) as made:
			result = dunning_levels.create_due_dunnings(data.COMPANY, cases)
		self.assertEqual(made.call_count, 2)
		self.assertEqual((result["created"], result["lost"]), ([], ["MUSTER-1"]))
		self.assertEqual(
			[row[0] for row in result["not_run"]], [cases[1]["sales_invoice"], cases[2]["sales_invoice"]]
		)
		self.assertIn("again", result["message"])

	def test_a_refused_case_lets_the_batch_go_on_and_a_concurrent_dunning_ends_it(self):
		reminder = level("Muster-Erinnerung", 1)
		first, second = overdue(), overdue()
		real = dunning_levels.make_dunning
		cases = [
			{"sales_invoice": name, "payment_schedules": [], "dunning_type": reminder}
			for name in (first.name, second.name)
		]
		for code, created, failed in (
			(levels.ROWS_CODE, 1, [levels.ROWS_CODE]),
			(levels.CONCURRENT_CODE, 0, []),
		):
			refused = dunning_levels.DunningRefused(code)
			refused.code = code

			def make(sales_invoice, *args, refused=refused, **kwargs):
				if sales_invoice == first.name:
					raise refused
				return real(sales_invoice, *args, **kwargs)

			with self.subTest(code=code), mock.patch.object(dunning_levels, "make_dunning", side_effect=make):
				result = dunning_levels.create_due_dunnings(data.COMPANY, cases)
				self.assertEqual(len(result["created"]), created)
				self.assertEqual([row[1] for row in result["failed"]], failed)
				if code == levels.CONCURRENT_CODE:
					self.assertEqual([row[0] for row in result["not_run"]], [first.name, second.name])


class IndexTest(data.SiteTestCase):
	def test_the_overdue_payments_are_indexed_by_invoice_so_that_the_locking_read_covers_one_invoice(self):
		self.assertTrue(frappe.db.has_index("tabOverdue Payment", dunning_levels.INVOICE_INDEX))


class ReportPageTest(data.SiteTestCase):
	def test_the_report_previews_one_page_of_cases_at_a_time(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		level("Muster-Erinnerung", 1)
		mine = {overdue().name for _index in range(3)}
		with mock.patch.object(report, "PAGE_SIZE", 2):
			pages = [report.execute({"company": data.COMPANY, "page": page})[1] for page in (1, 2, 3)]
		self.assertEqual([len(page) <= 2 for page in pages], [True, True, True])
		seen = [row["sales_invoice"] for page in pages for row in page]
		self.assertEqual(len(seen), len(set(seen)))
		self.assertTrue(mine <= set(seen))


class CollectedTest(data.SiteTestCase):
	def test_a_mode_the_creditor_collects_itself_is_declared_and_shown_and_a_sepa_mode_implies_it(self):
		card = data.ensure(
			"Mode of Payment",
			"Muster-Kartenzahlung",
			{"mode_of_payment": "Muster-Kartenzahlung", "type": "General", "collected_by_creditor": 1},
		)
		self.assertTrue(api.is_collected_by_creditor(card))
		self.assertTrue(api.is_collected_by_creditor(data.DEBIT))
		self.assertFalse(api.is_collected_by_creditor(data.TRANSFER))
		self.assertFalse(api.is_collected_by_creditor(None))
		self.assertEqual(frappe.db.get_value("Mode of Payment", data.DEBIT, "collected_by_creditor"), 1)
		self.assertIn(card, api.collected_by_creditor_modes())
		self.assertIn(data.DEBIT, api.collected_by_creditor_modes())
		level("Muster-Erinnerung", 1)
		by_card = overdue(modes=(card,))
		by_transfer = overdue()
		cases = {case["sales_invoice"]: case for case in api.due_reminders(data.COMPANY)}
		self.assertEqual(
			(
				cases[by_card.name]["collected_by_creditor"],
				cases[by_card.name]["collected_by_sepa_direct_debit"],
				cases[by_transfer.name]["collected_by_creditor"],
			),
			(True, False, False),
		)

	def test_a_sepa_mode_without_the_mark_is_marked_when_saved_and_listed_until_then(self):
		frappe.db.set_value("Mode of Payment", data.DEBIT, "collected_by_creditor", 0)
		found = [finding.values for finding in checks.findings() if finding.code == SEPA_NOT_COLLECTED]
		self.assertEqual(found, [(data.DEBIT,)])
		frappe.get_doc("Mode of Payment", data.DEBIT).save()
		self.assertEqual(frappe.db.get_value("Mode of Payment", data.DEBIT, "collected_by_creditor"), 1)


class CostTest(data.SiteTestCase):
	"""The full scan reads the candidates in a few queries, whatever their number, and the case of one invoice touches
	only that invoice."""

	INVOICES = 1000
	FULL_SCAN = 40
	ONE_CASE = 30

	def test_the_queries_of_the_full_scan_and_of_one_case_are_bounded(self):
		reminder = level("Muster-Erinnerung", 1)
		invoices = [overdue(due=-40, amount=100 + index) for index in range(self.INVOICES)]
		count, cases = queries(lambda: api.due_reminders(data.COMPANY))
		mine = {case["sales_invoice"] for case in cases if case["dunning_type"] == reminder}
		self.assertTrue({invoice.name for invoice in invoices} <= mine)
		self.assertLessEqual(count, self.FULL_SCAN, f"{count} queries for {self.INVOICES} overdue invoices")
		count, (case,) = queries(lambda: api.due_reminders(data.COMPANY, sales_invoice=invoices[0].name))
		self.assertEqual((case["sales_invoice"], case["outstanding"]), (invoices[0].name, D(100)))
		self.assertLessEqual(count, self.ONE_CASE, f"{count} queries for one invoice")
		count, _found = queries(lambda: dunning_levels._existing(invoices[0].name, [], reminder))
		self.assertEqual(count, 1)


class ConsumerTest(data.SiteTestCase):
	def test_a_new_individual_is_a_consumer_until_changed_and_a_company_is_not(self):
		private = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "Max Muster",
				"customer_type": "Individual",
				"customer_group": data.leaf("Customer Group"),
				"territory": data.leaf("Territory"),
			}
		).insert()
		self.assertEqual(private.consumer, 1)
		private.consumer = 0
		private.save()
		self.assertEqual(frappe.db.get_value("Customer", private.name, "consumer"), 0)
		self.assertEqual(frappe.db.get_value("Customer", data.CUSTOMER, "consumer"), 0)
		self.assertEqual(frappe.db.get_value("Customer", data.CONSUMER, "consumer"), 1)


class ConsumerMarkTest(data.SiteTestCase):
	def individual(self, name: str) -> str:
		"""A customer of type Individual from before the mark Consumer existed."""
		doc = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": name,
				"customer_type": "Individual",
				"customer_group": data.leaf("Customer Group"),
				"territory": data.leaf("Territory"),
			}
		).insert()
		frappe.db.set_value("Customer", doc.name, "consumer", 0, update_modified=False)
		return doc.name

	def test_individuals_become_consumers_once_unless_a_person_changed_the_mark_and_the_check_lists_them(
		self,
	):
		old = self.individual("Max Muster")
		chosen = self.individual("Moritz Muster")
		doc = frappe.get_doc("Customer", chosen)
		doc.consumer = 1
		doc.save()
		doc.consumer = 0
		doc.save()
		self.assertEqual(frappe.db.get_value("Customer", chosen, "consumer_set_by_hand"), 1)
		listed = [
			finding.values[0] for finding in checks.findings() if finding.code == INDIVIDUAL_AS_BUSINESS
		]
		self.assertIn(old, listed)
		self.assertNotIn(chosen, listed)
		marked = dunning_levels.mark_individuals_as_consumers()
		self.assertIn(old, marked)
		self.assertNotIn(chosen, marked)
		self.assertEqual(
			(
				frappe.db.get_value("Customer", old, "consumer"),
				frappe.db.get_value("Customer", chosen, "consumer"),
			),
			(1, 0),
		)
		self.assertEqual(dunning_levels.mark_individuals_as_consumers(), [])

	def test_the_patch_marks_them_on_a_site_that_had_the_app_before(self):
		old = self.individual("Max Muster")
		mark_individual_customers_as_consumers.execute()
		self.assertEqual(frappe.db.get_value("Customer", old, "consumer"), 1)


class DueTest(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		self.reminder = level("Muster-Erinnerung", 1, wait=5, pay=14)
		self.business = level("Muster-Mahnung", 2, kind=levels.BUSINESS, wait=15, spread=9, fee=40)
		self.consumer = level("Muster-Mahnung Verbraucher", 2, kind=levels.CONSUMER, wait=15, spread=5)

	def cases(self, invoice, **kwargs):
		return [
			case
			for case in api.due_reminders(data.COMPANY, **kwargs)
			if case["sales_invoice"] == invoice.name
		]

	def test_an_invoice_overdue_for_longer_than_the_waiting_days_is_due_for_the_first_level(self):
		invoice = overdue(due=-6, modes=(data.DEBIT,))
		(case,) = self.cases(invoice)
		self.assertEqual(
			{
				key: case[key]
				for key in (
					"dunning_type",
					"level_reached",
					"customer_kind",
					"due_since",
					"outstanding",
					"collected_by_sepa_direct_debit",
					"state",
				)
			},
			{
				"dunning_type": self.reminder,
				"level_reached": 0,
				"customer_kind": levels.BUSINESS,
				"due_since": data.days(-1),
				"outstanding": D(1000),
				"collected_by_sepa_direct_debit": True,
				"state": levels.DUE,
			},
		)
		self.assertEqual(self.cases(overdue(due=-4)), [])

	def test_the_next_level_is_due_the_day_after_the_deadline_and_fits_the_kind_of_customer(self):
		for customer, expected in ((data.CUSTOMER, "business"), (data.CONSUMER, "consumer")):
			with self.subTest(customer=customer):
				invoice = overdue(customer=customer)
				first = api.make_dunning(invoice.name, [], self.reminder, submit=True)
				move_back(first, 14)
				self.assertEqual(self.cases(invoice), [])
				move_back(first, 15)
				(case,) = self.cases(invoice)
				self.assertEqual(
					(case["dunning_type"], case["level_reached"], case["last_reminder"]),
					(getattr(self, expected), 1, first),
				)

	def test_a_case_below_the_minimum_a_written_off_invoice_and_a_dunning_resolved_by_hand_are_held(self):
		self.assertEqual(self.cases(overdue(amount=0.5)), [])
		self.assertEqual(len(self.cases(overdue(amount=0.5), minimum=0)), 1)
		resolved = overdue()
		first = api.make_dunning(resolved.name, [], self.reminder, submit=True)
		frappe.db.set_value("Dunning", first, "status", "Resolved")
		move_back(first, 20)
		self.assertEqual(self.cases(resolved), [])
		(held,) = self.cases(resolved, include_held=True)
		self.assertEqual(held["state"], levels.RESOLVED_BY_HAND)
		written = overdue()
		frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Write Off Entry",
				"company": data.COMPANY,
				"posting_date": data.days(0),
				"accounts": [
					{
						"account": written.debit_to,
						"party_type": "Customer",
						"party": data.CUSTOMER,
						"credit_in_account_currency": 100,
						"reference_type": "Sales Invoice",
						"reference_name": written.name,
					},
					{
						"account": data.account("Zinserträge"),
						"debit_in_account_currency": 100,
						"cost_center": frappe.db.get_value("Company", data.COMPANY, "cost_center"),
					},
				],
			}
		).insert().submit()
		self.assertEqual(
			[case["state"] for case in self.cases(written, include_held=True)], [levels.WRITTEN_OFF]
		)

	def test_a_user_sees_only_the_invoices_of_the_companies_he_may_read(self):
		overdue()
		user = "forderungsbote-other@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": user,
					"first_name": "Muster",
					"send_welcome_email": 0,
					"roles": [{"role": "Accounts User"}],
				}
			).insert()
		frappe.get_doc(
			{"doctype": "User Permission", "user": user, "allow": "Company", "for_value": data.OTHER_COMPANY}
		).insert()
		frappe.set_user(user)
		try:
			self.assertEqual(api.due_reminders(data.COMPANY), [])
		finally:
			frappe.set_user("Administrator")


class ChargesTest(data.SiteTestCase):
	def test_interest_from_the_day_after_the_due_date_at_rate_plus_spread_with_the_flat_sum_and_the_deadline(
		self,
	):
		series()
		name = level("Muster-Mahnung", 2, kind=levels.BUSINESS, spread=9, fee=40, wait=15)
		invoice = overdue(due=-40)
		dunning = by_hand(invoice.name, name)
		(period,) = dunning.interest_periods
		self.assertEqual(
			(period.from_date, period.to_date, period.days, period.rate),
			(data.days(-39), data.days(0), 40, 11),
		)
		expected = flt(float(D(1000) * 11 * 40 / 100 / 365), 2)
		self.assertEqual(
			(flt(period.amount, 2), flt(dunning.overdue_payments[0].interest, 2)), (expected, expected)
		)
		self.assertEqual(
			(flt(dunning.dunning_fee), dunning.rate_of_interest, dunning.payment_deadline),
			(40, 11, data.days(14)),
		)

	def test_interest_is_split_where_the_rate_changes(self):
		series(values=((FIRST_VALUE, "2.00"), (-20, "3.00")))
		name = level("Muster-Mahnung", 2, spread=5, wait=15)
		dunning = by_hand(overdue(due=-40).name, name)
		self.assertEqual(
			[(row.from_date, row.to_date, row.rate) for row in dunning.interest_periods],
			[(data.days(-39), data.days(-21), 7), (data.days(-20), data.days(0), 8)],
		)
		self.assertEqual(
			sum(D(str(row.amount)) for row in dunning.interest_periods),
			D(str(dunning.overdue_payments[0].interest)),
		)

	def test_a_dunning_whose_rate_is_not_known_is_a_draft_with_the_reason_and_is_not_submitted(self):
		series(valid_until=-10)
		name = level("Muster-Mahnung", 2, spread=5, wait=15)
		dunning = by_hand(overdue(due=-40).name, name)
		self.assertTrue(dunning.interest_problem)
		self.assertEqual(dunning.interest_periods, [])
		with self.assertRaises(DunningRefused) as raised:
			dunning.submit()
		self.assertEqual(raised.exception.code, levels.RATE_UNKNOWN_CODE)

	def test_the_three_old_checks_first_reminder_without_charges_none_from_consumers_none_before_default(
		self,
	):
		series()
		first = level("Muster-Erinnerung", 1, fee=10, spread=9, start=claim.FIRST_REMINDER.name)
		reminder = by_hand(overdue().name, first)
		self.assertEqual((flt(reminder.dunning_fee), flt(reminder.total_interest)), (0, 0))
		charged = level("Muster-Mahnung", 2, fee=40, spread=5, wait=15)
		consumer = by_hand(overdue(customer=data.CONSUMER).name, charged)
		self.assertEqual(flt(consumer.dunning_fee), 0)
		self.assertGreater(flt(consumer.total_interest), 0)
		thirty = level("Muster-Dreißig", 3, fee=40, spread=9, kind=levels.BUSINESS, start=THIRTY, wait=15)
		early = by_hand(overdue(due=-10).name, thirty)
		self.assertEqual((flt(early.dunning_fee), flt(early.total_interest)), (0, 0))

	def test_the_flat_sum_is_claimed_once_per_invoice_or_once_per_instalment(self):
		series()
		per_invoice = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		invoice = overdue(due=(-40, -30))
		rows = [row.name for row in invoice.payment_schedule]
		first = by_hand(invoice.name, per_invoice, rows=[rows[0]], submit=True)
		other = by_hand(invoice.name, per_invoice, rows=[rows[1]])
		again = by_hand(invoice.name, per_invoice, rows=[rows[0]])
		self.assertEqual(
			(flt(first.dunning_fee), flt(other.dunning_fee), flt(again.dunning_fee)), (40, 0, 40)
		)
		per_instalment = level(
			"Muster-Rate", 3, spread=9, fee=40, wait=15, kind=levels.BUSINESS, basis=levels.PER_INSTALMENT
		)
		self.assertEqual(flt(by_hand(invoice.name, per_instalment, rows=[rows[1]]).dunning_fee), 40)

	def test_several_invoices_in_one_dunning_owe_one_flat_sum_each(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		first, second = overdue(), overdue(amount=500)
		dunning = create_dunning(first.name)
		for row in create_dunning(second.name).overdue_payments:
			dunning.append("overdue_payments", row.as_dict() | {"name": None, "parent": None})
		dunning_levels._use_type(dunning, name)
		dunning.insert()
		self.assertEqual(flt(dunning.dunning_fee), 80)
		self.assertEqual({row.sales_invoice for row in dunning.interest_periods}, {first.name, second.name})

	def test_a_paid_earlier_dunning_moves_the_start_of_interest_and_owes_no_second_flat_sum(self):
		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		invoice = overdue(due=-60)
		first = by_hand(invoice.name, name, posting=-20, submit=True)
		pay(invoice.name, 0, day=-15, dunning=first.name, charges=flt(first.dunning_amount))
		second = by_hand(invoice.name, name)
		self.assertEqual(second.interest_periods[0].from_date, data.days(-19))
		self.assertEqual(flt(second.dunning_fee), 0)

	def test_a_cancelled_dunning_counts_for_nothing(self):
		series()
		first_level = level("Muster-Erinnerung", 1, start=claim.FIRST_REMINDER.name)
		invoice = overdue()
		cancelled = by_hand(invoice.name, first_level, posting=-30, submit=True)
		cancelled.cancel()
		(case,) = [case for case in api.due_reminders(data.COMPANY) if case["sales_invoice"] == invoice.name]
		self.assertEqual((case["level_reached"], case["dunning_type"]), (0, first_level))

	def test_a_partial_payment_lowers_the_balance_interest_is_computed_on_from_its_day(self):
		series()
		name = level("Muster-Mahnung", 2, spread=8, wait=15)
		invoice = overdue(due=-60)
		pay(invoice.name, 600, day=-30)
		dunning = by_hand(invoice.name, name)
		self.assertEqual(
			[(row.from_date, row.to_date, flt(row.outstanding)) for row in dunning.interest_periods],
			[(data.days(-59), data.days(-31), 1000), (data.days(-30), data.days(0), 400)],
		)

	def test_a_dunning_by_hand_with_a_level_for_other_customers_is_refused(self):
		consumers = level("Muster-Verbraucher", 2, kind=levels.CONSUMER, wait=15)
		with self.assertRaises(DunningRefused) as raised:
			by_hand(overdue().name, consumers)
		self.assertEqual(raised.exception.code, levels.WRONG_KIND_CODE)

	def test_the_thirty_days_put_a_business_in_default_on_fixed_dates_and_a_consumer_only_with_the_notice(
		self,
	):
		"""Due Wednesday 15.04.2026, invoiced 02.03.2026: the 30th day is Friday 15.05.2026, default from 16.05.2026."""
		series()
		name = level("Muster-Dreißig", 2, fee=40, spread=5, start=THIRTY, wait=15)
		invoice = data.invoice(1000, due=date(2026, 4, 15), posted=date(2026, 3, 2), submit=True)
		dunning = by_hand(invoice.name, name)
		self.assertEqual(dunning.interest_periods[0].from_date, date(2026, 5, 16))
		self.assertEqual(flt(dunning.dunning_fee), 40)
		private = data.invoice(
			1000, due=date(2026, 4, 15), posted=date(2026, 3, 2), customer=data.CONSUMER, submit=True
		)
		self.assertEqual(by_hand(private.name, name).interest_periods, [])
		with mock.patch.object(dunning_levels, "consumer_notice", return_value=True):
			self.assertEqual(by_hand(private.name, name).interest_periods[0].from_date, date(2026, 5, 16))

	def test_a_waiver_claims_nothing_and_needs_a_reason(self):
		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		invoice = overdue()
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		dunning = create_dunning(invoice.name)
		dunning_levels._use_type(dunning, name)
		dunning.without_charges = 1
		self.assertRaises(frappe.ValidationError, dunning.insert)
		dunning.waiver_reason = "Kulanz nach Rücksprache"
		dunning.insert()
		self.assertEqual(
			(flt(dunning.dunning_fee), flt(dunning.total_interest), dunning.interest_periods), (0, 0, [])
		)

	def test_paying_the_last_level_in_full_resolves_every_earlier_dunning_and_owes_the_flat_sum_once(self):
		series()
		second = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		third = level("Muster-Letzte", 3, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		invoice = overdue(due=-60)
		earlier = by_hand(invoice.name, second, posting=-30, submit=True)
		latest = by_hand(invoice.name, third, posting=-5, submit=True)
		self.assertEqual(flt(latest.dunning_fee), 40)
		self.assertGreaterEqual(flt(latest.dunning_amount), flt(earlier.dunning_amount))
		pay(invoice.name, 1000, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(frappe.db.get_value("Dunning", latest.name, "status"), "Resolved")
		self.assertEqual(frappe.db.get_value("Dunning", earlier.name, "status"), "Resolved")

	def test_an_invoice_in_another_currency_converts_the_fee_and_keeps_the_case_in_its_account_currency(self):
		series()
		reminder = level("Muster-Erinnerung", 1)
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		parent = frappe.db.get_value(
			"Account", {"account_name": "Accounts Receivable", "company": data.COMPANY, "is_group": 1}
		)
		receivable = (
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": "Debitoren USD",
					"parent_account": parent,
					"company": data.COMPANY,
					"account_type": "Receivable",
					"account_currency": "USD",
				}
			)
			.insert()
			.name
		)
		customer = data.ensure(
			"Customer",
			"Muster Export Inc",
			{
				"customer_name": "Muster Export Inc",
				"customer_type": "Company",
				"customer_group": data.leaf("Customer Group"),
				"territory": data.leaf("Territory"),
				"default_currency": "USD",
			},
		)
		invoice = overdue(
			customer=customer,
			currency="USD",
			conversion_rate=1.1,
			debit_to=receivable,
			selling_price_list=None,
			plc_conversion_rate=1.1,
		)
		(case,) = [case for case in api.due_reminders(data.COMPANY) if case["sales_invoice"] == invoice.name]
		self.assertEqual(
			(case["currency"], case["outstanding"], case["dunning_type"]), ("USD", D("1000"), reminder)
		)
		dunning = by_hand(invoice.name, name)
		self.assertEqual((dunning.currency, flt(dunning.dunning_fee, 2)), ("USD", flt(40 / 1.1, 2)))


class CarryTest(data.SiteTestCase):
	"""An earlier level-2 Dunning claims a flat sum of 40 and interest for 30 days; the later level claims interest
	for 60 days only, which is less."""

	def setUp(self):
		super().setUp()
		series()
		self.second = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		self.invoice = overdue(due=-60)

	def later(self, spread=9):
		third = level("Muster-Letzte", 3, spread=spread, fee=0, wait=15, kind=levels.BUSINESS)
		return by_hand(self.invoice.name, third)

	def test_unpaid_charges_owed_on_the_same_footing_are_carried_forward(self):
		earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		latest = self.later()
		self.assertEqual(
			[row.carried_from for row in latest.interest_periods if row.carried_from], [earlier.name]
		)
		self.assertEqual(flt(latest.dunning_amount, 2), flt(earlier.dunning_amount, 2))
		self.assertFalse(latest.charges_note)
		latest.submit()
		fourth = level("Muster-Inkasso", 4, spread=9, fee=0, wait=15, kind=levels.BUSINESS)
		again = by_hand(self.invoice.name, fourth)
		self.assertEqual(flt(again.dunning_amount, 2), flt(earlier.dunning_amount, 2))
		self.assertFalse(again.charges_note)

	def assert_not_carried(self, latest, earlier, reason):
		self.assertEqual([row.carried_from for row in latest.interest_periods if row.carried_from], [])
		self.assertLess(flt(latest.dunning_amount), flt(earlier.dunning_amount))
		self.assertEqual(latest.charges_note, levels.NOT_CARRIED.format(earlier.name, reason))

	def test_a_resolved_earlier_dunning_is_not_carried_and_named(self):
		earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		earlier.db_set("status", "Resolved")
		self.assert_not_carried(self.later(), earlier, levels.REASON_RESOLVED)

	def test_an_earlier_dunning_on_another_legal_basis_is_not_carried_and_named_also_in_the_report(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		third = level("Muster-Letzte", 3, spread=8, fee=0, wait=15, kind=levels.BUSINESS)
		_columns, rows, _page = report.execute({"company": data.COMPANY})
		(row,) = [row for row in rows if row["sales_invoice"] == self.invoice.name]
		self.assertEqual(
			(row["dunning_type"], row["charges_note"]),
			(third, levels.NOT_CARRIED.format(earlier.name, levels.REASON_BASIS)),
		)
		self.assert_not_carried(by_hand(self.invoice.name, third), earlier, levels.REASON_BASIS)

	def test_the_basis_compared_is_what_the_earlier_dunning_used_not_its_type_as_changed_later(self):
		earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		self.assertEqual(
			(earlier.interest_series, flt(earlier.applied_spread), earlier.applied_flat_sum_basis),
			(SERIES, 9, levels.PER_INVOICE),
		)
		frappe.db.set_value("Dunning Type", self.second, "interest_spread", 8)
		self.assert_not_carried(self.later(spread=8), earlier, levels.REASON_BASIS)

	def test_an_earlier_dunning_with_a_credit_note_since_is_not_carried_and_named(self):
		earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		credit(self.invoice.name, 100, -10)
		self.assert_not_carried(self.later(), earlier, levels.REASON_CREDIT)

	def test_a_corrected_rate_is_not_carried_and_named(self):
		earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		doc = frappe.get_doc("Reference Interest Rate", SERIES)
		doc.values[0].rate = 2.5
		doc.save()
		self.assert_not_carried(self.later(), earlier, levels.REASON_RATE)

	def test_a_waiver_lasts_a_later_level_claims_no_flat_sum_and_interest_only_from_the_day_after(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		waived = create_dunning(self.invoice.name)
		waived.posting_date = data.days(-30)
		dunning_levels._use_type(waived, self.second)
		waived.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		waived.insert()
		waived.submit()
		third = level("Muster-Letzte", 3, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		latest = by_hand(self.invoice.name, third)
		self.assertEqual(flt(latest.dunning_fee), 0)
		self.assertEqual(
			[(row.from_date, row.to_date) for row in latest.interest_periods],
			[(data.days(-29), data.days(0))],
		)


def journal(invoice: str, amount: float, day: int = 0):
	"""A payment on the invoice booked as a Journal Entry instead of a Payment Entry."""
	doc = frappe.get_doc("Sales Invoice", invoice)
	cost_center = frappe.db.get_value("Company", doc.company, "cost_center")
	entry = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"voucher_type": "Journal Entry",
			"company": doc.company,
			"posting_date": data.days(day),
			"accounts": [
				{
					"account": data.account("Geschäftskonto"),
					"debit_in_account_currency": amount,
					"cost_center": cost_center,
				},
				{
					"account": doc.debit_to,
					"party_type": "Customer",
					"party": doc.customer,
					"credit_in_account_currency": amount,
					"reference_type": "Sales Invoice",
					"reference_name": invoice,
					"cost_center": cost_center,
				},
			],
		}
	).insert()
	entry.submit()
	return entry


class SettleTest(data.SiteTestCase):
	"""An earlier level-2 Dunning claims 40 and interest for 30 days, of which 20 are paid; every later Dunning claims
	less than the earlier one's whole amount, so ERPNext's own rule (a successor claiming at least as much) never
	resolves the earlier one. After every step the status and successor of every Dunning are checked."""

	def setUp(self):
		super().setUp()
		series()
		self.second = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		self.invoice = overdue(due=-60)
		self.earlier = by_hand(self.invoice.name, self.second, posting=-30, submit=True)
		pay(self.invoice.name, 0, day=-20, dunning=self.earlier.name, charges=20)
		self.unpaid = flt(flt(self.earlier.dunning_amount) - 20, 2)
		self.assertEqual(self.states(self.earlier), [("Unresolved", None)])

	def assert_left_open(self, latest):
		"""The earlier Dunning stays open with its unpaid charges after the later one is paid."""
		pay(self.invoice.name, 1000, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Unresolved", None), ("Resolved", None)])
		earlier = frappe.get_doc("Dunning", self.earlier.name)
		self.assertEqual(flt(earlier.get_unpaid_base_dunning_amount(ignore_successors=True), 2), self.unpaid)

	def states(self, *dunnings):
		return [
			tuple(frappe.db.get_value("Dunning", doc.name, ["status", "superseded_by"])) for doc in dunnings
		]

	def later(self, kind=levels.BUSINESS, spread=9, fee=0, number=3, title="Muster-Letzte", **values):
		"""By default a level on the same footing that carries the unpaid charges forward."""
		third = level(title, number, spread=spread, fee=fee, wait=15, kind=kind, **values)
		latest = by_hand(self.invoice.name, third, submit=True)
		self.assertLess(flt(latest.dunning_amount), flt(self.earlier.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Unresolved", None), ("Unresolved", None)])
		return latest

	def test_paying_the_later_one_resolves_the_earlier_and_cancelling_the_payment_reopens_it(self):
		latest = self.later()
		self.assertEqual(flt(latest.dunning_amount, 2), self.unpaid)
		payment = pay(self.invoice.name, 1000, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", latest.name), ("Resolved", None)])
		payment.cancel()
		self.assertEqual(self.states(self.earlier, latest), [("Unresolved", None), ("Unresolved", None)])

	def test_a_later_level_without_flat_sum_and_with_a_lower_spread_leaves_the_earlier_open(self):
		latest = self.later(spread=8)
		self.assertEqual(
			latest.charges_note, levels.NOT_CARRIED.format(self.earlier.name, levels.REASON_BASIS)
		)
		self.assertEqual(
			[(row.dunning, row.reason) for row in latest.charges_not_carried],
			[(self.earlier.name, "other_legal_basis")],
		)
		self.assert_left_open(latest)

	def test_a_reminder_without_charges_made_by_hand_after_the_earlier_level_leaves_it_open(self):
		self.assert_left_open(self.later(spread=None, number=1, title="Muster-Erinnerung"))

	def test_a_final_level_without_charges_leaves_the_earlier_open(self):
		self.assert_left_open(
			self.later(
				spread=None,
				title="Muster-Inkasso",
				dunning_actions=[{"action": levels.HAND_OVER, "execution": levels.BY_CONFIRMATION}],
			)
		)

	def test_a_customer_who_became_a_consumer_pays_the_later_one(self):
		frappe.db.set_value("Customer", data.CUSTOMER, "consumer", 1)
		latest = self.later(kind=levels.ALL, spread=5)
		self.assertEqual(latest.customer_kind, levels.CONSUMER)
		pay(self.invoice.name, 1000, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", latest.name), ("Resolved", None)])

	def test_a_waiver_at_the_later_level_resolves_the_earlier_one_once_the_invoice_is_paid(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		third = level("Muster-Letzte", 3, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		waived = create_dunning(self.invoice.name)
		dunning_levels._use_type(waived, third)
		waived.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		waived.insert()
		waived.submit()
		self.assertEqual(self.states(self.earlier, waived), [("Unresolved", None), ("Unresolved", None)])
		pay(self.invoice.name, 1000)
		self.assertEqual(self.states(self.earlier, waived), [("Resolved", waived.name), ("Resolved", None)])

	def test_charges_first_then_the_invoice_by_a_payment_without_deduction(self):
		latest = self.later()
		pay(self.invoice.name, 0, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Unresolved", None), ("Unresolved", None)])
		pay(self.invoice.name, 1000)
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", latest.name), ("Resolved", None)])

	def test_charges_first_then_the_invoice_by_a_journal_entry(self):
		latest = self.later()
		pay(self.invoice.name, 0, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Unresolved", None), ("Unresolved", None)])
		journal(self.invoice.name, 1000)
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", latest.name), ("Resolved", None)])

	def test_unreconciling_reopens_both_and_reconciling_with_the_tool_resolves_both_again(self):
		from erpnext.accounts.party import get_party_account

		latest = self.later()
		payment = pay(self.invoice.name, 1000, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", latest.name), ("Resolved", None)])
		unreconcile = frappe.get_doc(
			{
				"doctype": "Unreconcile Payment",
				"company": data.COMPANY,
				"voucher_type": "Payment Entry",
				"voucher_no": payment.name,
			}
		)
		unreconcile.add_references()
		unreconcile.allocations = [
			row for row in unreconcile.allocations if row.reference_name == self.invoice.name
		]
		unreconcile.save().submit()
		self.assertEqual(self.states(self.earlier, latest), [("Unresolved", None), ("Unresolved", None)])
		tool = frappe.get_doc(
			{
				"doctype": "Payment Reconciliation",
				"company": data.COMPANY,
				"party_type": "Customer",
				"party": data.CUSTOMER,
			}
		)
		accounts = get_party_account("Customer", data.CUSTOMER, data.COMPANY, True)
		tool.receivable_payable_account = accounts[0]
		tool.default_advance_account = accounts[1] if len(accounts) > 1 else None
		tool.get_unreconciled_entries()
		invoices = [row.as_dict() for row in tool.get("invoices") if row.invoice_number == self.invoice.name]
		payments = [row.as_dict() for row in tool.get("payments") if row.reference_name == payment.name]
		self.assertEqual((len(invoices), len(payments)), (1, 1))
		tool.allocate_entries(frappe._dict({"invoices": invoices, "payments": payments}))
		tool.reconcile()
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", latest.name), ("Resolved", None)])

	def test_a_dunning_resolved_by_hand_stays_as_it_is(self):
		self.earlier.db_set("status", "Resolved")
		latest = level("Muster-Letzte", 3, spread=8, fee=0, wait=15, kind=levels.BUSINESS)
		latest = by_hand(self.invoice.name, latest, submit=True)
		latest.db_set("status", "Resolved")
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", None), ("Resolved", None)])
		pay(self.invoice.name, 1000, dunning=latest.name, charges=flt(latest.dunning_amount))
		self.assertEqual(self.states(self.earlier, latest), [("Resolved", None), ("Resolved", None)])


class LedgerTest(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		series()
		self.name = level("Muster-Mahnung", 2, spread=9, wait=15)
		self.invoice = overdue(due=-60)

	def test_a_credit_note_lowers_the_balance_from_the_start_of_default(self):
		credit(self.invoice.name, 300, -10)
		dunning = by_hand(self.invoice.name, self.name)
		self.assertEqual(
			[(row.from_date, row.to_date, flt(row.outstanding)) for row in dunning.interest_periods],
			[(data.days(-59), data.days(0), 700)],
		)
		self.assertFalse(dunning.charges_note)

	def test_a_debit_note_that_erpnext_keeps_on_its_own_leaves_the_claim_of_the_invoice_as_it_is(self):
		"""ERPNext books the debit note as a receivable of its own, so it is a claim of its own and the invoice's balance
		stays; a raising entry booked against the invoice would raise it from its day (test_levels)."""
		note = credit(self.invoice.name, 200, -20, debit_note=True)
		dunning = by_hand(self.invoice.name, self.name)
		self.assertEqual(
			[(row.from_date, row.to_date, flt(row.outstanding)) for row in dunning.interest_periods],
			[(data.days(-59), data.days(0), 1000)],
		)
		self.assertFalse(dunning.charges_note)
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", note.name, "outstanding_amount")), 200)


class DateTest(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		self.name = level("Muster-Erinnerung", 1)

	def code(self, *args, **kwargs) -> str:
		with self.assertRaises(DunningRefused) as raised:
			by_hand(*args, **kwargs)
		return raised.exception.code

	def test_a_dunning_dated_before_an_earlier_one_or_before_the_due_date_is_refused(self):
		"""ERPNext refuses the second itself: a row must be overdue on the date of the Dunning."""
		invoice = overdue(due=-40)
		by_hand(invoice.name, self.name, posting=-10, submit=True)
		self.assertEqual(self.code(invoice.name, self.name, posting=-20), levels.DATE_CODE)
		self.assertRaises(frappe.ValidationError, by_hand, overdue(due=-5).name, self.name, posting=-10)

	def test_a_past_date_is_refused_where_the_invoice_has_entries_after_it_and_allowed_otherwise(self):
		invoice = overdue(due=-40)
		pay(invoice.name, 100, day=-5)
		self.assertEqual(self.code(invoice.name, self.name, posting=-10), levels.BOOKED_AFTER_CODE)
		self.assertTrue(by_hand(invoice.name, self.name, posting=-5).name)

	def test_a_rule_for_the_start_of_default_that_is_not_registered_is_refused(self):
		frappe.db.set_value(
			"Dunning Type", self.name, "interest_start", "Muster-Regel", update_modified=False
		)
		self.assertEqual(self.code(overdue().name, self.name), levels.UNKNOWN_RULE_CODE)


class MakeDunningTest(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		self.reminder = level(
			"Muster-Erinnerung",
			1,
			pay=14,
			dunning_actions=[
				{"action": levels.SEND_BY_EMAIL, "execution": levels.AUTOMATIC},
				{"action": levels.SEND_BY_POST},
			],
			dunning_letter_text=[
				{
					"language": "de",
					"is_default_language": 1,
					"body_text": "<p>Bitte zahlen Sie bis zum {{ frappe.utils.formatdate(payment_deadline) }}.</p>",
				}
			],
		)
		self.letter = level("Muster-Mahnung", 2, wait=15)

	def code(self, *args, **kwargs) -> str:
		with self.assertRaises(DunningRefused) as raised:
			api.make_dunning(*args, **kwargs)
		return raised.exception.code

	def test_a_second_call_for_the_same_case_returns_the_dunning_of_the_first(self):
		invoice = overdue()
		first = api.make_dunning(invoice.name, [], self.reminder)
		self.assertEqual(api.make_dunning(invoice.name, [], self.reminder), first)

	def preview_code(self, *args, **kwargs) -> str:
		count = frappe.db.count("Dunning")
		with self.assertRaises(DunningRefused) as raised:
			api.preview_dunning(*args, **kwargs)
		self.assertEqual(frappe.db.count("Dunning"), count)
		return raised.exception.code

	def test_the_preview_refuses_what_make_dunning_refuses_with_the_same_codes(self):
		invoice = overdue(due=-40)
		self.assertEqual(
			self.preview_code(invoice.name, [], self.reminder, posting_date=data.days(1)), levels.FUTURE_CODE
		)
		self.assertEqual(
			self.preview_code(invoice.name, [], self.reminder, expected_level_reached=1),
			levels.LEVEL_CHANGED_CODE,
		)
		draft = api.make_dunning(invoice.name, [], self.reminder, posting_date=data.days(-2))
		for kwargs in ({"posting_date": data.days(-1)}, {}):
			with self.subTest(**kwargs):
				self.assertEqual(
					self.preview_code(invoice.name, [], self.reminder, **kwargs), levels.DRAFT_CODE
				)
				self.assertEqual(self.code(invoice.name, [], self.reminder, **kwargs), levels.DRAFT_CODE)
		self.assertEqual(
			api.preview_dunning(invoice.name, [], self.reminder, data.days(-2))["existing"], draft
		)
		frappe.get_doc("Dunning", draft).submit()
		earlier = {"posting_date": data.days(-3)}
		self.assertEqual(
			self.preview_code(invoice.name, [], self.letter, **earlier),
			self.code(invoice.name, [], self.letter, **earlier),
		)
		other = overdue(due=-40)
		pay(other.name, 100, day=-2)
		self.assertEqual(
			self.preview_code(other.name, [], self.reminder, posting_date=data.days(-3)),
			levels.BOOKED_AFTER_CODE,
		)
		self.assertIsNone(api.preview_dunning(other.name, [], self.reminder)["existing"])

	def test_a_draft_of_the_case_is_checked_again_and_submitted_and_a_draft_of_another_day_is_refused(self):
		invoice = overdue()
		draft = api.make_dunning(invoice.name, [], self.reminder)
		self.assertEqual(frappe.db.get_value("Dunning", draft, "docstatus"), 0)
		self.assertEqual(
			self.code(invoice.name, [], self.reminder, posting_date=data.days(-1)), levels.DRAFT_CODE
		)
		self.assertEqual(
			self.code(invoice.name, [], self.reminder, submit=True, expected_level_reached=1),
			levels.LEVEL_CHANGED_CODE,
		)
		self.assertEqual(api.make_dunning(invoice.name, [], self.reminder, submit=True), draft)
		self.assertEqual(frappe.db.get_value("Dunning", draft, "docstatus"), 1)

	def test_a_stale_case_a_skipped_level_other_rows_and_a_future_date_are_refused_with_their_codes(self):
		invoice = overdue(due=(-40, 20))
		row = invoice.payment_schedule[0].name
		self.assertEqual(
			self.code(invoice.name, [row], self.reminder, expected_outstanding=1), levels.OUTSTANDING_CODE
		)
		self.assertEqual(
			self.code(invoice.name, [row], self.reminder, expected_level_reached=1), levels.LEVEL_CHANGED_CODE
		)
		self.assertEqual(self.code(invoice.name, [row], self.letter), levels.NOT_DUE_CODE)
		self.assertEqual(
			self.code(invoice.name, [invoice.payment_schedule[1].name], self.reminder), levels.ROWS_CODE
		)
		self.assertEqual(
			self.code(invoice.name, [row], self.reminder, posting_date=data.days(1)), levels.FUTURE_CODE
		)
		self.assertTrue(
			api.make_dunning(
				invoice.name, [row], self.reminder, expected_outstanding=500, expected_level_reached=0
			)
		)

	def test_the_actions_the_stored_deadline_and_the_letter_that_prints_it(self):
		dunning = api.make_dunning(overdue().name, [], self.reminder)
		default_format = frappe.get_meta("Dunning").default_print_format or "Standard"
		self.assertEqual(
			api.dunning_actions(dunning),
			[
				{
					"action": levels.SEND_BY_EMAIL,
					"channel": None,
					"dispatch_rule": None,
					"print_format": default_format,
					"execution": levels.AUTOMATIC,
				},
				{
					"action": levels.SEND_BY_POST,
					"channel": None,
					"dispatch_rule": None,
					"print_format": default_format,
					"execution": levels.BY_CONFIRMATION,
				},
			],
		)
		self.assertEqual(api.payment_deadline(dunning), data.days(14))
		self.assertIn(
			frappe.utils.formatdate(data.days(14)), frappe.db.get_value("Dunning", dunning, "body_text")
		)

	def test_the_preview_says_what_the_dunning_would_claim_and_inserts_nothing(self):
		series()
		reminder = level(
			"Muster-Kosten", 1, kind=levels.BUSINESS, spread=9, fee=5, start=claim.DUE_DATE.name, pay=14
		)
		frappe.db.set_value("Dunning Type", self.reminder, "dunning_level", 0)
		invoice = overdue()
		count = frappe.db.count("Dunning")
		found = api.preview_dunning(invoice.name, [], reminder)
		self.assertEqual(frappe.db.count("Dunning"), count)
		self.assertEqual(
			(found["flat_sum"], found["payment_deadline"], found["currency"]), (D(5), data.days(14), "EUR")
		)
		self.assertEqual(found["grand_total"], D(1000) + found["total_interest"] + D(5))
		self.assertEqual(len(found["periods"]), 1)


class PresetsTest(data.SiteTestCase):
	def test_the_german_levels_need_an_income_account_and_are_loaded_once(self):
		self.assertRaises(frappe.ValidationError, dunning_levels.load_german_presets, data.COMPANY)
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		self.assertEqual(dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge")), names)
		self.assertEqual(len(names), len(germany.LEVELS))
		first = api.dunning_level(names[1])
		self.assertEqual(
			(
				first["dunning_level"],
				first["customer_kind"],
				first["dunning_fee"],
				first["interest_spread"],
				first["reference_interest_rate"],
				first["wait_days"],
				first["payment_days"],
				first["interest_start"],
			),
			(2, levels.BUSINESS, D(40), D(9), api.GERMAN_BASE_RATE, 15, 14, THIRTY),
		)
		self.assertEqual(
			frappe.get_all(
				"Dunning Letter Text", filters={"parent": names[0]}, pluck="language", order_by="language"
			),
			["de", "en"],
		)
		actions = frappe.get_all(
			"Dunning Type Action", filters={"parent": names[0]}, fields=["action", "execution"]
		)
		self.assertEqual(
			[(row.action, row.execution) for row in actions], [(levels.SEND_BY_EMAIL, levels.AUTOMATIC)]
		)

	def test_a_charged_level_without_an_income_account_is_a_finding(self):
		from forderungsbote import checks
		from forderungsbote.findings import NO_INCOME_ACCOUNT

		name = level("Muster-Ohne-Konto", 1, fee=5, income_account=None)
		self.assertIn(
			(NO_INCOME_ACCOUNT, (name,)), [(finding.code, finding.values) for finding in checks.findings()]
		)
		(found,) = [finding for finding in api.setup_findings() if finding["code"] == NO_INCOME_ACCOUNT]
		self.assertEqual(found["values"], [name])
		self.assertEqual(
			found["text"],
			f"The level {name} claims interest or a fee but names no income account; a Dunning of it cannot be submitted.",
		)


class SeveralCompaniesTest(data.SiteTestCase):
	def test_each_company_of_the_site_loads_the_german_levels_with_names_of_its_own_and_the_same_printed_titles(
		self,
	):
		other_income = data.make_account(
			"Zinserträge", "Indirect Income", "Income", "Income Account", abbr=data.OTHER_ABBR
		)
		mine = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		theirs = dunning_levels.load_german_presets(data.OTHER_COMPANY, other_income)
		self.assertEqual((len(mine), len(theirs)), (len(germany.LEVELS), len(germany.LEVELS)))
		self.assertFalse(set(mine) & set(theirs))
		self.assertEqual(dunning_levels.load_german_presets(data.OTHER_COMPANY, other_income), theirs)

		def titles(names):
			return [
				sorted(
					(row.language, row.letter_title)
					for row in frappe.get_doc("Dunning Type", name).dunning_letter_text
				)
				for name in names
			]

		self.assertEqual(titles(mine), titles(theirs))
		self.assertEqual(titles(mine)[0], [("de", "Zahlungserinnerung"), ("en", "Payment Reminder")])
		self.assertIn(data.OTHER_ABBR, frappe.db.get_value("Dunning Type", theirs[0], "dunning_type"))


class LetterWordingTest(data.SiteTestCase):
	"""Every preset text is true whether or not the Dunning claims a fee or interest."""

	def render(self, text: str, fee: float, interest: float) -> str:
		from jinja2.sandbox import SandboxedEnvironment

		context = {
			"customer_kind": levels.BUSINESS,
			"customer_name": "Muster Kunde AG",
			"payment_deadline": data.days(14),
			"dunning_fee": fee,
			"total_interest": interest,
			"frappe": {"utils": {"formatdate": frappe.utils.formatdate}},
		}
		return frappe.utils.strip_html(SandboxedEnvironment().from_string(text).render(context))

	def test_the_charges_named_follow_what_the_dunning_claims(self):
		words = {
			"de": {"both": "Zinsen und Kosten", "fee": "Kosten", "interest": "Zinsen"},
			"en": {"both": "interest and charges", "fee": "charges", "interest": "interest"},
		}
		for level in germany.LEVELS:
			for text in level.texts:
				named = words[text.language]
				with self.subTest(level=level.title, language=text.language):
					both = self.render(text.body, 40, 5)
					fee = self.render(text.body, 40, 0)
					interest = self.render(text.body, 0, 5)
					nothing = self.render(text.body, 0, 0)
					if level.number == 1:
						self.assertEqual({both, fee, interest}, {nothing})
						continue
					self.assertIn(named["both"], both)
					self.assertIn(named["fee"], fee)
					self.assertNotIn(named["interest"], fee)
					self.assertIn(named["interest"], interest)
					self.assertNotIn(named["fee"], interest)
					self.assertNotIn(named["fee"], nothing)
					self.assertNotIn(named["interest"], nothing)


class LetterLanguageTest(data.SiteTestCase):
	"""A Dunning's letter follows one language: the customer's print language as ERPNext copies it to the invoice in
	the form, else the invoice's, else the default letter text of the level."""

	def test_the_customer_language_decides_and_every_part_follows_it(self):
		dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		reminder = frappe.db.get_value("Dunning Type", {"company": data.COMPANY, "dunning_level": 1}, "name")
		frappe.db.set_value("Customer", data.CUSTOMER, "language", "en")
		dunning = by_hand(overdue(due=-40, language="de").name, reminder)
		self.assertEqual((dunning.language, dunning.letter_title), ("en", "Payment Reminder"))
		self.assertIn("Dear Sir or Madam", dunning.body_text)
		self.assertIn("Kind regards", dunning.closing_text)
		frappe.db.set_value("Customer", data.CUSTOMER, "language", "fr")
		other = by_hand(overdue(due=-40, language="fr").name, reminder)
		self.assertEqual((other.language, other.letter_title), ("de", "Zahlungserinnerung"))
		self.assertIn("Sehr geehrte Damen und Herren", other.body_text)


class LevelLessLanguageTest(data.SiteTestCase):
	def test_a_type_without_a_level_keeps_the_language_of_the_invoice(self):
		frappe.db.set_value("Customer", data.CUSTOMER, "language", "en")
		plain = frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": "Muster-Ohne-Stufe",
				"company": data.COMPANY,
				"cost_center": frappe.db.get_value("Company", data.COMPANY, "cost_center"),
				"dunning_letter_text": [
					{"language": "de", "is_default_language": 1, "body_text": "<p>Deutsch</p>"},
					{"language": "en", "body_text": "<p>English</p>"},
				],
			}
		).insert()
		dunning = by_hand(overdue(language="de").name, plain.name)
		self.assertEqual((dunning.language, dunning.body_text), ("de", "<p>Deutsch</p>"))


class WaiverLetterTest(data.SiteTestCase):
	def test_a_waiver_renders_the_letter_again_so_that_it_claims_nothing(self):
		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie" + germany.CHARGES_DE + ".</p>",
					}
				]
			}
		).save()
		dunning = by_hand(overdue(due=-60, language="de").name, name)
		self.assertIn("Zinsen und Kosten", dunning.body_text)
		dunning.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		dunning.save()
		self.assertNotIn("Zinsen", dunning.body_text)
		self.assertNotIn("Kosten", dunning.body_text)


class HandEditTest(data.SiteTestCase):
	"""A person's edit of a draft's letter text is kept; the text is rendered anew only where nobody edited it."""

	def setUp(self):
		super().setUp()
		series()
		self.name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		frappe.get_doc("Dunning Type", self.name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie" + germany.CHARGES_DE + ".</p>",
					}
				]
			}
		).save()
		self.dunning = by_hand(overdue(due=-60, language="de").name, self.name)

	def test_a_hand_edit_survives_a_plain_save(self):
		self.dunning.body_text += "<p>Muster-Zusatz von Hand.</p>"
		self.dunning.save()
		self.assertIn(
			"Muster-Zusatz von Hand", frappe.db.get_value("Dunning", self.dunning.name, "body_text")
		)
		self.assertFalse(self.dunning.letter_outdated)

	def test_a_claim_change_renders_an_untouched_text_anew(self):
		self.dunning.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		self.dunning.save()
		self.assertNotIn("Kosten", self.dunning.body_text)
		self.assertFalse(self.dunning.letter_outdated)

	def test_a_claim_change_keeps_an_edited_text_says_so_and_refuses_the_submit_until_rendered_anew(self):
		self.dunning.body_text += "<p>Muster-Zusatz von Hand.</p>"
		self.dunning.save()
		self.dunning.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		self.dunning.save()
		self.assertIn("Muster-Zusatz von Hand", self.dunning.body_text)
		self.assertTrue(self.dunning.letter_outdated)
		self.assertIn(levels.LETTER_KEPT, " ".join(str(message) for message in frappe.get_message_log()))
		with self.assertRaises(DunningRefused) as raised:
			self.dunning.submit()
		self.assertEqual(raised.exception.code, levels.LETTER_OUTDATED_CODE)
		dunning_levels.create_letter_again(self.dunning.name)
		again = frappe.get_doc("Dunning", self.dunning.name)
		self.assertNotIn("Muster-Zusatz von Hand", again.body_text)
		self.assertFalse(again.letter_outdated)
		again.submit()

	def marked(self):
		self.dunning.body_text += "<p>Muster-Zusatz von Hand.</p>"
		self.dunning.save()
		self.dunning.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		self.dunning.save()
		self.assertTrue(self.dunning.letter_outdated)

	def test_a_change_of_markup_only_keeps_the_mark_and_a_change_of_words_lifts_it(self):
		self.marked()
		self.dunning.body_text = self.dunning.body_text.replace(
			"<p>Muster-Zusatz", '<p class="ql-align-left">Muster-Zusatz'
		)
		self.dunning.save()
		self.assertTrue(self.dunning.letter_outdated)
		self.dunning.body_text = self.dunning.body_text.replace(
			"Muster-Zusatz von Hand", "Muster-Zusatz geprüft"
		)
		self.dunning.save()
		self.assertFalse(self.dunning.letter_outdated)

	def test_letter_checked_lifts_the_mark_without_a_change_and_says_so_in_the_timeline(self):
		self.marked()
		dunning_levels.mark_letter_text_checked(self.dunning.name)
		again = frappe.get_doc("Dunning", self.dunning.name)
		self.assertFalse(again.letter_outdated)
		self.assertIn("Muster-Zusatz von Hand", again.body_text)
		comments = frappe.get_all(
			"Comment",
			filters={"reference_doctype": "Dunning", "reference_name": again.name},
			pluck="content",
		)
		self.assertTrue(any(levels.LETTER_CHECKED_NOTE in (content or "") for content in comments), comments)
		again.submit()


class DeskMessageTest(data.SiteTestCase):
	"""Every refusal reaches the desk as a message: the sentence is in the server messages of the answer, under a title,
	as frappe.throw puts it there; callers of the API still get the code."""

	def messages(self) -> str:
		return " ".join(str(message) for message in frappe.get_message_log())

	def test_every_refusal_code_carries_its_sentence_to_the_desk(self):
		for code in levels.CODES:
			with self.subTest(code=code):
				frappe.clear_messages()
				with self.assertRaises(DunningRefused) as raised:
					dunning_levels.refuse(code, levels.FUTURE, data.days(1))
				self.assertEqual(raised.exception.code, code)
				self.assertIn(frappe.utils.formatdate(data.days(1)), self.messages())
				self.assertIn(levels.REFUSED_TITLE, self.messages())

	def test_the_desk_submit_of_a_marked_draft_answers_with_its_sentence(self):
		from frappe.desk.form.save import savedocs

		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie" + germany.CHARGES_DE + ".</p>",
					}
				]
			}
		).save()
		dunning = by_hand(overdue(due=-60, language="de").name, name)
		dunning.body_text += "<p>Muster-Zusatz von Hand.</p>"
		dunning.save()
		dunning.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		dunning.save()
		frappe.clear_messages()
		with self.assertRaises(DunningRefused):
			savedocs(frappe.as_json(frappe.get_doc("Dunning", dunning.name).as_dict()), "Submit")
		self.assertIn(levels.LETTER_OUTDATED, self.messages())

	def test_a_caller_of_the_interface_that_handles_a_refusal_leaves_no_message(self):
		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue(due=-40)
		frappe.clear_messages()
		for call in (api.make_dunning, api.preview_dunning):
			with self.subTest(call=call.__name__):
				with self.assertRaises(DunningRefused) as raised:
					call(invoice.name, [], reminder, posting_date=data.days(1))
				self.assertEqual(raised.exception.code, levels.FUTURE_CODE)
				self.assertEqual(frappe.get_message_log(), [])

	def test_a_batch_keeps_the_notes_of_earlier_cases(self):
		reminder = level("Muster-Erinnerung", 1)
		first, second = overdue(), overdue()
		real = dunning_levels.make_dunning

		def make(sales_invoice, *args, **kwargs):
			if sales_invoice == second.name:
				dunning_levels.refuse(levels.ROWS_CODE, levels.ROWS_DIFFER, "x", sales_invoice, data.days(0))
			frappe.msgprint("Muster-Hinweis")
			return real(sales_invoice, *args, **kwargs)

		cases = [
			{"sales_invoice": name, "payment_schedules": [], "dunning_type": reminder}
			for name in (first.name, second.name)
		]
		frappe.clear_messages()
		with mock.patch.object(dunning_levels, "make_dunning", side_effect=make):
			dunning_levels.create_due_dunnings(data.COMPANY, cases)
		said = " ".join(str(message) for message in frappe.get_message_log())
		self.assertIn("Muster-Hinweis", said)
		self.assertNotIn(levels.REFUSED_TITLE, said)

	def test_the_report_and_its_batch_leave_no_message_for_a_case_they_show_as_refused(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		level("Muster-Erinnerung", 1)
		overdue()
		frappe.clear_messages()
		report.execute({"company": data.COMPANY, "date": data.days(1)})
		self.assertEqual(frappe.get_message_log(), [])


class IncompleteLetterTest(data.SiteTestCase):
	def test_a_letter_without_the_deadline_its_template_prints_is_refused_at_submit(self):
		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie bis zum " + germany.DEADLINE + ".</p>",
					}
				]
			}
		).save()
		dunning = by_hand(overdue(due=-60, language="de").name, name)
		dunning.body_text = "<p>Bitte zahlen Sie bis zum .</p>"
		dunning.save()
		dunning.letter_outdated = 0
		with self.assertRaises(DunningRefused) as raised:
			dunning.submit()
		self.assertEqual(raised.exception.code, levels.LETTER_INCOMPLETE_CODE)
		self.assertIn(frappe.utils.formatdate(dunning.payment_deadline), str(raised.exception))


class EscapedValuesTest(data.SiteTestCase):
	def test_values_with_markup_characters_and_nested_conditions_are_found_in_the_letter(self):
		frappe.db.set_value("Customer", data.CONSUMER, "customer_name", 'Familie Muster & Beispiel <"Ä">')
		name = level("Muster-Verbraucher", 1, kind=levels.CONSUMER)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Guten Tag {{ customer_name | e }},</p><p>Bitte zahlen Sie bis zum&nbsp;"
						+ germany.DEADLINE
						+ ".{% if dunning_fee %}{% if total_interest %} Zinsen {{ total_interest }}{% endif %}{% endif %}</p>",
					}
				]
			}
		).save()
		dunning = by_hand(overdue(due=-40, language="de", customer=data.CONSUMER).name, name)
		self.assertEqual(dunning_levels.missing_in_letter(dunning), [])
		dunning.submit()

	def test_a_variable_the_template_sets_itself_is_not_asked_for(self):
		name = level("Muster-Erinnerung", 1)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": '{% set gruss = "Mit freundlichen Grüßen" %}<p>Bitte zahlen Sie bis zum '
						+ germany.DEADLINE
						+ ".</p><p>{{ gruss }}</p>",
					}
				]
			}
		).save()
		dunning = by_hand(overdue(due=-40, language="de").name, name)
		self.assertEqual(dunning_levels.missing_in_letter(dunning), [])

	def test_the_refusal_says_to_write_the_value_as_the_document_shows_it(self):
		self.assertIn("as the document shows it", levels.LETTER_INCOMPLETE)


class UnsavedFormTest(data.SiteTestCase):
	def test_the_form_gets_the_real_letter_before_the_first_save(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie"
						+ germany.CHARGES_DE
						+ " bis zum "
						+ germany.DEADLINE
						+ ".</p>",
					}
				]
			}
		).save()
		dunning = create_dunning(overdue(due=-60, language="de").name)
		dunning.dunning_type = name
		found = dunning_levels.render_unsaved_letter(frappe.as_json(dunning.as_dict()))
		self.assertIn("Zinsen und Kosten", found["body_text"])
		self.assertIn(frappe.utils.formatdate(found["payment_deadline"]), found["body_text"])
		self.assertTrue(found["letter_fingerprint"])
		self.assertFalse(frappe.db.exists("Dunning", {"customer": dunning.customer, "dunning_type": name}))

	def test_the_form_gets_the_new_letter_also_when_its_text_was_edited(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		name = level("Muster-Erinnerung", 1)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie bis zum " + germany.DEADLINE + ".</p>",
					}
				]
			}
		).save()
		dunning = create_dunning(overdue(language="de").name)
		dunning.dunning_type = name
		dunning.body_text = "<p>Muster-Text von Hand</p>"
		found = dunning_levels.render_unsaved_letter(frappe.as_json(dunning.as_dict()))
		self.assertNotIn("Muster-Text von Hand", found["body_text"])
		self.assertIn(frappe.utils.formatdate(found["payment_deadline"]), found["body_text"])


class SavedDraftFormTest(data.SiteTestCase):
	def letter_level(self) -> str:
		name = level("Muster-Erinnerung", 1)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie bis zum " + germany.DEADLINE + ".</p>",
					}
				]
			}
		).save()
		return name

	def test_the_form_learns_whether_a_draft_text_was_edited(self):
		draft = frappe.get_doc(
			"Dunning", api.make_dunning(overdue(language="de").name, [], self.letter_level())
		)
		draft.run_method("onload")
		self.assertFalse(draft.get_onload().get("letter_edited"))
		draft.body_text += "<p>Muster-Zusatz von Hand.</p>"
		draft.save()
		draft = frappe.get_doc("Dunning", draft.name)
		draft.run_method("onload")
		self.assertTrue(draft.get_onload().get("letter_edited"))

	def test_a_draft_gets_the_letter_of_its_changed_state_without_anything_written(self):
		draft = frappe.get_doc(
			"Dunning", api.make_dunning(overdue(language="de").name, [], self.letter_level())
		)
		values = draft.as_dict()
		values["posting_date"] = data.days(-1)
		found = dunning_levels.render_unsaved_letter(frappe.as_json(values))
		self.assertNotEqual(getdate(found["payment_deadline"]), getdate(draft.payment_deadline))
		self.assertIn(frappe.utils.formatdate(found["payment_deadline"]), found["body_text"])
		self.assertEqual(
			found["letter_fingerprint"],
			dunning_levels._fingerprint(
				frappe._dict(body_text=found["body_text"], closing_text=found["closing_text"])
			),
		)
		self.assertEqual(frappe.db.get_value("Dunning", draft.name, "posting_date"), data.days(0))


class FirstSaveTest(data.SiteTestCase):
	def test_an_edit_made_before_the_first_save_is_kept_and_recognised_from_then_on(self):
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		series()
		name = level("Muster-Mahnung", 2, spread=9, fee=40, wait=15, kind=levels.BUSINESS)
		frappe.get_doc("Dunning Type", name).update(
			{
				"dunning_letter_text": [
					{
						"language": "de",
						"is_default_language": 1,
						"body_text": "<p>Bitte zahlen Sie" + germany.CHARGES_DE + ".</p>",
					}
				]
			}
		).save()
		invoice = overdue(due=-60, language="de")
		untouched = create_dunning(invoice.name)
		dunning_levels._use_type(untouched, name)
		untouched.insert()
		self.assertNotIn("Muster-Zusatz", untouched.body_text)
		edited = create_dunning(overdue(due=-60, language="de").name)
		dunning_levels._use_type(edited, name)
		edited.body_text = (edited.body_text or "") + "<p>Muster-Zusatz vor dem Speichern.</p>"
		edited.insert()
		self.assertIn("Muster-Zusatz vor dem Speichern", edited.body_text)
		edited.update({"without_charges": 1, "waiver_reason": "Kulanz nach Rücksprache"})
		edited.save()
		self.assertIn("Muster-Zusatz vor dem Speichern", edited.body_text)
		self.assertTrue(edited.letter_outdated)


class DeskTest(data.SiteTestCase):
	def test_one_dunning_is_named_in_the_singular_and_a_date_is_formatted_for_the_user(self):
		reminder = level("Muster-Erinnerung", 1)
		case = {"sales_invoice": overdue().name, "payment_schedules": [], "dunning_type": reminder}
		result = dunning_levels.create_due_dunnings(data.COMPANY, [case])
		self.assertEqual(result["message"], levels.CREATED_ONE)
		with self.assertRaises(DunningRefused) as raised:
			dunning_levels.create_due_dunnings(data.COMPANY, [case], data.days(1))
		self.assertIn(frappe.utils.formatdate(data.days(1)), str(raised.exception))
		with (
			mock.patch.object(frappe.utils, "formatdate", return_value="Muster-Datum"),
			self.assertRaises(DunningRefused) as again,
		):
			dunning_levels.create_due_dunnings(data.COMPANY, [case], data.days(1))
		self.assertIn("Muster-Datum", str(again.exception))

	def test_a_default_type_without_a_level_is_a_finding_and_loading_the_levels_can_take_the_default(self):
		old = frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": "Muster-Alt",
				"company": data.COMPANY,
				"is_default": 1,
				"cost_center": frappe.db.get_value("Company", data.COMPANY, "cost_center"),
			}
		).insert()
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		found = [finding.values for finding in checks.findings() if finding.code == DEFAULT_WITHOUT_LEVEL]
		self.assertEqual(found, [(data.COMPANY, old.name)])
		other = frappe.db.get_value("Dunning Type", {"name": ("in", names), "dunning_level": 2}, "name")
		frappe.db.set_value("Dunning Type", other, "is_default", 1)
		dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"), take_default=1)
		self.assertEqual(frappe.db.get_value("Dunning Type", old.name, "is_default"), 0)
		self.assertEqual(frappe.db.count("Dunning Type", {"company": data.COMPANY, "is_default": 1}), 1)
		first = frappe.db.get_value("Dunning Type", {"name": ("in", names), "dunning_level": 1}, "name")
		self.assertEqual(frappe.db.get_value("Dunning Type", first, "is_default"), 1)
		self.assertEqual(
			[finding for finding in checks.findings() if finding.code == DEFAULT_WITHOUT_LEVEL], []
		)

	def test_reloading_names_what_was_created_and_what_was_left_and_can_reset_one_language(self):
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		first = frappe.db.get_value("Dunning Type", {"name": ("in", names), "dunning_level": 1}, "name")
		doc = frappe.get_doc("Dunning Type", first)
		english = next(row for row in doc.dunning_letter_text if row.language == "en")
		german = next(row for row in doc.dunning_letter_text if row.language == "de")
		english.body_text = german.body_text
		doc.save()
		found = [finding.values for finding in checks.findings() if finding.code == SAME_WORDS]
		self.assertEqual(found, [(first, "en", "de")])
		frappe.clear_messages()
		dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		said = " ".join(str(message) for message in frappe.get_message_log())
		self.assertIn(first, said)
		self.assertIn(levels.LEFT_UNCHANGED.split("{")[0].strip(), said)
		dunning_levels.load_german_presets(
			data.COMPANY, data.account("Zinserträge"), reset_languages=json.dumps(["en"])
		)
		reset = next(
			row for row in frappe.get_doc("Dunning Type", first).dunning_letter_text if row.language == "en"
		)
		self.assertIn("Dear Sir or Madam", reset.body_text)
		self.assertEqual([finding for finding in checks.findings() if finding.code == SAME_WORDS], [])

	def test_languages_are_named_and_the_example_deadline_lies_ahead(self):
		choice = dunning_levels.takeover_choice(data.COMPANY)
		self.assertIn({"value": "de", "label": "Deutsch"}, choice["languages"])
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		first = frappe.db.get_value("Dunning Type", {"name": ("in", names), "dunning_level": 1}, "name")
		previews = {row["language"]: row for row in dunning_levels.preview_letter_texts(first)}
		self.assertEqual(previews["de"]["language_name"], "Deutsch")
		self.assertIn(frappe.utils.formatdate(data.days(14)), previews["de"]["body"])

	def test_the_letter_texts_of_a_level_are_previewed_with_example_values(self):
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		first = frappe.db.get_value("Dunning Type", {"name": ("in", names), "dunning_level": 1}, "name")
		previews = {row["language"]: row for row in dunning_levels.preview_letter_texts(first)}
		self.assertEqual(previews["de"]["title"], "Zahlungserinnerung")
		self.assertIn("Sehr geehrte Damen und Herren", previews["de"]["body"])
		self.assertNotIn("{{", previews["de"]["body"] + previews["en"]["body"])
		self.assertIn("Kind regards", previews["en"]["closing"])

	def test_the_forms_show_what_a_level_uses_and_the_successor(self):
		rate = frappe.get_meta("Dunning Type").get_field("rate_of_interest")
		self.assertEqual((rate.depends_on, rate.in_list_view), ("eval:!doc.dunning_level", 0))
		self.assertEqual(frappe.get_meta("Dunning").get_field("superseded_by").hidden, 0)
		self.assertEqual(frappe.get_meta("Dunning").get_field("customer_kind").fieldtype, "Select")

	def test_the_takeover_gaps_are_one_line_of_the_migrate_output(self):
		with (
			mock.patch.object(checks, "takeover_gaps", return_value=[(data.COMPANY, 1, "level")] * 4),
			mock.patch("builtins.print") as printed,
		):
			checks.print_takeover_gaps()
		self.assertEqual(printed.call_count, 1)

	def test_a_draft_of_one_instalment_does_not_hold_back_the_case_of_another(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		reminder = level("Muster-Erinnerung", 1)
		letter = level("Muster-Mahnung", 2, wait=15)
		invoice = overdue(due=(-60, -40))
		first, second = (row.name for row in invoice.payment_schedule)
		by_hand(invoice.name, reminder, posting=-30, rows=[first], submit=True)
		api.make_dunning(invoice.name, [first], letter, posting_date=data.days(-1))
		_columns, rows, _page = report.execute({"company": data.COMPANY})
		states = {
			tuple(json.loads(row["payment_schedules"])): row
			for row in rows
			if row["sales_invoice"] == invoice.name
		}
		self.assertTrue(states[(first,)]["draft"])
		self.assertFalse(states[(second,)].get("draft"))
		self.assertTrue(states[(second,)].get("due"))

	def test_an_older_draft_is_held_and_never_submitted_with_its_old_date(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue(due=-40)
		draft = api.make_dunning(invoice.name, [], reminder, posting_date=data.days(-10))
		_columns, rows, _page = report.execute({"company": data.COMPANY})
		(row,) = [row for row in rows if row["sales_invoice"] == invoice.name]
		self.assertFalse(row.get("due"))
		self.assertIn(frappe.utils.formatdate(data.days(-10)), row["state"])
		case = {"sales_invoice": invoice.name, "payment_schedules": [], "dunning_type": reminder}
		result = dunning_levels.create_due_dunnings(data.COMPANY, [case], take_drafts=1)
		self.assertEqual(
			(result["created"], [row[1] for row in result["failed"]]), ([], [levels.DRAFT_OLD_CODE])
		)
		self.assertEqual(frappe.db.get_value("Dunning", draft, "docstatus"), 0)

	def test_a_draft_of_the_report_date_shows_its_figures_for_the_confirmation(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue()
		draft = api.make_dunning(invoice.name, [], reminder)
		_columns, rows, _page = report.execute({"company": data.COMPANY})
		(row,) = [row for row in rows if row["sales_invoice"] == invoice.name]
		self.assertEqual(row["grand_total"], flt(frappe.db.get_value("Dunning", draft, "grand_total")))
		self.assertEqual(row["draft_date"], data.days(0))

	def test_a_draft_on_the_same_day_is_shown_and_taken_over_only_when_asked(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue()
		draft = api.make_dunning(invoice.name, [], reminder)
		_columns, rows, _page = report.execute({"company": data.COMPANY})
		(row,) = [row for row in rows if row["sales_invoice"] == invoice.name]
		self.assertEqual(row["draft"], draft)
		self.assertIn(draft, row["state"])
		case = {"sales_invoice": invoice.name, "payment_schedules": [], "dunning_type": reminder}
		refused = dunning_levels.create_due_dunnings(data.COMPANY, [case])
		self.assertEqual(
			([], [levels.DRAFT_CODE]), (refused["created"], [row[1] for row in refused["failed"]])
		)
		self.assertEqual(frappe.db.get_value("Dunning", draft, "docstatus"), 0)
		taken = dunning_levels.create_due_dunnings(data.COMPANY, [case], take_drafts=1)
		self.assertEqual(taken["created"], [draft])
		self.assertEqual(frappe.db.get_value("Dunning", draft, "docstatus"), 1)

	def test_a_hand_edited_draft_is_never_submitted_from_the_report(self):
		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue()
		draft = frappe.get_doc("Dunning", api.make_dunning(invoice.name, [], reminder))
		draft.body_text = (draft.body_text or "") + "<p>Muster-Zusatz von Hand.</p>"
		draft.save()
		case = {"sales_invoice": invoice.name, "payment_schedules": [], "dunning_type": reminder}
		result = dunning_levels.create_due_dunnings(data.COMPANY, [case], take_drafts=1)
		self.assertEqual(result["created"], [])
		self.assertEqual([row[1] for row in result["failed"]], [levels.DRAFT_EDITED_CODE])
		self.assertEqual(frappe.db.get_value("Dunning", draft.name, "docstatus"), 0)

	def test_the_report_shows_what_creation_would_refuse_instead_of_figures(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue()
		api.make_dunning(invoice.name, [], reminder, posting_date=data.days(-1))
		_columns, rows, _page = report.execute({"company": data.COMPANY})
		(row,) = [row for row in rows if row["sales_invoice"] == invoice.name]
		self.assertTrue(row["draft"])
		self.assertIn(row["draft"], row["state"])
		_columns, later, _page = report.execute({"company": data.COMPANY, "date": data.days(1)})
		self.assertFalse([row for row in later if row.get("due")])

	def test_the_report_names_its_pages_and_previews_a_page_with_a_bounded_number_of_queries(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		level("Muster-Erinnerung", 1)
		for _index in range(3):
			overdue()
		with mock.patch.object(report, "PAGE_SIZE", 2):
			result = report.execute({"company": data.COMPANY, "page": 1})
			count, _found = queries(lambda: report.execute({"company": data.COMPANY, "page": 2}))
		self.assertIn("1", result[2])
		self.assertLessEqual(count, report.QUERIES_PER_PREVIEW * 2 + 40, f"{count} queries for a page of 2")


class PrintFormatTest(data.SiteTestCase):
	def test_a_company_with_levels_whose_letters_would_print_the_internal_name_is_a_finding(self):
		level("Muster-Erinnerung", 1)

		def found():
			return [finding.values for finding in checks.findings() if finding.code == INTERNAL_NAME_PRINTED]

		for default in (None, "Standard", "Dunning Letter"):
			with (
				self.subTest(default=default),
				mock.patch.object(checks, "default_print_format", return_value=default),
			):
				self.assertEqual(found(), [(data.COMPANY, default or "Standard")])
		with mock.patch.object(checks, "default_print_format", return_value="Muster-Mahnbrief"):
			self.assertEqual(found(), [])


class SalutationTest(data.SiteTestCase):
	def test_a_draft_whose_customer_becomes_a_consumer_gets_the_salutation_of_a_consumer(self):
		dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		reminder = frappe.db.get_value("Dunning Type", {"company": data.COMPANY, "dunning_level": 1}, "name")
		draft = by_hand(overdue(due=-40, language="de").name, reminder)
		self.assertIn("Sehr geehrte Damen und Herren", draft.body_text)
		frappe.db.set_value("Customer", data.CUSTOMER, "consumer", 1)
		draft.save()
		self.assertIn("Guten Tag", draft.body_text)

	def test_a_name_with_markup_prints_as_text(self):
		dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		reminder = frappe.db.get_value("Dunning Type", {"company": data.COMPANY, "dunning_level": 1}, "name")
		frappe.db.set_value("Customer", data.CONSUMER, "customer_name", "Erika <b>Muster</b>")
		draft = by_hand(overdue(due=-40, language="de", customer=data.CONSUMER).name, reminder)
		self.assertIn("Erika &lt;b&gt;Muster&lt;/b&gt;", draft.body_text)


class LetterTitleTest(data.SiteTestCase):
	def test_the_title_of_the_letter_text_in_the_language_of_the_dunning_is_stored_and_previewed(self):
		name = level(
			"Muster-Erinnerung",
			1,
			dunning_letter_text=[
				{
					"language": "de",
					"is_default_language": 1,
					"letter_title": "Zahlungserinnerung",
					"body_text": "<p>Guten Tag,</p>",
				},
				{
					"language": "en",
					"letter_title": "Payment Reminder",
					"body_text": "<p>Dear Sir or Madam,</p>",
				},
			],
		)
		invoice = overdue(language="de")
		self.assertEqual(api.preview_dunning(invoice.name, [], name)["letter_title"], "Zahlungserinnerung")
		german = by_hand(invoice.name, name)
		self.assertEqual((german.letter_title, german.body_text), ("Zahlungserinnerung", "<p>Guten Tag,</p>"))
		from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

		english = create_dunning(invoice.name)
		dunning_levels._use_type(english, name)
		english.language = "en"
		english.insert()
		self.assertEqual(english.letter_title, "Payment Reminder")


class PrintLevelsTest(data.SiteTestCase):
	def test_the_days_to_pay_of_the_print_app_stay_where_they_end_before_the_next_level_is_due(self):
		first, second = (
			next(level for level in germany.LEVELS if level.number == number) for number in (1, 2)
		)
		for days, expected in (
			(second.wait_days - 1, second.wait_days - 1),
			(second.wait_days, first.payment_days),
		):
			with self.subTest(days=days):
				kept = {1: frappe._dict(days_to_pay=days, text="")}
				with mock.patch.object(dunning_levels, "_print_levels", return_value=kept):
					names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
				self.assertEqual(
					frappe.db.get_value(
						"Dunning Type", {"name": ("in", names), "dunning_level": 1}, "payment_days"
					),
					expected,
				)
				for name in names:
					frappe.delete_doc("Dunning Type", name, force=True)


class TakeOverTest(IntegrationTestCase):
	"""What the print app's settings held for the dunning levels and the base rate, read from tables built as the print
	app has them; the class makes them, so it commits and cleans up."""

	LEVELS = "tabBusiness Document Dunning Level"
	SETTINGS = "tabBusiness Document Settings"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		data.make()
		frappe.db.sql_ddl(
			f"create table if not exists `{cls.LEVELS}` (name varchar(140) primary key, parent varchar(140), "
			"parenttype varchar(140), parentfield varchar(140), level int, title varchar(140), days_to_pay int, "
			"text text)"
		)
		frappe.db.sql_ddl(
			f"create table if not exists `{cls.SETTINGS}` (name varchar(140) primary key, "
			"base_rate_auto_update int(1) default 0)"
		)

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.db.sql_ddl(f"drop table if exists `{cls.LEVELS}`")
		frappe.db.sql_ddl(f"drop table if exists `{cls.SETTINGS}`")
		super().tearDownClass()

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.rollback)

	def row(self, level, title="", days=0, text=""):
		frappe.db.sql(
			f"insert into `{self.LEVELS}` values (%s, %s, 'Business Document Settings', 'dunning_levels', %s, %s, %s, %s)",  # noqa: S608 -- the table of the test
			(f"{data.COMPANY}-{level}", data.COMPANY, level, title, days, text),
		)

	def gaps(self):
		return sorted(finding.values for finding in checks.findings() if finding.code == NOT_CARRIED_OVER)

	def test_titles_texts_days_and_a_final_level_are_carried_over_and_what_is_not_is_listed(self):
		self.row(
			1, "Erste Erinnerung", 10, "Bitte zahlen Sie bis {deadline}. {{ frappe.session.user }} {% if 1 %}"
		)
		self.row(2, "Mahnung", 20, "")
		self.row(4, "Allerletzte Mahnung")
		frappe.db.set_single_value("System Settings", "language", "de")
		self.assertEqual(
			dunning_levels.german_level_titles(data.COMPANY)[-2:],
			["Mahnstufe 4", "Mahnstufe 4 (Verbraucher)"],
		)
		self.assertEqual(
			self.gaps(),
			[(data.COMPANY, 1, "level"), (data.COMPANY, 2, "level"), (data.COMPANY, 4, "level")],
		)
		names = dunning_levels.load_german_presets(data.COMPANY, data.account("Zinserträge"))
		first = frappe.get_doc("Dunning Type", {"name": ("in", names), "dunning_level": 1})
		self.assertEqual(first.payment_days, 10)
		self.assertEqual(
			sorted((row.language, row.letter_title) for row in first.dunning_letter_text),
			[("de", "Erste Erinnerung"), ("en", "Payment Reminder")],
		)
		texts = {row.language: row.body_text for row in first.dunning_letter_text}
		self.assertIn("Bitte zahlen Sie bis", texts["de"])
		self.assertNotIn("Bitte zahlen Sie bis", texts["en"])
		notes = " ".join(str(message) for message in frappe.get_message_log())
		self.assertIn("Erste Erinnerung", notes)
		for row in first.dunning_letter_text:
			rest = row.body_text.split("</p>", 1)[1]
			self.assertTrue(rest.startswith(germany.EMPTY_LINE + "<p>"), row.body_text)
			self.assertTrue(row.closing_text.startswith(germany.EMPTY_LINE), row.closing_text)
		invoice = overdue(due=-40)
		reminder = by_hand(invoice.name, first.name)
		self.assertIn("{{ frappe.session.user }} {% if 1 %}", frappe.utils.strip_html(reminder.body_text))
		self.assertIn(frappe.utils.formatdate(reminder.payment_deadline), reminder.body_text)
		second = frappe.get_doc(
			"Dunning Type", {"name": ("in", names), "dunning_level": 2, "customer_kind": levels.BUSINESS}
		)
		self.assertEqual(
			sorted((row.language, row.letter_title) for row in second.dunning_letter_text),
			[("de", "Mahnung"), ("en", "Reminder")],
		)
		final = frappe.get_all(
			"Dunning Type",
			filters={"name": ("in", names), "dunning_level": 4},
			fields=["name", "customer_kind", "wait_days", "dunning_fee"],
			order_by="customer_kind",
		)
		self.assertEqual(
			[(row.customer_kind, row.wait_days, flt(row.dunning_fee)) for row in final],
			[(levels.BUSINESS, 15, 40), (levels.CONSUMER, 15, 0)],
		)
		self.assertEqual(
			sorted(
				(row.language, row.letter_title)
				for row in frappe.get_doc("Dunning Type", final[0].name).dunning_letter_text
			),
			[("de", "Allerletzte Mahnung"), ("en", "Final Reminder")],
		)
		self.assertEqual(self.gaps(), [(data.COMPANY, 2, "days to pay")])

	def test_a_site_that_fetched_the_base_rate_automatically_keeps_doing_so(self):
		frappe.db.set_value("Reference Interest Rate", api.GERMAN_BASE_RATE, "automatic_retrieval", 0)
		frappe.db.sql(f"insert into `{self.SETTINGS}` values (%s, 1)", (data.COMPANY,))  # noqa: S608 -- the table of the test
		install.take_over_print_settings()
		self.assertEqual(
			frappe.db.get_value("Reference Interest Rate", api.GERMAN_BASE_RATE, "automatic_retrieval"), 1
		)


class ReportTest(data.SiteTestCase):
	def test_the_report_shows_the_claims_and_makes_submitted_dunnings_on_its_date(self):
		from forderungsbote.forderungsbote.report.due_reminders import due_reminders as report

		reminder = level("Muster-Erinnerung", 1)
		invoice = overdue(due=-10)
		_columns, rows, _page = report.execute({"company": data.COMPANY, "date": data.days(-1)})
		(row,) = [row for row in rows if row["sales_invoice"] == invoice.name]
		self.assertEqual(
			(row["dunning_type"], row["payment_deadline"], row["grand_total"]),
			(reminder, data.days(13), 1000),
		)
		cases = [
			{
				"sales_invoice": invoice.name,
				"payment_schedules": [],
				"dunning_type": reminder,
				"outstanding": 1000,
				"level_reached": 0,
			},
			{"sales_invoice": invoice.name, "payment_schedules": [], "dunning_type": "Muster-Unbekannt"},
		]
		result = dunning_levels.create_due_dunnings(data.COMPANY, cases, data.days(-1))
		(created,) = result["created"]
		self.assertEqual(
			frappe.db.get_value("Dunning", created, ["docstatus", "posting_date"]), (1, data.days(-1))
		)
		self.assertEqual(len(result["failed"]), 1)
		with self.assertRaises(DunningRefused):
			dunning_levels.create_due_dunnings(data.COMPANY, cases, data.days(1))
		self.assertEqual(report.execute({})[1], [])
