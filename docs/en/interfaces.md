# Interfaces

[Deutsch](../de/schnittstellen.md)

This page lists everything other apps may rely on: the DocTypes and fields Forderungsbote owns, the functions they may call, the hooks they may declare and the document events Forderungsbote takes part in. Anything not listed here is internal and may change without notice. Every pull request that changes an entry changes this page with it.

Forderungsbote imports no other app of its family and not eu_einvoice. Another app reaches Forderungsbote the same way: it checks `"forderungsbote" in frappe.get_installed_apps()`, looks a function up at call time with `frappe.get_attr("forderungsbote.api.<name>")`, reads the DocTypes below by their names, and declares the hooks below in its own `hooks.py`. Without Forderungsbote installed, nothing of it is there to read, and the other app keeps working without it.

## State of each part

| Part | State |
|---|---|
| [SEPA direct debit](#sepa-direct-debit) | built |
| [Reference interest rate and default interest](#reference-interest-rate-and-default-interest) | built |
| [Dunning by level](#dunning-by-level) | built |

A part marked "not merged yet" is the agreed contract; its names do not change without a change of this page.

## Conventions

- Money crosses the interface as `decimal.Decimal`, rates as `Decimal` percentages per year (`1.27` is 1.27 %), dates as `datetime.date`.
- A function under `forderungsbote.api` runs with the rights of the caller's session and checks the rights its entry names; without them it raises `frappe.PermissionError`.
- A function that cannot answer returns `None` or an empty list as its entry says; it does not raise for a missing record.
- `forderungsbote.api.describe() -> dict` answers `{"app": "forderungsbote", "version", "interface", "functions"}`: the interface number (now 1) and the names of the functions of `forderungsbote.api`. Within one interface number a function or a key of a result may be added, none removed or changed; a caller checks the number and the function it needs instead of probing signatures. Needs no rights.

## SEPA direct debit

### Data

- **DocType `SEPA Mandate`** (module Forderungsbote, named `MDT-#####`): `company` (Link Company), `customer` (Link Customer), `mandate_reference` (Data, at most 35 characters, unique per company without regard to case), `scheme` (Select: `SEPA Core Direct Debit` or `SEPA B2B Direct Debit`), `sequence_type` (Select: `Recurring` or `One-Off`), `date_of_signature` (Date), `bank_account` (Link Bank Account of the customer with an IBAN, required, so that the e-invoice always carries the debited account), `iban` (fetched from the bank account, read only), `is_default` (Check, at most one enabled default per company and customer), `disabled` (Check).
- **Custom Field `Sales Invoice.sepa_mandate`** (Link SEPA Mandate): the mandate the invoice is collected under.
- **Custom Field `Company.sepa_creditor_identifier`** (Data): the SEPA creditor identifier of the company, stored without spaces in capitals, its check digits checked (EPC262).
- **Custom Field `Mode of Payment.sepa_direct_debit`** (Check): the mode of payment is collected by SEPA direct debit. This is the one declaration every app reads; no app keeps a setting of its own for it.

### Functions

| Function | Result |
|---|---|
| `forderungsbote.api.is_sepa_direct_debit(mode_of_payment: str \| None) -> bool` | Whether the mode of payment is collected by SEPA direct debit. `False` for `None` or an unknown name. Needs no right: it answers yes or no about a declaration and discloses no record, so apps call it while sending or printing as users without rights on Mode of Payment. |
| `forderungsbote.api.sepa_direct_debit_modes() -> list[str]` | The names of all modes of payment collected by SEPA direct debit, sorted. Needs no right: names only. |
| `forderungsbote.api.creditor_identifier(company: str) -> str \| None` | The creditor identifier of the company, or `None` where it has none. Needs read on the company. |
| `forderungsbote.api.sepa_mandate(name: str \| None) -> dict \| None` | The mandate as it reads now, also when disabled: `name`, `company`, `customer`, `mandate_reference`, `scheme`, `scheme_code` (`CORE` or `B2B`, the code of a collection file), `sequence_type`, `sequence_code` (`RCUR` or `OOFF`), `date_of_signature`, `bank_account`, `iban` (of the bank account now, compact), `is_default`, `disabled`. `None` for `None` or an unknown name. Needs read on the mandate. |

### Document events

- `Sales Invoice` `validate`: when a draft is saved or submitted and a row of its payment schedule with an amount uses a mode of payment collected by SEPA direct debit, an invoice that names no mandate gets the only enabled mandate of its company and customer, or the default of several; a mandate the invoice names must be enabled and of its company and customer, or saving is refused. Cancelling and the fields allowed on submit leave the mandate alone.
- `Sales Invoice` `after_einvoice_generation` (raised by eu_einvoice with the document it built): where every row of the payment schedule with an amount is collected by SEPA direct debit, the company has a valid creditor identifier and the invoice names a mandate, the e-invoice gets payment means code 59 (UNTDID 4461), the creditor identifier (BT-90), the mandate reference in every payment term (BT-89) and the debited IBAN of the mandate (BT-91), and loses the credit transfer account of the company (BG-17); it carries exactly one payment means. Any other e-invoice stays as eu_einvoice wrote it. Without eu_einvoice nothing raises the event.
- Both events do nothing while another installed app registers a method of the same name for the same event and still has direct-debit settings of its own (see below); without such settings that app's method finds nothing to do and Forderungsbote's runs. The report Receivables Setup Check names either state, the second as an error.

### Shared with the print app

Until the print app of the family gives them up, it ships `SEPA Mandate` and `Sales Invoice.sepa_mandate` too. Forderungsbote sets the module of both to its own on every install and migrate, before Frappe syncs the files of the apps and again after, so that the app that syncs last does not keep them. Before it is removed itself while the print app still ships them, it hands both to the print app's module, and it keeps their records, the custom field, versions and comments.

The print app removes them in this order, in one release:

1. In a `before_migrate` hook or a `pre_model_sync` patch, set the module of the DocType `SEPA Mandate` and of the Custom Field `Sales Invoice-sepa_mandate` to `Forderungsbote` where Forderungsbote is installed.
2. Then drop the JSON of the DocType and the row of the custom field from its fixtures, and its two hooks on Sales Invoice.
3. Never delete the DocType, its table or the custom field: they hold the mandates and the links of the invoices.

## Reference interest rate and default interest

### Data

- **DocType `Reference Interest Rate`** (module Forderungsbote, named by its title, one record per named series for the whole site): `title` (Data), `country` (Link Country), `issuer` (Data), `provider` (Autocomplete offering the providers registered through the hook below; the series is refused with a provider that is not registered), `series_key` (Data), `day_count_convention` (Select: `Actual/365`, `Actual/Actual`, `30E/365`, `30E/360`, `Actual/360`; default `Actual/365`), `automatic_retrieval` (Check, off after install), `last_successful_check` (Datetime, read only), `valid_until` (Date: for a series without a provider, the last day its newest value holds; empty: the end of the half-year of the newest value), `consumer_spread_limit` (Float: the highest spread above the series a claim against a consumer may carry; a preset sets it where the series has none, 5 for the German base rate; required, and kept from being emptied, as soon as a level of kind All or Consumer uses the series), `values` (Table of `Reference Interest Rate Value`).
- **DocType `Reference Interest Rate Value`** (child table): `valid_from` (Date, unique in its series), `rate` (Float, percent per year). A value holds from its date until the next value of the series.
- **Series `Basiszinssatz § 247 BGB`** of the German preset: country Germany, issuer and provider Deutsche Bundesbank, series key `BBIN1.M.DE.BBK.BBKBAS2.EUR.ME`, Actual/365, with every published value since 1 January 2002; every install and migrate adds shipped values the record lacks and never changes a value it holds. Its name is also `forderungsbote.api.GERMAN_BASE_RATE`.

### Functions

| Function | Result |
|---|---|
| `forderungsbote.api.reference_rates(series: str) -> list[tuple[date, Decimal]]` | The values of the series by date, oldest first; empty for an unknown series. Needs read on the series. |
| `forderungsbote.api.reference_rate_on(series: str, day: date) -> Decimal \| None` | The rate of the series on the day: that of the latest value valid from it or before; `None` where no value covers the day. Needs read on the series. |
| `forderungsbote.api.default_interest(amount: Decimal, first_day: date, last_day: date, series: str, spread: Decimal, day_count: str \| None = None) -> list[dict] \| None` | The interest on the amount for every day from `first_day` to `last_day`, both counted, at the rate of the series plus the spread in percentage points, split at every change of the rate (and at each year end for Actual/Actual), with the day-count convention of the series unless `day_count` names another. One dict per sub-period: `from_date`, `to_date`, `days`, `reference_rate`, `spread`, `rate`, `amount` (`Decimal`, not rounded). An empty list where `first_day` is after `last_day`; `None` where the series does not know the rate of every day: no value before `first_day`, or `last_day` after the last day the series knows (as its provider says; without one, `valid_until` or the end of the half-year of the newest value). Needs read on the series. |
| `forderungsbote.api.reference_rate_warnings(series: str) -> list[str]` | The warnings of the series today in the language of the user: no value covers today, the series knows its rate only up to a day before today, the provider expects a newer value than the series holds (for the German base rate: the half-year that starts on 1 January or 1 July), the automatic retrieval is switched off, or it has not succeeded for a week. Needs read on the series. |

Pure functions without Frappe, which another app may also import only after the installed-app check above: `forderungsbote.interest.periods`, `forderungsbote.claim.default_start` (a rule, due date, day of the invoice, consumer, notice and the earlier reminders as `forderungsbote.claim.Reminder(sent, deadline)`), `forderungsbote.claim.flat_sum`; their signatures are documented in the modules. Default by a reminder begins on the day after its deadline.

### Hooks other apps declare

- **`forderungsbote_reference_rate_providers`**: a list of dotted paths, each to a provider object with `name` (str, the value of the field `provider`), `read(series_key: str) -> tuple[(date, Decimal), ...]` (raises `forderungsbote.rates.Unreadable` with a reason for the user where the answer cannot be read safely, `forderungsbote.rates.Unreachable` where the source cannot be fetched), `decide(stored, fetched, today) -> forderungsbote.rates.Decision` (which fetched values the series takes), `missing(stored, today) -> date | None` (the date of a value the series should hold by today but lacks) and `known_until(stored) -> date | None` (the last day the stored values give the rate of; `None`: open-ended). Forderungsbote registers the provider `Deutsche Bundesbank` itself (`forderungsbote.presets.bundesbank.PROVIDER`).
- **`forderungsbote_presets`**: a list of dotted paths, each to a `forderungsbote.presets.Preset` with its `name`, `series` (`forderungsbote.presets.SeriesPreset`: title, country, issuer, provider, series key, day-count convention, the values it ships and their source), `rules` (`forderungsbote.claim.Rule`: the name offered in the field `interest_start` of a level and the function that returns the first day of default) and `levels`. Every install and migrate creates the series of each preset and adds the values a series lacks. Forderungsbote registers the German preset itself (`forderungsbote.presets.germany.PRESET`). The daily job and the button "Fetch Now" of a series call the provider of the series, append only what `decide` allows and never overwrite a value.

### Jobs and buttons

- Scheduler `daily`: `forderungsbote.reference_rates.daily` fetches every series whose automatic retrieval is on, one request per provider and series.
- Whitelisted `forderungsbote.reference_rates.fetch_now(series: str)` (POST, needs write on the series): the same for one series, also while its automatic retrieval is off, with what happened as `{"result", "message"}`.

## Dunning by level

### Data

ERPNext's `Dunning Type` is the dunning level. Forderungsbote adds these Custom Fields to it:

| Field | Type | Meaning |
|---|---|---|
| `dunning_level` | Int | The level number, 1 for the payment reminder. A Dunning Type without a level is not a level of Forderungsbote, is left as ERPNext has it and counts for no level. |
| `customer_kind` | Select `All`, `Business`, `Consumer` | Which customers the level is for, by the field `Customer.consumer`. A Dunning of the level for a customer of another kind is refused, also one made by hand. |
| `wait_days` | Int | Days after the due date (level 1) or after the previous Dunning before this level is due; at least the `payment_days` of the previous level plus one, so that a level is due the day after the deadline of the one before at the earliest. |
| `payment_days` | Int | Days the letter gives the customer to pay, counted from the date of the Dunning. |
| `reference_interest_rate` | Link Reference Interest Rate | The series default interest is computed from; empty: no interest. |
| `interest_spread` | Float | Percentage points above the reference rate. A level of kind All or Consumer needs a series with a `consumer_spread_limit` and carries no more than it; a Dunning computes at most that limit for a consumer, also where the limit was lowered after the level was saved. |
| `interest_start` | Select | The rule for the start of default, among the rules of the site: the built-in `Day After the First Reminder` (the day after the payment period of the first reminder) and `Due Date`, and the rules of the presets, for Germany `First Reminder or 30 Days After Due Date and Receipt`. |
| `flat_sum_basis` | Select `Once per Invoice`, `Once per Instalment` | The fee of the Dunning Type (`dunning_fee`) counts as damages: only in default, never from a consumer, and repeated by a later Dunning only as far as it is unpaid, once per invoice or once per instalment. |
| `dunning_actions` | Table of `Dunning Type Action` | What happens with a Dunning of this level. |

- **DocType `Dunning Type Action`** (child table): `action` (Select: `Send by E-Mail`, `Send by Post`, `Hand Over to Collection`), `channel` (Autocomplete offering the channel names apps declare through `forderungsbote_dispatch_channels`, checked on save; empty: the sending app chooses), `dispatch_rule` (Autocomplete offering the names of the rules the apps of the site offer through `forderungsbote_dispatch_rules` for the level: the rule of the dispatch app that sends a Dunning of this level for this action; checked on save against those names while at least one app registers a provider, unchecked otherwise and then reported by the setup check), `print_format` (Link Print Format of Dunning; empty: the default print format), `execution` (Select: `By Confirmation`, `Automatic`). A collection company is a channel the dispatch app declares, with its target carried by the dispatch app.
- **Custom Fields on `Dunning`**: `payment_deadline` (Date, read only, the date plus the days to pay of the level; the letter text can print it with `{{ frappe.utils.formatdate(payment_deadline) }}`), `without_charges` (Check) with `waiver_reason` (Small Text, required with it): a person waives for good the interest and fee accrued up to and including the date of the Dunning, never raises them; a later Dunning of the same rows claims no flat sum and interest only from the day after; `interest_problem` (Small Text, read only): why interest cannot be computed; `charges_note` (Small Text, read only): an earlier Dunning whose unpaid charges are not carried forward and why, or a row whose balance the payments do not explain; `charges_not_carried` (Table of `Dunning Charges Not Carried`: `dunning`, `reason` as one of the codes `resolved`, `waived`, `customer_kind_changed`, `other_legal_basis`, `consumer`, `credited_since`, `rate_corrected`); `interest_series`, `applied_spread`, `applied_flat_sum_basis` (read only): the legal basis the Dunning was computed with, which a later Dunning compares before carrying its charges forward; `customer_kind` (Data, read only): `Business` or `Consumer` as the customer was marked when the Dunning was validated; `interest_periods` (Table of `Dunning Interest Period`).
- **DocType `Dunning Interest Period`** (child table): `sales_invoice`, `payment_schedule` (Data, empty for an invoice without one), `from_date`, `to_date` (both counted), `days`, `outstanding` (the balance in that period), `reference_rate`, `spread`, `rate`, `amount` (rounded so that the periods of a row add up to its interest), `carried_from` (Link Dunning: unpaid charges of an earlier Dunning of the same rows carried forward).
- **Custom Field `Customer.consumer`** (Check): the customer is a consumer. Set when a customer of type Individual is created, changeable; every rule reads this field and nothing else. On install, and once by a patch on a site that had the app before, customers of type Individual are marked where no person has changed the mark (the hidden field `consumer_set_by_hand`, set whenever a person saves the customer with a changed mark, is off, and no Version of the customer names the field); the report Receivables Setup Check lists customers of type Individual that are left unmarked that way.
- Letter texts stay in ERPNext's `Dunning Letter Text` of the Dunning Type. ERPNext books interest and fee of a Dunning to the one income account of its Dunning Type.

### Functions

| Function | Result |
|---|---|
| `forderungsbote.api.due_reminders(company: str, day: date \| None = None, minimum: Decimal = Decimal(1), include_held: bool = False) -> list[dict]` | The cases due for a level on the day (default today) with at least `minimum` outstanding: one dict per invoice and group of payment-schedule rows that share their next level and their latest Dunning, with `sales_invoice`, `payment_schedules` (row names; empty for an opening invoice without a payment schedule), `customer`, `customer_kind`, `customer_disabled`, `currency` and `outstanding` (`Decimal`) of the receivable account, `due_date`, `level_reached`, `dunning_type` and `dunning_level` of the next level, `due_since`, `last_reminder`, `last_reminder_date`, `collected_by_sepa_direct_debit`, `state`. With `include_held` also the cases held back: `state` is `resolved_by_hand` (the latest Dunning was set to Resolved while the rows are open) or `written_off` (a Write Off Entry names the invoice); otherwise `due`. Needs read on Dunning; only invoices the user may read count (User Permissions apply). The checks of an automation (fresh bank data, unassigned payments, excluded customers) are not applied. |
| `forderungsbote.api.preview_dunning(sales_invoice: str, payment_schedules: list[str], dunning_type: str, posting_date: date \| None = None) -> dict` | What the Dunning of the case would claim, without inserting anything: `currency`, `flat_sum`, `total_interest`, `dunning_amount`, `grand_total` (`Decimal`, in the currency of the Dunning), `payment_deadline`, `interest_problem`, `charges_note`, `periods` (the rows of `Dunning Interest Period` as dicts) and `actions` (as `dunning_actions` gives them). Refuses as `make_dunning` does when the case is not due. Needs read on the invoice. |
| `forderungsbote.api.make_dunning(sales_invoice: str, payment_schedules: list[str], dunning_type: str, posting_date: date \| None = None, submit: bool = False, expected_outstanding: Decimal \| None = None, expected_level_reached: int \| None = None) -> str` | Makes the Dunning of the rows (none named: the rows of the case of the invoice due for the Dunning Type) with ERPNext's `create_dunning` and the Dunning Type, inserts it (and submits it when asked) and returns its name. The invoice is locked; the level must be the next one due for exactly these rows on the day; the day is not after today; where given, `expected_outstanding` and `expected_level_reached` must match the case. A second call for the same case and day returns the Dunning the first made; where that one is a draft, the case is checked again, the draft validated anew and submitted when asked. Refusals raise `forderungsbote.dunning_levels.DunningRefused` (a `frappe.ValidationError`) with `code`: `no_level`, `other_company`, `wrong_kind`, `level_not_due`, `rows_differ`, `outstanding_changed`, `level_changed`, `future_date`, `rate_unknown` (submit asked while interest cannot be computed), `draft_exists` (a draft of the same case with another date), `unknown_rule` (the start-of-default rule of the level is not registered), `date_before_previous` (a Dunning of the rows dated later exists), `booked_after_date` (the invoice has entries after the date). Needs create, and submit when asked, on Dunning. |
| `forderungsbote.api.dunning_actions(dunning: str) -> list[dict]` | The actions of the level of the Dunning, in their order: `action`, `channel`, `dispatch_rule` (or `None`), `print_format` (the default print format of Dunning where the row names none), `execution`. Empty for a Dunning whose type has no level. The dispatch app performs each and records what was sent. Needs read on the Dunning. |
| `forderungsbote.api.payment_deadline(dunning: str) -> date \| None` | The `payment_deadline` the Dunning stores; `None` where its type has no level. Needs read on the Dunning. |
| `forderungsbote.api.dunning_level(dunning_type: str) -> dict \| None` | The level fields of the Dunning Type as listed above, with `dunning_type`, `company`, `dunning_fee`, `income_account` and `actions` (as `dunning_actions` gives them, so that a caller can read them before a Dunning exists); `None` for a type without a level. Needs read on the Dunning Type. |

Whitelisted for the desk: `forderungsbote.dunning_levels.load_german_presets(company: str, income_account: str | None = None, dispatch_rules: str | dict | None = None)` (needs create on Dunning Type; refuses without an income account, since the German letters charge; `dispatch_rules` maps the title of a level to the rule its sending actions use, as the preset names none), offered as "Load German Levels" on the list of Dunning Types, whose dialog offers one rule per level where an app offers rules; `forderungsbote.dunning_levels.dispatch_rules(dunning_type: str | None = None)` and `forderungsbote.dunning_levels.german_level_titles()` for these fields; `forderungsbote.dunning_levels.warnings_of_level(dunning_type: str)` (the warnings of the level's series, shown on the forms of Dunning Type and Dunning); and the report "Due Reminders" with its button "Create and Submit Dunnings", which creates on the date the report shows and refuses a future one.

### Document events

- `Dunning` `validate`: for a Dunning whose Dunning Type has a level, after ERPNext has worked out its own values: the level must fit the customer; each row carries interest from the start of default of the level, never before the day after ERPNext's `interest_from`, on the balance of each period (the payments on the invoice lower it from their day), split at every change of the reference rate and stored in `interest_periods`; the Dunning's own `rate_of_interest` shows the rate of the last period, the Dunning Type is not changed; the fee follows `flat_sum_basis`; the Dunning is refused when it is dated before an earlier Dunning of its rows or before an entry on the invoice (codes as for `make_dunning`; ERPNext itself refuses a date before the due date of a row); interest towards a consumer uses at most the `consumer_spread_limit` of the series; a waived earlier Dunning moves the start of interest to the day after it and leaves no flat sum; a credit note or return lowers the balance from the start, a debit note or other raising entry raises it from its day, and where the payments do not explain what is outstanding today the lower of the two counts for the whole period with a note in `charges_note`; the Dunning never claims less than the unpaid charges of an earlier Dunning of the same rows (carried forward) where those are still owed on the same footing (same customer kind, and the reference rate, spread and flat-sum basis the earlier Dunning recorded; not resolved, waived, credited since or computed with a rate corrected since; never towards a consumer), and otherwise names that Dunning in `charges_note`; `payment_deadline` is set and the letter text rendered again when it changes. `without_charges` sets interest and fee to nothing. A Dunning whose type has no level stays as ERPNext made it.
- `Dunning` `before_submit`: a Dunning of a level whose interest cannot be computed is refused with the code `rate_unknown`.
- `Dunning Type` `validate`: the waiting days, the consumer spread of the series and the channels as above.
- `Customer` `before_insert`: `consumer` from the customer type Individual. `Customer` `validate`: `consumer_set_by_hand` when a saved change touches `consumer`.
- `Dunning` `on_change` (ERPNext sets the status of a Dunning with `db_set`, which runs `on_change`, from every path: Payment Entry, Journal Entry, reconciliation, unreconciliation, credit note, cancellation): once a levelled Dunning is Resolved with its rows paid and its charges paid, waived or settled through its own successor, an earlier levelled Dunning whose rows it all covers is resolved with it as `superseded_by` when the later one is a waiver, when its `charges_not_carried` names the earlier one with a reason meaning those charges are not owed any more (`consumer`, `customer_kind_changed`, `credited_since`, `rate_corrected`), or when its charges are at least the earlier one's unpaid charges; otherwise (including `other_legal_basis`, and a later Dunning covering only some of the rows) the earlier one stays open. When it is no longer settled or is cancelled, those it superseded are opened again (or superseded by another settled successor); when ERPNext sets an earlier one back to Unresolved while a settled successor covers it, it is resolved again. A Dunning resolved by hand (Resolved without a successor while something is unpaid) is never changed and settles nothing.

### Hooks other apps declare

- **`forderungsbote_consumer_default_notice`**: a list of dotted paths to functions `(sales_invoice: str) -> bool` that say whether the invoice pointed a consumer to default 30 days after due date and receipt (§ 286 Abs. 3 Satz 1 BGB). One `True` is enough. Without such a function, the 30 days do not count towards a consumer.
- **`forderungsbote_dispatch_channels`**: a list of channel names (str) that the field `channel` of a Dunning Type Action offers and accepts.
- **`forderungsbote_dispatch_rules`**: a list of dotted paths to functions `(dunning_type: str | None) -> list[str]` that return the names of the dispatch rules that can send a Dunning (of that Dunning Type, where one is given). The field `dispatch_rule` offers the union of all names and accepts only those while at least one function is registered. A function runs with the rights of the session and must not write.

### How a Dunning is sent

Forderungsbote creates the Dunning and says, per action of its level, whether it goes automatically or by confirmation and by which dispatch rule (`dunning_actions`, or `dunning_level` before the Dunning exists). The dispatch app sends it by that rule, which owns recipients, template, attachment and sender, and records what was sent; the rules app decides when a Dunning is made and when a confirmed action runs. On a site without a dispatch app, the report "Due Reminders" still creates the Dunnings, the actions name no rule (the setup check says so), and a person sends each Dunning by hand from its form.

## Not part of the interface

Sending a Dunning, deciding whether to send it and recording the sending belong to other apps: Forderungsbote exposes the actions of a level and makes the Dunning, the sending app sends it, and the automation app decides when.
