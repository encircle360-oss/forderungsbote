<!-- translated from docs/en/index.md sha256 e974eb62facc5d671df6e254bd2fbcbac5288d0e7bb520c36e8555512fed50ca -->
# Dokumentation von Forderungsbote

[English](../en/index.md)

Forderungsbote ist eine Frappe-App für ERPNext 16, die die Forderung nach der Rechnung führt: wie eine Ausgangsrechnung eingezogen wird, wann ihr Kunde erinnert wird, welche Kosten das Gesetz erlaubt und ab wann und zu welchem Satz Verzugszinsen laufen. Sie ist vor 1.0, ihr erster Einsatz im Betrieb steht noch aus ([README](../../README.de.md)).

## Seiten

- [Schnittstellen](schnittstellen.md): worauf sich andere Apps verlassen dürfen: die DocTypes und Felder, die der App gehören, die Funktionen, die sie aufrufen dürfen, die Hooks, die sie erklären dürfen, und die Dokumentereignisse, an denen die App teilnimmt, mit dem Stand jedes Teils.
- [Entwicklung](entwicklung.md): wie Tests und Linter laufen, wie die Übersetzungen und der deutsche Spiegel der Dokumentation Schritt halten und wie eine Änderung auf `main` kommt.
- [SEPA-Lastschrift](sepa-lastschrift.md): Mandate, die Gläubiger-Identifikationsnummer, die Markierung an der Zahlungsart, das Mandat einer Rechnung und die Lastschrift in ihrer E-Rechnung.
- [Haftungsausschluss](haftungsausschluss.md): ohne Gewähr, keine Rechts- oder Steuerberatung, Verantwortung für jede Forderung und der Stand des Projekts.

## Stand

Die App installiert sich auf einer Site mit ERPNext 16 und zeigt ihren Arbeitsbereich mit dem Block „Über Forderungsbote“. Sie führt SEPA-Mandate, die Gläubiger-Identifikationsnummer jedes Unternehmens und die Markierung an den Zahlungsarten, die per Lastschrift eingezogen werden, gibt jeder Ausgangsrechnung ihr Mandat und schreibt die Lastschrift in ihre E-Rechnung.
