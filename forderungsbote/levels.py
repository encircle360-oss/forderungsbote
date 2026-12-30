"""Dunning by level, without Frappe: which level a claim is due for on a day, which claims of an invoice go into one
Dunning, what keeps a claim from being followed up, the rules a set of levels must keep, the balance of a claim over
time and how interest periods are rounded. ERPNext's Dunning Type is the level (its custom fields,
forderungsbote/fields.py); forderungsbote/dunning_levels.py reads the site into the values below.

A claim is a row of the payment schedule of a Sales Invoice, as ERPNext counts levels per row; an opening invoice
without a payment schedule is one claim as a whole, with the row "". The level a claim has reached is the highest level
of the submitted Dunnings with a level that name it; a Dunning whose type has no level counts for nothing. The next
level is the lowest level above it that fits the customer: a level for consumers or for businesses before a level for
all at the same number, so that no level is skipped. It is due once its waiting days have passed after the due date
(for the first level) or after the latest Dunning of the claim. Since the waiting days of a level are at least the days
to pay of the level before it plus one, a level is due the day after the deadline of the one before at the earliest.
Rows of one invoice that are due for the same level and share their latest Dunning go into one Dunning."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

ALL = "All"
BUSINESS = "Business"
CONSUMER = "Consumer"
KINDS = (ALL, BUSINESS, CONSUMER)
WHOLE_INVOICE = ""

PER_INVOICE = "Once per Invoice"
PER_INSTALMENT = "Once per Instalment"
FLAT_SUM_BASES = (PER_INVOICE, PER_INSTALMENT)

SEND_BY_EMAIL = "Send by E-Mail"
SEND_BY_POST = "Send by Post"
HAND_OVER = "Hand Over to Collection"
ACTIONS = (SEND_BY_EMAIL, SEND_BY_POST, HAND_OVER)
BY_CONFIRMATION = "By Confirmation"
AUTOMATIC = "Automatic"
EXECUTIONS = (BY_CONFIRMATION, AUTOMATIC)

# The states of a case: due, or what keeps it from being followed up.
DUE = "due"
RESOLVED_BY_HAND = "resolved_by_hand"
WRITTEN_OFF = "written_off"
STATES = (DUE, RESOLVED_BY_HAND, WRITTEN_OFF)
STATE_LABELS = {DUE: "Due", RESOLVED_BY_HAND: "Latest Dunning resolved by hand", WRITTEN_OFF: "Written off"}

# The stable codes of a refusal (DunningRefused in forderungsbote/dunning_levels.py), which a calling app may show.
NO_LEVEL_CODE = "no_level"
OTHER_COMPANY_CODE = "other_company"
WRONG_KIND_CODE = "wrong_kind"
NOT_DUE_CODE = "level_not_due"
ROWS_CODE = "rows_differ"
OUTSTANDING_CODE = "outstanding_changed"
LEVEL_CHANGED_CODE = "level_changed"
FUTURE_CODE = "future_date"
RATE_UNKNOWN_CODE = "rate_unknown"
DRAFT_CODE = "draft_exists"
DRAFT_EDITED_CODE = "draft_edited"
DRAFT_OLD_CODE = "draft_other_date"
LETTER_INCOMPLETE_CODE = "letter_incomplete"
LETTER_OUTDATED_CODE = "letter_outdated"
CONCURRENT_CODE = "concurrent_change"
UNKNOWN_RULE_CODE = "unknown_rule"
DATE_CODE = "date_before_previous"
BOOKED_AFTER_CODE = "booked_after_date"
CODES = (
	NO_LEVEL_CODE,
	OTHER_COMPANY_CODE,
	WRONG_KIND_CODE,
	NOT_DUE_CODE,
	ROWS_CODE,
	OUTSTANDING_CODE,
	LEVEL_CHANGED_CODE,
	FUTURE_CODE,
	RATE_UNKNOWN_CODE,
	DRAFT_CODE,
	DRAFT_EDITED_CODE,
	DRAFT_OLD_CODE,
	LETTER_INCOMPLETE_CODE,
	LETTER_OUTDATED_CODE,
	CONCURRENT_CODE,
	UNKNOWN_RULE_CODE,
	DATE_CODE,
	BOOKED_AFTER_CODE,
)

NO_LEVEL = "The Dunning Type {0} is no dunning level: it has no level number."
OTHER_COMPANY = "The Dunning Type {0} belongs to {1}, not to {2}."
OTHER_KIND = "The Dunning Type {0} is for {1} customers, and {2} is not one."
NOT_DUE = "{0} is not the level due for the rows of {1} on {2}."
ROWS_DIFFER = "The rows {0} of {1} are not one case due on {2}."
OUTSTANDING_CHANGED = "What is outstanding on the rows of {0} is {1} now, not {2}."
LEVEL_CHANGED = "The rows of {0} have reached level {1} now, not {2}."
FUTURE = "A Dunning cannot be dated {0}, as that day is after today."
RATE_UNKNOWN = "Row {0}: {1} does not know the reference rate of every day from {2} to {3}."
NOT_SUBMITTABLE = "The Dunning cannot be submitted while its interest cannot be computed: {0}"
WAIT_TOO_SHORT = "Level {0} must wait at least {1} days, one day more than level {2} gives to pay, so that it is due only after that deadline."
SPREAD_TOO_HIGH = (
	"A level for all customers or for consumers may carry at most {0} percentage points above {1}."
)
UNKNOWN_CHANNEL = "Row {0}: {1} is no channel an app of this site declares."
UNKNOWN_RULE_NAME = "Row {0}: {1} is no dispatch rule an app of this site offers for this level."
SENDING = ("Send by E-Mail", "Send by Post")
WAIVER_REASON = "Give the reason why this Dunning claims no charges."
BATCH_LOST = "The database ended the run (a deadlock, or another job dunning the same case at the same time), so none of its Dunnings were kept: {0} made before are undone and {1} cases were not run. Run the report again for them."
PARTS = ("level", "days to pay", "text", "title")
"""The parts of a print-app level the take-over names, translated where a sentence shows them."""
TAKEOVER_TITLE = "Taken over from the print app"
KEPT_IN_ONE_LANGUAGE = "Level {0}: the print app's own {1} \"{2}\" is taken over into the letters in {3}; the letters in {4} keep the preset's."
LETTER_KEPT = "What this Dunning claims changed, but its letter text was edited by hand, so it was not renewed. Change its words and save it, confirm it with Letter Text Checked, or replace it with Create Letter Again."
LETTER_OUTDATED = "The letter text was edited by hand and no longer follows what this Dunning claims. Before submitting, change its words and save it, confirm it with Letter Text Checked, or replace it with Create Letter Again."
LETTER_CHECKED_NOTE = "Confirmed the hand-edited letter text against the changed claim."
NOT_A_DRAFT = "{0} is not a draft; only the letter of a draft can be rendered again."
ERPNEXT_LABELS = ("Superseded By",)
"""Labels of ERPNext's own fields the app shows, with German rows in its translations."""
REFUSED_TITLE = "Dunning Refused"
DRAFT_EDITED = "The letter text of the draft {0} was edited by hand; open it, check it and submit it there."
DRAFT_STATE = "Draft exists: {0}"
DRAFT_OLD = "Draft of {0} ({1}): please check it and submit it yourself, or delete it so that the case is computed anew."
LETTER_INCOMPLETE = (
	"The letter text lacks {0}, which its level prints; create the letter again, or write the value as the document "
	"shows it (a date in the document's date format; another form is not recognised) before submitting."
)
CREATED_AND_LEFT = "Created: {0}."
LEFT_UNCHANGED = "Already there and left unchanged: {0}."
RESET_DONE = "Letter texts set anew from the preset ({0}): {1}."
CONCURRENT = "Another job made a Dunning of {0} at the same time, so the database has undone this transaction and everything written in it. Start again, and the Dunning the other job made is returned."
DRAFT_EXISTS = "{0} is a draft Dunning of these rows dated {1}; submit or delete it before another is made."
UNKNOWN_RULE = "The rule {0} for the start of default of {1} is not registered on this site; choose another on the Dunning Type."
DATE_BEFORE = (
	"A Dunning of these rows dated {0} comes before {1} of {2}, which already exists; date it later."
)
BOOKED_AFTER = "{0} has entries after {1}, so a Dunning dated {1} would claim from what is outstanding today; date it today or after {2}."
NOT_CARRIED = "The unpaid charges of {0} are not carried forward ({1}); cancel it or set it to Resolved if they are not owed."
REASON_RESOLVED = "it is resolved"
REASON_WAIVED = "its charges were waived"
REASON_KIND = "the customer kind changed"
REASON_BASIS = "its level has another legal basis"
REASON_CONSUMER = "the customer is a consumer"
REASON_CREDIT = "the invoice was credited since"
REASON_RATE = "the reference rate of its periods was corrected since"
REASON_CODES = {
	REASON_RESOLVED: "resolved",
	REASON_WAIVED: "waived",
	REASON_KIND: "customer_kind_changed",
	REASON_BASIS: "other_legal_basis",
	REASON_CONSUMER: "consumer",
	REASON_CREDIT: "credited_since",
	REASON_RATE: "rate_corrected",
}
NOT_OWED = frozenset(
	REASON_CODES[reason] for reason in (REASON_KIND, REASON_CONSUMER, REASON_CREDIT, REASON_RATE)
)
BALANCE_FALLBACK = "Row {0}: the payments on the invoice do not explain what is outstanding now, so its interest runs on the lower amount {1} for the whole period."
NO_CONSUMER_LIMIT = "Enter the highest spread towards consumers on {0}, since a level for all customers or for consumers uses it."
CREATE_AND_SUBMIT = "Create and Submit Dunnings"
NOTHING_SELECTED = "Select the cases to dun first."
CREATED = "{0} Dunnings created and submitted."
GAPS_SUMMARY = "Forderungsbote: {0} settings of the print app are not carried over into the dunning levels; the report Receivables Setup Check lists them."
PAGE_OF = "Page {0} of {1} ({2} cases)"
CREATED_ONE = "1 Dunning created and submitted."
NEEDS_INCOME_ACCOUNT = "Choose the income account the charges of the German levels are booked to."
TEXTS = (
	NO_LEVEL,
	OTHER_COMPANY,
	OTHER_KIND,
	NOT_DUE,
	ROWS_DIFFER,
	OUTSTANDING_CHANGED,
	LEVEL_CHANGED,
	FUTURE,
	RATE_UNKNOWN,
	NOT_SUBMITTABLE,
	WAIT_TOO_SHORT,
	SPREAD_TOO_HIGH,
	UNKNOWN_CHANNEL,
	UNKNOWN_RULE_NAME,
	WAIVER_REASON,
	CREATE_AND_SUBMIT,
	NOTHING_SELECTED,
	CREATED,
	CREATED_ONE,
	PAGE_OF,
	GAPS_SUMMARY,
	NEEDS_INCOME_ACCOUNT,
	DRAFT_EXISTS,
	CONCURRENT,
	REFUSED_TITLE,
	*ERPNEXT_LABELS,
	DRAFT_EDITED,
	DRAFT_STATE,
	DRAFT_OLD,
	LETTER_INCOMPLETE,
	CREATED_AND_LEFT,
	LEFT_UNCHANGED,
	RESET_DONE,
	LETTER_KEPT,
	LETTER_OUTDATED,
	NOT_A_DRAFT,
	LETTER_CHECKED_NOTE,
	KEPT_IN_ONE_LANGUAGE,
	TAKEOVER_TITLE,
	*PARTS,
	BATCH_LOST,
	UNKNOWN_RULE,
	DATE_BEFORE,
	BOOKED_AFTER,
	NOT_CARRIED,
	REASON_RESOLVED,
	REASON_WAIVED,
	REASON_KIND,
	REASON_BASIS,
	REASON_CONSUMER,
	REASON_CREDIT,
	REASON_RATE,
	BALANCE_FALLBACK,
	NO_CONSUMER_LIMIT,
	*STATE_LABELS.values(),
)


@dataclass(frozen=True, slots=True)
class Level:
	"""A Dunning Type that is a level: its name, number, the customers it is for, its waiting days and days to pay."""

	name: str
	number: int
	customer_kind: str = ALL
	wait_days: int = 0
	payment_days: int = 0


@dataclass(frozen=True, slots=True)
class Claim:
	"""A row of the payment schedule (or the whole of an opening invoice), what is outstanding on it, its mode of
	payment, the level reached, its latest Dunning and that Dunning's status."""

	row: str
	due_date: date
	outstanding: Decimal
	mode: str = ""
	reached: int = 0
	last_reminder: str = ""
	last_reminder_date: date | None = None
	last_status: str = ""


@dataclass(frozen=True, slots=True)
class Case:
	"""Claims of one invoice due for one level on a day, or held back with the state that says why."""

	level: Level
	rows: tuple[str, ...]
	due_date: date
	outstanding: Decimal
	reached: int
	due_since: date
	last_reminder: str = ""
	last_reminder_date: date | None = None
	modes: tuple[str, ...] = field(default=())
	state: str = DUE


def kind_of(consumer: bool) -> str:
	"""The kind of a customer: a consumer where its field Consumer is set, a business otherwise."""
	return CONSUMER if consumer else BUSINESS


def fits(level: Level, kind: str) -> bool:
	return level.customer_kind in (ALL, kind)


def next_level(levels: Iterable[Level], kind: str, reached: int) -> Level | None:
	"""The lowest level above the one reached that fits the kind of customer; at one number, a level for the kind
	before one for all."""
	candidates = [level for level in levels if level.number > reached and fits(level, kind)]
	if not candidates:
		return None
	return min(candidates, key=lambda level: (level.number, level.customer_kind == ALL, level.name))


def due_since(level: Level, claim: Claim) -> date:
	"""The day the level becomes due for the claim: its waiting days after the due date, or after the latest Dunning
	of a claim that has reached a level."""
	start = claim.last_reminder_date if claim.reached and claim.last_reminder_date else claim.due_date
	return start + timedelta(days=level.wait_days)


def cases(
	claims: Sequence[Claim],
	levels: Iterable[Level],
	kind: str,
	day: date,
	*,
	written_off: bool = False,
	minimum: Decimal = Decimal(0),
) -> list[Case]:
	"""The cases of one invoice on the day: its claims overdue with at least `minimum` outstanding whose next level is
	due, grouped by that level and their latest Dunning, in the order of their due dates. A case whose invoice is
	written off, or whose latest Dunning was set to Resolved by hand while the rows are still open, is held back with
	that state."""
	levels = list(levels)
	groups: dict[tuple[str, str], list[tuple[Claim, Level, date]]] = {}
	for claim in sorted(claims, key=lambda item: (item.due_date, item.row)):
		if claim.outstanding <= 0 or claim.due_date >= day:
			continue
		level = next_level(levels, kind, claim.reached)
		if level is None:
			continue
		since = due_since(level, claim)
		if since > day:
			continue
		groups.setdefault((level.name, claim.last_reminder), []).append((claim, level, since))
	found = []
	for members in groups.values():
		level, first = members[0][1], members[0][0]
		outstanding = sum((claim.outstanding for claim, _level, _since in members), Decimal(0))
		if outstanding < minimum:
			continue
		state = WRITTEN_OFF if written_off else RESOLVED_BY_HAND if first.last_status == "Resolved" else DUE
		found.append(
			Case(
				level=level,
				rows=tuple(claim.row for claim, _level, _since in members),
				due_date=min(claim.due_date for claim, _level, _since in members),
				outstanding=outstanding,
				reached=max(claim.reached for claim, _level, _since in members),
				due_since=max(since for _claim, _level, since in members),
				last_reminder=first.last_reminder,
				last_reminder_date=first.last_reminder_date,
				modes=tuple(sorted({claim.mode for claim, _level, _since in members if claim.mode})),
				state=state,
			)
		)
	return sorted(found, key=lambda case: (case.due_date, case.rows))


def short_waits(levels: Iterable[Level]) -> list[tuple[Level, Level]]:
	"""The pairs (level, the level before it) whose waiting days are fewer than the days to pay of the level before
	plus one, for every pair of consecutive numbers whose customers overlap."""
	levels = list(levels)
	found = []
	for level in levels:
		for before in levels:
			overlaps = (
				ALL in (level.customer_kind, before.customer_kind)
				or level.customer_kind == before.customer_kind
			)
			if before.number == level.number - 1 and overlaps and level.wait_days < before.payment_days + 1:
				found.append((level, before))
	return found


def first_interest_day(default_start: date | None, last_day_without_interest: date) -> date | None:
	"""The first day a row of a Dunning carries interest: its start of default, never before the day after the last
	day without interest ERPNext computed (its due date, or the date of an earlier Dunning whose charges were paid),
	so that interest is not charged twice; None where the claim is not in default."""
	if default_start is None:
		return None
	return max(default_start, last_day_without_interest + timedelta(days=1))


def payment_deadline(posting_date: date, payment_days: int | None) -> date | None:
	return posting_date + timedelta(days=payment_days) if payment_days else None


def balances(
	amounts: Sequence[tuple[str, Decimal]], entries: Iterable[tuple[date | None, Decimal]]
) -> dict[str, list[tuple[date | None, Decimal]]]:
	"""The balance of each row of a payment schedule over time: `amounts` are the rows with their amounts in the order
	ERPNext pays them (the oldest first), `entries` what lowers or raises the invoice, by day. A positive amount lowers
	the rows from its day, the oldest row first; an entry without a day (a credit note) lowers them from the start, as if
	the credited part had never been owed; a negative amount (a debit note) raises the last row from its day. Each row
	gets a list of (day from which, balance), starting with (None, its amount less what is credited from the start)."""
	open_amounts = dict(amounts)
	changes: dict[str, list[tuple[date | None, Decimal]]] = {row: [] for row, _amount in amounts}

	def lower(day: date | None, left: Decimal) -> None:
		for row, _amount in amounts:
			if left <= 0:
				break
			take = min(left, open_amounts[row])
			if take > 0:
				open_amounts[row] -= take
				left -= take
				changes[row].append((day, open_amounts[row]))

	for day, amount in sorted(entries, key=lambda item: (item[0] is not None, item[0] or date.min)):
		if amount >= 0:
			lower(day, amount)
		elif amounts:
			last = amounts[-1][0]
			open_amounts[last] -= amount
			changes[last].append((day, open_amounts[last]))
	found = {}
	for row, amount in amounts:
		start = [value for day, value in changes[row] if day is None]
		later = [(day, value) for day, value in changes[row] if day is not None]
		found[row] = [(None, start[-1] if start else amount), *later]
	return found


def balance_segments(
	timeline: Sequence[tuple[date | None, Decimal]], first_day: date, last_day: date
) -> list[tuple[date, date, Decimal]]:
	"""The parts of the days from first_day to last_day with one balance each, from a timeline of balances(); parts
	without a balance left out."""
	starts = [first_day, *sorted({day for day, _balance in timeline if day and first_day < day <= last_day})]
	found = []
	for index, start in enumerate(starts):
		end = starts[index + 1] - timedelta(days=1) if index + 1 < len(starts) else last_day
		balance = [value for day, value in timeline if day is None or day <= start][-1]
		if balance > 0:
			found.append((start, end, balance))
	return found


def rounded(amounts: Sequence[Decimal], places: int = 2) -> list[Decimal]:
	"""The amounts rounded so that they add up to their rounded total: each rounded half up, the last taking the
	remainder."""
	if not amounts:
		return []
	quantum = Decimal(1).scaleb(-places)
	total = sum(amounts, Decimal(0)).quantize(quantum, rounding=ROUND_HALF_UP)
	found = [amount.quantize(quantum, rounding=ROUND_HALF_UP) for amount in amounts[:-1]]
	return [*found, total - sum(found, Decimal(0))]
