# Changelog

## 0.16.0
- **Behoben: Dashboard-Karte auf Cast-Displays (Google Nest Hub) leer seit Tibber Prices 0.40.** Die Integration liefert ihre Karten jetzt unter einer Adresse mit Versionsnummer aus, die nur die Startseite von Home Assistant nennt. Browser laden sie von selbst, ein Cast-Display nicht. Das Add-on liest die Adresse jetzt aus und schreibt sie als Attribut `tibber_cards_url` in den Bericht-Sensor, und die Karte lädt das Tibber-Diagramm von dort. Das gilt auch für künftige Tibber-Updates.
- **Wind je Region.** Die Wetterkorrektur lernt für jeden der acht Windpunkte ein eigenes Gewicht, statt alle zu mitteln. Rückblick Monat für Monat über das letzte Jahr: Tagesfehler 2,66 → 2,51 ct, im Winter 3,91 → 3,53 ct. Das Wetterarchiv wird dafür einmal neu geladen.
- **Unsicherheit der Windprognose, erst beobachtet.** Im Hauptlauf holt das Add-on zusätzlich die 51 Ensemble-Läufe von ECMWF (Open-Meteo) und protokolliert, wie weit sie je Folgetag auseinandergehen. Nach mindestens 28 Tagen und 40 Vergleichen prüft es selbst, ob unsichere Tage größere Preisfehler hatten (Rangkorrelation ab 0,25 und unsicheres Drittel mindestens 1,3× so weit daneben wie das sichere). Nur dann folgt der Abschlag auf geschätzte Preise der Unsicherheit, zwischen der Hälfte und dem 2,5-Fachen der Einstellung. Bis dahin ändert sich am Plan nichts. Bericht, Wochenbilanz und Handy-Kurzfassung nennen den Stand.
- Der Bericht der Preisschätzung hält jetzt 90 statt 60 Tage.

## 0.15.2
- **Wochenbilanz übersteht kurze Zählerausfälle.** Fällt ein Zähler bis zu 12 Stunden aus (z. B. der Tibber Pulse nachts), bucht Home Assistant die verpasste Energie in die erste Stunde danach. Die Wochenbilanz verteilt diese Stunde jetzt gleichmäßig auf die Lücke, die Summe bleibt exakt, und vermerkt das im Bericht. Vorher brach sie ab. Längere Lücken und Lücken am Ende der Woche bleiben offen.

## 0.15.1
- **Hinweise aufs Handy.** In den Einstellungen unter „Veröffentlichen“ lässt sich ein Handy mit der Home-Assistant-App wählen. Es bekommt dieselben Probleme wie die Benachrichtigung in Home Assistant (und eine Meldung, wenn alles wieder läuft) sowie montags nach der Wochenbilanz eine Kurzfassung: Ersparnis-Zähler, Wochenrechnung, Netzladen, Verbrauch, Fehler der Preisschätzung. Das Add-on darf nur diesen einen Dienst und nur mit Titel und Text aufrufen. Ein fehlgeschlagener Versand stört den Planer nicht.
- **Behoben:** Das Feld „Abschlag auf geschätzte Preise“ teilte sich die Kennung mit „Maximale WR-Leistung“. Beim Speichern der Einstellungen landete deshalb die WR-Leistung als Abschlag (2 kW wurden zu 2 %). Bitte die Einstellungen einmal prüfen und speichern.

## 0.15.0
- **Wetter in der Preisschätzung der Folgetage.** Die Schätzung kannte bisher nur die Preisgeschichte. Jetzt verschiebt eine Wetterkorrektur das Tagesniveau nach Wind und Sonne über Deutschland (Open-Meteo, acht feste Punkte, ohne Schlüssel). Gelernt aus dem letzten Jahr, angewendet nur, wenn sie auf den letzten 60 Tagen besser lag. Rückblick mit den damals bekannten Prognosen: Fehler je Stunde 3,7 → 3,2 ct, im Winter 4,0 → 3,1 ct. Temperatur wurde geprüft und brachte nichts zusätzlich.
- **Feiertage** zählen in der Schätzung wie Sonntage, Heiligabend, Silvester, Fronleichnam und Allerheiligen wie Samstage. Weihnachten bis Neujahr im Rückblick: 3,7 → 3,3 ct, mit Wetter 2,3 ct.
- Der Börsenpreis-Verlauf reicht jetzt rollend 430 Tage zurück (vorher ab 01.01.2026) und wird beim ersten Lauf einmal nachgeladen.
- **Hinweis in Home Assistant**, wenn Börsenpreise oder die Wind-/Sonnenprognose seit mehr als 2 Tagen nicht abgerufen werden konnten. Ein einzelner Ausfall bleibt still, der Planer rechnet dann mit dem letzten Stand.
- Bericht: Zeile „Wetterkorrektur Preisniveau“ je Folgetag. Wochenbilanz: Fehler der Preisschätzung ohne und mit Wetter im Tagesmittel.

## 0.14.0
- **Vorsichtigere Strategie bei unsicheren Preisen.** Auslöser: Am 15./16.11. lud der Planer für geschätzte Folgetage aus dem Netz, zuletzt zu 40 ct, was sich erst ab 54 ct gelohnt hätte.
  - **Mindestmarge fürs Netzladen** (Standard 5 ct/kWh): Jede aus dem Netz geladene kWh muss später mindestens so viel mehr einbringen, als sie samt Verlusten gekostet hat. Vorher reichte jeder berechnete Vorteil über 0.
  - **Abschlag auf geschätzte Preise** (Standard 10 %): Energie, die über die bekannten Preise hinaus aufgehoben oder geladen wird, zählt entsprechend weniger. Innerhalb der bekannten Preise ändert sich nichts.
  - Beide Werte stehen in den Einstellungen unter Standort und Akku; leer gilt der Standard. Die Marge ist reine Planungsgröße und geht nicht in die ausgewiesenen Kosten ein.

## 0.13.2
- **Ersparnis: Eigenverbrauch des Wechselrichters.** Einmal am Tag misst das Add-on aus den Stundenwerten der letzten 28 Tage (Stunden mit Wechselrichter an, ohne PV und Laden), was der Wechselrichter unter Last verliert und was er im Betrieb selbst verbraucht (Ausgleichsgerade Akku-Entnahme gegen Wechselrichter-Ausgang). Die Vergleichsanlage mit dauernd eingeschaltetem Wechselrichter zahlt diesen Eigenverbrauch jede Viertelstunde über der Reserve; die echte Fahrweise nur, solange sie versorgt. Braucht den Akku-Entladezähler (DC); ohne ihn bleibt es beim bisherigen Wirkungsgrad. Attribute `inverter` (Messwerte) und `shadow_standby_kwh`.

## 0.13.1
- **Weniger Rechenlast:** Die stündliche Nachplanung archiviert keine Mehrtages-Prognose mehr (drei Optimierungen weniger je Stunde) und bewertet nach der Veröffentlichung nicht ein zweites Mal nach. Archiviert wird nur noch in den zwei Hauptläufen, die Auswertung zählt ohnehin eine Prognose je Tag.
- **Kein Datenmüll mehr:** Einmal am Tag im Hauptlauf räumt das Add-on auf: Roh-Snapshots nach 14 Tagen, versionierte Modelldateien bis auf die neuesten 20, alte Preis-/Wetter-/Strahlungs-Vorhersagen bis auf den letzten Stand je Zeitpunkt (nach 30 Tagen), wartende Prognosen bis auf eine je Tag, bei bewerteten Prognosen die gespeicherten Pläne, unbenutzte Rohdaten im Lern-Cache sowie alte Einträge der Prognose-Statistik. Montags werden die Datenbanken danach verdichtet. Der Snapshot-Import liest nicht mehr bei jedem Lauf alle Snapshots.
- **Zeiten je Schritt im Protokoll:** Jeder Planer-Lauf schreibt, wie lange Datenabruf, Lernen, Nachbewertung, Optimierung, Veröffentlichung und Aufräumen gedauert haben.

## 0.13.0
- **Hinweis in Home Assistant**, wenn etwas nicht stimmt: Planer-Läufe scheitern zweimal hintereinander (auch stille Nachplanungen), die Wochenbilanz ist fehlgeschlagen, der Plan läuft in weniger als 2 Stunden ab ohne Nachfolger oder ist abgelaufen, oder ein Zähler liefert bei eingeschalteter Steuerung keine Werte. Eine einzige Benachrichtigung („Hausakku-Planer“), die sich bei Änderungen aktualisiert und verschwindet, sobald alles wieder in Ordnung ist. Nur mit eingeschaltetem Veröffentlichen.
- **„Prüfen“ erkennt ausfallende Zähler:** Es zählt die Stunden der letzten 3 Tage ohne Wert. Fehlt mehr als jede zehnte, gilt der Zähler als nicht in Ordnung.

## 0.12.2
- **Behoben: Planer-Läufe hingen nach dem Tausch eines Fahrzeug-Zählers.** Mit lückenlosen Daten wurden auf einen Schlag viele archivierte Prognosen nachbewertbar. Diese Nachbewertung rechnet je Prognose den Optimierer mehrfach und speicherte erst am Ende, ein abgebrochener Lauf fing also immer wieder von vorn an. Jetzt wird jedes Ergebnis sofort gespeichert und höchstens 2 Minuten je Hauptlauf bewertet; der Rest folgt in den nächsten Läufen.
- Weniger Rechenlast auf dem Raspberry Pi: Die stündliche Nachplanung bewertet keine Prognosen nach und lädt den Lerndatensatz nicht neu, sondern nutzt das Modell des letzten Hauptlaufs (14:15 und 20:15).

## 0.12.1
- Hängende Läufe lassen sich finden: Eine Minute vor dem Zeitlimit schreibt der Lauf ins Protokoll, wo er wartet (Schritt, Stacks der Tasks und Threads). Die Ausgabe ist ungepuffert, auch ein abgebrochener Lauf behält sie.
- Bleibt eine Antwort von Home Assistant über den WebSocket 3 Minuten aus, ist das jetzt ein Fehler, der den Befehl nennt, statt eines Laufs, der bis zum Zeitlimit hängt.
- Fehlgeschlagene Läufe nennen im Protokoll die Code-Stelle, auch stille Nachplanungen.

## 0.12.0
- **Ersparnis neu gerechnet:** Ein Schatten-Akku mit dauernd eingeschaltetem Wechselrichter läuft in Viertelstunden durchgehend mit, aus den 5-Minuten-Werten von Home Assistant und den Tibber-Viertelstundenpreisen. Gezählt wird ab dem Update und **nur, solange die Steuerung an ist** (Freigabe-Schalter die ganze Viertelstunde an). Ist sie aus oder fehlen Daten, kommt nichts dazu; der Schatten übernimmt danach den gemessenen Akkustand.
- Aufgehobene Energie geht an Wochengrenzen nicht mehr verloren. Gesamt- und Wochenwert addieren sich exakt.
- Der Schatten nutzt den gemessenen Entlade-Wirkungsgrad und lernt, wie viel beim Versorgen trotzdem aus dem Netz kommt. Er rechnet sich also nicht besser als die echte Anlage.
- `sensor.<Präfix>_ersparnis`: Wert = Gesamtersparnis, Attribut `week_eur` = diese Woche, dazu letzte Woche, gezählte Stunden, Modellabweichung. Die Übersicht zeigt Gesamt und Woche.
- Die Wochenbilanz nennt den Zähler. Die bisherige Summe der Wochenbilanzen entfällt.

## 0.11.0
- **Gemessene Ersparnis** als Sensor `sensor.<Präfix>_ersparnis` (EUR): die Summe der Wochenbilanzen aller vollen Wochen gegenüber „Wechselrichter dauernd an, nie Netzladen“. In den Attributen stehen der Wert inklusive Akkustand, die letzte Woche und alle Wochen einzeln. Die Übersicht zeigt ihn als Kachel. Er wird mit jedem Lauf neu geschrieben, wie der Bericht-Sensor.
- Knopf **„Wochenbilanz rechnen“** auf der Übersicht. Damit lässt sich eine fehlgeschlagene Bilanz nachholen, etwa nach dem Austausch eines Zählers. Das Protokoll nennt solche Läufe „Wochenbilanz“.
- **Zeitlimit für Läufe** (Plan und Nachplanung 15 Minuten, Wochenbilanz 10 Minuten). Ein hängender Lauf wird beendet und als fehlgeschlagen protokolliert, mit der Ausgabe bis dahin. Vorher blockierte er alle folgenden Läufe, bis das Add-on neu gestartet wurde.

## 0.10.0
- **Dashboard-Karte** im Add-on: die Tibber-Prices-Preiskurve mit Akku-Linie (gemessen und geplant), Phasenplan, Kacheln für Akku, PV, Wechselrichter, Netz und Bezug heute, dazu wahlweise Uhr mit Preiszeiträumen, Vollbild für ein Display und Nachtmodus. „Karte einrichten“ in den Einstellungen legt sie als Dashboard-Ressource an (oder übernimmt eine frühere Kopie) und trägt die Helfer, den Akku und die Kapazität ein; danach hält das Add-on genau diese Ressource bei Updates und Einstellungsänderungen aktuell. Dashboards ändert es nicht.

## 0.9.3
- Der Bericht-Sensor (`sensor.<Präfix>_bericht`) trägt im Attribut `soc_plan` den geplanten Akkustand des zuletzt bestätigt veröffentlichten Plans (kWh am Ende jedes Intervalls), etwa für eine Akku-Linie im Dashboard. Ein nicht veröffentlichter Plan ändert es nicht.

## 0.9.2
- Bericht: Die PV-Prognose für heute ist nur der Rest ab Berichtszeit und wird so gekennzeichnet; zusätzlich steht die heute bisher gemessene PV drin. Vorher las sich abends „0,0 kWh“ wie ein Tageswert.

## 0.9.1
- „Steuerung einrichten“ bricht ab, wenn nicht geprüft werden kann, ob schon eine Steuerung existiert, und ist ausgegraut, wenn das Add-on keine Automationen anlegen darf.

## 0.9.0
- „Steuerung einrichten“ in den Einstellungen: legt den Blueprint und die Automation „Hausakku-Planer Steuerung“ in Home Assistant an (nach Bestätigung; nur mit eingeschaltetem Veröffentlichen und zugeordneten Schaltern; nie, wenn schon eine Steuerung diese Helfer benutzt). Die Freigabe bleibt aus, es wird nichts geschaltet.
- Der Blueprint liegt jetzt im Add-on selbst (`hausakku_planer/app/blueprint/steuerung.yaml`), eine Kopie für Add-on und Import.

## 0.8.0
- Die Add-on-Option „Betriebsstufe“ entfällt. Veröffentlichen wird nur noch in der Oberfläche (Einstellungen) geschaltet. Neue Installationen starten mit „aus“.

## 0.7.2
- Beim Start wird eine in der Add-on-Option gewählte Veröffentlichung einmalig als Einstellung übernommen. Die Einstellungsseite meldet, ob der Schalter gespeichert ist.

## 0.7.1
- „Schätzen“ ermittelt nur Kapazität und Ladeleistung; die Wechselrichter-Leistung ist nicht aus der Messung ableitbar (Ausgang folgt dem Hausverbrauch).
- „Vorschläge einsetzen“ sagt, wenn das Energie-Dashboard oder die Geräteliste nicht lesbar war.

## 0.7.0
- Einfachere Einrichtung: „Vorschläge einsetzen“ füllt leere Felder aus dem Energie-Dashboard, aus Sensoren am selben Gerät wie die Schalter und nach Namen vor (nichts wird überschrieben oder gespeichert).
- „Schätzen“ ermittelt Akku-Kapazität, Ladeleistung und Wechselrichter-Leistung aus den letzten 28 Tagen Statistik.
- Veröffentlichen ist ein Schalter in den Einstellungen statt einer Add-on-Option (kein Neustart nötig). Die alte Option gilt nur noch, solange der Schalter nie gespeichert wurde.
- Checkliste auf der Übersicht mit dem nächsten Schritt: Entitäten, erster Plan, Veröffentlichen, Steuerung (erkennt die Blueprint-Automation), Freigabe.

## 0.6.1
- Das Umschalten auf die Helfer eines anderen Planers ist nicht mehr in der Oberfläche einstellbar; ein bestehender Wert bleibt beim Speichern erhalten.

## 0.6.0
- **Blueprint „Hausakku-Planer Steuerung“** (`blueprints/automation/hausakku_planer/steuerung.yaml`): führt den Plan sicher aus, ohne eigenen Wächter-Sensor. Freigabe, Ablaufdatum und Datumsbindung, bestätigtes Aus mit Totzeit, Schaltsperre, Reserve mit Hysterese, Ladeziel, optionaler Batterie-Schutz (Spannung, Temperaturen, BMS-Herzschlag, Lade- und Entlade-Freigabe, externe Sperre). Mit 56 Simulationstests und gegen die echte Home-Assistant-Template-Engine geprüft.
- Das Add-on legt ab „Plan veröffentlichen“ auch die Freigabe (immer aus), den Übernahme-Marker und die Schaltsperre an; die Einstellungsseite zeigt, welche Werte im Blueprint zu wählen sind, samt Import-Link.
- Nennspannung des Akkus einstellbar (nur für die Wirkungsgrad-Messung); ohne Angabe keine Spannungsumrechnung.
- Die Betriebsstufe `control` entfällt: Das Add-on schaltet nie selbst, das übernimmt der Blueprint.
- Icon und Logo; ausführliche Dokumentation (Einrichtung, Sicherungen, Fehlersuche), README im Repository.

## 0.5.6
- Wochenbilanz-Fehlertext nennt Umfang des Preisarchivs und Kalibrierung.

## 0.5.5
- Wochenbilanz nennt bei zu wenigen vollständigen Stunden die Gründe (Zählung fehlender Preise und Messwerte).

## 0.5.4
- Wochenbilanz rechnet mit dem letzten lückenlosen Block aus Stunden mit Preis und vollständigen Messwerten (mindestens 24 Stunden), statt abzubrechen, wenn das Preisarchiv noch nicht die ganze Woche abdeckt. Der Zeitraum steht im Bericht.

## 0.5.3
- Wochenbilanz meldet bei einem Fehler die Fundstelle (Datei:Zeile).

## 0.5.2
- Fix: Zeitplan-Update schickt den vorhandenen Namen mit (Home Assistant verlangt ihn); 0.5.1 brach damit die Veröffentlichung ab.

## 0.5.1
- Bericht-Sensor enthält den vollständigen Bericht (vorher fehlte der Anfang).
- Beim Aktualisieren eines Zeitplan-Helfers bleibt sein Anzeigename erhalten; neue Helfer bekommen einen lesbaren Namen.
- Eine vorhandene Steuerung wird am Freigabe-Schalter erkannt; der Bericht behauptet nicht mehr „Schaltautomation nicht installiert“.

## 0.5.0
- Bericht-Sensor `sensor.<Präfix>_bericht`: nach jedem Lauf (Hauptlauf, Nachplanung, Wochenbilanz) liegt der Bericht samt Faktenblock als Attribut in Home Assistant, damit ein Assistent ihn lesen und zusammenfassen kann, ohne die Add-on-Schnittstelle zu brauchen.
- Wochenbilanz läuft montags 08:00 im Add-on.
- „Helfer übernehmen“: für den Umstieg von einem bestehenden Planer mit den Namen `hausakku_*` (Präfix `hausakku` ist nur damit erlaubt).

## 0.4.0
- Eigene Helfer mit einstellbarem Präfix (Standard `hap`, also `schedule.hap_netzladen`, `input_number.hap_ziel_soc` usw.). Die Stufe „Plan veröffentlichen“ schreibt nur dorthin.
- Präfixe, die mit `hausakku` beginnen, sind gesperrt, damit Helfer eines anderen Planers mit diesen Namen nie überschrieben werden.
- Der Freigabe-Schalter wird ebenfalls aus dem Präfix abgeleitet.

## 0.3.0
- Preisquelle wählbar: Tibber, ein Sensor in Home Assistant mit Preisliste (Nordpool, EPEX Spot und ähnliche) oder Börsenpreis (energy-charts) mit Aufschlag und MwSt.
- Stundenpreise werden auf Viertelstunden erweitert, Einheiten (EUR/kWh, ct/kWh, EUR/MWh) werden erkannt.
- „Preise prüfen“ in den Einstellungen zeigt, was der Planer sieht (Zeitraum, Preisspanne, aktueller Preis, Lücken).
- Mehrere Tibber-Zuhause: Auswahl in den Einstellungen statt Abbruch.
- Börsenpreis-Cache pro Gebotszone.

## 0.2.3
- „Jetzt rechnen“ startet den Lauf im Hintergrund; die Oberfläche zeigt den Fortschritt, kein Zeitlimit mehr bei langen Läufen.
- Berichtstexte ohne Annahmen eines einzelnen Haushalts (kein „Tesla“, keine festen Akku- und WR-Angaben).
- Fahrzeug-Ladefenster: Der Bericht behauptet nur dann einen Eintrag in HA, wenn wirklich einer geschrieben wurde; ohne eingerichteten Helfer wird nichts versucht.

## 0.2.2
- Einstellungen: Lade- und WR-Leistung sowie Preisuntergrenze.
- Entitätsvorschläge besser sortiert (wichtige Stichworte zuerst, nicht verfügbare ans Ende).

## 0.2.1
- Docker-Build repariert: Basis-Image über build.yaml (das bisher genutzte Image existiert nicht).
- Standardwerte-Datei umbenannt, damit Supervisor sie nicht als Add-on-Konfiguration liest.

## 0.2.0
- Native Home-Assistant-Anbindung (REST/WebSocket), kein MCP mehr.
- Entitäten über Einstellungen zugeordnet statt fest verdrahtet.
- Scheduler und Laufprotokoll.
- Weboberfläche (Ingress): Übersicht, Plan mit Diagrammen, Protokoll, Einstellungen mit Prüfung der Entitäten.

## 0.1.0
- Gerüst, noch ohne Funktion.
