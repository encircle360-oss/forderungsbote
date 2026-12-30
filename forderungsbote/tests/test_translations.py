"""Every text of the app a user reads has its German row in translations/de.csv, and every row translates a text of
the app: the texts of the block Über Forderungsbote, the labels of the menu, the names, labels, descriptions and
options of the DocTypes and of the custom fields the app adds, the texts of the scripts of the desk and every message
of the server (TEXT_SOURCES). The app's own name reads the same in both languages."""

import csv
import json
import re
from pathlib import Path
from unittest import TestCase

from forderungsbote import about, fields, findings, levels, rates, requirements, sepa
from forderungsbote.presets import bundesbank, germany

APP = Path(__file__).resolve().parents[1]
TRANSLATIONS = APP / "translations" / "de.csv"
MENU = (*APP.glob("forderungsbote/sidebar/*/*.json"), *APP.glob("forderungsbote/workspace/*/*.json"))
DOCTYPES = APP / "forderungsbote" / "doctype"
REPORTS = APP / "forderungsbote" / "report"
# A text the scripts of the desk translate: __("...") with a literal in double quotes.
SCRIPT_TEXT = re.compile(r'__\(\s*"((?:[^"\\]|\\.)*)"')
# A label of a column of a report: _("...") with a literal in double quotes.
REPORT_TEXT = re.compile(r'_\(\s*"((?:[^"\\]|\\.)*)"')
# The tuples of English texts the modules of the server translate with frappe._.
TEXT_SOURCES: tuple[tuple[str, ...], ...] = (
	about.TEXTS,
	requirements.TEXTS,
	sepa.TEXTS,
	findings.TEXTS,
	rates.TEXTS,
	bundesbank.TEXTS,
	levels.TEXTS,
	tuple(rule.name for rule in germany.PRESET.rules),
)
NAME = "Forderungsbote"


def rows() -> list[list[str]]:
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return list(csv.reader(file))


def german() -> dict[str, str]:
	return {row[0]: row[1] for row in rows() if len(row) == 2}


def field_texts(definition: dict) -> set[str]:
	texts = {definition.get("label") or "", definition.get("description") or ""}
	if definition.get("fieldtype") == "Select":
		texts |= set((definition.get("options") or "").split("\n"))
	return texts


def doctype_texts() -> set[str]:
	texts = set()
	for path in DOCTYPES.glob("*/*.json"):
		definition = json.loads(path.read_text(encoding="utf-8"))
		texts |= {definition["name"], definition.get("description") or ""}
		for field in definition["fields"]:
			texts |= field_texts(field)
	for path in REPORTS.glob("*/*.json"):
		texts.add(json.loads(path.read_text(encoding="utf-8"))["name"])
	for path in REPORTS.glob("*/*.py"):
		texts |= set(REPORT_TEXT.findall(path.read_text(encoding="utf-8")))
	return texts - {""}


def menu_texts() -> set[str]:
	texts = set()
	for path in MENU:
		definition = json.loads(path.read_text(encoding="utf-8"))
		texts |= {item["label"] for item in definition.get("items", ())}
		texts |= {link["label"] for link in definition.get("links", ())}
		texts |= {shortcut["label"] for shortcut in definition.get("shortcuts", ())}
	return texts - {NAME}


def script_texts() -> set[str]:
	return {
		match.encode().decode("unicode_escape")
		for path in APP.rglob("*.js")
		for match in SCRIPT_TEXT.findall(path.read_text(encoding="utf-8"))
	}


def custom_field_texts() -> set[str]:
	return {
		text for group in fields.custom_fields().values() for field in group for text in field_texts(field)
	} - {""}


def texts() -> set[str]:
	server = {text for source in TEXT_SOURCES for text in source}
	return doctype_texts() | menu_texts() | script_texts() | custom_field_texts() | server


class TranslationsTest(TestCase):
	def test_every_text_has_its_german_row(self):
		self.assertEqual(sorted(texts() - german().keys()), [])

	def test_every_row_translates_a_text_of_the_app(self):
		self.assertEqual(sorted(german().keys() - texts()), [])

	def test_every_row_has_a_source_and_a_translation_and_appears_once(self):
		found = rows()
		self.assertEqual([row for row in found if len(row) not in (2, 3) or not row[0] or not row[1]], [])
		sources = [tuple(row[:1] + row[2:3]) for row in found]
		self.assertEqual(len(sources), len(set(sources)))

	def test_the_name_of_the_app_is_not_translated(self):
		self.assertNotIn(NAME, german())
