"""Kopf-Test: Beide Köpfe fahren gleichmäßig einen Kreis an der TV-Wand und blinken im festen Takt. Hängt der
Empfänger, bleibt der Kreis kurz stehen und springt, oder ein Blinken kommt zu spät. Zum Vergleich von 40 und 25
Bildern/s (Einstellung kopf_fps)."""
import math
import threading
import time

import heads
from geometry import pan_tilt

STATE = {"on": False, "t0": 0.0, "umlauf": 4.0, "blinken": True}
LOCK = threading.Lock()
CENTER = (2.5, 0.0, 1.6)      # Mitte der TV-Wand (Raumkoordinaten)
RADIUS = (1.3, 0.6)           # waagerecht, senkrecht
BLINK = 0.25                  # Sekunden je Blinken (an die erste Hälfte)
DIM = 40


def active():
    return STATE["on"]


def control(body):
    with LOCK:
        if "umlauf" in body:
            STATE["umlauf"] = max(1.0, min(12.0, float(body["umlauf"])))
        if "blinken" in body:
            STATE["blinken"] = bool(body["blinken"])
        if "an" in body:
            if body["an"] and not STATE["on"]:
                STATE["t0"] = time.monotonic()
            STATE["on"] = bool(body["an"])
            if not STATE["on"]:
                for k in heads.HEADS:
                    heads.apply(k, hell=0, strobe=0)
    return status()


def status():
    return {"an": STATE["on"], "umlauf": STATE["umlauf"], "blinken": STATE["blinken"]}


def targets(t):
    """Zielpunkte beider Köpfe zur Zeit t (Sekunden seit Start): gegenüberliegend auf dem Kreis."""
    a = 2 * math.pi * t / STATE["umlauf"]
    out = {}
    for k in heads.HEADS:
        ph = a + (math.pi if k == 2 else 0.0)
        out[k] = (CENTER[0] + RADIUS[0] * math.cos(ph), CENTER[1], CENTER[2] + RADIUS[1] * math.sin(ph))
    return out


def frame(t):
    hell = 255 if not STATE["blinken"] or (t % BLINK) < BLINK / 2 else DIM
    for k, (x, y, z) in targets(t).items():
        pan, tilt = pan_tilt(k, (5.0 - x, y, z), current_pan=heads.STATE[k]["pan"])
        heads.apply(k, pan, tilt, True, 0, 0, 0, hell)


def loop():
    """40 Bilder/s im festen Raster; der Sender schickt davon so viele, wie kopf_fps erlaubt."""
    nxt = time.monotonic()
    while True:
        nxt += 0.025
        time.sleep(max(0.0, nxt - time.monotonic()))
        if time.monotonic() - nxt > 0.1:
            nxt = time.monotonic()
        if not STATE["on"]:
            continue
        try:
            frame(time.monotonic() - STATE["t0"])
            heads.FRAME.set()
        except Exception as e:                      # Test darf den Server nicht stören
            print(f"Kopf-Test: {e!r}", flush=True)
            STATE["on"] = False
