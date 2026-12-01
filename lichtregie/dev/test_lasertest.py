#!/usr/bin/env python3
"""Laser-Test: jedes Programm liefert gültige Werte, „raus“ nimmt ein Programm aus der Show."""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

os.environ["LICHTREGIE_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import heads  # noqa: E402
import kopftest  # noqa: E402
import lasertest  # noqa: E402
import show  # noqa: E402


def valid(f):
    assert f["mode"] in (0, show.L_MODE), f
    if not f["mode"]:
        return False
    assert 0 <= f["shape"] <= 255 and 0 <= f["rotate"] < show.L_TURN, f
    assert 0 <= f["mirror_h"] < show.L_TURN and 0 <= f["mirror_v"] < show.L_TURN, f
    assert 0 <= f["size"] <= show.L_SIZE_MAX and 0 <= f["dots"] <= 255 and 0 <= f["color"] <= 255, f
    assert all(-1.0 <= v <= 1.0 for v in f["pos"]), f
    return True


def test_all_programs():
    """Jedes Testprogramm läuft 2 Phrasen ohne Fehler, ist sichtbar und zeigt das Vorgegebene."""
    show_progs = {p for pool in show.L_PROGRAMS.values() for p in pool} | set(show.L_FOG)
    keys = {t[0] for t in lasertest.TESTS}
    assert show_progs - keys <= {"folgen"}, show_progs - keys        # „folgen“ braucht einen Kopf an der Wand
    for key, _name, teil, prog, scan, _text in lasertest.TESTS:
        lasertest.control({"key": key, "an": True})
        lasertest.STATE["t0"] = 0.0
        lit, shapes = 0, set()
        for b in np.arange(0, 64, 0.1):
            f = lasertest.frame(b * 60.0 / lasertest.STATE["bpm"])
            if valid(f):
                lit += 1
                shapes.add(f["shape"])
        assert lit > 100, (key, lit)
        if scan:
            assert shapes == {show.L_SCAN[scan]}, (key, shapes)
        if key == "herz":
            assert 122 in shapes, shapes
    lasertest.control({"an": False})
    print(f"Laser-Test: {len(lasertest.TESTS)} Programme, alle Werte gültig")


def test_rating_removes():
    prof = show.profile("lied", {"bpm": 128, "energy": 0.8}, nebel=True)
    st = {"teil": "Höhepunkt", "abschnitt": None}
    for k in ("ecken", "stakkato", "tunnel", "wischer"):
        assert lasertest.rate(k, "raus")
    progs = {show.laser_program(prof, st, b) for b in range(0, 4000, 32)}
    assert progs == {"standard"}, progs
    lasertest.rate("ecken", "gut")
    progs = {show.laser_program(prof, st, b) for b in range(0, 4000, 32)}
    assert progs == {"standard", "ecken"}, progs
    lasertest.rate("scan_h", "raus")
    lasertest.load()                                   # wie nach einem Neustart
    assert show.L_OFF == {"stakkato", "tunnel", "wischer", "scan_h"}, show.L_OFF
    for k in ("ecken", "stakkato", "tunnel", "wischer", "scan_h"):
        lasertest.rate(k, None)
    assert not show.L_OFF
    print("Laser-Test: Bewertung „raus“ nimmt Programme aus der Show")


def test_kopftest():
    """Kopf-Test: Köpfe fahren gleichmäßig (kein Sprung zwischen zwei Bildern), blinken im Takt."""
    kopftest.control({"an": True, "umlauf": 4})
    last, hells = {}, []
    for i in range(400):
        kopftest.frame(i * 0.025)
        for k in heads.HEADS:
            pt = (heads.STATE[k]["pan"], heads.STATE[k]["tilt"])
            if k in last:
                assert abs(pt[0] - last[k][0]) < 2500 and abs(pt[1] - last[k][1]) < 2500, (i, k, pt, last[k])
            last[k] = pt
        hells.append(heads.STATE[1]["hell"])
    assert hells.count(255) and hells.count(kopftest.DIM)
    kopftest.control({"an": False})
    assert all(heads.STATE[k]["hell"] == 0 for k in heads.HEADS)
    print("Kopf-Test: Kreis ohne Sprünge, Blinken")


if __name__ == "__main__":
    test_kopftest()
    test_all_programs()
    test_rating_removes()
    print("Laser-Test: alle Tests ok")
