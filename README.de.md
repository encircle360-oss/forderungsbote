<!-- translated from README.md sha256 b5b482fff4f1288201363998fab49e703f16bf5ba25519ec2847e0aa9e068503 -->
<div align="center">

<img src="forderungsbote/public/images/forderungsbote-logo.svg" alt="Das Zeichen von Forderungsbote: eine Rechnung mit einer Uhr daneben" width="80">

# Forderungsbote

**Die Forderung nach der Rechnung in ERPNext 16: SEPA-Lastschriftmandate, Zahlungserinnerungen und Mahnungen nach Stufen und Verzugszinsen aus einem datierten Referenzzinssatz.**

Bestandteil von [ERP-Germany](https://github.com/encircle360-oss/erp-germany), dem freien ERP für deutsche Unternehmen auf Basis von ERPNext.

[![App](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml)
[![Linter](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml)
[![Sicherheit](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml)
[![Release](https://img.shields.io/github/v/release/encircle360-oss/forderungsbote?label=Release&color=blue)](https://github.com/encircle360-oss/forderungsbote/releases/latest)
[![Letzter Commit](https://img.shields.io/github/last-commit/encircle360-oss/forderungsbote?label=Letzter%20Commit)](https://github.com/encircle360-oss/forderungsbote/commits/main)
[![Lizenz](https://img.shields.io/github/license/encircle360-oss/forderungsbote?label=Lizenz)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Chat%20beitreten-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Stand](#stand) · [Installation](#installation) · [Dokumentation](#dokumentation) · [Community](#mitwirken-und-community) · [English](README.md)

</div>

> **Status: in Entwicklung, noch nicht einsatzfähig.** Forderungsbote ist vor 1.0 und lief noch nicht im Betrieb. Was es schon gibt, steht unter [Stand](#stand).

Forderungsbote führt, was mit einer Ausgangsrechnung geschieht, wenn sie gestellt und noch nicht bezahlt ist: wie sie eingezogen wird, wann der Kunde erinnert wird, welche Kosten das Gesetz erlaubt und ab wann und zu welchem Satz Verzugszinsen laufen. Die App baut auf den Dokumenten von ERPNext auf (Ausgangsrechnung, Zahlungsplan, Mahnung, Mahnart) und ergänzt, was ihnen fehlt. „Bote“ folgt der Namensgebung der Schwesterprojekte; eine „Forderung“ ist der Anspruch auf die Zahlung.

## Was Forderungsbote macht

- **SEPA-Lastschrift.** SEPA-Mandate der Kunden, die Gläubiger-Identifikationsnummer jedes Unternehmens, eine Markierung an der Zahlungsart, dass sie per Lastschrift eingezogen wird, das Mandat jeder Ausgangsrechnung und die Lastschrift in ihrer E-Rechnung.
- **Verzugszinsen aus einem datierten Referenzzinssatz.** Eine Reihe von Sätzen für die ganze Site, etwa der Basiszinssatz nach § 247 BGB, abgerufen bei der Deutschen Bundesbank, und Zinsen, geteilt an jeder Änderung des Satzes, mit der Zinsmethode der Reihe.
- **Mahnen nach Stufen.** Die Mahnart von ERPNext ist die Stufe: wann sie fällig ist, für welche Kunden, mit welchen Kosten und was mit ihrer Mahnung geschieht. Verzugsbeginn und Pauschale folgen dem Gesetz, und deutsche Vorlagen lassen sich laden.
- **Nichts, was nicht sicher ist.** Zinsen für einen Tag ohne bekannten Satz werden nicht gefordert, und eine Pauschale nie von einem Verbraucher.

## Stand

**Status: in Entwicklung, noch nicht einsatzfähig.** Die App installiert sich auf einer Site mit ERPNext 16 und zeigt ihren Arbeitsbereich mit dem Block „Über Forderungsbote“. Gebaut sind die [SEPA-Lastschrift](docs/de/sepa-lastschrift.md) (Mandate, die Gläubiger-Identifikationsnummer, die Markierung an der Zahlungsart, das Mandat jeder Rechnung und die Lastschrift in ihrer E-Rechnung), der [Referenzzinssatz](docs/de/referenzzinssatz.md) (Reihen für die ganze Site, der deutsche Basiszinssatz seit 2002 mit seinem Abruf bei der Deutschen Bundesbank und Verzugszinsen, geteilt an jeder Änderung des Satzes) und das [Mahnen nach Stufen](docs/de/mahnen.md) (die Mahnart von ERPNext als Stufe, die für jede Stufe fälligen Forderungen, die Mahnung mit Zinsen je Saldo und Satz und ihrer Pauschale, der Bericht „Fällige Mahnungen“ und die deutschen Vorlagen). Die Seite [Schnittstellen](docs/de/schnittstellen.md) nennt, worauf sich andere Apps verlassen dürfen.

## Voraussetzungen

- Frappe 16.63.0 und ERPNext 16.64.1 oder neuer (die erste Version mit den Feldern und Funktionen, die die Kosten einer Mahnung lesen); Installation und Migration lehnen ein älteres Frappe oder ERPNext ab und eine Version, die keine Nummer nennt (ein Entwicklungsstand ohne Version), mit einem Satz, der es sagt. Frappe 16.63.0 ist das erste, das die HTTP-Methode QUERY annimmt, die das Rechnungsformular von ERPNext 16.64.1 verwendet; ERPNext 16.64.1 selbst nennt Frappe 16.60.0, was für sein Rechnungsformular zu niedrig ist. Unterstützt wird nur die jeweils aktuelle Hauptversion.
- Python 3.14.

## Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/encircle360-oss/forderungsbote
bench --site <site> install-app forderungsbote
```

Danach steht in der Leiste von ERPNext „Forderungsbote“; der Eintrag öffnet ihren Arbeitsbereich.

## Zusammenspiel

Forderungsbote setzt nur ERPNext voraus und importiert keine andere App; die Apps der Familie lesen, was ihr gehört, über die [Schnittstellen](docs/de/schnittstellen.md), die sie dokumentiert:

- **[Briefbote](https://github.com/encircle360-oss/briefbote)** druckt Rechnungen und Mahnungen; er liest Mandat, Gläubiger-Identifikationsnummer, Zinszeiträume und Zahlungsfrist bei Forderungsbote.
- **[Automatisierungsbote](https://github.com/encircle360-oss/automatisierungsbote)** entscheidet nach Regeln, wann eine fällige Mahnung erstellt und versendet wird; er fragt Forderungsbote, welche Fälle fällig sind, und lässt sie die Mahnung erstellen.
- **Versandbote** versendet eine Mahnung über den Kanal, den ihre Stufe nennt.
- **E-Rechnung:** eu_einvoice schreibt die elektronische Rechnung; Forderungsbote ergänzt sie über das Ereignis, das eu_einvoice auslöst, um die SEPA-Lastschrift.
- **[ERP-Germany](https://github.com/encircle360-oss/erp-germany)** ist ein fertiges Container-Image mit ERPNext 16 und den gängigen deutschen Apps.

## Dokumentation

- [Schnittstellen](docs/de/schnittstellen.md): worauf sich andere Apps verlassen dürfen, mit dem Stand jedes Teils
- [SEPA-Lastschrift](docs/de/sepa-lastschrift.md): Mandate, Gläubiger-Identifikationsnummer, das Mandat einer Rechnung und die Lastschrift in ihrer E-Rechnung
- [Referenzzinssatz und Verzugszinsen](docs/de/referenzzinssatz.md): Reihen, der deutsche Basiszinssatz und sein Abruf, Zinsen je Zeitraum, Verzugsbeginn und Pauschale
- [Mahnen nach Stufen](docs/de/mahnen.md): Stufen, fällige Forderungen, die Kosten einer Mahnung, Mahnen von Hand und deutsche Vorlagen
- [Entwicklung](docs/de/entwicklung.md): Tests, Linter, Übersetzungen und wie eine Änderung auf `main` kommt
- [Haftungsausschluss](docs/de/haftungsausschluss.md): ohne Gewähr, keine Rechts- oder Steuerberatung, Verantwortung für jede Forderung
- [Mitwirken](CONTRIBUTING.md), [Hinweise für Coding-Agenten](AGENTS.md), [Sicherheit](SECURITY.md)

## Mitwirken und Community

### Beiträge sind willkommen

Forderungsbote lebt davon, dass Menschen mit unterschiedlichen Kunden, Verträgen und Ländern mitmachen. Du kannst

- **Maintainer werden**, für einen Teil oder das ganze Projekt,
- **Pull Requests** für Fehlerbehebungen, Vorlagen und Dokumentation stellen,
- **testen**, besonders mit anderen Kunden, Stufen und Referenzzinssätzen als unseren,
- **Dokumentation und Beispiele** verbessern,
- **Fehler melden** oder Funktionen vorschlagen.

Jeder Beitrag zählt.

### So geht es

1. Repository forken und einen Branch anlegen
2. Änderung samt Tests schreiben (Test zuerst, siehe [Mitwirken](CONTRIBUTING.md))
3. Lokal prüfen: `pre-commit run --all-files` und `pytest`
4. Pull Request mit kurzer Beschreibung und Quelle der Regel stellen, der er folgt
5. Review gemeinsam durchgehen, bis es passt

### Maintainer werden

Wer dauerhaft Verantwortung übernehmen möchte, zeigt das am einfachsten durch Pull Requests und Hilfe in Issues und Discussions und schreibt dann an **oss@encircle360.com**.

Wer die Projekte einsetzt, steht bei ERP-Germany unter [Im Einsatz bei](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support und professionelle Dienstleistungen

### Community-Support

- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com) für den direkten Austausch mit Maintainern und Nutzern
- **Issues:** [Fehler und Wünsche zu Forderungsbote](https://github.com/encircle360-oss/forderungsbote/issues)
- **Discussions:** [Fragen und Austausch](https://github.com/encircle360-oss/forderungsbote/discussions)
- **Fehler in ERPNext oder Frappe selbst** bitte beim jeweiligen Projekt melden: [frappe/erpnext](https://github.com/frappe/erpnext/issues), [frappe/frappe](https://github.com/frappe/frappe/issues)

### Professioneller Support

Für Einführung, die Einrichtung von Stufen und Texten, Betrieb und Schulung: **hello@encircle360.com**

## Haftungsausschluss

Forderungsbote wird ohne jede Gewährleistung und, soweit das Gesetz es erlaubt, ohne Haftung bereitgestellt (Abschnitte 15 und 16 der [Lizenz](LICENSE)). Forderungsbote ist Software, keine Rechts- oder Steuerberatung. Wer sie betreibt, bleibt für jede Zahlungserinnerung, jede Mahnung, alle geforderten Zinsen und Gebühren und jede damit eingezogene Lastschrift verantwortlich. Sie ist vor 1.0 und noch nicht im produktiven Einsatz. Was das im Einzelnen heißt, steht im [Haftungsausschluss](docs/de/haftungsausschluss.md).

Forderungsbote ist kein Angebot der Frappe Technologies Pvt. Ltd. ERPNext ist eine Marke der Frappe Technologies Pvt. Ltd. Forderungsbote steht mit ihr nicht in Verbindung.

## Lizenz

Forderungsbote ist freie Software unter der [GNU Affero General Public License v3.0 oder später](LICENSE) (AGPL-3.0-or-later), von der encircle360 GmbH und allen Mitwirkenden.

Einführung, Betrieb und Unterstützung: [encircle360.com](https://encircle360.com/?ref=forderungsbote)
