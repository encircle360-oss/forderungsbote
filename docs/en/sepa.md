# SEPA direct debit

[Deutsch](../de/sepa-lastschrift.md)

A company collects an invoice by SEPA direct debit when the customer has given it a mandate. Forderungsbote keeps the mandates, the creditor identifier of the company and the one mark which modes of payment are collected by direct debit, gives each sales invoice its mandate and writes the direct debit into its e-invoice. The interfaces for other apps are on the page [Interfaces](interfaces.md#sepa-direct-debit).

## Setting up

1. **Creditor identifier:** in the Company, field SEPA Creditor Identifier, such as the example DE98ZZZ09999999999 of the Deutsche Bundesbank. It is stored without spaces in capitals; an identifier whose check digits do not match (EPC262, ISO 7064 MOD 97-10) is refused, and a German one has 18 characters.
2. **Mode of payment:** mark the mode of payment used for direct debit with Collected by SEPA Direct Debit. Every app of the family reads this mark; there is no second setting.
3. **Mandates:** one SEPA Mandate per mandate the customer has signed: company, customer, mandate reference, scheme (core or B2B), sequence type (recurring or one-off), date of signature and the customer's bank account, which is required and must have an IBAN.

## Mandates

- The mandate reference has at most 35 characters of the SEPA character set (letters, digits, space and / - ? : ( ) . , ' +), neither begins nor ends with / and holds no // (EPC016, attribute AT-01). It is unique per company without regard to case, as banks compare it.
- The bank account must be one of the customer; its IBAN is shown on the mandate and goes into the e-invoice.
- A customer may give a company several mandates, such as one per contract or a core and a B2B mandate side by side. Of the enabled mandates of a customer for a company at most one is the default.
- A disabled mandate is no longer given to an invoice; an invoice submitted before keeps it.
- Scheme and sequence type have the codes of a collection file: CORE or B2B, and RCUR for a recurring mandate (the first collection needs no FRST since the rulebook of November 2016) or OOFF for a one-off mandate.

## The mandate of an invoice

When a draft Sales Invoice is saved or submitted and a row of its payment schedule with an amount uses a mode of payment collected by SEPA direct debit, an invoice without a mandate gets the only enabled mandate of its customer for its company, or the default of several; with several and no default it gets none, and the field SEPA Mandate offers only the enabled mandates of the customer for the company. A mandate the invoice names must be enabled and belong to its company and customer. Cancelling and the fields allowed after submitting leave the mandate alone, and a copy of the invoice keeps it.

## The direct debit in the e-invoice

When eu_einvoice is installed, it raises the event after_einvoice_generation with the document it built. Where every row of the payment schedule with an amount is collected by SEPA direct debit, the company has a valid creditor identifier and the invoice names a mandate, Forderungsbote writes payment means code 59 (UNTDID 4461), the creditor identifier (BT-90), the mandate reference in every payment term (BT-89) and the IBAN of the mandate's account (BT-91), and removes the company's account for a transfer (BG-17), as XRechnung asks (BR-DE-25-a/b, BR-DE-30, BR-DE-31). A schedule that mixes direct debit and transfer keeps what eu_einvoice wrote, since the XML names one payment means for the whole invoice.

## Taken over on installation

Installing Forderungsbote on a site that kept these settings in Business Document Settings of the print app takes them over: the creditor identifier of each company goes to the company where it has none, and the mode of payment named there for direct debit gets the mark Collected by SEPA Direct Debit. The SEPA mandates and the field SEPA Mandate of the invoices keep their names and values.

## Removing the app

Mandates are records a company has to keep. Removing Forderungsbote drops the tables of its module, so it is refused while SEPA mandates exist that no other installed app still ships the DocType for, or Dunnings with interest periods, and says how many. To remove it anyway, export these records and set `forderungsbote_remove_records` to 1 in the site configuration. While another app still ships SEPA Mandate, the DocType and the field go back to that app and the mandates stay. The steps of the removal commit nothing and change no table, so a dry run deletes nothing.

## Shared with the print app

This section and the code behind it stay until a release of the print app without its own SEPA parts is out.

While the print app of the family still ships the DocType SEPA Mandate and the field SEPA Mandate of the invoice, Forderungsbote keeps them in its own module, steps aside with its two events where the print app still registers its own of the same name and still has direct-debit settings, and the report Receivables Setup Check says so; where the print app has no such settings any more, Forderungsbote's events run and the report shows the print app's leftover events as an error. The order in which the print app gives them up is on the page [Interfaces](interfaces.md#shared-with-the-print-app).
