"""Reference interest rates on a site: the preset of the German base rate, what a series accepts, the functions other
apps call (docs/en/schnittstellen.md), the daily retrieval and "Fetch Now" with a provider that answers from the copy
of the Bundesbank series in fixtures/, the warnings, and the one request of the HTTP module. Nothing here goes to the
network, and every date is counted from today."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from forderungsbote import api, install, interest, rates, reference_rates
from forderungsbote.presets import bundesbank, germany
from forderungsbote.rates import Rate, Result, Unreachable, Unreadable, http
from forderungsbote.tests import data

D = Decimal
SERIES = "Muster-Referenzzins"
SERIES_TEXT = (Path(__file__).parent / "fixtures" / "bundesbank_basiszinssatz_zeitreihe.csv").read_text(
	encoding="utf-8"
)


def setUpModule():
	data.make()


def make_series(values=((-400, "1.50"), (-100, "2.00")), **fields):
	"""A series of the test with values valid from so many days before today."""
	return frappe.get_doc(
		{
			"doctype": "Reference Interest Rate",
			"title": SERIES,
			"values": [{"valid_from": data.days(day), "rate": float(rate)} for day, rate in values],
			"valid_until": data.days(400),
			**fields,
		}
	).insert()


class PresetTest(data.SiteTestCase):
	def test_the_german_base_rate_is_installed_with_the_shipped_values(self):
		doc = frappe.get_doc("Reference Interest Rate", api.GERMAN_BASE_RATE)
		self.assertEqual(
			(
				doc.country,
				doc.issuer,
				doc.provider,
				doc.series_key,
				doc.day_count_convention,
				doc.automatic_retrieval,
			),
			(
				"Germany",
				"Deutsche Bundesbank",
				"Deutsche Bundesbank",
				bundesbank.SERIES_KEY,
				interest.ACTUAL_365,
				0,
			),
		)
		held = {(row.valid_from, row.rate) for row in reference_rates.stored(api.GERMAN_BASE_RATE)}
		self.assertLessEqual({(row.valid_from, row.rate) for row in germany.PUBLISHED}, held)

	def test_a_migrate_adds_a_shipped_value_that_was_removed_and_keeps_a_changed_one(self):
		doc = frappe.get_doc("Reference Interest Rate", api.GERMAN_BASE_RATE)
		doc.values = [row for row in doc.values if str(row.valid_from) != "2027-01-01"]
		doc.values[0].rate = 9.99
		doc.save()
		reference_rates.ensure_presets()
		values = dict(api.reference_rates(api.GERMAN_BASE_RATE))
		self.assertEqual(values[germany.PUBLISHED[-1].valid_from], D("2.02"))
		self.assertEqual(values[germany.PUBLISHED[0].valid_from], D("9.99"))

	def test_the_retrieval_is_a_daily_job(self):
		self.assertEqual(
			frappe.db.get_value(
				"Scheduled Job Type", {"method": "forderungsbote.reference_rates.daily"}, "frequency"
			),
			"Daily",
		)


class SeriesTest(data.SiteTestCase):
	def test_values_are_kept_by_date_and_a_date_only_once(self):
		doc = make_series(values=((-100, "2.00"), (-400, "1.50")))
		self.assertEqual([row.rate for row in doc.values], [1.5, 2.0])
		doc.append("values", {"valid_from": data.days(-100), "rate": 3})
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_only_a_registered_provider_and_a_retrieval_with_a_series_key(self):
		self.assertRaises(frappe.ValidationError, make_series, provider="Muster-Anbieter")
		self.assertRaises(
			frappe.ValidationError, make_series, provider="Deutsche Bundesbank", automatic_retrieval=1
		)
		self.assertEqual(reference_rates.provider_names(), ["Deutsche Bundesbank"])


class InterfaceTest(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		make_series()

	def test_the_values_and_the_rate_of_a_day(self):
		self.assertEqual(
			api.reference_rates(SERIES), [(data.days(-400), D("1.5")), (data.days(-100), D("2"))]
		)
		self.assertEqual(api.reference_rate_on(SERIES, data.days(-101)), D("1.5"))
		self.assertEqual(api.reference_rate_on(SERIES, data.days(0)), D("2"))
		self.assertIsNone(api.reference_rate_on(SERIES, data.days(-401)))
		self.assertEqual(api.reference_rates("Muster-Unbekannt"), [])

	def test_default_interest_is_split_at_the_change_of_the_rate(self):
		found = api.default_interest(D(365), data.days(-101), data.days(-99), SERIES, D(9))
		self.assertEqual(
			[(period["from_date"], period["to_date"], period["days"], period["rate"]) for period in found],
			[
				(data.days(-101), data.days(-101), 1, D("10.5")),
				(data.days(-100), data.days(-99), 2, D("11")),
			],
		)
		self.assertEqual(found[1]["amount"], D(365) * D(11) * 2 / 100 / 365)

	def test_default_interest_follows_the_convention_of_the_series_unless_another_is_named(self):
		frappe.db.set_value("Reference Interest Rate", SERIES, "day_count_convention", interest.ACTUAL_360)
		(period,) = api.default_interest(D(360), data.days(-10), data.days(-10), SERIES, D(0))
		self.assertEqual(period["amount"], D(2) / 100)
		(period,) = api.default_interest(
			D(365), data.days(-10), data.days(-10), SERIES, D(0), interest.ACTUAL_365
		)
		self.assertEqual(period["amount"], D(2) / 100)

	def test_without_the_rate_of_every_day_there_is_no_interest(self):
		self.assertIsNone(api.default_interest(D(100), data.days(-500), data.days(-1), SERIES, D(9)))
		self.assertIsNone(
			api.default_interest(D(100), data.days(-5), data.days(-1), "Muster-Unbekannt", D(9))
		)
		self.assertEqual(api.default_interest(D(100), data.days(-1), data.days(-2), SERIES, D(9)), [])

	def test_the_german_base_rate_is_not_known_after_the_half_year_of_its_newest_value(self):
		newest = max(row.valid_from for row in reference_rates.stored(api.GERMAN_BASE_RATE))
		end = bundesbank.known_until(reference_rates.stored(api.GERMAN_BASE_RATE))
		self.assertIsNotNone(api.default_interest(D(100), newest, end, api.GERMAN_BASE_RATE, D(9)))
		self.assertIsNone(
			api.default_interest(D(100), newest, end + timedelta(days=1), api.GERMAN_BASE_RATE, D(9))
		)


class LimitTest(data.SiteTestCase):
	def test_a_series_without_a_provider_is_known_up_to_valid_until_or_the_end_of_the_half_year_of_its_newest_value(
		self,
	):
		make_series(values=((-400, "2.00"),), valid_until=data.days(-300))
		self.assertIsNone(api.default_interest(D(100), data.days(-310), data.days(-299), SERIES, D(9)))
		self.assertIsNotNone(api.default_interest(D(100), data.days(-310), data.days(-300), SERIES, D(9)))
		frappe.db.set_value("Reference Interest Rate", SERIES, "valid_until", None)
		end = rates.half_year_end(data.days(-400))
		self.assertIsNotNone(api.default_interest(D(100), data.days(-400), end, SERIES, D(9)))
		self.assertIsNone(
			api.default_interest(D(100), data.days(-400), end + timedelta(days=1), SERIES, D(9))
		)
		self.assertTrue(any("only up to" in warning for warning in api.reference_rate_warnings(SERIES)))

	def test_the_preset_warns_while_its_retrieval_is_switched_off(self):
		warnings = api.reference_rate_warnings(api.GERMAN_BASE_RATE)
		self.assertTrue(any("switched off" in warning for warning in warnings))


class TakeOverBaseRatesTest(IntegrationTestCase):
	"""Installing takes over the base rates entered by hand in the print app's settings. The table is made for the
	test as the print app has it, so the class commits and cleans up."""

	TABLE = "tabBusiness Document Base Rate"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.db.sql_ddl(
			f"create table if not exists `{cls.TABLE}` (name varchar(140) primary key, parent varchar(140), "
			"valid_from date, rate decimal(21,9))"
		)

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.db.sql_ddl(f"drop table if exists `{cls.TABLE}`")
		super().tearDownClass()

	def test_plausible_half_years_the_series_lacks_are_added_and_conflicts_left_out(self):
		"""Into a series of the test that no preset adds to, so that the dates stay free of shipped values."""
		frappe.get_doc(
			{
				"doctype": "Reference Interest Rate",
				"title": SERIES,
				"values": [{"valid_from": date(2010, 1, 1), "rate": 0.12}],
			}
		).insert()
		rows = (
			("r1", data.COMPANY, "2011-07-01", 2.5),
			("r2", data.OTHER_COMPANY, "2011-07-01", 2.5),
			("r3", data.COMPANY, "2012-01-01", 2.5),
			("r4", data.OTHER_COMPANY, "2012-01-01", 2.75),
			("r5", data.COMPANY, "2012-03-01", 2.5),
			("r6", data.COMPANY, "2010-01-01", 3.0),
		)
		for row in rows:
			frappe.db.sql(f"insert into `{self.TABLE}` values (%s, %s, %s, %s)", row)  # noqa: S608 -- the table of the test
		install.take_over_base_rates(SERIES)
		values = dict(api.reference_rates(SERIES))
		self.assertEqual(values, {date(2010, 1, 1): D("0.12"), date(2011, 7, 1): D("2.5")})


class Answering:
	"""A provider named Deutsche Bundesbank that answers with given values and the rules of the Bundesbank."""

	name = bundesbank.Provider.name
	decide = staticmethod(bundesbank.decide)
	missing = staticmethod(bundesbank.missing)
	known_until = staticmethod(bundesbank.known_until)

	def __init__(self, answer):
		self.answer, self.calls = answer, 0

	def read(self, series_key):
		self.calls += 1
		if isinstance(self.answer, Exception):
			raise self.answer
		return self.answer


def half_years(count: int) -> tuple[Rate, ...]:
	"""The half-years of a series up to the one after today, the newest at 2 %, the others at 1 %."""
	start = bundesbank.following(bundesbank._half_year(data.days(0)))
	found = [start]
	while len(found) < count:
		previous = found[-1]
		found.append(date(previous.year, 1, 1) if previous.month == 7 else date(previous.year - 1, 7, 1))
	return tuple(Rate(day, D("2.00") if day == start else D("1.00")) for day in sorted(found))


class RetrievalTest(data.SiteTestCase):
	def setUp(self):
		super().setUp()
		self.rows = half_years(6)
		self.series = make_series(
			values=(),
			provider=bundesbank.Provider.name,
			series_key=bundesbank.SERIES_KEY,
			automatic_retrieval=1,
		)
		self.series.values = []
		for row in self.rows[:-1]:
			self.series.append("values", {"valid_from": row.valid_from, "rate": float(row.rate)})
		self.series.save()

	def providers(self, provider):
		return mock.patch.object(reference_rates, "providers", return_value={provider.name: provider})

	def test_the_daily_job_appends_the_new_half_year_and_notes_the_check(self):
		provider = Answering(self.rows)
		with self.providers(provider):
			reference_rates.daily()
		self.assertEqual(provider.calls, 1)
		self.assertEqual(api.reference_rates(SERIES)[-1], (self.rows[-1].valid_from, D("2")))
		self.assertTrue(frappe.db.get_value("Reference Interest Rate", SERIES, "last_successful_check"))

	def test_a_contradicting_answer_changes_nothing_and_is_logged(self):
		contradicting = tuple(Rate(row.valid_from, D("3.33")) for row in self.rows)
		with self.providers(Answering(contradicting)):
			answer = reference_rates.fetch_now(SERIES)
		self.assertEqual(answer["result"], Result.REFUSED)
		self.assertEqual(len(api.reference_rates(SERIES)), len(self.rows) - 1)
		self.assertTrue(frappe.db.exists("Error Log", {"reference_name": SERIES}))

	def test_fetch_now_says_what_happened(self):
		with self.providers(Answering(self.rows)):
			added = reference_rates.fetch_now(SERIES)
			again = reference_rates.fetch_now(SERIES)
		self.assertEqual(added["result"], Result.ADDED)
		self.assertIn("Deutsche Bundesbank", added["message"])
		self.assertEqual(again["result"], Result.NOTHING_NEW)

	def test_an_unreachable_or_unreadable_source_changes_nothing(self):
		for answer, result in (
			(Unreachable("HTTP 503"), "unreachable"),
			(Unreadable("{0}", "x"), Result.REFUSED),
		):
			with self.subTest(result=result), self.providers(Answering(answer)):
				self.assertEqual(reference_rates.fetch_now(SERIES)["result"], result)
		self.assertEqual(len(api.reference_rates(SERIES)), len(self.rows) - 1)

	def test_fetch_now_works_while_the_daily_retrieval_is_off_and_the_daily_job_leaves_the_series_alone(self):
		"""A person pressing Fetch Now consents to the one request; the scheduled job asks only where the automatic
		retrieval is on."""
		frappe.db.set_value("Reference Interest Rate", SERIES, "automatic_retrieval", 0)
		provider = Answering(self.rows)
		with self.providers(provider):
			reference_rates.daily()
			self.assertEqual(provider.calls, 0)
			self.assertEqual(reference_rates.fetch_now(SERIES)["result"], Result.ADDED)
		self.assertEqual(provider.calls, 1)

	def test_the_warnings_name_an_overdue_retrieval_until_it_succeeds(self):
		frappe.db.set_value(
			"Reference Interest Rate", SERIES, "creation", add_to_date(now_datetime(), days=-30)
		)
		frappe.db.delete("Version", {"ref_doctype": "Reference Interest Rate", "docname": SERIES})
		warnings = api.reference_rate_warnings(SERIES)
		self.assertTrue(any("no retrieval has succeeded" in warning for warning in warnings))
		frappe.db.set_value("Reference Interest Rate", SERIES, "last_successful_check", now_datetime())
		self.assertFalse(
			any("no retrieval has succeeded" in warning for warning in api.reference_rate_warnings(SERIES))
		)

	def test_a_series_without_a_value_for_today_says_so(self):
		frappe.db.delete("Reference Interest Rate Value", {"parent": SERIES})
		self.assertTrue(any("covers" in warning for warning in api.reference_rate_warnings(SERIES)))
		self.assertEqual(api.reference_rate_warnings("Muster-Unbekannt"), [])


class HttpTest(data.SiteTestCase):
	def response(self, status=200, chunks=(b"",)):
		answer = mock.MagicMock()
		answer.__enter__.return_value = SimpleNamespace(
			status_code=status, iter_content=lambda chunk_size: iter(chunks)
		)
		return answer

	def test_one_get_without_redirects_returns_the_text(self):
		with mock.patch("requests.get", return_value=self.response(chunks=(SERIES_TEXT.encode(),))) as get:
			self.assertEqual(http.get_text(bundesbank.SERIES_SOURCE), SERIES_TEXT.lstrip("﻿"))
		self.assertEqual(get.call_args.kwargs["allow_redirects"], False)

	def test_an_answer_that_is_no_success_too_large_or_no_text_is_unreachable(self):
		for response in (
			self.response(status=302),
			self.response(chunks=(b"x" * (http.MAX_BYTES + 1),)),
			self.response(chunks=(b"\xff\xfe\xfa",)),
		):
			with self.subTest(response=response), mock.patch("requests.get", return_value=response):
				self.assertRaises(Unreachable, http.get_text, bundesbank.SERIES_SOURCE)

	def test_a_failed_connection_is_unreachable(self):
		import requests

		with mock.patch("requests.get", side_effect=requests.ConnectionError("refused")):
			self.assertRaises(Unreachable, http.get_text, bundesbank.SERIES_SOURCE)
