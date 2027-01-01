# PeakGuard DIY für Home Assistant OS

Lokale Viertelstundenprognose für den Netzbezug mit Sprachwarnung und Smartphone-Meldung. Für ein bestehendes Home Assistant OS mit Apps. Der DIY-Zweig arbeitet direkt mit einem HA-Leistungssensor oder dem Shelly 3EM-63W Gen3. Kein zusätzlicher Mikrocontroller, kein ATOM Echo und kein PeakGuard-Server erforderlich.

**Pilotversion 0.4.0** · Softwaretests mit Beispieldaten. Stiller Paralleltest mit HA-Leistungssensor. Reale Sprach- und Pushzustellung sowie der Abgleich mit dem Netzbetreiber stehen aus. Die Messung informiert, sie schaltet keine Verbraucher. Vor der Installation den Quellcode prüfen. Die App bekommt über homeassistant_api administrativen Zugriff auf die Core-API. Zugangsdaten gehören nicht ins Repository.

**Neu in 0.4.0** · [Persönlicher Zielvorschlag](peakguard_diy/DOCS.md#persönliche-empfehlung) und [lokale Monatsberichte](peakguard_diy/DOCS.md#automatischer-monatsbericht) mit CSV und Druckansicht. Eine Änderung des Ziels erfordert bewusstes Speichern.

**Warnmodus und Messqualität** · Wähle zwischen einem festen Ziel und einer Warnung bei neuer Monatsspitze. Für den optionalen Vergleich mit einer vorhandenen HA-Automation und das Ergänzen fehlender Viertelstunden siehe [HA-Abgleich](peakguard_diy/DOCS.md#ha-abgleich). Die Pro-Ansicht exportiert den Vergleich als separate CSV.

## Lokale Installation aus der ZIP-Datei

1. ZIP entpacken. Mit Samba auf die Home-Assistant-Freigabe **local_apps** zugreifen. Unter macOS im Finder „Gehe zu → Mit Server verbinden“ und smb://homeassistant.local öffnen. Ältere Systeme können noch den Namen addons verwenden.
2. Ausschließlich den Ordner **peakguard_diy** in die Freigabe kopieren. Der Pfad muss local_apps/peakguard_diy/config.yaml ergeben. Den übergeordneten ZIP-Ordner nicht mitkopieren.
3. Einstellungen → Apps → App installieren → Menü → Nach Updates suchen. Unter „Lokale Apps“ PeakGuard DIY installieren, starten und die Oberfläche öffnen. Der erste Containerbau braucht Internet.
4. Zunächst die Simulation prüfen. Der [Einrichtungsassistent](peakguard_diy/DOCS.md) startet mit einem Home-Assistant-Sensor im stillen Betrieb. Die optionale Tarifautomatik für Wien ruft ab Dezember 2027 öffentliche RIS-Dokumente ab. Die App benötigt für die Messung keine externe Verbindung.

## Installation als App-Repository

Die Repository-Adresse https://github.com/Firetatanka/peakguard-diy unter Einstellungen → Apps → App installieren → Menü → Repositories hinzufügen. PeakGuard DIY auswählen, installieren und starten. Eine ZIP-Adresse ist keine Repository-Adresse. Nur einen Installationsweg verwenden.

[Offizielle Lokalinstallation](https://contributors.home-assistant.io/apps/first-app/) · [Geräte und Einstellungen](peakguard_diy/DOCS.md) · [Änderungen](peakguard_diy/CHANGELOG.md)

## Updates und parallele Installation

Prüfe vor einem Update die installierte und die angebotene Versionsnummer. Starte ein Update nur bei einer neueren Version. Die lokale Installation und eine über GitHub eingebundene App können getrennte Instanzen mit eigenen Daten sein. Vor dem Wechsel eine Sicherung anlegen und CSV exportieren. Die bestehende Installation erst nach einem erfolgreichen Test umstellen. Beide Instanzen im Test lautlos lassen.

## Daten und Rückmeldungen

Die App liest den ausgewählten Leistungssensor oder einen lokalen Shelly und kann optional Vergleichswerte aus Home Assistant abrufen. Monatsberichte bleiben lokal. Tarifabfragen, konfigurierte Pushdienste oder ein externer Sprachdienst können Netzwerkzugriff benötigen. Für einen ersten Test die Simulation verwenden. In öffentlichen Fehlerberichten nur anonymisierte Beispiele verwenden. Bitte keine Sicherungen, Zugangsdaten, echten Sensorlisten oder privaten Verbrauchsverläufe hochladen.

## Gestaltung

Das eingebettete Firmenlogo stammt von [Smartes Wohnen](https://www.smarteswohnen.at/). Marken und Logos bleiben ihren jeweiligen Inhabern vorbehalten.

## Für die Entwicklung

Python 3.11 oder neuer mit Zeitzonendaten. Im Stammverzeichnis python3 -B tests/check.py ausführen. Für einen Containerbau docker build -t peakguard-diy ./peakguard_diy verwenden. Die Tests rufen keine Kundenanlage auf. Messdaten werden unter /data gespeichert. Der App-Server akzeptiert ausschließlich den Supervisor über Ingress. Es werden keine Ports im Heimnetz freigegeben.

## Lizenz

Der DIY-Code und seine Dokumentation stehen unter der [MIT-Lizenz](LICENSE).
Logo und Marke von Smartes Wohnen sind von der Lizenz ausgenommen. Siehe [NOTICE](NOTICE).
