"""The German preset without a bench: the series of the base rate with its provider and shipped history, and the rule
for the start of default it registers."""

from unittest import TestCase

from forderungsbote import claim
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
