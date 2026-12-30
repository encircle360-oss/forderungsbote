<!-- translated from docs/en/interfaces.md sha256 bc7ba2db376fd3f45cc01cdc9170b2683ff49898033020f0b08978256861e219 -->
<!-- translated from docs/en/interfaces.md sha256 51a416749126a347f0f650a508dce153606d29d5b8cc085f7d17c0e65ed2250b -->
# Schnittstellen

[English](../en/interfaces.md)

Diese Seite nennt alles, worauf sich andere Apps verlassen dürfen: die DocTypes und Felder, die Forderungsbote gehören, die Funktionen, die sie aufrufen dürfen, die Hooks, die sie erklären dürfen, und die Dokumentereignisse, an denen Forderungsbote teilnimmt. Was hier nicht steht, ist intern und kann sich ohne Ankündigung ändern. Jeder Pull Request, der einen Eintrag ändert, ändert diese Seite mit.

Forderungsbote importiert keine andere App ihrer Familie und nicht eu_einvoice. Eine andere App erreicht Forderungsbote auf demselben Weg: Sie prüft `"forderungsbote" in frappe.get_installed_apps()`, sucht eine Funktion erst beim Aufruf mit `frappe.get_attr("forderungsbote.api.<name>")`, liest die DocTypes unten über ihre Namen und erklärt die Hooks unten in ihrer eigenen `hooks.py`. Ist Forderungsbote nicht installiert, gibt es davon nichts zu lesen, und die andere App arbeitet ohne sie weiter.

## Stand der Teile

| Teil | Stand |
|---|---|
| [SEPA-Lastschrift](#sepa-lastschrift) | gebaut |
| [Referenzzinssatz und Verzugszinsen](#referenzzinssatz-und-verzugszinsen) | gebaut |
| [Mahnen nach Stufen](#mahnen-nach-stufen) | noch nicht gemergt: entsteht im Pull Request „Mahnen nach Stufen“ |

Ein Teil mit „noch nicht gemergt“ ist der vereinbarte Vertrag; seine Namen ändern sich nicht ohne eine Änderung dieser Seite.

## Vereinbarungen

- Geld geht als `decimal.Decimal` über die Schnittstelle, Sätze als `Decimal` in Prozent pro Jahr (`1.27` sind 1,27 %), Daten als `datetime.date`.
- Eine Funktion unter `forderungsbote.api` läuft mit den Rechten der Sitzung des Aufrufers und prüft die Rechte, die ihr Eintrag nennt; ohne sie wirft sie `frappe.PermissionError`.
- Eine Funktion, die nicht antworten kann, gibt `None` oder eine leere Liste zurück, wie ihr Eintrag sagt; sie wirft für einen fehlenden Datensatz keinen Fehler.

## SEPA-Lastschrift

### Daten

- **DocType `SEPA Mandate`** (Modul Forderungsbote, benannt `MDT-#####`): `company` (Link Company), `customer` (Link Customer), `mandate_reference` (Data, höchstens 35 Zeichen, je Unternehmen eindeutig ohne Rücksicht auf Groß- und Kleinschreibung), `scheme` (Select: `SEPA Core Direct Debit` oder `SEPA B2B Direct Debit`), `sequence_type` (Select: `Recurring` oder `One-Off`), `date_of_signature` (Date), `bank_account` (Link auf ein Bankkonto des Kunden mit IBAN, Pflicht, damit die E-Rechnung immer das belastete Konto enthält), `iban` (aus dem Bankkonto übernommen, nur lesbar), `is_default` (Check, höchstens ein aktiver Standard je Unternehmen und Kunde), `disabled` (Check).
- **Custom Field `Sales Invoice.sepa_mandate`** (Link SEPA Mandate): das Mandat, unter dem die Rechnung eingezogen wird.
- **Custom Field `Company.sepa_creditor_identifier`** (Data): die Gläubiger-Identifikationsnummer des Unternehmens, ohne Leerzeichen in Großbuchstaben gespeichert, ihre Prüfziffern geprüft (EPC262).
- **Custom Field `Mode of Payment.sepa_direct_debit`** (Check): die Zahlungsart wird per SEPA-Lastschrift eingezogen. Das ist die eine Angabe, die jede App liest; keine App führt dafür eine eigene Einstellung.

### Funktionen

| Funktion | Ergebnis |
|---|---|
| `forderungsbote.api.is_sepa_direct_debit(mode_of_payment: str \| None) -> bool` | Ob die Zahlungsart per SEPA-Lastschrift eingezogen wird. `False` für `None` oder einen unbekannten Namen. Braucht kein Recht: Sie antwortet ja oder nein zu einer Angabe und gibt keinen Datensatz preis, sodass Apps sie beim Versenden oder Drucken als Benutzer ohne Rechte auf die Zahlungsart aufrufen. |
| `forderungsbote.api.sepa_direct_debit_modes() -> list[str]` | Die Namen aller Zahlungsarten, die per SEPA-Lastschrift eingezogen werden, sortiert. Braucht kein Recht: nur Namen. |
| `forderungsbote.api.creditor_identifier(company: str) -> str \| None` | Die Gläubiger-Identifikationsnummer des Unternehmens oder `None`, wo es keine hat. Braucht Leserecht auf das Unternehmen. |
| `forderungsbote.api.sepa_mandate(name: str \| None) -> dict \| None` | Das Mandat, wie es jetzt lautet, auch wenn es deaktiviert ist: `name`, `company`, `customer`, `mandate_reference`, `scheme`, `scheme_code` (`CORE` oder `B2B`, der Code einer Einzugsdatei), `sequence_type`, `sequence_code` (`RCUR` oder `OOFF`), `date_of_signature`, `bank_account`, `iban` (des Bankkontos jetzt, ohne Leerzeichen), `is_default`, `disabled`. `None` für `None` oder einen unbekannten Namen. Braucht Leserecht auf das Mandat. |

### Dokumentereignisse

- `Sales Invoice` `validate`: Wird ein Entwurf gespeichert oder gebucht und nutzt eine Zeile seines Zahlungsplans mit Betrag eine Zahlungsart, die per SEPA-Lastschrift eingezogen wird, erhält eine Rechnung ohne Mandat das einzige aktive Mandat ihres Unternehmens und Kunden oder den Standard unter mehreren; ein Mandat, das die Rechnung nennt, muss aktiv sein und zu ihrem Unternehmen und Kunden gehören, sonst wird das Speichern abgelehnt. Stornieren und die nach dem Buchen erlaubten Felder lassen das Mandat unberührt.
- `Sales Invoice` `after_einvoice_generation` (von eu_einvoice mit dem gebauten Dokument ausgelöst): Wird jede Zeile des Zahlungsplans mit Betrag per SEPA-Lastschrift eingezogen, hat das Unternehmen eine gültige Gläubiger-Identifikationsnummer und nennt die Rechnung ein Mandat, erhält die E-Rechnung den Zahlungsmittelcode 59 (UNTDID 4461), die Gläubiger-Identifikationsnummer (BT-90), die Mandatsreferenz in jeder Zahlungsbedingung (BT-89) und die belastete IBAN des Mandats (BT-91) und verliert das Überweisungskonto des Unternehmens (BG-17); sie enthält genau ein Zahlungsmittel. Jede andere E-Rechnung bleibt, wie eu_einvoice sie schrieb. Ohne eu_einvoice löst niemand das Ereignis aus.
- Beide Ereignisse tun nichts, solange eine andere installierte App eine Methode gleichen Namens für dasselbe Ereignis registriert und noch eigene Einstellungen zur Lastschrift hat (siehe unten); ohne solche Einstellungen findet die Methode jener App nichts zu tun, und die von Forderungsbote läuft. Der Bericht „Einrichtungsprüfung“ nennt beide Zustände, den zweiten als Fehler.

### Mit der Druck-App geteilt

Bis die Druck-App der Familie sie abgibt, bringt sie `SEPA Mandate` und `Sales Invoice.sepa_mandate` ebenfalls mit. Forderungsbote setzt das Modul beider bei jeder Installation und Migration auf das eigene, bevor Frappe die Dateien der Apps abgleicht und noch einmal danach, damit die App, die zuletzt abgleicht, sie nicht behält. Bevor sie selbst entfernt wird, während die Druck-App sie noch mitbringt, gibt sie beide an das Modul der Druck-App zurück und behält ihre Datensätze, das Custom Field, Versionen und Kommentare.

Die Druck-App entfernt sie in dieser Reihenfolge, in einem Release:

1. In einem `before_migrate`-Hook oder einem `pre_model_sync`-Patch das Modul des DocTypes `SEPA Mandate` und des Custom Fields `Sales Invoice-sepa_mandate` auf `Forderungsbote` setzen, wo Forderungsbote installiert ist.
2. Danach das JSON des DocTypes und die Zeile des Custom Fields aus ihren Fixtures entfernen, dazu ihre beiden Hooks an der Ausgangsrechnung.
3. Nie den DocType, seine Tabelle oder das Custom Field löschen: Sie enthalten die Mandate und die Verknüpfungen der Rechnungen.

## Referenzzinssatz und Verzugszinsen

### Daten

- **DocType `Reference Interest Rate`** (Modul Forderungsbote, nach seinem Titel benannt, ein Datensatz je benannter Reihe für die ganze Site): `title` (Data), `country` (Link Country), `issuer` (Data), `provider` (Autocomplete mit den über den Hook unten registrierten Anbietern; eine Reihe mit einem nicht registrierten Anbieter wird abgelehnt), `series_key` (Data), `day_count_convention` (Select: `Actual/365`, `Actual/Actual`, `30E/365`, `30E/360`, `Actual/360`; Vorgabe `Actual/365`), `automatic_retrieval` (Check, nach der Installation aus), `last_successful_check` (Datetime, nur lesbar), `valid_until` (Date: für eine Reihe ohne Anbieter der letzte Tag, an dem ihr neuester Wert gilt; leer: das Ende des Halbjahrs des neuesten Werts), `values` (Tabelle aus `Reference Interest Rate Value`).
- **DocType `Reference Interest Rate Value`** (Kindtabelle): `valid_from` (Date, eindeutig in seiner Reihe), `rate` (Float, Prozent pro Jahr). Ein Wert gilt von seinem Datum bis zum nächsten Wert der Reihe.
- **Reihe `Basiszinssatz § 247 BGB`** der deutschen Vorlage: Land Deutschland, Herausgeber und Anbieter Deutsche Bundesbank, Reihenschlüssel `BBIN1.M.DE.BBK.BBKBAS2.EUR.ME`, Actual/365, mit jedem veröffentlichten Wert seit dem 1. Januar 2002; jede Installation und Migration ergänzt mitgebrachte Werte, die dem Datensatz fehlen, und ändert nie einen Wert, den er hat. Sein Name ist auch `forderungsbote.api.GERMAN_BASE_RATE`.

### Funktionen

| Funktion | Ergebnis |
|---|---|
| `forderungsbote.api.reference_rates(series: str) -> list[tuple[date, Decimal]]` | Die Werte der Reihe nach Datum, die ältesten zuerst; leer für eine unbekannte Reihe. Braucht Leserecht auf die Reihe. |
| `forderungsbote.api.reference_rate_on(series: str, day: date) -> Decimal \| None` | Der Satz der Reihe an dem Tag: der des spätesten Werts, der ab ihm oder früher gilt; `None`, wo kein Wert den Tag abdeckt. Braucht Leserecht auf die Reihe. |
| `forderungsbote.api.default_interest(amount: Decimal, first_day: date, last_day: date, series: str, spread: Decimal, day_count: str \| None = None) -> list[dict] \| None` | Die Zinsen auf den Betrag für jeden Tag von `first_day` bis `last_day`, beide mitgezählt, zum Satz der Reihe zuzüglich des Aufschlags in Prozentpunkten, geteilt an jeder Änderung des Satzes (und bei Actual/Actual an jedem Jahresende), mit der Zinsmethode der Reihe, es sei denn, `day_count` nennt eine andere. Ein dict je Teilzeitraum: `from_date`, `to_date`, `days`, `reference_rate`, `spread`, `rate`, `amount` (`Decimal`, ungerundet). Eine leere Liste, wo `first_day` nach `last_day` liegt; `None`, wo die Reihe den Satz nicht für jeden Tag kennt: kein Wert vor `first_day`, oder `last_day` nach dem letzten Tag, den die Reihe kennt (wie ihr Anbieter sagt; ohne einen `valid_until` oder das Ende des Halbjahrs des neuesten Werts). Braucht Leserecht auf die Reihe. |
| `forderungsbote.api.reference_rate_warnings(series: str) -> list[str]` | Die Warnungen der Reihe heute in der Sprache des Benutzers: Kein Wert deckt heute ab, die Reihe kennt ihren Satz nur bis zu einem Tag vor heute, der Anbieter erwartet einen neueren Wert, als die Reihe hat (beim deutschen Basiszinssatz: das Halbjahr, das am 1. Januar oder 1. Juli beginnt), der automatische Abruf ist ausgeschaltet, oder er ist seit einer Woche nicht gelungen. Braucht Leserecht auf die Reihe. |

Reine Funktionen ohne Frappe, die eine andere App ebenfalls erst nach der Prüfung der installierten Apps oben importieren darf: `forderungsbote.interest.periods`, `forderungsbote.claim.default_start` (eine Regel, Fälligkeit, Datum der Rechnung, Verbraucher, Hinweis und die früheren Mahnungen als `forderungsbote.claim.Reminder(sent, deadline)`), `forderungsbote.claim.flat_sum`; ihre Signaturen sind in den Modulen beschrieben. Der Verzug durch eine Mahnung beginnt am Tag nach ihrer Frist.

### Hooks, die andere Apps erklären

- **`forderungsbote_reference_rate_providers`**: eine Liste von Punkt-Pfaden, jeder zu einem Anbieter-Objekt mit `name` (str, der Wert des Felds `provider`), `read(series_key: str) -> tuple[(date, Decimal), ...]` (wirft `forderungsbote.rates.Unreadable` mit einem Grund für den Benutzer, wo die Antwort nicht sicher lesbar ist, `forderungsbote.rates.Unreachable`, wo die Quelle nicht abrufbar ist), `decide(stored, fetched, today) -> forderungsbote.rates.Decision` (welche abgerufenen Werte die Reihe übernimmt), `missing(stored, today) -> date | None` (das Datum eines Werts, den die Reihe bis heute haben sollte, aber nicht hat) und `known_until(stored) -> date | None` (der letzte Tag, dessen Satz die gespeicherten Werte angeben; `None`: unbegrenzt). Forderungsbote registriert den Anbieter `Deutsche Bundesbank` selbst (`forderungsbote.presets.bundesbank.PROVIDER`).
- **`forderungsbote_presets`**: eine Liste von Punkt-Pfaden, jeder zu einem `forderungsbote.presets.Preset` mit seinem `name`, `series` (`forderungsbote.presets.SeriesPreset`: Titel, Land, Herausgeber, Anbieter, Reihenschlüssel, Zinsmethode, die mitgebrachten Werte und ihre Quelle), `rules` (`forderungsbote.claim.Rule`: der Name, den das Feld `interest_start` einer Stufe anbietet, und die Funktion, die den ersten Tag des Verzugs liefert) und `levels`. Jede Installation und Migration legt die Reihen jeder Vorlage an und ergänzt die Werte, die einer Reihe fehlen. Forderungsbote registriert die deutsche Vorlage selbst (`forderungsbote.presets.germany.PRESET`). Der tägliche Auftrag und die Schaltfläche „Jetzt abrufen“ einer Reihe rufen den Anbieter der Reihe, hängen nur an, was `decide` erlaubt, und überschreiben nie einen Wert.

### Aufträge und Schaltflächen

- Planer `daily`: `forderungsbote.reference_rates.daily` ruft jede Reihe ab, deren automatischer Abruf eingeschaltet ist, eine Anfrage je Anbieter und Reihe.
- Freigegeben `forderungsbote.reference_rates.fetch_now(series: str)` (POST, braucht Schreibrecht auf die Reihe): dasselbe für eine Reihe, auch während ihr automatischer Abruf aus ist, mit dem Ergebnis als `{"result", "message"}`.

## Mahnen nach Stufen

### Daten

Die `Dunning Type` von ERPNext ist die Mahnstufe. Forderungsbote ergänzt sie um diese Custom Fields:

| Feld | Typ | Bedeutung |
|---|---|---|
| `dunning_level` | Int | Die Nummer der Stufe, 1 für die Zahlungserinnerung. Eine Mahnart ohne Stufe ist keine Stufe von Forderungsbote und bleibt, wie ERPNext sie hat. |
| `customer_kind` | Select `All`, `Business`, `Consumer` | Für welche Kunden die Stufe gilt. Ein Kunde ist Verbraucher, wenn sein Kundentyp `Individual` ist. |
| `wait_days` | Int | Tage nach der Fälligkeit (Stufe 1) oder nach der vorigen Stufe, bevor diese Stufe fällig ist. |
| `payment_days` | Int | Tage, die das Schreiben dem Kunden zum Zahlen gibt, ab dem Datum der Mahnung. |
| `reference_interest_rate` | Link Reference Interest Rate | Die Reihe, aus der Verzugszinsen berechnet werden; leer: keine Zinsen. |
| `interest_spread` | Float | Prozentpunkte über dem Referenzzinssatz. |
| `interest_start` | Select | Der Beginn des Verzugs: `Day After the First Reminder`, `Due Date` oder `First Reminder or 30 Days After Due Date and Receipt` (§ 286 Abs. 3 BGB: der frühere von dem Tag nach der ersten Mahnung und dem Tag nach 30 Tagen ab Fälligkeit und Zugang der Rechnung; gegenüber einem Verbraucher zählen die 30 Tage nur, wo die Rechnung darauf hinwies). |
| `flat_sum_once` | Check | Die Gebühr der Mahnart (`dunning_fee`) ist eine Pauschale (§ 288 Abs. 5 BGB): einmal je Rechnung über ihre Mahnungen gefordert, erst wenn die Forderung im Verzug ist, und nie von einem Verbraucher. |
| `dunning_actions` | Tabelle aus `Dunning Type Action` | Was mit einer Mahnung dieser Stufe geschieht. |

- **DocType `Dunning Type Action`** (Kindtabelle): `action` (Select: `Send by E-Mail`, `Send by Post`, `Hand Over to Collection`), `channel` (Data: der Name eines Kanals, den eine App über `forderungsbote_dispatch_channels` erklärt; leer: die versendende App wählt), `print_format` (Link auf ein Druckformat der Mahnung; leer: das Standarddruckformat), `execution` (Select: `By Confirmation`, `Automatic`).
- **Custom Field `Dunning.interest_periods`** (Tabelle aus `Dunning Interest Period`), gefüllt, wenn die Mahnung geprüft wird und ihre Mahnart eine Stufe mit Referenzzinssatz hat.
- **DocType `Dunning Interest Period`** (Kindtabelle): `sales_invoice` (Link Sales Invoice), `payment_schedule` (Data, die Zeile des Zahlungsplans; leer bei einer Rechnung ohne einen), `from_date`, `to_date` (Date, beide mitgezählt), `days` (Int), `outstanding` (Currency, der Betrag, auf den die Zinsen berechnet werden), `reference_rate`, `spread`, `rate` (Float, Prozent), `amount` (Currency).
- Die Texte der Schreiben bleiben im `Dunning Letter Text` der Mahnart von ERPNext.

### Funktionen

| Funktion | Ergebnis |
|---|---|
| `forderungsbote.api.due_reminders(company: str, day: date \| None = None) -> list[dict]` | Die Fälle, die an dem Tag (Vorgabe heute) für eine Stufe fällig sind: ein dict je Rechnung und Gruppe von Zahlungsplanzeilen mit derselben nächsten Stufe und derselben letzten Mahnung, mit `sales_invoice`, `payment_schedules` (Liste der Zeilennamen; leer bei einer Rechnung ohne Zahlungsplan, die ERPNext nur als Eröffnungsrechnung im Ganzen mahnt), `customer`, `customer_kind` (`Business` oder `Consumer`), `customer_disabled`, `currency`, `due_date` (die früheste der Zeilen), `outstanding` (`Decimal`, der Zeilen), `level_reached` (0 vor der ersten Mahnung), `dunning_type` (die fällige Stufe), `dunning_level`, `due_since` (der Tag, an dem die Stufe fällig wurde), `last_reminder`, `last_reminder_date`, `collected_by_sepa_direct_debit` (eine Zeile nutzt eine Zahlungsart, die per SEPA-Lastschrift eingezogen wird). Nur gebuchte Rechnungen, die keine Gutschrift sind, mit offenem Betrag auf den Zeilen, nach ihrer Fälligkeit, und nur, wo keine Mahnung einer späteren Stufe besteht. Die Prüfungen einer Automatisierung (frische Bankdaten, nicht zugeordnete Zahlungen, ausgenommene Kunden) werden nicht angewandt. |
| `forderungsbote.api.make_dunning(sales_invoice: str, payment_schedules: list[str], dunning_type: str, posting_date: date \| None = None, submit: bool = False) -> str` | Erstellt die Mahnung dieser Zeilen mit `create_dunning` von ERPNext und der Mahnart, mit Zinszeiträumen und Pauschale, wie die Stufe sagt, fügt sie ein (und bucht sie, wenn verlangt) und gibt ihren Namen zurück. Lehnt ab (wirft `frappe.ValidationError`), wenn die Mahnart zu einem anderen Unternehmen gehört, keine Stufe hat oder nicht zur Kundenart passt. Braucht das Recht des Aufrufers, eine Mahnung zu erstellen (und zu buchen). |
| `forderungsbote.api.dunning_actions(dunning: str) -> list[dict]` | Die Aktionen der Stufe der Mahnung in ihrer Reihenfolge: `action`, `channel`, `print_format` (das Standarddruckformat der Mahnung, wo die Zeile keins nennt), `execution`. Leer für eine Mahnung, deren Mahnart keine Stufe hat. |
| `forderungsbote.api.payment_deadline(dunning: str) -> date \| None` | Das Datum der Mahnung zuzüglich der Zahlungstage ihrer Stufe; `None`, wo die Mahnart keine Stufe oder keine Zahlungstage hat. |
| `forderungsbote.api.dunning_level(dunning_type: str) -> dict \| None` | Die Stufenfelder der Mahnart wie oben, mit `dunning_type` und `company`; `None` für eine Mahnart ohne Stufe. |

Freigegeben für den Desk: `forderungsbote.dunning_levels.load_german_presets(company: str, income_account: str | None = None)` (braucht das Recht, Mahnarten zu erstellen) und der Bericht „Fällige Mahnungen“ mit seiner Schaltfläche „Mahnungen erstellen und buchen“.

### Dokumentereignisse

- `Dunning` `validate`: Für eine Mahnung, deren Mahnart eine Stufe hat, nachdem ERPNext seine eigenen Werte berechnet hat: Jede Zeile trägt Zinsen ab dem Verzugsbeginn der Stufe, nie früher als `interest_from` von ERPNext (so werden Zinsen bis zu einer bezahlten Mahnung nicht doppelt gefordert), geteilt an jeder Änderung des Referenzzinssatzes und in `interest_periods` gespeichert; `rate_of_interest` ist der Satz des letzten Teilzeitraums; die Gebühr ist die Pauschale, wie die Stufe sagt; die Summen folgen. Eine Mahnung, deren Mahnart keine Stufe hat, bleibt, wie ERPNext sie erstellt hat.

### Hooks, die andere Apps erklären

- **`forderungsbote_consumer_default_notice`**: eine Liste von Punkt-Pfaden zu Funktionen `(sales_invoice: str) -> bool`, die sagen, ob die Rechnung einen Verbraucher auf den Verzug 30 Tage nach Fälligkeit und Zugang hingewiesen hat (§ 286 Abs. 3 Satz 1 BGB). Ein `True` genügt. Ohne eine solche Funktion zählen die 30 Tage gegenüber einem Verbraucher nicht.
- **`forderungsbote_dispatch_channels`**: eine Liste von Kanalnamen (str), die das Feld `channel` einer Dunning Type Action anbietet.

## Nicht Teil der Schnittstelle

Eine Mahnung versenden, entscheiden, ob sie versendet wird, und das Versenden festhalten gehört anderen Apps: Forderungsbote zeigt die Aktionen einer Stufe und erstellt die Mahnung, die versendende App versendet sie, und die Automatisierungs-App entscheidet, wann.
