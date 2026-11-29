"""Die „1“ im Takt mit Beat This! (beatthis.py), im Hintergrund.

Alle REPEAT Sekunden, solange eine Show läuft und Ton ankommt (auch ohne eingerasteten Takt: bei falschem
Tempo aus der Datenbank rastet er nicht ein, und gerade dann braucht es das gemessene Tempo), gehen die letzten WINDOW Sekunden Ton
dieses Liedes an einen eigenen Prozess (niedrige Priorität, 2 Rechenkerne), damit die Show-Schleife nicht ruckelt.
Am Pi 5 dauerten 30 s Ton zuerst 33 s Rechenzeit (am Mac 1,5 s). Seltener rechnen hilft nicht: Mit einer
Rechnung pro Minute über 20 s sank die Trefferquote in den Aufnahmen von 93 % auf 62 % (die „1“ im Intro ist oft
mehrdeutig, spätere Rechnungen korrigieren das). Gemessen mit den Aufnahmen (Fenster/Abstand → Treffer):
30 s/15 s 93 %, 16 s/20 s 95 %, 16 s/30 s 88 %, 12 s/20 s 63 %. Am Pi: 16 s Ton in 7,2 s, also gut ein Drittel
der Zeit rechnend. Die Rechenzeit je Abschnitt steht im Add-on-Log.
Ergebnis: Zeitpunkte der „1“-Schläge (Uhrzeit der Analyse); die Schlagzählung legt den Takt danach fest.
Gemessen am 15.11.2026 mit 6 Aufnahmen vom Gerät: Mit dem richtigen Ton-Vorlauf lag die „1“ von Beat This zu
93 % auf der von Hand markierten „1“ (die bisherige Erkennung aus dem Klangwechsel: in 2 von 6 Liedern).
"""
import json
import os
import select
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

WINDOW = 16.0
MIN_AUDIO = 16.0
REPEAT = 20.0
THREADS = "2"
TIMEOUT = 60.0             # so lange ohne Antwort: Rechenprozess hängt, beenden (der nächste Abschnitt startet ihn neu)
STATE = {"an": False, "rechenzeit": None, "letzte": 0.0, "eins": [], "beats": [], "bpm": None, "lied": None,
         "schlaege": 0, "fehler": "", "laeuft": False}


CORES = 2                  # Beat This (live und ganzes Lied) nur auf den letzten 2 Kernen: Show und HA behalten den Rest


def _limit(nice):
    """Im neuen Rechenprozess: niedrige Priorität und nur die letzten CORES Kerne (Linux). Am Pi hingen sonst die
    Köpfe, während das ganze Lied vermessen wurde (alle 4 Kerne belegt, 29.11.2026)."""
    os.nice(nice)
    if hasattr(os, "sched_setaffinity"):
        cpus = sorted(os.sched_getaffinity(0))
        if len(cpus) > CORES:
            os.sched_setaffinity(0, cpus[-CORES:])


class Worker:
    """Eigener Rechenprozess für Beat This (beatthis.py --worker) mit fester Zahl Rechenkerne und Priorität."""

    def __init__(self, threads, nice):
        self.threads, self.nice = threads, nice
        self.p = None
        self.lock = threading.Lock()

    def _proc(self):
        if self.p is None or self.p.poll() is not None:
            env = dict(os.environ, OPENBLAS_NUM_THREADS=self.threads, OMP_NUM_THREADS=self.threads)
            nice = self.nice
            self.p = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve().parent / "beatthis.py"),
                                       "--worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env,
                                      preexec_fn=lambda: _limit(nice))
        return self.p

    def analyze(self, x, timeout=TIMEOUT):
        """Ton (mono, 44,1 kHz) → (Schläge, „1“-Schläge) in Sekunden ab Beginn."""
        with self.lock:
            p = self._proc()
            data = np.asarray(x, dtype=np.float32).tobytes()
            p.stdin.write(struct.pack("<I", len(data)) + data)
            p.stdin.flush()
            ready, _, _ = select.select([p.stdout], [], [], timeout)
            if not ready:
                p.kill()
                p.wait()
                self.p = None
                raise RuntimeError(f"Beat-This-Prozess antwortet nicht ({timeout:.0f} s), neu gestartet")
            line = p.stdout.readline()
        if not line:
            raise RuntimeError("Beat-This-Prozess beendet")
        r = json.loads(line)
        return np.array(r["beats"]), np.array(r["downs"])


LIVE = Worker(THREADS, 10)     # die „1“ beim Abspielen: 2 Kerne, alle REPEAT s
SONG = Worker("1", 19)         # ganzes Lied nach dem Abspielen (liedkarte.py): 1 Kern, niedrigste Priorität


def analyze(x):
    """Ton (mono, 44,1 kHz) → (Schläge, „1“-Schläge) in Sekunden ab Beginn; im Live-Rechenprozess."""
    return LIVE.analyze(x)


def loop(engine):
    """Hintergrund-Thread: rechnet, solange eine Show mit Audio-Takt läuft."""
    STATE["an"] = True
    last, last_song = 0.0, None
    while True:
        time.sleep(1.0)
        a = engine.AUDIO
        song = engine.BEAT["start"]
        key = tuple(song[:2]) if song else None
        if (a is None or engine.BEAT["stop"] is None or not engine.SETTINGS["audio"]
                or not engine.SETTINGS.get("beatthis", True) or not a.signal()
                or time.time() - last < REPEAT):
            continue
        # nur Ton dieses Liedes: Es begann (Uhrzeit der Analyse) spätestens Ton-Vorlauf vor dem Start der Show
        avail = time.time() - engine.BEAT.get("since", 0.0) + engine.SETTINGS["ton_vorlauf"] - 0.5
        if avail < MIN_AUDIO:
            continue
        x, clock = a.recent_audio(min(WINDOW, avail))
        if x is None or len(x) < MIN_AUDIO * 44100:
            continue
        last, last_song = time.time(), key
        STATE["laeuft"] = True
        try:
            t0 = time.time()
            beats, downs = analyze(x)
            STATE.update(rechenzeit=round(time.time() - t0, 1), letzte=time.time(), fehler="",
                         schlaege=len(beats), eins=[float(t) for t in clock(downs)],
                         beats=[float(t) for t in clock(beats)], bpm=tempo(beats),
                         lied=tuple(song[:2]) if song else None)
        except (OSError, RuntimeError, ValueError) as err:
            STATE["fehler"] = str(err)
            print(f"Beat This: {err}", flush=True)
        STATE["laeuft"] = False


def tempo(beats):
    """Genaues Tempo aus den Schlägen: Ausgleichsgerade über die durchnummerierten Schläge (Lücken überbrückt).
    Der Median der Abstände allein klebt an den 20-ms-Bildern des Modells."""
    b = np.asarray(beats)
    if len(b) < 12:
        return None
    step = np.median(np.diff(b))
    # Zusätzliche Schläge dazwischen (Beat This zählt einen Teil im doppelten Tempo) weglassen: Sie würden als
    # ganze Schläge gezählt und das Tempo hochziehen (Another World: 154,7 statt 140 BPM, 28.11.2026)
    keep = [b[0]]
    for t in b[1:]:
        if t - keep[-1] >= 0.7 * step:
            keep.append(t)
    b = np.array(keep)
    if len(b) < 12:
        return None
    idx = np.concatenate([[0], np.cumsum(np.maximum(1, np.round(np.diff(b) / step)))])
    slope, icept = np.polyfit(idx, b, 1)
    for _ in range(2):          # Ausreißer (verrutschte Schläge, Stückgrenzen) weglassen und neu anpassen
        ok = np.abs(b - (slope * idx + icept)) < 0.25 * step
        if ok.sum() < 12:
            break
        slope, icept = np.polyfit(idx[ok], b[ok], 1)
    return round(60.0 / float(slope), 2)


def status():
    return {k: STATE[k] for k in ("an", "rechenzeit", "schlaege", "fehler", "bpm")} | {
        "vor_s": int(time.time() - STATE["letzte"]) if STATE["letzte"] else None}
