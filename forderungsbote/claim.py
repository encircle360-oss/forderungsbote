"""When a claim is in default and which flat sum may be claimed for it, without Frappe. The rule for the start of default
is a parameter of the dunning level (its field interest_start). This module knows two rules that need no country's
law; a preset registers further rules (forderungsbote/presets), as it registers providers of reference rates.

A reminder is an earlier Dunning of the same claim, with the day it was made and the last day of the payment period it
granted; the Dunning being made is not one yet. The app assumes the cautious reading that default by a reminder begins
only on the day after the payment period of that reminder has run out, and that the date of a document stands for its
receipt, which is not known.

**Built-in rules.**

- DUE_DATE: from the day after the due date.
- FIRST_REMINDER: from the day after the payment period of the first reminder sent after the due date.

**Flat sum.** The fee of a level counts as damages: it is claimed only from a debtor who is no consumer and only for a
claim in default on the day of the Dunning. Where the level claims it once per invoice (or once per instalment), a later
Dunning repeats what an earlier one claimed and is still unpaid, so that paying the latest settles the earlier ones: the
first Dunning with a flat sum claims the fee of its level, a later one only what is left unpaid of the flat sum claimed
before, at most the fee of its own level, and nothing once it has been paid; a Dunning of other rows claims none where
the flat sum is once per invoice."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

ONE_DAY = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class Reminder:
	"""An earlier Dunning of a claim: the day it was made and the last day of the payment period it granted."""

	sent: date
	deadline: date


type Start = Callable[[date, date, bool, bool, tuple[Reminder, ...]], date | None]


@dataclass(frozen=True, slots=True)
class Rule:
	"""A rule for the start of default: its name, the value of the field interest_start, and the function of due date,
	day of the invoice, whether the debtor is a consumer, whether the invoice gave the notice a rule may require, and
	the reminders, which returns the first day of default or None."""

	name: str
	start: Start


def after_first_reminder(reminders: Iterable[Reminder], due: date) -> date | None:
	"""The day after the payment period of the first reminder sent after the due date, or None."""
	found = [reminder.deadline + ONE_DAY for reminder in reminders if reminder.sent > due]
	return min(found) if found else None


DUE_DATE = Rule("Due Date", lambda due, issued, consumer, notice, reminders: due + ONE_DAY)
FIRST_REMINDER = Rule(
	"Day After the First Reminder",
	lambda due, issued, consumer, notice, reminders: after_first_reminder(reminders, due),
)
BUILT_IN = (FIRST_REMINDER, DUE_DATE)


def rule_named(rules: Iterable[Rule], name: str) -> Rule:
	"""The rule of the name; an unknown name raises ValueError."""
	for rule in rules:
		if rule.name == name:
			return rule
	raise ValueError(name)


def default_start(
	rule: Rule, due: date, issued: date, consumer: bool, notice: bool, reminders: Iterable[Reminder]
) -> date | None:
	"""The first day of default of a claim by the rule, or None where it is not in default by any date known."""
	return rule.start(due, issued, consumer, notice, tuple(reminders))


def in_default(start: date | None, day: date) -> bool:
	"""Whether a claim whose default starts on `start` is in default on the day."""
	return start is not None and start <= day


def flat_sum(
	fee: Decimal,
	claimed: Decimal,
	paid: Decimal,
	other_rows: Decimal,
	*,
	consumer: bool,
	defaulted: bool,
) -> Decimal:
	"""The flat sum a new Dunning claims, in the currency of the company: `fee` is the fee of its level, `claimed` and
	`paid` the flat sum claimed before for the same rows and what was paid of those charges, `other_rows` the flat sum
	claimed before for other rows that share it (zero where it is once per instalment); `defaulted` whether a row of
	the Dunning is in default on its date."""
	if consumer or not defaulted:
		return Decimal(0)
	if claimed > 0:
		return max(min(fee, claimed - max(paid, Decimal(0))), Decimal(0))
	if other_rows > 0:
		return Decimal(0)
	return max(fee, Decimal(0))
