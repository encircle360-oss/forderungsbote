"""Two workers at once on a real site, each with a connection of its own: two calls of make_dunning for the same case at
the same moment, each after its transaction has already read, make one Dunning: the second either finds it or, where
the database cannot show it to a transaction that read before it was made, is refused with the code concurrent_change
and finds it when asked again.

The workers need committed data, so this module makes an invoice and a level of its own, commits them, and deletes
everything the workers wrote when the test ends."""

import threading

import frappe
from frappe.tests import IntegrationTestCase

from forderungsbote import api, levels
from forderungsbote.dunning_levels import DunningRefused
from forderungsbote.tests import data


def setUpModule():
	data.make()
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the workers read in connections of their own


def in_two_workers(step) -> list:
	"""Runs a step in two threads that start together, each with a connection of its own, and returns what each
	returned or raised."""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	barrier = threading.Barrier(2)
	results: list = [None, None]

	def work(index: int) -> None:
		frappe.init(site=site, sites_path=sites_path)
		frappe.connect()
		frappe.set_user("Administrator")
		try:
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- nothing is written yet
			barrier.wait()
			results[index] = step()
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a worker of its own, as a job is
		except Exception as error:
			frappe.db.rollback()
			results[index] = error
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=work, args=(index,)) for index in range(2)]
	for thread in threads:
		thread.start()
	for thread in threads:
		thread.join()
	return results


class ConcurrencyTest(IntegrationTestCase):
	def setUp(self):
		self.level = frappe.get_doc(
			{
				"doctype": "Dunning Type",
				"dunning_type": "Muster-Gleichzeitig",
				"company": data.COMPANY,
				"dunning_fee": 0,
				"rate_of_interest": 0,
				"cost_center": frappe.db.get_value("Company", data.COMPANY, "cost_center"),
				"dunning_level": 1,
				"customer_kind": levels.ALL,
				"wait_days": 5,
				"payment_days": 14,
			}
		).insert()
		self.invoice = data.invoice(1000, due=-40, submit=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the workers read in connections of their own
		self.addCleanup(self.remove_everything)

	def remove_everything(self) -> None:
		frappe.db.rollback()
		dunnings = frappe.get_all(
			"Overdue Payment", filters={"sales_invoice": self.invoice.name}, pluck="parent"
		) or [""]
		for child in ("Overdue Payment", "Dunning Interest Period", "Dunning Charges Not Carried"):
			frappe.db.delete(child, {"parent": ("in", dunnings)})
		frappe.db.delete("Dunning", {"name": ("in", dunnings)})
		for child in ("Sales Invoice Item", "Payment Schedule", "Sales Taxes and Charges"):
			frappe.db.delete(child, {"parent": self.invoice.name})
		frappe.db.delete("GL Entry", {"voucher_no": self.invoice.name})
		frappe.db.delete("Payment Ledger Entry", {"voucher_no": self.invoice.name})
		frappe.db.delete("Sales Invoice", self.invoice.name)
		frappe.db.delete("Dunning Letter Text", {"parent": self.level.name})
		frappe.db.delete("Dunning Type", self.level.name)
		for doctype, names in (("Dunning", dunnings), ("Sales Invoice", [self.invoice.name])):
			frappe.db.delete("Version", {"ref_doctype": doctype, "docname": ("in", names)})
			frappe.db.delete("Comment", {"reference_doctype": doctype, "reference_name": ("in", names)})
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes what the workers committed

	def test_two_batches_of_the_report_at_once_make_one_dunning_and_end_cleanly(self):
		from forderungsbote import dunning_levels

		case = {"sales_invoice": self.invoice.name, "payment_schedules": [], "dunning_type": self.level.name}

		def batch() -> dict:
			frappe.db.get_value("Sales Invoice", self.invoice.name, "outstanding_amount")
			return dunning_levels.create_due_dunnings(data.COMPANY, [case])

		results = in_two_workers(batch)
		self.assertFalse([result for result in results if isinstance(result, Exception)], results)
		self.assertEqual(frappe.db.count("Overdue Payment", {"sales_invoice": self.invoice.name}), 1)
		# Error 1020 ends the statement, not the transaction: the savepoint is still there, so a refused case is
		# reported as failed and nothing of the batch is lost.
		self.assertEqual([result["lost"] for result in results], [[], []], results)
		self.assertTrue(
			all(
				result["created"] or [row[1] for row in result["failed"]] == [levels.CONCURRENT_CODE]
				for result in results
			),
			results,
		)

	def test_two_jobs_that_make_the_dunning_of_one_case_at_once_get_the_same_dunning(self):
		def job() -> str:
			frappe.db.get_value("Sales Invoice", self.invoice.name, "outstanding_amount")
			frappe.db.get_all("Dunning", filters={"dunning_type": self.level.name}, pluck="name")
			return api.make_dunning(self.invoice.name, [], self.level.name)

		results = in_two_workers(job)
		made = [result for result in results if isinstance(result, str)]
		others = [result for result in results if not isinstance(result, str)]
		self.assertTrue(made, results)
		self.assertEqual(len(set(made)), 1, results)
		self.assertTrue(
			all(
				isinstance(result, DunningRefused) and result.code == levels.CONCURRENT_CODE
				for result in others
			),
			results,
		)
		self.assertEqual(frappe.db.count("Overdue Payment", {"sales_invoice": self.invoice.name}), 1)
		self.assertEqual(api.make_dunning(self.invoice.name, [], self.level.name), made[0])
