"""The page Interfaces (docs/en/interfaces.md and its German mirror) against the code, without a bench: every
function under forderungsbote.api is described on both pages, and every function the pages name exists, unless its
part is marked as not merged yet."""

import ast
import re
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "forderungsbote" / "api.py"
PAGES = (ROOT / "docs" / "en" / "interfaces.md", ROOT / "docs" / "de" / "schnittstellen.md")
NAMED = re.compile(r"forderungsbote\.api\.([A-Za-z_]+)")
PENDING = {"en": "not merged yet", "de": "noch nicht gemergt"}


def functions() -> set[str]:
	"""The public functions of forderungsbote/api.py, read from its source, which imports Frappe."""
	tree = ast.parse(API.read_text(encoding="utf-8"))
	return {
		node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
	}


def parts(page: Path) -> list[tuple[str, str, bool]]:
	"""Each part of the page (a heading of level 2 listed in the table of states): its title, its text and whether it
	is marked as not merged yet."""
	text = page.read_text(encoding="utf-8")
	language = page.parent.name
	states = {
		title: PENDING[language] in state
		for title, state in re.findall(r"^\| \[([^\]]+)\]\([^)]*\) \| (.*) \|$", text, flags=re.MULTILINE)
	}
	sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
	found = []
	for section in sections:
		title, _, body = section.partition("\n")
		if title in states:
			found.append((title, body, states[title]))
	return found


def described() -> list[str]:
	"""The functions forderungsbote.api.describe lists, read from the tuple FUNCTIONS in its source."""
	tree = ast.parse(API.read_text(encoding="utf-8"))
	for node in tree.body:
		if isinstance(node, ast.Assign) and any(
			getattr(target, "id", "") == "FUNCTIONS" for target in node.targets
		):
			return list(ast.literal_eval(node.value))
	return []


class DescribeTest(TestCase):
	def test_describe_lists_every_public_function_of_the_api(self):
		self.assertEqual(described(), sorted(functions()))


class InterfacesPageTest(TestCase):
	def test_every_function_of_the_api_is_described_on_both_pages(self):
		for page in PAGES:
			with self.subTest(page=page.parent.name):
				named = set(NAMED.findall(page.read_text(encoding="utf-8")))
				self.assertEqual(sorted(functions() - named), [])

	def test_every_function_a_merged_part_names_exists(self):
		for page in PAGES:
			for title, body, pending in parts(page):
				with self.subTest(page=page.parent.name, part=title):
					if pending:
						continue
					named = set(NAMED.findall(body)) - {
						name for name in NAMED.findall(body) if name.isupper()
					}
					self.assertEqual(sorted(named - functions()), [])

	def test_both_pages_mark_the_same_parts_as_merged(self):
		english, german = (tuple(pending for _title, _body, pending in parts(page)) for page in PAGES)
		self.assertEqual(english, german)
		self.assertEqual(len(english), 3)
