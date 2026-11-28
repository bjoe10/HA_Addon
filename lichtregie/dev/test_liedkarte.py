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


def song(seed=1, noise=0.15):
    """Merkmalsbilder je 46 ms für das Lied aus PLAN: Klangfarbe und Tonart je Teil, Pegel, Bass, Rauschen."""
    rng = np.random.default_rng(seed)
    timbres = rng.uniform(0.2, 2.0, (4, liedkarte.MEL.shape[0]))
    chords = rng.uniform(0.05, 1.0, (4, 12))
    frames_per_bar = 4 * 60.0 / BPM / liedkarte.FRAME_SEC
    rows = []
    for name, bars in PLAN:
        k, lev, bass = LOOK[name]
        for _ in range(int(round(bars * frames_per_bar))):
            mel = timbres[k] * lev * np.exp(rng.normal(0, noise, timbres.shape[1]))
            ch = chords[k] * np.exp(rng.normal(0, noise, 12))
            rows.append(np.concatenate([mel, ch, [lev * (1 + rng.normal(0, 0.05)), bass * (1 + rng.normal(0, 0.05))]]))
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
    print("Raster und Spulen ok")


def test_show_uses_map():
    raster.save("A|Lied", BPM, 0.0)
    karte, _ = liedkarte.build(capture(song()))
    liedkarte.save("A|Lied", karte)
    secs = liedkarte.for_show("A|Lied", BPM, 0.0)
    assert secs and secs[2]["von"] == 96
    assert liedkarte.for_show("A|Lied", BPM * 1.05, 0.0) is None        # anderes Tempo: Karte gilt nicht
    assert liedkarte.for_show("A|Lied", BPM, 4.0)[2]["von"] == 100      # „1“ um einen Takt verschoben
    prof = show.profile("A|Lied", {"bpm": BPM, "energy": 0.8}, duration=80 * 4 * 60 / BPM)
    prof["karte"] = secs
    teil = lambda b, live=None: show.look(prof, b, live)["teil"]       # noqa: E731
    assert teil(10) == "Intro"
    assert teil(20, {"level": 0.9}) == "Intro"          # Karte: Intro, auch wenn es laut einsetzt
    assert teil(32 + 4) in ("Szene", "Motiv")             # Strophe
    assert teil(96 - 6) == "Aufbau"                      # 2 Takte vor dem Refrain
    assert teil(96) == "Höhepunkt" and teil(150) == "Höhepunkt"
    assert teil(160 + 2) == "Break"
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


if __name__ == "__main__":
    test_tap()
    test_structure()
    test_shift_and_seek()
    test_show_uses_map()
    print("Liedkarte: alle Tests ok")
