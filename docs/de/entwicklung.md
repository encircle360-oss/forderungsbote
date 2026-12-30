<!-- translated from docs/en/development.md sha256 cd5b9f63f1c2357aa6c38a63d52f7cd2b3e8875fcd47db76f0d9fa8bc95eeae0 -->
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

Die CI (`.github/workflows/app.yml`) installiert die App auf einer frischen Site, migriert zweimal, prüft, dass jeder Teil der App einmal vorhanden ist, führt die Tests der Site aus, prüft den Desk im Browser (`forderungsbote/tests/e2e`), entfernt die App und prüft die Site ohne sie, für zwei Paare: die aktuelle Versionslinie (`version-16`) und das Minimum, Frappe 16.63.0 mit ERPNext 16.64.1. ERPNext 16.64.1 nennt Frappe 16.60.0, aber sein Rechnungsformular sendet eine Anfrage mit der HTTP-Methode QUERY, die Frappe erst ab 16.63.0 annimmt, sodass ein niedrigeres Frappe sie mit „Nicht gestattet“ ablehnt. Jeden Montag prüft ein geplanter Lauf die aktuelle Versionslinie, damit eine Änderung in ERPNext oder Frappe ohne Push auffällt; ein fehlgeschlagener wöchentlicher Lauf eröffnet oder kommentiert ein Issue. GitHub setzt geplante Workflows nach 60 Tagen ohne Aktivität im Repository aus; ein Push oder das erneute Aktivieren des Workflows startet sie wieder.

## Übersetzungen

Die Oberfläche hat englische Quelltexte und ihre deutschen Zeilen in `forderungsbote/translations/de.csv`. `test_translations.py` schlägt fehl für einen Text ohne seine Zeile und für eine Zeile, deren Text die App nicht mehr hat.

Die Dokumentation ist englisch unter `docs/en/` mit einem deutschen Spiegel gleichen Namens unter `docs/de/`; `README.md` und `CHANGELOG.md` haben `README.de.md` und `CHANGELOG.de.md`. Die erste Zeile einer deutschen Seite nennt den SHA-256 der englischen Seite, aus der sie übersetzt wurde; `test_docs.py` schlägt deshalb fehl, wenn sich eine englische Seite ändert, bis ihr Spiegel folgt, und der fehlschlagende Test zeigt die zu schreibende Zeile.

## Eine Änderung

Jede Änderung kommt über einen Pull Request mit grüner CI auf `main`: zuerst ein Commit mit dem fehlschlagenden Test, dann der Commit, der ihn bestehen lässt, mit der Dokumentation in beiden Sprachen und dem Eintrag in beiden Changelogs ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
