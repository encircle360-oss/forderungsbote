# Dunning by level

[Deutsch](../de/mahnen.md)

A payment reminder, a first and a second dunning letter are levels. In Forderungsbote ERPNext's Dunning Type is the level, and ERPNext's Dunning stays the record of each letter. Forderungsbote decides which invoices are due for which level, makes the Dunning with the right charges and lists what happens with it; the app that sends performs the actions and records each sending, and an automation decides when. The interfaces for other apps are on the page [Interfaces](interfaces.md#dunning-by-level).

## A level

A Dunning Type with a Level number is a level of Forderungsbote; one without it stays as ERPNext has it and counts for no level. A level has:

- **Customer Kind:** All, Business or Consumer, read from the field Consumer of the customer. A new customer of type Individual is a consumer until someone unticks the field; on install, existing customers of type Individual are marked too, apart from those whose mark a person has changed, and the report Receivables Setup Check lists customers of type Individual that are not marked. A Dunning of a level for another kind of customer is refused, also one made by hand. At one number, a level for the kind comes before one for all.
- **Days to Wait:** after the due date for the first level, after the latest Dunning of the claim for each later one; at least the days to pay of the level before plus one, so that a level is due on the day after the deadline of the one before at the earliest.
- **Days to Pay:** the deadline of the letter, counted from the date of the Dunning. The Dunning stores it as Payment Deadline, and the letter text prints it with `{{ frappe.utils.formatdate(payment_deadline) }}`.
- **Reference Interest Rate** and **Spread:** default interest at the rate of the series plus the spread in percentage points ([Reference interest rate and default interest](reference-rates.md)). Without a series the level claims no interest. A level for all customers or for consumers needs a series with a Highest Spread towards Consumers and carries no more than it (5 points above the German base rate); a Dunning never computes more than that for a consumer.
- **Start of Default:** a rule of the site or of its presets.
- **Flat Sum:** the Dunning Fee counts as damages. It is claimed only for a claim in default and never from a consumer, and a later Dunning repeats it only as far as it is unpaid: once per invoice (the default) or once per instalment.
- **Actions:** what happens with a Dunning of the level, in order: send by e-mail, send by post or hand over to collection, through a channel an app declares and by a dispatch rule the dispatch app offers (it owns recipients, template, attachment and sender), with a print format of Dunning, automatically or by confirmation. The German levels name no rule; their loading dialog offers one per level where a dispatch app is installed, and the report Receivables Setup Check names a sending action without a rule. A collection company is a channel of the dispatch app.

The letter texts stay in ERPNext's Dunning Letter Text of the Dunning Type. ERPNext books interest and fee to the one income account of the Dunning Type; a level that charges without one is a finding of the report Receivables Setup Check.

## Which claims are due

A claim is a row of the payment schedule of a submitted Sales Invoice, as ERPNext counts levels per row; an opening invoice without a payment schedule is one claim. The level a claim has reached is the highest level of the submitted Dunnings with a level that name it; a cancelled Dunning counts for nothing. Its next level is due once the waiting days have passed; no level is skipped. Rows of one invoice due for the same level after the same Dunning go into one Dunning. Only invoices that are no return, with at least the minimum outstanding on the rows (1.00 by default, so that cent remainders are not dunned) and past their due date count. A case is held back when its latest Dunning was set to Resolved by hand while the rows are still open, or when a Write Off Entry names the invoice. Whether a row is collected by SEPA direct debit and whether the customer is disabled is shown, not decided.

## The charges of a Dunning

When a Dunning whose Dunning Type is a level is validated, after ERPNext has worked out its own values:

- Each row carries interest from the start of default of the level, never before the day after ERPNext's `interest_from` (the due date, or the date of an earlier Dunning whose charges were paid), up to the date of the Dunning, both counted.
- The interest is computed on the balance of each period: a payment on the invoice lowers the rows from its day, the oldest row first, as ERPNext applies payments; a credit note or return lowers them from the start, as if the credited part had never been owed; an entry that raises the invoice, booked against it, raises the last row from its day (ERPNext keeps a debit note as a receivable of its own, a claim of its own that leaves the invoice as it is). Where the payments do not explain what a row owes today, the lower of the two counts for the whole period and Notes on the Charges says so. Where that history cannot be read, for an invoice in another currency than its receivable account, the row's outstanding of today is used.
- The interest is split at every change of the reference rate and stored row by row in Interest Periods. The periods are rounded so that they add up to the interest of the row. Where the series does not know the rate of every day, the Dunning stays a draft with the reason on its form and cannot be submitted.
- The flat sum follows the level. The Dunning's own rate shows the rate of the last period; the Dunning Type is not changed.
- A later Dunning never claims less than what is unpaid of the charges of an earlier Dunning of the same rows; the difference is carried forward as a period of its own. That holds only where those charges are still owed on the same footing: the customer kind is the same and the level uses the reference rate, spread and flat-sum basis the earlier Dunning was computed with (as recorded on it, not as its Dunning Type says today), the earlier Dunning is not resolved or waived, the invoice was not credited since and the rates it used were not corrected since; towards a consumer nothing is carried. Otherwise the Dunning is computed on its own, and Notes on the Charges names the earlier Dunning whose charges are not carried.
- Once a later Dunning is settled (its rows paid and its charges paid or waived), by whatever way the payment arrives, an earlier Dunning whose rows it all covers is resolved and names it as its successor if the later one is a waiver, if it recorded that the earlier charges are not owed any more (the customer is a consumer or changed kind, the invoice was credited or a rate corrected since), or if it claimed at least what was unpaid of the earlier one. Otherwise, as when the later level simply claims less (another series, spread or flat-sum basis, a reminder without charges, a final level without charges) or covers only some of the earlier one's rows, the earlier Dunning stays open with its unpaid charges until a person resolves or cancels it; cancelling or unreconciling the payment opens resolved ones again, and a Dunning resolved by hand stays as it is.
- **Without Charges** waives for good, with a required reason, the interest and fee accrued up to and including the date of the Dunning: a later level claims no flat sum for these rows and interest only from the day after. It never raises them.
- A Dunning dated before an earlier Dunning of its rows is refused, as ERPNext refuses one dated before the due date of a row. A past date is allowed only while nothing was booked on the invoice after it, so that the Dunning claims what was outstanding on its date; otherwise it is refused.

This app assumes that default by a reminder begins on the day after the payment period that reminder grants has run out, and that the date of a document stands for its receipt.

## Dunning by hand

The report **Due Reminders** lists the cases of a company that are due on a day, with the level reached, the level due, since when it is due, the interest, flat sum and total the Dunning would claim, its deadline and the notes on its charges (such as an earlier Dunning whose charges are not carried forward), and the cases held back with their reason; it shows only invoices the user may read. Selected due rows become submitted Dunnings with **Create and Submit Dunnings**, dated as the report shows (a future date is refused); a case that changed since or is refused is named and leaves the others. A second creation for the same case returns the Dunning made first; a draft of it is checked again and submitted, and a draft of the same case with another date is named and refused.

## German presets

**Load German Levels** on the list of Dunning Types creates the levels of the German preset for a company, as defaults to be checked and changed, not as code paths. It needs the income account the charges are booked to.

| Level | Title | Customers | Due | Pay | Fee | Interest | Action |
|---|---|---|---|---|---|---|---|
| 1 | Zahlungserinnerung | all | 5 days after due date | 14 days | none | none | e-mail, automatically |
| 2 | 1. Mahnung | businesses | the day after the reminder's deadline (15 days after it) | 14 days | 40 €, once per invoice | base rate + 9 points | e-mail, by confirmation |
| 2 | 1. Mahnung (Verbraucher) | consumers | the same | 14 days | none | base rate + 5 points | e-mail, by confirmation |
| 3 | 2. Mahnung | businesses | the day after the first letter's deadline | 14 days | the flat sum once in total | base rate + 9 points | e-mail, by confirmation |
| 3 | 2. Mahnung (Verbraucher) | consumers | the same | 14 days | none | base rate + 5 points | e-mail, by confirmation |

Each counts the start of default by the German rule of the 30 days and has letter texts in German and English that print the deadline as a date. Each letter text starts with its salutation ("Sehr geehrte Damen und Herren," / "Dear Sir or Madam," for businesses, "Guten Tag" / "Dear" with the customer's name for consumers; the reminder chooses by the customer kind), so that it reads as a finished letter and stays editable, and names the title the letter prints in its language: Zahlungserinnerung / Payment Reminder, Mahnung / Dunning Letter, 2. Mahnung / Second Dunning Letter. Each company of the site gets levels of its own, named with its abbreviation ("Zahlungserinnerung (MHG)"), since ERPNext keeps the name of a Dunning Type unique across companies; the letter prints the title of its letter text, not that name. A level the company already has stays as it is. Where the print app of the family kept days to pay and texts for the levels of the company, they are taken over.
