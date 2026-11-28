# Plan: Lichtregie 2 – „Liedkarte“ (experimentell)

Stand 28.11.2026, Basis 0.9.28 (stabil). Ziel: Die Show weiß, wo im Lied Intro, Strophe, Refrain/Drop, Break und
Outro liegen, statt sie aus Phrasen und Pegel zu schätzen.

## Entscheidungen

- **Schalter im selben Add-on** (kein zweites Add-on: zwei Art-Net-Sender und AirPlay-Empfänger gehen nicht):
  Einstellung `erkennung` = `bewaehrt` (Standard) | `liedkarte` (Test). Jederzeit zurück, alles andere bleibt.
- **Rechnet auf dem Pi.** All-In-One (allin1) geprüft und verworfen: Add-on ist Alpine (kein PyTorch), NATTEN nur
  als Quellcode (keine ARM-Pakete), allin1 seit 10/2023 ohne Pflege, Demucs auf dem Pi-Prozessor mehrere Minuten
  pro Lied. Stattdessen eigene, leichte Strukturanalyse in numpy (wie beatthis.py).
- Ergebnis gilt ab dem **zweiten Abspielen** (beim ersten wird gelernt), wie das Taktraster (raster.py, 0.9.26).

- **Prüfer am Mac (optional):** SongFormer (ASLP-lab, 2025, aktiv gepflegt, Abschnitte mit Zeitpunkten) auf dem Mac
  (M5 Pro, 64 GB) für einige bekannte Lieder laufen lassen und die Liedkarte daran messen. Vorher Größe und
  Lauffähigkeit auf Apple Silicon prüfen.
- **MOSS-Music** (OpenMOSS, ~9B, 2026): vorerst verworfen. Liefert laut Doku keine bestätigten Zeitpunkte für
  Abschnitte (nur Beschreibung), offiziell nur CUDA, keine Grenzgenauigkeit gemessen. Wieder ansehen, wenn es
  Zeitpunkte und eine kleinere Variante gibt.

## Stand 0.10.0 (28.11.2026)

Schritte 1–7 gebaut: `app/liedkarte.py`, Schalter `liedkarte` (bool statt `erkennung`), Show (`show._look_map`),
Oberfläche, `dev/test_liedkarte.py`, `dev/liedkarte_datei.py`. Abweichungen vom Plan:
- Kein Ton-Mitschnitt: die Analyse gibt ihr Spektrum je Hop ab, gespeichert werden nur Merkmale (spart FFT und RAM).
- Grenzen nicht fest auf 4/8 Takte: echte Lieder haben Teile von 18 oder 34 Takten (Another World). Grenzen an den
  Spitzen der Neuheit, mindestens 4 Takte lang.
- Refrain relativ zum Lied (höchstens 50 % nach Lautstärke, dazu Wiederholungen), sonst ist bei laut gemasterten
  Liedern alles Refrain.
Gegenprobe am Mac mit 5 Liedern: EDM (Break/Drop) plausibel, gleichmäßig laute Lieder (The Night) unsicher.
Offen: Schritt 8 (SongFormer) und 9 (am Gerät hören).

## Schritte

1. **Mitschnitt je Lied** (audio.py/neues `liedkarte.py`): Ton des laufenden Liedes mit AirPlay-Position mitschreiben
   (mono, 11 kHz reicht, ~10 MB für 4 min), bei Liedwechsel/Ende abschließen, nur wenn das Lied zu ≥ 80 % lief
   und kein Spulen. Danach verwerfen.
2. **Merkmale je Takt** (Raster aus raster.py + Beat-This-Schläge): Energie (RMS, Bass), Klangfarbe (MFCC-artig,
   Mel-Bänder), Harmonie (Chroma). numpy, im Hintergrund mit niedriger Priorität.
3. **Struktur:** Selbstähnlichkeitsmatrix über Takte → Neuheitskurve (Foote) → Grenzen an Phrasen (8/16 Takte)
   einrasten → Abschnitte gruppieren (ähnliche = gleicher Buchstabe A/B/C…). Benennen: oft wiederholt + laut =
   Refrain/Drop, leise/ohne Bass = Break, Anfang = Intro, Ende = Outro, Rest = Strophe; Aufbau vor lautem Teil.
4. **Speichern** je „Interpret|Titel“ in `liedkarte.json`: Abschnitte mit Start/Ende (Schlag und Sekunde), Name,
   Gruppe, Energie. Rechenzeit und Ergebnis ins Log.
5. **Show nutzt die Karte** (show.look): mit `erkennung = liedkarte` und vorhandener Karte kommen `teil` und
   Phrasenwechsel aus der Karte; Live-Drop/Break aus dem Audio bleiben als Sicherheit (Karte falsch → Live gewinnt).
6. **Oberfläche:** Schalter unter Feinabstimmung, Anzeige der Liedkarte (Balken mit Abschnitten, aktueller Punkt),
   „Karte neu lernen“ je Lied.
7. **Tests:** synthetisches Lied (Intro–Strophe–Refrain–Break–Refrain–Outro) → erwartete Grenzen/Namen; Aufnahmen
   aus `~/Downloads` als Gegenprobe am Mac (`dev/nachspielen.py`).
8. **SongFormer als Vergleich** (Mac, optional): gleiche Lieder, Grenzen und Namen gegenüberstellen.
9. **Am Gerät prüfen:** einige bekannte Lieder zweimal spielen, Karte im Log/Anzeige gegen Gehör vergleichen.

## Offen / Risiken

- Qualität der Benennung (Refrain vs. Strophe) ist unsicher; ehrlich messen, nicht schönreden.
- Pi-Last: Analyse nur am Liedende, niedrige Priorität, Zeit messen.
- Lieder mit Tempowechsel: Raster ungültig → keine Karte.
