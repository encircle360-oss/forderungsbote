<!-- translated from README.md sha256 2f871a5b98e4c02dc4c009f85bac715a80066e8dc36a6af29c61ed66428e2936 -->
<div align="center">

<img src="forderungsbote/public/images/forderungsbote-logo.svg" alt="Das Zeichen von Forderungsbote: eine Rechnung mit einer Uhr daneben" width="80">

# Forderungsbote

**Die Forderung nach der Rechnung in ERPNext 16: SEPA-Lastschriftmandate, Zahlungserinnerungen und Mahnungen nach Stufen und Verzugszinsen aus einem datierten Referenzzinssatz.**

Bestandteil von [ERP-Germany](https://github.com/encircle360-oss/erp-germany), dem freien ERP für deutsche Unternehmen auf Basis von ERPNext.

[![App](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/app.yml)
[![Linter](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/linters.yml)
[![Sicherheit](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/forderungsbote/actions/workflows/security.yml)
[![Lizenz](https://img.shields.io/github/license/encircle360-oss/forderungsbote?label=Lizenz)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Chat%20beitreten-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Was es heute gibt](#was-es-heute-gibt) · [Installation](#installation) · [Dokumentation](#dokumentation) · [Mitwirken](#mitwirken) · [English](README.md)

</div>

> **Stand: vor 1.0, der erste Einsatz im Betrieb steht noch aus.** Probieren Sie die App zuerst auf einer Kopie Ihrer Site aus. [Mehr zum Stand](#stand)

Forderungsbote führt, was mit einer Ausgangsrechnung geschieht, wenn sie gestellt und noch nicht bezahlt ist: wie sie eingezogen wird, wann der Kunde erinnert wird, welche Kosten das Gesetz erlaubt und ab wann und zu welchem Satz Verzugszinsen laufen. Die App baut auf den Dokumenten von ERPNext auf (Ausgangsrechnung, Zahlungsplan, Mahnung, Mahnart) und ergänzt, was ihnen fehlt. Sie arbeitet ohne jede andere App ihrer Familie; Apps, die drucken, versenden oder automatisieren, lesen, was ihr gehört, über die Schnittstellen, die sie dokumentiert.

„Bote“ folgt der Namensgebung der Schwesterprojekte; eine „Forderung“ ist der Anspruch auf die Zahlung.

## Was es heute gibt

- Eine Frappe-App für Frappe 16 und ERPNext 16 mit ihrem Modul, einem Arbeitsbereich, einem Eintrag in der Seitenleiste und auf der Leiste des Desks und dem Block „Über Forderungsbote“, der mit der installierten Version und dem Copyright endet.

## Installation

Auf einer Bench mit Frappe 16 und ERPNext 16:

```sh
bench get-app https://github.com/encircle360-oss/forderungsbote
bench --site <site> install-app forderungsbote
```

## Dokumentation

Die [Dokumentation](docs/de/index.md) beschreibt, was die App tut und wie sie entwickelt wird.

## Stand

Forderungsbote ist vor 1.0. Ihre Teile werden in der CI auf einer echten ERPNext-16-Site geprüft, sie lief aber noch nicht im Betrieb. Prüfen Sie jede Forderung, die sie berechnet, bevor Sie sich darauf verlassen.

## Mitwirken

Issues und Pull Requests sind willkommen, siehe [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitsprobleme werden wie in [SECURITY.md](SECURITY.md) beschrieben gemeldet.

## Haftungsausschluss

Forderungsbote wird ohne Gewähr bereitgestellt. Die App gibt keine Rechtsberatung. Wer sie betreibt, bleibt für jede Forderung, Mahnung und Lastschrift verantwortlich, die sie stellt, und dafür, zu prüfen, ob ihre Vorlagen zu den eigenen Verträgen und Kunden passen.

## Lizenz

[AGPL-3.0-or-later](LICENSE), © encircle360 GmbH und alle Mitwirkenden.
