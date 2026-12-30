"""The German preset without a bench: the series of the base rate with its provider and shipped history, and the rule
for the start of default it registers."""

from unittest import TestCase

from forderungsbote import claim, levels
from forderungsbote.presets import bundesbank, germany


class GermanPresetTest(TestCase):
	def test_the_preset_registers_the_base_rate_and_the_rule_of_the_thirty_days(self):
		self.assertEqual(germany.PRESET.series, (germany.BASE_RATE,))
		self.assertEqual(germany.PRESET.rules, (germany.REMINDER_OR_30_DAYS,))
		self.assertNotIn(germany.REMINDER_OR_30_DAYS, claim.BUILT_IN)

	def test_the_base_rate_is_read_from_the_bundesbank_and_counts_actual_days(self):
		series = germany.BASE_RATE
		self.assertEqual(
			(
				series.title,
				series.country,
				series.provider,
				series.series_key,
				series.day_count,
				series.source,
			),
			(
				"Basiszinssatz § 247 BGB",
				"Germany",
				bundesbank.Provider.name,
				bundesbank.SERIES_KEY,
				"Actual/365",
				bundesbank.SERIES_SOURCE,
			),
		)
		self.assertEqual(series.values, germany.PUBLISHED)


class GermanLevelsTest(TestCase):
	def test_the_levels_follow_the_agreed_scheme(self):
		from forderungsbote import levels

		self.assertEqual(
			[
				(
					level.title,
					level.number,
					level.customer_kind,
					level.wait_days,
					level.payment_days,
					level.fee,
					level.spread,
				)
				for level in germany.LEVELS
			],
			[
				("Zahlungserinnerung", 1, levels.ALL, 5, 14, 0, 0),
				("1. Mahnung", 2, levels.BUSINESS, 15, 14, 40, 9),
				("1. Mahnung (Verbraucher)", 2, levels.CONSUMER, 15, 14, 0, 5),
				("2. Mahnung", 3, levels.BUSINESS, 15, 14, 40, 9),
				("2. Mahnung (Verbraucher)", 3, levels.CONSUMER, 15, 14, 0, 5),
			],
		)
		reminder, *letters = germany.LEVELS
		self.assertFalse(reminder.charged)
		self.assertEqual(reminder.actions, (germany.Action(levels.SEND_BY_EMAIL, levels.AUTOMATIC),))
		for letter in letters:
			with self.subTest(level=letter.title):
				self.assertTrue(letter.charged)
				self.assertEqual(letter.series, germany.BASE_RATE_TITLE)
				self.assertEqual(
					letter.actions, (germany.Action(levels.SEND_BY_EMAIL, levels.BY_CONFIRMATION),)
				)
				self.assertEqual(letter.flat_sum_basis, levels.PER_INVOICE)
		self.assertEqual(
			levels.short_waits(
				[
					levels.Level(
						level.title, level.number, level.customer_kind, level.wait_days, level.payment_days
					)
					for level in germany.LEVELS
				]
			),
			[],
		)

	def test_every_letter_prints_its_deadline_in_german_and_english_and_counts_the_thirty_days(self):
		for level in germany.LEVELS:
			with self.subTest(level=level.title):
				self.assertEqual([text.language for text in level.texts], ["de", "en"])
				self.assertTrue(all(germany.DEADLINE in text.body for text in level.texts))
				self.assertEqual(level.interest_start, germany.REMINDER_OR_30_DAYS.name)

	def test_every_letter_reads_as_a_finished_letter_with_its_title_salutation_and_closing(self):
		titles = {
			1: {"de": "Zahlungserinnerung", "en": "Payment Reminder"},
			2: {"de": "Mahnung", "en": "Reminder"},
			3: {"de": "2. Mahnung", "en": "Second Reminder"},
		}
		salutations = {
			levels.BUSINESS: {
				"de": "<p>Sehr geehrte Damen und Herren,</p>",
				"en": "<p>Dear Sir or Madam,</p>",
			},
			levels.CONSUMER: {
				"de": "<p>Guten Tag {{ customer_name | e }},</p>",
				"en": "<p>Dear {{ customer_name | e }},</p>",
			},
		}
		for level in germany.LEVELS:
			for text in level.texts:
				with self.subTest(level=level.title, language=text.language):
					self.assertEqual(text.title, titles[level.number][text.language])
					if level.customer_kind == levels.ALL:
						self.assertTrue(text.body.startswith('<p>{% if customer_kind == "Consumer" %}'))
						for kind in (levels.BUSINESS, levels.CONSUMER):
							self.assertIn(salutations[kind][text.language][3:-5], text.body)
					else:
						self.assertTrue(text.body.startswith(salutations[level.customer_kind][text.language]))
					self.assertNotIn("(", text.title)
					self.assert_letter_structure(text.body, text.closing, text.language)

	def assert_letter_structure(self, body: str, closing: str, language: str):
		"""Salutation, an empty line as the letter-text editor writes it, the text; an empty line before the closing.
		After the salutation's comma a German text goes on in lower case (its first words here are no nouns), an
		English one in capitals."""
		import re

		paragraphs = re.findall(r"<p>(.*?)</p>", body)
		self.assertEqual("".join(f"<p>{paragraph}</p>" for paragraph in paragraphs), body)
		self.assertEqual(paragraphs[1], "<br>", body)
		first = paragraphs[2][0]
		self.assertTrue(first.islower() if language == "de" else first.isupper(), body)
		self.assertNotIn("<br>", paragraphs[2:], body)
		self.assertEqual(re.findall(r"<p>(.*?)</p>", closing)[0], "<br>", closing)
		self.assertTrue(closing.startswith(germany.EMPTY_LINE) and len(closing) > len(germany.EMPTY_LINE))

	def test_every_value_a_letter_text_prints_is_escaped(self):
		import re

		for level in germany.LEVELS:
			for text in level.texts:
				for expression in re.findall(r"{{(.*?)}}", text.body + text.closing):
					with self.subTest(level=level.title, language=text.language, expression=expression):
						self.assertTrue(expression.strip().endswith("| e"), expression)

	def test_the_english_letters_refer_to_the_previous_letter_by_its_printed_title(self):
		english = {
			level.number: text.body
			for level in germany.LEVELS
			for text in level.texts
			if text.language == "en"
		}
		self.assertIn("Despite our payment reminder,", english[2])
		self.assertIn("Despite our reminder,", english[3])
		self.assertEqual(
			(germany.FINAL_TITLES["de"], germany.FINAL_TITLES["en"]), ("Letzte Mahnung", "Final Reminder")
		)

	def test_a_consumer_level_stays_within_the_consumer_spread_of_the_base_rate(self):
		self.assertEqual(germany.BASE_RATE.consumer_spread_limit, 5)
		for level in germany.LEVELS:
			if level.customer_kind != "Business":
				self.assertLessEqual(level.spread, germany.BASE_RATE.consumer_spread_limit)
