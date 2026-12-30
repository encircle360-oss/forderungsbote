<!-- translated from docs/en/dunning.md sha256 b8a146c1bf4784a2e018980b3db4be2a9bfc5bd3903c9cc26629556c418acd58 -->
# Mahnen nach Stufen

[English](../en/dunning.md)

Eine Zahlungserinnerung, eine erste und eine zweite Mahnung sind Stufen. In Forderungsbote ist die Mahnart von ERPNext die Stufe, und die Mahnung von ERPNext bleibt der Beleg jedes Schreibens. Forderungsbote entscheidet, welche Rechnungen für welche Stufe fällig sind, erstellt die Mahnung mit den richtigen Kosten und nennt, was mit ihr geschieht; die versendende App führt die Aktionen aus und hält jedes Versenden fest, und eine Automatisierung entscheidet, wann. Die Schnittstellen für andere Apps stehen auf der Seite [Schnittstellen](schnittstellen.md#mahnen-nach-stufen).

## Eine Stufe

Eine Mahnart mit einer Stufennummer ist eine Stufe von Forderungsbote; eine ohne sie bleibt, wie ERPNext sie hat, und zählt als keine Stufe. Eine Stufe hat:

- **Kundenart:** Alle, Geschäftskunde oder Verbraucher, gelesen aus dem Feld Verbraucher des Kunden. Ein neuer Kunde vom Typ Individual ist Verbraucher, bis jemand das Feld abwählt; bei der Installation werden auch vorhandene Kunden vom Typ Individual markiert, außer denen, deren Markierung eine Person geändert hat, und der Bericht „Einrichtungsprüfung“ listet Kunden vom Typ Individual, die nicht markiert sind. Eine Mahnung einer Stufe für eine andere Kundenart wird abgelehnt, auch eine von Hand erstellte. Bei derselben Nummer kommt eine Stufe für die Art vor einer für alle.
- **Wartezeit:** nach der Fälligkeit für die erste Stufe, nach der letzten Mahnung der Forderung für jede spätere; mindestens die Zahlungsfrist der Stufe davor und ein Tag, sodass eine Stufe frühestens am Tag nach der Frist der vorigen fällig ist.
- **Zahlungsfrist:** die Frist des Schreibens, ab dem Datum der Mahnung. Die Mahnung speichert sie als Zahlungsfrist, und der Text des Schreibens druckt sie mit `{{ frappe.utils.formatdate(payment_deadline) }}`.
- **Referenzzinssatz** und **Aufschlag:** Verzugszinsen zum Satz der Reihe zuzüglich des Aufschlags in Prozentpunkten ([Referenzzinssatz und Verzugszinsen](referenzzinssatz.md)). Ohne Reihe fordert die Stufe keine Zinsen. Eine Stufe für alle Kunden oder für Verbraucher braucht eine Reihe mit „Höchster Aufschlag gegenüber Verbrauchern“ und trägt nicht mehr als diesen (5 Punkte über dem deutschen Basiszinssatz); eine Mahnung rechnet für einen Verbraucher nie mehr.
- **Verzugsbeginn:** eine Regel der Site oder ihrer Vorlagen.
- **Pauschale:** Die Mahngebühr gilt als Schadensersatz. Sie wird nur für eine Forderung im Verzug und nie von einem Verbraucher gefordert, und eine spätere Mahnung wiederholt sie nur, soweit sie offen ist: einmal je Rechnung (die Vorgabe) oder einmal je Rate.
- **Aktionen:** was mit einer Mahnung der Stufe geschieht, der Reihe nach: per E-Mail senden, per Post senden oder an Inkasso übergeben, über einen Kanal, den eine App erklärt, und nach einer Versandregel, die die Versand-App anbietet (ihr gehören Empfänger, Vorlage, Anhang und Absender), mit einem Druckformat der Mahnung, automatisch oder nach Bestätigung. Die deutschen Stufen nennen keine Regel; ihr Ladedialog bietet eine je Stufe an, wo eine Versand-App installiert ist, und der Bericht „Einrichtungsprüfung“ nennt eine Versandaktion ohne Regel. Ein Inkassounternehmen ist ein Kanal der Versand-App.

Die Texte der Schreiben bleiben im Dunning Letter Text der Mahnart von ERPNext. ERPNext bucht Zinsen und Gebühr auf das eine Ertragskonto der Mahnart; eine Stufe, die Kosten fordert, ohne eines, ist ein Befund des Berichts „Einrichtungsprüfung“.

## Welche Forderungen fällig sind

Eine Forderung ist eine Zeile des Zahlungsplans einer gebuchten Ausgangsrechnung, wie ERPNext Stufen je Zeile zählt; eine Eröffnungsrechnung ohne Zahlungsplan ist eine Forderung. Die erreichte Stufe einer Forderung ist die höchste Stufe der gebuchten Mahnungen mit Stufe, die sie nennen; eine stornierte Mahnung zählt nicht. Ihre nächste Stufe ist fällig, wenn die Wartezeit vorbei ist; keine Stufe wird übersprungen. Zeilen einer Rechnung, die nach derselben Mahnung für dieselbe Stufe fällig sind, kommen in eine Mahnung. Es zählen nur Rechnungen, die keine Gutschrift sind, mit mindestens dem Mindestbetrag offen auf den Zeilen (Vorgabe 1,00, damit Centreste nicht gemahnt werden) und nach ihrer Fälligkeit. Ein Fall wird zurückgehalten, wenn seine letzte Mahnung von Hand auf Resolved gesetzt wurde, während die Zeilen noch offen sind, oder wenn ein Write Off Entry die Rechnung nennt. Ob eine Zeile per SEPA-Lastschrift eingezogen wird und ob der Kunde deaktiviert ist, wird gezeigt, nicht entschieden.

## Die Kosten einer Mahnung

Wird eine Mahnung geprüft, deren Mahnart eine Stufe ist, nachdem ERPNext seine eigenen Werte berechnet hat:

- Jede Zeile trägt Zinsen ab dem Verzugsbeginn der Stufe, nie vor dem Tag nach `interest_from` von ERPNext (die Fälligkeit oder das Datum einer früheren Mahnung, deren Kosten bezahlt sind), bis zum Datum der Mahnung, beide mitgezählt.
- Die Zinsen werden auf den Saldo jedes Zeitraums berechnet: Eine Zahlung auf die Rechnung senkt die Zeilen ab ihrem Tag, die älteste Zeile zuerst, wie ERPNext Zahlungen anrechnet; eine Gutschrift senkt sie von Anfang an, als wäre der gutgeschriebene Teil nie geschuldet gewesen; eine Buchung, die die Rechnung erhöht und gegen sie gebucht ist, erhöht die letzte Zeile ab ihrem Tag (eine Belastungsanzeige führt ERPNext als eigene Forderung, die die Rechnung lässt, wie sie ist). Wo die Zahlungen nicht erklären, was eine Zeile heute schuldet, gilt der niedrigere der beiden Beträge für den ganzen Zeitraum, und „Hinweise zu den Kosten“ sagt es. Wo dieser Verlauf nicht lesbar ist, bei einer Rechnung in einer anderen Währung als ihr Forderungskonto, gilt der heutige offene Betrag der Zeile.
- Die Zinsen werden an jeder Änderung des Referenzzinssatzes geteilt und Zeile für Zeile in den Zinszeiträumen gespeichert. Die Zeiträume werden so gerundet, dass sie die Zinsen der Zeile ergeben. Kennt die Reihe den Satz nicht für jeden Tag, bleibt die Mahnung ein Entwurf mit dem Grund im Formular und kann nicht gebucht werden.
- Die Pauschale folgt der Stufe. Der eigene Satz der Mahnung zeigt den Satz des letzten Zeitraums; die Mahnart wird nicht geändert.
- Eine spätere Mahnung fordert nie weniger als das, was von den Kosten einer früheren Mahnung derselben Zeilen offen ist; der Unterschied wird als eigener Zeitraum fortgeführt. Das gilt nur, wo diese Kosten auf derselben Grundlage noch geschuldet sind: die Kundenart ist gleich, und die Stufe nutzt den Referenzzinssatz, den Aufschlag und die Pauschalenbasis, mit denen die frühere Mahnung berechnet wurde (wie auf ihr festgehalten, nicht wie ihre Mahnart heute lautet), die frühere Mahnung ist weder erledigt noch mit Verzicht, die Rechnung wurde seitdem nicht gutgeschrieben, und die verwendeten Sätze wurden seitdem nicht berichtigt; gegenüber einem Verbraucher wird nichts fortgeführt. Sonst wird die Mahnung für sich berechnet, und „Hinweise zu den Kosten“ nennt die frühere Mahnung, deren Kosten nicht übernommen werden.
- Sobald eine spätere Mahnung beglichen ist (ihre Zeilen bezahlt und ihre Kosten bezahlt oder verzichtet), gleich auf welchem Weg die Zahlung kommt, wird eine frühere Mahnung, deren Zeilen sie alle abdeckt, erledigt und nennt sie als Nachfolgerin, wenn die spätere ein Verzicht ist, wenn sie festhielt, dass die früheren Kosten nicht mehr geschuldet sind (der Kunde ist Verbraucher oder hat die Art gewechselt, die Rechnung wurde seitdem gutgeschrieben oder ein Satz berichtigt), oder wenn sie mindestens das forderte, was von der früheren offen war. Sonst, etwa wenn die spätere Stufe einfach weniger fordert (andere Reihe, anderer Aufschlag oder andere Pauschalenbasis, eine Erinnerung ohne Kosten, eine letzte Stufe ohne Kosten) oder nur einen Teil der Zeilen der früheren abdeckt, bleibt die frühere Mahnung mit ihren offenen Kosten offen, bis eine Person sie erledigt oder storniert; das Stornieren oder Aufheben des Abgleichs der Zahlung öffnet erledigte wieder, und eine von Hand erledigte Mahnung bleibt, wie sie ist.
- **Ohne Kosten** verzichtet dauerhaft, mit einem Pflichtgrund, auf die bis einschließlich zum Datum der Mahnung angefallenen Zinsen und Gebühren: Eine spätere Stufe fordert für diese Zeilen keine Pauschale und Zinsen erst ab dem Folgetag. Es erhöht sie nie.
- Eine Mahnung, die vor einer früheren Mahnung ihrer Zeilen datiert ist, wird abgelehnt, wie ERPNext eine vor der Fälligkeit einer Zeile ablehnt. Ein vergangenes Datum ist nur erlaubt, solange nach ihm nichts auf die Rechnung gebucht wurde, damit die Mahnung fordert, was an ihrem Datum offen war; sonst wird sie abgelehnt.

Diese App nimmt an, dass der Verzug durch eine Mahnung am Tag nach dem Ablauf der Zahlungsfrist beginnt, die diese Mahnung gewährt, und dass das Datum eines Dokuments für seinen Zugang steht.

## Mahnen von Hand

Der Bericht **Fällige Mahnungen** nennt die Fälle eines Unternehmens, die an einem Tag fällig sind, mit der erreichten Stufe, der fälligen Stufe, seit wann sie fällig ist, den Zinsen, der Pauschale und der Summe, die die Mahnung fordern würde, ihrer Frist und den Hinweisen zu ihren Kosten (etwa einer früheren Mahnung, deren Kosten nicht übernommen werden), dazu die zurückgehaltenen Fälle mit ihrem Grund; er zeigt nur Rechnungen, die der Benutzer lesen darf. Ausgewählte fällige Zeilen werden mit **Mahnungen erstellen und buchen** zu gebuchten Mahnungen, datiert wie der Bericht zeigt (ein Datum in der Zukunft wird abgelehnt); ein Fall, der sich seither geändert hat oder abgelehnt wird, wird genannt und lässt die anderen unberührt. Ein zweites Erstellen für denselben Fall gibt die zuerst erstellte Mahnung zurück; ein Entwurf davon wird erneut geprüft und gebucht, und ein Entwurf desselben Falls mit anderem Datum wird genannt und abgelehnt.

## Deutsche Vorlagen

**Deutsche Mahnstufen laden** in der Liste der Mahnarten erstellt die Stufen der deutschen Vorlage für ein Unternehmen, als Vorgaben zum Prüfen und Ändern, nicht als Codepfade. Es braucht das Ertragskonto, auf das die Kosten gebucht werden.

| Stufe | Titel | Kunden | Fällig | Frist | Gebühr | Zinsen | Aktion |
|---|---|---|---|---|---|---|---|
| 1 | Zahlungserinnerung | alle | 5 Tage nach Fälligkeit | 14 Tage | keine | keine | E-Mail, automatisch |
| 2 | 1. Mahnung | Geschäftskunden | am Tag nach der Frist der Erinnerung (15 Tage danach) | 14 Tage | 40 €, einmal je Rechnung | Basiszinssatz + 9 Punkte | E-Mail, nach Bestätigung |
| 2 | 1. Mahnung (Verbraucher) | Verbraucher | ebenso | 14 Tage | keine | Basiszinssatz + 5 Punkte | E-Mail, nach Bestätigung |
| 3 | 2. Mahnung | Geschäftskunden | am Tag nach der Frist der ersten Mahnung | 14 Tage | die Pauschale einmal insgesamt | Basiszinssatz + 9 Punkte | E-Mail, nach Bestätigung |
| 3 | 2. Mahnung (Verbraucher) | Verbraucher | ebenso | 14 Tage | keine | Basiszinssatz + 5 Punkte | E-Mail, nach Bestätigung |

Jede zählt den Verzugsbeginn nach der deutschen Regel der 30 Tage und hat Texte auf Deutsch und Englisch, die die Frist als Datum drucken. Ein Titel, den das Unternehmen schon hat, bleibt, wie er ist. Wo die Druck-App der Familie Zahlungsfristen und Texte für die Stufen des Unternehmens führte, werden sie übernommen.
