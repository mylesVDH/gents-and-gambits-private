"""Tiny synthesized sound effects (no audio files needed, no numpy)."""
import array
import math
import random
import pygame

RATE = 22050


def _tone(freq0, freq1, dur, vol=0.4, wave="square", noise=0.0, decay=3.0):
    n = int(RATE * dur)
    buf = array.array("h")
    phase = 0.0
    for i in range(n):
        t = i / n
        f = freq0 + (freq1 - freq0) * t
        phase += f / RATE
        if wave == "square":
            v = 1.0 if (phase % 1.0) < 0.5 else -1.0
        elif wave == "saw":
            v = 2.0 * (phase % 1.0) - 1.0
        elif wave == "tri":
            v = 4.0 * abs((phase % 1.0) - 0.5) - 1.0
        else:
            v = math.sin(phase * 2 * math.pi)
        if noise:
            v = v * (1 - noise) + random.uniform(-1, 1) * noise
        env = math.exp(-decay * t) * min(1.0, i / 60.0)
        buf.append(int(max(-1, min(1, v * env * vol)) * 32767))
    return buf


class Sound:
    def __init__(self):
        self.ok = False
        self.sounds = {}
        self.cool = {}
        try:
            pygame.mixer.init(RATE, -16, 1, 512)
            self.ok = True
        except pygame.error:
            return
        specs = {
            "shoot": (900, 500, 0.06, 0.18, "square", 0.1, 5),
            "shoot_heavy": (300, 90, 0.16, 0.35, "saw", 0.4, 4),
            "hit": (500, 200, 0.05, 0.22, "square", 0.3, 6),
            "kill": (400, 60, 0.18, 0.3, "saw", 0.5, 4),
            "hurt": (220, 80, 0.25, 0.45, "saw", 0.3, 3),
            "dash": (200, 700, 0.12, 0.2, "sine", 0.6, 3),
            "coin": (1200, 1800, 0.1, 0.25, "square", 0.0, 4),
            "pickup": (600, 1200, 0.18, 0.3, "tri", 0.0, 2),
            "item": (400, 1600, 0.45, 0.32, "tri", 0.0, 1.5),
            "door": (120, 60, 0.3, 0.35, "saw", 0.6, 3),
            "explode": (160, 30, 0.45, 0.5, "saw", 0.8, 3),
            "enemy_shot": (700, 400, 0.05, 0.1, "sine", 0.0, 5),
            "boss": (80, 50, 1.0, 0.5, "saw", 0.3, 1.5),
            "reload": (300, 500, 0.12, 0.2, "square", 0.2, 4),
            "blank": (1500, 100, 0.5, 0.4, "sine", 0.5, 2),
            "slots": (800, 900, 0.3, 0.25, "square", 0.0, 1),
            "zap": (1800, 300, 0.12, 0.2, "saw", 0.5, 4),
            "select": (700, 900, 0.07, 0.2, "square", 0.0, 4),
        }
        for name, s in specs.items():
            try:
                self.sounds[name] = pygame.mixer.Sound(buffer=_tone(*s).tobytes())
            except pygame.error:
                pass

    def play(self, name, min_gap=0.03):
        if not self.ok or name not in self.sounds:
            return
        now = pygame.time.get_ticks() / 1000
        if now - self.cool.get(name, -1) < min_gap:
            return
        self.cool[name] = now
        self.sounds[name].play()
