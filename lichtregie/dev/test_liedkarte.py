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
    prof["karte"] = [dict(s, kicks=0.1 if s["name"] == "Strophe" else 0.3) for s in secs]   # kaum Kicks im ganzen Lied
    assert show.look(prof, 32 + 8)["dim"] != "atmen", "Lied ohne erkannte Kicks darf nicht durchgehend atmen"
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
    st_w = show.look(prof, 161.0)
    for b in (160.0, 161.0, 162.0, 163.0, 164.0, 165.0):     # Laser nur, wenn er dran ist (Takt oder Backbeat)
        assert (show.laser_frame(prof, b, None, True)["mode"] != 0) == show.laser_turn(st_w, b), b
    prof["karte"] = secs
    assert teil(192) == "Drop"
    assert teil(256 + 2) == "Atempause"                  # nach dem Refrain
    assert teil(290) == "Outro"
    assert teil(100, {"level": 0.3, "break": True}) == "Break"    # Live-Break gewinnt über die Karte
    # Spiegelkugel nur in jedem zweiten ruhigen Abschnitt (Intro, Break, Outro), nie in der Atempause
    kg = {"kopf": 1, "pan": 1, "tilt": 1, "show": 1, "gobo": 0, "zittern": 0, "farbig": False, "test": False}
    on = [show.kugel_on(prof, b, None, kg) for b in (10, 162, 300)]      # Intro, Break, Outro
    assert on[0] == on[2] != on[1], on
    assert not show.kugel_on(prof, 256 + 2, None, kg)                   # Atempause
    # Laser-Scanner im Höhepunkt (jede zweite Phrase): Strich in voller Länge, fährt über die ganze Breite/Höhe
    prof["laser_role"] = "voll"
    scan = [show.laser_frame(prof, b, None, True) for b in np.arange(224, 256, 0.25)]   # Drop, Phrase 7
    sc = [f for f in scan if f.get("scan")]
    assert sc and all(f["size"] == 0 and f["shape"] == show.L_SCAN[f["scan"]] for f in sc), sc[:2]
    # ohne Drehung steht der Strich genau; mit Drehung (manche Phrasen) läuft er durch eine ganze Runde
    still = [f for f in sc if f["rotate"] == (show.L_UP + show.L_SCAN_ROT[f["scan"]]) % show.L_TURN]
    assert still, sc[:2]
    spin = {f["rotate"] for f in sc} - {f["rotate"] for f in still}
    assert not spin or len(spin) > 20, spin
    # Farben aus dem Thema: Grund- und Akzentfarbe des Liedes (keine Mischfarben mehr im Höhepunkt)
    theme = {show.L_COLOR[show.WHEEL[prof["base"]]], show.L_COLOR[show.WHEEL[prof["accent"]]]}
    assert {f["color"] for f in scan if f["mode"]} <= theme, ({f["color"] for f in scan if f["mode"]}, theme)
    xs = [f["pos"][0] for f in sc if f["scan"] == "h"]
    ys = [f["pos"][1] for f in sc if f["scan"] == "v"]
    assert min(xs) < -0.9 and max(xs) > 0.9 and min(ys) < -0.9 and max(ys) > 0.9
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


def test_laser_programs():
    """Alle Laser-Programme liefern gültige DMX-Werte und kommen über mehrere Lieder auch vor."""
    raster.save("A|Lied", BPM, 0.0)
    karte, _ = liedkarte.build(capture(song()))
    liedkarte.save("A|Lied", karte)
    secs = liedkarte.for_show("A|Lied", BPM, 0.0)
    seen = set()
    for seed in range(12):
        for nebel in (False, True):
            prof = show.profile(f"lied{seed}", {"bpm": BPM, "energy": 0.8}, duration=80 * 4 * 60 / BPM, nebel=nebel)
            prof["laser_role"] = "voll"
            if seed % 2:
                prof["karte"] = secs
            for b in np.arange(0, 320, 0.125):
                f = show.laser_frame(prof, b, None, True)
                st = show.look(prof, b)
                if f["mode"] and st["teil"] in show.L_PROGRAMS:
                    seen.add(show.laser_program(prof, st, b))
                if not f["mode"]:
                    continue
                assert 0 <= f["shape"] <= 255 and 0 <= f["rotate"] < show.L_TURN, f
                assert 0 <= f["mirror_h"] < show.L_TURN and 0 <= f["mirror_v"] < show.L_TURN, f
                assert 0 <= f["size"] <= show.L_SIZE_MAX and 0 <= f["dots"] <= 255 and 0 <= f["color"] <= 255, f
                assert all(-1.0 <= v <= 1.0 for v in f["pos"]), f
    want = {p for pool in show.L_PROGRAMS.values() for p in pool} | set(show.L_FOG)
    assert want - seen <= {"folgen"}, want - seen          # „folgen“ nur bei Wand-Szenen
    print(f"Laser-Programme: {len(seen)} von {len(want)} vorgekommen, alle Werte gültig")


if __name__ == "__main__":
    test_laser_programs()
    test_tap()
    test_structure()
    test_shift_and_seek()
    test_show_uses_map()
    print("Liedkarte: alle Tests ok")
