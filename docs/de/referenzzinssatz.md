<!-- translated from docs/en/reference-rates.md sha256 c027c49abc070b9f266dc3b626cfce0e16a9ee1a66963590f08a0d98fa4a47c9 -->
# Referenzzinssatz und Verzugszinsen

[English](../en/reference-rates.md)

Verzugszinsen sind ein Referenzzinssatz zuzüglich eines Aufschlags, für jeden Tag des Verzugs. Forderungsbote führt jeden Referenzzinssatz einmal für die ganze Site als datierte Reihe, ruft neue Werte bei einem Anbieter ab, wenn das eingeschaltet ist, warnt, wenn ein Wert fehlt, und berechnet Zinsen, geteilt an jeder Änderung des Satzes. Die Schnittstellen für andere Apps stehen auf der Seite [Schnittstellen](schnittstellen.md#referenzzinssatz-und-verzugszinsen).

## Eine Reihe

Ein Referenzzinssatz ist eine benannte Reihe: Titel, Land, Herausgeber, Anbieter, Reihenschlüssel, Zinsmethode, ob ihre Werte automatisch abgerufen werden, wann das zuletzt gelang, und ihre Werte. Jeder Wert gilt von seinem Datum bis zum nächsten; ein Datum kommt nur einmal vor, und die Werte stehen in der Reihenfolge ihrer Daten.

Eine Reihe kennt ihren Satz nur bis zu einem letzten Tag, und Zinsen für einen späteren Tag werden nicht berechnet:

- mit einem Anbieter so weit, wie der Anbieter sagt (beim deutschen Basiszinssatz: bis zum Ende des Halbjahrs des neuesten Werts);
- ohne Anbieter bis zu dem Tag, der als „Gültig bis“ eingetragen ist, sonst bis zum Ende des Halbjahrs des neuesten Werts. Nichts rechnet unbegrenzt mit dem letzten Wert.

## Vorlagen

Eine Vorlage sind Daten, die eine Site lädt: Reihen mit den Werten, die sie mitbringen, Regeln für den Verzugsbeginn und Mahnstufen. Vorlagen registrieren sich über den Hook `forderungsbote_presets`; Forderungsbote bringt die deutsche mit, und jede Installation und Migration ergänzt einen mitgebrachten Wert, der einer Reihe fehlt, ohne einen Wert zu ändern, den sie hat.

## Der deutsche Basiszinssatz

Die deutsche Vorlage bringt die Reihe „Basiszinssatz § 247 BGB“ mit jedem Wert seit dem 1. Januar 2002, damit auch alte Rechnungen rechnen: Die Werte bis zum 1. Juli 2026 sind die der Zeitreihe BBIN1.M.DE.BBK.BBKBAS2.EUR.ME des Statistik-Webdienstes der Deutschen Bundesbank, gelesen am 29. Dezember 2026, und der Wert von 2,02 % ab dem 1. Januar 2027 ist der, den die Bundesbank auf ihrer Seite zum Basiszinssatz angekündigt hat. Ihr Anbieter ist die Deutsche Bundesbank, gelesen nur aus dieser Zeitreihe. Weil § 247 Abs. 1 Satz 2 BGB den Satz am 1. Januar und 1. Juli ändert, ist die Reihe bis zum Ende des Halbjahrs ihres neuesten Werts bekannt.

Wird Forderungsbote auf einer Site installiert, die Basiszinssätze von Hand in den Einstellungen der Druck-App führte, ergänzt sie diese Werte für einen 1. Januar oder 1. Juli innerhalb des plausiblen Bereichs der Bundesbank, wo der Reihe das Datum fehlt; ein Datum, für das die Unternehmen verschiedene Sätze angaben, bleibt aus.

## Abruf

Der automatische Abruf ist nach der Installation ausgeschaltet, damit die Site ohne Zustimmung keine Anfrage sendet, und die Reihe warnt, solange er aus ist. Eingeschaltet ruft ein täglicher Auftrag die Werte jeder Reihe bei ihrem Anbieter ab, eine Anfrage je Anbieter und Reihenschlüssel. „Jetzt abrufen“ tut dasselbe sofort für eine Reihe, auch während der automatische Abruf aus ist, und sagt, was geschah; wer es drückt, stimmt dieser einen Anfrage zu. Ein Anbieter entscheidet, welche abgerufenen Werte eine Reihe übernimmt; bei der Bundesbank nur die Halbjahre nach dem neuesten gespeicherten Wert, eines nach dem anderen, bis zum Halbjahr nach heute, und nur, wo die Antwort mit jedem Wert der Reihe übereinstimmt. Eine Reihe wird nie überschrieben: Eine Antwort, die ihr widerspricht, nicht sicher lesbar oder nicht abrufbar ist, ändert nichts und kommt ins Fehlerprotokoll.

## Warnungen

Das Formular einer Reihe warnt, wenn kein Wert heute abdeckt, wenn die Reihe ihren Satz nur bis zu einem Tag vor heute kennt, wenn der Anbieter einen neueren Wert erwartet, als die Reihe hat, wenn der automatische Abruf ausgeschaltet ist und wenn er seit einer Woche nicht gelungen ist, gezählt ab dem letzten Erfolg oder ab dem Einschalten.

## Zinsen

Zinsen auf einen Betrag vom ersten Tag des Verzugs bis zum letzten geforderten Tag, beide mitgezählt, sind der Referenzzinssatz jedes Tages zuzüglich des Aufschlags in Prozentpunkten, geteilt in einen Zeitraum je Satz. Die Zinsmethode ist ein Feld der Reihe:

| Methode | Tage eines Zeitraums | Tage eines Jahres |
|---|---|---|
| Actual/365 (Vorgabe) | Kalendertage | 365 |
| Actual/Actual | Kalendertage | 365 oder 366, geteilt an jedem Jahresende |
| 30E/365 | jeder Monat 30 Tage, der 31. als der 30. | 365 |
| 30E/360 | jeder Monat 30 Tage, der 31. als der 30. | 360 |
| Actual/360 | Kalendertage | 360 |

Diese App nimmt für den deutschen Basiszinssatz Actual/365 an. Jeder Zeitraum nennt seinen ersten und letzten Tag, seine Tage, den Referenzzinssatz, den Aufschlag, ihre Summe und seine Zinsen, ungerundet.

## Verzugsbeginn und Pauschale

Der Verzugsbeginn ist eine Wahl der Mahnstufe unter den Regeln, die die Site kennt: die eingebauten „Fälligkeit“ (der Tag nach der Fälligkeit) und „Tag nach der ersten Mahnung“ und die Regeln, die die Vorlagen registrieren, für Deutschland „Erste Mahnung oder 30 Tage nach Fälligkeit und Zugang“ (§ 286 Abs. 3 BGB, mit § 187, § 188 und § 193 BGB; gegenüber einem Verbraucher nur, wo die Rechnung darauf hinwies).

Diese App nimmt für eine Mahnung die vorsichtige Lesart an: Der Verzug durch eine Mahnung beginnt am Tag nach dem Ablauf der Zahlungsfrist, die diese Mahnung gewährt, also am Datum der Mahnung zuzüglich der Zahlungsfrist ihrer Stufe und eines Tages. Sie nimmt außerdem an, dass das Datum eines Dokuments für seinen Zugang steht, den die App nicht kennt.

Die Pauschale einer Stufe gilt als Schadensersatz: Sie wird nur für eine Forderung im Verzug und nie von einem Verbraucher gefordert, einmal je Rechnung (oder einmal je Rate, wo die Stufe das sagt) über ihre Mahnungen. Der Aufschlag ist ein Wert der Stufe; die deutschen Vorlagen setzen 9 Punkte gegenüber Unternehmen und 5 gegenüber Verbrauchern.
