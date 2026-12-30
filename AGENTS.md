# Notes for coding agents

Coding agents may work on this project, for maintainers and contributors alike. The person who opens a pull request remains responsible for it and must understand the change. This file is the entry point; the rules are in [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/en/development.md](docs/en/development.md) and apply to people and agents alike.

## What an agent needs to know

- **Project:** a Frappe app for Frappe 16 and ERPNext 16 at the root of the repository, Python 3.14, tabs, `ruff`. It owns the claim after the invoice: SEPA direct-debit mandates, payment reminders and dunning by level on ERPNext's own Dunning, and default interest from a dated reference rate ([docs/en/index.md](docs/en/index.md)).
- **Structure:** the pure modules import no Frappe and are covered to 100 % by the tests without a bench: `sepa.py` (creditor identifier, mandate reference, the debit in the e-invoice), `rates/` (series of reference rates; `rates/http.py` is the one request of a provider), `interest.py` (interest by period and day-count convention), `claim.py` (start of default, flat sum), `levels.py` (which claims are due for which level), `presets/` (the German preset as data: the base rate series and its provider, the rule of the 30 days and the levels) and `fields.py` (the custom fields). Their site counterparts are `direct_debit.py`, `reference_rates.py` and `dunning_levels.py`, and `api.py` is what other apps call. The Frappe side is `hooks.py`, the module `forderungsbote/forderungsbote/` with workspace, sidebar, DocTypes and reports, `install.py`, the block "About Forderungsbote" (`about.py`, `about_block.py`, `fixtures/`), `dock/` and `translations/de.csv`. See [docs/en/development.md](docs/en/development.md).
- **Other apps:** Forderungsbote imports no other app of its family and not eu_einvoice (`test_app_files.py` enforces it). What other apps may rely on is listed on [docs/en/interfaces.md](docs/en/interfaces.md); a change to any of it updates that page in the same pull request.
- **Tests:** in `forderungsbote/tests/`. The tests without a bench run with `pytest --cov`; the tests of the site run with a bench, which the CI provides (`.github/workflows/app.yml`). Do not build a bench locally when memory is short; `pytest --cov` and `pre-commit run --all-files` are enough locally.
- **Languages:** code, comments, commit messages and pull requests are English. The user interface has English source texts and a complete German translation in `translations/de.csv`. The documentation is English with a German mirror; `test_docs.py` fails when they drift apart.
- **Commits:** English, imperative, lower case, without prefixes and without trailers, completing "If applied, this commit will …".

## Guard rails

1. **Test first, visible in the history.** First a commit with the failing test, then the commit that makes it pass. No test is weakened, skipped or deleted to get green. The modules without Frappe stay at 100 % line and branch coverage.
2. **Nothing uncertain is claimed.** Interest for a day without a known reference rate is not computed; a claim the law does not allow is not made.
3. **Money is exact.** Amounts in the pure modules are `Decimal`, never `float`, and are never rounded silently.
4. **No real data.** No real names, companies, IBANs, amounts, references, addresses, credentials or host names in code, tests, fixtures, logs, issues, commits or pull requests. Test data is invented; addresses use `example.com`.
5. **No secrets.** An agent never asks for, reads, stores or logs a password, API key, token or certificate of a real system.
6. **One pull request, one topic.** Documentation in both languages, the changelog entry in both changelogs and the interfaces page come in the same pull request.
7. **Nothing unreviewed on `main`.** Every change reaches `main` through a pull request with green CI.
8. **Pinned dependencies.** Whatever is added is pinned exactly and justified; actions by commit SHA with the version as a comment.
9. **New DocTypes and custom fields only with the maintainer's approval.** Propose them in an issue or pull request description first.
10. **No mention of AI tools.** Code, documentation, commits and pull requests do not name AI tools, coding agents or assistants as authors of or contributors to a change, not even in trailers or footers.
11. **Name only what the app builds on.** Frappe, ERPNext, eu_einvoice and the apps of this family may be named; other products are not.
12. **The documentation describes what exists.** Planned behaviour is not described as if it were built.

## Recurring tasks

- **A text in the user interface:** English source text in the code, its German row in `translations/de.csv`; `test_translations.py` checks both directions.
- **A function other apps call:** its entry on the interfaces page in both languages, with arguments, result and the rights it checks.
- **A page of the documentation:** the English page under `docs/en/`, the German page of the same name under `docs/de/` with the same headings and a link to each other, and the first line of the German page as the failing `test_docs.py` shows it.
