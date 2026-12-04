"""Styled songs: the newer floor songs and the boss themes, each in a style of its own instead of the one template
(audio.compose) every song used to share. A song is two 8-bar sections (A, then B on other chords) that loop.

Styles: march (oom-pah bass, snare rolls), synthwave (half-time, pumping octaves, wide pads), breakbeat (syncopated
drums and a funky bass), metal (power-chord chugs, double kick), dnb (two-step at ~170, a long detuned bass), shuffle
(swung, walking bass, jazzy stabs), waltz (3/4) and drone (no beat: a drone, a pulse and bells).
"""
import math
import random

SYN_RATE = 22050
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
          "harm": [0, 2, 3, 5, 7, 8, 11], "major": [0, 2, 4, 5, 7, 9, 11]}
STYLES = ("march", "synthwave", "breakbeat", "metal", "dnb", "shuffle", "waltz", "drone")
TARGET_RMS = 0.105  # every styled song comes out about as loud as the others (they sit at ~0.09-0.12)


def _osc(kind, p):
    p %= 1.0
    if kind == "square":
        return 1.0 if p < 0.5 else -1.0
    if kind == "pulse":
        return 1.0 if p < 0.25 else -1.0
    if kind == "saw":
        return 2.0 * p - 1.0
    if kind == "tri":
        return 4.0 * abs(p - 0.5) - 1.0
    return math.sin(p * 6.283185307)


class _Song:
    def __init__(self, spec):
        self.spec = spec
        self.rnd = random.Random(spec["seed"])
        self.spb = 12 if spec["style"] == "waltz" else 16  # steps (16ths) a bar
        self.step = 60.0 / spec["bpm"] / 4
        self.bars = 32 if spec["style"] == "waltz" else 16  # (a waltz's bars are short: A B A B)
        self.n = int(self.bars * self.spb * self.step * SYN_RATE) + 1
        self.buf = [0.0] * self.n
        self.root = 45 + NOTE[spec["root"]]
        self.sc = SCALES[spec["scale"]]
        self.swing = spec.get("swing", 0.0)

    def deg(self, d, octave=0):
        return self.root + self.sc[d % 7] + 12 * (d // 7 + octave)

    def at(self, s):
        """Sample index of a step (odd 16ths pushed late when swung)."""
        k = s % 2
        return int((s + (self.swing if k else 0.0)) * self.step * SYN_RATE)

    def note(self, s, ln, midi, wave, vol, decay=3.0, lp=0.5, vib=0.0, att=60, det=0.0):
        s0 = self.at(s)
        ln = int(ln * self.step * SYN_RATE)
        f = 440.0 * 2 ** ((midi - 69) / 12)
        f2 = f * (1 + det)
        buf, n = self.buf, self.n
        ph = ph2 = 0.0
        last = 0.0
        rel = max(1, min(400, ln // 3))
        for i in range(min(ln, n - s0)):
            t = i / ln
            ff = f * (1 + vib * math.sin(i / SYN_RATE * 32)) if vib else f
            ph += ff / SYN_RATE
            v = _osc(wave, ph)
            if det:
                ph2 += f2 / SYN_RATE
                v = (v + _osc(wave, ph2)) * 0.5
            last += (v - last) * lp
            env = math.exp(-decay * t) * min(1.0, i / att) * min(1.0, (ln - i) / rel)
            buf[s0 + i] += last * env * vol

    def kick(self, s, vol, punch=1.0):
        s0, ln, ph = self.at(s), int(0.2 * SYN_RATE), 0.0
        for i in range(min(ln, self.n - s0)):
            t = i / ln
            ph += (150 * punch * (1 - t) ** 2 + 42) / SYN_RATE
            self.buf[s0 + i] += math.sin(ph * 6.2832) * math.exp(-5 * t) * vol

    def noise(self, s, vol, length, lp, high, tone=0.0, decay=6.0):
        s0, ln, last, rnd = self.at(s), int(length * SYN_RATE), 0.0, self.rnd
        for i in range(min(ln, self.n - s0)):
            t = i / ln
            v = rnd.uniform(-1, 1)
            last += (v - last) * lp
            x = v - last if high else last
            if tone:
                x += math.sin(i / SYN_RATE * 6.2832 * tone) * 0.4
            self.buf[s0 + i] += x * math.exp(-decay * t) * vol

    def snare(self, s, vol):
        self.noise(s, vol, 0.13, 0.5, False, tone=185)

    def hat(self, s, vol, open_=False):
        self.noise(s, vol, 0.22 if open_ else 0.04, 0.9, True, decay=4.0 if open_ else 6.0)

    def clap(self, s, vol):
        for j in range(3):
            self.noise(s + j * 0.08, vol * (0.7 + 0.15 * j), 0.05 if j < 2 else 0.16, 0.6, False)

    def tom(self, s, vol, f=110):
        s0, ln, ph = self.at(s), int(0.25 * SYN_RATE), 0.0
        for i in range(min(ln, self.n - s0)):
            t = i / ln
            ph += f * (1.4 - 0.5 * t) / SYN_RATE
            self.buf[s0 + i] += math.sin(ph * 6.2832) * math.exp(-4 * t) * vol

    def motif(self, length=8):
        """A melody cell: scale degrees over the chord (mostly steps and chord tones, now and then a leap)."""
        rnd, d, out = self.rnd, 0, []
        for _ in range(length):
            d = max(-2, min(9, d + rnd.choice([-2, -1, -1, 1, 1, 2, 0, 4, -3])))
            out.append(d)
        return out

    def rhythm(self, cells):
        """Note lengths (in steps) filling one bar, from a few rhythm cells."""
        out, total = [], 0
        while total < self.spb:
            ln = min(self.rnd.choice(cells), self.spb - total)
            out.append(ln)
            total += ln
        return out

    def finish(self):
        buf = self.buf
        peak = max(1e-6, max(abs(x) for x in buf))
        rms = math.sqrt(sum(x * x for x in buf[::7]) / max(1, len(buf[::7]))) or 1e-6
        g = TARGET_RMS / rms
        if peak * g <= 0.9:
            return [x * g for x in buf]
        return [0.9 * math.tanh(x * g / 0.9) for x in buf]  # a soft limiter on the peaks (kicks), not a clip


def _prog_b(spec, rnd):
    """The B section's chords: the spec's, or the A chords turned round with one swapped."""
    if spec.get("progB"):
        return spec["progB"]
    a = list(spec["prog"])
    b = a[2:] + a[:2]
    b[rnd.randrange(1, 4)] = rnd.choice([d for d in (1, 2, 3, 5, 6) if d not in b] or [5])
    return b


def compose_styled(spec):
    song = _Song(spec)
    rnd = song.rnd
    progs = (spec["prog"], _prog_b(spec, rnd))
    parts = _PARTS[spec["style"]]
    mel = [song.motif(), song.motif()]  # one melody cell per section, varied as it repeats
    rhy = [None, None]
    for bar in range(song.bars):
        sec, i = (bar // 8) % 2, bar % 8
        chord = progs[sec][i % len(progs[sec])]
        parts(song, bar * song.spb, chord, sec, i, mel[sec], rhy, rnd)
    return song.finish()


# --------------------------------------------------------------------------- the styles
def _march(s, b, ch, sec, i, mel, rhy, rnd):
    for k in (0, 8):
        s.note(b + k, 3, s.deg(ch, -1), "square", 0.2, 5, 0.3)
        s.note(b + k + 4, 2, s.deg(ch + 4, -1), "square", 0.13, 6, 0.3)
        for tone in (0, 2, 4):
            s.note(b + k + 4, 1, s.deg(ch + tone, 1), "pulse", 0.035, 8, 0.4)
    if rhy[sec] is None:
        rhy[sec] = s.rhythm([3, 1, 2, 2, 4] if sec == 0 else [2, 2, 1, 1, 2, 4])
    t = 0
    for j, ln in enumerate(rhy[sec]):
        if i % 4 != 3 or t < 8:
            s.note(b + t, ln, s.deg(ch + mel[j % len(mel)] + (1 if i % 4 == 2 else 0), 2), "square", 0.07, 2.5, 0.45,
                   vib=0.005)
        t += ln
    s.kick(b, 0.5)
    s.kick(b + 8, 0.45)
    s.snare(b + 4, 0.28)
    s.snare(b + 12, 0.28)
    if i == 7:  # a snare roll into the next section
        for k in range(8, 16):
            s.snare(b + k, 0.08 + 0.03 * (k - 8))
    if i == 0:
        s.hat(b, 0.12, True)


def _synthwave(s, b, ch, sec, i, mel, rhy, rnd):
    for k in range(8):  # pumping octaves
        s.note(b + k * 2, 2, s.deg(ch, -1 + (k % 2)), "saw", 0.13, 4, 0.12)
    for tone in (0, 2, 4):  # a wide pad, slow in
        s.note(b, 16, s.deg(ch + tone, 1), "saw", 0.035, 0.6, 0.08, att=2500, det=0.006)
    if sec == 0:
        for k in range(0, 16, 2):
            s.note(b + k, 2, s.deg(ch + (0, 2, 4, 7)[(k // 2) % 4], 2), "tri", 0.04, 5, 0.5)
    if sec == 1 or i >= 4:
        lens = [6, 2, 4, 4] if i % 2 == 0 else [4, 4, 8]
        t = 0
        for j, ln in enumerate(lens):
            s.note(b + t, ln, s.deg(ch + mel[(j + i) % len(mel)], 2), "saw", 0.06, 1.2, 0.2, vib=0.009, att=400,
                   det=0.004)
            t += ln
    s.kick(b, 0.55)
    s.kick(b + 10, 0.4)
    s.clap(b + 8, 0.3)
    s.snare(b + 8, 0.2)
    for k in range(2, 16, 4):
        s.hat(b + k, 0.06)


def _breakbeat(s, b, ch, sec, i, mel, rhy, rnd):
    for k, ln in ((0, 3), (3, 1), (6, 2), (10, 2), (14, 1)):
        d = ch if k != 10 else ch + (4 if sec == 0 else 2)
        s.note(b + k, ln, s.deg(d, -1), "square", 0.2, 5, 0.2)
    for k in (2, 7, 11):  # off-beat stabs
        if (k + i) % 3:
            for tone in (0, 2, 4):
                s.note(b + k, 1, s.deg(ch + tone, 1), "pulse", 0.04, 9, 0.5)
    if i % 2 == 0 or sec == 1:
        for j, k in enumerate((0, 3, 6, 8, 11, 14)):
            if rnd.random() < 0.8:
                s.note(b + k, 2, s.deg(ch + mel[j], 2), "pulse" if sec == 0 else "saw", 0.065, 3, 0.35)
    s.kick(b, 0.55)
    s.kick(b + 10, 0.5)
    if i % 2:
        s.kick(b + 2, 0.35)
    s.snare(b + 4, 0.34)
    s.snare(b + 12, 0.34)
    for k in (7, 9, 15):
        s.snare(b + k, 0.07)
    for k in range(16):
        s.hat(b + k, 0.08 if k % 4 == 2 else 0.035, open_=(k == 14 and i % 4 == 3))


def _metal(s, b, ch, sec, i, mel, rhy, rnd):
    chug = [1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1] if sec == 0 else [1] * 16
    for k in range(16):
        if chug[k]:
            for d in (ch, ch + 4):  # root and fifth: a power chord, palm-muted
                s.note(b + k, 1, s.deg(d, -1), "saw", 0.09, 9, 0.18)
    if i % 4 == 3:
        s.note(b + 12, 4, s.deg(ch + 4, -1), "saw", 0.12, 1.5, 0.2)
    if sec == 1:  # a tremolo-picked lead
        for k in range(16):
            s.note(b + k, 1, s.deg(ch + mel[k // 2], 1), "saw", 0.05, 4, 0.3)
    for k in range(16):
        if sec == 1 or k % 2 == 0:
            s.kick(b + k, 0.32, punch=1.3)
        if k % 2 == 0:
            s.hat(b + k, 0.06)
    s.snare(b + 4, 0.36)
    s.snare(b + 12, 0.36)
    if i == 0:
        s.hat(b, 0.15, True)


def _dnb(s, b, ch, sec, i, mel, rhy, rnd):
    s.note(b, 10, s.deg(ch, -1), "saw", 0.14, 0.8, 0.06, att=200, det=0.012)  # a long detuned "reese"
    s.note(b + 10, 6, s.deg(ch + (2 if i % 2 else -1), -1), "saw", 0.12, 1.2, 0.06, att=200, det=0.012)
    for k in (0, 6, 12):  # bells over it
        if rnd.random() < 0.6:
            s.note(b + k, 4, s.deg(ch + rnd.choice([4, 7, 9]), 2), "tri", 0.04, 4, 0.6)
    if sec == 1:
        for j, k in enumerate((0, 2, 4, 7, 8, 10, 12, 14)):
            s.note(b + k, 2, s.deg(ch + mel[j], 2), "pulse", 0.055, 3, 0.35)
    s.kick(b, 0.55)
    s.kick(b + 10, 0.5)
    s.snare(b + 4, 0.36)
    s.snare(b + 12, 0.36)
    if i % 2:
        s.snare(b + 15, 0.08)
    for k in range(0, 16, 2):
        s.hat(b + k, 0.05)
    for k in (3, 11):
        s.hat(b + k, 0.03)


def _shuffle(s, b, ch, sec, i, mel, rhy, rnd):
    walk = [ch, ch + 1, ch + 2, ch + 4] if i % 2 == 0 else [ch, ch + 4, ch + 3, ch + 1]
    for k, d in enumerate(walk):  # a walking bass, one note a beat
        s.note(b + k * 4, 4, s.deg(d, -1), "tri", 0.26, 2.0, 0.5)
    for k in (6, 14):  # jazzy stabs: a 7th chord on the "and"
        for tone in (0, 2, 4, 6):
            s.note(b + k, 2, s.deg(ch + tone, 1), "pulse", 0.03, 7, 0.3)
    if i >= 2 or sec == 1:
        if rhy[sec] is None:
            rhy[sec] = s.rhythm([2, 2, 3, 1, 4, 6])
        t = 0
        for j, ln in enumerate(rhy[sec]):
            if rnd.random() < 0.85:
                s.note(b + t, ln, s.deg(ch + mel[(j + i) % len(mel)], 2), "sine" if sec == 0 else "tri", 0.09, 2, 0.5,
                       vib=0.007)
            t += ln
    s.kick(b, 0.3)
    s.kick(b + 10, 0.2)
    for k in (4, 12):
        s.noise(b + k, 0.12, 0.08, 0.3, True)  # a rim tick
    for k in (0, 4, 6, 8, 12, 14):  # the ride's swing pattern
        s.hat(b + k, 0.06 if k % 4 else 0.08, open_=(k in (0, 8)))


def _waltz(s, b, ch, sec, i, mel, rhy, rnd):
    s.note(b, 4, s.deg(ch, -1), "tri", 0.28, 2.5, 0.5)
    for k in (4, 8):  # oom-pah-pah
        for tone in (2, 4):
            s.note(b + k, 3, s.deg(ch + tone, 0), "pulse" if sec else "tri", 0.05, 4, 0.35)
    lens = [[4, 2, 2, 4], [6, 2, 4], [8, 4], [4, 4, 4]][(i + sec) % 4]
    t = 0
    for j, ln in enumerate(lens):
        s.note(b + t, ln, s.deg(ch + mel[(j + 2 * i) % len(mel)], 2), "sine" if sec == 0 else "square", 0.08, 1.8,
               0.4, vib=0.008, att=200)
        t += ln
    s.kick(b, 0.4)
    for k in (4, 8):
        s.hat(b + k, 0.05)
    if sec == 1:  # the second half dances harder
        s.snare(b + 4, 0.12)
        s.snare(b + 8, 0.12)


def _drone(s, b, ch, sec, i, mel, rhy, rnd):
    s.note(b, 16, s.deg(ch, -1), "sine", 0.22, 0.3, 0.3, att=4000)
    s.note(b, 16, s.deg(ch + 4, -2), "tri", 0.08, 0.3, 0.2, att=6000)
    for k in range(16):  # a quiet pulse, opening up across the section
        s.note(b + k, 1, s.deg(ch + (0 if k % 4 else 4), 1), "pulse", 0.018, 8, 0.1 + 0.05 * i)
    for _ in range(2):  # bells
        if rnd.random() < 0.7:
            s.note(b + rnd.randrange(0, 16, 2), 8, s.deg(ch + rnd.choice([0, 2, 4, 6, 9]), 2), "tri", 0.05, 2.0, 0.7)
    if sec == 1:  # a heartbeat
        s.kick(b, 0.3, punch=0.6)
        s.kick(b + 3, 0.2, punch=0.6)
    if i == 7:
        s.tom(b + 12, 0.2, 80)


_PARTS = dict(march=_march, synthwave=_synthwave, breakbeat=_breakbeat, metal=_metal, dnb=_dnb, shuffle=_shuffle,
              waltz=_waltz, drone=_drone)
