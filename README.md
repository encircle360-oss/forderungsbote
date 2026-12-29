<div align="center">

<img src="forderungsbote/public/images/forderungsbote-logo.svg" alt="The mark of Forderungsbote: an invoice with a clock beside it" width="80">

# Forderungsbote

**The claim after the invoice in ERPNext 16: SEPA direct-debit mandates, payment reminders and dunning by level, and default interest from a dated reference rate.**

Part of [ERP-Germany](https://github.com/encircle360-oss/erp-germany), the free ERP for German companies, built on ERPNext.

[![App](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml)
[![Linters](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml)
[![License](https://img.shields.io/github/license/encircle360-oss/forderungsbote?label=License)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[What exists today](#what-exists-today) · [Installation](#installation) · [Documentation](#documentation) · [Contributing](#contributing) · [Deutsch](README.de.md)

</div>

> **Status: before 1.0, first production use still ahead.** Try the app on a copy of your site first. [More on the status](#status)

Forderungsbote runs what happens to a sales invoice once it is issued and not yet paid: how it is collected, when the customer is reminded, which charges the law allows, and from when and at which rate default interest runs. It builds on ERPNext's own documents (Sales Invoice, Payment Schedule, Dunning, Dunning Type) and adds what they lack. It works without any other app of its family; apps that print, send or automate read what it owns through the interfaces it documents.

"Bote" is German for messenger or courier, and the name follows the naming of its sibling projects; "Forderung" is German for a claim.

## What exists today

- A Frappe app for Frappe 16 and ERPNext 16 with its module, a workspace, an entry in the sidebar and on the rail of the desk, and the block "About Forderungsbote", which ends with the installed version and the copyright.

## Installation

On a bench with Frappe 16 and ERPNext 16:

```sh
bench get-app https://github.com/encircle360-oss/forderungsbote
bench --site <site> install-app forderungsbote
```

## Documentation

The [documentation](docs/en/index.md) describes what the app does and how it is developed.

## Status

Forderungsbote is before 1.0. Its parts are tested on a real ERPNext 16 site in the CI, but it has not yet run in production. Check every claim it computes before you rely on it.

## Contributing

Issues and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues are reported as described in [SECURITY.md](SECURITY.md).

## Disclaimer

Forderungsbote is provided without warranty. It does not give legal advice. Whoever runs it stays responsible for every claim, reminder and direct debit it makes, and for checking that its presets fit their contracts and customers.

## Licence

[AGPL-3.0-or-later](LICENSE), © encircle360 GmbH and all contributors.
