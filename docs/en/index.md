# Forderungsbote documentation

[Deutsch](../de/index.md)

Forderungsbote is a Frappe app for ERPNext 16 that runs the claim after the invoice: how a sales invoice is collected, when its customer is reminded, which charges the law allows, and from when and at which rate default interest runs. It is before 1.0, and its first production use is still ahead ([README](../../README.md)).

## Pages

- [Interfaces](interfaces.md): what other apps may rely on: the DocTypes and fields the app owns, the functions they may call, the hooks they may declare and the document events the app takes part in, with the state of each part.
- [SEPA direct debit](sepa.md): mandates, the creditor identifier, the mark on the mode of payment, the mandate of an invoice and the direct debit in its e-invoice.
- [Reference interest rate and default interest](reference-rates.md): series of reference rates for the whole site, the German base rate and its retrieval from the Deutsche Bundesbank, the warnings, the interest split at every change of the rate, the day-count conventions, the start of default and the flat sum.
- [Dunning by level](dunning.md): ERPNext's Dunning Type as the level, which claims are due, the charges of a Dunning with its interest periods and flat sum, dunning by hand with the report Due Reminders, and the German presets.
- [Development](development.md): how to run the tests and linters, how the translations and the German mirror of the documentation are kept in step, and how a change reaches `main`.
- [Disclaimer](disclaimer.md): no warranty, no legal or tax advice, responsibility for every claim, and the state of the project.

## State

The app installs on a site with ERPNext 16 and shows its workspace with the block "About Forderungsbote". It keeps SEPA mandates, the creditor identifier of each company and the mark on the modes of payment collected by direct debit, gives each sales invoice its mandate and writes the direct debit into its e-invoice. It keeps reference interest rates as dated series for the whole site, with the German base rate as a preset, and computes default interest split at every change of the rate. ERPNext's Dunning Type is the dunning level: the app says which claims are due for which level, makes the Dunning with its interest periods and flat sum, lists the actions of the level, and ships German presets.
