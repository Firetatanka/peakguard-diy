# In wenigen Schritten zur ersten Warnung

Für Home Assistant OS mit Apps auf amd64 oder aarch64. Die App startet ohne Messgerät in einer Simulation. Sie schaltet keine Geräte. Die Live-Funktionen brauchen laufendes Home Assistant und einen passenden Leistungsmesswert. Die App nutzt die Core-API mit weitreichender Berechtigung. Installiere nur geprüften Code und beschränke den App-Zugriff auf vertraute Nutzer.

## Einfach oder Pro

**Einfach** ist voreingestellt. Unter „Ziel ändern“ stellst du mit Minus und Plus dein persönliches Ziel in Schritten von 0,5 kW ein. Speichern übernimmt das Ziel. Die Farbe und der Text zeigen, ob du etwas verschieben solltest. Der Jahresvergleich am Ende ist eine Modellrechnung.

**Pro** zeigt denselben Messpunkt und dasselbe Ziel. Hier kannst du den Wert exakt eingeben, den Tarif bearbeiten und den Verlauf prüfen. Die Grenze zwischen den Preisstufen gilt nur für die Rechnung. Das Umschalten ändert keine Geräteeinstellungen. Die App merkt sich die Ansicht im jeweiligen Browser.

## 1 · Anzeigen und Messung prüfen

1. Starte die App und öffne die Oberfläche. In der Demo ergeben zehn Minuten bei 7 kW und fünf bei 13 kW einen Schnitt von 9 kW. Stelle den Bezug auf 10 kW. Die Prognose beträgt jetzt 8 kW. Die Demo sendet keine Nachrichten.
2. Prüfe unter Entwicklerwerkzeuge → Zustände, ob bereits ein Sensor die gesamte aktuelle Wirkleistung am Netzanschluss in W oder kW zeigt. Positives Vorzeichen muss Bezug bedeuten. Negative Einspeisung setzt PeakGuard für die Bezugsberechnung auf null. Ein Zählerstand in kWh oder ein einzelner Außenleiter ist ungeeignet. Verwende nur einen regelmäßig aktualisierten Sensor, idealerweise im Sekundenabstand. Seltene Updates können zu ungenauen Spitzen führen.
3. Fehlt der Messwert, ist der Shelly 3EM-63W Gen3 im dreiphasigen Profil die geplante Lösung. Eignung, Einbau und Prüfung im Verteiler übernimmt ein Elektrofachbetrieb. Bei einer vorhandenen [Shelly-Integration](https://www.home-assistant.io/integrations/shelly/) zuerst den passenden HA-Sensor prüfen.

## 2 · Schritt für Schritt einrichten

Öffne **Schritt für Schritt einrichten**. Wähle den Gesamtleistungssensor, prüfe Ziel und Preisstufen, wähle optional die Geräte für Ansagen und lege Warnzeiten fest. Die App prüft bei der Auswahl eines neuen Messpunkts, ob ein aktueller Zahlenwert in W oder kW verfügbar ist. Nur du kannst bestätigen, dass der Sensor tatsächlich den gesamten Netzbezug erfasst.

Aus der Demo startet der Assistent die Messung direkt im stillen Modus. Die Wahl bleibt auch beim App-Neustart erhalten. Für den Wechsel auf echten Versand zuerst in der App-Konfiguration die Livequelle und die gewünschten Ziele einrichten und stumm überprüfen. Die Demo mit Assistent und die manuell konfigurierte Livequelle speichern ihre Einstellungen getrennt. Nur die Livequelle mit deaktiviertem silent lässt echten Versand zu.

### Alternative für die manuelle Einrichtung

Bearbeite die Konfiguration der App. Kopiere nur die passenden Werte und ersetze die Beispielnamen. Die übrigen Standardfelder beibehalten. Nach jeder Änderung speichern und die App neu starten.

| Option | Beispiel | Wirkung |
|---|---|---|
| source | homeassistant | Bestehende Entität verwenden |
| power_sensor | sensor.netzleistung_gesamt | Tatsächliche Entity-ID deines Sensors |
| max_age_seconds | 60 | Veraltete Werte sperren die Prognose |
| limit_kw | 8 | Persönliches Ziel, 1 bis 30 kW |
| delay_seconds | 30 | Durchgehende Überschreitung in demselben Fenster, 0 bis 300 s |
| repeat_seconds | 0 | Höchstens einmal je Viertelstunde bei 0, sonst 30 bis 3600 s |
| quiet_start / quiet_end | 22:00 / 07:00 | Ruhezeit für Sprache, gleiche Uhrzeiten deaktivieren sie |

Alternativ bei einem lokal erreichbaren Shelly ohne Anmeldepflicht die Quelle **shelly** wählen und in **shelly_ip** die private, reservierte IPv4-Adresse eintragen. Im Profil triphase muss EM.GetStatus für id 0 den Wert total_act_power in Watt liefern. Die direkte Abfrage erfolgt per HTTP im vertrauenswürdigen Heimnetz. Bestehenden Zugriffsschutz beibehalten. Verwende bei geschütztem Shelly die Quelle homeassistant. Keine Routerports öffnen.

## 3 · Benachrichtigung auswählen

Standardmäßig bleibt silent eingeschaltet. Beim Start mit Live-Quelle simuliert die App eine Überschreitung mit separaten Testdaten. Die echte Messreihe bleibt unverändert. Ansagen erscheinen ausschließlich als Text in der App und im lokalen Protokoll. Auch bei hinterlegten Zielen findet kein Versand statt. Erst wenn du silent deaktivierst und die App neu startest, erhältst du eine bleibende Meldung in Home Assistant. Sie bleibt bis zum Wegklicken bestehen und ist kein Live-Status. Zusätzliche Ziele sind optional.

- **mobile** etwa notify.mobile_app_mein_handy. Die Companion-App muss registriert sein und Mitteilungen erlauben. Die richtige Aktion findest du unter Entwicklerwerkzeuge → Aktionen. Je nach Konfiguration kann der Push über externe Dienste laufen.
- **tts** etwa tts.piper und **player** etwa media_player.wohnzimmer. Beide Felder zusammen ausfüllen. Verwende eine deutsch konfigurierte Sprachengine, etwa die lokale [Piper-App](https://www.home-assistant.io/integrations/piper/), und einen Player, der TTS-Audio im Heimnetz abspielen kann. Zuerst über die Aktion tts.speak testen. Die App benötigt für die Lautstärke einen Player mit abrufbarer und regelbarer Lautstärke.
- Nicht benötigte optionale Felder leer lassen. Bei deaktiviertem silent spielt „Testdurchsage abspielen“ nur die Durchsage ab, auch während der Ruhezeit. Automatische Warnungen können zusätzlich Push senden. Zwischen zwei Tests liegen mindestens 20 Sekunden. Die Annahme durch Home Assistant bestätigt keinen Eingang auf dem Handy.

## 4 · Einstellungen direkt im Dashboard

Im Livebetrieb die **Einstellungen** öffnen. Nach dem Speichern gelten die Werte sofort und bleiben in der lokalen App-Datenbank erhalten. Sie haben Vorrang vor den entsprechenden Startwerten der App-Konfiguration. Der Sicherheitsschalter **silent** und das Pushziel bleiben ausschließlich in der App-Konfiguration. Die Geräteliste zeigt Home-Assistant-Kandidaten, deren Eignung am Anschluss du selbst prüfen musst.

- **Warngrenze** als kW oder kWh pro Viertelstunde eingeben. 4 kW im Schnitt entsprechen 1 kWh in 15 Minuten. Der optionale Monatsmodus verlangt zusätzlich eine höhere Prognose als die bisherige Spitze aus vollständigen App-Intervallen und dem optionalen HA-Monatswert aus diesem Monat am selben Messpunkt. Den bisherigen Monatswert des Netzbetreibers kennt die App nicht.
- **Preise** in Euro netto je kW und Monat eingeben. Nur der Teil über der Tarifgrenze kostet den zweiten Preis. Beispielwerte, mindestens 2 kW und 20 % USt im Modell. Die Hochrechnung zeigt den höheren Wert aus App-Spitze und aktueller Prognose. Sie enthält keinen Arbeitspreis in ct/kWh. Auch der CSV-Rechner übernimmt deine Werte.
- **Lautsprecher und Sprachdienst** gemeinsam wählen. 0 % deaktiviert Sprache. Die Lautstärke wird nur bei echten Durchsagen geändert. Kann die App den Zielwert nicht bestätigen, entfällt die Ansage. Sie versucht nach etwa 12 Sekunden die vorherige Lautstärke wiederherzustellen, sofern der Zielwert noch eingestellt ist. Bei Geräte- oder Verbindungsfehlern kann der Wert verändert bleiben.
- **Testdurchsage** verwendet die gespeicherte Auswahl. Im stillen Parallelbetrieb wird nur Text angezeigt. Sie verändert weder Gerätelautstärke noch Messreihe.

## 5 · Ampel, Gerätestatus und Urlaubsmodus

Grün bedeutet unter 90 % der wirksamen Warnschwelle, Orange ab 90 % bis einschließlich der Grenze, Rot darüber. Grau bedeutet fehlende Prognose. Der Farbwechsel folgt der Prognose sofort. Eine Warnung erfordert zusätzlich die konfigurierte Dauer. Der Text nennt Restzeit und nötige Reduktion in kW, auf Hundertstel aufgerundet. Ist das Intervallziel schon rechnerisch unerreichbar, wird dies ausdrücklich angezeigt.

Die Oberfläche zeigt die Zeit der letzten gültigen Abfrage und die Zahl der Unterbrechungen seit dem Start bzw. Sensorwechsel. Diese Zeit ist kein Messzeitstempel des Netzbetreibers. Bei ungültigen oder zu alten Daten wird die Prognose gesperrt. Der Urlaubsmodus pausiert die automatischen Meldungen, auch simulierte. Die Messung läuft weiter. Der lautlose manuelle Test bleibt verfügbar. Zum Beenden des Urlaubsmodus das Häkchen entfernen und speichern.

## 6 · Kosten und Tarifquelle

Die App vergleicht die bisherige Spitze mit der eines lückenlos erfassten Vormonats. Andernfalls gilt der persönliche Vergleichswert, vorbelegt mit 8 kW. Das Dashboard zeigt die Datenabdeckung. Beide Werte werden zu denselben Preisen berechnet. Die angezeigte Differenz ist ein Modellvergleich, kein Nachweis einer Ersparnis. Die App übernimmt keine früheren Messungen des Netzbetreibers.

[Wiener Netze](https://www.wienernetze.at/de/netzentgelte-neu-2028) nennt den 1. Jänner 2028 für die Umstellung. Die [Verordnung für 2027](https://www.ris.bka.gv.at/eli/bgbl/II/2026/381) enthält keine entsprechende zweistufige Wiener Preistabelle für diesen Zeitraum. Bis dahin und bei fehlendem Modell gelten die manuellen Beispielpreise.

Die Wiener Automatik prüft ab Dezember 2027 beim Start und täglich die authentische Jahresverordnung im österreichischen RIS. Im Dezember wird zusätzlich das Folgejahr vorgemerkt. Nur eine eindeutige passende Tabelle für Wien, Netzebene 7, mit Schwelle 10 kW und passenden Einheiten wird ab ihrem Tarifjahr übernommen. Die manuell hinterlegten Werte bleiben unverändert. Ohne eindeutige Aktualisierung bleibt innerhalb desselben Jahres ein zuvor geladener Satz erhalten, andernfalls greifen die manuellen Werte. Änderungen an Bezeichnungen, Schwellen, Geltungszeitraum oder Tabellenstruktur können eine Anpassung des Programms erfordern. Sondertarife und unterjährige Novellen werden nicht automatisch ausgewertet. Preisangaben vor der Verwendung mit dem Tarifblatt vergleichen.

Die Automatik ruft öffentliche Dokumente über HTTPS bei data.bka.gv.at und www.ris.bka.gv.at ab. Dabei ist dem Server die IP des Anschlusses sichtbar. Es werden keine Messwerte, Zugangsdaten oder Gerätekennungen übertragen. Zum Abschalten die Wiener Automatik deaktivieren und speichern. Die eingebetteten Logos benötigen keine Netzwerkverbindung.

### Jahresvergleich

Die große Jahreszahl multipliziert die Differenz zwischen Vergleichsspitze und Ziel bei gleichen Preisen mit zwölf. Gerechnet wird mit ungerundeten Monatsbeträgen. Das ist ein Szenario für den Leistungspreis der Netzgebühren. Der Stromtarif des Lieferanten kommt hinzu. Aus dem optionalen Energiepreis in ct/kWh brutto und dem persönlichen Jahresverbrauch errechnet sich ein separater Energiepreis pro Jahr. Diese Beträge sind keine Gesamtrechnung.

## 7 · Ergebnis und Grenzen

Die App liest den Messwert etwa einmal pro Sekunde und schreibt nach jeder vollständigen Viertelstunde den zeitgewichteten Durchschnitt in eine lokale SQLite-Datenbank unter /data. Die Bereinigung beim Start entfernt Einträge, die älter als 400 Tage sind. Bei einem Wechsel von Sensor-ID oder IP beginnt eine getrennte Messreihe. Bei Weitergabe des Systems gespeicherte Messwerte und Sicherungen berücksichtigen.

Bei Neustart im laufenden Intervall und nach Datenlücken über fünf Sekunden wartet die Prognose bis zum nächsten vollständigen Fenster. Die Wartezeit für Warnungen startet jedes Viertel erneut. Bei einer späten Überschreitung kann eine Meldung entfallen. Bei HA-Sensoren kann der letzte gemeldete Wert bis zur eingestellten Altersgrenze weitergelten. Ein HA-Ausfall unterbricht Messung und Warnung. Keine Abrechnungsmessung.

Exportiere den Verlauf als CSV. Unter „Viertelstunden auswerten“ die Datei öffnen, Intervallbeginn und kW auswählen und den Monatsbericht prüfen. Der Rechner startet bewusst mit Beispieldaten. Seine Preise sind Planwerte. Die Exportdatei enthält Verbrauchsdaten, behandle sie vertraulich.

[Home Assistant Core-API](https://contributors.home-assistant.io/apps/guides/communication/) · [Push](https://companion.home-assistant.io/docs/notifications/notifications-basic/) · [Sprachausgabe](https://www.home-assistant.io/actions/tts.speak/) · [Shelly EM](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/EM/)

## HA-Abgleich

**Einfach → Ziel ändern** oder **Pro → Einstellungen** öffnet die Auswahl „Wann soll ich gewarnt werden?“. Ein festes Ziel gilt für jede Viertelstunde. Im Monatsmodus zählt der höchste Wert aus Ziel, erfasster Monatsspitze und optionaler HA-Monatsspitze. Die App behält die eigene Verzögerung bei. Das Umschalten ändert keine HA-Automation. Die Monatsgrenze wechselt um Mitternacht in Wien.

Die App-Optionen für den Abgleich sind freiwillig. Nur Sensoren desselben Netzanschlusses mit derselben Messrichtung verwenden. Nach einer Änderung der App-Optionen die App neu starten.

| Option | Erwarteter Wert |
|---|---|
| `reference_meter` | Kennung des in PeakGuard ausgewählten HA-Leistungssensors. Beim Wechsel auf einen anderen Sensor pausiert der Abgleich. |
| `reference_interval` | HA-Sensor für den zuletzt abgeschlossenen Viertelstundenschnitt in W oder kW. Das Attribut `beginn` enthält den Intervallbeginn im ISO-Format mit Zeitzone. |
| `reference_month` | HA-Sensor für die Monatsspitze in W oder kW mit Attribut `monat` im Format JJJJ-MM. Nur der laufende Monat zählt. |
| `reference_warning` | HA-Helfer vom Typ `input_text`. Die vorhandene Automation trägt bei einer Warnung den Beginn der betreffenden Viertelstunde im ISO-Format mit Zeitzone ein. Der Helfer muss im HA-Verlauf gespeichert werden. |

**Messqualität** zählt abgeschlossene Zeitfenster seit Beginn der Messreihe, höchstens sieben Tage. Der Hintergrundabgleich prüft den Verlauf beim Start und anschließend etwa alle fünf Minuten. Bei der Übernahme bleiben vorhandene Werte erhalten. Die App übernimmt nur vorliegende, gültige Viertelstunden. Die Qualität der übernommenen Messung hängt vom HA-Sensor ab. Fehlen auch dort Daten, bleibt die Lücke offen. Der direkte Shelly-Modus hat keinen HA-Abgleich.

**Pro → Vergleich als CSV** enthält Herkunft, verfügbare Vergleichswerte, Warnzeiten, Prognose und wirksame Grenze. Die Abweichung wird nur zwischen einem Live-Wert und einem HA-Wert berechnet. „HA“ als Herkunft kennzeichnet eine Ergänzung. Ergänzungen fließen in die Spitzenberechnung ein und lösen keine rückwirkenden Warnungen aus.

Im Warnvergleich zählt jede Viertelstunde einmal. Die Tabelle zeigt höchstens zehn Fenster mit Warnereignissen. Die CSV enthält alle Ereignisse des Vergleichszeitraums. „Simulation“ bezeichnet eine unterdrückte Warnung aus Live-Messwerten. „Auslösung“ bezeichnet eine Entscheidung der App im aktiven Betrieb. Die HA-Markierung belegt den Ablauf der Automation bis zum Helfer. Beides ist kein Zustellnachweis. Ein leeres Feld bedeutet, dass kein Ereignis vorliegt. Vor dem Update und in Messlücken gibt es keine nachträgliche Simulation. Der HA-Verlauf kann unvollständig sein. Schnelltests bleiben ausgeschlossen.

Die Mess- und Vergleichsdaten bleiben lokal in der App. Beim Start werden Einträge älter als 400 Tage bereinigt. Behandle beide CSV-Dateien vertraulich.

## Persönliche Empfehlung

Im Livebetrieb siehst du in beiden Ansichten einen Vorschlag für dein Ziel. PeakGuard verwendet bis zu 30 Tage abgeschlossener Viertelstunden. Der Vorschlag ist das niedrigste Ziel von 2 bis 30 kW in Schritten zu 0,5 kW, das mindestens 99,5 % der Werte abdeckt. Das ist eine Orientierung für seltene Spitzen. Die Zahl der vorzeitigen Warnungen kann höher liegen. Weder Kosten noch mögliche Reaktionen der Bewohner werden optimiert.

Die App zeigt erst einen Wert, wenn mindestens 672 Viertelstunden vorliegen, mindestens 90 % der Zeit seit dem ersten Wert im betrachteten Fenster erfasst sind und ein Wert aus der letzten Stunde vorhanden ist. Bei kürzerer Zeitreihe ist die Empfehlung vorläufig. Bei einem anderen Vorschlag kannst du „Vorschlag prüfen“ wählen. Erst „Speichern“ übernimmt das Ziel. Der Warnmodus, Ausgabekanäle und die Verzögerung bleiben bei einer reinen Zieländerung erhalten. Bei einer drohenden neuen Monatsspitze gilt das Ziel als Untergrenze.

Die Option reference_interval ermöglicht ein separates Einlesen der letzten 30 Tage aus dem HA-Verlauf desselben Messgeräts beim Start und danach täglich. Neuere Messungen gehen bei gleicher Viertelstunde vor. Dieses Profil ändert weder Warnungen noch das siebentägige Vergleichsprotokoll. Die tatsächliche Länge des HA-Verlaufs kann kürzer sein.

## Automatischer Monatsbericht

Der Monatsbericht entsteht lokal in der App, auch wenn das Dashboard geschlossen ist. Er wird nach abgeschlossenen Viertelstunden aktualisiert. Der Wechsel erfolgt um Mitternacht in Wien mit Berücksichtigung der Zeitumstellung. Im Folgemonat können nachgereichte Daten den Bericht korrigieren. Nach einer Pause wird der Bericht beim nächsten Start aus den verfügbaren Daten aufgebaut. Die Monatsauswahl zeigt den laufenden Monat und bis zu zwölf vorherige Monate. CSV und Druckansicht stehen für den ausgewählten Monat bereit. Die App verschickt keine Berichte.

Der Netzbezug umfasst nur erfasste Zeiträume. Die Monatsspitze berücksichtigt auch den verknüpften HA-Monatswert, wenn er höher liegt. Für die Zählung der Warnungen gilt je Viertelstunde die erste protokollierte PeakGuard-Auslösung mit der damals wirksamen Grenze. Die Summe schließt lautlose Live-Simulationen ein. Wiederholungen und Schnelltests erhöhen die Anzahl nicht. Historische Verbrauchsdaten enthalten keine nachträglich simulierten Warnungen. Fehlende Endwerte bleiben aus der Bewertung ausgeschlossen. Eine Warnung mit anschließend kleinerem Wert belegt keine ursächliche Einsparung.

Der Betrag pro Jahr ist ein Modell für den Leistungsanteil der Netzgebühren. Er vergleicht den vollständigen Vormonat oder den eingestellten Referenzwert mit der gemessenen Spitze eines vollständigen Monats. Bei fehlenden Werten oder einem laufenden Monat wird nur das Ziel als Szenario gerechnet. Verglichen werden zwölf gleiche Monate zum selben Preis. Preisannahmen und Ziel werden beim Abschluss gespeichert. Der Lieferantentarif kommt separat hinzu. Das Profil wird lokal je Messpunkt gespeichert und nach spätestens 400 Tagen bei der nächsten Bereinigung entfernt.
