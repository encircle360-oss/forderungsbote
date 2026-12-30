<!-- translated from docs/en/index.md sha256 ed0330a84762799d36effd2da494390621703cef3f2cc636f454fb1b686c99f1 -->
# Dokumentation von Forderungsbote

[English](../en/index.md)

Forderungsbote ist eine Frappe-App für ERPNext 16, die die Forderung nach der Rechnung führt: wie eine Ausgangsrechnung eingezogen wird, wann ihr Kunde erinnert wird, welche Kosten das Gesetz erlaubt und ab wann und zu welchem Satz Verzugszinsen laufen. Sie ist vor 1.0, ihr erster Einsatz im Betrieb steht noch aus ([README](../../README.de.md)).

## Seiten

- [Schnittstellen](schnittstellen.md): worauf sich andere Apps verlassen dürfen: die DocTypes und Felder, die der App gehören, die Funktionen, die sie aufrufen dürfen, die Hooks, die sie erklären dürfen, und die Dokumentereignisse, an denen die App teilnimmt, mit dem Stand jedes Teils.
- [SEPA-Lastschrift](sepa-lastschrift.md): Mandate, die Gläubiger-Identifikationsnummer, die Markierung an der Zahlungsart, das Mandat einer Rechnung und die Lastschrift in ihrer E-Rechnung.
- [Referenzzinssatz und Verzugszinsen](referenzzinssatz.md): Reihen von Referenzzinssätzen für die ganze Site, der deutsche Basiszinssatz und sein Abruf bei der Deutschen Bundesbank, die Warnungen, die Zinsen, geteilt an jeder Änderung des Satzes, die Zinsmethoden, der Verzugsbeginn und die Pauschale.
- [Mahnen nach Stufen](mahnen.md): die Mahnart von ERPNext als Stufe, welche Forderungen fällig sind, die Kosten einer Mahnung mit Zinszeiträumen und Pauschale, Mahnen von Hand mit dem Bericht „Fällige Mahnungen“ und die deutschen Vorlagen.
- [Entwicklung](entwicklung.md): wie Tests und Linter laufen, wie die Übersetzungen und der deutsche Spiegel der Dokumentation Schritt halten und wie eine Änderung auf `main` kommt.
- [Haftungsausschluss](haftungsausschluss.md): ohne Gewähr, keine Rechts- oder Steuerberatung, Verantwortung für jede Forderung und der Stand des Projekts.

## Stand

Die App installiert sich auf einer Site mit ERPNext 16 und zeigt ihren Arbeitsbereich mit dem Block „Über Forderungsbote“. Sie führt SEPA-Mandate, die Gläubiger-Identifikationsnummer jedes Unternehmens und die Markierung an den Zahlungsarten, die per Lastschrift eingezogen werden, gibt jeder Ausgangsrechnung ihr Mandat und schreibt die Lastschrift in ihre E-Rechnung. Sie führt Referenzzinssätze als datierte Reihen für die ganze Site, mit dem deutschen Basiszinssatz als Vorlage, und berechnet Verzugszinsen, geteilt an jeder Änderung des Satzes. Die Mahnart von ERPNext ist die Mahnstufe: Die App sagt, welche Forderungen für welche Stufe fällig sind, erstellt die Mahnung mit Zinszeiträumen und Pauschale, nennt die Aktionen der Stufe und bringt deutsche Vorlagen mit.
