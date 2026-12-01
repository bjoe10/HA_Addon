"""Art-Net-Empfänger (ESP8266, WLAN) abfragen: Ihre Seite /json meldet empfangene Pakete und Bildrate. Mit den
selbst gesendeten Paketen ergibt das, wie viel wirklich ankommt. Nur auf Abruf (Technik aufgeklappt): Eine Abfrage
beschäftigt den Empfänger kurz."""
import json
import threading
import time
import urllib.request

import config

SENT = {}                    # Knoten → gesendete Pakete (zählt server.sender)
_LAST = {}                   # Knoten → (Zeit, empfangen, gesendet, Laufzeit)
_CACHE = {"at": 0.0, "data": []}
_LOCK = threading.Lock()


def names():
    out = {}
    for k, ip in config.NODES.items():
        out.setdefault(ip, []).append(f"Kopf {k}")
    out.setdefault(config.LASER[0], []).append("Laser")
    return {ip: " + ".join(n) for ip, n in out.items()}


def _fetch(ip):
    with urllib.request.urlopen(f"http://{ip}/json", timeout=1.0) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def status(now=None):
    """Je Empfänger: erreichbar, Pakete/s gesendet und angekommen, Verlust, Bildrate laut Empfänger, Neustart."""
    now = time.monotonic() if now is None else now
    with _LOCK:
        if now - _CACHE["at"] < 4.0:
            return _CACHE["data"]
        out = []
        for ip, name in names().items():
            row = {"name": name, "ip": ip}
            try:
                d = _fetch(ip)
            except (OSError, ValueError):
                row["erreichbar"] = False
                _LAST.pop(ip, None)
                out.append(row)
                continue
            t, recv, sent, up = time.monotonic(), int(d.get("packets", 0)), SENT.get(ip, 0), d.get("uptime")
            row.update(erreichbar=True, fps=d.get("fps"), laufzeit=up, delay=d.get("delay"))
            prev = _LAST.get(ip)
            if prev and recv >= prev[1] and (up is None or prev[3] is None or up >= prev[3]):
                dt = t - prev[0]
                ds, dr = sent - prev[2], recv - prev[1]
                row.update(gesendet_s=round(ds / dt, 1), empfangen_s=round(dr / dt, 1),
                           verlust=round(100.0 * (1 - dr / ds)) if ds > 0 else None)
            elif prev:
                row["neustart"] = True
            _LAST[ip] = (t, recv, sent, up)
            out.append(row)
        _CACHE.update(at=now, data=out)
        return out
