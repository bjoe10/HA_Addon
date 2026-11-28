#!/usr/bin/env python3
"""Liedkarte für eine Audiodatei am Mac: Gegenprobe mit echter Musik (Lichtregie 2).

Tempo und „1“ kommen von Beat This (wie am Gerät, hier über das ganze Lied), die Merkmale aus derselben FFT wie
in audio.py (2048 Samples, alle 512). Ausgabe: Abschnitte mit Zeit, Name, Gruppe, Energie.
Aufruf: python3 dev/liedkarte_datei.py lied.flac [weitere …]   (braucht ffmpeg)
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

os.environ["LICHTREGIE_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import downbeat  # noqa: E402
import liedkarte  # noqa: E402
import raster  # noqa: E402
from beatthis import BeatThis  # noqa: E402

RATE, N, HOP = 44100, 2048, 512


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def grid(x):
    """Tempo und Verschiebung so, dass die „1“ von Beat This auf Schlag 0, 4, 8 … fällt."""
    beats, downs = BeatThis()(x, RATE)
    bpm = downbeat.tempo(beats)
    ph = (np.asarray(downs) * bpm / 60.0) % 4.0
    ang = np.angle(np.mean(np.exp(2j * np.pi * ph / 4.0)))
    shift = (-ang / (2 * np.pi) * 4.0) % 4.0
    return bpm, shift


def card(path):
    x = decode(path)
    dur = len(x) / RATE
    t0 = time.time()
    bpm, shift = grid(x)
    t_bt = time.time() - t0
    key = f"Datei|{Path(path).stem}"
    raster.save(key, bpm, shift)
    cap = liedkarte.Capture()
    cap.tick(key, 0.0, 0.0, bpm, dur)
    win = np.hanning(N).astype(np.float32)
    buf = np.zeros(N, dtype=np.float32)
    for i in range(len(x) // HOP):
        hop = x[i * HOP:(i + 1) * HOP]
        buf = np.concatenate([buf[HOP:], hop])
        rms = float(np.sqrt(np.mean(hop * hop)))
        if rms < 1e-3:
            continue
        cap.tap((i + 1) * HOP / RATE, np.abs(np.fft.rfft(buf * win)), rms)
    with cap.lock:
        cap.segs = [[(0.0, 0.0), (dur, dur)]]
        done = cap._take()
    karte, why = liedkarte.build(done)
    print(f"\n{Path(path).name}: {dur / 60:.1f} min, {bpm} BPM, „1“ bei Schlag {shift:.2f} (Beat This {t_bt:.0f} s)")
    if not karte:
        print("  keine Karte:", why)
        return
    for s in karte["abschnitte"]:
        a, b = s["von_s"], s["bis_s"]
        print(f"  {int(a // 60)}:{a % 60:04.1f}–{int(b // 60)}:{b % 60:04.1f}  {s['name']:8s} {s['gruppe']}"
              f"  Energie {s['energie']:.2f}  Kicks {s.get('kicks', 0):.2f}  ({(s['bis'] - s['von']) // 4} Takte)"
              + (f"  Aufbau ab {int(s['aufbau_s'] // 60)}:{s['aufbau_s'] % 60:04.1f}" if "aufbau_s" in s else ""))
    print(f"  Auswertung {karte['rechenzeit']} s")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        card(p)
