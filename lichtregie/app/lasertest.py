"""Laser-Test: jedes Laser-Programm einzeln abspielen (mit festem Tempo, ohne Musik) und bewerten.
Als „raus“ bewertete Programme kommen in der Show nicht mehr vor (show.L_OFF)."""
import threading
import time

import config
import heads
from artnet import FPS
import jsonfile
import laser
import show

RATINGS_FILE = config.DATA / "laser_bewertung.json"
# key, Name, Liedteil, Programm, Scanner, Beschreibung
TESTS = [
    ("standard", "Grundbild Szene", "Szene", "standard", None,
     "Form aus dem Liedthema, Drehung und Bahn je Szene, Kipp-Wechsel zur halben Phrase"),
    ("standard_hoch", "Grundbild Höhepunkt", "Höhepunkt", "standard", None,
     "Form wechselt je Takt, springt in die Ecken, Münz-Kippen"),
    ("scan_h", "Scanner seitwärts", "Szene", "standard", "h", "senkrechter Strich fährt je Schlag einmal über die ganze Breite"),
    ("scan_v", "Scanner hoch/runter", "Szene", "standard", "v", "waagerechter Strich fährt je Schlag einmal über die ganze Höhe"),
    ("scan_dreh", "Scanner mit Drehung", "Szene", "standard", "h", "Strich fährt hin und her und dreht sich dabei"),
    ("wischblende", "Wischblende", "Szene", "wischblende", None, "letzter Schlag der Phrase: Strich wischt über die Wand"),
    ("sonnenaufgang", "Sonnenaufgang", "Intro", "sonnenaufgang", None, "Halbkreis steigt über 8 Takte zur Mitte"),
    ("herzschlag", "Herzschlag", "Intro", "herzschlag", None, "kleiner Kreis blitzt auf der „1“ groß auf"),
    ("ticker", "Uhrzeiger-Ticker", "Szene", "ticker", None, "Zeiger springt je Schlag eine Stufe weiter"),
    ("formfamilie", "Formfamilie", "Szene", "formfamilie", None, "Form verwandelt sich je Schlag"),
    ("muenzwurf", "Münzwurf", "Szene", "muenzwurf", None, "Symbol steht, dreht sich auf der „1“ einmal um"),
    ("quetschen", "Quetschen", "Szene", "quetschen", None, "auf den Schlägen flach gedrückt, federt zurück"),
    ("pingpong", "Pingpong", "Szene", "pingpong", None, "Pfeil springt auf 2 nach links, auf 4 nach rechts"),
    ("rakete", "Rakete", "Aufbau", "rakete", None, "Pfeil klettert Takt für Takt die Wand hoch, Countdown"),
    ("gating", "Blinken", "Aufbau", "gating", None, "blinkt immer schneller: Viertel, Achtel, Sechzehntel"),
    ("spirale", "Spirale", "Aufbau", "spirale", None, "kreist um die Mitte, Bahn zieht sich zusammen"),
    ("ecken", "Vier Ecken", "Höhepunkt", "ecken", None, "Kreis springt je Schlag in die nächste Ecke"),
    ("stakkato", "Symbol-Stakkato", "Höhepunkt", "stakkato", None, "je Schlag ein anderes Symbol, nur eine Achtel lang"),
    ("tunnel", "Tunnel (Nebel)", "Höhepunkt", "tunnel", None, "Kreis reißt auf dem Schlag auf, kippt langsam"),
    ("wischer", "Wischer (Nebel)", "Höhepunkt", "wischer", None, "langer Strich schwenkt hart im Takt"),
    ("pendel", "Pendel", "Break", "pendel", None, "Strich schwingt wie ein Uhrpendel"),
    ("sternenstaub", "Sternenstaub", "Break", "sternenstaub", None, "große gepunktete Form kippt sehr langsam"),
    ("herz", "Danke-Herz (Outro)", "Outro", "standard", None, "alle 4 Takte: Herz wächst 2 Takte lang und verglüht"),
]
BY_KEY = {t[0]: t for t in TESTS}
NOTES = ("gut", "mittel", "raus")
STATE = {"on": False, "key": TESTS[0][0], "bpm": 124.0, "lied": 0, "t0": 0.0, "b": 0.0}
LOCK = threading.Lock()
_PROF = {}


def _ratings():
    return jsonfile.load(RATINGS_FILE)


def load():
    """Beim Start: die als „raus“ bewerteten Programme aus der Show nehmen."""
    show.L_OFF.clear()
    show.L_OFF.update(k for k, v in _ratings().items() if v.get("note") == "raus")


def rate(key, note):
    if key not in BY_KEY:
        return False
    data = _ratings()
    if note in NOTES:
        data[key] = {"note": note, "at": time.strftime("%Y-%m-%d %H:%M")}
    else:
        data.pop(key, None)                        # Bewertung zurücknehmen
    jsonfile.save(RATINGS_FILE, data, indent=1)
    load()
    return True


def control(body):
    """Steuerung aus der Oberfläche: an/aus, Programm, Tempo, anderes Lied (Formen und Farben)."""
    with LOCK:
        if "key" in body and body["key"] in BY_KEY:
            STATE.update(key=body["key"], t0=time.time())     # neues Programm beginnt am Phrasenanfang
        if "schritt" in body:
            i = [t[0] for t in TESTS].index(STATE["key"])
            STATE.update(key=TESTS[(i + int(body["schritt"])) % len(TESTS)][0], t0=time.time())
        if "bpm" in body:
            bpm = max(60.0, min(180.0, float(body["bpm"])))
            STATE["t0"] = time.time() - STATE["b"] * 60.0 / bpm   # an derselben Stelle weiter
            STATE["bpm"] = bpm
            _PROF.clear()
        if body.get("lied"):
            STATE["lied"] += 1
            _PROF.clear()
        if "an" in body:
            if body["an"] and not STATE["on"]:
                STATE["t0"] = time.time()
            STATE["on"] = bool(body["an"])
            if not STATE["on"]:
                laser.off()
    return status()


def status():
    t = BY_KEY[STATE["key"]]
    b = STATE["b"]
    rating = _ratings()
    return {"an": STATE["on"], "key": t[0], "name": t[1], "teil": t[2], "text": t[5], "bpm": STATE["bpm"],
            "lied": STATE["lied"], "takt": int(b // 4) % 8 + 1, "schlag": int(b) % 4 + 1,
            "liste": [{"key": k, "name": n, "teil": teil, "note": rating.get(k, {}).get("note")}
                      for k, n, teil, *_ in TESTS]}


def frame(now):
    """Ein Bild für den Laser (vom Test-Takt aus)."""
    with LOCK:
        bpm = STATE["bpm"]
        if "p" not in _PROF:
            prof = show.profile(f"lasertest#{STATE['lied']}", {"bpm": bpm, "energy": 0.75}, nebel=True)
            _PROF["p"] = prof
        b = (now - STATE["t0"]) * bpm / 60.0
        STATE["b"] = b
        t = BY_KEY[STATE["key"]]
        test = {"teil": t[2], "prog": t[3], "scan": t[4], "dreh": t[0] == "scan_dreh"}
        return show.laser_frame(_PROF["p"], b, None, True, test=test)


def active():
    return STATE["on"]


def loop():
    """FPS Bilder pro Sekunde im festen Raster, solange der Test an ist. Jedes Bild geht sofort raus (heads.FRAME
    weckt den Sender); ohne das liefen Test und Sender je mit eigenem Takt, und ab und zu fiel ein Bild aus."""
    nxt = time.monotonic()
    while True:
        nxt += 1.0 / FPS
        time.sleep(max(0.0, nxt - time.monotonic()))
        if time.monotonic() - nxt > 0.1:            # lange gestanden: Raster neu ansetzen statt aufzuholen
            nxt = time.monotonic()
        if not STATE["on"]:
            continue
        try:
            laser.apply_show(frame(time.time()))
            heads.FRAME.set()
        except Exception as e:                      # Test darf den Server nicht stören
            print(f"Laser-Test: {e!r}", flush=True)
            STATE["on"] = False
            laser.off()
