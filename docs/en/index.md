# Forderungsbote documentation

[Deutsch](../de/index.md)

Forderungsbote is a Frappe app for ERPNext 16 that runs the claim after the invoice: how a sales invoice is collected, when its customer is reminded, which charges the law allows, and from when and at which rate default interest runs. It is before 1.0, and its first production use is still ahead ([README](../../README.md)).

## Pages

- [Interfaces](schnittstellen.md): what other apps may rely on: the DocTypes and fields the app owns, the functions they may call, the hooks they may declare and the document events the app takes part in, with the state of each part.
- [Development](development.md): how to run the tests and linters, how the translations and the German mirror of the documentation are kept in step, and how a change reaches `main`.
- [Disclaimer](haftungsausschluss.md): no warranty, no legal or tax advice, responsibility for every claim, and the state of the project.

## State

The app installs on a site with ERPNext 16 and shows its workspace with the block "About Forderungsbote".
