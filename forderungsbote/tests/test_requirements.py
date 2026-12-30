"""The ERPNext version Forderungsbote needs, without Frappe: the minimum the app checks at install and migrate is the
one pyproject.toml declares for bench and the README names."""

from pathlib import Path
from unittest import TestCase

from forderungsbote import requirements

ROOT = Path(__file__).resolve().parents[2]


class MinimumTest(TestCase):
	def test_an_older_erpnext_is_refused_and_the_minimum_or_newer_is_not(self):
		for version, old in (
			("16.61.0", True),
			("16.64.0", True),
			("16.64.1", False),
			("16.65.0", False),
			("16.64.1-dev", False),
			("17.0.0", False),
			("16.x.x-develop", False),
			("16.60.0.dev0", True),
			("16.60.0rc1", True),
			("v16.60.0", True),
			("v16.64.1", False),
			("16.64.1rc1", False),
			("develop", False),
		):
			with self.subTest(version=version):
				self.assertEqual(requirements.too_old(version), old)

	def test_an_older_frappe_is_refused(self):
		self.assertTrue(requirements.too_old("16.59.0", requirements.MINIMUM_FRAPPE))
		self.assertFalse(requirements.too_old("16.60.0", requirements.MINIMUM_FRAPPE))

	def test_the_refusal_names_the_minimum_and_the_version_found(self):
		text = requirements.TOO_OLD.format(requirements.MINIMUM_ERPNEXT, "16.61.0")
		self.assertIn("16.64.1", text)
		self.assertIn("16.61.0", text)

	def test_pyproject_and_the_readmes_declare_the_same_minimum(self):
		pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
		self.assertIn(f'erpnext = ">={requirements.MINIMUM_ERPNEXT},<17.0.0"', pyproject)
		self.assertIn(f'frappe = ">={requirements.MINIMUM_FRAPPE},<17.0.0"', pyproject)
		for readme in ("README.md", "README.de.md"):
			with self.subTest(readme=readme):
				self.assertIn("16.64.1", (ROOT / readme).read_text(encoding="utf-8"))

	def test_ci_runs_against_the_minimum_and_the_current_version(self):
		workflow = (ROOT / ".github" / "workflows" / "app.yml").read_text(encoding="utf-8")
		self.assertIn(f"v{requirements.MINIMUM_ERPNEXT}", workflow)
		self.assertIn(f"v{requirements.MINIMUM_FRAPPE}", workflow)
		self.assertIn("version-16", workflow)
