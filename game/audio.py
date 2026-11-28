"""Audio: synthesized SFX (layered, pitch variants, stereo panning) and procedurally composed music.

Everything is generated in code (no audio files needed). Music is rendered in a background thread
the first time and cached to assets/cache/*.wav so later launches start instantly.
"""
import array
import math
import os
import random
import threading
import wave

import pygame

try:
    import audioop  # noqa: F401  (Python <= 3.12, or the audioop-lts package)
except ImportError:  # pragma: no cover
    audioop = None

from .settings import ROOT, W

SYN_RATE = 22050
MIX_RATE = 44100
CACHE_DIR = os.path.join(ROOT, "assets", "cache")
MUSIC_VERSION = 3


# =========================================================================== synthesis helpers
def _osc(wave_kind, phase):
    p = phase % 1.0
    if wave_kind == "square":
        return 1.0 if p < 0.5 else -1.0
    if wave_kind == "pulse":
        return 1.0 if p < 0.25 else -1.0
    if wave_kind == "saw":
        return 2.0 * p - 1.0
    if wave_kind == "tri":
        return 4.0 * abs(p - 0.5) - 1.0
    return math.sin(phase * 6.283185307)


def synth(layers, dur, pitch=1.0):
    """layers: list of dicts {wave, f0, f1, vol, a, d (decay rate), noise, lp (0..1 lowpass), delay}"""
    n = int(SYN_RATE * dur)
    out = [0.0] * n
    for L in layers:
        f0 = L.get("f0", 440) * pitch
        f1 = L.get("f1", f0 / pitch) * pitch
        vol = L.get("vol", 0.3)
        att = max(1, int(SYN_RATE * L.get("a", 0.004)))
        dec = L.get("d", 4.0)
        noise = L.get("noise", 0.0)
        lp = L.get("lp", 1.0)
        start = int(SYN_RATE * L.get("delay", 0.0))
        wk = L.get("wave", "sine")
        vib = L.get("vib", 0.0)
        phase = 0.0
        last = 0.0
        for i in range(start, n):
            t = (i - start) / max(1, n - start)
            f = f0 * (f1 / f0) ** t if f0 > 0 and f1 > 0 else f0
            if vib:
                f *= 1 + vib * math.sin(i / SYN_RATE * 38)
            phase += f / SYN_RATE
            v = _osc(wk, phase) if wk != "noise" else random.uniform(-1, 1)
            if noise:
                v = v * (1 - noise) + random.uniform(-1, 1) * noise
            last += (v - last) * lp
            env = math.exp(-dec * t) * min(1.0, (i - start) / att)
            out[i] += last * env * vol
    return out


def to_pcm(samples, gain=1.0):
    """float mono @SYN_RATE -> int16 stereo @MIX_RATE bytes."""
    buf = array.array("h", (int(max(-1.0, min(1.0, s * gain)) * 32000) for s in samples))
    raw = buf.tobytes()
    if audioop:
        raw, _ = audioop.ratecv(raw, 2, 1, SYN_RATE, MIX_RATE, None)
        raw = audioop.tostereo(raw, 2, 1, 1)
        return raw
    # pure python fallback: duplicate samples (2x rate) and channels
    out = array.array("h")
    for s in buf:
        out.extend((s, s, s, s))
    return out.tobytes()


SFX = {
    "shoot": [dict(wave="square", f0=1100, f1=420, vol=0.16, d=7), dict(wave="noise", vol=0.12, d=14, lp=0.5)],
    "shoot_heavy": [dict(wave="saw", f0=240, f1=60, vol=0.32, d=4), dict(wave="noise", vol=0.35, d=6, lp=0.3),
                    dict(wave="sine", f0=90, f1=40, vol=0.4, d=3)],
    "hit": [dict(wave="square", f0=520, f1=180, vol=0.14, d=9), dict(wave="noise", vol=0.12, d=12, lp=0.6)],
    "kill": [dict(wave="saw", f0=420, f1=70, vol=0.22, d=5), dict(wave="noise", vol=0.28, d=6, lp=0.35),
             dict(wave="sine", f0=160, f1=50, vol=0.3, d=5)],
    "hurt": [dict(wave="saw", f0=300, f1=90, vol=0.32, d=4, vib=0.05), dict(wave="noise", vol=0.25, d=5, lp=0.4)],
    "downed": [dict(wave="saw", f0=400, f1=60, vol=0.35, d=1.6, vib=0.04), dict(wave="sine", f0=200, f1=50, vol=0.3,
                                                                             d=1.5)],
    "revive": [dict(wave="tri", f0=330, f1=660, vol=0.25, d=1.5), dict(wave="tri", f0=495, f1=990, vol=0.2, d=1.5,
                                                                       delay=0.08),
               dict(wave="sine", f0=660, f1=1320, vol=0.18, d=2, delay=0.16)],
    "dash": [dict(wave="noise", vol=0.28, d=3, lp=0.15), dict(wave="sine", f0=220, f1=650, vol=0.12, d=3)],
    "coin": [dict(wave="square", f0=1318, f1=1318, vol=0.12, d=8), dict(wave="square", f0=1975, f1=1975, vol=0.12,
                                                                       d=6, delay=0.05)],
    "pickup": [dict(wave="tri", f0=600, f1=1200, vol=0.25, d=3), dict(wave="sine", f0=1200, f1=1800, vol=0.1, d=4)],
    "item": [dict(wave="tri", f0=523, f1=523, vol=0.22, d=2.5), dict(wave="tri", f0=659, f1=659, vol=0.2, d=2.5,
                                                                     delay=0.09),
             dict(wave="tri", f0=784, f1=784, vol=0.2, d=2.5, delay=0.18),
             dict(wave="sine", f0=1046, f1=1046, vol=0.18, d=2, delay=0.27)],
    "door": [dict(wave="saw", f0=110, f1=55, vol=0.25, d=3, lp=0.3), dict(wave="noise", vol=0.25, d=4, lp=0.1)],
    "explode": [dict(wave="noise", vol=0.55, d=3.2, lp=0.25), dict(wave="sine", f0=120, f1=30, vol=0.5, d=2.5),
                dict(wave="saw", f0=80, f1=30, vol=0.15, d=3)],
    "enemy_shot": [dict(wave="sine", f0=760, f1=380, vol=0.09, d=7), dict(wave="pulse", f0=380, f1=200, vol=0.04,
                                                                           d=8)],
    "boss": [dict(wave="saw", f0=70, f1=45, vol=0.4, d=1.2, vib=0.03), dict(wave="saw", f0=105, f1=67, vol=0.3, d=1.2),
             dict(wave="noise", vol=0.2, d=1.5, lp=0.08)],
    "reload": [dict(wave="square", f0=320, f1=320, vol=0.1, d=12), dict(wave="square", f0=520, f1=520, vol=0.12,
                                                                        d=10, delay=0.07),
               dict(wave="noise", vol=0.1, d=12, lp=0.6, delay=0.07)],
    "blank": [dict(wave="sine", f0=1600, f1=90, vol=0.35, d=2.2), dict(wave="noise", vol=0.3, d=2.5, lp=0.12)],
    "slots": [dict(wave="square", f0=880, f1=880, vol=0.1, d=1, vib=0.3)],
    "zap": [dict(wave="saw", f0=2200, f1=300, vol=0.15, d=5, noise=0.4)],
    "select": [dict(wave="square", f0=740, f1=880, vol=0.1, d=8)],
    "click": [dict(wave="square", f0=520, f1=780, vol=0.12, d=10), dict(wave="noise", vol=0.05, d=20, lp=0.6)],
    "hover": [dict(wave="sine", f0=1200, f1=1300, vol=0.05, d=14)],
    "chat": [dict(wave="sine", f0=880, f1=880, vol=0.12, d=6), dict(wave="sine", f0=1320, f1=1320, vol=0.1, d=6,
                                                                    delay=0.06)],
    "achievement": [dict(wave="tri", f0=392, f1=392, vol=0.2, d=2), dict(wave="tri", f0=523, f1=523, vol=0.2, d=2,
                                                                         delay=0.1),
                    dict(wave="tri", f0=659, f1=659, vol=0.2, d=2, delay=0.2),
                    dict(wave="tri", f0=784, f1=784, vol=0.22, d=1.5, delay=0.3),
                    dict(wave="sine", f0=1568, f1=1568, vol=0.1, d=1.2, delay=0.3)],
    "portal": [dict(wave="sine", f0=200, f1=900, vol=0.25, d=1.2, vib=0.08), dict(wave="noise", vol=0.15, d=1.5,
                                                                                  lp=0.05)],
    "join": [dict(wave="tri", f0=523, f1=523, vol=0.18, d=4), dict(wave="tri", f0=784, f1=784, vol=0.18, d=4,
                                                                   delay=0.08)],
    "leave": [dict(wave="tri", f0=784, f1=784, vol=0.18, d=4), dict(wave="tri", f0=523, f1=523, vol=0.18, d=4,
                                                                    delay=0.08)],
}
SFX_DUR = {"item": 0.6, "boss": 1.4, "explode": 0.6, "downed": 0.9, "revive": 0.7, "achievement": 0.9,
           "portal": 1.0, "blank": 0.6, "slots": 0.4, "hurt": 0.3, "kill": 0.25, "door": 0.35}
SFX_VARIANTS = {"shoot": 3, "hit": 3, "kill": 3, "enemy_shot": 2, "coin": 2, "explode": 2, "hurt": 2}


# =========================================================================== music
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
          "harm": [0, 2, 3, 5, 7, 8, 11], "major": [0, 2, 4, 5, 7, 9, 11]}
TRACKS = {
    "menu": dict(root="A", scale="dorian", bpm=96, prog=[0, 5, 3, 4], lead="tri", bass="sine", drums="soft", seed=7),
    "floor0": dict(root="E", scale="minor", bpm=128, prog=[0, 5, 6, 4], lead="square", bass="saw", drums="beat",
                   seed=11),
    "floor1": dict(root="D", scale="dorian", bpm=134, prog=[0, 3, 6, 4], lead="pulse", bass="square", drums="beat",
                   seed=23),
    "floor2": dict(root="F#", scale="phrygian", bpm=140, prog=[0, 1, 0, 6], lead="saw", bass="saw", drums="hard",
                   seed=31),
    "floor3": dict(root="G", scale="harm", bpm=146, prog=[0, 5, 3, 4], lead="square", bass="saw", drums="hard",
                   seed=47),
    "void": dict(root="C#", scale="phrygian", bpm=88, prog=[0, 1, 0, 5], lead="tri", bass="sine", drums="soft",
                 seed=71),
    "boss": dict(root="C", scale="harm", bpm=158, prog=[0, 0, 5, 4], lead="saw", bass="square", drums="boss",
                 seed=59),
}


def midi_freq(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def compose(spec, bars=8):
    rnd = random.Random(spec["seed"])
    bpm = spec["bpm"]
    step = 60.0 / bpm / 4  # 16th note
    steps = bars * 16
    n = int(steps * step * SYN_RATE)
    buf = [0.0] * n
    root = 45 + NOTE[spec["root"]]
    sc = SCALES[spec["scale"]]

    def deg(d, octave=0):
        return root + sc[d % 7] + 12 * (d // 7 + octave)

    def note(start_step, length_steps, midi, wave_kind, vol, decay=3.0, lp=0.5, vib=0.0):
        s0 = int(start_step * step * SYN_RATE)
        ln = int(length_steps * step * SYN_RATE)
        f = midi_freq(midi)
        ph = 0.0
        last = 0.0
        for i in range(ln):
            idx = s0 + i
            if idx >= n:
                break
            t = i / ln
            ff = f * (1 + vib * math.sin(i / SYN_RATE * 30)) if vib else f
            ph += ff / SYN_RATE
            v = _osc(wave_kind, ph)
            last += (v - last) * lp
            env = math.exp(-decay * t) * min(1.0, i / 60.0) * min(1.0, (ln - i) / 200.0)
            buf[idx] += last * env * vol

    def drum(start_step, kind, vol):
        s0 = int(start_step * step * SYN_RATE)
        if kind == "kick":
            ln, ph = int(0.18 * SYN_RATE), 0.0
            for i in range(ln):
                if s0 + i >= n:
                    break
                t = i / ln
                ph += (140 * (1 - t) + 40) / SYN_RATE
                buf[s0 + i] += math.sin(ph * 6.2832) * math.exp(-5 * t) * vol
        else:
            ln = int((0.12 if kind == "snare" else 0.04) * SYN_RATE)
            last = 0.0
            lp = 0.5 if kind == "snare" else 0.9
            for i in range(ln):
                if s0 + i >= n:
                    break
                t = i / ln
                v = rnd.uniform(-1, 1)
                last += (v - last) * lp
                hp = v - last if kind == "hat" else last
                tone = math.sin(i / SYN_RATE * 6.2832 * 190) * 0.4 if kind == "snare" else 0
                buf[s0 + i] += (hp + tone) * math.exp(-6 * t) * vol

    prog = spec["prog"]
    melody_cells = [[rnd.choice([0, 2, 4, 7, 4, 2]) for _ in range(8)] for _ in range(2)]
    for bar in range(bars):
        chord = prog[bar % len(prog)]
        base = bar * 16
        # bass: driving 8ths
        for k in range(8):
            d = chord if k % 4 != 3 else chord + rnd.choice([2, 4, 0])
            note(base + k * 2, 2, deg(d, -1), spec["bass"], 0.22, 4.0, 0.25)
        # arp: 16ths over chord tones
        if spec["drums"] != "soft" or bar % 2 == 0:
            for k in range(16):
                tone = [0, 2, 4, 7][k % 4]
                note(base + k, 1, deg(chord + tone, 1), "pulse" if spec["lead"] != "tri" else "tri", 0.055, 6, 0.35)
        else:
            for k in range(4):
                note(base + k * 4, 4, deg(chord + [0, 2, 4, 2][k], 1), "tri", 0.09, 2.5, 0.4)
        # lead melody (call/response) on later bars
        if bar >= 2:
            cell = melody_cells[bar % 2]
            for k in range(8):
                if rnd.random() < 0.72:
                    ln = 2 if rnd.random() < 0.7 else 4
                    note(base + k * 2, ln, deg(chord + cell[k], 2 if spec["lead"] != "saw" else 1), spec["lead"],
                         0.075, 3.0, 0.3 if spec["lead"] == "saw" else 0.45, vib=0.006)
        # drums
        dk = spec["drums"]
        for k in range(16):
            s = base + k
            if dk == "soft":
                if k in (0, 10):
                    drum(s, "kick", 0.35)
                if k % 4 == 2:
                    drum(s, "hat", 0.06)
                continue
            if k % 4 == 0 or (dk in ("hard", "boss") and k in (10, 14)):
                drum(s, "kick", 0.55)
            if k in (4, 12):
                drum(s, "snare", 0.32)
            if dk == "boss" and k % 2 == 1:
                drum(s, "snare", 0.08)
            if k % 2 == 0 or dk in ("hard", "boss"):
                drum(s, "hat", 0.09 if k % 4 else 0.05)
    peak = max(1e-6, max(abs(x) for x in buf))
    g = 0.85 / peak
    return [x * g for x in buf]


def write_wav(path, samples):
    raw = to_pcm(samples)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(MIX_RATE)
        w.writeframes(raw)


# =========================================================================== engine
class Audio:
    VOICE_CHANNELS = 8

    def __init__(self, settings):
        self.settings = settings
        self.ok = False
        self.sounds = {}
        self.cool = {}
        self.record = None  # list -> network event recording (host)
        self.music_ready = {}
        self.current_track = None
        self.wanted_track = None
        try:
            pygame.mixer.pre_init(MIX_RATE, -16, 2, 512)
            pygame.mixer.init(MIX_RATE, -16, 2, 512)
            pygame.mixer.set_num_channels(40)
            pygame.mixer.set_reserved(self.VOICE_CHANNELS)
            self.ok = True
        except pygame.error:
            return
        for name, layers in SFX.items():
            dur = SFX_DUR.get(name, 0.2)
            variants = []
            for v in range(SFX_VARIANTS.get(name, 1)):
                pitch = 1.0 if v == 0 else random.uniform(0.9, 1.12)
                try:
                    variants.append(pygame.mixer.Sound(buffer=to_pcm(synth(layers, dur, pitch))))
                except pygame.error:
                    pass
            self.sounds[name] = variants
        os.makedirs(CACHE_DIR, exist_ok=True)
        self._thread = threading.Thread(target=self._build_music, daemon=True)
        self._thread.start()

    # ---------------------------------------------------------------- sfx
    def vol(self, kind):
        s = self.settings
        return s.get("master", 1.0) * s.get(kind, 1.0)

    def stop(self, name):
        """Cut every playing copy of a sound (also sent to co-op clients)."""
        if self.record is not None:
            self.record.append(("stop", name))
        if not self.ok:
            return
        for snd in self.sounds.get(name, []):
            snd.stop()

    def play(self, name, min_gap=0.03, pos=None):
        if self.record is not None:
            self.record.append(("snd", name, None if pos is None else (int(pos[0]), int(pos[1]))))
        if not self.ok:
            return
        if name not in self.sounds and "/" in name:
            self.sounds[name] = []
            path = os.path.join(ROOT, "assets", "sounds", name.replace("cel/", "celestial/") + ".ogg")
            if not os.path.exists(path) and os.path.exists(path[:-4] + ".wav"):
                path = path[:-4] + ".wav"
            try:
                snd = pygame.mixer.Sound(path)
                if name.startswith("cel/"):
                    snd.set_volume(0.85)  # The Celestial's sounds sit 15% below the rest of the mix
                elif name.startswith("void/"):
                    snd.set_volume(0.6)  # the Void enemies' and events' sounds sit 40% below the rest
                self.sounds[name] = [snd]
            except (pygame.error, FileNotFoundError):
                pass
        if not self.sounds.get(name):
            return
        now = pygame.time.get_ticks() / 1000
        if now - self.cool.get(name, -1) < min_gap:
            return
        self.cool[name] = now
        snd = random.choice(self.sounds[name])
        ch = snd.play()
        if ch is None:
            return
        v = self.vol("sfx")
        if pos is not None:
            pan = max(0.0, min(1.0, pos[0] / W))
            ch.set_volume(v * min(1.0, 1.6 * (1 - pan)), v * min(1.0, 1.6 * pan))
        else:
            ch.set_volume(v, v)

    # -------------------------------------------------------------- music
    def _path(self, name):
        return os.path.join(CACHE_DIR, f"music_{name}_v{MUSIC_VERSION}.wav")

    def _build_music(self):
        order = ["menu", "floor0", "boss", "floor1", "floor2", "void", "floor3"]
        for name in order:
            path = self._path(name)
            try:
                if not os.path.exists(path):
                    write_wav(path + ".part", compose(TRACKS[name]))
                    os.replace(path + ".part", path)
                self.music_ready[name] = path
            except Exception:  # never let music generation crash the game
                pass

    def music(self, name):
        """Request a track; it starts as soon as it has been generated."""
        self.wanted_track = name

    def update(self):
        if not self.ok:
            return
        try:
            pygame.mixer.music.set_volume(self.vol("music"))
        except pygame.error:
            return
        w = self.wanted_track
        if w == "silence" and self.current_track != "silence":
            pygame.mixer.music.fadeout(1200)
            self.current_track = "silence"
            return
        if w and w != self.current_track and w in self.music_ready:
            try:
                pygame.mixer.music.fadeout(400)
                pygame.mixer.music.load(self.music_ready[w])
                pygame.mixer.music.play(-1, fade_ms=900)
                self.current_track = w
            except pygame.error:
                self.current_track = w

    def wait_music(self, timeout=60):
        if self.ok:
            self._thread.join(timeout)
