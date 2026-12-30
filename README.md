<div align="center">

<img src="forderungsbote/public/images/forderungsbote-logo.svg" alt="The mark of Forderungsbote: an invoice with a clock beside it" width="80">

# Forderungsbote

**The claim after the invoice in ERPNext 16: SEPA direct-debit mandates, payment reminders and dunning by level, and default interest from a dated reference rate.**

Part of [ERP-Germany](https://github.com/encircle360-oss/erp-germany), the free ERP for German companies, built on ERPNext.

[![App](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml)
[![Linters](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml)
[![Release](https://img.shields.io/github/v/release/encircle360-oss/forderungsbote?label=Release&color=blue)](https://github.com/encircle360-oss/forderungsbote/releases/latest)
[![Last commit](https://img.shields.io/github/last-commit/encircle360-oss/forderungsbote?label=Last%20commit)](https://github.com/encircle360-oss/forderungsbote/commits/main)
[![License](https://img.shields.io/github/license/encircle360-oss/forderungsbote?label=License)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[State](#state) · [Installation](#installation) · [Documentation](#documentation) · [Community](#contributing-and-community) · [Deutsch](README.de.md)

</div>

> **Status: in development, not yet fit for use.** Forderungsbote is before 1.0 and has not run in production. What exists already is listed under [State](#state).

Forderungsbote runs what happens to a sales invoice once it is issued and not yet paid: how it is collected, when the customer is reminded, which charges the law allows, and from when and at which rate default interest runs. It builds on ERPNext's own documents (Sales Invoice, Payment Schedule, Dunning, Dunning Type) and adds what they lack. "Bote" is German for messenger, and the name follows the naming of its sibling projects; "Forderung" is German for a claim.

## What Forderungsbote does

- **SEPA direct debit.** SEPA mandates of the customers, the creditor identifier of each company, one mark on a mode of payment that it is collected by direct debit, the mandate of each sales invoice and the direct debit in its e-invoice.
- **Default interest from a dated reference rate.** One series of rates for the whole site, such as the German base rate of § 247 BGB fetched from the Deutsche Bundesbank, and interest split at every change of the rate, with the day-count convention of the series.
- **Dunning by level.** ERPNext's Dunning Type is the level: when it is due, for which customers, with which charges, and what happens with its Dunning. The start of default and the flat sum follow the law, and German presets can be loaded.
- **Nothing that is not certain.** Interest for a day without a known rate is not claimed, and a flat sum is never claimed from a consumer.

## State

**Status: in development, not yet fit for use.** The app installs on a site with ERPNext 16 and shows its workspace with the block "About Forderungsbote". Built are [SEPA direct debit](docs/en/sepa.md) (mandates, the creditor identifier, the mark on the mode of payment, the mandate of each invoice and the direct debit in its e-invoice), the [reference interest rate](docs/en/reference-rates.md) (series for the whole site, the German base rate since 2002 with its retrieval from the Deutsche Bundesbank, and default interest split at every change of the rate) and [dunning by level](docs/en/dunning.md) (ERPNext's Dunning Type as the level, the claims due for each level, the Dunning with its interest by balance and rate and its flat sum, the report Due Reminders and the German presets). The page [Interfaces](docs/en/interfaces.md) lists what other apps may rely on.

## Requirements

- Frappe 16.63.0 and ERPNext 16.64.1 or later (the first release with the fields and functions the charges of a Dunning read); install and migrate refuse an older Frappe or ERPNext, and a version that names no number (a development checkout without a version), with a sentence that says so. Frappe 16.63.0 is the first that accepts the HTTP method QUERY, which the invoice form of ERPNext 16.64.1 uses; ERPNext 16.64.1 itself declares Frappe 16.60.0, which is too low for its invoice form. Only the current major version is supported.
- Python 3.14.

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/encircle360-oss/forderungsbote
bench --site <site> install-app forderungsbote
```

After that "Forderungsbote" is on the rail of ERPNext; the entry opens its workspace.

## Working with the sibling apps

Forderungsbote needs only ERPNext and imports no other app; the apps of the family read what it owns through the [interfaces](docs/en/interfaces.md) it documents:

- **[Briefbote](https://github.com/encircle360-oss/briefbote)** prints invoices and dunning letters; it reads the mandate, the creditor identifier, the interest periods and the payment deadline from Forderungsbote.
- **[Automatisierungsbote](https://github.com/encircle360-oss/automatisierungsbote)** decides by rules when a due reminder is made and sent; it asks Forderungsbote which cases are due and lets it make the Dunning.
- **Versandbote** sends a Dunning through the channel its level names.
- **E-invoice:** eu_einvoice writes the electronic invoice; Forderungsbote adds the SEPA direct debit to it through the event eu_einvoice raises.
- **[ERP-Germany](https://github.com/encircle360-oss/erp-germany)** is a ready container image with ERPNext 16 and the common German apps.

## Documentation

- [Interfaces](docs/en/interfaces.md): what other apps may rely on, with the state of each part
- [SEPA direct debit](docs/en/sepa.md): mandates, creditor identifier, the mandate of an invoice and the direct debit in its e-invoice
- [Reference interest rate and default interest](docs/en/reference-rates.md): series, the German base rate and its retrieval, interest by period, start of default and flat sum
- [Dunning by level](docs/en/dunning.md): levels, due claims, the charges of a Dunning, dunning by hand and German presets
- [Development](docs/en/development.md): tests, linters, translations and how a change reaches `main`
- [Disclaimer](docs/en/disclaimer.md): no warranty, no legal or tax advice, responsibility for every claim
- [Contributing](CONTRIBUTING.md), [Notes for coding agents](AGENTS.md), [Security](SECURITY.md)

## Contributing and community

### Contributions are welcome

Forderungsbote lives from people with different customers, contracts and countries taking part. You can

- **become a maintainer**, for one part or the whole project,
- **open pull requests** for fixes, presets and documentation,
- **test**, especially with other customers, levels and reference rates than ours,
- **improve documentation and examples**,
- **report problems** or propose functions.

Every contribution counts.

### How it works

1. Fork the repository and create a branch
2. Write the change with its tests (test first, see [Contributing](CONTRIBUTING.md))
3. Check locally: `pre-commit run --all-files` and `pytest`
4. Open a pull request with a short description and the source of the rule it follows
5. Go through the review together until it fits

### Becoming a maintainer

Whoever wants to take on lasting responsibility shows it best through pull requests and help in issues and discussions, and then writes to **oss@encircle360.com**.

Who uses the projects is listed at ERP-Germany under [Adopters](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support and professional services

### Community support

- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com) for direct exchange with maintainers and users
- **Issues:** [problems and wishes for Forderungsbote](https://github.com/encircle360-oss/forderungsbote/issues)
- **Discussions:** [questions and exchange](https://github.com/encircle360-oss/forderungsbote/discussions)
- **Problems in ERPNext or Frappe themselves** please report to the respective project: [frappe/erpnext](https://github.com/frappe/erpnext/issues), [frappe/frappe](https://github.com/frappe/frappe/issues)

### Professional support

For introduction, setting up levels and texts, operation and training: **hello@encircle360.com**

## Disclaimer

Forderungsbote is provided without any warranty and, as far as the law allows, without liability (sections 15 and 16 of the [licence](LICENSE)). Forderungsbote is software, not legal or tax advice. Whoever runs it stays responsible for every payment reminder, dunning letter, interest and fee claimed and every direct debit collected with it. It is before 1.0 and not yet in productive use. What this means in detail is on the page [Disclaimer](docs/en/disclaimer.md).

Forderungsbote is not an offer of Frappe Technologies Pvt. Ltd. ERPNext is a trademark of Frappe Technologies Pvt. Ltd. Forderungsbote is not affiliated with it.

## Licence

Forderungsbote is free software under the [GNU Affero General Public License v3.0 or later](LICENSE) (AGPL-3.0-or-later), by encircle360 GmbH and all contributors.

Introduction, operation and support: [encircle360.com](https://encircle360.com/?ref=forderungsbote)
