"""Liedkarte (experimentell, Lichtregie 2): wo im Lied Intro, Strophe, Refrain, Drop, Break und Outro liegen.

Beim ersten Abspielen wird gelernt, ab dem zweiten genutzt (Schalter „Liedkarte“ unter Feinabstimmung):
1. Mitschnitt: Die Audioanalyse gibt je Hop (11,6 ms) ihr Spektrum ab; daraus werden Klangfarbe (24 Mel-Bänder),
   Harmonie (12 Tonklassen), Pegel und Bass, gemittelt über 4 Hops (46 ms). Kein Ton wird gespeichert, nur diese
   Merkmale (gut 1 MB für 4 min). Die Show meldet dazu die Liedposition von AirPlay.
2. Am Liedende (Liedwechsel oder Musik aus), wenn mindestens 80 % des Liedes gelaufen sind und das Taktraster
   gespeichert ist (raster.py): Merkmale je Takt, Selbstähnlichkeit über alle Takte, Neuheitskurve (Foote) plus
   Sprünge der Lautstärke, Grenzen an deren Spitzen (auf ganze Takte), ähnliche Abschnitte gruppieren (A, B, C …),
   benennen.
3. Speichern je „Interpret|Titel“ in liedkarte.json, mit den Grenzen in Sekunden: Die Show rechnet sie beim
   Abspielen über das Raster in Schläge um.
Bisher (bis 0.9.28) schätzt die Show die Teile aus Phrasen (jede 4. Phrase Höhepunkt) und dem Live-Pegel.
"""
import math
import os
import queue
import threading
import time

import numpy as np

import config
import jsonfile
import raster

FILE = config.DATA / "liedkarte.json"
RATE = 44100
N = 2048
HOPS = 4                                  # Hops je Merkmalsbild
FRAME_SEC = HOPS * 512 / RATE
MAX_FRAMES = int(15 * 60 / FRAME_SEC)     # längstens 15 min je Lied
MIN_COVER = 0.8                           # so viel vom Lied muss gelaufen sein
MIN_BARS = 4                              # kürzester Abschnitt (Takte)
MAP_TEMPO = 0.03                          # Grenzen in Sekunden: kleine Tempo-Unterschiede schaden nicht
KERNEL = 4                                # Neuheit: je 4 Takte vor und nach der Grenze vergleichen
JUMP = 1.0                                # Position weicht so weit von der Uhr ab: gespult
GROUP_SIM = 0.6                           # so ähnlich: gleicher Buchstabe
STATE = {"letzte": None, "fehler": None, "rechnet": None}   # letzte Auswertung, laufende Vermessung (Oberfläche)
MAX_AUDIO = 15 * 60 * RATE                # Ton höchstens so viele Abtastwerte je Lied (15 min, 16 bit: 80 MB)
BT_WINDOW = 16.0                          # Beat This über das ganze Lied: Stücke wie live (16 s, Treffer 95 %) …
BT_HOP = 12.0                             # … alle 12 s, genutzt wird die Mitte (2 s Rand)
DANCE = (85.0, 175.0)                     # halbes/doppeltes Tempo: dieser Bereich wird bevorzugt
QUEUE_MAX = 3                             # so viele Lieder warten höchstens auf die Vermessung
HOOKS = {"tempo": None, "fertig": None}   # engine: Tempo merken, fertige Karte in die laufende Show
LOCK = threading.Lock()


# --- Merkmale je Hop ---------------------------------------------------------------------------------
def _mel_matrix(n_mels=24, lo=40.0, hi=8000.0):
    freqs = np.fft.rfftfreq(N, 1.0 / RATE)
    mel = lambda f: 2595.0 * np.log10(1.0 + f / 700.0)       # noqa: E731
    inv = lambda m: 700.0 * (10 ** (m / 2595.0) - 1.0)       # noqa: E731
    pts = inv(np.linspace(mel(lo), mel(hi), n_mels + 2))
    m = np.zeros((n_mels, len(freqs)), dtype=np.float32)
    for i in range(n_mels):
        a, c, e = pts[i], pts[i + 1], pts[i + 2]
        up = (freqs - a) / (c - a)
        down = (e - freqs) / (e - c)
        m[i] = np.maximum(0.0, np.minimum(up, down))
        m[i] /= max(m[i].sum(), 1e-9)
    return m


def _chroma_matrix(lo=55.0, hi=4200.0):
    freqs = np.fft.rfftfreq(N, 1.0 / RATE)
    m = np.zeros((12, len(freqs)), dtype=np.float32)
    for k, f in enumerate(freqs):
        if lo <= f < hi:
            m[int(round(12 * math.log2(f / 440.0)) + 69) % 12, k] = 1.0
    return m


MEL = _mel_matrix()
CHROMA = _chroma_matrix()
_freqs = np.fft.rfftfreq(N, 1.0 / RATE)
BASS = ((_freqs >= 40) & (_freqs < 150)).astype(np.float32)
DIM = MEL.shape[0] + 12 + 2               # Mel, Tonklassen, Pegel, Bass


class Capture:
    """Mitschnitt eines Liedes: Merkmale (vom Audio-Thread) und Liedposition (von der Show)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.key = None
        self.skip = None                          # Lied mit fertiger Karte aus dem ganzen Lied: nicht neu lernen
        self.acc = np.zeros(DIM, dtype=np.float64)   # nur der Audio-Thread schreibt hier
        self.acc_n = 0
        self.acc_t = 0.0
        self._clear()

    def _clear(self):
        self.bpm = None
        self.duration = None
        self.sound = []                       # (Ton als int16, Zeit des letzten Abtastwerts)
        self.sound_n = 0
        self.frames = []                      # (Zeit der Analyse, Merkmale)
        self.segs = []                        # Abschnitte ohne Spulen: Liste von (Zeit, Position)
        self.last = None

    def tap(self, t, mag, rms):
        """Vom Audio-Thread je Hop (Betrag des Spektrums, Pegel). Muss schnell sein."""
        if self.key is None:
            return
        p = mag.astype(np.float32) ** 2
        self.acc[:MEL.shape[0]] += MEL @ p
        self.acc[MEL.shape[0]:MEL.shape[0] + 12] += CHROMA @ p
        self.acc[-2] += rms
        self.acc[-1] += math.sqrt(float(BASS @ p) / max(BASS.sum(), 1.0))
        self.acc_n += 1
        self.acc_t += t
        if self.acc_n >= HOPS:
            with self.lock:
                if self.key is not None and len(self.frames) < MAX_FRAMES:
                    self.frames.append((self.acc_t / self.acc_n, (self.acc / self.acc_n).astype(np.float32)))
            self.acc[:] = 0.0
            self.acc_n, self.acc_t = 0, 0.0

    def audio(self, x, t_end):
        """Vom Audio-Leser je Block (mono, float): Ton des Liedes für Beat This über das ganze Lied."""
        if self.key is None or self.key.startswith("#") or self.sound_n > MAX_AUDIO:
            return
        y = (np.clip(x, -1.0, 1.0) * 32767).astype(np.int16)
        with self.lock:
            self.sound.append((y, t_end))
            self.sound_n += len(y)

    def tick(self, key, t, pos, bpm, duration):
        """Von der Show je Bild: Lied, Zeit der Analyse, Liedposition dazu. Wechselt das Lied, wird das vorige
        ausgewertet (im Hintergrund)."""
        done = None
        if key == self.skip:
            return
        if key != self.key and complete(key):
            with self.lock:                       # Karte aus dem ganzen Lied ist schon da: das vorige Lied
                done = self._take()               # abschließen, dieses nicht mitschneiden
                self.key, self.skip = None, key
            print(f"Liedkarte: „{key}“ ist schon vermessen, wird nicht neu gelernt", flush=True)
            if done:
                _analyze_later(done)
            return
        self.skip = None
        with self.lock:
            again = (key == self.key and pos is not None and self.last is not None and pos < 10.0
                     and self.last[1] > 60.0)            # dasselbe Lied läuft von vorn: neues Abspielen
            if key != self.key or again:
                done = self._take()
                self.key = key
                print(f"Liedkarte: lerne „{key}“", flush=True)
            self.bpm, self.duration = bpm, duration
            if pos is not None:
                if self.last is None or t - self.last[0] > 1.5 or abs(pos - (self.last[1] + t - self.last[0])) > JUMP:
                    self.segs.append([])              # Anfang, Pause oder gespult: neuer Abschnitt
                if self.last is None or t - self.last[0] >= 0.25:
                    self.segs[-1].append((t, pos))
                    self.last = (t, pos)
        if done:
            _analyze_later(done)

    def finish(self):
        """Musik aus: das laufende Lied auswerten."""
        with self.lock:
            done = self._take()
            self.key = None
        if done:
            _analyze_later(done)

    def forget(self, key):
        """Karte neu lernen: läuft das Lied gerade, beginnt der Mitschnitt nicht neu (er wäre unvollständig)."""
        with self.lock:
            if self.key == key:
                self.key = "#verworfen"
            if self.skip == key:
                self.skip = None

    def _take(self):
        if not self.key or self.key.startswith("#"):
            self._clear()
            return None
        cap = {"key": self.key, "bpm": self.bpm, "duration": self.duration, "frames": self.frames,
               "segs": [s for s in self.segs if len(s) >= 2], "sound": self.sound}
        self._clear()
        return cap

    def status(self):
        with self.lock:
            if not self.key or self.key.startswith("#"):
                return None
            covered = sum(s[-1][1] - s[0][1] for s in self.segs if len(s) >= 2)
            return {"lied": self.key, "sekunden": round(covered), "dauer": self.duration and round(self.duration),
                    "bilder": len(self.frames)}


CAP = Capture()


# --- Auswertung --------------------------------------------------------------------------------------
def positions(cap):
    """Liedposition je Merkmalsbild (NaN außerhalb der Abschnitte ohne Spulen)."""
    t = np.array([f[0] for f in cap["frames"]])
    pos = np.full(len(t), np.nan)
    for seg in cap["segs"]:
        st = np.array([s[0] for s in seg])
        sp = np.array([s[1] for s in seg])
        inside = (t >= st[0]) & (t <= st[-1])
        pos[inside] = np.interp(t[inside], st, sp)
    return pos


def coverage(pos, duration):
    ok = pos[~np.isnan(pos)]
    if not duration or not len(ok):
        return 0.0
    return len(np.unique(np.clip(ok, 0, duration).astype(int))) / max(1.0, math.ceil(duration))


def bar_features(feats, pos, bpm, shift):
    """Merkmale je Takt. Rückgabe: erster Takt (Nummer im Raster), Matrix Takte × Merkmale, gefüllt-Maske."""
    ok = ~np.isnan(pos)
    beats = pos[ok] * bpm / 60.0 + shift
    feats = feats[ok]
    bars = np.floor(beats / 4).astype(int)
    keep = bars >= 0
    bars, feats = bars[keep], feats[keep]
    if not len(bars):
        return 0, np.zeros((0, DIM)), np.zeros(0, bool)
    first, n = bars.min(), bars.max() - bars.min() + 1
    sums = np.zeros((n, DIM))
    counts = np.zeros(n)
    np.add.at(sums, bars - first, feats)
    np.add.at(counts, bars - first, 1)
    full = counts >= 0.5 * (4 * 60.0 / bpm) / FRAME_SEC
    out = sums / np.maximum(counts, 1)[:, None]
    idx = np.flatnonzero(full)
    if len(idx) >= 2:                          # Lücken mit dem nächsten vollen Takt füllen
        for j in np.flatnonzero(~full):
            out[j] = out[idx[np.argmin(np.abs(idx - j))]]
    return int(first), out, full


def _unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)


def similarity(bars):
    """Selbstähnlichkeit der Takte (−1 … 1): Klangfarbe und Harmonie, über 2 Takte geglättet."""
    nm = MEL.shape[0]
    timbre = np.log(bars[:, :nm] + 1e-10)
    timbre = (timbre - timbre.mean(axis=0)) / (timbre.std(axis=0) + 1e-6)
    chroma = bars[:, nm:nm + 12]
    chroma = chroma / np.maximum(chroma.max(axis=1, keepdims=True), 1e-12)
    chroma = chroma - chroma.mean(axis=0)
    s = 0.6 * (_unit(timbre) @ _unit(timbre).T) + 0.4 * (_unit(chroma) @ _unit(chroma).T)
    s2 = s.copy()                              # Pfade entlang der Diagonale betonen (Takt i+1 mit j+1)
    s2[:-1, :-1] = 0.5 * (s[:-1, :-1] + s[1:, 1:])
    return s2


def novelty(s, k=KERNEL):
    """Foote: Schachbrett-Kern über die Diagonale. Wert i = Grenze vor Takt i."""
    n = len(s)
    g = np.exp(-0.5 * ((np.arange(-k, k) + 0.5) / (0.5 * k)) ** 2)
    kern = np.outer(g, g) * np.outer(np.sign(np.arange(-k, k) + 0.5), np.sign(np.arange(-k, k) + 0.5))
    pad = np.pad(s, k, mode="edge")
    nov = np.zeros(n + 1)
    for i in range(1, n):
        nov[i] = float(np.sum(pad[i:i + 2 * k, i:i + 2 * k] * kern))
    return np.maximum(nov, 0.0)


def energy_change(e, k=KERNEL):
    n = len(e)
    out = np.zeros(n + 1)
    for i in range(1, n):
        out[i] = abs(float(np.mean(e[i:i + k])) - float(np.mean(e[max(0, i - k):i])))
    return out


def boundaries(nov, n):
    """Grenzen (Index im Mitschnitt) an den Spitzen der Neuheit: höchste Stelle in ±2 Takten, mindestens 35 % der
    stärksten, mindestens MIN_BARS Takte Abstand (die stärkere gewinnt). Kein festes Raster von 4 oder 8 Takten:
    In echten Liedern liegen Teile auch 18 oder 34 Takte lang (gemessen an „Another World“, 28.11.2026)."""
    top = float(np.max(nov)) if len(nov) else 0.0
    if top <= 0:
        return []
    peaks = [i for i in range(MIN_BARS, n - 1) if nov[i] >= 0.35 * top and nov[i] == np.max(nov[max(1, i - 2):i + 3])]
    chosen = []
    for i in sorted(peaks, key=lambda i: -nov[i]):
        if all(abs(i - j) >= MIN_BARS for j in chosen):
            chosen.append(i)
    return sorted(chosen)


def build(cap, grid=None):
    """Liedkarte aus einem Mitschnitt, oder (None, Grund). grid = Raster aus dem ganzen Lied (song_grid), sonst
    das beim Abspielen gespeicherte."""
    t0 = time.time()
    if not cap["frames"] or not cap["bpm"]:
        return None, "kein Mitschnitt"
    pos = positions(cap)
    cover = coverage(pos, cap["duration"])
    if cover < MIN_COVER:
        return None, f"nur {cover:.0%} des Liedes gehört (mindestens {MIN_COVER:.0%})"
    grid = grid or raster.get(cap["key"], cap["bpm"])
    if not grid:
        return None, "kein gespeichertes Taktraster (Tempo oder „1“ nicht sicher)"
    bpm, shift = grid["bpm"], grid["shift"]
    feats = np.stack([f[1] for f in cap["frames"]])
    first, bars, full = bar_features(feats, pos, bpm, shift)
    if len(bars) < 16:
        return None, f"zu kurz ({len(bars)} Takte)"
    sections = segment(bars, first, kick_bars(feats, pos, bpm, shift, first, len(bars)))
    for sec in sections:
        sec["von_s"] = round(max(0.0, (sec["von"] - shift) * 60.0 / bpm), 2)
        sec["bis_s"] = round((sec["bis"] - shift) * 60.0 / bpm, 2)
        if "aufbau" in sec:
            sec["aufbau_s"] = round((sec.pop("aufbau") - shift) * 60.0 / bpm, 2)
    return {"bpm": bpm, "shift": shift, "abschnitte": sections, "takte": len(bars), "abdeckung": round(cover, 2),
            "erstellt": time.strftime("%Y-%m-%d %H:%M"), "rechenzeit": round(time.time() - t0, 2)}, None


def kick_bars(feats, pos, bpm, shift, first, n):
    """Kicks je Schlag in jedem Takt (0 … 1): Spitzen im Anstieg des Basses (Merkmalsbilder, 46 ms), mindestens
    0,4 Schläge auseinander, Schwelle gemessen am Lied. Gezählt, nicht an den Schlag gebunden: Liegt das Raster
    einen Bruchteil daneben, zählt es trotzdem. Durchgehende Kicks (Four-on-the-floor) ≈ 1, keine ≈ 0."""
    ok = ~np.isnan(pos)
    t, b = pos[ok], np.log(feats[ok, -1] + 1e-6)
    if len(t) < 10:
        return np.zeros(n)
    order = np.argsort(t)
    t, b = t[order], b[order]
    rise = np.maximum(0.0, np.diff(b, prepend=b[0]))
    ref = float(np.percentile(rise, 99))
    if ref <= 0:
        return np.zeros(n)
    beat = 60.0 / bpm
    hits, last = [], -1e9
    for k in range(1, len(rise) - 1):
        if rise[k] > 0.3 * ref and rise[k] >= rise[k - 1] and rise[k] >= rise[k + 1] and t[k] - last > 0.4 * beat:
            hits.append(t[k])
            last = t[k]
    bars = np.floor(((np.array(hits) / beat) + shift) / 4).astype(int) - first
    counts = np.bincount(bars[(bars >= 0) & (bars < n)], minlength=n)
    return np.minimum(1.0, counts / 4.0)


def build_up(e, a, b):
    """Takt, ab dem die Lautstärke bis zum Ende des Abschnitts [a, b) gleichmäßig steigt (mindestens 4 Takte,
    Anstieg ≥ 0,15, deutlich eine Gerade), oder None. Der früheste solche Takt gewinnt: langer Aufbau."""
    for st in range(a, b - 3):
        y = e[st:b]
        x = np.arange(len(y))
        if np.std(y) < 1e-6:
            continue
        slope = np.polyfit(x, y, 1)[0]
        r = float(np.corrcoef(x, y)[0, 1])
        if slope * (len(y) - 1) >= 0.15 and r >= 0.75:
            return st
    return None


def segment(bars, first, kicks=None):
    """Abschnitte aus den Takt-Merkmalen: Grenzen, Gruppen, Namen, Aufbau vor dem Höhepunkt, Kick-Dichte.
    Schläge im Raster (Takt × 4)."""
    n = len(bars)
    s = similarity(bars)
    level = bars[:, -2]
    e = level / max(float(np.percentile(level, 95)), 1e-9)
    bass = bars[:, -1] / max(float(np.percentile(bars[:, -1], 95)), 1e-9)
    nov = novelty(s)
    nov = nov / max(nov.max(), 1e-9) + 1.0 * energy_change(e) / max(energy_change(e).max(), 0.25)
    cuts = [0] + boundaries(nov, n) + [n]
    segs = [(a, b) for a, b in zip(cuts[:-1], cuts[1:])]
    # Gruppen: mittlere Ähnlichkeit der Takte zweier Abschnitte, bezogen auf ihre innere Ähnlichkeit
    block = lambda a, b: float(np.mean(s[a[0]:a[1], b[0]:b[1]]))   # noqa: E731
    groups, reps = [], []
    for sg in segs:
        best, gi = -1.0, None
        for i, r in enumerate(reps):
            sim = block(sg, r) / math.sqrt(max(block(sg, sg), 1e-6) * max(block(r, r), 1e-6))
            if sim > best:
                best, gi = sim, i
        if gi is None or best < GROUP_SIM:
            reps.append(sg)
            gi = len(reps) - 1
        groups.append(gi)
    energy = [float(np.mean(e[a:b])) for a, b in segs]
    basses = [float(np.mean(bass[a:b])) for a, b in segs]
    names = name_sections(energy, basses, groups, [b - a for a, b in segs])
    out = []
    for (a, b), g, nm, en in zip(segs, groups, names, energy):
        if out and out[-1]["name"] == nm and out[-1]["gruppe"] == chr(65 + g):
            out[-1]["bis"] = (first + b) * 4          # gleicher Teil direkt hintereinander: zusammenfassen
            continue
        out.append({"von": (first + a) * 4, "bis": (first + b) * 4, "name": nm, "gruppe": chr(65 + g),
                    "energie": round(en, 2)})
    for i, sec in enumerate(out):
        a, b = sec["von"] // 4 - first, sec["bis"] // 4 - first
        if kicks is not None:
            sec["kicks"] = round(float(np.mean(kicks[a:b])), 2)
        # Aufbau: steigt die Lautstärke vor einem Höhepunkt bis zu seinem Anfang, steigert sich die Show mit
        if i + 1 < len(out) and out[i + 1]["name"] in ("Refrain", "Drop") and sec["name"] in ("Break", "Strophe"):
            st = build_up(e, a, b)
            if st is not None:
                sec["aufbau"] = (first + st) * 4
    return out


REFRAIN_SHARE = 0.5                       # so viel vom Lied höchstens nach Lautstärke Refrain/Drop


def name_sections(energy, basses, groups, lengths):
    """Namen nach Lautstärke, Bass und Lage im Lied. Refrain: die lautesten Abschnitte, gemessen am Lied (bei laut
    gemasterten Liedern liegt alles nah beieinander), zusammen höchstens REFRAIN_SHARE des Liedes; dazu
    Wiederholungen eines Refrains."""
    n = len(energy)
    loud = max(energy)
    deep = max(basses)
    total = float(sum(lengths))
    need = 0.8 * loud
    names = ["Strophe"] * n
    taken = 0.0
    for i in sorted(range(n), key=lambda i: -energy[i]):
        if energy[i] < need or taken + lengths[i] > REFRAIN_SHARE * total and taken > 0:
            break
        names[i] = "Refrain"
        taken += lengths[i]
    # Wiederholung: gleiche Gruppe wie ein Refrain und fast so laut ist auch Refrain (auch über die Grenze hinaus)
    for i in range(n):
        if names[i] != "Refrain" and any(names[j] == "Refrain" and groups[j] == groups[i]
                                         and energy[i] >= 0.95 * energy[j] for j in range(n)):
            names[i] = "Refrain"
    for i in range(n):
        if names[i] != "Refrain" and 0 < i < n - 1 and basses[i] < 0.5 * deep and energy[i] < 0.75 * loud:
            names[i] = "Break"
    if n > 1 and names[0] != "Refrain" and energy[0] < 0.8 * loud:
        names[0] = "Intro"
    if n > 2 and names[-1] != "Refrain" and energy[-1] < 0.8 * loud:
        names[-1] = "Outro"
    for i in range(1, n):                          # Refrain direkt nach einem Break: Drop
        if names[i] == "Refrain" and names[i - 1] in ("Break", "Intro"):
            names[i] = "Drop"
    return names


def song_audio(cap):
    """Ton des längsten Stücks ohne Spulen und die Liedposition seines ersten Abtastwerts, oder (None, None)."""
    if not cap.get("sound") or not cap["segs"]:
        return None, None
    seg = max(cap["segs"], key=lambda s: s[-1][1] - s[0][1])
    st = np.array([s[0] for s in seg])
    sp = np.array([s[1] for s in seg])
    blocks = [(y, t) for y, t in cap["sound"] if st[0] <= t - len(y) / RATE and t <= st[-1]]
    if not blocks:
        return None, None
    x = np.concatenate([y for y, _ in blocks]).astype(np.float32) / 32767.0
    t_first = blocks[0][1] - len(blocks[0][0]) / RATE
    return x, float(np.interp(t_first, st, sp))


def song_grid(cap, worker=None):
    """Tempo und „1“ aus Beat This über das ganze Lied (1 Rechenkern, niedrigste Priorität), in Stücken wie live.
    Rückgabe ({"bpm", "shift", "hand"}, Text) oder (None, Grund). Halbes/doppeltes Tempo: der Tanzbereich gewinnt.
    Die Phrase (welche „1“ eine Phrase beginnt) bleibt beim gespeicherten Raster, wenn das Tempo passt."""
    import downbeat
    worker = worker or downbeat.SONG
    x, pos0 = song_audio(cap)
    if x is None or not cap["duration"] or len(x) / RATE < MIN_COVER * cap["duration"]:
        return None, "Ton des Liedes nicht vollständig"
    t0 = time.time()
    n, win, hop = len(x), int(BT_WINDOW * RATE), int(BT_HOP * RATE)
    starts = list(range(0, max(1, n - win) + 1, hop))
    if starts[-1] + win < n:
        starts.append(n - win)
    beats, downs = [], []
    for i, a in enumerate(starts):
        STATE["rechnet"] = {"lied": cap["key"], "anteil": round(i / len(starts), 2)}
        bt, dn = worker.analyze(x[a:a + win], timeout=120.0)
        lo = 0.0 if a == 0 else 2.0                       # Ränder der Stücke nicht nutzen (dort unsicher)
        hi = BT_WINDOW if a + win >= n else BT_WINDOW - 2.0
        beats += [a / RATE + t for t in bt if lo <= t < hi]
        downs += [a / RATE + t for t in dn if lo <= t < hi]
    STATE["rechnet"] = None
    beats = np.unique(np.round(np.array(beats), 3))
    downs = np.array(downs)
    from downbeat import tempo
    bpm = tempo(beats)
    if not bpm or len(downs) < 8:
        return None, "Beat This findet kein festes Tempo"
    factor = 1.0
    while bpm * factor < DANCE[0] and bpm * factor * 2 < DANCE[1]:
        factor *= 2
    while bpm * factor >= DANCE[1]:
        factor /= 2
    bpm = round(bpm * factor, 2)
    ph = ((pos0 + downs) * bpm / 60.0) % 4.0
    ang = math.atan2(float(np.mean(np.sin(2 * math.pi * ph / 4))), float(np.mean(np.cos(2 * math.pi * ph / 4))))
    shift = (-ang / (2 * math.pi) * 4.0) % 4.0
    old = jsonfile.load(raster.FILE).get(cap["key"])
    hand = False
    if old and abs(old["bpm"] / bpm - 1.0) < 0.01:       # Phrase vom letzten Abspielen behalten
        if old.get("hand"):
            shift, hand = old["shift"], True              # „1“ von Hand gesetzt: gilt
        else:
            shift += 4 * round((old["shift"] - shift) / 4)
    text = (f"Beat This über {n / RATE:.0f} s in {time.time() - t0:.0f} s: {bpm} BPM, {len(beats)} Schläge"
            + (f" (Tempo ×{factor:g})" if factor != 1 else ""))
    return {"bpm": bpm, "shift": round(shift, 3), "hand": hand}, text


_QUEUE = queue.Queue()
_WORKER = {"thread": None}


def _analyze_later(cap):
    """Lied in die Warteschlange; ein einziger Hintergrund-Thread arbeitet sie nacheinander ab."""
    if _QUEUE.qsize() >= QUEUE_MAX:
        print(f"Liedkarte {cap['key']}: Warteschlange voll, nicht vermessen", flush=True)
        return
    _QUEUE.put(cap)
    if _WORKER["thread"] is None or not _WORKER["thread"].is_alive():
        _WORKER["thread"] = threading.Thread(target=_work, daemon=True)
        _WORKER["thread"].start()


def _work():
    if hasattr(os, "setpriority"):            # Linux: nur dieser Thread läuft mit niedriger Priorität
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        except OSError:
            pass
    while True:
        try:
            cap = _QUEUE.get(timeout=60)
        except queue.Empty:
            return
        _analyze(cap)


def _analyze(cap):
    try:
        grid, why_grid = None, None
        cover = coverage(positions(cap), cap["duration"]) if cap["frames"] else 0.0
        from settings import SETTINGS
        if cover >= MIN_COVER and cap.get("sound") and SETTINGS.get("beatthis", True):
            try:
                grid, why_grid = song_grid(cap)
            except (OSError, RuntimeError, ValueError) as err:
                why_grid = f"Beat This: {err}"
            finally:
                STATE["rechnet"] = None
            print(f"Liedkarte {cap['key']}: {why_grid}", flush=True)
            if grid:
                # Zählung = Position · Tempo / 60 + Versatz (Einstellung) + shift: Versatz herausrechnen
                from settings import SETTINGS as S
                raster.save(cap["key"], grid["bpm"], grid["shift"] - (0.0 if grid["hand"] else S["offset"]),
                            grid["hand"], ganz=not grid["hand"])
                if HOOKS["tempo"]:
                    HOOKS["tempo"](cap["key"], grid["bpm"])
        cap["sound"] = None                       # Ton wird nicht mehr gebraucht
        karte, why = build(cap, grid)
        if karte is not None:
            karte["ganz"] = grid is not None          # Tempo und „1“ aus dem ganzen Lied
        if karte is None:
            print(f"Liedkarte {cap['key']}: keine ({why})", flush=True)
            STATE.update(letzte={"lied": cap["key"], "grund": why, "at": time.time()}, fehler=None)
            return
        save(cap["key"], karte)
        text = ", ".join(f"{s['name']} {s['gruppe']} {s['von_s']:.0f}–{s['bis_s']:.0f} s" for s in karte["abschnitte"])
        print(f"Liedkarte {cap['key']}: {len(karte['abschnitte'])} Abschnitte in {karte['rechenzeit']} s: {text}",
              flush=True)
        STATE.update(letzte={"lied": cap["key"], "abschnitte": len(karte["abschnitte"]), "at": time.time(),
                             "karte": [{k: s[k] for k in ("von_s", "bis_s", "name", "gruppe", "aufbau_s") if k in s}
                                       for s in karte["abschnitte"]],
                             "bpm": karte["bpm"], "ganz": grid is not None}, fehler=None)
        if HOOKS["fertig"]:
            HOOKS["fertig"](cap["key"])
    except Exception as err:                     # die Show darf daran nie hängen
        print(f"Liedkarte {cap.get('key')}: Fehler {err!r}", flush=True)
        STATE["fehler"] = repr(err)


# --- Speicher ----------------------------------------------------------------------------------------
def save(key, karte):
    with LOCK:
        data = jsonfile.load(FILE)
        data[key] = karte
        jsonfile.save(FILE, data)


def delete(key):
    with LOCK:
        data = jsonfile.load(FILE)
        found = data.pop(key, None) is not None
        if found:
            jsonfile.save(FILE, data)
    CAP.forget(key)
    return found


def get(key):
    return jsonfile.load(FILE).get(key)


def complete(key):
    """Hat das Lied schon eine Karte aus dem ganzen Lied (Tempo und „1“ von Beat This über alles)?"""
    k = get(key)
    return bool(k and k.get("ganz"))


_OVERVIEW = {"mtime": None, "data": []}


def overview(limit=40):
    """Alle gelernten Karten für die Oberfläche, neueste zuerst (nur neu gelesen, wenn die Datei sich ändert)."""
    try:
        mtime = FILE.stat().st_mtime
    except OSError:
        return []
    if mtime != _OVERVIEW["mtime"]:
        rows = []
        for key, k in jsonfile.load(FILE).items():
            secs = k.get("abschnitte") or []
            artist, _, title = key.partition("|")
            rows.append({"lied": f"{title} – {artist}" if artist else title, "erstellt": k.get("erstellt", ""),
                         "bpm": k.get("bpm"), "ganz": bool(k.get("ganz")),
                         "abschnitte": [{"von_s": s["von_s"], "bis_s": s["bis_s"], "name": s["name"],
                                         "gruppe": s.get("gruppe", ""), **({"aufbau_s": s["aufbau_s"]}
                                                                          if "aufbau_s" in s else {})}
                                        for s in secs]})
        rows.sort(key=lambda r: r["erstellt"], reverse=True)
        _OVERVIEW.update(mtime=mtime, data=rows)
    return _OVERVIEW["data"][:limit]


def queue_status():
    return {"rechnet": STATE["rechnet"], "wartet": _QUEUE.qsize()}


def for_show(key, bpm, shift):
    """Abschnitte in Schlägen der laufenden Zählung (Tempo und Verschiebung jetzt), oder None. Die Grenzen sind
    in Sekunden gespeichert und werden auf ganze Takte gerundet."""
    k = get(key)
    if not k or not bpm or abs(k["bpm"] / bpm - 1.0) > MAP_TEMPO:
        return None
    out = []
    bar = lambda sec: round((sec * bpm / 60.0 + shift) / 4) * 4      # noqa: E731
    for s in k["abschnitte"]:
        sec = dict(s, von=bar(s["von_s"]), bis=bar(s["bis_s"]))
        if "aufbau_s" in s:
            sec["aufbau"] = bar(s["aufbau_s"])
        out.append(sec)
    return out
