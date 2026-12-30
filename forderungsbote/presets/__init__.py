"""Presets: what a country's law or practice brings to the neutral model, as data a site loads, without Frappe. A preset
registers series of reference rates with the values it ships, rules for the start of default and, where it has them,
dunning levels. The hook forderungsbote_presets names the presets of a site; Forderungsbote ships the German one
(forderungsbote/presets/germany.py), and another app may add its own."""

from dataclasses import dataclass, field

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


@dataclass(frozen=True, slots=True)
class Preset:
	name: str
	series: tuple[SeriesPreset, ...] = ()
	rules: tuple[Rule, ...] = ()
	levels: tuple = field(default=())
