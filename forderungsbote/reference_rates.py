"""Reference interest rates on a site: the providers registered through the hook forderungsbote_reference_rate_providers,
the series of the presets registered through the hook forderungsbote_presets, the values of a series, the daily retrieval and "Fetch Now", the warnings of a
series and the default interest computed from it (forderungsbote/interest.py).

A retrieval is one request per provider and series key; it sends nothing of the site and appends values only as the
provider decides (forderungsbote/presets/bundesbank.py for the German base rate). A value a series holds is never
overwritten. A failure is written to the Error Log; the next daily run is the retry."""

import json
from datetime import date, datetime
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import formatdate, get_datetime, getdate, now_datetime, nowdate

from forderungsbote import interest, rates
from forderungsbote.rates import Rate, Result

DOCTYPE = "Reference Interest Rate"
VALUES = "Reference Interest Rate Value"
HOOK = "forderungsbote_reference_rate_providers"
PRESET_HOOK = "forderungsbote_presets"
SWITCH = "automatic_retrieval"
SAVEPOINT = "forderungsbote_reference_rates"


def today() -> date:
	return getdate(nowdate())


def providers() -> dict:
	"""The providers registered on the site by name."""
	found = {}
	for path in frappe.get_hooks(HOOK):
		provider = frappe.get_attr(path)
		found[provider.name] = provider
	return found


@frappe.whitelist()
def provider_names() -> list[str]:
	return sorted(providers())


def rows_of(doc) -> list[Rate]:
	return [
		Rate(getdate(row.valid_from), Decimal(str(row.rate)))
		for row in doc.get("values") or ()
		if row.valid_from and row.rate is not None
	]


def stored(series: str) -> list[Rate]:
	"""The values of a series by date, oldest first; empty for an unknown series."""
	found = frappe.get_all(
		VALUES,
		filters={"parenttype": DOCTYPE, "parent": series, "parentfield": "values"},
		fields=["valid_from", "rate"],
		order_by="valid_from asc",
	)
	return [Rate(getdate(row.valid_from), Decimal(str(row.rate))) for row in found]


def presets() -> list:
	"""The presets registered on the site."""
	return [frappe.get_attr(path) for path in frappe.get_hooks(PRESET_HOOK)]


def rules() -> list:
	"""The rules for the start of default: the built-in ones and those the presets register."""
	from forderungsbote import claim

	return [*claim.BUILT_IN, *(rule for preset in presets() for rule in preset.rules)]


def ensure_series(series) -> None:
	"""A series of a preset with every value it ships that the series lacks, and its highest consumer spread and its
	printed titles where the series has none; a value it holds stays as it is."""
	if not frappe.db.exists(DOCTYPE, series.title):
		frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"title": series.title,
				"country": series.country if frappe.db.exists("Country", series.country) else None,
				"issuer": series.issuer,
				"provider": series.provider if series.provider in providers() else None,
				"series_key": series.series_key,
				"day_count_convention": series.day_count,
				"consumer_spread_limit": float(series.consumer_spread_limit or 0),
				"printed_titles": [
					{"language": language, "title": title} for language, title in series.titles
				],
				"values": [{"valid_from": row.valid_from, "rate": float(row.rate)} for row in series.values],
			}
		).insert(ignore_permissions=True)
		return
	doc = frappe.get_doc(DOCTYPE, series.title)
	lacking = rates.lacking(rows_of(doc), series.values)
	limit = not doc.get("consumer_spread_limit") and series.consumer_spread_limit
	titles = not doc.get("printed_titles") and series.titles
	if lacking or limit or titles:
		for row in lacking:
			doc.append("values", {"valid_from": row.valid_from, "rate": float(row.rate)})
		if limit:
			doc.consumer_spread_limit = float(series.consumer_spread_limit)
		for language, title in titles or ():
			if frappe.db.exists("Language", language):
				doc.append("printed_titles", {"language": language, "title": title})
		doc.save(ignore_permissions=True)


def printed_title(series: str, language: str | None) -> str:
	"""The title a letter prints for the series in the language: the row of the language, the first row where it has
	none, the name of the series where there are none."""
	rows = frappe.get_all(
		"Reference Interest Rate Title",
		filters={"parent": series, "parenttype": DOCTYPE},
		fields=["language", "title"],
		order_by="idx asc",
	)
	return next((row.title for row in rows if row.language == language), rows[0].title if rows else series)


def ensure_presets() -> None:
	"""The series of every registered preset (ensure_series), on every install and migrate."""
	for preset in presets():
		for series in preset.series:
			ensure_series(series)


def _value(value) -> str:
	if isinstance(value, tuple):
		return ", ".join(_value(item) for item in value)
	if isinstance(value, date):
		return formatdate(value)
	return str(value)


def _message(reason: str, values: tuple) -> str:
	return _(reason).format(*[_value(item) for item in values])


def read(provider, series_key: str) -> tuple[tuple[Rate, ...] | None, str, str]:
	"""One request of the provider: its values, or None with the result and the message for the user, which also go
	to the Error Log."""
	try:
		return provider.read(series_key), "", ""
	except rates.Unreachable as error:
		message = _(rates.UNREACHABLE).format(provider.name, error)
		frappe.log_error(title=_(rates.TITLE_UNREACHABLE), message=message)
		return None, "unreachable", message
	except rates.Unreadable as refusal:
		message = _message(refusal.reason, refusal.values)
		frappe.log_error(title=_(rates.TITLE_REFUSED), message=message)
		return None, Result.REFUSED, message


def apply(series: str, provider, fetched: tuple[Rate, ...]) -> dict:
	"""What the series takes of the fetched values, as the provider decides; the series is saved with the values it
	takes and the time of the check."""
	doc = frappe.get_doc(DOCTYPE, series)
	decision = provider.decide(rows_of(doc), fetched, today())
	if decision.result == Result.REFUSED:
		message = _message(decision.reason, decision.values)
		frappe.log_error(
			title=_(rates.TITLE_REFUSED), message=message, reference_doctype=DOCTYPE, reference_name=series
		)
		return {"result": decision.result, "message": message}
	for row in decision.rows:
		doc.append("values", {"valid_from": row.valid_from, "rate": float(row.rate)})
	doc.last_successful_check = now_datetime()
	doc.save(ignore_permissions=True)
	if decision.result == Result.NOTHING_NEW:
		return {"result": decision.result, "message": _(rates.NOTHING_NEWER).format(provider.name)}
	added = ", ".join(
		_(rates.ADDED_ROW).format(f"{row.rate:.2f}", formatdate(row.valid_from)) for row in decision.rows
	)
	return {"result": decision.result, "message": _(rates.ADDED_ROWS).format(provider.name, added)}


def daily() -> None:
	"""One request per provider and series key for the series whose automatic retrieval is on; each series is
	updated in a savepoint of its own, so a failure is undone and logged and the others go on."""
	registered = providers()
	groups: dict[tuple[str, str], list[str]] = {}
	for row in frappe.get_all(DOCTYPE, filters={SWITCH: 1}, fields=["name", "provider", "series_key"]):
		if row.provider in registered and row.series_key:
			groups.setdefault((row.provider, row.series_key), []).append(row.name)
	for (name, key), names in groups.items():
		fetched, _result, _message_text = read(registered[name], key)
		if fetched is None:
			continue
		for series in names:
			frappe.db.savepoint(SAVEPOINT)
			try:
				apply(series, registered[name], fetched)
			except Exception:
				frappe.db.rollback(save_point=SAVEPOINT)
				frappe.log_error(
					title=_(rates.TITLE_NOT_SAVED), reference_doctype=DOCTYPE, reference_name=series
				)
			else:
				frappe.db.release_savepoint(SAVEPOINT)


@frappe.whitelist(methods=["POST"])
def fetch_now(series: str) -> dict:
	"""The retrieval of the daily job for one series, for the button "Fetch Now", also while the automatic retrieval is
	off: the person pressing it consents to the one request. What happened, in the words of the user."""
	doc = frappe.get_doc(DOCTYPE, series)
	doc.check_permission("write")
	provider = providers().get(doc.provider)
	if provider is None:
		frappe.throw(_(rates.UNKNOWN_PROVIDER).format(doc.provider or ""))
	fetched, result, message = read(provider, doc.series_key)
	if fetched is None:
		return {"result": result, "message": message}
	return apply(series, provider, fetched)


def switched_on(doc) -> datetime:
	"""When the retrieval was last switched on, from the versions the series keeps (track_changes); the creation of
	the series where no version says so."""
	for version in frappe.get_all(
		"Version",
		filters={"ref_doctype": DOCTYPE, "docname": doc.name},
		fields=["creation", "data"],
		order_by="creation desc",
		limit=100,
	):
		changed = json.loads(version.data or "{}").get("changed") or ()
		if any(field == SWITCH and str(new) in ("1", "True") for field, _old, new in changed):
			return get_datetime(version.creation)
	return get_datetime(doc.creation)


def known_until(doc, values: list[Rate]) -> date | None:
	"""The last day the series knows the rate of: as its provider says; for a series without one, the day entered as
	Valid Until, or else the end of the half-year of its newest value, so that nothing computes indefinitely on the last
	value. None for a series without values."""
	provider = providers().get(doc.get("provider"))
	if provider is not None:
		return provider.known_until(values)
	if doc.get("valid_until"):
		return getdate(doc.valid_until)
	newest = max((row.valid_from for row in values), default=None)
	return rates.half_year_end(newest) if newest else None


def warnings(series: str) -> list[str]:
	"""The warnings of a series today: no value covers today, the provider expects a newer value than the series holds,
	or the automatic retrieval has not succeeded for a week."""
	if not frappe.db.exists(DOCTYPE, series):
		return []
	doc = frappe.get_doc(DOCTYPE, series)
	values, day, found = rows_of(doc), today(), []
	if rates.rate_on(values, day) is None:
		found.append(_(rates.NO_VALUE_TODAY).format(doc.title, formatdate(day)))
	until = known_until(doc, values)
	if values and until is not None and until < day and rates.rate_on(values, day) is not None:
		found.append(_(rates.NOT_KNOWN_AFTER).format(doc.title, formatdate(until)))
	provider = providers().get(doc.provider)
	missing = provider.missing(values, day) if provider is not None else None
	if missing:
		newest = max(row.valid_from for row in values)
		until = provider.known_until(values)
		found.append(
			_(rates.MISSING).format(doc.title, formatdate(missing), formatdate(newest), formatdate(until))
		)
	if provider is not None and not doc.get(SWITCH):
		found.append(_(rates.RETRIEVAL_OFF).format(doc.title, provider.name))
	if doc.get(SWITCH):
		last = get_datetime(doc.last_successful_check) if doc.last_successful_check else None
		since = switched_on(doc)
		if rates.retrieval_overdue(True, last, since, now_datetime()):
			if last and last >= since:
				found.append(_(rates.OVERDUE_SINCE).format(doc.title, formatdate(last)))
			else:
				found.append(_(rates.OVERDUE_NEVER).format(doc.title, formatdate(since)))
	return found


@frappe.whitelist()
def warnings_of(series: str) -> list[str]:
	frappe.has_permission(DOCTYPE, "read", series, throw=True)
	return warnings(series)


def default_interest(
	amount: Decimal,
	first_day: date,
	last_day: date,
	series: str,
	spread: Decimal,
	day_count: str | None = None,
) -> tuple[interest.Period, ...] | None:
	"""The sub-periods of the interest from the series, or None where it does not know the rate of every day."""
	if not frappe.db.exists(DOCTYPE, series):
		return None
	doc = frappe.get_doc(DOCTYPE, series)
	values = rows_of(doc)
	return interest.periods(
		Decimal(amount),
		getdate(first_day),
		getdate(last_day),
		values,
		Decimal(spread),
		day_count or doc.day_count_convention or interest.DEFAULT_CONVENTION,
		known_until(doc, values),
	)
