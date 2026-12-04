"""Audio: synthesized SFX (layered, pitch variants, stereo panning) and procedurally composed music.

Everything is generated in code (no audio files needed). Music is rendered in a background thread
the first time and cached to assets/cache/*.wav so later launches start instantly.
"""
import array
import math
import os
import random
import sys
import time
import threading
import wave

import pygame

try:
    import audioop  # noqa: F401  (Python <= 3.12, or the audioop-lts package)
except ImportError:  # pragma: no cover
    audioop = None

from .settings import ROOT, W, FROZEN, DATA_DIR

SYN_RATE = 22050
MIX_RATE = 44100
# samples per mix: a Mac gets a bigger buffer (512 is very short for CoreAudio on older Intel Macs)
MIX_BUFFER = 2048 if sys.platform == "darwin" else 512


def mixer_pre_init():
    """Give the sound device's settings BEFORE pygame.init(): that opens the device at once (with pygame's own
    defaults when nothing was given, and the later mixer.init() then changes nothing)."""
    pygame.mixer.pre_init(MIX_RATE, -16, 2, MIX_BUFFER)
CACHE_DIR = os.path.join(DATA_DIR, "cache") if FROZEN else os.path.join(ROOT, "assets", "cache")
MUSIC_VERSION = 3
STYLED_REV = 1  # bump to remake only the styled songs (music_styles.py)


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
    # the death screen: the heart cracking, then shattering
    "heart_crack": [dict(wave="square", f0=1500, f1=700, vol=0.22, d=14, lp=0.6),
                    dict(wave="noise", vol=0.3, d=20, lp=0.7), dict(wave="sine", f0=180, f1=90, vol=0.35, d=10)],
    "heart_shatter": [dict(wave="noise", vol=0.4, d=6, lp=0.8), dict(wave="square", f0=2200, f1=900, vol=0.12, d=8),
                      dict(wave="square", f0=1700, f1=600, vol=0.1, d=7, delay=0.05),
                      dict(wave="sine", f0=140, f1=50, vol=0.4, d=5)],
    # global events: the Blackout's power cut and Shadow Ginkel showing up; the Braas Infection spreading
    "power_down": [dict(wave="saw", f0=200, f1=24, vol=0.32, d=0.9, lp=0.3),
                   dict(wave="sine", f0=100, f1=30, vol=0.4, d=1.2), dict(wave="noise", vol=0.18, d=4.0, lp=0.15)],
    "stinger": [dict(wave="saw", f0=1400, f1=1900, vol=0.16, d=1.1, vib=0.04, lp=0.4),
                dict(wave="saw", f0=1480, f1=2010, vol=0.13, d=1.1, vib=0.05, lp=0.4),
                dict(wave="sine", f0=62, f1=34, vol=0.5, d=1.5), dict(wave="noise", vol=0.22, d=2.5, lp=0.35)],
    "sizzle": [dict(wave="noise", vol=0.10, d=6.0, lp=0.55), dict(wave="saw", f0=2300, f1=1700, vol=0.025, d=7.0,
                                                                  vib=0.08)],
    "gold_rush": [dict(wave="square", f0=1046, f1=1046, vol=0.09, d=6), dict(wave="square", f0=1318, f1=1318,
                                                                              vol=0.09, d=6, delay=0.07),
                  dict(wave="square", f0=1568, f1=1568, vol=0.09, d=6, delay=0.14),
                  dict(wave="square", f0=2093, f1=2093, vol=0.1, d=4, delay=0.21),
                  dict(wave="tri", f0=523, f1=523, vol=0.18, d=2.5, delay=0.21)],
    "surge": [dict(wave="saw", f0=98, f1=147, vol=0.24, d=1.4, vib=0.02, lp=0.4),
              dict(wave="saw", f0=147, f1=220, vol=0.16, d=1.4, vib=0.02, lp=0.4, delay=0.05),
              dict(wave="noise", vol=0.12, d=2.0, lp=0.08)],
    "fire_alarm": [dict(wave="square", f0=960, f1=960, vol=0.11, d=1.4, vib=0.22, lp=0.5),
                   dict(wave="square", f0=720, f1=720, vol=0.07, d=1.4, vib=0.22, lp=0.4)],
    "infect": [dict(wave="square", f0=90, f1=170, vol=0.18, d=3.0, vib=0.25, lp=0.3),
               dict(wave="noise", vol=0.14, d=5.0, lp=0.2), dict(wave="sine", f0=60, f1=110, vol=0.25, d=3.0)],
    "shoot": [dict(wave="square", f0=1100, f1=420, vol=0.16, d=7), dict(wave="noise", vol=0.12, d=14, lp=0.5)],
    "shoot_heavy": [dict(wave="saw", f0=240, f1=60, vol=0.32, d=4), dict(wave="noise", vol=0.35, d=6, lp=0.3),
                    dict(wave="sine", f0=90, f1=40, vol=0.4, d=3)],
    "hit": [dict(wave="square", f0=520, f1=180, vol=0.14, d=9), dict(wave="noise", vol=0.12, d=12, lp=0.6)],
    "kill": [dict(wave="saw", f0=420, f1=70, vol=0.22, d=5), dict(wave="noise", vol=0.28, d=6, lp=0.35),
             dict(wave="sine", f0=160, f1=50, vol=0.3, d=5)],
    "hurt": [dict(wave="saw", f0=300, f1=90, vol=0.32, d=4, vib=0.05), dict(wave="noise", vol=0.25, d=5, lp=0.4)],
    "downed": [dict(wave="saw", f0=400, f1=60, vol=0.35, d=1.6, vib=0.04), dict(wave="sine", f0=200, f1=50, vol=0.3,
                                                                             d=1.5)],
    "weak": [dict(wave="tri", f0=880, f1=880, vol=0.22, d=2.5), dict(wave="tri", f0=1175, f1=1175, vol=0.2, d=2.5,
                                                                   delay=0.08),
             dict(wave="sine", f0=1760, f1=1320, vol=0.18, d=4, delay=0.16), dict(wave="noise", vol=0.12, d=2, lp=0.3)],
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
    # The Ball Room's enemies
    "br_pluck": [dict(wave="saw", f0=880, f1=870, vol=0.07, d=9, lp=0.45), dict(wave="pulse", f0=1760, f1=1750,
                                                                                 vol=0.025, d=12)],
    "br_tick": [dict(wave="noise", vol=0.16, d=30, lp=0.9), dict(wave="square", f0=2100, f1=2000, vol=0.04, d=30)],
    "br_ding": [dict(wave="sine", f0=1568, f1=1568, vol=0.2, d=2.2), dict(wave="sine", f0=2349, f1=2349, vol=0.1,
                                                                           d=3),
                dict(wave="sine", f0=3136, f1=3136, vol=0.05, d=4)],
    "br_chime": [dict(wave="noise", vol=0.3, d=5, lp=0.5), dict(wave="sine", f0=2637, f1=2637, vol=0.1, d=3),
                 dict(wave="sine", f0=3520, f1=3520, vol=0.08, d=3, delay=0.05),
                 dict(wave="sine", f0=4186, f1=4186, vol=0.07, d=3, delay=0.11),
                 dict(wave="sine", f0=120, f1=50, vol=0.3, d=4)],
    "br_organ": [dict(wave="saw", f0=147, f1=147, vol=0.07, d=1.5, lp=0.15, a=0.08),
                 dict(wave="sine", f0=294, f1=294, vol=0.08, d=1.5, a=0.08),
                 dict(wave="tri", f0=440, f1=440, vol=0.04, d=1.8, a=0.08)],
    "br_pipe": [dict(wave="saw", f0=220, f1=210, vol=0.06, d=5, lp=0.2), dict(wave="sine", f0=440, f1=440, vol=0.06,
                                                                               d=5)],
    "br_swish": [dict(wave="noise", vol=0.12, d=6, lp=0.25), dict(wave="sine", f0=500, f1=900, vol=0.03, d=7)],
    "br_creak": [dict(wave="saw", f0=95, f1=70, vol=0.12, d=1.5, vib=0.25, lp=0.2)],
    "br_baton": [dict(wave="noise", vol=0.08, d=12, lp=0.7), dict(wave="tri", f0=1046, f1=1046, vol=0.07, d=6)],
    "br_kick": [dict(wave="sine", f0=150, f1=45, vol=0.3, d=12), dict(wave="noise", vol=0.06, d=40, lp=0.3)],
    "br_snare": [dict(wave="noise", vol=0.16, d=20, lp=0.75), dict(wave="tri", f0=230, f1=180, vol=0.06, d=22)],
    "br_crash": [dict(wave="noise", vol=0.2, d=2.6, lp=0.95), dict(wave="sine", f0=3200, f1=3100, vol=0.03, d=3)],
    "br_trumpet": [dict(wave="saw", f0=523, f1=523, vol=0.07, d=3.5, lp=0.35, a=0.02, vib=0.02),
                   dict(wave="saw", f0=1046, f1=1046, vol=0.025, d=4, lp=0.3, a=0.02)],
    "br_bass": [dict(wave="saw", f0=55, f1=55, vol=0.14, d=3.5, lp=0.12), dict(wave="sine", f0=110, f1=110, vol=0.1,
                                                                              d=3.5)],
    "join": [dict(wave="tri", f0=523, f1=523, vol=0.18, d=4), dict(wave="tri", f0=784, f1=784, vol=0.18, d=4,
                                                                   delay=0.08)],
    "leave": [dict(wave="tri", f0=784, f1=784, vol=0.18, d=4), dict(wave="tri", f0=523, f1=523, vol=0.18, d=4,
                                                                    delay=0.08)],
}
CEL_VOID_VOL = 0.35  # The Celestial's and the Void's sounds (was 0.6, 1.0 before that)
VOID_VOL = 0.18  # the Void enemies' and events' sounds, quieter still (was 0.35)
# single Void sounds that were still too loud in the mix, as a share of VOID_VOL
HEAR_FULL, HEAR_MAX = 0.7, 1.7  # positional sounds: full volume within 0.7 screen widths, silent past 1.7
VOID_TRIM = {"void/ICBM_Indicator": 0.5, "void/ICBM_falling_and_exploding": 0.5,
             "void/Voidbound_ICBM_Indicator": 0.3, "void/Voidbound_ICBM_IndicatorFinal": 0.3,
             "void/Voidbound_ICBM_Explosion": 0.3}
SFX_DUR = {"sizzle": 0.35, "gold_rush": 0.8, "surge": 1.3, "fire_alarm": 1.4, "heart_crack": 0.35, "heart_shatter": 0.7, "power_down": 1.8, "stinger": 1.9, "infect": 0.6, "item": 0.6, "boss": 1.4, "explode": 0.6, "downed": 0.9, "revive": 0.7, "achievement": 0.9,
           "portal": 1.0, "blank": 0.6, "slots": 0.4, "br_organ": 0.9, "br_ding": 0.9, "br_chime": 0.7,
           "br_creak": 0.8, "hurt": 0.3, "kill": 0.25, "door": 0.35, "br_crash": 0.8, "br_trumpet": 0.5,
           "br_bass": 0.6}
SFX["boss_heavy"] = SFX["shoot_heavy"]  # a boss's heavy shot: the same sound, quieter (SFX_TRIM)
# volume trims (x the effects volume): explosions and bosses were drowning out the rest of the mix
SFX_TRIM = {"explode": 0.55, "boss": 0.6, "boss_heavy": 0.6}
SFX_VARIANTS = {"shoot": 3, "hit": 3, "kill": 3, "enemy_shot": 2, "coin": 2, "explode": 2, "hurt": 2,
                "br_pluck": 5, "br_pipe": 3, "br_tick": 2, "br_snare": 3}


# =========================================================================== music
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
          "harm": [0, 2, 3, 5, 7, 8, 11], "major": [0, 2, 4, 5, 7, 9, 11]}
TRACKS = {
    # stand-ins for Ali's final fight and The Celestial's songs (the public build leaves those out)
    "final_gen": dict(root="C", scale="harm", bpm=168, prog=[0, 5, 1, 4], lead="saw", bass="square", drums="boss",
                      seed=101),
    "celestial_gen": dict(root="B", scale="phrygian", bpm=112, prog=[0, 1, 5, 0], lead="tri", bass="saw",
                          drums="hard", seed=131),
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
    "ballroom": dict(custom="bach", seed=1685),  # The Ball Room: compose_bach()
    # each floor's second and third song: the floor's song changes as the team takes Boss Keys (scenes.track_for)
    # each floor's second and third song (the song changes as the team takes Boss Keys): each in a style of its own
    # (music_styles.py), so a floor's three songs don't sound alike
    "floor0_b": dict(style="march", root="A", scale="minor", bpm=126, prog=[0, 3, 4, 0], seed=12),
    "floor0_c": dict(style="shuffle", root="C", scale="dorian", bpm=112, prog=[0, 3, 1, 4], swing=0.35, seed=13),
    "floor1_b": dict(style="synthwave", root="G", scale="dorian", bpm=104, prog=[0, 5, 3, 4], seed=24),
    "floor1_c": dict(style="breakbeat", root="B", scale="minor", bpm=132, prog=[0, 5, 2, 6], seed=25),
    "floor2_b": dict(style="metal", root="D#", scale="phrygian", bpm=150, prog=[0, 1, 0, 6], seed=32),
    "floor2_c": dict(style="dnb", root="A#", scale="minor", bpm=172, prog=[0, 5, 6, 4], seed=33),
    "floor3_b": dict(style="synthwave", root="D", scale="harm", bpm=112, prog=[0, 5, 3, 4], seed=48),
    "floor3_c": dict(style="waltz", root="E", scale="major", bpm=168, prog=[0, 3, 4, 0], seed=49),
    "void_b": dict(style="drone", root="F", scale="phrygian", bpm=84, prog=[0, 1, 0, 5], seed=72),
    "void_c": dict(style="drone", root="G#", scale="minor", bpm=72, prog=[0, 5, 1, 0], progB=[3, 1, 6, 0], seed=73),
    "ballroom_b": dict(custom="bach", shift=-5, bpm=82, seed=1717),  # the Bach piece again in A minor, livelier
    "ballroom_c": dict(custom="bach", shift=3, bpm=70, seed=1750),   # ... and in F minor, slower
    "blackout": dict(custom="horror", seed=666),  # the Blackout (a global event): compose_horror()
}
# every regular boss's own theme (Ali's final and The Celestial have real songs): built from the boss id, so the same
# boss always gets the same theme (a duo shares its leader's: David Mario fights to Mario's). Picked by
# scenes.track_for; "boss" stays as the fallback while one is generated.
_BOSS_ROOTS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_BOSS_PROGS = [[0, 0, 5, 4], [0, 5, 1, 4], [0, 1, 0, 6], [0, 6, 5, 1], [0, 3, 1, 4], [0, 5, 6, 4]]
BOSS_IDS = ["marcel", "mario", "ginkel", "shalileh", "maikel", "blaas", "arnoud", "golden", "mikamaid",
            "vanmeow", "dealer", "blossom", "kebab"]


# each boss's style (music_styles.py) and its tempo range: picked to suit him (the Dealer gets casino jazz, Thierry
# Blossom a waltz, Mario a chiptune march)
BOSS_STYLES = {"marcel": "metal", "mario": "march", "ginkel": "dnb", "shalileh": "breakbeat", "maikel": "metal",
               "blaas": "synthwave", "arnoud": "dnb", "golden": "breakbeat", "mikamaid": "march",
               "vanmeow": "synthwave", "dealer": "shuffle", "blossom": "waltz", "kebab": "breakbeat"}
_STYLE_BPM = {"metal": (156, 176), "march": (138, 150), "dnb": (168, 176), "breakbeat": (138, 152),
              "synthwave": (116, 128), "shuffle": (132, 144), "waltz": (176, 192)}


def _boss_spec(i, bid):
    import zlib
    h = zlib.crc32(bid.encode())
    style = BOSS_STYLES.get(bid, "breakbeat")
    lo, hi = _STYLE_BPM[style]
    return dict(style=style, root=_BOSS_ROOTS[(i * 5 + h) % 12],
                scale=["harm", "phrygian", "minor", "dorian"][(i + h) % 4], bpm=lo + (h % 5) * (hi - lo) // 4,
                prog=_BOSS_PROGS[(i + h // 7) % len(_BOSS_PROGS)], swing=0.3 if style == "shuffle" else 0.0,
                seed=200 + i)


for _i, _b in enumerate(BOSS_IDS):
    TRACKS["boss_" + _b] = _boss_spec(_i, _b)
# the Void's pylon fights: their own theme (low, slow and heavy, like the floor)
TRACKS["boss_pylon"] = dict(style="metal", root="C#", scale="phrygian", bpm=118, prog=[0, 1, 5, 0], seed=260)
# a floor's songs play in a random order: each one twice through, then another (Audio.update)
PLAYLISTS = {base: [base, base + "_b", base + "_c"] for base in ("floor0", "floor1", "floor2", "floor3", "void",
                                                                 "ballroom")}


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


# =========================================================================== The Ball Room: a Bach-style piece
def compose_bach(shift=0, bpm=76, seed=1685):
    """An original piece in the style of J.S. Bach (Ali's favourite), for The Ball Room. D minor, ~76 s:
    a toccata-like organ opening (mordent + falling run, a diminished-seventh over a low pedal), a two-voice
    invention (harpsichord sixteenths walking between chord tones over an eighth-note bass, round the circle of
    fifths), and a cadence over a held organ pedal ending on a major chord."""
    step = 60.0 / bpm / 4          # one sixteenth
    bars_intro, bars_inv, bars_end = 4, 16, 4
    total_steps = (bars_intro + bars_inv + bars_end) * 16
    n = int((total_steps + 8) * step * SYN_RATE)
    buf = [0.0] * n

    def harpsichord(start, length, midi, vol=0.11):
        """Plucked: bright saw + an octave sparkle, fast decay, quick lowpass."""
        s0 = int(start * step * SYN_RATE)
        ln = int(max(length, 1) * step * SYN_RATE) + int(0.25 * SYN_RATE)
        f = midi_freq(midi)
        ph = ph2 = 0.0
        last = 0.0
        for i in range(ln):
            idx = s0 + i
            if idx >= n:
                break
            ts = i / SYN_RATE
            ph += f / SYN_RATE
            ph2 += 2 * f / SYN_RATE
            v = _osc("saw", ph) * 0.8 + _osc("pulse", ph2) * 0.2
            last += (v - last) * 0.45
            env = math.exp(-ts * 6.5) * min(1.0, i / 25.0)
            buf[idx] += last * env * vol

    def organ(start, length, midi, vol=0.06):
        """Sustained: fundamental + octave + fifth (a small pipe-organ registration)."""
        s0 = int(start * step * SYN_RATE)
        ln = int(length * step * SYN_RATE)
        f = midi_freq(midi)
        p1 = p2 = p3 = 0.0
        for i in range(ln):
            idx = s0 + i
            if idx >= n:
                break
            p1 += f / SYN_RATE
            p2 += 2 * f / SYN_RATE
            p3 += 3 * f / SYN_RATE
            v = math.sin(p1 * 6.2832) + 0.5 * _osc("tri", p2) + 0.25 * math.sin(p3 * 6.2832)
            env = min(1.0, i / (0.03 * SYN_RATE)) * min(1.0, (ln - i) / (0.06 * SYN_RATE))
            buf[idx] += v * env * vol

    D = 62 + shift  # D4 (other keys: shifted)
    # --- 1. opening: organ toccata gesture -------------------------------------------------------
    t = 0
    for octave in (0, -12):
        for k, (m, ln) in enumerate([(9, 1), (7, 1), (9, 6)]):        # mordent on A, held
            organ(t, ln, D + octave + m + 12, 0.07)
            t += ln
        for m in (7, 5, 4, 2, 1):                                     # G F E D C# ...
            organ(t, 1, D + octave + m + 12, 0.07)
            t += 1
        organ(t, 6, D + octave + 12, 0.07)                            # ... D, held
        t += 8
    for m in (-23, -11):                                              # low D pedal
        organ(t, 14, D + m, 0.06)
    for k, m in enumerate((1, 4, 7, 10)):                             # rolled C#dim7 (C# E G Bb)
        organ(t + k, 12 - k, D + m, 0.05)
    t = bars_intro * 16

    # --- 2. invention: circle of fifths in D minor ------------------------------------------------
    # chord = (bass root offset from D, chord tones above D)
    chords = [(0, (0, 3, 7)), (5, (5, 10, 14)), (-2, (-2, 2, 5)), (3, (3, 7, 10)),       # Dm Gm C F
              (-4, (-4, 0, 3)), (2, (2, 5, 8)), (7, (7, 11, 14, 17)), (0, (0, 3, 7)),    # Bb Edim A7 Dm
              (0, (0, 3, 7)), (-5, (-5, -2, 2)), (-2, (-2, 2, 5)), (3, (3, 7, 10)),       # Dm Gm C F
              (-4, (-4, 0, 3)), (-7, (-7, -3, 0)), (7, (7, 11, 14, 17)), (0, (0, 3, 7))]  # Bb Gm(6) A7 Dm
    scale = [0, 2, 3, 5, 7, 8, 10, 11]  # D harmonic-ish minor (C# leading tone)

    def walk(a, b):
        """Stepwise scale notes from a toward b (exclusive), Bach-style running sixteenths."""
        out = []
        cur = a
        for _ in range(3):
            if cur == b:
                break
            direction = 1 if b > cur else -1
            nxt = cur + direction
            while (nxt % 12) not in [x % 12 for x in scale] and abs(nxt - cur) < 3:
                nxt += direction
            out.append(nxt)
            cur = nxt
        return out

    rnd = random.Random(seed)
    for bar, (root, tones) in enumerate(chords):
        base = t + bar * 16
        hi = [x + 12 for x in tones] + [tones[0] + 24]
        # right hand: 4 beats of 4 sixteenths, chord tone then a run toward the next chord tone
        figure = []
        for beat in range(4):
            a = D + hi[(beat + bar) % len(hi)]
            b = D + hi[(beat + bar + 1) % len(hi)]
            cell = [a] + walk(a, b)
            while len(cell) < 4:
                cell.append(cell[-1] + (-12 if cell[-1] > D + 24 else 0) if rnd.random() < 0.5 else a)
            figure.extend(cell[:4])
        for k, m in enumerate(figure):
            harpsichord(base + k, 1, m, 0.10)
        # left hand: walking eighths (root, fifth, octave, approach to the next root)
        nxt_root = chords[(bar + 1) % len(chords)][0]
        bass = [root, root + 7, root + 12, root + 7, root, root + 3, root + 5, nxt_root + (1 if nxt_root < root else -1)]
        for k, m in enumerate(bass):
            harpsichord(base + k * 2, 2, D - 24 + m, 0.12)
        if bar % 4 == 3:  # an organ breath under every fourth bar
            organ(base, 16, D - 12 + root, 0.03)
    t += bars_inv * 16

    # --- 3. cadence over a pedal: Gm - A7 - D major (Picardy third) -------------------------------
    organ(t, bars_end * 16 + 6, D - 24, 0.07)                           # held low D
    for bar, tones in enumerate([(5, 10, 14), (7, 11, 14, 17), (7, 13, 16, 19), (12, 16, 19, 24)]):
        base = t + bar * 16
        for k in range(16):
            harpsichord(base + k, 1, D + tones[k % len(tones)] + (12 if k >= 8 and bar < 3 else 0), 0.09)
        if bar == 3:
            for m in tones:
                organ(base, 22, D + m, 0.045)
    peak = max(1e-6, max(abs(x) for x in buf))
    g = 0.85 / peak
    return [x * g for x in buf]


# =========================================================================== the Blackout's song
def compose_horror(seed=666, dur=48.0):
    """BLACKOUT: no tune, just dread. A low drone beating against itself under a breath of wind, a heartbeat that
    speeds up and calms down, a two-note bell (a tritone) now and then, and scraping string screeches rising out of
    nowhere. Everything wraps round, so it loops without a seam."""
    rnd = random.Random(seed)
    R = SYN_RATE
    n = int(dur * R)
    tau = 6.283185307
    buf = [0.0] * n
    sin = math.sin
    lp = 0.0
    for i in range(n):  # drone + wind
        t = i / R
        swell = 0.55 + 0.45 * sin(t * tau / 16.0)
        v = (sin(tau * 41.2 * t) + 0.8 * sin(tau * 43.65 * t) + 0.3 * sin(tau * 82.4 * t + sin(t * 0.7) * 2)) * 0.16
        lp += (rnd.uniform(-1, 1) - lp) * 0.02
        buf[i] = v * swell + lp * 0.55 * (0.6 + 0.4 * sin(t * tau / 12.0))

    def add(start, length, fn):
        s0 = int(start * R)
        for j in range(int(length * R)):
            buf[(s0 + j) % n] += fn(j / R)

    t = 0.5
    while t < dur - 0.4:  # the heartbeat: lub-dub, 52 -> 84 bpm and back over the loop
        bpm = 52 + 32 * (0.5 - 0.5 * math.cos(t / dur * tau))
        for off, vol in ((0.0, 0.9), (0.22, 0.6)):
            add(t + off, 0.3, lambda x, vol=vol: vol * math.exp(-x * 14) * sin(tau * (52 - 30 * x) * x))
        t += 60.0 / bpm
    for k in range(6):  # the bell: E flat, then A (a tritone)
        for j, f in enumerate((311.1, 440.0)):
            def bell(x, f=f):
                e = math.exp(-x * 1.4)
                return 0.16 * e * (sin(tau * f * x) + 0.5 * sin(tau * f * 2.76 * x) * math.exp(-x * 2)
                                   + 0.25 * sin(tau * f * 5.4 * x) * math.exp(-x * 4))
            add(3.0 + k * 8.0 + j * 1.1, 3.2, bell)
    for k in range(5):  # screeches: three detuned saws gliding up, with vibrato, swelling in and out
        start = rnd.uniform(0, dur)
        f0 = rnd.uniform(1100, 1500)
        st = {"lp": 0.0, "ph": [0.0, 0.0, 0.0]}

        def screech(x, f0=f0, st=st):
            env = sin(math.pi * min(1.0, x / 2.6)) ** 2
            f = f0 * (1 + 0.15 * x / 2.6) * (1 + 0.02 * sin(x * 37))
            v = 0.0
            for q, det in enumerate((1.0, 1.013, 0.987)):
                st["ph"][q] = (st["ph"][q] + f * det / R) % 1.0
                v += 2 * st["ph"][q] - 1
            st["lp"] += (v - st["lp"]) * 0.25
            return 0.05 * env * st["lp"]
        add(start, 2.6, screech)
    peak = max(1e-6, max(abs(x) for x in buf))
    g = 0.85 / peak
    return [x * g for x in buf]


SONG_DIR = os.path.join(ROOT, "assets", "music")  # every generated song, shipped as a file (tools/export_music.py)
SONG_MANIFEST = os.path.join(SONG_DIR, "songs.json")  # name -> song_key() of the recipe each file was made from


def song_key(name):
    """A fingerprint of how a song is made: its spec and the composers' revisions. A shipped file whose key no longer
    matches is stale (the game makes the song itself instead, and tools/maptest.py says to re-export)."""
    import zlib
    spec = TRACKS[name]
    return "%08x" % zlib.crc32(repr(sorted(spec.items())).encode() + b"/%d/%d" % (MUSIC_VERSION, STYLED_REV))


def render_track(name):
    """One song's samples (float mono at SYN_RATE)."""
    spec = TRACKS[name]
    if spec.get("custom") == "bach":
        return compose_bach(spec.get("shift", 0), spec.get("bpm", 76), spec.get("seed", 1685))
    if spec.get("style"):
        from .music_styles import compose_styled
        return compose_styled(spec)
    if spec.get("custom") == "horror":
        return compose_horror(spec.get("seed", 666))
    return compose(spec)


def shipped_songs():
    """{name: path} of the songs in assets/music that are up to date."""
    try:
        import json
        with open(SONG_MANIFEST, encoding="utf-8") as f:
            keys = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for name, key in keys.items():
        path = os.path.join(SONG_DIR, name + ".wav")
        if name in TRACKS and key == song_key(name) and os.path.exists(path):
            out[name] = path
    return out


def write_song_wav(path, samples):
    """A song as it ships: 16-bit mono at SYN_RATE, the rate it is made at (a quarter of write_wav's size, no loss)."""
    buf = array.array("h", (int(max(-1.0, min(1.0, s)) * 32000) for s in samples))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SYN_RATE)
        w.writeframes(buf.tobytes())


def write_wav(path, samples):
    raw = to_pcm(samples)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(MIX_RATE)
        w.writeframes(raw)


# =========================================================================== engine
MUSIC_GAIN = 0.5  # all music sits 50% below the music volume setting
# The generated songs are mixed quieter than the hand-made tracks (Ali's, the Celestial's): they play at GEN_GAIN x
# MUSIC_GAIN (v0.24: they were at MUSIC_GAIN too, and came out several times quieter than everything else), and
# SONG_TRIM evens out the ones mixed louder or quieter than the rest, as heard (above ~250 Hz; the Void's drones are
# mostly bass). tools/maptest.py generated_songs_loud_enough checks them all.
GEN_GAIN = 2.0
SONG_TRIM = {"void_b": 2.6, "void_c": 2.0, "blackout": 3.5, "ballroom": 0.45, "ballroom_b": 0.5, "ballroom_c": 0.5}


def music_gain(name):
    """How loud a track plays, x the music volume setting."""
    if name in TRACKS:
        return MUSIC_GAIN * GEN_GAIN * SONG_TRIM.get(name, 1.0)
    return MUSIC_GAIN


class Audio:
    VOICE_CHANNELS = 8

    def __init__(self, settings):
        self.settings = settings
        self.ok = False
        self.sounds = {}
        self.cool = {}
        self.record = None  # list -> network event recording (host)
        self.ear = None  # (world x, y of the listener, world width of the screen): set by World.update_camera
        self.music_ready = {}
        self.current_track = None
        self.wanted_track = None
        self._switch_at = None  # pending track switch: load once the old track has faded out
        try:
            pygame.mixer.init(MIX_RATE, -16, 2, MIX_BUFFER)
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
                    snd = pygame.mixer.Sound(buffer=to_pcm(synth(layers, dur, pitch)))
                    snd.set_volume(SFX_TRIM.get(name, 1.0))
                    variants.append(snd)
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
            self._load(name)
        if not self.sounds.get(name):
            return
        return self._play_loaded(name, min_gap, pos)

    def preload(self, names):
        """Decode these sounds in the background (the Celestial's and the Void's files take up to ~40 ms each to
        decode, which used to stall the frame that first played them)."""
        todo = [n for n in names if n not in self.sounds]
        if not self.ok or not todo:
            return

        def work():
            for n in todo:
                if n not in self.sounds:
                    self._load(n)
        threading.Thread(target=work, daemon=True).start()

    def preload_celestial(self):
        """The Celestial's sounds (files when present, stand-ins otherwise), decoded during her cocoon intro instead of
        the first time each plays in the fight (up to ~40 ms each)."""
        names = []
        for folder, prefix in (("celestial", "cel/"),):
            d = os.path.join(ROOT, "assets", "sounds", folder)
            if os.path.isdir(d):
                names += [prefix + os.path.splitext(f)[0] for f in sorted(os.listdir(d))
                          if f.endswith((".ogg", ".wav")) and "Music" not in f and "Intro" not in f]
        self.preload(names)

    def _load(self, name):
        """Decode one sound into self.sounds (nothing when its file is missing)."""
        self.sounds[name] = []
        path = os.path.join(ROOT, "assets", "sounds", name.replace("cel/", "celestial/") + ".ogg")
        if not os.path.exists(path) and os.path.exists(path[:-4] + ".wav"):
            path = path[:-4] + ".wav"
        try:
            snd = pygame.mixer.Sound(path)
            if name.startswith("cel/"):
                snd.set_volume(CEL_VOID_VOL)  # The Celestial's sounds sit well below the rest of the mix
            elif name.startswith("void/"):
                snd.set_volume(VOID_VOL * VOID_TRIM.get(name, 1.0))  # the Void enemies' and events' sounds sit lower still
            self.sounds[name] = [snd]
        except (pygame.error, FileNotFoundError):
            pass

    def _play_loaded(self, name, min_gap, pos):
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
        ch.set_volume(*self.pan_volumes(pos, v))
        return ch, snd  # so a caller can cut exactly this copy later (stop_copies)

    def pan_volumes(self, pos, v=1.0):
        """(left, right) volume of a sound at world `pos` (None, or no listener yet: both full): panned by its x against
        the listener, full out to HEAR_FULL screen widths away and fading to nothing at HEAR_MAX (so the far side of a
        big map, e.g. a teammate's fight in co-op, stays quiet)."""
        if pos is None or self.ear is None:
            return v, v
        ear_x, ear_y, span = self.ear
        dx, dy = pos[0] - ear_x, pos[1] - ear_y
        d = math.hypot(dx, dy) / span
        if d >= HEAR_MAX:
            return 0.0, 0.0
        v *= 1.0 if d <= HEAR_FULL else 1.0 - (d - HEAR_FULL) / (HEAR_MAX - HEAR_FULL)
        pan = max(0.0, min(1.0, 0.5 + dx / span))  # 0 left .. 1 right of the listener
        return v * min(1.0, 1.6 * (1 - pan)), v * min(1.0, 1.6 * pan)

    @staticmethod
    def stop_copies(copies):
        """Cut the given (channel, sound) copies if they are still playing (local only)."""
        for ch, snd in copies:
            try:
                if ch.get_busy() and ch.get_sound() is snd:
                    ch.stop()
            except (pygame.error, AttributeError):
                pass

    # -------------------------------------------------------------- music
    def _path(self, name):
        rev = f"s{STYLED_REV}" if TRACKS.get(name, {}).get("style") else ""  # a styled song's own revision
        return os.path.join(CACHE_DIR, f"music_{name}_v{MUSIC_VERSION}{rev}.wav")

    def _build_music(self):
        first = ["menu", "floor0", "boss", "blackout", "floor1", "floor2", "void", "floor3", "ballroom", "final_gen",
                 "celestial_gen"]  # the last two stand in for the songs the public build leaves out
        todo = first + [n for n in TRACKS if n not in first]
        shipped = shipped_songs()
        for name, path in shipped.items():  # the songs that ship in assets/music: nothing to make
            self.music_ready[name] = path
        try:  # and the copies older versions made of them in the cache go (they took up to ~200 MB)
            for f in os.listdir(CACHE_DIR):
                if f.startswith("music_") and f.endswith((".wav", ".wav.part")) and f[6:].rsplit("_v", 1)[0] in shipped:
                    os.remove(os.path.join(CACHE_DIR, f))
        except OSError:
            pass
        todo = [n for n in todo if n not in self.music_ready]
        while todo:
            w = self.wanted_track
            name = w if w in todo else todo[0]  # a track the game is waiting for jumps the queue
            todo.remove(name)
            path = self._path(name)
            try:
                if not os.path.exists(path):  # (not shipped, or the shipped file is stale): made here, once
                    samples = render_track(name)
                    write_wav(path + ".part", samples)
                    os.replace(path + ".part", path)
                self.music_ready[name] = path
            except Exception:  # never let music generation crash the game
                pass

    def music(self, name, exact=False):
        """Request a track; it starts as soon as it has been generated (until then its family's track plays:
        "boss_marcel" -> "boss", "floor1_b" -> "floor1"). exact (the cheat menu's sound tester): just that song,
        looped, no stand-in while it is made and no floor shuffle."""
        self.wanted_track = name
        self.exact = exact

    def catalog(self):
        """Every sound in the game, for the cheat menu's sound tester: (effects, songs). Effects are the synthesized
        ones plus the Celestial's ("cel/...") and the Void's ("void/...") files; songs are every generated track plus
        the ones read from files (the finals, the Celestial's)."""
        fx = sorted(SFX)
        for folder, prefix in (("celestial", "cel/"), ("void", "void/")):
            d = os.path.join(ROOT, "assets", "sounds", folder)
            if os.path.isdir(d):
                fx += [prefix + os.path.splitext(f)[0] for f in sorted(os.listdir(d))
                       if f.endswith((".ogg", ".wav")) and "Music" not in f and "Intro" not in f]
        songs = sorted(set(TRACKS) | set(self.music_ready))
        return fx, songs

    def set_paused(self, paused):
        """A paused (frozen) game: every sound effect AND the music pause with it; unpausing resumes both."""
        if paused == getattr(self, "paused", False):
            return
        self.paused = paused
        if not self.ok:
            return
        try:
            if paused:
                pygame.mixer.pause()
                pygame.mixer.music.pause()
            else:
                pygame.mixer.unpause()
                pygame.mixer.music.unpause()
        except pygame.error:
            pass

    def update(self):
        if not self.ok or getattr(self, "paused", False):
            return
        try:
            k = getattr(self, "preview_gain", 1.0) if getattr(self, "exact", False) else 1.0  # (the sound tester's slider)
            pygame.mixer.music.set_volume(min(1.0, self.vol("music") * music_gain(self.current_track) * k))
        except pygame.error:
            return
        w = self.wanted_track
        exact = getattr(self, "exact", False)
        if w in TRACKS and w not in self.music_ready and not exact:  # a new generated track still being made: its family's plays
            fam = w.split("_")[0]
            if fam in self.music_ready:
                w = fam
        if w == "silence" and self.current_track != "silence":
            pygame.mixer.music.fadeout(1200)
            self.current_track = "silence"
            return
        loops = -1
        fam = None if exact else PLAYLISTS.get(w)
        if fam is not None:  # a floor: one of its songs, at random; when it has played twice, a different one
            ready = [t for t in fam if t in self.music_ready]
            if not ready:
                return
            loops = 1
            if self.current_track in fam and self._switch_at is None:
                if pygame.mixer.music.get_busy():
                    return
                self._pick = random.choice([t for t in ready if t != self.current_track] or ready)
                self.current_track = None  # nothing is playing: the switch below starts the next song at once
            elif getattr(self, "_pick", None) not in ready:
                self._pick = random.choice(ready)
            w = self._pick
        if w and w != self.current_track and w in self.music_ready:
            # Fade the old track out first and load the new one on a later frame: SDL's music.load blocks until a
            # running fade-out has finished, which froze the game for ~0.5 s at every switch (boss start / end).
            try:
                now = time.monotonic()
                if self._switch_at is None:
                    if pygame.mixer.music.get_busy():
                        pygame.mixer.music.fadeout(400)
                        self._switch_at = now + 0.45
                        return
                    self._switch_at = now
                if now < self._switch_at and pygame.mixer.music.get_busy():
                    return
                self._switch_at = None
                pygame.mixer.music.load(self.music_ready[w])
                pygame.mixer.music.play(loops, fade_ms=900)
                self.current_track = w
            except pygame.error:
                self._switch_at = None
                self.current_track = w

    def wait_music(self, timeout=60):
        if self.ok:
            self._thread.join(timeout)
