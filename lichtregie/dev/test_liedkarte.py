#!/usr/bin/env python3
"""Tests der Liedkarte (Lichtregie 2): Struktur eines künstlichen Liedes, Mitschnitt mit Spulen, Show nutzt die Karte."""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

os.environ["LICHTREGIE_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import liedkarte  # noqa: E402
import raster  # noqa: E402
import show  # noqa: E402

BPM = 128.0
# Intro 8 · Strophe 16 · Refrain 16 · Break 8 · Refrain 16 · Strophe 8 · Outro 8 Takte
PLAN = [("Intro", 8), ("Strophe", 16), ("Refrain", 16), ("Break", 8), ("Refrain", 16), ("Strophe", 8), ("Outro", 8)]
LOOK = {"Intro": (0, 0.3, 0.3), "Strophe": (1, 0.6, 0.8), "Refrain": (2, 1.0, 1.0), "Break": (3, 0.4, 0.05),
        "Outro": (0, 0.3, 0.4)}   # (Klang, Pegel, Bass)


KICKS = ("Strophe", "Refrain")                # Teile mit Kick auf jedem Schlag


def song(seed=1, noise=0.15, ramp=False):
    """Merkmalsbilder je 46 ms für das Lied aus PLAN: Klangfarbe und Tonart je Teil, Pegel, Bass mit Kick auf jedem
    Schlag (Strophe, Refrain), Rauschen. ramp: Pegel im Break steigt bis zum Drop (Aufbau)."""
    rng = np.random.default_rng(seed)
    timbres = rng.uniform(0.2, 2.0, (4, liedkarte.MEL.shape[0]))
    chords = rng.uniform(0.05, 1.0, (4, 12))
    frames_per_bar = 4 * 60.0 / BPM / liedkarte.FRAME_SEC
    rows = []
    for name, bars in PLAN:
        k, lev, bass = LOOK[name]
        frames = int(round(bars * frames_per_bar))
        for f in range(frames):
            lv = lev * (0.5 + 1.3 * f / frames) if ramp and name == "Break" else lev
            beat_phase = (f * liedkarte.FRAME_SEC * BPM / 60.0) % 1.0
            bs = bass * (1.6 if beat_phase < 0.1 else 0.5) if name in KICKS else bass
            mel = timbres[k] * lv * np.exp(rng.normal(0, noise, timbres.shape[1]))
            ch = chords[k] * np.exp(rng.normal(0, noise, 12))
            rows.append(np.concatenate([mel, ch, [lv * (1 + rng.normal(0, 0.05)), bs * (1 + rng.normal(0, 0.05))]]))
    return np.array(rows, dtype=np.float32)


def capture(feats, t0=1000.0, jump_at=None):
    """Mitschnitt wie am Gerät: Bilder vom Audio-Thread, Position von der Show alle 25 ms."""
    cap = liedkarte.Capture()
    dur = len(feats) * liedkarte.FRAME_SEC
    cap.tick("A|Lied", t0, 0.0, BPM, dur)
    for i, f in enumerate(feats):
        t = t0 + (i + 1) * liedkarte.FRAME_SEC
        with cap.lock:
            cap.frames.append((t, f))
        pos = t - t0
        if jump_at and pos > jump_at:
            pos += 60.0                      # gespult: 60 s übersprungen
        cap.tick("A|Lied", t, pos, BPM, dur)
    with cap.lock:
        return cap._take()


def test_structure():
    raster.save("A|Lied", BPM, 0.0)
    karte, why = liedkarte.build(capture(song()))
    assert karte, why
    got = [(s["name"], s["von"] // 4, s["bis"] // 4) for s in karte["abschnitte"]]
    want, b = [], 0
    for name, bars in PLAN:
        want.append((name if not (name == "Refrain" and want and want[-1][0] == "Break") else "Drop", b, b + bars))
        b += bars
    assert got == want, f"\n{got}\n{want}"
    g = {s["von"] // 4: s["gruppe"] for s in karte["abschnitte"]}
    assert g[24] == g[48] and g[24] != g[8], g          # beide Refrains gleiche Gruppe, Strophe anders
    assert karte["rechenzeit"] < 2.0
    kicks = {s["name"]: s["kicks"] for s in karte["abschnitte"]}
    assert kicks["Refrain"] > 0.8 and kicks["Strophe"] > 0.8 and kicks["Break"] < 0.3, kicks
    assert not any("aufbau_s" in s for s in karte["abschnitte"])
    # Aufbau: Pegel im Break steigt bis zum Drop
    karte, _ = liedkarte.build(capture(song(ramp=True)))
    brk = [s for s in karte["abschnitte"] if s["name"] == "Break"]
    assert len(brk) == 1 and "aufbau_s" in brk[0] and brk[0]["aufbau_s"] < brk[0]["bis_s"] - 4 * 4 * 60 / BPM, brk
    print("Struktur:", " · ".join(f"{n} {a}–{e}" for n, a, e in got))


def test_shift_and_seek():
    raster.save("A|Lied", BPM, 16.0)                     # Zählung beginnt bei Schlag 16: Grenzen in Sekunden gleich
    karte, why = liedkarte.build(capture(song()))
    assert karte, why
    starts = [s["von_s"] for s in karte["abschnitte"]]
    assert [s["von"] for s in karte["abschnitte"]][2] == 16 + 24 * 4
    assert abs(starts[2] - 24 * 4 * 60 / BPM) < 0.01, starts
    raster.save("A|Lied", BPM, 8.0)                      # Phrase der Zählung 2 Takte daneben: Grenzen folgen der Musik
    karte, why = liedkarte.build(capture(song()))
    assert [s["von_s"] for s in karte["abschnitte"]][:3] == [0.0, 15.0, 45.0], karte["abschnitte"]
    # gespult: nur gut die Hälfte gehört
    karte, why = liedkarte.build(capture(song(), jump_at=40.0))
    assert karte is None and "gehört" in why, why
    # kein Raster
    karte, why = liedkarte.build(dict(capture(song()), key="B|Anderes"))
    assert karte is None and "Taktraster" in why, why
    # dasselbe Lied läuft danach nochmal von vorn: das erste Abspielen wird abgeschlossen, ein neues beginnt
    cap = liedkarte.Capture()
    done = []
    liedkarte._analyze_later = done.append
    for t in range(0, 120):
        cap.tick("A|Lied", 1000.0 + t, float(t), BPM, 120.0)
    cap.tick("A|Lied", 1121.0, 0.5, BPM, 120.0)
    assert len(done) == 1 and done[0]["key"] == "A|Lied" and cap.key == "A|Lied", done
    # fertig vermessenes Lied wird nicht neu gelernt; nach „neu lernen“ wieder
    liedkarte.save("V|Fertig", {"bpm": BPM, "shift": 0.0, "abschnitte": [], "ganz": True})
    cap.tick("V|Fertig", 1200.0, 1.0, BPM, 120.0)
    assert cap.key is None and cap.skip == "V|Fertig" and len(done) == 2, (cap.key, done)
    cap.tick("V|Fertig", 1201.0, 2.0, BPM, 120.0)
    assert cap.key is None
    liedkarte.CAP = cap
    liedkarte.delete("V|Fertig")
    cap.tick("V|Fertig", 1202.0, 3.0, BPM, 120.0)
    assert cap.key == "V|Fertig"
    liedkarte.CAP = liedkarte.Capture()
    liedkarte._analyze_later = lambda c: liedkarte._analyze(c)
    print("Raster, Spulen und Wiederholung ok")


def test_show_uses_map():
    raster.save("A|Lied", BPM, 0.0)
    karte, _ = liedkarte.build(capture(song()))
    liedkarte.save("A|Lied", karte)
    secs = liedkarte.for_show("A|Lied", BPM, 0.0)
    assert secs and secs[2]["von"] == 96
    assert liedkarte.for_show("A|Lied", BPM * 1.05, 0.0) is None        # anderes Tempo: Karte gilt nicht
    assert liedkarte.for_show("A|Lied", BPM, 4.0)[2]["von"] == 100      # „1“ um einen Takt verschoben
    prof = show.profile("A|Lied", {"bpm": BPM, "energy": 0.8}, duration=80 * 4 * 60 / BPM)
    prof["karte"] = [dict(s, kicks=0.1) if s["name"] == "Strophe" else s for s in secs]   # Strophe ohne Kicks
    assert show.look(prof, 32 + 8)["tempo"] == 0.5 and show.look(prof, 32 + 8)["dim"] == "atmen"
    prof["karte"] = secs
    teil = lambda b, live=None: show.look(prof, b, live)["teil"]       # noqa: E731
    assert teil(10) == "Intro"
    assert teil(20, {"level": 0.9}) == "Intro"          # Karte: Intro, auch wenn es laut einsetzt
    assert teil(32 + 4) in ("Szene", "Motiv")             # Strophe
    assert teil(96 - 6) == "Aufbau"                      # 2 Takte vor dem Refrain
    assert teil(96) == "Höhepunkt" and teil(150) == "Höhepunkt"
    assert teil(160 + 2) == "Break"
    assert teil(160 + 2, {"level": 0.2, "break": True}) == "Break"
    secs_up = [dict(s, aufbau=168) if s["name"] == "Break" else s for s in secs]   # Aufbau ab Takt 42
    prof["karte"] = secs_up
    assert teil(164) == "Break" and teil(170) == "Aufbau" and teil(170, {"level": 0.3, "break": True}) == "Aufbau"
    st_early, st_late = show.look(prof, 169), show.look(prof, 190)
    assert st_early["tempo"] < st_late["tempo"] and st_late["dim"] == "doppel" and show.look(prof, 190.75)["strobe"]
    # Zusammenspiel: Spots sammeln sich über dem TV, Laser zählt 3-2-1, letzter halber Schlag dunkel
    near = lambda b: max(abs(a - f) for a, f in zip(show.frame(prof, b, b)[0][1]["ziel"], show.FOCUS))  # noqa: E731
    assert near(190) < near(170)
    prof["laser_role"] = "voll"
    cd = [show.laser_frame(prof, b, None, True)["shape"] for b in (189.0, 190.0, 191.0)]
    assert cd == show.L_COUNTDOWN, cd
    assert show.look(prof, 191.6)["blackout"] and show.laser_frame(prof, 191.6)["mode"] == 0
    assert show.frame(prof, 191.6, 191.6)[0][1]["hell"] == 0
    # Drop: Fächer aus der Mitte im ersten Takt, Laser groß
    assert near(192.1) < near(195.5) and show.laser_frame(prof, 192.5, None, True)["size"] == 0
    prof["karte"] = secs
    # langer Refrain (Takt 24–40 = 2 Phrasen): zweite Phrase andere Szene; dritte Phrase Wechselspiel
    assert show.look(prof, 100)["scene"] is prof["refrain"] and show.look(prof, 130)["scene"] is prof["refrain2"]
    long = [dict(s, bis=96 + 3 * 32) if s["von"] == 96 else s for s in secs if s["von"] <= 96]
    prof["karte"] = long
    assert show.look(prof, 96 + 64 + 1)["wechsel"]
    on = {int(b // 4) % 2: show.laser_frame(prof, b, None, True)["mode"] for b in (161.0, 165.0)}
    assert on[0] == 0 and on[1] != 0, on
    prof["karte"] = secs
    assert teil(192) == "Drop"
    assert teil(256 + 2) == "Atempause"                  # nach dem Refrain
    assert teil(290) == "Outro"
    assert teil(100, {"level": 0.3, "break": True}) == "Break"    # Live-Break gewinnt über die Karte
    for b in np.arange(0, 320, 0.25):                    # alle Abschnitte liefern ein vollständiges Bild
        show.frame(prof, b, b, live=None, locked=True)
    print("Show nutzt die Karte")


def test_tap():
    """Spektrum eines 440-Hz-Tons: Tonklasse A, Bilder alle 4 Hops."""
    cap = liedkarte.Capture()
    cap.tick("A|Lied", 0.0, 0.0, BPM, 100.0)
    x = np.sin(2 * np.pi * 440 * np.arange(liedkarte.N) / liedkarte.RATE) * np.hanning(liedkarte.N)
    mag = np.abs(np.fft.rfft(x))
    for i in range(8):
        cap.tap(i * 0.0116, mag, 0.3)
    assert len(cap.frames) == 2
    f = cap.frames[0][1]
    chroma = f[liedkarte.MEL.shape[0]:liedkarte.MEL.shape[0] + 12]
    assert int(np.argmax(chroma)) == 9, chroma         # A
    print("Abgriff ok")


class FakeWorker:
    """Statt Beat This: Schläge sind Klicks im Ton (0,6), die „1“ lautere Klicks (1,0)."""
    calls = 0

    def analyze(self, x, timeout=None):
        FakeWorker.calls += 1
        hit = np.flatnonzero((np.abs(x[1:]) > 0.5) & (np.abs(x[:-1]) <= 0.5)) + 1
        loud = hit[np.abs(x[hit]) > 0.9]
        return hit / liedkarte.RATE, loud / liedkarte.RATE


def test_song_grid():
    """Ganzes Lied mit (vorgetäuschtem) Beat This: halbes Tempo (68) wird zum Tanzbereich verdoppelt, die „1“
    sitzt auf Schlag 0, 4, 8 …; Stücke wie live; Ton nur aus dem Stück ohne Spulen."""
    rate, slow, dur, first = liedkarte.RATE, 68.0, 120.0, 0.5
    x = np.zeros(int(dur * rate), dtype=np.float32)
    for k in range(int((dur - first) * slow / 60)):
        i = int((first + k * 60 / slow) * rate)
        x[i:i + 20] = 1.0 if k % 4 == 0 else 0.6
    t0 = 5000.0
    blocks, n = [], 4096
    for a in range(0, len(x), n):
        y = (x[a:a + n] * 32767).astype(np.int16)
        blocks.append((y, t0 + (a + len(y)) / rate))
    cap = {"key": "G|Ganz", "duration": dur, "sound": blocks,
           "segs": [[(t0 + p, p) for p in np.arange(0, dur + 0.01, 0.25)]]}
    grid, text = liedkarte.song_grid(cap, FakeWorker())
    assert grid, text
    assert abs(grid["bpm"] - 136.0) < 0.5, grid
    want = (-first * grid["bpm"] / 60.0) % 4.0
    assert min(abs(grid["shift"] - want), 4 - abs(grid["shift"] - want)) < 0.1, (grid, want)
    assert FakeWorker.calls >= dur / liedkarte.BT_HOP - 1 and liedkarte.STATE["rechnet"] is None
    # Phrase vom letzten Abspielen bleibt (Verschiebung um ganze Takte); „1“ von Hand bleibt ganz
    raster.save("G|Ganz", grid["bpm"], grid["shift"] + 16.0)
    assert abs(liedkarte.song_grid(cap, FakeWorker())[0]["shift"] - (grid["shift"] + 16.0)) < 0.1
    raster.save("G|Ganz", grid["bpm"], 1.25, hand=True)
    g2 = liedkarte.song_grid(cap, FakeWorker())[0]
    assert g2["shift"] == 1.25 and g2["hand"]
    print(f"Ganzes Lied: {text}")


if __name__ == "__main__":
    test_song_grid()
    test_tap()
    test_structure()
    test_shift_and_seek()
    test_show_uses_map()
    print("Liedkarte: alle Tests ok")
