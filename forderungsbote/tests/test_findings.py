"""The findings of the setup check without a bench: each code has its text, which names its values."""

from unittest import TestCase

from forderungsbote import findings


class FindingsTest(TestCase):
	def test_a_finding_reads_the_text_of_its_code(self):
		finding = findings.Finding(findings.DUPLICATE_HOOK, ("briefbote", "validate", "Sales Invoice"))
		self.assertEqual(finding.text, findings.TEXTS_BY_CODE[findings.DUPLICATE_HOOK])
		self.assertEqual(finding.text.format(*finding.values).split(" ")[0], "briefbote")
		self.assertEqual(findings.TEXTS, tuple(findings.TEXTS_BY_CODE.values()))
