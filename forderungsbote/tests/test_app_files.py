"""The files of the app without a bench: what hooks.py declares, and that the app imports no other app of its family
or eu_einvoice, so that it installs on a site with ERPNext alone (docs/en/schnittstellen.md)."""

import ast
import re
from pathlib import Path
from unittest import TestCase

from forderungsbote import __version__, hooks

APP = Path(__file__).resolve().parents[1]
# The apps of the family and the e-invoice app with its library: reached only through hooks and documented
# functions looked up at call time, never imported.
FOREIGN = {
	"automatisierungsbote",
	"bankbote",
	"briefbote",
	"erp_germany",
	"steuerbote",
	"versandbote",
	"eu_einvoice",
	"drafthorse",
}


def imported_roots(path: Path) -> set[str]:
	tree = ast.parse(path.read_text(encoding="utf-8"))
	roots = set()
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			roots |= {alias.name.split(".")[0] for alias in node.names}
		elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
			roots.add(node.module.split(".")[0])
	return roots


class HooksTest(TestCase):
	def test_the_app_needs_erpnext_alone(self):
		self.assertEqual(hooks.required_apps, ["frappe/erpnext"])

	def test_the_app_names_itself_and_its_licence(self):
		self.assertEqual(
			(hooks.app_name, hooks.app_title, hooks.app_publisher, hooks.app_license),
			("forderungsbote", "Forderungsbote", "encircle360 GmbH", "AGPL-3.0-or-later"),
		)

	def test_the_module_is_the_only_one(self):
		self.assertEqual((APP / "modules.txt").read_text(encoding="utf-8").split(), ["Forderungsbote"])

	def test_the_version_is_a_release_or_the_next_development_version(self):
		self.assertRegex(__version__, r"^\d+\.\d+\.\d+(\.dev\d+)?$")


class ImportsTest(TestCase):
	def test_no_module_imports_another_app_of_the_family_or_eu_einvoice(self):
		"""The tests may import drafthorse to build what eu_einvoice hands the hook; the app itself does not."""
		found = {
			path.relative_to(APP).as_posix(): sorted(imported_roots(path) & FOREIGN)
			for path in APP.rglob("*.py")
			if "tests" not in path.relative_to(APP).parts
		}
		self.assertEqual({path: roots for path, roots in found.items() if roots}, {})

	def test_no_script_calls_a_method_of_another_app(self):
		method = re.compile(r"""["']({})\.""".format("|".join(sorted(FOREIGN))))
		found = [
			path.relative_to(APP).as_posix()
			for path in APP.rglob("*.js")
			if method.search(path.read_text(encoding="utf-8"))
		]
		self.assertEqual(found, [])
