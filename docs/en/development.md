# Development

[Deutsch](../de/entwicklung.md)

## Layout

The app lives at the root of the repository as the Python package `forderungsbote`. The modules without a Frappe import hold the rules: they are tested without a bench and covered to 100 % of their lines and branches. The modules that read and write a site import Frappe and are tested on a site with ERPNext 16 in the CI.

## Tests and linters

At the root of the repository:

```sh
python -m pip install -r requirements-dev.txt
pytest --cov
pre-commit run --all-files
```

The tests of the site run on a bench with ERPNext 16:

```sh
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app forderungsbote
```

The CI (`.github/workflows/app.yml`) installs the app on a fresh site, migrates twice, checks that each part of the app exists once, runs the tests of the site, checks the desk in a browser (`forderungsbote/tests/e2e`), removes the app and checks the site without it, on two pairs: the current release line (`version-16`) and the minimum, Frappe 16.63.0 with ERPNext 16.64.1. ERPNext 16.64.1 declares Frappe 16.60.0, but its invoice form sends a request with the HTTP method QUERY that Frappe accepts only from 16.63.0 on, so a lower Frappe refuses it with "Not permitted". Every Monday a scheduled run checks the current release line, so that a change in ERPNext or Frappe is noticed without a push; a failed weekly run opens or comments on an issue. GitHub suspends scheduled workflows after 60 days without activity in the repository; a push or re-enabling the workflow starts them again.

## Translations

The user interface has English source texts and their German rows in `forderungsbote/translations/de.csv`. `test_translations.py` fails for a text without its row and for a row whose text the app no longer has.

The documentation is English under `docs/en/` with a German mirror of the same name under `docs/de/`; `README.md` and `CHANGELOG.md` have `README.de.md` and `CHANGELOG.de.md`. The first line of a German page names the SHA-256 of the English page it was translated from, so `test_docs.py` fails when an English page changes until its mirror follows; the failing test shows the line to write.

## A change

Every change reaches `main` through a pull request with green CI: first a commit with the failing test, then the commit that makes it pass, with the documentation in both languages and the entry in both changelogs ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
