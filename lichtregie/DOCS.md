# Lichtregie

Musikgesteuerte Lichtshow für zwei Moving Heads. Das Add-on hört die Musik über einen eigenen AirPlay-Empfänger
(Ton, Titel und Position im Lied aus einer Quelle), holt Tempo, Tonart und Stimmung aus der FreqBlog Music API und steuert die Köpfe direkt per Art-Net:
Bahnen auf Boden, Wänden und Decke, Farben, Gobos, Dimmer-Pulse und Strobe im Takt. Jedes Lied bekommt ein
festes Thema (nach Interpret und Titel), dasselbe Lied sieht also jedes Mal gleich aus.

> **Hinweis:** Die Show nutzt Strobe-Blitze. Sie lassen sich in der Oberfläche abschalten. Blitzlicht kann
> für Menschen mit photosensitiver Epilepsie gefährlich sein.

## Was du brauchst

- **Art-Net-Nodes** für die Köpfe, eingerichtet über die HA-Plattform `artnet_led` in der `configuration.yaml`.
  Das Add-on liest daraus Host, Universe und die Kanäle `pan`, `tilt`, `color`, `Grobo`, `strobe`, `dimmer`,
  `motor speed`, `auto mode`, `config mode` (Kopf 2 jeweils mit `2` am Ende). Pan und Tilt sind 16 Bit.
- **Music Assistant**, das die Musik per AirPlay an den Lautsprecher und an den Empfänger der Lichtregie spielt
  (siehe „Live-Audio“). Titel und Position im Lied kommen als AirPlay-Metadaten mit.
- Optional die **Spotify-Integration** in HA: nur für die Warnung „Spotify spielt, aber kein Ton kommt an“.
- Einen **FreqBlog-API-Schlüssel** (freqblog.com, kostenloser Tarif).

## Einrichtung

1. Add-on installieren, in der Konfiguration den **FreqBlog-API-Schlüssel** und optional den **Spotify-Player**
   (z. B. `media_player.spotify_name`, nur für die Warnung) eintragen, starten, „In Seitenleiste anzeigen“
   aktivieren.
2. Im Add-on-Log prüfen, dass beide Köpfe aus der `configuration.yaml` erkannt wurden
   (`Kopf 1: Node …, Kanäle … (configuration.yaml)`).
3. **Alte Party-Automationen ausschalten**, die dieselben Kanäle steuern. Solange die Lichtregie sendet,
   darf HA die Köpfe nicht gleichzeitig steuern.
4. Optional **Geräte der Party** eintragen: Schalter, die der Party-Modus ein- und am Ende wieder ausschaltet,
   z. B. die Steckdosen der Köpfe (`switch.`, `input_boolean.`, `light.`). Die **Laser-Steckdose** gehört
   automatisch dazu.
5. Optional die **Lampen** eintragen: Grundfarbe und Akzentfarbe (`light.`) laufen mit der Show mit
   (Farbwechsel alle 8 oder 16 Takte). Bei „Akzentfarbe“ steht die erste Lampe links vom TV, die zweite rechts;
   die beiden spielen im Wechsel, jede weitere folgt der Akzentfarbe. „Während der Party aus“ (auch `switch.`) wird ausgeschaltet. Nach der
   Party kommt der alte Zustand zurück.
   **LED-Streifen** (z. B. Govee hinter dem TV): schnelle Lichter ohne Befehlsgrenze. Sie leuchten gedimmt in der
   Farbe des Liedes und blitzen weiß als Blinder, wenn Drop oder Höhepunkt einsetzen (Art, Dauer und Helligkeit
   einstellbar).
6. „Lichtregie“ in der Seitenleiste öffnen und Musik starten. Mit Automatik geht die Party von selbst an.

## Musik über Music Assistant (AirPlay)

Die Lichtregie hört die Musik über ihren AirPlay-Empfänger: Die Show rastet auf den echten Schlag ein, erkennt
Breaks und Drops live und bekommt Titel und genaue Position im Lied (AirPlay-Metadaten).

1. In der Add-on-Konfiguration **AirPlay-Empfänger** eingeschaltet lassen (Name standardmäßig „Lichtregie“).
2. In **Music Assistant** erscheint ein AirPlay-Player „Lichtregie“. Ihn mit dem Lautsprecher (ebenfalls über
   AirPlay) zu einer **Sync-Gruppe** zusammenfassen und die Musik auf die Gruppe spielen, z. B. über das
   Spotify-Connect-Plugin von Music Assistant.
3. Auf der Startseite zeigt die Kachel „Audio: Takt sitzt“, dass es funktioniert. Zum Abgleich unter
   Einrichten → Ton und Takt den **Takt-Test** einschalten:
   Die Köpfe blitzen auf jedem Schlag. Kommt der Blitz vor dem Kick, den Ton-Vorlauf erhöhen, kommt er
   danach, verringern (gemessen: 1,0 s). Danach Takt-Test wieder aus.

Spielt die Musik nicht über die Gruppe mit dem Empfänger (z. B. Spotify direkt auf den Lautsprecher), kennt die
Lichtregie weder Ton noch Titel; dann gibt es keine Show. Seit 0.9.16 kommt der Titel nicht mehr aus HA.

## Party-Modus

Der Party-Modus ist der Hauptschalter. **An:** Geräte einschalten, Raum abdunkeln, laufenden Titel lesen,
Show starten. **Aus:** Show stoppen, Köpfe dunkel, Geräte aus, Lampen zurück auf den Zustand von vorher.

- **Automatik** (abschaltbar): Die Party geht an, sobald 3 s lang Ton am AirPlay-Empfänger ankommt, und aus,
  wenn 15 Minuten keine Musik lief (Zeit einstellbar). Eine laufende Party hält auch ein Lied am Leben, das laut
  AirPlay noch läuft.
- **Von Hand:** großer Schalter auf der Startseite. Ein Stopp von Hand gilt, bis die Musik einmal eine Minute
  aus war; sonst würde die Automatik sofort wieder einschalten.
- **Show nur mit Ton:** Mit Audio läuft die Show nur, solange Ton am Empfänger ankommt. Nach 2 s ohne Ton
  treffen sich beide Spots über dem TV und atmen in der Farbe des Liedes (Pause); nach 10 s geht die Show aus
  und die Köpfe zeigen einen langsam kreisenden Sternhimmel an der Decke (Warten). Kommt wieder Ton, startet
  die Show sofort. Der Laser ist in beiden Ruhe-Animationen aus.
- **Liedwechsel, Überspringen und Spulen:** Music Assistant meldet das nächste Lied einige Sekunden, bevor es
  erklingt; die Show wechselt erst, wenn sein Ton aus dem Lautsprecher kommt. Spulen im Lied (Sprung über 5 s)
  setzt die Schlagzählung neu auf, sobald AirPlay die neue Position meldet.
- **Wiederholte Lieder:** Steht die „1“ eines Liedes einmal fest (meist nach 30–40 s), merkt sich die Lichtregie
  das Taktraster. Beim nächsten Abspielen sitzen Takt und Phrase von Anfang an.
- **Titel unbekannt:** Kennt FreqBlog das Lied nicht oder kommt kein Titel über AirPlay, läuft die Show mit dem Tempo
  aus dem Audio.
- **Hochfahren:** Nach dem Einschalten der Geräte sendet die Lichtregie 15 s lang nichts. Bekommen die Art-Net-Knoten
  und Köpfe schon beim Hochfahren Pakete, hängen sie sich manchmal auf oder ein Kopf verliert seine Nullposition und
  zielt daneben. Passiert es trotzdem: **Geräte neu starten** auf der Startseite.
- Ein Neustart des Add-ons (z. B. Update) unterbricht die Party nicht: Sie läuft danach weiter.

## Oberfläche

- **Show** (Startseite): Party-Schalter, laufendes Lied mit Fortschrittsbalken (mit Liedkarte in Abschnitten;
  darunter Teil, was als Nächstes kommt und ob sich die Show nach der Karte, dem Ton oder geschätzt richtet) und
  seinem Thema (Tempo, Stimmung, Farben, Gobos,
  Laser-Rolle, Lampen-Rhythmus) und Schlaganzeige (zählt im Browser im Takt mit), **Thema neu würfeln** (auch neue
  Farben; das neue Thema bleibt für dieses Lied gespeichert), Status auf einen Blick (Audio, Lied, Geräte, Lampen,
  Laser) mit **Geräte neu starten** (Steckdosen kurz aus und an, wenn ein Kopf oder der Laser hängt), Vorschau
  der Spots im Raumbild, Schalter für den Abend: Strobe mit Regler für die Menge (0–200 %), Nebel (mehr
  Strahl-Effekte), Laser, Lampen, Automatik mit der Zeit bis zum automatischen Aus.
- **Feinabstimmung** (während der Party):
  - *Takt-Sync:* Takt und Phrase, woher die „1“ kommt, „Jetzt ist die 1“, ±1 Schlag, „1“ mit Beat This;
    aufklappbar ±1 Takt und die „1“ der Phrase (gilt für das ganze Lied).
  - *Lampen:* Helligkeit von Decke und Vitrinen, Rhythmus der Farbwechsel, harter Wechsel.
  - *Spiegelkugel* (nur mit gespeicherter Kugel): wann in der Show (nie / ruhige Teile / zusätzlich Höhepunkt;
    ruhige Teile im Wechsel mit ruhigen Szenen, nicht jedes Mal),
    Gobo und Zittern (der Kopf steht fest, das zitternde Gobo lässt die Punkte tanzen), in der Ruhe-Animation, weiß
    oder farbig.
  - *LED-Streifen* (nur mit eingetragenem Streifen): Helligkeit der Farbe, Blinder (aus / Drop und Höhepunkt /
    zusätzlich jeder Phrasenwechsel) und Flash auf der „1“ (aus / Höhepunkt und Drop / jeder Takt), je mit Dauer
    und Helligkeit.
  - *Liedkarte (Test):* Die Show richtet sich nach den Teilen des Liedes (Intro, Strophe, Refrain, Drop, Break,
    Outro), die die Lichtregie beim ersten vollständigen Abspielen gelernt hat, statt sie aus Phrasen zu schätzen.
    Die Übersicht zeigt die zuletzt fertige Karte und alle gelernten Lieder.
    Erkennt auch einen Aufbau vor dem Drop (Show steigert sich mit) und Teile ohne Kicks (ruhiger).
    Balken mit den Abschnitten und dem aktuellen Schlag; „Karte neu lernen“, wenn sie nicht passt. Aus = wie bisher.
- **Einrichten** (einmal einstellen): Raum antippen (beide Köpfe zielen auf den Punkt), einzelne Kanäle der Köpfe
  und des Lasers von Hand, Laser-Steckdose, Ton und Takt (Audio, Takt-Test, Ton-Vorlauf), Lampen einstellen
  (Lampen-Test, Vorlauf der Lampen und des LED-Streifens), Bewegung der Köpfe (Tempo, Anschub, Vorsteuerung),
  Laser-Bereich (Grenzen und Show-Mitte), Spiegelkugel (Kopf auf die Kugel richten und speichern, Kugel-Test).
  Zugeklappt: **Technik und Fehlersuche** (Bildrate, Lücken und verworfene
  Pakete beim Senden, Beat This, AirPlay, Lampenbefehle, Aufnahme: 90 s Ton und Entscheidungen der Erkennung als
  ZIP zum Herunterladen). Köpfe und Laser von Hand nur, solange die Party aus ist. Laser-Test: jedes Laser-Programm einzeln
  im festen Tempo abspielen und mit gut / geht so / raus bewerten; „raus“ nimmt es aus der Show.
- Eine Seite direkt öffnen: `?tab=fein` oder `?tab=einrichten` an die Adresse hängen.

![Startseite](https://raw.githubusercontent.com/bjoe10/HA_Addon/main/lichtregie/docs/bilder/show.png)
![Feinabstimmung](https://raw.githubusercontent.com/bjoe10/HA_Addon/main/lichtregie/docs/bilder/fein.png)

Alle Schalter bleiben über einen Neustart erhalten.

Meldet Spotify (falls als Spotify-Player eingetragen) 45 s lang „spielt“ und kommt dabei kein Ton am AirPlay-Empfänger an, warnt die
Oberfläche oben in Rot und HA zeigt eine Benachrichtigung. Meist fehlt der Empfänger nach einem Neustart des
Add-ons in der Sync-Gruppe von Music Assistant: dort wieder aufnehmen und das Lied neu starten.

## Grenzen

- Die Raumgeometrie und die Kalibrierung der Köpfe sind für ein bestimmtes Wohnzimmer eingestellt
  (`app/geometry.py`). In einem anderen Raum muss neu kalibriert werden (siehe `dev/messen/` im Repository).
- Ohne den AirPlay-Empfänger (Musik nicht über die Gruppe in Music Assistant) kennt die Lichtregie weder Ton noch
  Titel: Dann gibt es keine Show.
- Ist die Audioanalyse aus, laufen die Bahnen nach der Liedposition im Tempo aus der Datenbank; Pulse können leicht
  versetzt sein, Drops und Breaks werden aus Liedlänge und Phrasen geschätzt.
- Yeelights nehmen nur ca. 60 Befehle pro Minute je Lampe an (Farbwechsel höchstens alle 2 Takte), ein
  Govee-Streifen über Bluetooth braucht ca. 0,36 s je Befehl (Blitze nicht kürzer als ca. 0,4 s).
