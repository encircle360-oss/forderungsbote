# Interfaces

[Deutsch](../de/schnittstellen.md)

This page lists everything other apps may rely on: the DocTypes and fields Forderungsbote owns, the functions they may call, the hooks they may declare and the document events Forderungsbote takes part in. Anything not listed here is internal and may change without notice. Every pull request that changes an entry changes this page with it.

Forderungsbote imports no other app of its family and not eu_einvoice. Another app reaches Forderungsbote the same way: it checks `"forderungsbote" in frappe.get_installed_apps()`, looks a function up at call time with `frappe.get_attr("forderungsbote.api.<name>")`, reads the DocTypes below by their names, and declares the hooks below in its own `hooks.py`. Without Forderungsbote installed, nothing of it is there to read, and the other app keeps working without it.

## State of each part

| Part | State |
|---|---|
| [SEPA direct debit](#sepa-direct-debit) | built |
| [Reference interest rate and default interest](#reference-interest-rate-and-default-interest) | built |
| [Dunning by level](#dunning-by-level) | not merged yet: built in the pull request "dunning by level" |

A part marked "not merged yet" is the agreed contract; its names do not change without a change of this page.

## Conventions

- Money crosses the interface as `decimal.Decimal`, rates as `Decimal` percentages per year (`1.27` is 1.27 %), dates as `datetime.date`.
- A function under `forderungsbote.api` runs with the rights of the caller's session and checks the rights its entry names; without them it raises `frappe.PermissionError`.
- A function that cannot answer returns `None` or an empty list as its entry says; it does not raise for a missing record.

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

- **DocType `Reference Interest Rate`** (module Forderungsbote, named by its title, one record per named series for the whole site): `title` (Data), `country` (Link Country), `issuer` (Data), `provider` (Autocomplete offering the providers registered through the hook below; the series is refused with a provider that is not registered), `series_key` (Data), `day_count_convention` (Select: `Actual/365`, `Actual/Actual`, `30E/365`, `30E/360`, `Actual/360`; default `Actual/365`), `automatic_retrieval` (Check, off after install), `last_successful_check` (Datetime, read only), `valid_until` (Date: for a series without a provider, the last day its newest value holds; empty: the end of the half-year of the newest value), `values` (Table of `Reference Interest Rate Value`).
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
| `dunning_level` | Int | The level number, 1 for the payment reminder. A Dunning Type without a level is not a level of Forderungsbote and is left as ERPNext has it. |
| `customer_kind` | Select `All`, `Business`, `Consumer` | Which customers the level is for. A customer is a consumer when its customer type is `Individual`. |
| `wait_days` | Int | Days after the due date (level 1) or after the previous level before this level is due. |
| `payment_days` | Int | Days the letter gives the customer to pay, counted from the date of the Dunning. |
| `reference_interest_rate` | Link Reference Interest Rate | The series default interest is computed from; empty: no interest. |
| `interest_spread` | Float | Percentage points above the reference rate. |
| `interest_start` | Select | The start of default: `Day After the First Reminder`, `Due Date`, or `First Reminder or 30 Days After Due Date and Receipt` (§ 286 Abs. 3 BGB: the earlier of the day after the first reminder and the day after 30 days from the due date and the receipt of the invoice; towards a consumer the 30 days count only where the invoice said so). |
| `flat_sum_once` | Check | The fee of the Dunning Type (`dunning_fee`) is a flat sum (§ 288 Abs. 5 BGB): claimed once per invoice across its Dunnings, only once the claim is in default, and never from a consumer. |
| `dunning_actions` | Table of `Dunning Type Action` | What happens with a Dunning of this level. |

- **DocType `Dunning Type Action`** (child table): `action` (Select: `Send by E-Mail`, `Send by Post`, `Hand Over to Collection`), `channel` (Data: the name of a channel an app declares through `forderungsbote_dispatch_channels`; empty: the sending app chooses), `print_format` (Link Print Format of Dunning; empty: the default print format), `execution` (Select: `By Confirmation`, `Automatic`).
- **Custom Field `Dunning.interest_periods`** (Table of `Dunning Interest Period`), filled when the Dunning is validated and its Dunning Type has a level with a reference rate.
- **DocType `Dunning Interest Period`** (child table): `sales_invoice` (Link Sales Invoice), `payment_schedule` (Data, the row of the payment schedule; empty for an invoice without one), `from_date`, `to_date` (Date, both counted), `days` (Int), `outstanding` (Currency, the amount the interest is computed on), `reference_rate`, `spread`, `rate` (Float, percent), `amount` (Currency).
- Letter texts stay in ERPNext's `Dunning Letter Text` of the Dunning Type.

### Functions

| Function | Result |
|---|---|
| `forderungsbote.api.due_reminders(company: str, day: date \| None = None) -> list[dict]` | The cases due for a level on the day (default today): one dict per invoice and group of payment-schedule rows that share their next level and their latest reminder, with `sales_invoice`, `payment_schedules` (list of row names; empty for an invoice without a payment schedule, which ERPNext dunns as a whole only when it is an opening invoice), `customer`, `customer_kind` (`Business` or `Consumer`), `customer_disabled`, `currency`, `due_date` (the earliest of the rows), `outstanding` (`Decimal`, of the rows), `level_reached` (0 before the first reminder), `dunning_type` (the level due), `dunning_level`, `due_since` (the day the level became due), `last_reminder`, `last_reminder_date`, `collected_by_sepa_direct_debit` (a row uses a mode of payment collected by SEPA direct debit). Only submitted invoices that are no return, with an amount outstanding on the rows, past their due date, and only where no Dunning of a later level exists. The checks of an automation (fresh bank data, unassigned payments, excluded customers) are not applied. |
| `forderungsbote.api.make_dunning(sales_invoice: str, payment_schedules: list[str], dunning_type: str, posting_date: date \| None = None, submit: bool = False) -> str` | Makes the Dunning of those rows with ERPNext's own `create_dunning` and the Dunning Type, with interest periods and flat sum as the level says, inserts it (and submits it when asked) and returns its name. Refuses (raises `frappe.ValidationError`) when the Dunning Type is of another company, has no level, or does not fit the customer kind. Needs the caller's right to create (and submit) a Dunning. |
| `forderungsbote.api.dunning_actions(dunning: str) -> list[dict]` | The actions of the level of the Dunning, in their order: `action`, `channel`, `print_format` (the default print format of Dunning where the row names none), `execution`. Empty for a Dunning whose type has no level. |
| `forderungsbote.api.payment_deadline(dunning: str) -> date \| None` | The date of the Dunning plus the payment days of its level; `None` where the type has no level or no payment days. |
| `forderungsbote.api.dunning_level(dunning_type: str) -> dict \| None` | The level fields of the Dunning Type as listed above, with `dunning_type` and `company`; `None` for a type without a level. |

Whitelisted for the desk: `forderungsbote.dunning_levels.load_german_presets(company: str, income_account: str | None = None)` (needs create on Dunning Type) and the report "Due Reminders" with its button "Create and Submit Dunnings".

### Document events

- `Dunning` `validate`: for a Dunning whose Dunning Type has a level, after ERPNext has worked out its own values: each row carries interest from the start of default of the level, never earlier than ERPNext's `interest_from` (so interest up to a paid Dunning is not charged twice), split at every change of the reference rate and stored in `interest_periods`; `rate_of_interest` is the rate of the last sub-period; the fee is the flat sum as the level says; the totals follow. A Dunning whose type has no level stays as ERPNext made it.

### Hooks other apps declare

- **`forderungsbote_consumer_default_notice`**: a list of dotted paths to functions `(sales_invoice: str) -> bool` that say whether the invoice pointed a consumer to default 30 days after due date and receipt (§ 286 Abs. 3 Satz 1 BGB). One `True` is enough. Without such a function, the 30 days do not count towards a consumer.
- **`forderungsbote_dispatch_channels`**: a list of channel names (str) that the field `channel` of a Dunning Type Action offers.

## Not part of the interface

Sending a Dunning, deciding whether to send it and recording the sending belong to other apps: Forderungsbote exposes the actions of a level and makes the Dunning, the sending app sends it, and the automation app decides when.
