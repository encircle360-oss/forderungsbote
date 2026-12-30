<!-- translated from docs/en/development.md sha256 cf9df9ffedf452cb4d3257062e74e7bc1afe114dc2fb4354cb13417ee2fadab0 -->
# Entwicklung

[English](../en/development.md)

## Aufbau

Die App liegt an der Wurzel des Repositorys als Python-Paket `forderungsbote`. Die Module ohne Frappe-Import tragen die Regeln: Sie werden ohne Bench getestet und zu 100 % ihrer Zeilen und Zweige abgedeckt. Die Module, die eine Site lesen und schreiben, importieren Frappe und werden in der CI auf einer Site mit ERPNext 16 getestet.

## Tests und Linter

An der Wurzel des Repositorys:

```sh
python -m pip install -r requirements-dev.txt
pytest --cov
pre-commit run --all-files
```

Die Tests der Site laufen auf einer Bench mit ERPNext 16:

```sh
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app forderungsbote
```

Die CI (`.github/workflows/app.yml`) installiert die App auf einer frischen Site, migriert zweimal, prüft, dass jeder Teil der App einmal vorhanden ist, führt die Tests der Site aus, entfernt die App und prüft die Site ohne sie.

## Übersetzungen

Die Oberfläche hat englische Quelltexte und ihre deutschen Zeilen in `forderungsbote/translations/de.csv`. `test_translations.py` schlägt fehl für einen Text ohne seine Zeile und für eine Zeile, deren Text die App nicht mehr hat.

Die Dokumentation ist englisch unter `docs/en/` mit einem deutschen Spiegel gleichen Namens unter `docs/de/`; `README.md` und `CHANGELOG.md` haben `README.de.md` und `CHANGELOG.de.md`. Die erste Zeile einer deutschen Seite nennt den SHA-256 der englischen Seite, aus der sie übersetzt wurde; `test_docs.py` schlägt deshalb fehl, wenn sich eine englische Seite ändert, bis ihr Spiegel folgt, und der fehlschlagende Test zeigt die zu schreibende Zeile.

## Eine Änderung

Jede Änderung kommt über einen Pull Request mit grüner CI auf `main`: zuerst ein Commit mit dem fehlschlagenden Test, dann der Commit, der ihn bestehen lässt, mit der Dokumentation in beiden Sprachen und dem Eintrag in beiden Changelogs ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
