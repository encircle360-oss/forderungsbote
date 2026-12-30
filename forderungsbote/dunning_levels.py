"""Dunning by level on a site. ERPNext's Dunning Type is the level (custom fields in forderungsbote/fields.py) and
ERPNext's Dunning is the record of each letter; this module reads which claims are due for which level, makes or
previews the Dunning of a case with ERPNext's own create_dunning, computes its charges when it is validated, keeps a
Dunning whose interest cannot be computed from being submitted, checks the levels and lists the actions of a level. The
rules are pure (forderungsbote/levels.py, forderungsbote/claim.py, forderungsbote/interest.py).

The hook on the validation of a Dunning (`charge`, hooks.doc_events) works on every Dunning whose Dunning Type has a
level, whoever makes it, after ERPNext has worked out its own values; a Dunning whose type has no level stays as
ERPNext made it. Sending a Dunning and recording what was sent is the business of the app that sends; deciding to send
it, of the automation. Amounts of a case are in the currency of the receivable account of its invoice; the charges of
a Dunning are in its own currency, its fee converted from the currency of the company."""

import html
import json
import re
from datetime import date, timedelta
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import flt, getdate

from forderungsbote import claim, direct_debit, levels, rates, reference_rates
from forderungsbote.claim import Reminder
from forderungsbote.levels import Claim, Level

INVOICE = "Sales Invoice"
SCHEDULE = "Payment Schedule"
DUNNING = "Dunning"
DUNNING_TYPE = "Dunning Type"
OVERDUE_PAYMENT = "Overdue Payment"
ACTION = "Dunning Type Action"
NOTICE_HOOK = "forderungsbote_consumer_default_notice"
CHANNEL_HOOK = "forderungsbote_dispatch_channels"
RULE_HOOK = "forderungsbote_dispatch_rules"
LEVEL_FIELDS = (
	"dunning_level",
	"customer_kind",
	"wait_days",
	"payment_days",
	"reference_interest_rate",
	"interest_spread",
	"interest_start",
	"flat_sum_basis",
)
SAVEPOINT = "forderungsbote_due_dunning"
MINIMUM = Decimal(1)
PRINT_LEVELS = "Business Document Dunning Level"
WRITTEN_FLAG = "forderungsbote_written_language"
LETTER_TEXT = "Dunning Letter Text"
NOT_CARRIED_TABLE = "charges_not_carried"


class DunningRefused(frappe.ValidationError):
	"""A Dunning that is refused, with a stable code of forderungsbote.levels.CODES for the calling app."""

	code = ""


def refuse(code: str, text: str, *values) -> None:
	"""Raises DunningRefused with the code and the text, dates formatted for the user. The text also goes into the
	server messages of the answer under a title, as frappe.throw puts it there, so that the desk shows it; a caller
	that shows the refusal its own way (the report, its batch) takes it back out (quietly)."""
	message = _(text).format(
		*(frappe.utils.formatdate(value) if isinstance(value, date) else value for value in values)
	)
	frappe.msgprint(message, title=_(levels.REFUSED_TITLE), indicator="red")
	error = DunningRefused(message)
	error.code = code
	raise error


def _take_back_messages(count: int) -> None:
	"""The batch reports its refusals itself: the messages a case left for the desk after the first `count` go."""
	del frappe.local.message_log[count:]


class quietly:
	"""Takes the messages a refusal put for the desk back out when the caller shows the refusal its own way."""

	def __enter__(self):
		self.count = len(frappe.local.message_log or [])
		return self

	def __exit__(self, kind, error, trace):
		if kind is not None and issubclass(kind, frappe.ValidationError):
			del frappe.local.message_log[self.count :]
		return False


def _decimal(value) -> Decimal:
	return Decimal(str(flt(value, 9)))


def level_of(dunning_type: str | None) -> dict | None:
	"""The level fields of a Dunning Type with its name, company, fee and income account; None for a type without a
	level."""
	if not dunning_type:
		return None
	found = frappe.db.get_value(
		DUNNING_TYPE,
		dunning_type,
		["name", "company", "dunning_fee", "income_account", *LEVEL_FIELDS],
		as_dict=True,
	)
	if not found or not found.dunning_level:
		return None
	return {
		"dunning_type": found.name,
		"company": found.company,
		"dunning_fee": _decimal(found.dunning_fee),
		"income_account": found.income_account or None,
		"dunning_level": int(found.dunning_level),
		"customer_kind": found.customer_kind or levels.ALL,
		"wait_days": int(found.wait_days or 0),
		"payment_days": int(found.payment_days or 0),
		"reference_interest_rate": found.reference_interest_rate or None,
		"interest_spread": _decimal(found.interest_spread),
		"interest_start": found.interest_start or claim.FIRST_REMINDER.name,
		"flat_sum_basis": found.flat_sum_basis or levels.PER_INVOICE,
	}


def _level(row) -> Level:
	return Level(
		row.name,
		int(row.dunning_level),
		row.customer_kind or levels.ALL,
		int(row.wait_days or 0),
		int(row.payment_days or 0),
	)


def levels_of(company: str) -> list[Level]:
	return [
		_level(row)
		for row in frappe.get_all(
			DUNNING_TYPE,
			filters={"company": company, "dunning_level": (">", 0)},
			fields=["name", "dunning_level", "customer_kind", "wait_days", "payment_days"],
		)
	]


def is_consumer(customer: str) -> bool:
	return bool(frappe.db.get_value("Customer", customer, "consumer"))


def history(invoices, exclude: str = "") -> list[frappe._dict]:
	"""The rows of the submitted Dunnings with a level of the invoices, apart from the Dunning `exclude`: Dunning, its
	date, when it was made, its status, whether its charges were waived, the customer kind it was made for, the deadline
	it granted, its level, the legal basis it used (series, spread, flat-sum basis), its fee in the currency of the company, its amount of
	charges, the invoice and the row ("" for an invoice without a payment schedule)."""
	invoices = sorted(set(invoices))
	if not invoices:
		return []
	payment = frappe.qb.DocType(OVERDUE_PAYMENT)
	dunning = frappe.qb.DocType(DUNNING)
	kind = frappe.qb.DocType(DUNNING_TYPE)
	rows = (
		frappe.qb.from_(payment)
		.join(dunning)
		.on(dunning.name == payment.parent)
		.join(kind)
		.on(kind.name == dunning.dunning_type)
		.select(
			dunning.name.as_("dunning"),
			dunning.posting_date,
			dunning.creation,
			dunning.status,
			dunning.payment_deadline,
			dunning.dunning_fee,
			dunning.dunning_amount,
			dunning.conversion_rate,
			dunning.without_charges,
			dunning.customer_kind,
			kind.dunning_level.as_("level"),
			kind.payment_days,
			dunning.interest_series,
			dunning.applied_spread,
			dunning.applied_flat_sum_basis,
			payment.sales_invoice,
			payment.payment_schedule,
		)
		.where(payment.parenttype == DUNNING)
		.where(payment.sales_invoice.isin(invoices))
		.where(dunning.docstatus == 1)
		.where(dunning.name != exclude)
		.where(kind.dunning_level > 0)
		.run(as_dict=True)
	)
	for row in rows:
		row.posting_date = getdate(row.posting_date)
		row.deadline = (
			getdate(row.payment_deadline)
			if row.payment_deadline
			else row.posting_date + timedelta(days=int(row.payment_days or 0))
		)
		row.row = row.payment_schedule or levels.WHOLE_INVOICE
		row.level = int(row.level or 0)
		row.fee = _decimal(flt(row.dunning_fee) * (flt(row.conversion_rate) or 1))
	return sorted(rows, key=lambda item: (item.posting_date, str(item.creation), item.dunning))


def _schedule_outstanding(invoice) -> dict[str, float]:
	from erpnext.accounts.doctype.dunning.dunning import get_payment_schedule_outstanding

	schedule = list(invoice.get("payment_schedule") or ())
	return get_payment_schedule_outstanding(invoice, schedule, in_account_currency=True) if schedule else {}


def claims_of(invoice, past: list) -> list[Claim]:
	"""The claims of a submitted invoice with what is outstanding on each in the currency of its receivable account,
	the level reached and its latest Dunning with that Dunning's status."""
	outstanding = _schedule_outstanding(invoice)
	rows = [
		(
			row.name,
			getdate(row.due_date),
			_decimal(outstanding.get(row.name, 0)),
			row.get("mode_of_payment") or "",
		)
		for row in invoice.get("payment_schedule") or ()
		if row.due_date
	]
	if not invoice.get("payment_schedule") and invoice.get("is_opening") == "Yes" and invoice.get("due_date"):
		rows = [(levels.WHOLE_INVOICE, getdate(invoice.due_date), _decimal(invoice.outstanding_amount), "")]
	found = []
	for name, due, open_amount, mode in rows:
		mine = [item for item in past if item.sales_invoice == invoice.name and item.row == name]
		latest = mine[-1] if mine else None
		found.append(
			Claim(
				name,
				due,
				open_amount,
				mode,
				max((item.level for item in mine), default=0),
				latest.dunning if latest else "",
				latest.posting_date if latest else None,
				latest.status if latest else "",
			)
		)
	return found


def _written_off(names) -> set[str]:
	"""The invoices among the names a submitted Write Off Entry names, in one query."""
	names = list(names)
	if not names:
		return set()
	account = frappe.qb.DocType("Journal Entry Account")
	entry = frappe.qb.DocType("Journal Entry")
	return set(
		frappe.qb.from_(account)
		.join(entry)
		.on(entry.name == account.parent)
		.select(account.reference_name)
		.distinct()
		.where(account.reference_type == INVOICE)
		.where(account.reference_name.isin(names))
		.where(entry.docstatus == 1)
		.where(entry.voucher_type == "Write Off Entry")
		.run(pluck=True)
	)


def written_off(invoice: str) -> bool:
	"""Whether a submitted Write Off Entry names the invoice."""
	return invoice in _written_off([invoice])


INVOICE_FIELDS = (
	"name",
	"company",
	"customer",
	"currency",
	"party_account_currency",
	"conversion_rate",
	"outstanding_amount",
	"is_opening",
	"due_date",
	"posting_date",
	"grand_total",
	"rounded_total",
)
SCHEDULE_FIELDS = ("name", "parent", "idx", "due_date", "payment_amount", "outstanding", "mode_of_payment")


def _snapshot(names) -> dict[str, frappe._dict]:
	"""The invoices with the rows of their payment schedules, in two queries, as far as the cases need them."""
	names = list(names)
	if not names:
		return {}
	invoice = frappe.qb.DocType(INVOICE)
	found = {
		row.name: frappe._dict(row, payment_schedule=[])
		for row in frappe.qb.from_(invoice)
		.select(*(invoice[field] for field in INVOICE_FIELDS))
		.where(invoice.name.isin(names))
		.run(as_dict=True)
	}
	schedule = frappe.qb.DocType(SCHEDULE)
	for row in (
		frappe.qb.from_(schedule)
		.select(*(schedule[field] for field in SCHEDULE_FIELDS))
		.where(schedule.parenttype == INVOICE)
		.where(schedule.parent.isin(names))
		.orderby(schedule.idx)
		.run(as_dict=True)
	):
		found[row.parent].payment_schedule.append(row)
	return found


def _customers(names) -> dict[str, frappe._dict]:
	"""Whether each customer is a consumer and disabled, in one query."""
	names = sorted(set(names))
	if not names:
		return {}
	customer = frappe.qb.DocType("Customer")
	return {
		row.name: row
		for row in frappe.qb.from_(customer)
		.select(customer.name, customer.consumer, customer.disabled)
		.where(customer.name.isin(names))
		.run(as_dict=True)
	}


def cases_of(
	invoice,
	day: date,
	minimum: Decimal = Decimal(0),
	past: list | None = None,
	company_levels: list | None = None,
	consumer: bool | None = None,
	written: bool | None = None,
) -> list[levels.Case]:
	"""The cases of a submitted invoice on the day, held ones included; what the caller has already read for many
	invoices at once is passed in instead of being read again."""
	company_levels = levels_of(invoice.company) if company_levels is None else company_levels
	past = history([invoice.name]) if past is None else past
	consumer = is_consumer(invoice.customer) if consumer is None else consumer
	return levels.cases(
		claims_of(invoice, past),
		company_levels,
		levels.kind_of(consumer),
		day,
		written_off=written_off(invoice.name) if written is None else written,
		minimum=minimum,
	)


def _candidates(company: str, day: date, only: str | None = None) -> list[str]:
	"""The submitted invoices of the company the user may read, no return, with an amount outstanding and a row of
	their payment schedule due before the day, or opening invoices without a schedule due before the day; only the
	invoice `only` where it is given."""
	invoice = frappe.qb.DocType(INVOICE)
	row = frappe.qb.DocType(SCHEDULE)
	scheduled = (
		frappe.qb.from_(row)
		.join(invoice)
		.on(invoice.name == row.parent)
		.select(invoice.name)
		.distinct()
		.where(row.parenttype == INVOICE)
		.where(invoice.company == company)
		.where(invoice.docstatus == 1)
		.where(invoice.is_return == 0)
		.where(invoice.outstanding_amount > 0)
		.where(row.due_date < day)
	)
	with_schedule = frappe.qb.from_(row).select(row.parent).where(row.parenttype == INVOICE)
	opening = (
		frappe.qb.from_(invoice)
		.select(invoice.name)
		.where(invoice.company == company)
		.where(invoice.docstatus == 1)
		.where(invoice.is_return == 0)
		.where(invoice.is_opening == "Yes")
		.where(invoice.outstanding_amount > 0)
		.where(invoice.due_date < day)
		.where(invoice.name.notin(with_schedule))
	)
	if only:
		scheduled = scheduled.where(invoice.name == only)
		opening = opening.where(invoice.name == only)
	names = sorted(set(scheduled.run(pluck=True)) | set(opening.run(pluck=True)))
	readable = (
		set(frappe.get_list(INVOICE, filters={"name": ("in", names)}, pluck="name", limit=0))
		if names
		else set()
	)
	return [name for name in names if name in readable]


def _case_dict(
	invoice, case: levels.Case, consumer: bool, disabled: bool, debited: set, collected: set
) -> dict:
	return {
		"sales_invoice": invoice.name,
		"payment_schedules": [row for row in case.rows if row],
		"customer": invoice.customer,
		"customer_kind": levels.kind_of(consumer),
		"customer_disabled": disabled,
		"currency": invoice.get("party_account_currency") or invoice.currency,
		"due_date": case.due_date,
		"outstanding": case.outstanding,
		"level_reached": case.reached,
		"dunning_type": case.level.name,
		"dunning_level": case.level.number,
		"due_since": case.due_since,
		"last_reminder": case.last_reminder or None,
		"last_reminder_date": case.last_reminder_date,
		"collected_by_sepa_direct_debit": any(mode in debited for mode in case.modes),
		"collected_by_creditor": any(mode in collected for mode in case.modes),
		"state": case.state,
	}


def due_reminders(
	company: str,
	day: date | None = None,
	minimum: Decimal = MINIMUM,
	include_held: bool = False,
	sales_invoice: str | None = None,
) -> list[dict]:
	"""The cases due for a level on the day (default today) with at least `minimum` outstanding, per invoice and group
	of rows; with include_held also those held back, with the state that says why; only the cases of `sales_invoice`
	where it is given. The candidates, their schedules, customers, earlier Dunnings and write-offs are read in a few
	queries for all of them at once, so that the number of queries does not grow with the number of invoices."""
	frappe.has_permission(DUNNING, "read", throw=True)
	day = getdate(day) if day else getdate()
	company_levels = levels_of(company)
	if not company_levels:
		return []
	names = _candidates(company, day, sales_invoice)
	if not names:
		return []
	invoices = _snapshot(names)
	customers = _customers(invoice.customer for invoice in invoices.values())
	past = history(names)
	written = _written_off(names)
	debited = set(direct_debit.debited_modes())
	collected = set(direct_debit.collected_modes())
	minimum = Decimal(str(minimum))
	found = []
	for name in names:
		invoice = invoices[name]
		customer = customers.get(invoice.customer) or frappe._dict()
		mine = [item for item in past if item.sales_invoice == name]
		for case in cases_of(
			invoice, day, minimum, mine, company_levels, bool(customer.consumer), name in written
		):
			if case.state == levels.DUE or include_held:
				found.append(
					_case_dict(
						invoice, case, bool(customer.consumer), bool(customer.disabled), debited, collected
					)
				)
	return found


def _use_type(dunning, name: str) -> None:
	"""Gives the Dunning the Dunning Type as ERPNext gives it the default type: its rate, fee, income account, cost
	center and letter text."""
	kind = frappe.get_doc(DUNNING_TYPE, name)
	dunning.dunning_type = kind.name
	dunning.rate_of_interest = kind.rate_of_interest
	dunning.dunning_fee = flt(kind.dunning_fee) / (flt(dunning.conversion_rate) or 1)
	dunning.income_account = kind.income_account
	dunning.cost_center = kind.cost_center
	dunning.get_dunning_letter_text()
	dunning.letter_fingerprint = _fingerprint(dunning)


def _check_level(dunning_type: str, company: str, customer: str) -> dict:
	level = level_of(dunning_type)
	if not level:
		refuse(levels.NO_LEVEL_CODE, levels.NO_LEVEL, dunning_type)
	if level["company"] != company:
		refuse(levels.OTHER_COMPANY_CODE, levels.OTHER_COMPANY, dunning_type, level["company"], company)
	kind = levels.kind_of(is_consumer(customer))
	if not levels.fits(Level(dunning_type, level["dunning_level"], level["customer_kind"]), kind):
		refuse(levels.WRONG_KIND_CODE, levels.OTHER_KIND, dunning_type, _(level["customer_kind"]), customer)
	return level


INVOICE_INDEX = "forderungsbote_sales_invoice"
"""The index on the invoice of ERPNext's overdue-payment rows, which the locking read of the existing Dunnings of a
case goes through, so that it locks the rows of that invoice only."""


def ensure_invoice_index() -> None:
	"""The index INVOICE_INDEX, on install and migrate; it stays when the app is removed, as it does no harm."""
	if not frappe.db.has_index(f"tab{OVERDUE_PAYMENT}", INVOICE_INDEX):
		frappe.db.add_index(OVERDUE_PAYMENT, ["sales_invoice"], index_name=INVOICE_INDEX)


def _existing(
	sales_invoice: str, rows: list[str], dunning_type: str, lock: bool = False
) -> list[frappe._dict]:
	"""The Dunnings not cancelled of the type for exactly these rows of the invoice, or for any of its rows where none
	are named, with their date and state, the oldest first; one query that starts from the overdue-payment rows of the
	invoice (through INVOICE_INDEX). Where `lock` is set it is a locking read, so that a transaction that read before it
	took the lock on the invoice still sees a Dunning another one committed since; the lock covers the overdue-payment
	rows of this invoice, the Dunnings they belong to and the other rows of those Dunnings, not the Dunnings of other
	invoices of the type."""
	mine = frappe.qb.DocType(OVERDUE_PAYMENT).as_("mine")
	dunning = frappe.qb.DocType(DUNNING)
	every = frappe.qb.DocType(OVERDUE_PAYMENT).as_("every")
	query = (
		frappe.qb.from_(mine)
		.join(dunning)
		.on(dunning.name == mine.parent)
		.join(every)
		.on((every.parent == dunning.name) & (every.parenttype == DUNNING))
		.select(
			dunning.name,
			dunning.posting_date,
			dunning.docstatus,
			dunning.creation,
			every.name.as_("row_name"),
			every.sales_invoice,
			every.payment_schedule,
		)
		.where(mine.sales_invoice == sales_invoice)
		.where(mine.parenttype == DUNNING)
		.where(dunning.dunning_type == dunning_type)
		.where(dunning.docstatus < 2)
	)
	if lock:
		query = query.for_update()
	grouped: dict[str, frappe._dict] = {}
	for row in query.run(as_dict=True):
		found = grouped.setdefault(
			row.name,
			frappe._dict(
				name=row.name,
				posting_date=getdate(row.posting_date),
				docstatus=row.docstatus,
				creation=str(row.creation),
				invoices=set(),
				rows={},
			),
		)
		found.invoices.add(row.sales_invoice)
		found.rows[row.row_name] = row.payment_schedule or levels.WHOLE_INVOICE
	return [
		found
		for found in sorted(grouped.values(), key=lambda item: (item.creation, item.name))
		if found.invoices == {sales_invoice} and (not rows or sorted(found.rows.values()) == sorted(rows))
	]


CHANGED_SINCE_READ = 1020
"""MariaDB's error for a locking read of a row another transaction changed after this one began to read. As a deadlock
(1213) does, it ends the whole transaction: a racing batch on the CI's MariaDB showed the savepoint gone after it."""


def _mariadb_code(error: BaseException) -> int | None:
	"""The number of the database error inside a wrapped exception."""
	for arg in getattr(error, "args", ()):
		if isinstance(arg, int):
			return arg
		if isinstance(arg, BaseException):
			found = _mariadb_code(arg)
			if found is not None:
				return found
	return None


def _plan(
	sales_invoice: str,
	rows: list[str],
	dunning_type: str,
	day: date,
	expected_outstanding=None,
	expected_level_reached=None,
	lock: bool = False,
) -> tuple[frappe._dict | None, levels.Case | None]:
	"""What make_dunning would do for the case, the one path for it and the preview: the Dunning of the same case and
	day that exists (then nothing new is made; a draft of it is checked again), or the case to make it for; refusals
	with their codes for a future date, a draft of the case on another day, a case not due as expected, and
	concurrent_change where the database cannot show a transaction that read before the lock a Dunning another one
	made since (MariaDB refuses that locking read); asked again in a new transaction, the call finds it."""
	if day > getdate():
		refuse(levels.FUTURE_CODE, levels.FUTURE, day)
	if lock:
		frappe.db.get_value(INVOICE, sales_invoice, "name", for_update=True)
	draft = None
	try:
		existing = _existing(sales_invoice, rows, dunning_type, lock=lock)
	except frappe.QueryDeadlockError as error:
		if _mariadb_code(error) != CHANGED_SINCE_READ:
			raise
		frappe.db.rollback()
		refuse(levels.CONCURRENT_CODE, levels.CONCURRENT, sales_invoice)
	for found in existing:
		if found.posting_date == day and found.docstatus == 1:
			return found, None
		if found.docstatus == 0 and found.posting_date != day:
			refuse(levels.DRAFT_CODE, levels.DRAFT_EXISTS, found.name, found.posting_date)
		if found.docstatus == 0:
			draft = found
	case = _due_case(sales_invoice, rows, dunning_type, day, expected_outstanding, expected_level_reached)
	return draft, case


def _build(sales_invoice: str, rows: list[str], dunning_type: str, day: date):
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import create_dunning

	dunning = create_dunning(sales_invoice, args={"filtered_children": rows} if rows else None)
	dunning.posting_date = day
	_use_type(dunning, dunning_type)
	return dunning


def _due_case(
	sales_invoice: str,
	rows: list[str],
	dunning_type: str,
	day: date,
	expected_outstanding=None,
	expected_level_reached=None,
):
	"""The case of the rows due on the day for the Dunning Type, or a refusal with its code. Where no rows are named,
	the case of the invoice due for the Dunning Type."""
	invoice = frappe.get_doc(INVOICE, sales_invoice)
	_check_level(dunning_type, invoice.company, invoice.customer)
	cases = [case for case in cases_of(invoice, day) if case.state == levels.DUE]
	if rows:
		case = next((case for case in cases if sorted(case.rows) == sorted(rows)), None)
	else:
		case = next((case for case in cases if case.level.name == dunning_type), cases[0] if cases else None)
	if case is None:
		refuse(levels.ROWS_CODE, levels.ROWS_DIFFER, ", ".join(rows) or sales_invoice, sales_invoice, day)
	if case.level.name != dunning_type:
		refuse(levels.NOT_DUE_CODE, levels.NOT_DUE, dunning_type, sales_invoice, day)
	if expected_outstanding is not None and case.outstanding != Decimal(str(expected_outstanding)):
		refuse(
			levels.OUTSTANDING_CODE,
			levels.OUTSTANDING_CHANGED,
			sales_invoice,
			case.outstanding,
			expected_outstanding,
		)
	if expected_level_reached is not None and case.reached != int(expected_level_reached):
		refuse(
			levels.LEVEL_CHANGED_CODE,
			levels.LEVEL_CHANGED,
			sales_invoice,
			case.reached,
			expected_level_reached,
		)
	return case


def make_dunning(
	sales_invoice: str,
	payment_schedules: list[str],
	dunning_type: str,
	posting_date: date | None = None,
	submit: bool = False,
	expected_outstanding: Decimal | None = None,
	expected_level_reached: int | None = None,
) -> str:
	"""Makes the Dunning of the rows at the level due for them, with ERPNext and the Dunning Type; its charges follow
	from the level when it is validated. The invoice is locked; the level must be the next one due for exactly these
	rows on the day, which is not after today, and what is outstanding and the level reached must be as expected
	where given. A second call for the same case and day returns the Dunning the first made; where submit is asked, a
	draft of it is checked again, validated anew and submitted (a draft another transaction made after this one began
	to read cannot be read whole yet and is refused with draft_exists), and a draft of the case of another day is
	refused. Refusals are
	DunningRefused with a stable code."""
	frappe.has_permission(DUNNING, "create", throw=True)
	if submit:
		frappe.has_permission(DUNNING, "submit", throw=True)
	day = getdate(posting_date) if posting_date else getdate()
	rows = [row for row in payment_schedules or () if row]
	existing, case = _plan(
		sales_invoice, rows, dunning_type, day, expected_outstanding, expected_level_reached, lock=True
	)
	if existing and case is None:
		return existing.name
	if existing and not submit:
		return existing.name
	if existing:
		draft = frappe.get_doc(DUNNING, existing.name, for_update=True)
		if not draft.get("overdue_payments"):
			refuse(levels.DRAFT_CODE, levels.DRAFT_EXISTS, existing.name, existing.posting_date)
		draft.save()
		draft.submit()
		return draft.name
	dunning = _build(sales_invoice, [row for row in case.rows if row], dunning_type, day)
	dunning.insert()
	if submit:
		dunning.submit()
	return dunning.name


def _preview_values(dunning, existing, dunning_type: str) -> dict:
	"""What a validated Dunning claims, as preview_dunning returns it."""
	return {
		"existing": existing.name if existing else None,
		"currency": dunning.currency,
		"flat_sum": _decimal(dunning.dunning_fee),
		"total_interest": _decimal(dunning.total_interest),
		"dunning_amount": _decimal(dunning.dunning_amount),
		"grand_total": _decimal(dunning.grand_total),
		"payment_deadline": getdate(dunning.payment_deadline) if dunning.payment_deadline else None,
		"interest_problem": dunning.interest_problem or None,
		"charges_note": dunning.charges_note or None,
		"letter_title": dunning.letter_title or None,
		"actions": actions_of(dunning_type),
		"periods": [_period(row) for row in dunning.interest_periods],
	}


def drafts_of(invoices, dunning_types) -> dict[tuple, frappe._dict]:
	"""The draft Dunnings of the invoices for the Dunning Types, in one query, by (invoice, type, rows): what
	make_dunning finds for a case before it makes a Dunning. The rows are the payment-schedule rows, sorted."""
	invoices, dunning_types = list(invoices), list(dunning_types)
	if not invoices or not dunning_types:
		return {}
	dunning = frappe.qb.DocType(DUNNING)
	payment = frappe.qb.DocType(OVERDUE_PAYMENT)
	grouped: dict[str, frappe._dict] = {}
	for row in (
		frappe.qb.from_(payment)
		.join(dunning)
		.on(dunning.name == payment.parent)
		.select(
			dunning.name,
			dunning.posting_date,
			dunning.dunning_type,
			dunning.grand_total,
			dunning.currency,
			dunning.payment_deadline,
			payment.sales_invoice,
			payment.payment_schedule,
		)
		.where(payment.parenttype == DUNNING)
		.where(payment.sales_invoice.isin(invoices))
		.where(dunning.dunning_type.isin(dunning_types))
		.where(dunning.docstatus == 0)
		.run(as_dict=True)
	):
		found = grouped.setdefault(
			row.name,
			frappe._dict(
				name=row.name,
				posting_date=getdate(row.posting_date),
				dunning_type=row.dunning_type,
				grand_total=flt(row.grand_total),
				currency=row.currency,
				payment_deadline=row.payment_deadline,
				sales_invoice=row.sales_invoice,
				rows=[],
			),
		)
		if row.payment_schedule:
			found.rows.append(row.payment_schedule)
	return {
		(found.sales_invoice, found.dunning_type, tuple(sorted(found.rows))): found
		for found in grouped.values()
	}


def preview_case(sales_invoice: str, rows: list[str], dunning_type: str, day: date) -> dict:
	"""What the Dunning of a case the scan found due would claim, without checking the case again: for the report,
	whose scan has just read it."""
	dunning = _build(sales_invoice, [row for row in rows if row], dunning_type, day)
	dunning.run_method("validate")
	return _preview_values(dunning, None, dunning_type)


def preview_dunning(
	sales_invoice: str,
	payment_schedules: list[str],
	dunning_type: str,
	posting_date: date | None = None,
	expected_outstanding: Decimal | None = None,
	expected_level_reached: int | None = None,
) -> dict:
	"""What the Dunning of the case would claim, without inserting anything: flat sum, interest per period, totals,
	deadline and why interest cannot be computed, in the currency of the Dunning; `existing` names the Dunning of the
	same case and day that make_dunning would return instead of making one. It refuses what make_dunning refuses, with
	the same codes, as it takes the same path (_plan) and validates the Dunning it would make."""
	frappe.has_permission(INVOICE, "read", sales_invoice, throw=True)
	day = getdate(posting_date) if posting_date else getdate()
	rows = [row for row in payment_schedules or () if row]
	existing, case = _plan(
		sales_invoice, rows, dunning_type, day, expected_outstanding, expected_level_reached
	)
	if case is None:
		dunning = frappe.get_doc(DUNNING, existing.name)
	else:
		dunning = _build(sales_invoice, [row for row in case.rows if row], dunning_type, day)
		dunning.run_method("validate")
	return _preview_values(dunning, existing, dunning_type)


PERIOD_TEXTS = ("sales_invoice", "payment_schedule", "series_title", "carried_from")
PERIOD_AMOUNTS = ("outstanding", "reference_rate", "spread", "rate", "amount")


def _period(row) -> dict:
	"""An interest period as other apps read it: money and rates as Decimal, as the interfaces page promises."""
	return {
		**{key: row.get(key) for key in PERIOD_TEXTS},
		"from_date": getdate(row.from_date) if row.get("from_date") else None,
		"to_date": getdate(row.to_date) if row.get("to_date") else None,
		"days": int(row.get("days") or 0),
		**{key: _decimal(row.get(key)) for key in PERIOD_AMOUNTS},
	}


def consumer_notice(sales_invoice: str) -> bool:
	"""Whether an app says the invoice pointed a consumer to default 30 days after due date and receipt."""
	return any(frappe.get_attr(path)(sales_invoice) for path in frappe.get_hooks(NOTICE_HOOK))


def _row_amounts(invoice) -> list[tuple[str, Decimal]]:
	"""The rows of the invoice with their amounts in the currency of the Dunning, in the order ERPNext pays them."""
	if invoice.get("payment_schedule"):
		return [
			(row.name, _decimal(row.payment_amount))
			for row in sorted(invoice.payment_schedule, key=lambda row: row.idx)
		]
	return [(levels.WHOLE_INVOICE, _decimal(invoice.rounded_total or invoice.grand_total))]


def _entries(invoice) -> list[tuple[date | None, Decimal]]:
	"""What lowers or raises the invoice, from the payment ledger, in the currency of its receivable account: a
	payment lowers it from its day; a credit note or return lowers it from the start (no interest on a part credited
	later); a debit note or a reversing entry raises it from its day."""
	ledger = frappe.qb.DocType("Payment Ledger Entry")
	rows = (
		frappe.qb.from_(ledger)
		.select(ledger.posting_date, ledger.amount_in_account_currency, ledger.voucher_type)
		.where(ledger.against_voucher_type == INVOICE)
		.where(ledger.against_voucher_no == invoice.name)
		.where(ledger.voucher_no != invoice.name)
		.where(ledger.delinked == 0)
		.run()
	)
	found = []
	for day, amount, voucher_type in rows:
		value = -_decimal(amount)
		found.append((None if voucher_type == INVOICE and value > 0 else getdate(day), value))
	return found


def timelines(invoice) -> dict[str, list]:
	"""The balance of each row of the invoice over time, where the invoice is in the currency of its receivable
	account; empty otherwise."""
	if (invoice.get("party_account_currency") or invoice.currency) != invoice.currency:
		return {}
	return levels.balances(_row_amounts(invoice), _entries(invoice))


def _flat_sum(doc, level: dict, past: list, consumer: bool, defaulted: dict) -> Decimal:
	"""The flat sum of the Dunning in the currency of the company, once per invoice or once per instalment; none for
	rows whose charges an earlier Dunning waived."""
	from erpnext.accounts.doctype.dunning.dunning import get_paid_dunning_amounts

	paid = get_paid_dunning_amounts({item.dunning for item in past}) if past else {}
	per_instalment = level["flat_sum_basis"] == levels.PER_INSTALMENT
	total = Decimal(0)
	for (invoice, row), in_default in defaulted.items():
		rows = (
			{row}
			if per_instalment
			else {
				item.payment_schedule or levels.WHOLE_INVOICE
				for item in doc.overdue_payments
				if item.sales_invoice == invoice
			}
		)
		earlier = [item for item in past if item.sales_invoice == invoice]
		mine = {item.dunning: item for item in earlier if item.row in rows}
		others = (
			{} if per_instalment else {item.dunning: item for item in earlier if item.dunning not in mine}
		)
		if any(item.without_charges for item in mine.values()):
			continue
		charged = [item for item in mine.values() if item.fee > 0]
		total += claim.flat_sum(
			level["dunning_fee"],
			max((item.fee for item in charged), default=Decimal(0)),
			sum((_decimal(paid.get(item.dunning, 0)) for item in charged), Decimal(0)),
			max((item.fee for item in others.values()), default=Decimal(0)),
			consumer=consumer,
			defaulted=in_default,
		)
	return total


def _groups(doc, level: dict, starts: dict, posting: date) -> dict:
	"""Whether each invoice (or each instalment, per the level) of the Dunning is in default on its date."""
	per_instalment = level["flat_sum_basis"] == levels.PER_INSTALMENT
	found: dict = {}
	for row in doc.overdue_payments:
		key = (
			(row.sales_invoice, row.payment_schedule or levels.WHOLE_INVOICE)
			if per_instalment
			else (
				row.sales_invoice,
				"",
			)
		)
		found[key] = found.get(key, False) or claim.in_default(starts.get(row.name), posting)
	return found


def _interest_of_row(
	row, series: str, spread: Decimal, first: date, posting: date, timeline
) -> tuple[list, str, str]:
	"""The interest periods of a row by balance and reference rate, the problem that keeps them from being known, and a
	note where the reconstructed balance does not explain what is outstanding now: then the lower of the two runs for
	the whole period."""
	key = row.payment_schedule or levels.WHOLE_INVOICE
	line = timeline.get(key)
	outstanding = _decimal(row.outstanding)
	note = ""
	if line and abs(line[-1][1] - outstanding) <= Decimal("0.01"):
		segments = levels.balance_segments(line, first, posting)
	else:
		lower = min(line[-1][1], outstanding) if line else outstanding
		segments = [(first, posting, lower)] if lower > 0 else []
		if line:
			note = _(levels.BALANCE_FALLBACK).format(row.idx, lower)
	found = []
	for start, end, balance in segments:
		periods = reference_rates.default_interest(balance, start, end, series, spread)
		if periods is None:
			return [], _(levels.RATE_UNKNOWN).format(row.idx, series, start, end), note
		found += [(balance, period) for period in periods]
	return found, "", note


def _booked_after(invoice: str, day: date) -> date | None:
	"""The latest day after `day` with an entry on the invoice in the payment ledger, if any."""
	ledger = frappe.qb.DocType("Payment Ledger Entry")
	found = (
		frappe.qb.from_(ledger)
		.select(ledger.posting_date)
		.where(ledger.against_voucher_type == INVOICE)
		.where(ledger.against_voucher_no == invoice)
		.where(ledger.voucher_no != invoice)
		.where(ledger.delinked == 0)
		.where(ledger.posting_date > day)
		.orderby(ledger.posting_date, order=frappe.qb.desc)
		.limit(1)
		.run(pluck=True)
	)
	return getdate(found[0]) if found else None


def _credited_since(invoice: str, day: date) -> bool:
	"""Whether a credit note or return against the invoice is dated after the day."""
	ledger = frappe.qb.DocType("Payment Ledger Entry")
	return bool(
		frappe.qb.from_(ledger)
		.select(ledger.name)
		.where(ledger.against_voucher_type == INVOICE)
		.where(ledger.against_voucher_no == invoice)
		.where(ledger.voucher_no != invoice)
		.where(ledger.voucher_type == INVOICE)
		.where(ledger.delinked == 0)
		.where(ledger.posting_date > day)
		.limit(1)
		.run()
	)


def _rates_corrected(dunning: str) -> bool:
	"""Whether a reference rate an earlier Dunning computed with differs from what its series says now."""
	series = frappe.db.get_value(
		DUNNING_TYPE, frappe.db.get_value(DUNNING, dunning, "dunning_type"), "reference_interest_rate"
	)
	if not series:
		return False
	values = reference_rates.stored(series)
	for period in frappe.get_all(
		"Dunning Interest Period",
		filters={"parent": dunning, "parenttype": DUNNING, "carried_from": ("is", "not set")},
		fields=["from_date", "reference_rate"],
	):
		now = rates.rate_on(values, getdate(period.from_date))
		if now is None or abs(now - _decimal(period.reference_rate)) > Decimal("0.0001"):
			return True
	return False


def _not_carried(item, level: dict, spread: Decimal, kind: str, consumer: bool) -> str:
	"""Why the charges of an earlier Dunning may not be carried forward, or "": the legal basis compared is the one the
	earlier Dunning recorded when it was computed, not its Dunning Type as it is today."""
	if item.status == "Resolved":
		return levels.REASON_RESOLVED
	if item.without_charges:
		return levels.REASON_WAIVED
	if consumer:
		return levels.REASON_CONSUMER
	if (item.customer_kind or "") != kind:
		return levels.REASON_KIND
	basis = (item.interest_series or None, _decimal(item.applied_spread), item.applied_flat_sum_basis or "")
	if basis != (level["reference_interest_rate"], spread, level["flat_sum_basis"]):
		return levels.REASON_BASIS
	if _credited_since(item.sales_invoice, item.posting_date):
		return levels.REASON_CREDIT
	if _rates_corrected(item.dunning):
		return levels.REASON_RATE
	return ""


def _carry_forward(
	doc, past: list, precision, level: dict, spread: Decimal, kind: str, consumer: bool
) -> list[str]:
	"""A Dunning never claims less than what is unpaid of the charges of an earlier Dunning of the same rows, so that
	paying it settles that one too: the difference is carried forward as a period of its own on the last row, but only
	where those charges are still owed on the same footing (same customer kind and legal basis, not resolved, waived or
	credited since, rates not corrected, never towards a consumer). Otherwise the Dunning stands on its own, and a note
	names the earlier Dunning, which the table charges_not_carried keeps with the code of the reason. Returns the
	notes."""
	from erpnext.accounts.doctype.dunning.dunning import get_paid_dunning_amounts

	mine = {(row.sales_invoice, row.payment_schedule or levels.WHOLE_INVOICE) for row in doc.overdue_payments}
	earlier: dict[str, set] = {}
	amounts: dict[str, frappe._dict] = {}
	for item in past:
		earlier.setdefault(item.dunning, set()).add((item.sales_invoice, item.row))
		amounts[item.dunning] = item
	paid = get_paid_dunning_amounts(set(earlier)) if earlier else {}
	unpaid = {
		name: flt(amounts[name].dunning_amount)
		- flt(paid.get(name, 0)) / (flt(amounts[name].conversion_rate) or 1)
		for name, rows in earlier.items()
		if rows <= mine
	}
	doc.validate_totals()
	notes, carried = [], (0, None)
	for name, amount in sorted(unpaid.items(), key=lambda item: -item[1]):
		if flt(amount - flt(doc.dunning_amount), precision) <= 0:
			continue
		reason = _not_carried(amounts[name], level, spread, kind, consumer)
		if reason:
			notes.append(_(levels.NOT_CARRIED).format(name, _(reason)))
			doc.append(NOT_CARRIED_TABLE, {"dunning": name, "reason": levels.REASON_CODES[reason]})
		elif not carried[1]:
			carried = (amount, name)
	missing = flt(carried[0] - flt(doc.dunning_amount), precision)
	if carried[1] and missing > 0 and doc.overdue_payments:
		last = doc.overdue_payments[-1]
		day = amounts[carried[1]].posting_date
		doc.append(
			"interest_periods",
			{
				"sales_invoice": last.sales_invoice,
				"payment_schedule": last.payment_schedule,
				"from_date": day,
				"to_date": day,
				"days": 0,
				"outstanding": last.outstanding,
				"amount": missing,
				"carried_from": carried[1],
			},
		)
		last.interest = flt(flt(last.interest) + missing, precision)
		doc.validate_totals()
	return notes


def _consumer_spread(series: str | None, spread: Decimal, consumer: bool) -> Decimal:
	"""The spread a Dunning computes: towards a consumer never more than the highest consumer spread of the series."""
	if not consumer or not series:
		return spread
	limit = frappe.db.get_value(reference_rates.DOCTYPE, series, "consumer_spread_limit")
	return min(spread, _decimal(limit)) if flt(limit) else spread


def letter_language(doc) -> str | None:
	"""The one language a new Dunning's letter is in, for title, body, closing and the title of the reference rate:
	the customer's print language, as ERPNext copies it to an invoice made in the form; else the invoice's; and where
	the Dunning Type has no letter text in it, the language of its default letter text."""
	rows = frappe.get_all(
		LETTER_TEXT,
		filters={"parent": doc.dunning_type, "parenttype": DUNNING_TYPE},
		fields=["language", "is_default_language"],
		order_by="idx asc",
	)
	if not rows:
		return doc.get("language")
	wanted = frappe.db.get_value("Customer", doc.customer, "language") or doc.get("language")
	if wanted in {row.language for row in rows}:
		return wanted
	return next((row.language for row in rows if row.is_default_language), rows[0].language)


def letter_title_of(dunning_type: str | None, language: str | None) -> str | None:
	"""The title the letter text of the Dunning Type prints in the language, chosen as ERPNext chooses the letter text:
	the row of the language, or the default row where the Dunning names none."""
	if not dunning_type:
		return None
	filters = {"parent": dunning_type, "parenttype": DUNNING_TYPE}
	filters |= {"language": language} if language else {"is_default_language": 1}
	return frappe.db.get_value(LETTER_TEXT, filters, "letter_title") or None


def _letter_state(doc) -> tuple:
	"""What a Dunning's letter says: its claim, deadline, customer kind, waiver, language and type."""
	return (
		flt(doc.get("dunning_fee"), 2),
		flt(doc.get("total_interest"), 2),
		str(getdate(doc.payment_deadline) if doc.get("payment_deadline") else ""),
		doc.get("customer_kind") or "",
		frappe.utils.cint(doc.get("without_charges")),
		doc.get("language") or "",
		doc.get("dunning_type") or "",
	)


def _fingerprint(doc) -> str:
	"""The words of the letter text as last rendered, so that a person's edit is recognised whatever the editor does to
	the markup."""
	import hashlib

	words = " ".join(
		(
			frappe.utils.strip_html(doc.get("body_text") or "")
			+ " "
			+ frappe.utils.strip_html(doc.get("closing_text") or "")
		).split()
	)
	return hashlib.sha256(words.encode()).hexdigest()


FIRST_EDIT = "forderungsbote_first_edit"


def _note_first_edit(doc) -> None:
	"""Before a new Dunning's values are computed: whether a person edited the letter text in the unsaved form, against
	the fingerprint the app stored when it rendered the text, or else against the text the level gives for the form's
	values; the fingerprint expected is kept in the flags for the render."""
	if doc.get_doc_before_save() is not None:
		return
	if not " ".join(frappe.utils.strip_html(doc.get("body_text") or "").split()):
		return
	expected = doc.get("letter_fingerprint") or _template_fingerprint(doc)
	if expected and expected != _fingerprint(doc):
		doc.flags[FIRST_EDIT] = expected


def _template_fingerprint(doc, values: dict | None = None) -> str | None:
	"""The fingerprint of the text the Dunning's level gives in its language, rendered with the Dunning's values (or
	the values given); None where the level has no letter text."""
	from erpnext.accounts.doctype.dunning_letter_text.dunning_letter_text import render_letter_text

	filters = {"parent": doc.dunning_type, "parenttype": DUNNING_TYPE}
	filters |= {"language": doc.language} if doc.get("language") else {"is_default_language": 1}
	row = frappe.db.get_value(LETTER_TEXT, filters, ["body_text", "closing_text"], as_dict=True)
	if not row:
		return None
	context = values or doc.as_dict()
	rendered = frappe._dict(
		body_text=render_letter_text(row.body_text, context, doc.dunning_type) if row.body_text else "",
		closing_text=render_letter_text(row.closing_text, context, doc.dunning_type)
		if row.closing_text
		else "",
	)
	return _fingerprint(rendered)


def _keep_first_edit(doc, expected: str) -> None:
	"""On the first save, a text a person edited in the unsaved form stays; the fingerprint of the level's text for
	what the Dunning claims is kept, so that the edit is recognised from then on, and the text is marked as not
	renewed where that claim differs from the one the form's text was made for."""
	doc.letter_fingerprint = _template_fingerprint(doc)
	doc.letter_outdated = 1 if doc.letter_fingerprint != expected else 0


def note_letter_edited(doc, method: str | None = None) -> None:
	"""Tells the form of a draft whether its letter text was edited by hand since it was rendered, or is marked as not
	renewed, so that the form asks before a new letter replaces it; a text without a fingerprint counts as edited."""
	if doc.docstatus != 0 or doc.is_new():
		return
	fingerprint = doc.get("letter_fingerprint")
	doc.set_onload(
		"letter_edited",
		bool(doc.get("letter_outdated") or not fingerprint or fingerprint != _fingerprint(doc)),
	)


@frappe.whitelist(methods=["POST"])
def render_unsaved_letter(doc: str | dict) -> dict:
	"""The letter of an unsaved Dunning of a level, or of a draft in the state its form shows, as the server computes
	it, for the form: body, closing, printed title, deadline, language and the fingerprint of the words, so that a
	person edits the real text with its deadline and figures, whatever the form's text is now (the form asks before it
	replaces an edit). Writes nothing; empty for a type without a level, and the refusal's sentence where the case is
	refused."""
	values = json.loads(doc) if isinstance(doc, str) else dict(doc)
	saved = values.get("name") and frappe.db.exists(DUNNING, values["name"])
	if saved:
		frappe.has_permission(DUNNING, "write", values["name"], throw=True)
		if frappe.db.get_value(DUNNING, values["name"], "docstatus") != 0:
			frappe.throw(_(levels.NOT_A_DRAFT).format(values["name"]))
	else:
		frappe.has_permission(DUNNING, "create", throw=True)
	dunning = frappe.get_doc(values)
	if not level_of(dunning.get("dunning_type")) or not dunning.get("customer"):
		return {}
	dunning.update({"body_text": None, "closing_text": None, "letter_fingerprint": None})
	try:
		with quietly():
			dunning.run_method("validate")
	except frappe.ValidationError as error:
		return {"problem": str(error)}
	return {
		"body_text": dunning.body_text,
		"closing_text": dunning.closing_text,
		"letter_title": dunning.letter_title,
		"language": dunning.language,
		"payment_deadline": dunning.payment_deadline,
		"letter_fingerprint": _fingerprint(dunning),
	}


@frappe.whitelist(methods=["POST"])
def mark_letter_text_checked(dunning: str) -> None:
	"""A person confirms a draft's hand-edited letter text against its changed claim: the mark is lifted without a
	change of the text, and the timeline of the Dunning says who did so and when."""
	doc = frappe.get_doc(DUNNING, dunning)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_(levels.NOT_A_DRAFT).format(dunning))
	doc.db_set("letter_outdated", 0)
	doc.add_comment("Info", _(levels.LETTER_CHECKED_NOTE))


def _render_letter(doc) -> None:
	"""Renders the letter text again where what it says changed against the stored Dunning; a text a person edited
	since it was last rendered is kept, marked as not renewed and named on saving. The mark is lifted only by a change
	of the words of the text, by Letter Text Checked (mark_letter_text_checked) or by Create Letter Again. On the first save an
	edit made in the unsaved form is recognised against the text the level gives."""
	before = doc.get_doc_before_save()
	if before is None and doc.flags.get(FIRST_EDIT):
		_keep_first_edit(doc, doc.flags[FIRST_EDIT])
		return
	if doc.get("letter_outdated") and before is not None and _fingerprint(before) != _fingerprint(doc):
		doc.letter_outdated = 0
	if before is not None and _letter_state(before) == _letter_state(doc):
		return
	if before is not None and doc.get("letter_fingerprint") and doc.letter_fingerprint != _fingerprint(doc):
		doc.letter_outdated = 1
		frappe.msgprint(_(levels.LETTER_KEPT), indicator="orange", alert=True)
		return
	doc.get_dunning_letter_text()
	doc.letter_fingerprint = _fingerprint(doc)
	doc.letter_outdated = 0


@frappe.whitelist(methods=["POST"])
def create_letter_again(dunning: str) -> None:
	"""Replaces a draft's letter text with the text of its level for what it claims now, also where a person edited it."""
	doc = frappe.get_doc(DUNNING, dunning)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_(levels.NOT_A_DRAFT).format(dunning))
	doc.get_dunning_letter_text()
	doc.letter_fingerprint = _fingerprint(doc)
	doc.letter_outdated = 0
	doc.save()


def charge(doc, method: str | None = None) -> None:
	"""The hook on the validation of a Dunning: for a Dunning whose type has a level, the level must fit the customer
	and the Dunning comes after every earlier one of its rows; each row carries interest from the start of default of
	the level by balance, never before ERPNext's interest_from nor before the day after a waived earlier Dunning, split
	at every change of the reference rate and stored in interest_periods, rounded so that the periods add up to the
	row, towards a consumer at no more than the consumer spread of the series; the fee is the flat sum as the level
	says; unpaid charges of an earlier Dunning are carried forward where they are still owed on the same footing; the
	deadline follows. A waiver on the Dunning sets interest and fee to nothing."""
	level = level_of(doc.get("dunning_type"))
	if not level:
		doc.letter_title = letter_title_of(doc.get("dunning_type"), doc.get("language"))
		return
	if doc.is_new():
		_note_first_edit(doc)
		doc.language = letter_language(doc)
	doc.letter_title = letter_title_of(doc.get("dunning_type"), doc.get("language"))
	_check_level(level["dunning_type"], doc.company, doc.customer)
	consumer = is_consumer(doc.customer)
	kind = levels.kind_of(consumer)
	posting = getdate(doc.posting_date)
	invoices = {row.sales_invoice for row in doc.overdue_payments if row.sales_invoice}
	keys = {(row.sales_invoice, row.payment_schedule or levels.WHOLE_INVOICE) for row in doc.overdue_payments}
	past = history(invoices, exclude=doc.name or "")
	later = [item for item in past if (item.sales_invoice, item.row) in keys and item.posting_date > posting]
	if later:
		refuse(levels.DATE_CODE, levels.DATE_BEFORE, posting, later[0].dunning, later[0].posting_date)
	past = [item for item in past if item.posting_date <= posting]
	for name in sorted(invoices):
		booked = _booked_after(name, posting)
		if booked:
			refuse(levels.BOOKED_AFTER_CODE, levels.BOOKED_AFTER, name, posting, booked)
	try:
		rule = claim.rule_named(reference_rates.rules(), level["interest_start"])
	except ValueError:
		refuse(levels.UNKNOWN_RULE_CODE, levels.UNKNOWN_RULE, level["interest_start"], level["dunning_type"])
	deadline = levels.payment_deadline(posting, level["payment_days"])
	doc.payment_deadline = deadline
	doc.customer_kind = kind
	series = level["reference_interest_rate"]
	spread = _consumer_spread(series, level["interest_spread"], consumer)
	doc.interest_series = series
	doc.applied_spread = float(spread)
	doc.applied_flat_sum_basis = level["flat_sum_basis"]
	doc.set("interest_periods", [])
	doc.interest_problem = None
	doc.charges_note = None
	doc.set(NOT_CARRIED_TABLE, [])
	precision = doc.overdue_payments[0].precision("interest") if doc.overdue_payments else 2
	if doc.get("without_charges"):
		if not (doc.get("waiver_reason") or "").strip():
			frappe.throw(_(levels.WAIVER_REASON))
		for row in doc.overdue_payments:
			row.interest = 0
		doc.dunning_fee = 0
		doc.rate_of_interest = 0
		doc.validate_totals()
		_render_letter(doc)
		return
	documents = {name: frappe.get_doc(INVOICE, name) for name in invoices}
	notices = {name: consumer and consumer_notice(name) for name in invoices}
	series_title = reference_rates.printed_title(series, doc.get("language")) if series else None
	starts: dict = {}
	problems, notes = [], []
	last_rate = Decimal(0)
	for row in doc.overdue_payments:
		invoice = documents[row.sales_invoice]
		key = row.payment_schedule or levels.WHOLE_INVOICE
		mine = [item for item in past if item.sales_invoice == row.sales_invoice and item.row == key]
		reminders = [Reminder(item.posting_date, item.deadline) for item in mine]
		due = getdate(row.due_date)
		start = claim.default_start(
			rule, due, getdate(invoice.posting_date), consumer, notices[row.sales_invoice], reminders
		)
		starts[row.name] = start
		first = levels.first_interest_day(start, getdate(row.interest_from or row.due_date))
		waived = [item.posting_date for item in mine if item.without_charges]
		if first and waived:
			first = max(first, max(waived) + timedelta(days=1))
		periods = []
		if series and first and first <= posting:
			periods, problem, note = _interest_of_row(row, series, spread, first, posting, timelines(invoice))
			problems += [problem] if problem else []
			notes += [note] if note else []
		amounts = levels.rounded([period.amount for _balance, period in periods], precision or 2)
		for (balance, period), amount in zip(periods, amounts, strict=True):
			doc.append(
				"interest_periods",
				{
					"sales_invoice": row.sales_invoice,
					"payment_schedule": row.payment_schedule,
					"from_date": period.from_date,
					"to_date": period.to_date,
					"days": period.days,
					"outstanding": float(balance),
					"reference_rate": float(period.reference_rate),
					"spread": float(period.spread),
					"rate": float(period.rate),
					"series_title": series_title,
					"amount": float(amount),
				},
			)
			last_rate = period.rate
		row.interest_from = first - timedelta(days=1) if first and first <= posting else posting
		row.interest = float(sum(amounts, Decimal(0)))
	doc.rate_of_interest = float(last_rate)
	fee = _flat_sum(doc, level, past, consumer, _groups(doc, level, starts, posting))
	doc.dunning_fee = flt(float(fee) / (flt(doc.conversion_rate) or 1), doc.precision("dunning_fee"))
	doc.interest_problem = "\n".join(problems) or None
	notes += _carry_forward(doc, past, precision, level, spread, kind, consumer)
	doc.charges_note = "\n".join(notes) or None
	doc.validate_totals()
	_render_letter(doc)


def missing_in_letter(doc) -> list[str]:
	"""The values the level's letter text prints outside a condition (such as the deadline) that the Dunning's letter
	text lacks, as they would print: an edited or half-rendered text missing them is not submitted. Both are read as a
	reader sees them, so that a value with markup characters is found."""
	filters = {"parent": doc.dunning_type, "parenttype": DUNNING_TYPE}
	filters |= {"language": doc.language} if doc.get("language") else {"is_default_language": 1}
	row = frappe.db.get_value(LETTER_TEXT, filters, ["body_text", "closing_text"], as_dict=True)
	if not row:
		return []
	words = _plain(doc.get("body_text")) + " " + _plain(doc.get("closing_text"))
	missing = []
	for value in _printed_values((row.body_text or "") + (row.closing_text or ""), doc.as_dict()):
		value = _plain(value)
		if value and value not in words:
			missing.append(value)
	return missing


def _plain(text: str | None) -> str:
	"""The words of a letter text as a reader sees them: without markup, entities resolved, spaces of any kind as one."""
	return " ".join(html.unescape(frappe.utils.strip_html(text or "")).split())


def _printed_values(template: str, context: dict) -> list[str]:
	"""What the expressions of the letter template print that stand outside every block (a condition, a loop, a macro),
	each rendered as the letter renders it; an expression that uses a variable the template sets is left out, as is
	one that cannot be rendered alone."""
	from erpnext.accounts.doctype.dunning_letter_text.dunning_letter_text import get_letter_environment
	from jinja2 import TemplateSyntaxError, nodes

	environment = get_letter_environment()
	try:
		tree = environment.parse(template)
	except TemplateSyntaxError:
		return []
	assigned = {name.name for name in tree.find_all(nodes.Name) if name.ctx == "store"}
	values = []
	for output in tree.body:
		if not isinstance(output, nodes.Output):
			continue
		for expression in output.nodes:
			if isinstance(expression, nodes.TemplateData):
				continue
			names = [expression, *expression.find_all(nodes.Name)]
			if any(isinstance(name, nodes.Name) and name.name in assigned for name in names):
				continue
			alone = nodes.Template([nodes.Output([expression], lineno=1)], lineno=1)
			alone.set_environment(environment)
			value = _render_alone(environment, alone, context)
			if value is not None:
				values.append(value)
	return values


def _render_alone(environment, template, context: dict) -> str | None:
	from frappe.utils.jinja import safe_render_flags

	try:
		with safe_render_flags():
			return environment.from_string(template).render(context)
	except Exception:
		return None


def before_submit(doc, method: str | None = None) -> None:
	"""A Dunning whose interest cannot be computed is not submitted (code rate_unknown), nor one whose hand-edited
	letter text was kept although what it claims changed since (code letter_outdated): its letter would not fit its
	figures; nor one whose letter text lacks a value its level prints (code letter_incomplete), whatever the mark."""
	if not level_of(doc.get("dunning_type")):
		return
	if doc.get("interest_problem"):
		refuse(levels.RATE_UNKNOWN_CODE, levels.NOT_SUBMITTABLE, doc.interest_problem)
	if doc.get("letter_outdated"):
		refuse(levels.LETTER_OUTDATED_CODE, levels.LETTER_OUTDATED)
	missing = missing_in_letter(doc)
	if missing:
		refuse(levels.LETTER_INCOMPLETE_CODE, levels.LETTER_INCOMPLETE, ", ".join(missing))


def validate_type(doc, method: str | None = None) -> None:
	"""A level keeps the rules of a set of levels: it waits at least one day longer than the level before it gives to
	pay, and the level after it does the same; a level for all or for consumers uses a series with a highest consumer
	spread and carries no more than it; each action names a channel an app declares, or none, and a dispatch rule an
	app offers for the level, or none; without a provider of rules the rule is not checked here (the setup check reports
	it)."""
	if not doc.get("dunning_level"):
		return
	this = Level(
		doc.name or "",
		int(doc.dunning_level),
		doc.customer_kind or levels.ALL,
		int(doc.wait_days or 0),
		int(doc.payment_days or 0),
	)
	others = [level for level in levels_of(doc.company) if level.name != doc.name]
	for level, before in levels.short_waits([this, *others]):
		if this in (level, before):
			frappe.throw(
				_(levels.WAIT_TOO_SHORT).format(level.number, before.payment_days + 1, before.number)
			)
	if this.customer_kind in (levels.ALL, levels.CONSUMER) and doc.get("reference_interest_rate"):
		limit = frappe.db.get_value(
			reference_rates.DOCTYPE, doc.reference_interest_rate, "consumer_spread_limit"
		)
		if not flt(limit):
			frappe.throw(_(levels.NO_CONSUMER_LIMIT).format(doc.reference_interest_rate))
		if _decimal(doc.interest_spread) > _decimal(limit):
			frappe.throw(_(levels.SPREAD_TOO_HIGH).format(limit, doc.reference_interest_rate))
	channels = set(frappe.get_hooks(CHANNEL_HOOK))
	for row in doc.get("dunning_actions") or ():
		if row.channel and row.channel not in channels:
			frappe.throw(_(levels.UNKNOWN_CHANNEL).format(row.idx, row.channel))
	offered = rule_names(doc.name or None)
	for row in doc.get("dunning_actions") or ():
		if row.dispatch_rule and offered is not None and row.dispatch_rule not in offered:
			frappe.throw(_(levels.UNKNOWN_RULE_NAME).format(row.idx, row.dispatch_rule))


def consumers_set_by_a_person() -> set[str]:
	"""The customers whose mark Consumer a person has changed: the field Consumer Set by Hand says so for every change
	saved since the app has it, and a Version of the customer that names the field for one saved before."""
	return set(frappe.get_all("Customer", filters={"consumer_set_by_hand": 1}, pluck="name")) | set(
		frappe.get_all(
			"Version", filters={"ref_doctype": "Customer", "data": ("like", '%"consumer"%')}, pluck="docname"
		)
	)


def individuals_not_marked() -> list[str]:
	"""The customers of type Individual not marked as consumers whose mark no person has changed."""
	by_person = consumers_set_by_a_person()
	return [
		name
		for name in frappe.get_all(
			"Customer", filters={"customer_type": "Individual", "consumer": 0}, pluck="name", order_by="name"
		)
		if name not in by_person
	]


def mark_individuals_as_consumers() -> list[str]:
	"""Marks as consumers the customers of type Individual that are not and whose mark no person has changed, without a
	Version of its own, so that running it again changes nothing. Returns them."""
	names = individuals_not_marked()
	for name in names:
		frappe.db.set_value("Customer", name, "consumer", 1, update_modified=False)
	return names


def _rows(doc) -> set[tuple[str, str]]:
	return {(row.sales_invoice, row.payment_schedule or levels.WHOLE_INVOICE) for row in doc.overdue_payments}


FOLLOWING = "forderungsbote_following_dunning_status"
RESOLVED = "Resolved"
UNRESOLVED = "Unresolved"


def _levelled(doc) -> bool:
	return doc.docstatus == 1 and bool(level_of(doc.get("dunning_type")))


def _settled(doc, seen: frozenset = frozenset()) -> bool:
	"""Whether a levelled Dunning is Resolved with its rows paid and its charges paid, waived, or settled through the
	successor that superseded it."""
	if doc.status != RESOLVED or doc.get_unpaid_overdue_payments():
		return False
	if doc.get_unpaid_base_dunning_amount(ignore_successors=True) <= 0:
		return True
	if not doc.superseded_by or doc.superseded_by in seen:
		return False
	successor = frappe.get_doc(DUNNING, doc.superseded_by)
	return _levelled(successor) and _settled(successor, seen | {doc.name})


def _related(doc, later: bool) -> list:
	"""The other submitted levelled Dunnings of the invoices of the Dunning that come after it (later) or before it, by
	date and then by when they were made, whose rows include its rows (later) or lie within them; the nearest first."""
	rows = _rows(doc)
	mine = (getdate(doc.posting_date), str(doc.creation))
	grouped: dict[str, set] = {}
	order: dict[str, tuple] = {}
	for item in history({invoice for invoice, _row in rows}, exclude=doc.name):
		grouped.setdefault(item.dunning, set()).add((item.sales_invoice, item.row))
		order[item.dunning] = (item.posting_date, str(item.creation))
	found = []
	for name, their in grouped.items():
		if (later and order[name] > mine and rows <= their) or (
			not later and order[name] < mine and their <= rows
		):
			found.append(name)
	return sorted(found, key=lambda name: order[name], reverse=not later)


def _supersedes(later, earlier) -> bool:
	"""Whether a settled later Dunning that covers the rows of an earlier one settles it too: where the later one is a
	waiver, where it recorded for the earlier one a reason why those charges are not owed any more (a consumer, a
	changed customer kind, a credit note or a corrected rate since), or where its charges are at least what is unpaid of
	the earlier one's. Another legal basis of the later level is no such reason."""
	if later.get("without_charges"):
		return True
	if any(
		row.dunning == earlier.name and row.reason in levels.NOT_OWED
		for row in later.get(NOT_CARRIED_TABLE) or ()
	):
		return True
	unpaid = earlier.get_unpaid_base_dunning_amount(ignore_successors=True)
	return flt(later.base_dunning_amount, 2) >= flt(unpaid, 2)


def _settled_successor(doc) -> str | None:
	"""A later levelled Dunning covering the rows of this one that is settled and settles it, the nearest first."""
	for name in _related(doc, later=True):
		later = frappe.get_doc(DUNNING, name)
		if _settled(later) and _supersedes(later, doc):
			return name
	return None


def _reopen(doc) -> None:
	"""A Dunning whose successor is no longer settled: superseded by another settled one, or open again where its rows
	or charges are unpaid."""
	successor = _settled_successor(doc)
	if successor:
		doc.db_set({"status": RESOLVED, "superseded_by": successor}, notify=True)
		return
	still_open = (
		bool(doc.get_unpaid_overdue_payments())
		or doc.get_unpaid_base_dunning_amount(ignore_successors=True) > 0
	)
	doc.db_set({"status": UNRESOLVED if still_open else RESOLVED, "superseded_by": None}, notify=True)


def follow_status(doc, method: str | None = None) -> None:
	"""The hook on every change of a Dunning, which ERPNext's status updates reach through db_set from every path
	(payment, journal entry, reconciliation, unreconciliation, credit note, cancellation). For a levelled Dunning:
	once it is settled, every earlier levelled Dunning whose rows it covers and that it settles (_supersedes) is resolved
	and superseded by it; when it stops being settled or
	is cancelled, those it superseded are opened again unless another settled successor covers them; and when ERPNext
	sets an earlier one back to Unresolved while a settled successor covers it, it is resolved again. A Dunning resolved
	by hand (Resolved without a successor while something is unpaid) is never changed, nor does it settle others."""
	if frappe.flags.get(FOLLOWING) or not level_of(doc.get("dunning_type")) or doc.docstatus == 0:
		return
	frappe.flags[FOLLOWING] = True
	try:
		if doc.docstatus == 1 and _settled(doc):
			for name in _related(doc, later=False):
				earlier = frappe.get_doc(DUNNING, name)
				if earlier.status != RESOLVED and _supersedes(doc, earlier):
					earlier.db_set({"status": RESOLVED, "superseded_by": doc.name}, notify=True)
			return
		for name in frappe.get_all(
			DUNNING, filters={"superseded_by": doc.name, "docstatus": 1}, pluck="name"
		):
			_reopen(frappe.get_doc(DUNNING, name))
		if doc.docstatus == 1 and doc.status == UNRESOLVED:
			successor = _settled_successor(doc)
			if successor:
				doc.db_set({"status": RESOLVED, "superseded_by": successor}, notify=True)
	finally:
		frappe.flags[FOLLOWING] = False


def note_consumer_by_hand(doc, method: str | None = None) -> None:
	"""A person saving a customer with a changed mark Consumer has decided it for good."""
	if not doc.is_new() and doc.has_value_changed("consumer"):
		doc.consumer_set_by_hand = 1


def set_consumer(doc, method: str | None = None) -> None:
	"""A new customer whose customer type is Individual is a consumer until someone says otherwise."""
	if not doc.get("consumer") and doc.get("customer_type") == "Individual":
		doc.consumer = 1


def rule_names(dunning_type: str | None = None) -> set[str] | None:
	"""The names of the dispatch rules the apps of the site offer for a Dunning of the Dunning Type, through the hook
	forderungsbote_dispatch_rules; None where no app registers a provider."""
	providers = frappe.get_hooks(RULE_HOOK)
	if not providers:
		return None
	found: set[str] = set()
	for path in providers:
		found |= {name for name in frappe.get_attr(path)(dunning_type) or () if name}
	return found


@frappe.whitelist()
def dispatch_rules(dunning_type: str | None = None) -> list[str]:
	"""The dispatch rules offered for the Dunning Type, for the field Dispatch Rule; empty without a provider."""
	return sorted(rule_names(dunning_type) or ())


def actions_of(dunning_type: str) -> list[dict]:
	"""The actions of a level in their order, with the default print format of Dunning where an action names none."""
	default_format = frappe.get_meta(DUNNING).default_print_format or "Standard"
	return [
		{
			"action": row.action,
			"channel": row.channel or None,
			"dispatch_rule": row.dispatch_rule or None,
			"print_format": row.print_format or default_format,
			"execution": row.execution or levels.BY_CONFIRMATION,
		}
		for row in frappe.get_all(
			ACTION,
			filters={"parenttype": DUNNING_TYPE, "parent": dunning_type, "parentfield": "dunning_actions"},
			fields=["action", "channel", "dispatch_rule", "print_format", "execution"],
			order_by="idx asc",
		)
	]


def dunning_actions(dunning: str) -> list[dict]:
	"""The actions of the level of the Dunning in their order; the default print format of Dunning where an action
	names none."""
	frappe.has_permission(DUNNING, "read", dunning, throw=True)
	dunning_type = frappe.db.get_value(DUNNING, dunning, "dunning_type")
	if not level_of(dunning_type):
		return []
	return actions_of(dunning_type)


def payment_deadline(dunning: str) -> date | None:
	"""The deadline the Dunning stores, set from the days to pay of its level when it is validated."""
	frappe.has_permission(DUNNING, "read", dunning, throw=True)
	found = frappe.db.get_value(DUNNING, dunning, ["payment_deadline", "dunning_type"], as_dict=True)
	if not found or not level_of(found.dunning_type) or not found.payment_deadline:
		return None
	return getdate(found.payment_deadline)


def dunning_level(dunning_type: str) -> dict | None:
	if dunning_type and frappe.db.exists(DUNNING_TYPE, dunning_type):
		frappe.has_permission(DUNNING_TYPE, "read", dunning_type, throw=True)
	level = level_of(dunning_type)
	return level | {"actions": actions_of(level["dunning_type"])} if level else None


@frappe.whitelist()
def warnings_of_level(dunning_type: str) -> list[str]:
	"""The warnings of the reference rate of a level, for the forms of Dunning Type and Dunning."""
	frappe.has_permission(DUNNING_TYPE, "read", dunning_type, throw=True)
	level = level_of(dunning_type)
	if not level or not level["reference_interest_rate"]:
		return []
	return reference_rates.warnings(level["reference_interest_rate"])


@frappe.whitelist()
def dispatch_channels() -> list[str]:
	return sorted(set(frappe.get_hooks(CHANNEL_HOOK)))


def _print_levels(company: str) -> dict[int, frappe._dict]:
	"""The titles, days to pay and texts the print app kept for the levels of the company, where its table exists."""
	if not frappe.db.table_exists(PRINT_LEVELS):
		return {}
	table = frappe.qb.DocType(PRINT_LEVELS)
	rows = (
		frappe.qb.from_(table)
		.select(table.level, table.title, table.days_to_pay, table.text)
		.where(table.parent == company)
		.run(as_dict=True)
	)
	return {int(row.level): row for row in rows if row.level}


def same_words() -> list[tuple[str, str, str]]:
	"""Letter texts of a level whose words equal those of another language of the same level, or that hold a text
	of the print app that the take-over puts into one language only: (level, language, other language)."""
	found = []
	kept_texts = {}
	if frappe.db.table_exists(PRINT_LEVELS):
		table = frappe.qb.DocType(PRINT_LEVELS)
		for row in frappe.qb.from_(table).select(table.parent, table.level, table.text).run(as_dict=True):
			if (row.text or "").strip():
				kept_texts[(row.parent, int(row.level or 0))] = _kept_text(row.text)
	for kind in frappe.get_all(
		DUNNING_TYPE,
		filters={"dunning_level": (">", 0)},
		fields=["name", "company", "dunning_level"],
		order_by="name",
	):
		rows = frappe.get_all(
			LETTER_TEXT,
			filters={"parent": kind.name, "parenttype": DUNNING_TYPE},
			fields=["language", "body_text"],
			order_by="idx",
		)
		words = {row.language: " ".join(frappe.utils.strip_html(row.body_text or "").split()) for row in rows}
		kept = kept_texts.get((kind.company, int(kind.dunning_level)))
		holding = [row.language for row in rows if kept and kept in (row.body_text or "")]
		for index, row in enumerate(rows):
			others = [
				other
				for other in rows[:index]
				if words[other.language] == words[row.language] and words[row.language]
			]
			if others:
				found.append((kind.name, row.language, others[0].language))
			elif row.language in holding[1:]:
				found.append((kind.name, row.language, holding[0]))
	return found


def defaults_without_level(company: str | None = None) -> list[frappe._dict]:
	"""The default Dunning Types without a level of the companies that have levels: a Dunning made from an invoice
	starts with the default type, so it would start without a level."""
	filters = {"is_default": 1, "dunning_level": ("in", (0, None))}
	if company:
		filters["company"] = company
	return [
		row
		for row in frappe.get_all(
			DUNNING_TYPE, filters=filters, fields=["name", "company"], order_by="company, name"
		)
		if frappe.db.exists(DUNNING_TYPE, {"company": row.company, "dunning_level": (">", 0)})
	]


def _take_default(company: str, names: list[str]) -> None:
	"""The first level of the names becomes the only default Dunning Type of the company, as a person chose in the
	dialog that loads the levels."""
	first = frappe.db.get_value(DUNNING_TYPE, {"name": ("in", names), "dunning_level": 1}, "name")
	if not first:
		return
	for name in frappe.get_all(DUNNING_TYPE, filters={"company": company, "is_default": 1}, pluck="name"):
		if name != first:
			frappe.db.set_value(DUNNING_TYPE, name, "is_default", 0)
	frappe.db.set_value(DUNNING_TYPE, first, "is_default", 1)


EXAMPLE = {
	"customer_name": "Muster Kunde AG",
	"customer_kind": levels.BUSINESS,
	"dunning_fee": 40,
	"total_interest": 9.04,
}


@frappe.whitelist()
def preview_letter_texts(dunning_type: str) -> list[dict]:
	"""The letter texts of the Dunning Type rendered with example values, per language: title, body and closing, so that
	a person reads the letter instead of its template."""
	from erpnext.accounts.doctype.dunning_letter_text.dunning_letter_text import render_letter_text

	frappe.has_permission(DUNNING_TYPE, "read", dunning_type, throw=True)
	context = {**EXAMPLE, "posting_date": getdate(), "payment_deadline": frappe.utils.add_days(getdate(), 14)}
	return [
		{
			"language": row.language,
			"language_name": language_name(row.language),
			"title": row.get("letter_title") or "",
			"body": render_letter_text(row.body_text, context, dunning_type) if row.body_text else "",
			"closing": render_letter_text(row.closing_text, context, dunning_type)
			if row.closing_text
			else "",
		}
		for row in frappe.get_doc(DUNNING_TYPE, dunning_type).dunning_letter_text
	]


def language_name(code: str) -> str:
	"""The name of a language in the user's language, as Frappe's Language records name it."""
	return _(frappe.db.get_value("Language", code, "language_name") or code)


def written_language() -> str:
	"""The language the print app's own level texts and titles were written in, as the person loading the levels chose
	it (frappe.flags.forderungsbote_written_language), by default the site's language."""
	language = (
		frappe.flags.get(WRITTEN_FLAG) or frappe.db.get_single_value("System Settings", "language") or "en"
	)
	return language.split("-")[0]


@frappe.whitelist()
def takeover_choice(company: str) -> dict:
	"""For the dialog that loads the levels: whether the print app kept own texts or titles for the company, and the
	languages they may be written in, with the site's language first."""
	kept = _print_levels(company)
	has = any((row.get("text") or "").strip() or (row.get("title") or "").strip() for row in kept.values())
	site = written_language()
	from forderungsbote.presets import germany

	codes = sorted(
		{text.language for level in germany.LEVELS for text in level.texts}, key=lambda code: code != site
	)
	languages = [{"value": code, "label": language_name(code)} for code in codes]
	has_levels = bool(frappe.db.exists(DUNNING_TYPE, {"company": company, "dunning_level": (">", 0)}))
	return {"has_texts": has, "has_levels": has_levels, "languages": languages, "default": site}


def takeover_notes(company: str, preset_levels) -> list[str]:
	"""What loading the levels carries over from the print app only into the language it was written in."""
	kept = _print_levels(company)
	written = written_language()
	languages = sorted({text.language for level in preset_levels for text in level.texts} - {written})
	notes = []
	for number, row in sorted(kept.items()):
		for part, value in (("text", row.get("text")), ("title", row.get("title"))):
			if (value or "").strip() and languages:
				notes.append(
					_(levels.KEPT_IN_ONE_LANGUAGE).format(
						number,
						_(part),
						value.strip(),
						language_name(written),
						", ".join(language_name(code) for code in languages),
					)
				)
	return notes


def _kept_text(text: str) -> str:
	"""A level text of the print app as a paragraph of a letter text, with its deadline as the letter prints it. The
	letter text is a template and its editor turns entities back into characters, so the text itself is kept in raw
	blocks: what looks like a template in it prints as it reads."""
	from forderungsbote.presets.germany import DEADLINE

	parts = frappe.utils.escape_html(text).split("{deadline}")
	return "<p>" + DEADLINE.join(_raw(part) for part in parts) + "</p>"


def _raw(text: str) -> str:
	"""Text that a template prints as it is, even where it holds the tag that would end the raw block."""
	if not text:
		return ""
	closing = re.compile(r"{%-?\s*endraw\s*-?%}")
	text = closing.sub(lambda match: "{% endraw %}{{ '" + match.group(0) + "' }}{% raw %}", text)
	return "{% raw %}" + text + "{% endraw %}"


def _preset_values(preset, kept: frappe._dict | None, next_wait: int | None) -> dict:
	"""The values of a Dunning Type for a preset level, with what the print app kept for its number: days to pay that
	end before the next level is due, and its own text (after the salutation) and its own title, unless it kept a
	default title, in the language they were written in (written_language); the other languages keep the preset's
	text and title, and the notes of the take-over say so."""
	from forderungsbote.presets.germany import EMPTY_LINE, PRINT_APP_TITLES

	payment_days = preset.payment_days
	texts = [
		{
			"language": text.language,
			"is_default_language": 1 if index == 0 else 0,
			"body_text": text.body,
			"closing_text": text.closing,
			"letter_title": text.title or None,
		}
		for index, text in enumerate(preset.texts)
	]
	kept = kept or frappe._dict()
	if (
		kept.get("days_to_pay")
		and int(kept.days_to_pay) > 0
		and (next_wait is None or int(kept.days_to_pay) < next_wait)
	):
		payment_days = int(kept.days_to_pay)
	written = written_language()
	for row in texts:
		if row["language"] != written:
			continue
		if (kept.get("text") or "").strip():
			row["body_text"] = (
				row["body_text"].split("</p>", 1)[0] + "</p>" + EMPTY_LINE + _kept_text(kept.text)
			)
		if (kept.get("title") or "").strip() and kept.title.strip() not in PRINT_APP_TITLES:
			row["letter_title"] = kept.title.strip()
	return {
		"dunning_type": preset.title,
		"dunning_fee": float(preset.fee),
		"rate_of_interest": 0,
		"dunning_level": preset.number,
		"customer_kind": preset.customer_kind,
		"wait_days": preset.wait_days,
		"payment_days": payment_days,
		"reference_interest_rate": preset.series,
		"interest_spread": float(preset.spread),
		"interest_start": preset.interest_start,
		"flat_sum_basis": preset.flat_sum_basis,
		"dunning_letter_text": texts,
		"dunning_actions": [
			{"action": action.action, "execution": action.execution} for action in preset.actions
		],
	}


def _final_levels(preset_levels, kept: dict) -> list:
	"""A level for each number above the preset's that the print app kept (its "Letzte Mahnung" and beyond), for each
	kind of customer with the rules of the preset's last level of that kind, so that no level a company used is lost;
	its printed title is "Letzte Mahnung" / "Final Reminder" unless the print app kept one of its own."""
	from dataclasses import replace

	from forderungsbote.presets.germany import FINAL_TITLES, PRINT_APP_TITLES, VERBRAUCHER

	last = max(level.number for level in preset_levels)
	found = []
	for number in sorted(number for number in kept if number > last):
		for level in (level for level in preset_levels if level.number == last):
			suffix = VERBRAUCHER if level.title.endswith(VERBRAUCHER) else ""
			found.append(
				replace(
					level,
					title=f"Mahnstufe {number}{suffix}",
					number=number,
					texts=tuple(
						replace(
							text,
							title=(kept[number].get("title") or "").strip()
							if text.language == written_language()
							and (kept[number].get("title") or "").strip() not in ("", *PRINT_APP_TITLES)
							else FINAL_TITLES.get(text.language, text.title),
						)
						for text in level.texts
					),
				)
			)
	return found


def takeover_gaps() -> list[tuple[str, int, str]]:
	"""What the print app kept for a dunning level of a company that the levels of the company do not carry: the
	level itself, its days to pay, its text or its own title; as (company, level number, part)."""
	from forderungsbote.presets.germany import PRINT_APP_TITLES

	if not frappe.db.table_exists(PRINT_LEVELS):
		return []
	table = frappe.qb.DocType(PRINT_LEVELS)
	found = []
	for row in (
		frappe.qb.from_(table)
		.select(table.parent, table.level, table.title, table.days_to_pay, table.text)
		.orderby(table.parent)
		.orderby(table.level)
		.run(as_dict=True)
	):
		if not row.level or not frappe.db.exists("Company", row.parent):
			continue
		names = frappe.get_all(
			DUNNING_TYPE, filters={"company": row.parent, "dunning_level": int(row.level)}, pluck="name"
		)
		if not names:
			found.append((row.parent, int(row.level), "level"))
			continue
		docs = [frappe.get_doc(DUNNING_TYPE, name) for name in names]
		letters = [letter for doc in docs for letter in doc.dunning_letter_text]
		if row.days_to_pay and all(int(doc.payment_days or 0) != int(row.days_to_pay) for doc in docs):
			found.append((row.parent, int(row.level), "days to pay"))
		if (row.text or "").strip() and not any(
			_kept_text(row.text) in (letter.body_text or "") for letter in letters
		):
			found.append((row.parent, int(row.level), "text"))
		title = (row.title or "").strip()
		if (
			title
			and title not in PRINT_APP_TITLES
			and not any(letter.letter_title == title for letter in letters)
		):
			found.append((row.parent, int(row.level), "title"))
	return found


def _with_rule(values: dict, rule: str | None) -> dict:
	"""The values of a preset level with the dispatch rule on its sending actions."""
	if rule:
		for action in values["dunning_actions"]:
			if action["action"] in levels.SENDING:
				action["dispatch_rule"] = rule
	return values


@frappe.whitelist()
def german_level_titles(company: str | None = None) -> list[str]:
	"""The titles of the levels loading the German preset creates for the company, for the dialog that offers a
	dispatch rule for each: the preset's levels and those above them that the print app kept for the company."""
	from forderungsbote.presets import germany

	extra = _final_levels(germany.LEVELS, _print_levels(company)) if company else []
	return [level.title for level in (*germany.LEVELS, *extra)]


@frappe.whitelist(methods=["POST"])
def load_german_presets(
	company: str,
	income_account: str | None = None,
	dispatch_rules: str | dict | None = None,
	take_default: bool | int | str = False,
	written_in: str | None = None,
	reset_languages: str | list | None = None,
) -> list[str]:
	"""The levels of the German preset as Dunning Types of the company; a level the company already has by its title
	stays as it is. ERPNext keeps the field Dunning Type unique across all companies, so each company's level carries
	the company's abbreviation there ("Zahlungserinnerung (MHG)"); what a letter prints is the title of its letter text
	in its language. A level that charges needs the income account its charges are booked to. Days to pay and texts the
	print app kept for a level are taken over where its table exists. `dispatch_rules` names, per title of a level, the
	dispatch rule its sending actions use; the preset itself names none, as it cannot know the rules of another app.
	Returns the names of the Dunning Types."""
	chosen = json.loads(dispatch_rules) if isinstance(dispatch_rules, str) else dict(dispatch_rules or {})
	reset = json.loads(reset_languages) if isinstance(reset_languages, str) else list(reset_languages or ())
	frappe.flags[WRITTEN_FLAG] = written_in
	try:
		return _load_german_presets(company, income_account, chosen, take_default, reset)
	finally:
		frappe.flags.pop(WRITTEN_FLAG, None)


def _load_german_presets(
	company: str, income_account: str | None, chosen: dict, take_default, reset: list
) -> list[str]:
	"""load_german_presets with the dispatch rules read and the written language set."""
	frappe.has_permission(DUNNING_TYPE, "create", throw=True)
	reference_rates.ensure_presets()
	preset = next(preset for preset in reference_rates.presets() if preset.name == "Germany")
	if not income_account and any(level.charged for level in preset.levels):
		frappe.throw(_(levels.NEEDS_INCOME_ACCOUNT))
	cost_center = frappe.db.get_value("Company", company, "cost_center")
	kept = _print_levels(company)
	to_load = [*preset.levels, *_final_levels(preset.levels, kept)]
	next_waits = {
		level.number: min(
			(other.wait_days for other in to_load if other.number == level.number + 1), default=None
		)
		for level in to_load
	}
	abbr = frappe.db.get_value("Company", company, "abbr")
	names, created, existing = [], [], []
	for level in sorted(to_load, key=lambda level: level.number):
		own_title = f"{level.title} ({abbr})"
		found = frappe.db.get_value(
			DUNNING_TYPE, {"dunning_type": ("in", (own_title, level.title)), "company": company}, "name"
		)
		if not found:
			found = (
				frappe.get_doc(
					{
						"doctype": DUNNING_TYPE,
						"company": company,
						"income_account": income_account if level.charged else None,
						"cost_center": cost_center,
						**_with_rule(
							_preset_values(level, kept.get(level.number), next_waits.get(level.number)),
							chosen.get(level.title),
						),
						"dunning_type": own_title,
					}
				)
				.insert()
				.name
			)
			created.append(found)
		else:
			existing.append((found, level))
		names.append(found)
	if frappe.utils.cint(take_default):
		_take_default(company, names)
	lines = [_(levels.CREATED_AND_LEFT).format(", ".join(created))] if created else []
	if existing:
		lines.append(_(levels.LEFT_UNCHANGED).format(", ".join(name for name, _level in existing)))
	if reset and existing:
		_reset_texts(existing, reset)
		lines.append(
			_(levels.RESET_DONE).format(
				", ".join(language_name(code) for code in reset), ", ".join(name for name, _level in existing)
			)
		)
	if created:
		lines += takeover_notes(company, to_load)
	frappe.msgprint(
		"<br>".join(frappe.utils.escape_html(line) for line in lines), title=_(levels.TAKEOVER_TITLE)
	)
	return names


def _reset_texts(existing: list, languages: list[str]) -> None:
	"""The letter texts of existing levels in the languages set anew from the preset, as a person asked in the dialog
	that loads the levels: body, closing and printed title of each such row."""
	for name, level in existing:
		doc = frappe.get_doc(DUNNING_TYPE, name)
		texts = {text.language: text for text in level.texts}
		for row in doc.dunning_letter_text:
			if row.language in languages and row.language in texts:
				text = texts[row.language]
				row.update(
					{"body_text": text.body, "closing_text": text.closing, "letter_title": text.title or None}
				)
		doc.save()


@frappe.whitelist(methods=["POST"])
def create_due_dunnings(
	company: str,
	cases: str | list,
	posting_date: str | date | None = None,
	take_drafts: bool | int | str = False,
) -> dict:
	"""Makes and submits the Dunnings of the selected cases of the report Due Reminders on the date it shows, each in a
	savepoint of its own, so that one that is refused leaves the others; returns the names made and the refusals. A
	case with a draft (of any day) is refused unless the person asked to take drafts over; a draft taken over is
	submitted as it is, never one dated another day than the report's or whose letter text was edited by hand or is
	marked as not renewed."""
	frappe.has_permission(DUNNING, "create", throw=True)
	frappe.has_permission(DUNNING, "submit", throw=True)
	day = getdate(posting_date) if posting_date else getdate()
	if day > getdate():
		refuse(levels.FUTURE_CODE, levels.FUTURE, day)
	selected = json.loads(cases) if isinstance(cases, str) else cases
	if not selected:
		frappe.throw(_(levels.NOTHING_SELECTED))
	created, failed = [], []
	drafts = drafts_of(
		{case["sales_invoice"] for case in selected}, {case["dunning_type"] for case in selected}
	)
	for index, case in enumerate(selected):
		count = len(frappe.local.message_log or [])
		frappe.db.savepoint(SAVEPOINT)
		try:
			owner = frappe.db.get_value(DUNNING_TYPE, case["dunning_type"], "company")
			if owner != company:
				refuse(levels.OTHER_COMPANY_CODE, levels.OTHER_COMPANY, case["dunning_type"], owner, company)
			draft = draft_of_case(
				drafts, case["sales_invoice"], case["dunning_type"], case.get("payment_schedules")
			)
			if draft:
				created.append(_take_draft(draft, frappe.utils.cint(take_drafts), day))
				frappe.db.release_savepoint(SAVEPOINT)
				continue
			created.append(
				make_dunning(
					case["sales_invoice"],
					case.get("payment_schedules") or [],
					case["dunning_type"],
					posting_date=day,
					submit=True,
					expected_outstanding=case.get("outstanding"),
					expected_level_reached=case.get("level_reached"),
				)
			)
		except frappe.QueryDeadlockError:
			return _batch_lost(created, failed, selected[index:])
		except DunningRefused as error:
			_take_back_messages(count)
			if error.code == levels.CONCURRENT_CODE:
				return _batch_lost(created, failed, selected[index:])
			frappe.db.rollback(save_point=SAVEPOINT)
			failed.append([case["sales_invoice"], error.code, str(error)])
		except frappe.ValidationError as error:
			_take_back_messages(count)
			try:
				frappe.db.rollback(save_point=SAVEPOINT)
			except Exception:
				return _batch_lost(created, failed, selected[index:])
			failed.append([case["sales_invoice"], getattr(error, "code", ""), str(error)])
		else:
			frappe.db.release_savepoint(SAVEPOINT)
	return {
		"created": created,
		"failed": failed,
		"lost": [],
		"not_run": [],
		"message": _(levels.CREATED_ONE) if len(created) == 1 else _(levels.CREATED).format(len(created)),
	}


def draft_of_case(drafts: dict, invoice: str, dunning_type: str, rows) -> frappe._dict | None:
	"""The draft of a case among drafts_of: of exactly its rows, or, where the case names none, of any rows of the
	invoice for the type."""
	rows = tuple(sorted(row for row in rows or () if row))
	if rows:
		return drafts.get((invoice, dunning_type, rows))
	return next(
		(draft for (name, kind, _rows), draft in drafts.items() if name == invoice and kind == dunning_type),
		None,
	)


def draft_problem(name: str, day: date | None = None) -> tuple[str, str] | None:
	"""Why a draft may not be submitted from the report on the day: it is dated another day (its figures are those of
	that day), its letter text is marked as not renewed, or was edited by hand since it was rendered; as (code,
	sentence)."""
	doc = frappe.get_doc(DUNNING, name)
	if day and getdate(doc.posting_date) != getdate(day):
		return levels.DRAFT_OLD_CODE, _(levels.DRAFT_OLD).format(
			frappe.utils.formatdate(doc.posting_date), name
		)
	if doc.get("letter_outdated"):
		return levels.LETTER_OUTDATED_CODE, _(levels.LETTER_OUTDATED)
	if doc.get("letter_fingerprint") and doc.letter_fingerprint != _fingerprint(doc):
		return levels.DRAFT_EDITED_CODE, _(levels.DRAFT_EDITED).format(name)
	return None


def _take_draft(draft: frappe._dict, take: bool, day: date) -> str:
	"""Submits a draft of a case of the report where the person asked for it, it is dated the report's day and its
	text was not edited."""
	if not take:
		refuse(levels.DRAFT_CODE, levels.DRAFT_EXISTS, draft.name, draft.posting_date)
	problem = draft_problem(draft.name, day)
	if problem:
		refuse(problem[0], problem[1])
	frappe.get_doc(DUNNING, draft.name).submit()
	return draft.name


def _batch_lost(created: list, failed: list, rest: list) -> dict:
	"""The end of a batch whose transaction the database rolled back (a deadlock, or a case another job made at the same
	time): the Dunnings made before in it are gone too, so they are named as lost, and the cases not run are named, all
	to be run again."""
	frappe.db.rollback()
	return {
		"created": [],
		"failed": failed,
		"lost": created,
		"not_run": [[case["sales_invoice"], case["dunning_type"]] for case in rest],
		"message": _(levels.BATCH_LOST).format(len(created), len(rest)),
	}
