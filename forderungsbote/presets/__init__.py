"""Presets: what a country's law or practice brings to the neutral model, as data a site loads, without Frappe. A preset
registers series of reference rates with the values it ships, rules for the start of default and, where it has them,
dunning levels. The hook forderungsbote_presets names the presets of a site; Forderungsbote ships the German one
(forderungsbote/presets/germany.py), and another app may add its own."""

from dataclasses import dataclass
from decimal import Decimal

from forderungsbote.claim import Rule
from forderungsbote.rates import Rate


@dataclass(frozen=True, slots=True)
class SeriesPreset:
	"""A series of a reference rate as a preset creates it: its title, country, issuer, provider, series key, day-count
	convention and the values it ships, where they come from."""

	title: str
	country: str
	issuer: str
	provider: str
	series_key: str
	day_count: str
	values: tuple[Rate, ...]
	source: str = ""
	consumer_spread_limit: Decimal | None = None
	titles: tuple[tuple[str, str], ...] = ()
	"""The title a letter prints for the series, per language: (language, title)."""


@dataclass(frozen=True, slots=True)
class Text:
	"""A letter text of a level in one language, as ERPNext's Dunning Letter Text holds it (a Jinja template over the
	fields of the Dunning), with the title the letter prints in that language. The body starts with the salutation, so
	that it reads as a finished letter and stays editable as data."""

	language: str
	body: str
	closing: str
	title: str = ""


@dataclass(frozen=True, slots=True)
class Action:
	action: str
	execution: str


@dataclass(frozen=True, slots=True)
class LevelPreset:
	"""A dunning level as a preset ships it: the title of its Dunning Type and the values of its level fields."""

	title: str
	number: int
	customer_kind: str
	wait_days: int
	payment_days: int
	fee: Decimal = Decimal(0)
	series: str | None = None
	spread: Decimal = Decimal(0)
	interest_start: str = ""
	flat_sum_basis: str = ""
	actions: tuple[Action, ...] = ()
	texts: tuple[Text, ...] = ()

	@property
	def charged(self) -> bool:
		return bool(self.fee) or self.series is not None


@dataclass(frozen=True, slots=True)
class Preset:
	name: str
	series: tuple[SeriesPreset, ...] = ()
	rules: tuple[Rule, ...] = ()
	levels: tuple[LevelPreset, ...] = ()
