"""The findings of the setup check of Forderungsbote, without Frappe: a code and the English text of each, which the
report Receivables Setup Check shows (forderungsbote/checks.py finds them on a site)."""

from dataclasses import dataclass

DUPLICATE_HOOK = "duplicate_hook"
IDLE_TWIN = "idle_twin"
NO_INCOME_ACCOUNT = "level_without_income_account"
INDIVIDUAL_AS_BUSINESS = "individual_as_business"
NO_DISPATCH_RULE = "action_without_dispatch_rule"
NOT_CARRIED_OVER = "print_setting_not_carried_over"
DEFAULT_WITHOUT_LEVEL = "default_dunning_type_without_level"
SAME_WORDS = "letter_text_of_another_language"
INTERNAL_NAME_PRINTED = "internal_level_name_printed"
SEPA_NOT_COLLECTED = "sepa_mode_not_collected_by_creditor"
UNKNOWN_DISPATCH_RULE = "unknown_dispatch_rule"
TEXTS_BY_CODE = {
	DUPLICATE_HOOK: "{0} also handles the event {1} of {2} with its own direct-debit settings, so Forderungsbote leaves that event to it and its mandates and creditor identifier are not used there. Set up direct debit as Forderungsbote documents it and empty the direct-debit setting of {0}, or update {0} so that it gives the event up.",
	IDLE_TWIN: "Error: {0} still registers the event {1} of {2} but has no direct-debit settings, so its method does nothing and Forderungsbote handles the event. Update {0} so that it gives the event up.",
	NO_INCOME_ACCOUNT: "The level {0} claims interest or a fee but names no income account; a Dunning of it cannot be submitted.",
	INTERNAL_NAME_PRINTED: "The levels of {0} print with the print format {1}, which shows the internal name of the level (with the company's abbreviation) as the heading of the letter. Make a print format that prints the field Printed Title, such as the print app's, the default print format of Dunning or name it on the actions of the levels.",
	SEPA_NOT_COLLECTED: "The mode of payment {0} is collected by SEPA direct debit but not marked as collected by the creditor. Save it once, which sets the mark.",
	SAME_WORDS: "The letter text of the level {0} in {1} has the words of its text in {2} (or the print app's own text taken over for one language). Set the texts of the existing levels in {1} anew from the preset in Load German Levels, or correct them on the level.",
	DEFAULT_WITHOUT_LEVEL: "The default Dunning Type of {0} is {1}, which has no level, so a Dunning made from an invoice starts without one. Load German Levels offers to make the payment reminder the default; or untick Default on {1}.",
	NOT_CARRIED_OVER: "Level {1} of the print app's settings for {0}: its {2} is not carried over into the levels of Forderungsbote. Load the German levels for the company, or enter it on the level by hand.",
	NO_DISPATCH_RULE: "Row {1} of the level {0} says {2} but names no dispatch rule, so nothing sends it automatically. Name the rule of the dispatch app that sends it, or install an app that provides dispatch rules.",
	UNKNOWN_DISPATCH_RULE: "Row {1} of the level {0} names the dispatch rule {2}, which no app of this site offers. Choose a rule the dispatch app offers, or install it.",
	INDIVIDUAL_AS_BUSINESS: "The customer {0} is of type Individual but not marked as a consumer, so dunning treats it as a business. Check it once and tick Consumer where it is one.",
}
TEXTS = tuple(TEXTS_BY_CODE.values())


@dataclass(frozen=True, slots=True)
class Finding:
	code: str
	values: tuple = ()

	@property
	def text(self) -> str:
		return TEXTS_BY_CODE[self.code]
