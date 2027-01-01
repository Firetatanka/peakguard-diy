# Grok-Feedback für PeakGuard DIY

Ein neues, wieder geöffnetes oder mit grok-review gekennzeichnetes Issue kann einen Entwurfs-Pull-Request auslösen. Voraussetzung sind die ausdrückliche Einwilligung in der Issue-Vorlage sowie die Aktivierung im Repository. Der erste Pilot erlaubt nur eine Klarstellung eines einzelnen bestehenden Absatzes in der DIY-Anleitung. Codefehler, Sicherheitsmeldungen und Funktionswünsche bleiben zur manuellen Bearbeitung. Grok kann weder mergen noch auf Home Assistant zugreifen.

## Aktivieren und prüfen

1. Den Workflow und die aktualisierte Issue-Vorlage prüfen und freigeben. In GitHub unter Settings → Secrets and variables → Actions den xAI-Schlüssel als Repository-Secret XAI_API_KEY hinterlegen. XAI_MODEL als Repository-Variable mit einem im xAI-Konto verfügbaren Modell für JSON-Ausgaben setzen.
2. In einem Test-Repository prüfen, ob GitHub Actions Pull Requests anlegen darf. Den xAI-Verbrauch deckeln. GROK_FEEDBACK_ENABLED erst danach als Repository-Variable auf true setzen. Ohne diese Variable bleibt der Ablauf inaktiv.
3. Ein synthetisches Issue mit angekreuzter Einwilligung öffnen. Prüfen, ob ein Entwurf mit genau einer Dokumentationsänderung erscheint. Ein Issue ohne Zustimmung und eines mit IP-Adresse müssen übersprungen werden.
4. Zum erneuten Anstoßen bei freigegebenen Issues das Label grok-review hinzufügen. Bei bestehenden Vorschlagsbranches wird kein doppelter Pull Request erstellt. Falls ein Push erfolgreich war, aber die PR-Erstellung scheiterte, kann der vorhandene Branch im GitHub-Dialog als Entwurf geöffnet werden.

Der Titel und der bereinigte Inhalt des öffentlichen Issues sowie statische Dokumentationsauszüge werden bei erteilter Einwilligung an xAI gesendet. Synthetische Beispiele verwenden. Der Filter erkennt ausgewählte typische Zugangsdaten und Adressen. Er ersetzt keine Anonymisierung durch die meldende Person. Der Workflow übernimmt keinen vom Modell generierten Code. Das Modellresultat verändert ausschließlich den geprüften Absatz. Die endgültige Entscheidung liegt beim Projektteam.
