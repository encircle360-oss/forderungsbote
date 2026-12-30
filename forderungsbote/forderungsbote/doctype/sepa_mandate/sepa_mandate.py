"""A SEPA mandate a customer has given a company: what an invoice of the company to the customer is collected under
(forderungsbote/direct_debit.py) and what its e-invoice carries."""

import frappe
from frappe import _
from frappe.model.document import Document

from forderungsbote import sepa


class SEPAMandate(Document):
	def validate(self):
		self.mandate_reference = (self.mandate_reference or "").strip()
		self.validate_reference()
		self.validate_bank_account()
		self.validate_single_default()

	def others(self, **filters) -> str | None:
		return frappe.db.exists(
			"SEPA Mandate", {"company": self.company, "name": ("!=", self.name or ""), **filters}
		)

	def validate_reference(self):
		"""The rule of SEPA for a mandate reference (forderungsbote/sepa.py); banks compare references without
		regard to case, and the database compares them so too. A missing reference is left to the check of the
		mandatory fields, which Frappe runs after validate."""
		if not self.mandate_reference:
			return
		if not sepa.mandate_reference_valid(self.mandate_reference):
			frappe.throw(_(sepa.INVALID_REFERENCE).format(self.mandate_reference))
		other = self.others(mandate_reference=self.mandate_reference)
		if other:
			frappe.throw(_(sepa.REFERENCE_TAKEN).format(other, self.mandate_reference))

	def validate_bank_account(self):
		"""The debited account is an account of the customer; a missing one is left to the check of the mandatory
		fields."""
		if not self.bank_account or not self.customer:
			return
		party = frappe.db.get_value(
			"Bank Account", self.bank_account, ["party_type", "party", "iban"], as_dict=True
		)
		if not party or party.party_type != "Customer" or party.party != self.customer:
			frappe.throw(_(sepa.NOT_OF_CUSTOMER).format(self.bank_account, self.customer))
		if not (party.iban or "").strip():
			frappe.throw(_(sepa.NO_IBAN).format(self.bank_account))

	def validate_single_default(self):
		"""Of several enabled mandates of a customer for the company, an invoice that names none gets the default
		(forderungsbote/direct_debit.py); two defaults would leave it to chance."""
		if self.disabled or not self.is_default:
			return
		other = self.others(customer=self.customer, disabled=0, is_default=1)
		if other:
			frappe.throw(_(sepa.SECOND_DEFAULT).format(self.customer, other, self.company))
