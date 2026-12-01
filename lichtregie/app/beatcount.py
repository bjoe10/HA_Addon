"""Schlagzählung für die Show: welcher Schlag im Takt und in der Phrase gerade dran ist.

Ohne eingerasteten Audio-Takt kommt die Zählung aus der Liedposition (AirPlay; bis 0.9.16 die Spotify-Position
aus HA). Mit eingerastetem Takt zählt die Lichtregie die Schläge selbst weiter (Phase aus der Analyse), damit Sprünge
der Position nicht durchschlagen. Grob korrigiert wird nur, wenn die Position dauerhaft mehrere Schläge abweicht.

Anker für Takt und Phrase:
- Drop: beginnt fast immer auf der „1“ einer Phrase → die Zählung wird so verschoben, dass er dort liegt.
- Phrasenwechsel aus der Klanganalyse: liegt er nahe an einer erwarteten Phrasengrenze (±3 Schläge),
  wird die Zählung nachgezogen.
Verschiebungen gelten auch für die Grundlage aus der Position (offset), sonst würde die Drift-Korrektur sie zurückdrehen.

Die „1“ im Takt: Liedanfang und „1“ fallen nicht immer zusammen (Auftakt, Intro), die Lage im Takt wäre Zufall. Sie kommt von Beat This
(downbeat.py, model_anchor). Danach verschieben Drop und Phrasenwechsel nur noch um ganze Takte. Eine Korrektur
von Hand hat Vorrang: Dann bleibt die „1“ für das Lied, wo sie gesetzt wurde. (0.8.13–0.9.10 gab es zusätzlich
eine „1“ aus dem Klangwechsel je Schlag; sie traf in den Aufnahmen kaum und ist entfernt.)
"""
import numpy as np

PHRASE = 32          # Schläge pro Phrase (8 Takte)
BAR = 4
DRIFT_LIMIT = 6.0    # so viele Schläge Abweichung von der Position, bevor korrigiert wird …
DRIFT_TIME = 8.0     # … und so lange (s) muss sie bestehen
DROP_MAX_SHIFT = 12  # weiter verschiebt ein Drop die Zählung nicht
DROP_GAP = 64        # höchstens ein Drop-Anker in so vielen Schlägen: Bei pumpendem Bass meldete die Analyse alle paar
                     # Sekunden einen Drop, jeder zog die Zählung an den Phrasenanfang zurück, die Show stand still
CHANGE_WINDOW = 3.0  # Phrasenwechsel zählt nur so nahe an einer erwarteten Grenze
HIST_SEC = 45.0      # so lange merkt sich die Zählung, welcher Schlag wann war (für die „1“ aus Beat This)
VOTE_DECAY = 0.6     # Stimmen für die Lage der „1“: ältere Ergebnisse zählen so viel weniger je neuem Ergebnis
VOTE_RATIO = 1.5     # verschoben wird erst, wenn eine andere Lage so viel mehr Stimmen hat als die jetzige …
VOTE_NET = 4.0       # … und mindestens so viele Stimmen (≈ deutliche „1“-Schläge) Vorsprung
SAVED_PRIOR = 8.0    # Stimmen, mit denen ein gespeichertes Raster startet
PHRASE_CONFIRM = 2 * PHRASE + 8   # zweiter Phrasenwechsel mit derselben Korrektur innerhalb so vieler Schläge


class BeatCounter:
    def __init__(self):
        self.reset()

    def reset(self):
        self.count = None
        self.prev = None
        self.offset = 0.0
        self.diff = 0.0
        self.far_since = None
        self.last_b = None
        self.last_t = None
        self.first_t = None           # Zeit des ersten Bildes dieser Zählung (Liedbeginn)
        self.seen_drop = 0.0
        self.drop_b = None            # Zählstand beim letzten Drop-Anker
        self.seen_change = 0.0
        self.events = []        # (Zeit, Text) für die Anzeige
        self.last_fix = None    # (Zeit, Richtung) des letzten Abgleichs mit der Position
        self.audio_off = False  # Audio-Zählung für dieses Lied abgeschaltet (läuft nicht mit der Musik)
        self.bar_locked = False       # „1“ gefunden (Beat This)
        self.bar_manual = False       # „1“ von Hand gesetzt: kein automatischer Takt-Anker mehr
        self.bar_model = False        # „1“ aus Beat This (hat Vorrang vor dem Klangwechsel)
        self.bar_saved = False        # „1“ und Phrase aus dem gespeicherten Raster (raster.py)
        self.model_share = 0.0
        self.hist = []                # [Zeit, Schlag] der letzten HIST_SEC (bei Verschiebungen mitgeführt)
        self.votes = np.zeros(BAR)    # Stimmen je Lage der „1“ (Index = Schlag modulo 4 der „1“-Schläge)
        self.last_shift_t = None      # Zeit der letzten Verschiebung (Raster erst speichern, wenn es ruhig ist)
        self.phrase_pending = None    # (Korrektur, Schlag) des letzten noch unbestätigten Phrasenwechsels

    def shift(self, s, now, why="von Hand"):
        """Zählung um s Schläge verschieben (z. B. nach dem Break, wenn der Einsatz nicht stimmt)."""
        self.bar_manual = True
        self._shift(int(s), now, why)

    def load_saved(self, shift, hand=False, now=0.0):
        """Gespeichertes Raster: Zählung = Position · Tempo / 60 + shift, „1“ und Phrase stehen damit fest."""
        self.offset = float(shift)
        self.bar_locked = self.bar_saved = True
        self.bar_manual = bool(hand)
        self.votes[0] += SAVED_PRIOR
        self.events.append((now, "Raster aus dem Speicher"))

    def bar_info(self):
        """Für die Anzeige: woher die „1“ kommt und wie deutlich sie ist."""
        source = ("von Hand" if self.bar_manual else "Beat This" if self.bar_model
                  else "gespeichert" if self.bar_saved else "geschätzt")
        return {"quelle": source, "deutlich": round(self.model_share, 2)}

    def model_anchor(self, now, downs, bpm, beats=None, pdown=None, weight=1.0):
        """„1“ aus Beat This (Uhrzeit der Analyse). Rückgabe: Verschiebung in Schlägen (meist 0).
        Jede „1“ wird an der eigenen Zählung abgelesen (welcher Schlag war zu ihrer Zeit?), nicht durch Zählen der
        Modell-Schläge: Bis 0.13.9 verschob ein einziger fehlender oder zusätzlicher Schlag am Fensterende alle „1“
        um einen Schlag, und die Zählung sprang ±1 hin und her (gefunden 02.12.2026). Mit pdown (Wahrscheinlichkeit
        „1“ je Modell-Schlag) stimmen alle Schläge gewichtet ab, sonst die „1“-Schläge.
        Stimmen sammeln sich über das Lied (ältere zählen weniger). Steht die „1“ noch nicht fest, gilt ein klares
        erstes Ergebnis sofort; sonst wird erst verschoben, wenn eine andere Lage deutlich mehr Stimmen hat.
        weight < 1: schwaches Ergebnis (kurzes Fenster am Liedanfang)."""
        if self.bar_manual or self.last_b is None:
            return 0
        start = (self.first_t or 0.0) + 1.0            # nur „1“ aus diesem Lied
        if pdown is not None and beats is not None and len(pdown) == len(beats):
            cand = [(t, float(p)) for t, p in zip(beats, pdown) if t >= start]
        else:
            cand = [(t, 1.0) for t in (downs or []) if t >= start]
        w = np.zeros(BAR)
        n = 0
        h = np.asarray(self.hist)
        for t, p in cand:
            bt = self.beat_at(t, h)
            if bt is None or abs(bt - round(bt)) > 0.3:   # liegt nicht auf einem gezählten Schlag: keine Stimme
                continue
            w[int(round(bt)) % BAR] += p
            n += p >= 0.5
        if n < 3:
            return 0
        best = int(np.argmax(w))
        share = w[best] / w.sum()
        self.model_share = round(float(share), 2)
        established = self.bar_model or self.bar_saved
        self.votes = self.votes * VOTE_DECAY + weight * w
        if weight < 1.0:                               # schwach: nur ohne feste „1“ und nur ganz eindeutig
            if established or share < 0.95:
                return 0
            self.bar_locked = True
        elif not established:
            if share < 0.7:
                return 0
            self.bar_locked = self.bar_model = True
        else:
            best = int(np.argmax(self.votes))
            if not (best and self.votes[best] > VOTE_RATIO * self.votes[0]
                    and self.votes[best] - self.votes[0] >= VOTE_NET):
                best = 0
            self.bar_model = True
        if self.audio_off:
            # Beat This bestätigt den Takt im Ton: die Audio-Zählung war richtig, die Position lag daneben → wieder an
            self.audio_off = False
            self.diff, self.far_since, self.last_fix = 0.0, None, None
            self.events.append((now, "Audio-Zählung wieder an (Beat This bestätigt)"))
        if best == 0:
            return 0
        s = (-best) % BAR
        s = s - BAR if s > BAR // 2 else s
        self._shift(s, now, "Takt-Anker (Beat This)" + (" vorläufig" if weight < 1.0 else ""))
        self.last_b += s
        return s

    def _renumber(self, s, now):
        """Die Zählung springt um s: Verlauf und Stimmen in die neue Nummerierung umrechnen."""
        for e in self.hist:
            e[1] += s
        if s % BAR:
            self.votes = np.roll(self.votes, s)
        self.last_shift_t = now

    def _shift(self, s, now, why):
        if self.count is not None:
            self.count += s
        self.offset += s
        self._renumber(s, now)
        self.events.append((now, f"{why}: {s:+d} Schläge"))
        del self.events[:-5]

    def update(self, now, b_pos, frac=None, drop_at=0.0, change_at=0.0, bpm=120.0):
        """Taktposition b. b_pos = Schätzung aus der Liedposition (oder der Zeit seit dem Start); frac = Phase des aktuellen Schlags aus dem Audio
        (None, wenn kein Takt eingerastet ist); drop_at/change_at = Zeitpunkte der letzten Ereignisse."""
        beat = 60.0 / bpm
        b_ref = b_pos + self.offset
        if self.audio_off:
            frac = None
        if frac is None:
            self.count = None
            self.prev = None
            b = b_ref
        else:
            # Vorhersage aus dem letzten Bild und der vergangenen Zeit, auf die gemessene Phase eingerastet.
            # Das zählt auch dann richtig, wenn Bilder ausfallen (früher: Zählen der Phasensprünge, das verlor
            # bei unter ~5 Bildern/s Schläge)
            recent = self.last_b is not None and self.last_t is not None and now - self.last_t < 2.0
            ref = self.last_b + (now - self.last_t) / beat if recent else b_ref
            self.count = round(ref - frac)
            self.prev = frac
            b = self.count + frac
            # Grobe Drift gegen die Position: nur wenn sie groß ist und anhält
            self.diff += 0.02 * ((b_ref - b) - self.diff)
            if abs(self.diff) > DRIFT_LIMIT:
                self.far_since = self.far_since or now
                if now - self.far_since > DRIFT_TIME and self.bar_model:
                    # Beat This hat Schläge und „1“ aus dem Ton bestätigt: Dann liegt die Position daneben, nicht der
                    # Ton (gesehen mit der Spotify-Position aus HA: bis 11 s falsch). Die Position neu ausrichten, die
                    # Zählung bleibt. Bis 0.9.12 zog die Zählung zur Position und wurde danach ganz abgeschaltet
                    self.offset -= self.diff
                    self.events.append((now, f"Position neu ausgerichtet ({-self.diff:+.0f} Schläge)"))
                    del self.events[:-5]
                    self.diff = 0.0
                    self.far_since = None
                elif now - self.far_since > DRIFT_TIME:
                    s = round(self.diff)
                    if self.last_fix and now - self.last_fix[0] < 60 and (s > 0) == self.last_fix[1]:
                        # zweimal kurz hintereinander in dieselbe Richtung: Die Audio-Zählung läuft nicht mit der
                        # Musik. Für dieses Lied nach der Position zählen. (Bis 0.8.10 wurde stattdessen die Position
                        # abgeschaltet; lief das Audio falsch, stand die Show dann fast still.)
                        self.audio_off = True
                        self.far_since = None
                        self.events.append((now, "Audio-Zählung aus (läuft nicht mit der Musik)"))
                        self.count = None
                        self.prev = None
                        b = b_ref
                    else:
                        if self.bar_locked or self.bar_manual:
                            s = BAR * round(self.diff / BAR) or s   # die „1“ nicht verschieben
                        self.count += s
                        b += s
                        self._renumber(s, now)
                        self.diff -= s
                        self.far_since = None
                        self.last_fix = (now, s > 0)
                        self.events.append((now, f"Abgleich mit der Position: {s:+d} Schläge"))
            else:
                self.far_since = None
        # Drop als Anker: auf die nächste Phrasengrenze legen (ist die „1“ bekannt, nur um ganze Takte)
        if drop_at and drop_at != self.seen_drop:
            self.seen_drop = drop_at
            b_drop = round(b - (now - drop_at) / beat)
            if self.drop_b is None or abs(b_drop - self.drop_b) >= DROP_GAP:   # sonst: zu kurz nach dem letzten
                s = round(b_drop / PHRASE) * PHRASE - b_drop
                if self.bar_locked or self.bar_manual:
                    s = BAR * round(s / BAR)
                if s and abs(s) <= DROP_MAX_SHIFT:
                    self._shift(s, now, "Drop-Anker")
                    b += s
                    b_drop += s
                self.drop_b = b_drop
        # Phrasenwechsel aus der Klanganalyse: kleine Korrektur zur nächsten Phrasengrenze
        if change_at and change_at != self.seen_change:
            self.seen_change = change_at
            b_c = b - (now - change_at) / beat
            err = round(b_c / PHRASE) * PHRASE - b_c
            if self.bar_saved or self.bar_manual:
                s, ok = 0, False                      # Raster gespeichert oder von Hand: Phrase steht fest
            elif self.bar_locked:
                s = BAR * round(err / BAR)            # nur um ganze Takte, und nur wenn er gut auf einer „1“ liegt
                ok = abs(err - s) <= 1.0 and abs(err) <= BAR + 0.5
                # Fills und Riser kurz vor der Grenze melden oft einen Wechsel einen Takt zu früh: erst verschieben,
                # wenn ein zweiter Wechsel dieselbe Korrektur verlangt (bis 0.13.9: sofort, „Phrasenwechsel −4“)
                if s and ok:
                    pend = self.phrase_pending
                    self.phrase_pending = (s, b_c)
                    ok = pend is not None and pend[0] == s and 0 < b_c - pend[1] <= PHRASE_CONFIRM
                    if ok:
                        self.phrase_pending = None
            else:
                s = round(err)
                ok = abs(err) <= CHANGE_WINDOW
            if s and ok:
                self._shift(s, now, "Phrasenwechsel")
                b += s
        self.last_b, self.last_t = b, now
        self.first_t = self.first_t or now
        self.hist.append([now, b])
        while self.hist and self.hist[0][0] < now - HIST_SEC:
            self.hist.pop(0)
        return b

    def beat_at(self, t, h=None):
        """Welcher Schlag (in der jetzigen Nummerierung) war zur Zeit t? None außerhalb des Verlaufs."""
        h = np.asarray(self.hist) if h is None else h
        if len(h) < 2 or not h[0, 0] <= t <= h[-1, 0]:
            return None
        return float(np.interp(t, h[:, 0], h[:, 1]))
