<!-- translated from docs/en/sepa.md sha256 28dd61ca4598fe14c25d1081a293a3fd722819c49b7140b2a197c043288bc0fa -->
# SEPA-Lastschrift

[English](../en/sepa.md)

Ein Unternehmen zieht eine Rechnung per SEPA-Lastschrift ein, wenn der Kunde ihm ein Mandat erteilt hat. Forderungsbote führt die Mandate, die Gläubiger-Identifikationsnummer des Unternehmens und die eine Markierung, welche Zahlungsarten per Lastschrift eingezogen werden, gibt jeder Ausgangsrechnung ihr Mandat und schreibt die Lastschrift in ihre E-Rechnung. Die Schnittstellen für andere Apps stehen auf der Seite [Schnittstellen](schnittstellen.md#sepa-lastschrift).

## Einrichten

1. **Gläubiger-Identifikationsnummer:** im Unternehmen, Feld Gläubiger-Identifikationsnummer, etwa das Beispiel DE98ZZZ09999999999 der Deutschen Bundesbank. Sie wird ohne Leerzeichen in Großbuchstaben gespeichert; eine Nummer mit falschen Prüfziffern (EPC262, ISO 7064 MOD 97-10) wird abgelehnt, und eine deutsche hat 18 Zeichen.
2. **Zahlungsart:** Markieren Sie die Zahlungsart für die Lastschrift mit Einzug per SEPA-Lastschrift. Jede App der Familie liest diese Markierung; eine zweite Einstellung gibt es nicht.
3. **Mandate:** ein SEPA-Mandat je Mandat, das der Kunde unterschrieben hat: Unternehmen, Kunde, Mandatsreferenz, Verfahren (Basis- oder Firmenlastschrift), Art des Mandats (wiederkehrend oder einmalig), Datum der Unterschrift und das Bankkonto des Kunden, das Pflicht ist und eine IBAN haben muss.

## Mandate

- Die Mandatsreferenz hat höchstens 35 Zeichen des SEPA-Zeichensatzes (Buchstaben, Ziffern, Leerzeichen und / - ? : ( ) . , ' +), beginnt und endet nicht mit / und enthält kein // (EPC016, Attribut AT-01). Sie ist je Unternehmen eindeutig ohne Rücksicht auf Groß- und Kleinschreibung, wie Banken sie vergleichen.
- Das Bankkonto muss ein Konto des Kunden sein; seine IBAN steht am Mandat und kommt in die E-Rechnung.
- Ein Kunde kann einem Unternehmen mehrere Mandate erteilen, etwa eines je Vertrag oder ein Basis- und ein Firmenmandat nebeneinander. Von den aktiven Mandaten eines Kunden für ein Unternehmen ist höchstens eines Standard.
- Ein deaktiviertes Mandat bekommt keine Rechnung mehr; eine vorher gebuchte Rechnung behält es.
- Verfahren und Art haben die Codes einer Einzugsdatei: CORE oder B2B, und RCUR für ein wiederkehrendes Mandat (der erste Einzug braucht seit dem Regelwerk vom November 2016 kein FRST) oder OOFF für ein einmaliges.

## Das Mandat einer Rechnung

Wird eine Ausgangsrechnung als Entwurf gespeichert oder gebucht und nutzt eine Zeile ihres Zahlungsplans mit Betrag eine Zahlungsart, die per SEPA-Lastschrift eingezogen wird, bekommt eine Rechnung ohne Mandat das einzige aktive Mandat ihres Kunden für ihr Unternehmen oder den Standard unter mehreren; bei mehreren ohne Standard bekommt sie keins, und das Feld SEPA-Mandat bietet nur die aktiven Mandate des Kunden für das Unternehmen an. Ein Mandat, das die Rechnung nennt, muss aktiv sein und zu ihrem Unternehmen und Kunden gehören. Stornieren und die nach dem Buchen erlaubten Felder lassen das Mandat unberührt, und eine Kopie der Rechnung behält es.

## Die Lastschrift in der E-Rechnung

Ist eu_einvoice installiert, löst es das Ereignis after_einvoice_generation mit dem gebauten Dokument aus. Wird jede Zeile des Zahlungsplans mit Betrag per SEPA-Lastschrift eingezogen, hat das Unternehmen eine gültige Gläubiger-Identifikationsnummer und nennt die Rechnung ein Mandat, schreibt Forderungsbote den Zahlungsmittelcode 59 (UNTDID 4461), die Gläubiger-Identifikationsnummer (BT-90), die Mandatsreferenz in jede Zahlungsbedingung (BT-89) und die IBAN des Kontos des Mandats (BT-91) und entfernt das Überweisungskonto des Unternehmens (BG-17), wie XRechnung es verlangt (BR-DE-25-a/b, BR-DE-30, BR-DE-31). Ein Zahlungsplan, der Lastschrift und Überweisung mischt, behält, was eu_einvoice schrieb, weil das XML ein Zahlungsmittel für die ganze Rechnung nennt.

## Bei der Installation übernommen

Wird Forderungsbote auf einer Site installiert, die diese Einstellungen in den Business Document Settings der Druck-App hatte, übernimmt sie sie: Die Gläubiger-Identifikationsnummer jedes Unternehmens kommt in das Unternehmen, wo es keine hat, und die dort für die Lastschrift genannte Zahlungsart bekommt die Markierung Einzug per SEPA-Lastschrift. Die SEPA-Mandate und das Feld SEPA-Mandat der Rechnungen behalten ihre Namen und Werte.

## Die App entfernen

Mandate sind Unterlagen, die ein Unternehmen aufbewahren muss. Das Entfernen von Forderungsbote löscht die Tabellen ihres Moduls; es wird deshalb abgelehnt, solange SEPA-Mandate bestehen, deren DocType keine andere installierte App mehr mitbringt, oder Mahnungen mit Zinszeiträumen, und die Meldung nennt ihre Zahl. Um die App trotzdem zu entfernen, exportieren Sie diese Unterlagen und setzen `forderungsbote_remove_records` in der Site-Konfiguration auf 1. Solange eine andere App SEPA Mandate noch mitbringt, gehen DocType und Feld an diese App zurück, und die Mandate bleiben. Die Schritte des Entfernens schreiben nichts fest und ändern keine Tabelle, sodass ein Probelauf nichts löscht.

## Mit der Druck-App geteilt

Dieser Abschnitt und der Code dahinter bleiben, bis eine Version der Druck-App ohne eigene SEPA-Teile erschienen ist.

Solange die Druck-App der Familie den DocType SEPA Mandate und das Feld SEPA-Mandat der Rechnung noch mitbringt, hält Forderungsbote sie im eigenen Modul, tritt mit ihren beiden Ereignissen zurück, wo die Druck-App ihre eigenen gleichen Namens noch registriert und noch Einstellungen zur Lastschrift hat, und der Bericht „Einrichtungsprüfung“ sagt es; wo die Druck-App keine solchen Einstellungen mehr hat, laufen die Ereignisse von Forderungsbote, und der Bericht zeigt die übrig gebliebenen Ereignisse der Druck-App als Fehler. Die Reihenfolge, in der die Druck-App sie abgibt, steht auf der Seite [Schnittstellen](schnittstellen.md#mit-der-druck-app-geteilt).
