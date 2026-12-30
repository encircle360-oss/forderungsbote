# Reference interest rate and default interest

[Deutsch](../de/referenzzinssatz.md)

Default interest is a reference rate plus a spread, for every day of default. Forderungsbote keeps each reference rate once for the whole site as a dated series, fetches new values from a provider when that is switched on, warns when a value is missing, and computes interest split at every change of the rate. The interfaces for other apps are on the page [Interfaces](interfaces.md#reference-interest-rate-and-default-interest).

## A series

A Reference Interest Rate is one named series: title, country, issuer, provider, series key, day-count convention, whether its values are fetched automatically, when that last succeeded, and its values. Each value holds from its date until the next one; a date appears only once, and the values are kept in the order of their dates.

A series knows its rate only up to a last day, and interest for a later day is not computed:

- with a provider, as far as the provider says (for the German base rate: the end of the half-year of the newest value);
- without a provider, up to the day entered as Valid Until, or else the end of the half-year of the newest value. Nothing computes indefinitely on the last value.

## Presets

A preset is data a site loads: series with the values they ship, rules for the start of default and dunning levels. Presets register through the hook `forderungsbote_presets`; Forderungsbote ships the German one, and every install and migrate adds a shipped value a series lacks without changing a value it holds.

## The German base rate

The German preset brings the series "Basiszinssatz § 247 BGB" with every value since 1 January 2002, so that old invoices compute: the values up to 1 July 2026 are those of the time series BBIN1.M.DE.BBK.BBKBAS2.EUR.ME of the statistics web service of the Deutsche Bundesbank as read on 29 December 2026, and the value of 2.02 % from 1 January 2027 is the one the Bundesbank announced on its page about the base rate. Its provider is the Deutsche Bundesbank, read from that time series only. Since § 247 Abs. 1 Satz 2 BGB changes the rate on each 1 January and 1 July, the series is known up to the end of the half-year of its newest value.

Installing Forderungsbote on a site that kept base rates by hand in the print app's settings adds those values for a 1 January or 1 July within the plausible band of the Bundesbank where the series lacks the date; a date the companies gave different rates is left out.

## Retrieval

The automatic retrieval is off after installing, so that the site sends no request without consent, and the series warns while it is off. Switched on, a daily job fetches the values of each series from its provider, one request per provider and series key. Fetch Now does the same at once for one series, also while the automatic retrieval is off, and says what happened; the person pressing it consents to that one request. A provider decides which fetched values a series takes; for the Bundesbank only the half-years after the newest stored value, one after the other, up to the half-year after today, and only where the answer agrees with every value the series holds. A series is never overwritten: an answer that contradicts it, cannot be read safely or cannot be fetched changes nothing and is written to the Error Log.

## Warnings

The form of a series warns when no value covers today, when the series knows its rate only up to a day before today, when the provider expects a newer value than the series holds, when the automatic retrieval is switched off, and when it has not succeeded for a week, counted from the last success or from when it was switched on.

## Interest

Interest on an amount from the first day of default to the last day claimed, both counted, is the reference rate of each day plus the spread in percentage points, split into one period per rate. The day-count convention is a field of the series:

| Convention | Days of a period | Days of a year |
|---|---|---|
| Actual/365 (default) | days of the calendar | 365 |
| Actual/Actual | days of the calendar | 365 or 366, split at each year end |
| 30E/365 | each month 30 days, the 31st as the 30th | 365 |
| 30E/360 | each month 30 days, the 31st as the 30th | 360 |
| Actual/360 | days of the calendar | 360 |

This app assumes Actual/365 for the German base rate. Each period names its first and last day, its days, the reference rate, the spread, their sum and its interest, unrounded.

## Start of default and flat sum

The start of default is a choice of the dunning level among the rules the site knows: the built-in "Due Date" (the day after the due date) and "Day After the First Reminder", and the rules the presets register, for Germany "First Reminder or 30 Days After Due Date and Receipt" (§ 286 Abs. 3 BGB, with § 187, § 188 and § 193 BGB; towards a consumer only where the invoice pointed this out).

This app assumes the cautious reading for a reminder: default by a reminder begins on the day after the payment period that this reminder grants has run out, that is the date of the reminder plus the days to pay of its level plus one. It also assumes that the date of a document stands for its receipt, which the app does not know.

The flat sum of a level counts as damages: it is claimed only for a claim in default and never from a consumer, once per invoice (or once per instalment, where the level says so) across its Dunnings. The spread is a value of the level; the German presets set 9 points towards businesses and 5 towards consumers.
