"""Customers of type Individual from before the mark Consumer existed are consumers, unless a person changed the mark
(forderungsbote/dunning_levels.py says how that is told). The custom field comes first, as this runs before the step
after the migration makes it."""

from forderungsbote import dunning_levels, install


def execute():
	install.make_custom_fields()
	dunning_levels.mark_individuals_as_consumers()
