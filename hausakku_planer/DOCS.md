# Hausakku-Planer

Plant für einen Heimspeicher mit dynamischem Stromtarif, **wann er aus dem Netz laden, Energie aufheben oder das Haus versorgen soll**. Grundlage sind die Börsen- oder Tibber-Preise der nächsten ein bis zwei Tage, die PV-Prognose und dein gelernter Verbrauch. Daraus entsteht ein Plan, den eine Home-Assistant-Automation ausführt.

> **Wichtig:** Die Berechnung ist eine Simulation. Es gibt keine Garantie für Ersparnisse, und die Steuerung ersetzt weder ein BMS noch elektrische Schutzeinrichtungen. Nutzung auf eigene Verantwortung. Lass „Veröffentlichen“ zunächst aus und beobachte den Plan.

## Was du brauchst

- Einen Speicher, dessen **Netzladegerät** und **Wechselrichter** je über einen Schalter in Home Assistant (`switch`) ein- und ausgeschaltet werden können. Das Modell kennt drei Zustände: Netzladen (Ladegerät an, Wechselrichter aus), Aufheben (beide aus, PV lädt weiter) und Versorgen (Wechselrichter an).
- Einen **dynamischen Stromtarif**: die Tibber-Integration, einen Sensor mit Preisliste im Attribut (Nordpool, EPEX Spot und ähnliche) oder den Börsenpreis von energy-charts mit Aufschlag und MwSt. Preise im 15- oder 60-Minuten-Raster.
- **kWh-Zähler** mit Langzeitstatistik (`state_class` `total` oder `total_increasing`) für Netzbezug, Einspeisung, PV, Wechselrichter-Ausgang und Netzladegerät.
- Den **Akku-Ladestand** in Prozent.
- Mindestens ein paar Tage Statistik, besser 28 Tage, damit der Verbrauch gelernt werden kann.

Die Zeitzone ist fest Europa/Berlin. Preiszonen außerhalb von Mitteleuropa sind ungetestet.

## Einrichtung

Auf der Übersicht zeigt eine **Checkliste** den nächsten Schritt. Die Schritte im Einzelnen:

1. **Add-on installieren und starten.** Unter Einstellungen → Add-ons → Add-on-Store → ⋮ → Repositories die Adresse `https://github.com/bjoe10/HA_Addon` hinzufügen, „Hausakku-Planer“ installieren, starten und „In Seitenleiste anzeigen“ aktivieren.
2. **„Hausakku“ in der Seitenleiste öffnen → Einstellungen → „Vorschläge einsetzen“.** Das Add-on füllt leere Felder aus dem Energie-Dashboard (Netzbezug, Einspeisung, PV), aus den Sensoren am selben Gerät wie deine Schalter und nach Namen vor. Du prüfst die Vorschläge, ergänzt den Rest (die zwei Schalter und der Akku-Ladestand sind Pflicht) und kontrollierst die Felder mit **Prüfen**: Der Zähler muss existieren, die richtige Einheit haben und genug Statistik liefern.
3. **Standort, Akku-Kapazität und Leistungen.** Mit **Schätzen** trägt das Add-on Kapazität und Ladeleistung aus den letzten 28 Tagen ein (wenn die Zähler gespeichert sind). Bitte kurz gegen das Typenschild prüfen. Die maximale Wechselrichter-Leistung trägst du nach dem Typenschild selbst ein, denn die gemessene Ausgangsleistung hängt vom Hausverbrauch ab. Der Standort (auf ca. 1 km gerundet) macht die PV-Schätzung genauer.
4. **Strompreis wählen** und mit **Preise prüfen** kontrollieren. Der Plan nutzt nur bekannte Preise, die für morgen liegen meist ab dem frühen Nachmittag vor.
5. **Speichern und „Jetzt rechnen“.** Der erste Lauf braucht etwa eine Minute. Danach rechnet das Add-on selbst: 14:15 und 20:15 ein Hauptlauf, stündlich um :45 eine stille Nachplanung, montags 08:00 die Wochenbilanz.
6. **Plan beobachten.** Unter „Plan“ siehst du Preise, Modus-Bänder, Akkustand und zu jedem Fenster eine Begründung in einem Satz. Mehrere Tage reichen, um zu sehen, ob die Entscheidungen zu deinem Haus passen.
7. **Veröffentlichen** (Einstellungen), dann **Steuerung einrichten** (Blueprint, siehe unten).

## Veröffentlichen

Der Schalter **„In Home Assistant veröffentlichen“** (Einstellungen) bestimmt, ob das Add-on etwas in Home Assistant schreibt:

| Schalter | Wirkung |
|---|---|
| **Aus** (Standard) | Das Add-on rechnet und zeigt den Plan. Es schreibt **nichts** in Home Assistant. |
| **An** | Es legt eigene Helfer an (siehe unten) und schreibt den Plan hinein. Es schaltet nichts. |

**Das Add-on schaltet in keiner Stellung selbst Geräte.** Das macht eine Automation aus dem Blueprint (nächster Abschnitt). Fällt das Add-on aus, läuft der zuletzt veröffentlichte Plan bis zu seinem Ablaufzeitpunkt weiter, danach greift der sichere Rückfall (nur Wechselrichter, kein Netzladen).

### Eigene Helfer

Mit eingeschaltetem „Veröffentlichen“ legt das Add-on diese Helfer an, mit dem Präfix aus Einstellungen → Eigene Helfer (Standard `hap`):

| Helfer | Zweck |
|---|---|
| `schedule.hap_netzladen` und `schedule.hap_entladen` | Fenster für Netzladen und Versorgen, tagesgenau mit `plan_date` |
| `input_datetime.hap_plan_gueltig_bis` | Ablaufzeitpunkt des Plans |
| `input_number.hap_ziel_soc` | Ladeziel in % |
| `input_text.hap_plan_status` | Kurzstatus |
| `input_boolean.hap_planer_freigabe` | **Freigabe**, immer aus beim Anlegen, wird vom Add-on nie eingeschaltet |
| `input_boolean.hap_regler_uebernommen` | Merker der Steuerung |
| `timer.hap_schaltsperre` | Schaltsperre |
| `sensor.hap_bericht` | Bericht und Faktenblock der letzten Läufe (für Zusammenfassungen); im Attribut `soc_plan` der geplante Akkustand des veröffentlichten Plans (Start, Minuten und kWh je Intervallende) |
| `sensor.hap_ersparnis` | Ersparnis durch die Steuerung in EUR seit Zählbeginn (siehe „Ersparnis“); Attribute: `week_eur` diese Woche, `last_week_eur`, gezählte Stunden, Modellabweichung |

Das Add-on schreibt nur in diese Helfer, in eine eigene Benachrichtigung „Hausakku-Planer“ (siehe Fehlersuche), an das gewählte Handy (nur Text) und, wenn du es auslöst, in die Ressource der Dashboard-Karte (siehe unten). Gerätezustände oder Schalter fasst es nicht an.

## Steuerung: der Blueprint

Der Blueprint **„Hausakku-Planer Steuerung“** führt den Plan aus. Er schaltet Ladegerät und Wechselrichter nach den Zeitplänen, mit diesen Sicherungen:

- Solange die **Freigabe aus** ist, wird nichts geschaltet.
- Der Plan wirkt nur bis zu seinem Ablaufzeitpunkt und nur an dem Tag, für den er eingetragen ist.
- Ladegerät und Wechselrichter laufen **nie gleichzeitig**: Vor dem Einschalten wird das Gegenstück bestätigt ausgeschaltet, 2 Sekunden gewartet und alles noch einmal geprüft.
- **Schutzstopps und Ladeende** schalten sofort ab, ein erneutes Einschalten wartet die **Schaltsperre** (Standard 5 Minuten) ab.
- Reserve (Standard: unter 10 % nicht mehr entladen, wieder ab 12 %), Obergrenze fürs Netzladen (Standard 90 %).
- Unbekannte, nicht numerische oder unplausible Werte schalten beide Geräte ab.
- Optional, wenn du die Sensoren zuordnest: Spannung, Temperaturen, BMS online und Herzschlag, Lade- und Entlade-Freigabe des BMS, eine externe Entladesperre.

### Einrichten

1. In **Einstellungen → Steuerung** auf **„Steuerung einrichten“** klicken (dafür muss „Veröffentlichen“ an und gespeichert sein, und die zwei Schalter und der Akku-Ladestand müssen eingetragen sein). Das Add-on legt den Blueprint und die Automation „Hausakku-Planer Steuerung“ an. **Die Freigabe bleibt aus**, es wird nichts geschaltet. Wer es lieber von Hand macht: unter „Von Hand einrichten“ steht der Import-Link und die Liste der Werte, die man im Blueprint wählt.
2. In Home Assistant die Automation öffnen und die optionalen Schutzwerte ausfüllen (siehe nächster Schritt). Die Einstellungsseite des Add-ons zeigt dir, welche Entitäten das Add-on für Zeitpläne, Ablaufdatum und Helfer benutzt.
3. Unter „Batterie-Schutz“ die Sensoren zuordnen, soweit du sie hast (Spannung, Temperaturen, BMS). Je mehr, desto besser der Schutz.
4. Automation speichern. Erst **nach ein paar Tagen Beobachten** den Schalter `input_boolean.<Präfix>_planer_freigabe` einschalten, und die ersten Schaltungen selbst begleiten.
5. Zum Stoppen: Freigabe aus. Die Steuerung gibt dann nur Geräte frei, die sie vorher selbst übernommen hatte.

**Bekannte Grenzen:** Spannungs-, Temperatur- und BMS-Schutz greifen innerhalb einer Minute (Minutenlauf), nicht in derselben Sekunde. Das BMS muss seine Schutzfunktionen selbst übernehmen. Hybridwechselrichter mit Betriebsmodus statt Schaltern werden nicht unterstützt.

## Dashboard-Karte

Das Add-on bringt eine Karte fürs Dashboard mit: die Preiskurve der Integration **Tibber Prices** (HACS) mit deinem Akku, dem veröffentlichten Plan, Leistungen, Netzbezug und auf Wunsch einer Uhr. Gedacht auch als Daueranzeige, etwa auf einem Nest Hub.

- **Akku-Linie im Diagramm:** gemessener Inhalt in kWh (durchgezogen) und der geplante Verlauf des veröffentlichten Plans (gestrichelt, aus dem Attribut `soc_plan` des Bericht-Sensors).
- **Phasenplan** unter dem Diagramm: Halten, Netzladen und Versorgen, zeitlich passend zur Preiskurve.
- **Kacheln** für Akku, PV, Wechselrichter, Netz und den Bezug heute. Eine Kachel erscheint nur, wenn ihre Entität eingetragen ist.
- **Uhr** mit Datum und dem nächsten günstigen und teuren Zeitraum der Tibber-Prices-Integration.

**Einrichten:** Einstellungen → Dashboard-Karte → **„Karte einrichten“** (dafür muss „Veröffentlichen“ an sein). Das Add-on legt die Karte als Dashboard-Ressource an und trägt seine Helfer, den Akku-Ladestand, den Akku-Inhalt und die Kapazität ein. Nach einem Add-on-Update oder einer Änderung dieser Einstellungen hält es genau diese Ressource aktuell. Andere Ressourcen und die Dashboards selbst ändert es nicht. Danach im Dashboard „Karte hinzufügen“ → „Manuell“:

```yaml
type: custom:tibber-prices-battery-chart-card
device_id: <Gerät der Tibber-Prices-Integration>   # steht in den Einstellungen unter „Karte ins Dashboard einfügen“
views: [outlook]
```

Weitere Optionen, alle freiwillig:

| Option | Wirkung |
|---|---|
| `battery_power_entity`, `pv_power_entity`, `inverter_power_entity`, `charger_power_entity` | Leistungs-Sensoren in W. Aus Ladegerät, Wechselrichter und PV leitet die Karte die Richtung des Akkus ab (Laden ↑, Entladen ↓). |
| `grid_import_entity`, `grid_export_entity` | Netzbezug und Einspeisung in W (z. B. Tibber Pulse) |
| `grid_today_entity`, `grid_cost_entity`, `meter_entity` | Bezug heute (kWh), Kosten heute, Zählerstand |
| `mode_entity`, `strategy_entity` | eigene Sensoren für den wirksamen Regelmodus und die Planempfehlung, falls vorhanden |
| `clock: true` | Uhr mit Datum und Preiszeiträumen im Kopf |
| `kiosk: true` | randlos und bildschirmhoch, für eine Panel-Ansicht auf einem Display |
| `night_mode: true` | dunkel zwischen Sonnenunter- und Sonnenaufgang |
| `soc_line: false` | ohne Akku-Linie |
| `reserve_percent` | Reserve-Markierung im Akkubalken (Standard 10 %) |

Alles andere geht an die Tibber-Prices-Karte, etwa `all_views: {resolution: quarter_hour}` gegen den Umschalter 15 min / 60 min. Für ein Display: eine eigene Dashboard-Ansicht vom Typ **Panel** mit nur dieser Karte und `clock`, `kiosk` und `night_mode`.

## Preisquellen

- **Tibber:** Dienst `tibber.get_prices` der HA-Integration. Bei mehreren Zuhause eines wählen.
- **Sensor in Home Assistant:** Ein Sensor mit Preisliste im Attribut (Nordpool, EPEX Spot, …). Das Add-on erkennt die Listen und die Einheit (EUR/kWh, ct/kWh, EUR/MWh). Aufschlag (ct netto) und MwSt. kannst du ergänzen.
- **Börsenpreis:** Day-ahead-Preis von energy-charts je Gebotszone (Standard DE-LU), plus Aufschlag und MwSt.

Stundenpreise werden auf Viertelstunden erweitert. Raster mit 30 Minuten werden abgelehnt. Lücken füllt das Add-on nie: Ohne bekannte Preise gibt es keine Schaltfenster.

## Bericht-Sensor und Zusammenfassungen

Mit eingeschaltetem „Veröffentlichen“ liegt nach jedem Lauf ein Bericht in `sensor.<Präfix>_bericht` (Attribute `main`, `replan`, `weekly`). Ein Assistent oder eine andere Automation kann ihn lesen und zusammenfassen, ohne selbst etwas zu rechnen. Der Sensor wird mit dem nächsten Lauf neu geschrieben, wenn Home Assistant neu startet.

## Wochenbilanz

Montags 08:00 rechnet das Add-on nach, was die Steuerung in der letzten Woche tatsächlich gebracht hat, gemessen an deinen Zählern und den Preisen, im Vergleich zu „Wechselrichter dauernd an“. Sie braucht Preise für die ganze Woche. Auf einer neuen Installation entsteht der Preisverlauf erst nach und nach, die Bilanz deckt dann den Zeitraum ab, für den es lückenlose Daten gibt (mindestens 24 Stunden).

Sie braucht außerdem für jede Stunde einen Wert aller Zähler, auch der Fahrzeug-Zähler. Fehlen am Ende der Woche Stunden, etwa weil ein Zähler ausgefallen ist, bricht sie ab und nennt den Zähler. Nach dem Austausch des Zählers in den Einstellungen holt **„Wochenbilanz rechnen“** auf der Übersicht sie nach.

## Vorsicht bei unsicheren Preisen

Schaltfenster gibt es nur für bekannte Preise. Was der Akku am Ende dieses Zeitraums noch enthält, bewertet der Planer aber mit **geschätzten** Preisen der Folgetage, und daraus kann sich Aufheben oder Netzladen ergeben. Zwei Einstellungen halten das im Zaum:

- **Mindestmarge Netzladen** (Standard 5 ct/kWh): Geladen wird nur, wenn jede geladene kWh später mindestens so viel mehr einbringt, als sie samt Lade- und Entladeverlusten gekostet hat. Beispiel bei 74 % Wirkungsgrad: Laden zu 30 ct lohnt rechnerisch ab 40,5 ct, mit Marge erst ab 45,5 ct.
- **Abschlag auf geschätzte Preise** (Standard 10 %): Energie für Tage ohne bekannte Preise zählt um diesen Anteil weniger. So nutzt der Planer den Akku eher im bekannten Zeitraum, wenn der Vorteil des Wartens klein ist.

Höhere Werte machen den Planer zurückhaltender, 0 schaltet die jeweilige Vorsicht ab.

### Wie die Folgetage geschätzt werden

Der Planer nimmt den typischen Tagesverlauf der letzten 28 Tage und ein Preisniveau, das vom letzten bekannten Tag zum Mittel der letzten 56 Tage zurückläuft, mit Wochentagseffekt. **Feiertage** zählen dabei wie Sonntage (Heiligabend, Silvester, Fronleichnam und Allerheiligen wie Samstage).

Dazu kommt eine **Wetterkorrektur**. Wind bestimmt den Börsenpreis am stärksten, im Winter fast allein, viel Sonne drückt ihn ebenfalls. Das Add-on holt dafür im Hauptlauf die Wind- und Strahlungsprognose von Open-Meteo für acht feste Punkte von der Nordsee bis Mitteldeutschland. Aus dem letzten Jahr lernt es, wie stark Wind und Sonne das Tagesniveau verschieben. Die Korrektur gilt nur, wenn sie auf den letzten 60 Tagen, die beim Lernen außen vor bleiben, besser lag als die Schätzung ohne Wetter. Der Bericht nennt die Korrektur je Tag, die Wochenbilanz den Fehler beider Schätzungen. Klappt der Abruf mehr als 2 Tage lang nicht, meldet sich das Add-on in Home Assistant.

Zusätzlich beobachtet das Add-on, wie sicher sich die Wettermodelle sind (Streuung der 51 Ensemble-Läufe von ECMWF). Erst wenn sich nach mindestens vier Wochen zeigt, dass unsichere Tage größere Preisfehler hatten, richtet es den Abschlag auf geschätzte Preise danach aus: mehr Abschlag, wenn die Modelle uneins sind, weniger, wenn sie sich einig sind. Ohne diesen Nachweis bleibt der eingestellte Abschlag.

Im Rückblick (September 2024 bis November 2026, mit den damals bekannten Prognosen) sank der mittlere Fehler je Stunde von 3,7 auf 3,2 ct, im Winter von 4,0 auf 3,1 ct. Schaltfenster gibt es weiterhin nur für bekannte Preise.

## Ersparnis

Die Ersparnis vergleicht deine Anlage mit derselben Anlage, deren Wechselrichter dauernd an ist und die nie aus dem Netz lädt. Diese Vergleichsanlage ist ein **Schatten-Akku**, den das Add-on in Viertelstunden mitlaufen lässt: gleicher Verbrauch, gleiche PV, gleiche Tibber-Viertelstundenpreise, gemessen aus den 5-Minuten-Werten von Home Assistant. Fortgeschrieben wird bei jedem Lauf, also stündlich.

- **Gezählt wird nur, solange die Steuerung an ist**, das heißt der Freigabe-Schalter die ganze Viertelstunde an war. Ist sie aus, kommt nichts dazu. Beim Wiedereinschalten startet der Schatten mit dem gemessenen Akkustand.
- **Ersparnis gesamt** = Kosten des Schattens − deine Kosten + der Unterschied im Akkuinhalt, vorsichtig bewertet (niedrigster Preis der letzten 7 Tage × Entlade-Wirkungsgrad). Weil der Schatten durchgehend läuft, geht für teure Stunden aufgehobene Energie an Tages- und Wochengrenzen nicht verloren.
- **Diese Woche** ist der Zuwachs seit Montag 00:00. Die Wochen addieren sich genau zum Gesamtwert.
- Damit der Schatten nicht besser rechnet als die Wirklichkeit, nutzt er den gemessenen Entlade-Wirkungsgrad (ab 20 sauberen Entladestunden) und lernt, wie viel des Verbrauchs beim Versorgen trotzdem aus dem Netz kommt. Mit dem Akku-Entladezähler (DC) misst das Add-on außerdem den Eigenverbrauch des Wechselrichters; den zahlt die Vergleichsanlage, weil ihr Wechselrichter dauernd an ist.
- Als Gütemaß rechnet das Add-on auch deine tatsächliche Fahrweise durch dasselbe Modell. `model_deviation_eur` zeigt, wie weit das Modell von deinen gemessenen Kosten abweicht.
- Fehlen Zählerwerte oder Preise, zählt die Viertelstunde nicht (`gap_hours`). War das Add-on länger als 8 Tage aus, wird die Zeit übersprungen, weil Home Assistant die 5-Minuten-Werte dann gelöscht hat.

Einzelne Tage oder Wochen mit negativer Ersparnis sind normal, wenn Energie für teurere Stunden aufgehoben wurde, die noch nicht gekommen sind.

## Fehlersuche

Mit eingeschaltetem Veröffentlichen meldet sich das Add-on mit einer Benachrichtigung in Home Assistant, wenn Planer-Läufe wiederholt scheitern, die Wochenbilanz fehlschlägt, der Plan bald abläuft ohne Nachfolger, ein Zähler bei eingeschalteter Steuerung keine Werte liefert oder Börsenpreise bzw. Wind-/Sonnenprognose seit mehr als 2 Tagen nicht abgerufen werden konnten. Sie verschwindet von selbst, wenn alles wieder läuft. Ist unter „Veröffentlichen“ ein Handy gewählt, kommt derselbe Text als Push über die Home-Assistant-App, dazu eine Meldung, wenn alles wieder läuft, und montags eine Kurzfassung der Wochenbilanz. „Prüfen“ in den Einstellungen zeigt zu jedem Zähler, wie viele der letzten 72 Stunden ohne Wert sind.

| Meldung oder Beobachtung | Ursache und Abhilfe |
|---|---|
| „Einrichtung unvollständig“ | Pflichtfelder in den Einstellungen fehlen. Die Meldung nennt sie. |
| Prüfen meldet „keine Statistik“ | Der Zähler hat keine `state_class`, oder Home Assistant kennt ihn nicht lange genug. Nur `total` und `total_increasing` zählen. |
| Plan „Schatten“ | Der Freigabe-Schalter existiert nicht oder ist aus. Das Add-on veröffentlicht trotzdem. |
| Wächter zeigt `sicher_aus` | Ein Wert ist unbekannt oder unplausibel, beide Geräte sind aus. Die Automationsspur zeigt, welche. |
| Preise fehlen | „Preise prüfen“ zeigt Zeitraum, Lücken und aktuellen Preis. Tibber liefert die Preise für morgen erst am Nachmittag. |
| Plan abgelaufen | Das Add-on läuft nicht oder hat nach dem Ablaufzeitpunkt keinen Lauf geschafft. Dann gilt der Rückfall (nur Wechselrichter). |
| Lauf „Zeitlimit überschritten“ | Ein Lauf hing und wurde beendet (Plan nach 15, Wochenbilanz nach 10 Minuten). Das Protokoll zeigt die Ausgabe bis dahin. Der nächste Lauf startet normal. |
| Wochenbilanz „Messwert fehlt: ev …“ | Ein Fahrzeug-Zähler hat Lücken. Zähler in den Einstellungen tauschen, dann „Wochenbilanz rechnen“. |

## Speicher

Das Add-on hält seine Daten in festen Grenzen. Einmal am Tag entfernt es Roh-Snapshots, die älter als 14 Tage sind, überzählige Modellversionen, überholte Vorhersage-Stände (nach 30 Tagen bleibt je Zeitpunkt der letzte) und alte Einträge der Prognose-Statistik (bewertete ein Jahr, unbewertete 90 Tage). Das Protokoll ist auf 500 Läufe begrenzt.

## Datenschutz

Das Add-on arbeitet lokal. Nach außen gehen nur die Abfragen von Open-Meteo (Strahlungsprognose mit dem gerundeten Standort; Wind und Strahlung für acht feste Punkte in Deutschland, ohne Bezug zu deinem Standort) und von energy-charts (Börsenpreise). Persönliche Daten verlassen Home Assistant nicht.

## Lokale Installation zum Testen

Ordner `hausakku_planer` auf den HA-Rechner nach `/addons/hausakku_planer` kopieren (Samba-Freigabe „addons“ oder SSH),
dann unter Einstellungen → Add-ons → Add-on-Store → ⋮ → „Nach Updates suchen“ und „Hausakku-Planer“ unter „Lokale Add-ons“ installieren.
