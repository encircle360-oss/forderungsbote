"""The findings of the setup check of Forderungsbote, without Frappe: a code and the English text of each, which the
report Receivables Setup Check shows (forderungsbote/checks.py finds them on a site)."""

from dataclasses import dataclass

DUPLICATE_HOOK = "duplicate_hook"
IDLE_TWIN = "idle_twin"
NO_INCOME_ACCOUNT = "level_without_income_account"
INDIVIDUAL_AS_BUSINESS = "individual_as_business"
TEXTS_BY_CODE = {
	DUPLICATE_HOOK: "{0} also handles the event {1} of {2} with its own direct-debit settings, so Forderungsbote leaves that event to it and its mandates and creditor identifier are not used there. Set up direct debit as Forderungsbote documents it and empty the direct-debit setting of {0}, or update {0} so that it gives the event up.",
	IDLE_TWIN: "Error: {0} still registers the event {1} of {2} but has no direct-debit settings, so its method does nothing and Forderungsbote handles the event. Update {0} so that it gives the event up.",
	NO_INCOME_ACCOUNT: "The level {0} claims interest or a fee but names no income account; a Dunning of it cannot be submitted.",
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
