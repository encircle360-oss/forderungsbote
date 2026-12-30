# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Forderungsbote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The app for Frappe 16 and ERPNext 16 with its module, workspace, sidebar, rail entry and the block "About Forderungsbote", which ends with the installed version and the copyright.
- The page [Interfaces](docs/en/interfaces.md) lists what other apps may rely on: the DocTypes and fields of SEPA direct debit, of the reference interest rate and of dunning by level, the functions under `forderungsbote.api`, the hooks other apps declare and the document events; each part names whether it is merged yet.
- The README follows the sibling projects section by section, and the page [Disclaimer](docs/en/disclaimer.md) says what no warranty, no legal advice and the responsibility for every claim mean.
- SEPA direct debit ([SEPA direct debit](docs/en/sepa.md)): the DocType SEPA Mandate with the name and fields it had in Briefbote and the new sequence type (recurring or one-off), the field SEPA Mandate on Sales Invoice, the SEPA creditor identifier on Company with its check digits checked, and the mark Collected by SEPA Direct Debit on Mode of Payment as the one declaration every app reads. A draft invoice whose payment schedule is collected by direct debit gets the only or the default mandate of its customer, a mandate of another company or customer or a disabled one is refused, and the e-invoice of eu_einvoice gets code 59, creditor identifier, mandate reference and the debited account where the whole invoice is debited. Installing takes over the creditor identifiers and the direct-debit mode of payment from Business Document Settings.
- Forderungsbote takes the DocType SEPA Mandate and the field SEPA Mandate of the Sales Invoice into its own module on every install and migrate, hands them back before it is removed while the print app still ships them, takes them again after every migration, so that an app that syncs later does not keep them, and steps aside with its mandate hook and its e-invoice writer while the print app's methods of the same name are registered and it still has direct-debit settings; the report Receivables Setup Check names that, and as an error where the print app's methods remain without settings. A mandate's bank account needs an IBAN. A mandate needs the customer's bank account, and the e-invoice carries exactly one payment means. The functions for other apps that return records check the read rights they name; the declaration whether a mode of payment is collected by direct debit needs none.
