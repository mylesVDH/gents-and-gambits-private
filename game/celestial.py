"""THE CELESTIAL - boss of The Void (floor 5; one of its 4 boss rooms, behind the pylon rooms). Modelled on NULLSCAPE's Celestial.

Structure (see docs/research/the_celestial.md):
  * Cocoon intro with her monologue -> eyes open -> breaks free (scream). Shields are handed out by lobby size.
  * Phases by HP (NULLSCAPE uses gift progress, this game has no gifts):
        1   (100-85%)  FALL, void implosions, CUTTER, CRUMBLE ...
        1.2 ( 85-55%)  FUTILE, BITTER, CEASE join in
        1.6 ( 55-30%)  DEATH IN BLOOM, CUTTER+CRUMBLE, IN VAIN. (memory slicers)
        2   ( 30- 0%)  desperation: roar, skybox changes, NO ESCAPE, SUPER (triple) CUTTER, SILENCE daggers,
                        BITTER 3 stars, 360 DEATH IN BLOOM
    Each phase runs the exact attack rotation from the community guide, then repeats.
  * She targets one player and switches every two attacks (or when the target goes down). [CS] attacks hit every
    player individually; non-targeted players get the lighter variant (the parenthesised one in the guide).
  * Reality-break pylons stand in The Void's 3 pylon rooms; each charged pylon counts as a beaten boss (a Boss Key).
Dialogue is original (written in her voice), not copied from NULLSCAPE.
"""
import json
import math
import os
import random
import pygame
from .settings import W, H, ROOM, ROOM_OUTER, VIEW, SPRITE_DIR
from .util import V, vec_from_angle, draw_text, wrap_text
from .enemies import Enemy
from .entities import Interactable, Beam
from .finalboss import AliEngine, SZ, S, PT

PINK = (255, 90, 200)
RED = (235, 40, 70)
TAU = math.tau

INTRO_LINES = ["...SO. THE INSECTS FOUND THEIR WAY DOWN.",
               "YOU CRAWLED THROUGH EVERY FLOOR OF THIS DREAMING WORLD, CHASING LIGHT.",
               "EVERY STEP ONLY SANK YOU DEEPER INTO THE VOID.",
               "A FLOWER THAT BLOOMS IN THE DARK STILL WITHERS.",
               "COME, THEN. WILT WITH ME."]
PHASE2_LINES = ["ENOUGH."]
DEFEAT_LINES = ["...SO YOUR PETALS DID NOT FALL.",
                "THE LIGHT YOU CARRY BURNS BRIGHTER THAN I REMEMBERED.",
                "TAKE IT. TAKE MY BLOSSOM.",
                "BUT THE VOID DOES NOT FORGET A FLOWER THAT REFUSES TO WILT.",
                "I REMAIN HERE.",
                "STILL WATCHING."]
PYLON_LINES = [["...", "WHO STIRS THE VOID FROM ITS SLUMBER?", "TURN BACK, LITTLE INSECTS."],
               ["YOU AGAIN.", "EVERY PYLON YOU WAKE SHAKES MY GARDEN.", "DO NOT PERSIST."],
               ["YOUR CURIOSITY IS A DISEASE.", "THE DEEPER YOU FALL, THE CLOSER I GROW."],
               ["VERY WELL.", "IF YOU SEEK AN ANSWER, FIND IT AT THE BOTTOM."]]

# After each Void pylon she appears and speaks. Original lines in her voice that follow the beats of her
# NULLSCAPE pylon encounters (woken and annoyed -> contempt -> the endless void -> "you are nothing" -> the threat);
# her actual script lives on the NULLSCAPE wiki and is not copied here.
VISION_LINES = [
    ["...", "WHO DARES?", "I WAS DREAMING. YOUR SMALL, LOUD FEET WOKE ME.", "CRAWL BACK TO YOUR LITTLE GARDEN, PESTS.",
     "I WILL NOT WARN YOU TWICE."],
    ["AGAIN.", "YOU RETURN LIKE ROT TO A ROOT.", "LOOK AROUND YOU. NO EDGE. NO FLOOR. NO END.",
     "WHATEVER YOU THINK YOU ARE, IT DOES NOT REACH THIS FAR.", "COME DOWN, THEN. I WILL TEACH YOU YOUR SIZE."],
]

ROTATIONS = {
    1: ["FALL", "VIMP", "CUTTER", "CRUMBLE", "VIMP", "FALL", "CUTTER", "CRUMBLE"],
    2: ["FUTILE_MINIPC", "VIMP", "FALL", "CRUMBLE", "VIMP", "CUTTER", "BITTER_CRUMBLE", "VIMP", "CEASE"],
    3: ["DIB", "VIMP", "FUTILE_FALL", "CEASE", "CUTTER_CRUMBLE", "VIMP", "BITTER_CRUMBLE", "MEMORY", "VIMP",
        "FUTILE_MINIPC", "CEASE", "CUTTER_CRUMBLE", "BITTER_FALL", "VIMP"],
    4: ["NO_ESCAPE_DF", "VIMP", "SUPER_CUTTER", "CEASE", "BITTER_FALL", "DAGGER_BEAM_SUPER", "VIMP",
        "NO_ESCAPE_CRUMBLE", "CEASE", "SUPER_CUTTER", "BITTER3", "NO_ESCAPE_DF", "CEASE", "DIB_CRUMBLE",
        "NO_ESCAPE_DF", "VIMP", "SUPER_CUTTER", "CEASE", "BITTER_FALL", "VIMP_DAGGER", "DIB360", "CEASE", "BITTER3",
        "DIB_CRUMBLE"],
}
# Attack name cards. The cutters have no name card or voice line, so they stay silent.
NAMES = {"FALL": "FALL.", "VIMP": "", "CUTTER": "", "CRUMBLE": "CRUMBLE.", "FUTILE": "FUTILE.",
         "BITTER": "BITTER.", "CEASE": "CEASE.", "DIB": "DEATH IN BLOOM.", "MEMORY": "IN VAIN.",
         "NO_ESCAPE": "NO ESCAPE.", "SUPER_CUTTER": "", "DAGGER": "SILENCE.", "BITTER3": "BITTER.",
         "DIB360": "DEATH IN BLOOM."}
PHASE_AT = [(0.85, 2), (0.55, 3), (0.30, 4)]


# =============================================================================== sprite frames
_FRAMES = {}


def frames(name, size):
    key = (name, size)
    if key in _FRAMES:
        return _FRAMES[key]
    base = os.path.join(SPRITE_DIR, "Celestial")
    try:
        meta = json.load(open(os.path.join(base, "frames.json")))[name]
        strip = pygame.image.load(os.path.join(base, name + ".png")).convert_alpha()
        fs = strip.get_height()
        out = []
        for i in range(meta["frames"]):
            fr = strip.subsurface((i * fs, 0, fs, fs))
            out.append(pygame.transform.smoothscale(fr, (size, size)))
        durs = meta["durs"]
    except (OSError, KeyError, ValueError, pygame.error):  # a missing file: a placeholder
        from .assets import missing_image
        out, durs = [missing_image(size)], [0.1]
    _FRAMES[key] = (out, durs)
    return _FRAMES[key]


def image(name, size=None):
    key = ("img", name, size)
    if key not in _FRAMES:
        try:
            im = pygame.image.load(os.path.join(SPRITE_DIR, "Celestial", name + ".png")).convert_alpha()
            if size:
                im = pygame.transform.smoothscale(im, size)
        except (OSError, pygame.error):  # a missing file: a placeholder
            from .assets import missing_image
            im = missing_image(*(size or (64, 64)))
        _FRAMES[key] = im
    return _FRAMES[key]


# =============================================================================== boss entity

def _smooth(pts):
    """One pass of Chaikin corner cutting: turns the sampled path into a smooth curve (ends kept)."""
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        out.append((ax * 0.75 + bx * 0.25, ay * 0.75 + by * 0.25))
        out.append((ax * 0.25 + bx * 0.75, ay * 0.25 + by * 0.75))
    out.append(pts[-1])
    return out


def _offset_along(path, side, length):
    """The first `length` px of a path (newest first), shifted sideways by `side` px along its local normal."""
    out = []
    walked = 0.0
    for k in range(len(path)):
        a = path[max(0, k - 1)]
        b = path[min(len(path) - 1, k + 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        d = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / d, tx / d
        if k > 0:
            seg = math.dist(path[k - 1], path[k])
            if walked + seg > length:  # cut the last segment to the exact length
                f = (length - walked) / (seg or 1.0)
                px = path[k - 1][0] + (path[k][0] - path[k - 1][0]) * f
                py = path[k - 1][1] + (path[k][1] - path[k - 1][1]) * f
                out.append((px + nx * side, py + ny * side))
                break
            walked += seg
        out.append((path[k][0] + nx * side, path[k][1] + ny * side))
    return out

class CelestialBoss(Enemy):
    boss = True

    def __init__(self, run, engine):
        from . import content as C
        C.ENEMIES["_boss_celestial"] = dict(sprite="Celestial/Portrait", name="THE CELESTIAL", ai="boss", hp=1,
                                            speed=90, dmg=20, height=260, cost=0, gold=0)
        super().__init__(run, "_boss_celestial", V(ROOM.centerx, ROOM.top + 150))
        self.engine = engine
        self.bid = "celestial"
        self.name = "THE CELESTIAL"
        # not part of the game-wide C.HARDER boost: she keeps her HP (3500, was 2400)
        self.hp = self.max_hp = 3500 * run.hp_mult(harder=False) * run.coop_boss_scale() * (1 + 0.25 * run.loop)
        self.radius = 78
        self.spawn_t = 0.0
        self.active = True
        self.invuln = True
        self.home = V(ROOM.centerx, ROOM.top + 150)

    def update(self, dt, run):
        self.stun_t = 0.0
        self.knock = V()
        self.chill_t = 0.0
        self.burn_t = 0.0
        super().update(dt, run)

    def contact_enabled(self):
        return False  # she floats above the arena

    def think(self, dt, run):
        self.t += dt
        gliding = getattr(self, "glide_t", 0) > 0
        if gliding:  # floating over to (or away from) the DEATH IN BLOOM spot: fast, no wobble
            self.glide_t -= dt
            tgt = V(self.home)
            if random.random() < 0.5:
                run.fx.trail(self.pos + V(random.uniform(-30, 30), random.uniform(-40, 20)), PINK, 5, 0.5)
        else:
            tgt = self.home + V(math.sin(self.t * 0.7) * 40, math.sin(self.t * 1.1) * 14)
        d = tgt - self.pos
        if d.length() > 2:
            sp = 480 if gliding else self.speed
            self.steer(d.normalize() * min(sp, d.length() * 3), dt, 6 if gliding else 3)

    def on_death(self, run):
        self.engine.beaten()

    def draw(self, surf, off, assets):
        self.engine.draw_boss(surf, self, off, assets)


# =============================================================================== pylons (The Void subs 1-2)
class Pylon(Interactable):
    """Stand near it to awaken it. Each awakening breaks reality for a moment and she speaks.

    surv=1: the 'boss' of a Void pylon room (3 per floor, each worth a Boss Key). A big pylon in the middle of the boss room that takes
    ~30 s of standing next to it to charge, while hard waves keep coming. Charged = the room is won."""
    radius = 30
    solid = True
    CHARGE = 6.0
    CHARGE_SURV = 30.0
    NEAR = 90
    NEAR_SURV = 150

    def __init__(self, pos, surv=0):
        super().__init__(pos)
        self.charge = 0.0
        self.done = 0
        self.surv = surv

    def need(self):
        return self.CHARGE_SURV if self.surv else self.CHARGE

    def prompt(self, run, player):
        if self.done:
            return "The pylon hums. Something below is awake."
        verb = "charge" if self.surv else "awaken"
        return f"Stand near the pylon to {verb} it  ({int(100 * self.charge / self.need())}%)"

    def update(self, dt, run):
        super().update(dt, run)
        if self.done:
            return
        reach = self.NEAR_SURV if self.surv else self.NEAR
        near = [p for p in run.alive_players() if p.pos.distance_to(self.pos) < reach]
        if near:
            self.charge += dt * (1 + 0.3 * (len(near) - 1))
            if int(self.t * 4) % 4 == 0:
                run.fx.trail(self.pos + V(random.uniform(-14, 14), -40), PINK, 5, 0.6)
            if self.charge >= self.need():
                if self.surv:
                    self.done = 1
                    run.pylon_awakened(self)
                    return
                self.done = 1
                n = getattr(run, "pylons_done", 0)
                run.pylons_done = n + 1
                run.sound.play("cel/Celestial_Beacon_Fakeout", pos=self.pos)
                run.fx.ring(self.pos, 260, PINK, 0.8)
                run.fx.add_shake(10)
                from . import content as C
                for p in run.players:
                    p.essence += C.ESSENCE_PYLON
                for line in PYLON_LINES[min(n, len(PYLON_LINES) - 1)]:
                    run.toast(line, PINK)
                for w in range(3):  # reality break: huge pink beams top to bottom
                    for i in range(4):
                        x = random.uniform(ROOM.left + 40, ROOM.right - 40)
                        run.beams.append(Beam((x, ROOM.top), math.pi / 2, ROOM.h, 56, 18 * run.dmg_mult(), 0.35,
                                              "enemy", telegraph=1.0 + w * 1.4, color=PINK))
        else:
            self.charge = max(0.0, self.charge - dt * (0.5 if self.surv else 0.3))

    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        big = 1.8 if self.surv else 1.0
        if self.surv and not self.done:  # the zone you have to hold
            reach = self.NEAR_SURV
            ring = pygame.Surface((reach * 2 + 4, reach * 2 + 4), pygame.SRCALPHA)
            a = int(40 + 25 * math.sin(self.t * 3))
            pygame.draw.circle(ring, (255, 90, 200, a // 3), (reach + 2, reach + 2), reach)
            pygame.draw.circle(ring, (255, 90, 200, a + 60), (reach + 2, reach + 2), reach, 2)
            surf.blit(ring, (x - reach - 2, y - reach - 2))
        if self.done and y >= 1:  # its light, from the top of the screen down (none when it's above the screen)
            beam = pygame.Surface((int(14 * big), int(y)), pygame.SRCALPHA)
            beam.fill((255, 90, 200, int(110 + 60 * math.sin(self.t * 4))))
            surf.blit(beam, (x - 7 * big, 0))
        pts = [(x, y - 56 * big), (x + 20 * big, y - 6 * big), (x, y + 22 * big), (x - 20 * big, y - 6 * big)]
        pygame.draw.polygon(surf, (6, 0, 10), pts)
        pygame.draw.polygon(surf, PINK if self.done else (150, 80, 200), pts, 3)
        if not self.done and self.charge > 0:
            k = self.charge / self.need()
            r = 40 * big
            pygame.draw.arc(surf, PINK, (x - r, y - 56 * big, 2 * r, 2 * r), math.pi / 2, math.pi / 2 + TAU * k, 4)


class CelestialVision(Interactable):
    """She appears above a freshly charged pylon, says her piece in her dialogue box, then fades away."""
    radius = 0
    solid = False
    FADE = 0.8
    LINE_T = 3.0

    def __init__(self, pos, seq=0):
        super().__init__(pos)
        self.seq = seq
        self.vt = 0.0
        self._line = -1

    def lines(self):
        return VISION_LINES[min(self.seq, len(VISION_LINES) - 1)]

    def prompt(self, run, player):
        return None

    def total(self):
        return self.FADE * 2 + len(self.lines()) * self.LINE_T

    def update(self, dt, run):
        super().update(dt, run)
        if self.vt == 0.0:
            run.sound.play("cel/Celestial_TP", pos=self.pos)
            run.sound.play("cel/Dialogue_Start")
        self.vt += dt
        i = int((self.vt - self.FADE) // self.LINE_T)
        if 0 <= i < len(self.lines()) and i != self._line:
            self._line = i
            if i > 0:
                run.sound.play(random.choice(["cel/Celestial_Talk_1", "cel/Celestial_Talk_2", "cel/Celestial_Talk_3",
                                              "cel/Celestial_Talk_4", "cel/Celestial_Talk_5", "cel/Celestial_Talk_7",
                                              "cel/Celestial_Talk_8"]))
        if self.vt >= self.total() - self.FADE and self._line != 99:
            self._line = 99
            run.sound.play("cel/Dialogue_End")
            run.sound.play("cel/Celestial_TP", pos=self.pos)
        if self.vt >= self.total():
            self.alive = False

    def draw(self, surf, off, assets):
        vt = self.vt
        k = max(0.0, min(1.0, vt / self.FADE, (self.total() - vt) / self.FADE))
        if k <= 0:
            return
        x, y = self.pos.x + off[0], self.pos.y + off[1] + math.sin(vt * 1.6) * 6
        glow = pygame.Surface((420, 420), pygame.SRCALPHA)
        for r, a in ((200, 30), (150, 45), (100, 60)):
            pygame.draw.circle(glow, (255, 90, 200, int(a * k)), (210, 210), r)
        surf.blit(glow, (x - 210, y - 210))
        fr, durs = frames("Idle", 240)
        total = sum(durs)
        t = vt % total
        acc, img = 0.0, fr[0]
        for f, d in zip(fr, durs):
            acc += d
            if acc > t:
                img = f
                break
        img = img.copy()
        img.set_alpha(int(235 * k))
        surf.blit(img, img.get_rect(center=(x, y)))

    def draw_ui(self, surf, assets):
        """Her dialogue box, drawn above everything else in the room (World calls this last)."""
        vt = self.vt
        k = max(0.0, min(1.0, vt / self.FADE, (self.total() - vt) / self.FADE))
        i = int((vt - self.FADE) // self.LINE_T)
        lines = self.lines()
        if 0 <= i < len(lines):
            line = lines[i]
            shown = line[:int((vt - self.FADE - i * self.LINE_T) * 34)]
            box = pygame.Rect(W // 2 - 380, VIEW.top + 4, 760, 96)  # on screen (ROOM is in map coordinates on the big maps)
            s = pygame.Surface(box.size, pygame.SRCALPHA)
            s.fill((0, 0, 0, int(215 * k)))
            surf.blit(s, box)
            pygame.draw.rect(surf, PINK, box, 2)
            f = assets.font(36, True)
            for j, ln in enumerate(wrap_text(f, shown, box.w - 40)):
                jit = (random.uniform(-1, 1), random.uniform(-1, 1))
                draw_text(surf, f, ln, (box.x + 20 + jit[0], box.y + 16 + j * 32 + jit[1]), (255, 225, 245))
            draw_text(surf, assets.font(20, True), "THE CELESTIAL", (box.right - 12, box.bottom - 6), PINK,
                      "bottomright")


# =============================================================================== the fight
class StandIn:
    """Cheat menu attack test, "Not targeted": a stand-in teammate she always targets instead of you, so you get
    what a non-targeted player gets. It wanders the arena and has no hitbox."""
    pid = -7

    def __init__(self):
        self.pos = V(ROOM.centerx, ROOM.bottom - 120)
        self.vel = V()
        self.alive = True
        self.goal = V(self.pos)

    def update(self, dt):
        d = self.goal - self.pos
        if d.length() < 12:
            self.goal = V(random.uniform(ROOM.left + 120, ROOM.right - 120), random.uniform(ROOM.top + 160,
                                                                                            ROOM.bottom - 80))
            d = self.goal - self.pos
        self.vel = d.normalize() * 170 if d.length() > 1 else V()
        self.pos += self.vel * dt


LOOPING = ("Idle", "Cocoon", "CutterLoop")  # her animations that loop; every other one plays once
BEACONS = 3          # beacons to light every phase before she can be hurt
BEACON_R = 100       # stand within this of a beacon ... (was 64)
BEACON_TIME = 2.0    # ... for this long to light it (was 1 s)


class CelestialEngine(AliEngine):
    """Reuses the hazard engine (beams, zones, marks, daggers...) with her own scheduler, art and sound."""
    POP_HALOS = False  # her own look
    FLAT_DMG = False   # her hits keep scaling with depth

    def __init__(self, run, view=False):
        super().__init__(run, view=True)  # base init without spawning Ali
        snd = getattr(run, "sound", None)
        if snd is not None and hasattr(snd, "preload_celestial"):
            snd.preload_celestial()  # her sounds decode during the cocoon intro, not mid-fight
        self.beacons = []
        self.view = view
        self.mode = "cocoon"   # cocoon | awaken | fight | cue | beaten | done
        self.phase = 1
        self.hit_dmg = 24
        self.anim, self.anim_t, self.anim_speed = "Cocoon", 0.0, 1.0
        self.anim_next = None
        self.lines = []
        self.line = ""
        self.line_c = 0.0
        self.line_hold = 0.0
        self.attack_name = ""
        self.attack_name_t = 0.0
        self.rot_i = 0
        self.target = None
        self.since_switch = 0
        self.main = None
        self.main_wait = 0.0
        self.side = []
        self.gap = 0.0
        self.tp_count = 0
        self.alpha = 255
        self._sky = {}
        self._floor = None
        if not view:
            self.boss = CelestialBoss(run, self)
            run.enemies.append(self.boss)
            self.say_lines(INTRO_LINES)
            self.snd("Celestial_Foley")

    # ---------------------------------------------------------------- utils
    def owns_room(self, room):
        return room.kind == "boss"

    def snd(self, name, gap=0.05):
        pos = self.boss.pos if (self.boss is not None and not self.view) else None
        self.run.sound.play("cel/" + name, gap, pos)

    def say_lines(self, lines):
        self.lines = list(lines)
        self.next_line(first=True)

    def next_line(self, first=False):
        if self.lines:
            self.line = self.lines.pop(0)
            self.line_c = 0.0
            self.line_hold = 1.3 + len(self.line) / 30
            self.snd("Dialogue_Start" if first else random.choice(
                ["Celestial_Talk_1", "Celestial_Talk_2", "Celestial_Talk_3", "Celestial_Talk_4", "Celestial_Talk_5",
                 "Celestial_Talk_7", "Celestial_Talk_8"]), 0.2)
            if first:
                self.snd(random.choice(["Celestial_Talk_1", "Celestial_Talk_2", "Celestial_Talk_3"]), 0.2)
        else:
            if self.line:
                self.snd("Dialogue_End", 0.2)
            self.line = ""

    def play(self, anim, speed=1.0, then=None):
        self.anim, self.anim_t, self.anim_speed, self.anim_next = anim, 0.0, speed, then

    def pid_of(self, pt):
        return pt.p.pid

    def standin(self):
        """The attack test's stand-in target (None unless "Not targeted" was picked)."""
        if self.view or not self.run.options.get("boss_untargeted"):
            return None
        if getattr(self, "_standin", None) is None:
            self._standin = StandIn()
        return self._standin

    def alive_hearts(self):
        al = super().alive_hearts()
        g = self.standin()
        return [(g.pid, PT(g))] + al if g is not None else al

    @property
    def hearts(self):
        h = {str(p.pid): PT(p) for p in self.run.players}
        g = self.standin()
        if g is not None:
            h[str(g.pid)] = PT(g)
        return h

    def tgt_pt(self):
        """Current target (switches every two attacks or when the target goes down)."""
        g = self.standin()
        if g is not None:  # attack test, "Not targeted": the stand-in is always her target
            self.target = g.pid
            return PT(g)
        al = self.alive_hearts()
        if not al:
            return None
        ids = [pid for pid, _ in al]
        if self.target not in ids:
            self.target = random.choice(ids)
            self.since_switch = 0
        return dict(al)[self.target]

    def others(self):
        return [h for pid, h in self.alive_hearts() if pid != self.target]

    def everyone(self):
        return [h for _, h in self.alive_hearts()]

    def ray_px(self, x, y, a, px, warn, act, col="p", fb=0, tact=0, turn=0.0, **kw):
        o = self.ray(x, y, a, px / SZ, warn, act, col, **kw)
        if fb:
            o["fb"] = 1
        if tact:
            o["tact"] = 1
        if turn:
            o["turn"] = turn
        return o

    def lead(self, h, t=0.5):
        p = h.p
        return h["x"] + p.vel.x * t, h["y"] + p.vel.y * t

    def bpos(self):
        b = self.boss
        if b is not None and not b.dead:
            return (b.pos.x, b.pos.y)
        return tuple(self.boss_pos)

    def beaten(self):
        self.mode, self.t = "beaten", 0.0
        self.objs = []
        self.side = []
        self.main = None
        self.spc = {}
        self.flash = 1.0
        self.play("Cocoon", 0.6)
        self.snd("Celestial_screams_really_loudly", 1.0)
        self.run.clear_enemy_bullets(V(self.bpos()), 3000)
        for p in self.run.players:
            p.hit_shield = 0
        self.say_lines(DEFEAT_LINES)

    # ================================================================ update
    def update(self, dt, inputs):
        run = self.run
        self.T += dt
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.attack_name_t = max(0.0, self.attack_name_t - dt)
        self.anim_t += dt * self.anim_speed
        fr, durs = frames(self.anim, 64)
        if self.anim_next and self.anim_t >= sum(durs):
            self.play(self.anim_next)
        elif not self.anim_next and self.anim not in LOOPING and self.anim_t >= sum(durs) + 0.15:
            self.play("Idle")  # a one-shot animation that ended with nothing queued: never freeze on its last frame
        if self.line:
            self.line_c += dt * 34
            if self.line_c >= len(self.line):
                self.line_hold -= dt
                if self.line_hold <= 0:
                    self.next_line()
        skip = any("interact" in inputs.get(p.pid, {}).get("pressed", ()) for p in run.players)
        getattr(self, "m_" + self.mode)(dt, skip)
        self.update_embers(dt)

    def m_cocoon(self, dt, skip):
        if skip and self.line and self.line_c >= len(self.line):
            self.line_hold = 0
        if not self.line and not self.lines:
            self.mode, self.t = "awaken", 0.0
            self.play("EyesOpening", 1.0, then="BreakFree")
            self.snd("Celestial_Chirp1")

    def m_awaken(self, dt, skip):
        if 1.5 <= self.t < 1.5 + dt * 1.5:
            self.snd("Celestial_screams_really_loudly", 1.0)
            self.flash = 0.5
            self.run.fx.add_shake(16)
        if self.t > 3.1:
            self.play("Idle")
            self.mode, self.t = "fight", 0.0
            self.spawn_beacons()  # shielded until the first three beacons are lit
            n = len(self.run.players)
            shields = 2 if n <= 2 else 1 if n <= 5 else 0
            for p in self.run.players:
                p.hit_shield = shields
            if shields:
                self.run.toast(f"THE CELESTIAL GRANTS YOU {shields} SHIELD{'S' if shields > 1 else ''}.", PINK)
            self.gap = 0.8

    # ================================================================ beacons
    def spawn_beacons(self):
        """Every phase she is shielded until three beacons, spawned at random spots, are lit. Stand in a beacon's
        ring for a moment to light it. They have no hitboxes: nothing collides with them."""
        if self.run.options.get("boss_attack"):  # attack test: no shield, so damage can be tested too
            self.beacons = []
            if self.boss is not None:
                self.boss.invuln = False
            return
        bx, by = self.bpos()
        pts = []
        for spread in (320, 260, 200, 140):
            for _ in range(300):
                if len(pts) >= BEACONS:
                    break
                x = random.uniform(ROOM.left + 90, ROOM.right - 90)
                y = random.uniform(ROOM.top + 90, ROOM.bottom - 70)
                if math.hypot(x - bx, y - by) < 200 or any(math.hypot(x - px, y - py) < spread for px, py in pts):
                    continue
                pts.append((x, y))
        self.beacons = [dict(x=x, y=y, c=0.0, lit=0) for x, y in pts]
        if self.boss is not None:
            self.boss.invuln = True
        self.run.toast(f"Light the {len(pts)} beacons to break her shield!", PINK)

    def update_beacons(self, dt):
        if not self.beacons:
            return
        players = self.run.alive_players()
        for bc in self.beacons:
            if bc["lit"]:
                continue
            on = any(math.hypot(p.pos.x - bc["x"], p.pos.y - bc["y"]) < BEACON_R for p in players)
            bc["c"] = min(1.0, bc["c"] + dt / BEACON_TIME) if on else max(0.0, bc["c"] - dt * 0.5)
            if bc["c"] >= 1.0:
                bc["lit"] = 1
                self.run.fx.ring((bc["x"], bc["y"]), 120, PINK, 0.5)
                self.run.fx.burst((bc["x"], bc["y"]), (255, 200, 240), 24, 260)
                self.run.sound.play("item", 0.05, (bc["x"], bc["y"]))
        shielded = any(not bc["lit"] for bc in self.beacons)
        if self.boss is not None and not self.boss.dead and self.mode in ("fight", "cue"):
            if self.boss.invuln and not shielded:
                self.run.fx.add_shake(10)
                self.run.fx.ring(self.boss.pos, 260, PINK, 0.6)
                self.snd("Celestial_Chirp2", 0.3)
                self.run.toast("HER SHIELD IS DOWN!", PINK)
            self.boss.invuln = shielded

    def draw_standin(self, surf, off):
        """The attack test's stand-in target: a faint figure with a pink target ring."""
        g = getattr(self, "_standin", None)
        pos = (g.pos.x, g.pos.y) if g is not None else getattr(self, "standin_pos", None)
        if not pos:
            return
        x, y = int(pos[0] + off[0]), int(pos[1] + off[1])
        ghost = pygame.Surface((60, 90), pygame.SRCALPHA)
        pygame.draw.ellipse(ghost, (230, 220, 255, 90), (14, 0, 32, 32))
        pygame.draw.rect(ghost, (230, 220, 255, 70), (12, 30, 36, 48), border_radius=12)
        surf.blit(ghost, (x - 30, y - 80))
        r = 34 + int(4 * math.sin(self.T * 6))
        pygame.draw.circle(surf, PINK, (x, y - 14), r, 2)
        for k in range(4):
            a = self.T * 1.5 + k * math.pi / 2
            pygame.draw.line(surf, PINK, (x + math.cos(a) * (r - 8), y - 14 + math.sin(a) * (r - 8)),
                             (x + math.cos(a) * (r + 8), y - 14 + math.sin(a) * (r + 8)), 3)
        from .i18n import make_font
        f = make_font(None, 22)
        img = f.render("STAND-IN", True, (255, 200, 240))
        surf.blit(img, img.get_rect(midtop=(x, y + 22)))

    def draw_sweep_arrows(self, surf, off):
        """DEATH IN BLOOM 360: curved arrows around her, from the beam toward where it is sweeping next."""
        prev = surf.get_clip()
        surf.set_clip(ROOM.move(off))  # only inside the arena
        for o in self.objs:
            if o.get("k") != "ray" or not o.get("sweep") or not o.get("rot") or o["warn"] <= 0:
                continue  # only while it charges: gone once the beam is active
            sgn = 1 if o["rot"] > 0 else -1
            x, y = o["x"] + off[0], o["y"] + off[1]
            a0 = o["a"]
            pulse = 0.5 + 0.5 * math.sin(self.T * 8)
            col = (255, int(200 + 55 * pulse), 250)
            for R in (175, 320, 470):
                span = 1.1
                pts = [(x + math.cos(a0 + sgn * t) * R, y + math.sin(a0 + sgn * t) * R)
                       for t in [0.18 + span * i / 14 for i in range(15)]]
                pygame.draw.lines(surf, (40, 0, 30), False, pts, 9)
                pygame.draw.lines(surf, col, False, pts, 5)
                ah = a0 + sgn * (0.18 + span)  # the arrowhead, pointing along the sweep
                tip = (x + math.cos(ah + sgn * 0.12) * R, y + math.sin(ah + sgn * 0.12) * R)
                b1 = (x + math.cos(ah) * (R - 18), y + math.sin(ah) * (R - 18))
                b2 = (x + math.cos(ah) * (R + 18), y + math.sin(ah) * (R + 18))
                pygame.draw.polygon(surf, (40, 0, 30), [tip, b1, b2], 0)
                pygame.draw.polygon(surf, col, [tip, b1, b2], 0)
                pygame.draw.polygon(surf, (40, 0, 30), [tip, b1, b2], 2)
        surf.set_clip(prev)

    def draw_beacons(self, surf, off):
        T = self.T
        bx, by = self.bpos()
        for bc in self.beacons:
            x, y = int(bc["x"] + off[0]), int(bc["y"] + off[1])
            if bc["lit"]:
                beam = pygame.Surface((40, y), pygame.SRCALPHA)
                beam.fill((255, 120, 220, 60))
                pygame.draw.rect(beam, (255, 230, 250, 120), (16, 0, 8, y))
                surf.blit(beam, (x - 20, 0))
                pygame.draw.line(surf, (255, 150, 230), (x, y), (int(bx + off[0]), int(by + off[1])), 1)
            else:
                k = bc["c"]
                ring = pygame.Surface((BEACON_R * 2 + 4, BEACON_R * 2 + 4), pygame.SRCALPHA)
                c = BEACON_R + 2
                pygame.draw.circle(ring, (255, 90, 200, 40 + int(30 * math.sin(T * 5))), (c, c), BEACON_R)
                pygame.draw.circle(ring, (255, 120, 220, 200), (c, c), BEACON_R, 2)
                if k > 0:
                    pygame.draw.arc(ring, (255, 255, 255, 255), (2, 2, BEACON_R * 2, BEACON_R * 2),
                                    math.pi / 2, math.pi / 2 + k * TAU, 6)
                surf.blit(ring, (x - c, y - c))
            h = 30 + int(3 * math.sin(T * 3 + bc["x"]))
            col = (255, 235, 250) if bc["lit"] else (40, 6, 44)
            edge = (255, 255, 255) if bc["lit"] else PINK
            pts = [(x, y - h - 18), (x + 13, y - h + 6), (x, y - 2), (x - 13, y - h + 6)]
            pygame.draw.ellipse(surf, (0, 0, 0), (x - 16, y - 6, 32, 10))
            pygame.draw.polygon(surf, col, pts)
            pygame.draw.polygon(surf, edge, pts, 2)

    def m_fight(self, dt, skip):
        if self.standin() is not None:
            self.standin().update(dt)
        if self.boss is not None and not self.boss.dead:
            self.boss_pos = (self.boss.pos.x, self.boss.pos.y)
        self.check_cel_phase()
        if self.mode != "fight":
            return
        self.step_gens(dt)
        self.update_objs(dt)
        self.update_special(dt)
        self.update_beacons(dt)
        self.check_hits()
        if self.main is None:
            self.gap -= dt
            if self.gap <= 0:
                self.start_next()

    def m_cue(self, dt, skip):
        """Phase change: she plays her cue - a safe moment to light beacons."""
        self.update_beacons(dt)
        self.step_gens(dt)
        self.update_objs(dt)
        self.check_hits()
        if self.t > (3.2 if self.phase == 4 else 1.8):
            self.mode, self.t = "fight", 0.0
            self.gap = 0.3

    def m_beaten(self, dt, skip):
        self.update_objs(dt)
        if skip and self.line and self.line_c >= len(self.line):
            self.line_hold = 0
        if not self.line and not self.lines and self.t > 1.0:
            self.mode = "done"
            self.run.final = None

    def m_done(self, dt, skip):
        pass

    def check_cel_phase(self):
        b = self.boss
        if b is None or b.dead:
            return
        frac = b.hp / b.max_hp
        new = 1
        for thr, ph in PHASE_AT:
            if frac < thr:
                new = ph
        if new > self.phase:
            self.phase = new
            self.spawn_beacons()  # every phase: three new beacons before she can be hurt again
            self.rot_i = 0
            self.main = None
            self.side = []
            self.objs = []
            self.mode, self.t = "cue", 0.0
            self.run.clear_enemy_bullets(b.pos, 3000)
            if new == 4:
                self.snd("Roar_Phase2", 1.0)
                self.flash = 0.8
                self.run.fx.add_shake(20)
                self.say_lines(PHASE2_LINES)
                self.play("BreakFree", 1.2, then="Idle")
                self.hit_dmg = 28
                for w in range(2):  # she seals the void: reality breaks
                    for i in range(5):
                        x = ROOM.left + (i + 0.5) * ROOM.w / 5 + random.uniform(-40, 40)
                        self.ray_px(x, ROOM.top, math.pi / 2, 60, 1.2 + w * 1.0, 0.35, "p")
            else:
                self.snd("Scream_Variation_2", 1.0)
                self.play("FinalSwing", 1.0, then="Idle")
                self.run.fx.ring(b.pos, 300, PINK, 0.8)

    # ------------------------------------------------------------ scheduler
    def step_gens(self, dt):
        if self.main is not None:
            self.main_wait -= dt
            while self.main is not None and self.main_wait <= 0:
                try:
                    self.main_wait += next(self.main)
                except StopIteration:
                    self.main = None
                    self.gap = 0.7 if self.phase < 4 else 0.45
                    self.since_switch += 1
                    if self.since_switch >= 2:
                        self.switch_target()
                    self.play("Idle")
        keep = []
        for g in self.side:
            g[1] -= dt
            alive = True
            while g[1] <= 0:
                try:
                    g[1] += next(g[0])
                except StopIteration:
                    alive = False
                    break
            if alive:
                keep.append(g)
        self.side = keep

    def spawn(self, gen):
        self.side.append([gen, 0.0])

    def switch_target(self):
        if self.standin() is not None:
            return
        ids = [pid for pid, _ in self.alive_hearts()]
        self.since_switch = 0
        if len(ids) > 1:
            others = [i for i in ids if i != self.target]
            self.target = random.choice(others)
            p = self.run.player_by_id(self.target)
            if p is not None:
                self.run.toast(f"SHE TURNS HER GAZE TO {p.name.upper()}.", PINK)

    def start_next(self):
        rot = ROTATIONS[self.phase]
        name = rot[self.rot_i % len(rot)]
        forced = self.run.options.get("boss_attack")  # cheat menu: attack test
        if forced and hasattr(self, "a_" + forced):
            name = forced
        self.rot_i += 1
        self.tp_count += 1
        if self.tp_count % 4 == 0 and name not in ("CUTTER", "SUPER_CUTTER", "CUTTER_CRUMBLE"):
            self.teleport()
        base = name.split("_")[0] if not name.startswith(("NO_ESCAPE", "SUPER_CUTTER", "DAGGER_BEAM")) else name
        label = NAMES.get(base, NAMES.get(name, ""))
        if name.startswith("NO_ESCAPE"):
            label = "NO ESCAPE."
        elif name.startswith(("SUPER_CUTTER", "DAGGER_BEAM")):
            label = ""
        if label:
            self.attack_name, self.attack_name_t = label, 1.4
        self.main = getattr(self, "a_" + name)()
        self.main_wait = 0.0
        if self.tgt_pt() is None:
            self.main = None

    def teleport(self, to=None):
        """Blink to `to` (or a random spot near the top of the arena)."""
        b = self.boss
        if b is None:
            return
        self.snd("Celestial_TP", 0.3)
        self.run.fx.burst(b.pos, PINK, 30, 300)
        b.home = V(to) if to is not None else             V(random.uniform(ROOM.left + 220, ROOM.right - 220), random.uniform(ROOM.top + 110, ROOM.top + 200))
        b.pos = V(b.home)
        self.run.fx.burst(b.pos, PINK, 30, 300)
        self.snd(random.choice(["Celestial_Chirp1", "Celestial_Chirp2", "Celestial_Chirp3", "Celestial_Chirp4"]), 0.3)

    def float_to(self, to=None, limit=2.0):
        """Float (no teleport) to `to`, or back up to a random spot near the top of the arena; waits until there."""
        b = self.boss
        if b is None:
            return
        b.home = V(to) if to is not None else V(random.uniform(ROOM.left + 220, ROOM.right - 220),
                                                random.uniform(ROOM.top + 110, ROOM.top + 200))
        b.glide_t = limit
        t = 0.0
        while t < limit and b.pos.distance_to(b.home) > 10:
            yield 0.1
            t += 0.1
        b.glide_t = 0.0

    # ================================================================ attacks
    # --- building blocks (each is a generator; yield = seconds to wait) ----
    def fall_on(self, h, final=True, count=3):
        """FALL. - a large red beam at the player, three times, then three at once. [CS]"""
        for i in range(count):
            self.play("Swing" if i % 2 == 0 else "SwingFlipped", 1.6, then="Idle")
            bx, by = self.bpos()
            lx, ly = self.lead(h, 0.35)
            self.ray_px(bx, by, math.atan2(ly - by, lx - bx), 70, 0.68, 0.3, "r", one=True,
                        trk=h.p.pid, lock=0.22, fb=1)
            self.snd(random.choice(["Fall_Variation_1", "Fall_Variation_2"]), 0.1)
            yield 0.78
        if final:
            self.play("FinalSwing", 1.3, then="Idle")
            bx, by = self.bpos()
            lx, ly = self.lead(h, 0.45)
            base = math.atan2(ly - by, lx - bx)
            for d in (-0.45, -0.15, 0.15, 0.45):
                self.ray_px(bx, by, base + d, 70, 0.9, 0.32, "r", one=True, fb=1)
            self.snd("Fall_Final", 0.2)
            yield 1.05

    def crumble_on(self, h, n=9, warn=1.7):
        """CRUMBLE. - a swarm of pink circles all over the arena, each sliding in a random direction at a random
        speed (one can come from a corner straight at you), then beams slam down wherever they ended up. [CS]"""
        self.snd("Crumble_Charge", 0.2)
        count = int(n * (2.2 if len(self.run.players) <= 2 else 1.4))
        spots = [(random.uniform(ROOM.left + 50, ROOM.right - 50), random.uniform(ROOM.top + 50, ROOM.bottom - 50))
                 for _ in range(count)]
        spots.append((h["x"], h["y"]))  # one always starts on top of you
        for x, y in spots:
            a = random.uniform(0, TAU)
            sp = random.uniform(50, 340)
            self.zone("circ", x, y, warn, 0.34, col="p", r=random.choice((46, 54, 62)), mv=1,
                      vx=math.cos(a) * sp, vy=math.sin(a) * sp, dlock=0.22)
        yield warn
        self.snd("Crumble_Fire", 0.2)
        yield 0.45

    def vimp_on(self, h, n=5):
        """Void implosion (BOOM.) - spheres around you that burst into spikes. [CS]"""
        for i in range(n):
            a = TAU * i / n + random.uniform(-0.2, 0.2)
            x, y = h["x"] + math.cos(a) * 120, h["y"] + math.sin(a) * 120
            self.zone("circ", x, y, 1.0, 0.15, col="p", r=34)
            self.mark("orbs", x, y, 1.0, hidden=1)
        self.snd("Boom_Charge", 0.2)
        yield 1.0
        self.snd(random.choice(["Boom_Explode_1", "Boom_Explode_2", "Boom_Explode_3"]), 0.1)
        yield 0.4

    def cutter_lines(self, cx, cy, lines=3, reps=4, warn=1.1, px=28, anchor=False):
        """CUTTER. - lines through a point rotate while charging, then fire. Repeats."""
        rot = random.choice([-1, 1])
        for r in range(reps):
            base = random.uniform(0, math.pi)
            for i in range(lines):
                o = self.ray_px(cx, cy, base + i * math.pi / lines, px, warn, 0.3, "p", rot=7.5 * rot, ease=1)
                if anchor:
                    o["fb"] = 1
            self.snd("Cutter_Charge" if r == 0 else "Cutter_Charge_Var", 0.1)
            yield warn
            self.snd("Cutter_Final" if r == reps - 1 else "Cutter_Impact", 0.1)
            rot = -rot
            yield 0.35

    def daggers_on(self, h, fall=True):
        """SILENCE. daggers - four daggers circle you, stop, aim and fire; FALL. follows."""
        self.snd("Silence_Daggers_Spawn", 0.2)
        for i in range(4):
            self.objs.append(dict(k="dagger", trk=h.p.pid, st="orbit", oa=TAU * i / 4, os=3.2, orad=130,
                                  cx=h["x"], cy=h["y"], x=h["x"], y=h["y"], a=0.0, t1=1.2, aim_t=0.75,
                                  vx=0.0, vy=0.0, spd=600, hr=13))  # nerfed: longer aim line (was 0.45 s), slower (760)
        yield 2.3
        self.snd("Silence_Slash", 0.2)
        if fall:
            yield from self.fall_on(h, final=False, count=1)

    def bitter_on(self, h):
        """BITTER. - + then * then snowflake formations around you. Like the cutters, each spins fast, slows down
        and stops, then fires; they alternate direction, with a breather between them."""
        spin = random.choice([-1, 1])
        for n in (4, 5, 6):
            x, y = self.lead(h, 0.25)
            base = random.uniform(0, math.pi)
            for i in range(n):
                self.ray_px(x, y, base + i * math.pi / n, 24, 1.1, 0.28, "p", rot=5.5 * spin, ease=1)
            self.snd("Bitter_Charge", 0.2)
            yield 1.1
            self.snd("Bitter_Shoot", 0.2)
            spin = -spin
            yield 0.5

    def cease_on(self, h):
        """CEASE. - lines thrown across the path you are moving along + a circle on you; all fire at once."""
        p = h.p
        v = V(p.vel)
        if v.length() < 40:
            bx, by = self.bpos()
            v = V(h["x"] - bx, h["y"] - by)
        heading = math.atan2(v.y, v.x)
        perp = heading + math.pi / 2
        warn = 1.7
        self.snd("Cease_Charge", 0.2)
        for k, dist in enumerate((130, 260, 390, 520)):  # buffed: 4 lines across your path (was 3), wider
            x, y = h["x"] + math.cos(heading) * dist, h["y"] + math.sin(heading) * dist
            self.ray_px(x, y, perp + random.uniform(-0.25, 0.25), 40, warn - k * 0.08, 0.32, "p")
            self.snd("Cease_Beam", 0.05)
            yield 0.08
        for i in range(4):  # 4 scattered lines (was 3)
            a = random.uniform(0, math.pi)
            self.ray_px(h["x"] + random.uniform(-180, 180), h["y"] + random.uniform(-180, 180), a, 32, warn - 0.3,
                        0.32, "p")
            self.snd("Cease_Beam", 0.05)
            yield 0.08
        self.zone("circ", h["x"], h["y"], warn - 0.5, 0.35, col="p", r=135)  # bigger circle (was 110)
        bx, by = self.bpos()
        aim = math.atan2(h["y"] - by, h["x"] - bx)
        for d in (-0.22, 0.0, 0.22):  # her beam at you, flanked by two more
            self.ray_px(bx, by, aim + d, 48 if d == 0 else 30, warn - 0.5, 0.32, "p", one=True)
        yield warn - 0.5
        self.snd("Cease_Impact", 0.2)
        yield 0.5
        # ...and an echo where you went: a smaller CEASE
        h2 = self.tgt_pt() or h
        self.zone("circ", h2["x"], h2["y"], 0.85, 0.3, col="p", r=95)
        base = random.uniform(0, math.pi)
        for d in (0.0, math.pi / 2):
            self.ray_px(h2["x"], h2["y"], base + d, 30, 0.85, 0.3, "p")
        self.snd("Cease_Charge", 0.2)
        yield 0.85
        self.snd("Cease_Impact", 0.2)
        yield 0.5

    def futile_on(self, h, reps=4):
        """FUTILE. - a crack opens where you are heading and bursts into curving explosions. x4"""
        self.snd("Futile_Start", 0.2)
        b = self.boss
        if b is not None:
            self.alpha = 80
        for r in range(reps):
            side = random.choice("LRTB")
            if side == "L":
                x, y = ROOM.left + 4, random.uniform(ROOM.top + 40, ROOM.bottom - 40)
            elif side == "R":
                x, y = ROOM.right - 4, random.uniform(ROOM.top + 40, ROOM.bottom - 40)
            elif side == "T":
                x, y = random.uniform(ROOM.left + 40, ROOM.right - 40), ROOM.top + 4
            else:
                x, y = random.uniform(ROOM.left + 40, ROOM.right - 40), ROOM.bottom - 4
            self.mark("crackv", x, y, 1.5, sd=random.randint(0, 9999))  # the crack lingers after the ball leaves
            self.snd("Futile_Crack", 0.1)
            yield 0.7
            self.snd("Futile_Fire", 0.1)
            self.run.fx.add_shake(5)
            lx, ly = self.lead(h, 0.8)
            a = math.atan2(ly - y, lx - x)
            ball = dict(k="ball", x=x, y=y, r=36, vx=math.cos(a) * 330, vy=math.sin(a) * 330,
                        home=3.2, turn=2.0, trk=h.p.pid, icpt=1, col=list(PINK), fut=1)
            self.objs.append(ball)
            self.spawn(self.futile_burst(ball, 3.2))
            yield 1.05
        self.alpha = 255

    def futile_burst(self, ball, t):
        """When the FUTILE orb stops steering it erupts into black shards (if it is still in the arena)."""
        yield t
        if ball not in self.objs:
            return
        self.objs.remove(ball)
        x, y = ball["x"], ball["y"]
        self.snd(random.choice(["Futile_Variation_1", "Futile_Variation_2", "Futile_Variation_3"]), 0.05)
        self.run.fx.ring((x, y), 150, PINK, 0.35)
        self.run.fx.add_shake(8)
        base = random.uniform(0, TAU)
        for i in range(5):
            o = self.ray_px(x, y, base + i * TAU / 5 + random.uniform(-0.2, 0.2), 30, 0.6, 0.3, "p", one=True,
                            q=1)  # a little more time to get out (was 0.35 s)
            o["shard"] = 1

    def super_cutter(self, around):
        """SUPER CUTTER - three giant swords stab the floor; beams around each spin fast, slow down and stop, then
        hit (like a normal CUTTER), with drifting crumble circles."""
        bx, by = self.bpos()  # the swords land on and beside her
        spots = [(bx, by + 40)]
        for dx in (-300, 300):
            spots.append((max(ROOM.left + 80, min(ROOM.right - 80, bx + dx)), min(ROOM.bottom - 80, by + 120)))
        for i, (x, y) in enumerate(spots):
            self.mark("gsword", x, y, 1.3)
            self.snd(["Sword_Summons", "Sword_Summons_Variant_2", "Sword_Summons_Variant_3"][i], 0.05)
            yield 0.15
        yield 0.6
        self.snd("Swordprep", 0.2)
        yield 0.4
        self.snd("Sword_Impact", 0.2)
        self.run.fx.add_shake(12)
        # like a normal CUTTER: the beams spin fast, slow down, stop... then hit
        rot = random.choice([-7.5, 7.5])
        warn = 1.4
        self.snd("Cutter_Charge", 0.1)
        for x, y in spots:
            self.run.fx.ring((x, y), 160, PINK, 0.4)
            base = random.uniform(0, math.pi)
            for i in range(4):
                self.ray_px(x, y, base + i * math.pi / 4, 26, warn, 0.3, "p", rot=rot, ease=1)
            for i in range(4):
                self.zone("circ", x + random.uniform(-200, 200), y + random.uniform(-160, 160), warn, 0.3, col="p",
                          r=46, drift=260, cx=x, cy=y)
        yield warn
        self.snd("Cutter_Impact", 0.1)
        yield 0.5

    # --- the rotation entries -------------------------------------------
    def a_FALL(self):
        tg = self.tgt_pt()
        for h in self.everyone():  # [CS]
            if h.p.pid != tg.p.pid:
                self.spawn(self.fall_on(h))
        yield from self.fall_on(tg)

    def a_VIMP(self):
        for h in self.everyone():
            self.spawn(self.vimp_on(h))
        yield 1.6

    def a_CRUMBLE(self):
        tg = self.tgt_pt()
        for h in self.everyone():
            if h.p.pid != tg.p.pid:
                self.spawn(self.crumble_on(h))
        yield from self.crumble_on(tg)

    def a_CUTTER(self, crumble=False):
        self.play("CutterStart", 2.0, then="CutterLoop")
        bx, by = self.bpos()
        if crumble:
            for h in self.everyone():
                self.spawn(self.crumble_on(h, 7, 2.2))
        yield from self.cutter_lines(bx, by, 3, 4, 1.1, 30, anchor=True)
        self.play("CutterEnd", 2.0, then="Idle")
        yield 0.4

    def a_CUTTER_CRUMBLE(self):
        yield from self.a_CUTTER(crumble=True)

    def a_FUTILE_MINIPC(self):
        tg = self.tgt_pt()
        if self.others():  # non-targets: three mini pizza cutters, centred on her
            bx, by = self.bpos()
            self.spawn(self.cutter_lines(bx, by, 2, 3, 1.0, 22, anchor=True))
        yield from self.futile_on(tg)

    def a_FUTILE_FALL(self):
        tg = self.tgt_pt()
        for h in self.others():
            self.spawn(self.fall_on(h))
        yield from self.futile_on(tg)

    def a_BITTER_CRUMBLE(self):
        tg = self.tgt_pt()
        for h in self.others():
            self.spawn(self.twice(self.crumble_on, h))
        yield from self.bitter_on(tg)

    def a_BITTER_FALL(self):
        tg = self.tgt_pt()
        for h in self.others():
            self.spawn(self.fall_on(h))
        yield from self.bitter_on(tg)

    def twice(self, fn, h):
        yield from fn(h)
        yield from fn(h)

    def a_CEASE(self):
        tg = self.tgt_pt()
        for h in self.others():
            self.spawn(self.cease_side(h))
        yield from self.cease_on(tg)

    def cease_side(self, h):
        """CEASE for players she is not targeting: two lines across their path and a circle on them, landing with
        the main CEASE."""
        p = h.p
        v = V(p.vel)
        if v.length() < 40:
            bx, by = self.bpos()
            v = V(h["x"] - bx, h["y"] - by)
        heading = math.atan2(v.y, v.x)
        warn = 1.7
        for k, dist in enumerate((160, 320)):
            x, y = h["x"] + math.cos(heading) * dist, h["y"] + math.sin(heading) * dist
            self.ray_px(x, y, heading + math.pi / 2 + random.uniform(-0.25, 0.25), 34, warn - k * 0.08, 0.32, "p")
        self.zone("circ", h["x"], h["y"], warn - 0.1, 0.35, col="p", r=110)
        yield warn

    # DEATH IN BLOOM timings follow its sounds: Death_in_Bloom_Charge is at full volume for ~5.0 s,
    # Death_in_Bloom_Firing for ~13 s (both then fade out).
    DIB_CHARGE = 5.0
    DIB_FIRE = 13.0

    def a_DIB(self, crumble=False):
        """DEATH IN BLOOM. - she floats to the middle and blooms. The chasing beam charges for as long as its charge
        sound, then hunts the target for as long as its firing sound, turning faster and faster. Four petal beams
        open with it and turn slowly round her; halfway through, four more open the other way. FALL strikes from her
        every few seconds while it fires."""
        yield from self.float_to(ROOM.center)  # she floats to the middle of the arena and blooms from there
        tg = self.tgt_pt()
        if tg is None:
            return
        self.play("FinalSwing", 0.6, then="Idle")
        self.snd("Death_in_Bloom_Charge", 0.2)
        bx, by = self.bpos()
        aim = math.atan2(tg["y"] - by, tg["x"] - bx)
        o = self.ray_px(bx, by, aim, 76, self.DIB_CHARGE, self.DIB_FIRE, "p",
                        trk=tg.p.pid, fb=1)  # two-sided: it runs straight through her both ways
        o["tact"], o["turn"], o["ns"] = 1, 0.42, 1  # ns: it turns slower the closer you are to her
        spin = random.choice([-1, 1])
        for k in range(4):  # the first petals: shown during the charge, then they turn slowly round her
            self.ray_px(bx, by, aim + (k + 0.5) * TAU / 4, 30, self.DIB_CHARGE, self.DIB_FIRE, "p", one=True,
                        rot=spin * 0.32, wr=0.15)
        yield self.DIB_CHARGE
        self.snd("Death_in_Bloom_Firing", 0.2)
        self.run.fx.add_shake(10)
        t, next_fall, bloomed = 0.0, 1.6, False
        while t < self.DIB_FIRE:
            o["turn"] = 0.42 + 0.6 * t / self.DIB_FIRE  # it hunts faster and faster
            if t >= next_fall:  # FALL from her while the beam hunts
                h = self.tgt_pt()
                if h is not None:
                    self.spawn(self.fall_on(h, final=False, count=1))
                next_fall += 3.0
            if not bloomed and t >= self.DIB_FIRE * 0.5:  # the flower opens fully: four more petals, other way
                bloomed = True
                left = self.DIB_FIRE - t
                for k in range(4):
                    self.ray_px(bx, by, aim + k * TAU / 4 + t * spin * 0.32, 30, 0.9, left - 0.9, "p", one=True,
                                rot=-spin * 0.4, wr=0.2)
                self.snd("Scream_Variation_2", 0.5)
                self.run.fx.ring(V(bx, by), 260, PINK, 0.6)
            if crumble and t % 4.5 < 0.05:  # crumbles keep coming while the beam hunts you
                for h in self.everyone():
                    self.spawn(self.crumble_on(h, 6, 2.4))
            step = min(0.25, self.DIB_FIRE - t)
            yield step
            t += step
        yield from self.float_to()  # and floats back up to her usual spot

    def a_DIB_CRUMBLE(self):
        yield from self.a_DIB(crumble=True)

    def a_DIB360(self):
        """360 DEATH IN BLOOM. - the beam sweeps around her (two full turns over the firing sound); daggers & fall +
        crumbles + a short FUTILE; CEASE after."""
        yield from self.float_to(ROOM.center)  # she floats to the middle of the arena and blooms from there
        tg = self.tgt_pt()
        self.snd("Death_in_Bloom_Charge", 0.2)
        bx, by = self.bpos()
        rot = random.choice([-1, 1]) * 2 * TAU / self.DIB_FIRE
        o = self.ray_px(bx, by, math.atan2(tg["y"] - by, tg["x"] - bx), 70, self.DIB_CHARGE, self.DIB_FIRE, "p",
                        one=True, fb=1, rot=rot, wr=0.2)
        o["sweep"] = 1  # arrows show which way it will sweep
        yield self.DIB_CHARGE - 2.0
        self.spawn(self.daggers_on(tg))
        yield 2.0
        self.snd("Death_in_Bloom_Firing", 0.2)
        self.spawn(self.futile_on(tg, 2))
        t = 0.0
        while t < self.DIB_FIRE:
            if t % 4.5 < 0.05:
                for h in self.everyone():
                    self.spawn(self.crumble_on(h, 6, 2.6))
            step = min(0.5, self.DIB_FIRE - t)
            yield step
            t += step
        yield from self.float_to()  # back up to her usual spot
        yield from self.cease_on(tg)

    MEMORY_SPIN = 1.7   # each cutter: spins fast, slows down and stops over this long
    MEMORY_REST = 0.6   # pause after a cutter has stopped, before the next one appears
    MEMORY_HOLD = 1.5   # once all are placed: this long until they all hit at once

    def a_MEMORY(self, reps=4):
        """IN VAIN. (memory slicers) - one cutter at a time appears on the target, spins fast, slows down, stops and
        stays where it stopped (it does no damage yet); each round fires a FALL. beam too. Only when one has
        stopped does the next appear. When all are placed they charge up and, MEMORY_HOLD later, all hit at once."""
        held = []
        self._mem_fall = True
        self.spawn(self.memory_fall())  # FALL. loops through the whole attack
        for r in range(reps):
            tg = self.tgt_pt()
            if tg is None:
                break
            rot = random.choice([-8.0, 8.0])
            spots = [(tg["x"], tg["y"], rot)] + [(h["x"], h["y"], -rot) for h in self.others()]  # the others too
            spins = []
            for x, y, rr in spots:
                base = random.uniform(0, math.pi)
                spins.append((x, y, [self.ray_px(x, y, base + i * math.pi / 3, 26, self.MEMORY_SPIN, 0.05, "p",
                                                 rot=rr, ease=1, nd=1, q=1) for i in range(3)]))
            self.snd("Memory_Slash_Fire", 0.0)  # sounds as each cutter appears
            yield self.MEMORY_SPIN
            for x, y, spin in spins:  # each stays where it stopped
                held.append([self.ray_px(x, y, o["a"], 26, 99.0, 0.34, "p", q=1, held=1) for o in spin])
            yield self.MEMORY_REST
        if not held:
            self._mem_fall = False
            return
        for group in held:  # all of them charge up together (silently) ...
            for o in group:
                o["warn"] = o["w0"] = self.MEMORY_HOLD
                o.pop("held", None)
        yield self.MEMORY_HOLD
        self._mem_fall = False
        self.snd("Memory_Slash_Impact", 0.2)  # ... and ONE impact sound the moment they all activate
        self.run.fx.add_shake(12)
        yield 0.7

    def memory_fall(self):
        """IN VAIN's FALL. - loops for the whole attack but eases off as it goes: it starts with a beam every 0.8 s
        (a pair every 4th shot, early on only), then every beam comes a little later (up to every ~1.8 s) with a
        slightly longer warning, so the end of the attack is about the memory slashes, not FALL."""
        k, t = 0, 0.0
        while getattr(self, "_mem_fall", False) and self.mode == "fight":
            ease = min(1.0, t / 9.0)  # 0 at the start of the attack -> 1 after ~9 s
            h = self.tgt_pt()
            if h is not None:
                self.play("Swing" if k % 2 == 0 else "SwingFlipped", 1.6, then="Idle")
                bx, by = self.bpos()
                lx, ly = self.lead(h, 0.38 * (1 - 0.5 * ease))
                a = math.atan2(ly - by, lx - bx)
                pair = k % 4 == 3 and t < 4.0
                for d in ((-0.16, 0.16) if pair else (0.0,)):
                    self.ray_px(bx, by, a + d, 76, 0.6 + 0.25 * ease, 0.28, "r", one=True, trk=h.p.pid, lock=0.2,
                                fb=1)
                self.snd(random.choice(["Fall_Variation_1", "Fall_Variation_2"]), 0.1)
            k += 1
            gap = 0.8 + 1.0 * ease
            t += gap
            yield gap

    def a_NO_ESCAPE_DF(self):
        tg = self.tgt_pt()
        for h in self.others():
            self.spawn(self.daggers_on(h))
        for h in self.everyone():
            self.spawn(self.crumble_on(h, 6, 2.4))
        yield from self.futile_on(tg)

    def a_NO_ESCAPE_CRUMBLE(self):
        tg = self.tgt_pt()
        for h in self.others():
            self.spawn(self.four_crumbles(h))
        self.spawn(self.crumble_on(tg, 6, 2.4))
        yield from self.futile_on(tg)

    def four_crumbles(self, h):
        for _ in range(4):
            yield from self.crumble_on(h, 6, 1.3)

    def a_SUPER_CUTTER(self):
        self.play("CutterStart", 2.0, then="CutterLoop")
        yield from self.super_cutter([self.tgt_pt()])
        self.play("CutterEnd", 2.0, then="Idle")

    GAP_DBS = 0.7  # breather between the three parts of SUPER CUTTER + SILENCE + FALL

    def a_DAGGER_BEAM_SUPER(self):
        """SUPER CUTTER + SILENCE + FALL, one after another with a breather in between (it used to be all at once):
        SILENCE daggers on you, then two FALL. beams, then the SUPER CUTTER."""
        tg = self.tgt_pt()
        if tg is None:
            return
        for h in self.others():  # players she is not targeting get their own SILENCE
            self.spawn(self.daggers_on(h, fall=False))
        yield from self.daggers_on(tg, fall=False)
        waited = 0.0
        while any(o["k"] == "dagger" for o in self.objs) and waited < 1.5:  # let the daggers fly off first
            yield 0.1
            waited += 0.1
        yield self.GAP_DBS
        tg = self.tgt_pt() or tg
        yield from self.fall_on(tg, final=False, count=2)
        yield self.GAP_DBS
        self.play("CutterStart", 2.0, then="CutterLoop")
        yield from self.super_cutter([self.tgt_pt() or tg])
        self.play("CutterEnd", 2.0, then="Idle")

    def delayed(self, t, gen):
        yield t
        yield from gen

    def a_BITTER3(self):
        """BITTER. (3 stars) - three asterisks appear on you one after another; like every BITTER they spin fast,
        slow down and stop, and all three erupt together. Players she is not targeting get an asterisk each that
        erupts with them."""
        tg = self.tgt_pt()
        if tg is None:
            return
        total = 2.4
        spin = random.choice([-1, 1])
        for k in range(3):
            x, y = self.lead(tg, 0.2)
            base = random.uniform(0, math.pi)
            for i in range(3):
                self.ray_px(x, y, base + i * math.pi / 3, 26, total - k * 0.6, 0.35, "p", rot=5.5 * spin, ease=1)
            if k == 1:
                for h in self.others():
                    hx, hy = self.lead(h, 0.2)
                    b2 = random.uniform(0, math.pi)
                    for i in range(3):
                        self.ray_px(hx, hy, b2 + i * math.pi / 3, 26, total - k * 0.6, 0.35, "p", rot=-5.5 * spin,
                                    ease=1)
            self.snd("Bitter_Charge", 0.1)
            spin = -spin
            yield 0.6
        yield total - 1.8
        self.snd("Bitter_Shoot", 0.2)
        yield 0.6

    def a_VIMP_DAGGER(self):
        tg = self.tgt_pt()
        self.spawn(self.daggers_on(tg))
        for h in self.everyone():
            self.spawn(self.vimp_on(h))
        yield 2.4

    # ================================================================ drawing
    def sky(self):
        key = "p2" if self.phase >= 4 else "p1"
        if key not in self._sky:
            img = image("Skybox", (W, H)).copy()
            if key == "p1":  # before phase 2: a darker, colder sky
                dark = pygame.Surface((W, H), pygame.SRCALPHA)
                dark.fill((6, 4, 24, 150))
                img.blit(dark, (0, 0))
                pygame.draw.circle(img, (8, 4, 20), (W // 2, H // 2), 120)
            self._sky[key] = img
        return self._sky[key]

    def floor(self):
        """Her arena's glowing floor grid, drawn round ROOM (the arena: on the floor map it can be anywhere)."""
        if self._floor is None:
            s = pygame.Surface((ROOM.w + 4, ROOM.h + 4), pygame.SRCALPHA)
            for ty in range(0, ROOM.h, 58):
                for tx in range(0, ROOM.w, 58):
                    r = pygame.Rect(tx + 4, ty + 4, min(58, ROOM.w - tx) - 4, min(58, ROOM.h - ty) - 4)
                    if r.w < 6 or r.h < 6:
                        continue
                    pygame.draw.rect(s, (14, 6, 24, 150), r)
                    pygame.draw.rect(s, (255, 90, 200, 120), r, 1)
            pygame.draw.rect(s, (255, 90, 200, 200), s.get_rect().inflate(-2, -2), 2)
            self._floor = s
        return self._floor

    def draw_arena(self, world, surf, off):
        surf.blit(pygame.transform.scale(self.sky(), surf.get_size()) if surf.get_size() != (W, H) else self.sky(), (0, 0))
        surf.blit(self.floor(), (ROOM.left - 2 + off[0], ROOM.top - 2 + off[1]))
        if self.mode in ("cocoon", "awaken") and self.T < 4:  # the intro star
            star = image("Star")
            k = min(1.0, self.T / 1.5)
            sz = int(80 + 380 * k)
            st = pygame.transform.rotozoom(star, self.T * 40, sz / star.get_width())
            st.set_alpha(int(255 * (1 - max(0, self.T - 2.5) / 1.5)))
            bx, by = self.bpos()
            surf.blit(st, st.get_rect(center=(bx + off[0], by + off[1])))

    def draw_boss(self, surf, boss, off, assets):
        fr, durs = frames(self.anim, 330)
        total = sum(durs)
        t = self.anim_t % total if self.anim in ("Idle", "Cocoon", "CutterLoop") else min(self.anim_t, total - 1e-3)
        i, acc = 0, 0.0
        for i, d in enumerate(durs):
            acc += d
            if acc > t:
                break
        img = fr[i]
        x, y = boss.pos.x + off[0], boss.pos.y + off[1] + math.sin(self.T * 1.6) * 6
        if self.alpha < 255:
            self.draw_rift(surf, x, y)
        if self.alpha < 255:
            img = img.copy()
            img.set_alpha(self.alpha)
        surf.blit(img, img.get_rect(center=(x, y)))
        if any(not bc["lit"] for bc in self.beacons) and self.mode in ("fight", "cue"):  # her shield
            sh = pygame.Surface((360, 360), pygame.SRCALPHA)
            pygame.draw.circle(sh, (255, 90, 200, 38 + int(18 * math.sin(self.T * 4))), (180, 180), 170)
            pygame.draw.circle(sh, (255, 200, 245, 170), (180, 180), 170, 3)
            for i in range(6):
                a = self.T * 0.6 + i * TAU / 6
                pygame.draw.circle(sh, (255, 220, 250, 150), (int(180 + math.cos(a) * 170), int(180 + math.sin(a) * 170)), 5)
            surf.blit(sh, sh.get_rect(center=(x, y)))
        if getattr(boss, "flash", 0) > 0:
            w = img.copy()
            w.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            w.set_alpha(50)
            surf.blit(w, w.get_rect(center=(x, y)))

    def draw_overlay(self, world, surf):
        a = world.assets
        left = [bc for bc in self.beacons if not bc["lit"]]
        if left and self.mode in ("fight", "cue"):
            lit = len(self.beacons) - len(left)
            draw_text(surf, a.font(26, True), f"SHIELDED  -  LIGHT THE BEACONS  {lit}/{len(self.beacons)}",
                      (W // 2, 78), (255, 150, 230), "midtop")
        if self.attack_name_t > 0 and self.attack_name:
            k = min(1.0, self.attack_name_t / 0.3)
            f = a.font(44, True)
            img = f.render(self.attack_name, True, PINK)
            img.set_alpha(int(255 * k))
            bx, by = self.bpos()
            surf.blit(img, img.get_rect(center=(bx, max(ROOM.top + 20, by - 190))))
        if self.line:
            box = pygame.Rect(W // 2 - 420, ROOM.bottom - 170, 840, 96)
            s = pygame.Surface(box.size, pygame.SRCALPHA)
            s.fill((0, 0, 0, 215))
            surf.blit(s, box)
            pygame.draw.rect(surf, PINK, box, 2)
            f = a.font(30, True)
            txt = self.line[:int(self.line_c)]
            for j, ln in enumerate(wrap_text(f, txt, box.w - 40)):
                jit = (random.uniform(-1, 1), random.uniform(-1, 1))
                draw_text(surf, f, ln, (box.x + 20 + jit[0], box.y + 16 + j * 32 + jit[1]), (255, 225, 245))
            if self.mode == "cocoon":
                draw_text(surf, a.font(20), "[E] skip", (box.right - 10, box.bottom - 8), (200, 160, 200), "bottomright")
        if self.flash > 0:
            fl = pygame.Surface((W, H))
            fl.fill((255, 220, 245))
            fl.set_alpha(int(255 * min(1.0, self.flash)))
            surf.blit(fl, (0, 0))

    def draw_under(self, surf, off):
        self.draw_target_mark(surf, off)  # beneath the telegraphs so hazards stay readable
        super().draw_under(surf, off)
        self.draw_beacons(surf, off)
        self.draw_sweep_arrows(surf, off)
        self.draw_standin(surf, off)

    def draw_target_mark(self, surf, off):
        if self.mode != "fight" or self.target is None:
            return
        p = next((q for q in self.run.players if q.pid == self.target and not getattr(q, "downed", False)), None)
        if p is None:
            return
        x, y = p.pos.x + off[0], p.pos.y + off[1]
        for size, speed, alpha in ((150, 55, 95), (110, -80, 120)):
            img = pygame.transform.rotate(image("Star", (size, size)), (self.T * speed) % 360)
            img.set_alpha(alpha)
            surf.blit(img, img.get_rect(center=(x, y)))

    def draw_obj(self, surf, a, o, off):
        if o["k"] == "mark" and o["m"] == "gsword":
            x, y = int(o["x"] + off[0]), int(o["y"] + off[1])
            k = 1 - max(0.0, o["trig"]) / o["t0"]
            rise = int(220 * (1 - k))
            blade = pygame.Rect(0, 0, 26, 170)
            blade.midbottom = (x, y - rise)
            pygame.draw.rect(surf, (240, 230, 255), blade)
            pygame.draw.rect(surf, PINK, blade, 3)
            pygame.draw.rect(surf, (60, 10, 60), (x - 34, blade.top - 10, 68, 12))
            pygame.draw.circle(surf, PINK, (x, y), int(50 + 20 * math.sin(self.T * 12)), 2)
            return
        if o["k"] == "mark" and o["m"] == "crackv":
            self.draw_crack(surf, o, off)
            return
        if o["k"] == "ball" and o.get("fut"):
            self.draw_futile_orb(surf, o, off)
            return
        super().draw_obj(surf, a, o, off)

    def draw_crack(self, surf, o, off):
        """A black ink-splat tear with jagged spikes and a thin white/pink rim, over a red glow."""
        x, y = o["x"] + off[0], o["y"] + off[1]
        age = o["t0"] - max(0.0, o["trig"])
        grow = min(1.0, age / 0.45)
        fade = min(1.0, max(0.0, o["trig"]) / 0.4)
        R = 64 * grow * (0.85 + 0.15 * fade)
        if R < 2:
            return
        rng = random.Random(o.get("sd", 0))
        n = 13
        pts = []
        for i in range(n * 2):
            a = TAU * i / (n * 2) + rng.uniform(-0.12, 0.12)
            rr = R * (rng.uniform(0.75, 1.35) if i % 2 == 0 else rng.uniform(0.3, 0.45))
            pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
        g = pygame.Surface((int(R * 5), int(R * 5)), pygame.SRCALPHA)
        c = g.get_width() // 2
        for k, al in ((2.3, 35), (1.6, 60), (1.1, 90)):
            pygame.draw.circle(g, (235, 30, 70, int(al * fade * (0.8 + 0.2 * math.sin(self.T * 18)))), (c, c),
                               int(R * k))
        surf.blit(g, (x - c, y - c))
        pygame.draw.polygon(surf, (6, 0, 10), pts)
        pygame.draw.polygon(surf, (255, 235, 250), pts, 2)
        pygame.draw.polygon(surf, PINK, [(x + (px - x) * 1.06, y + (py - y) * 1.06) for px, py in pts], 1)
        for i in range(5):  # specks of debris thrown out of the tear
            a = rng.uniform(0, TAU)
            d = R * (1.2 + 1.3 * ((age * 1.7 + rng.random()) % 1.0))
            pygame.draw.circle(surf, (20, 0, 20), (int(x + math.cos(a) * d), int(y + math.sin(a) * d)), 3)

    def futile_path(self, o):
        """The orb's recent positions (newest first, ~300 px of path), so its speed lines follow the curve it flew.
        Trails are matched to orbs by position, which also works on co-op clients (they rebuild objects each
        snapshot)."""
        now = pygame.time.get_ticks()
        trails = [t for t in getattr(self, "_fut_trails", []) if now - t["t"] < 250]
        here = (o["x"], o["y"])
        tr = min(trails, key=lambda t: math.dist(t["pts"][0], here), default=None)
        if tr is None or tr["t"] == now and tr["pts"][0] != here or math.dist(tr["pts"][0], here) > 90:
            tr = dict(pts=[here], t=now)
            trails.append(tr)
        elif math.dist(tr["pts"][0], here) > 2:
            tr["pts"].insert(0, here)
        tr["t"] = now
        total, keep = 0.0, 1
        for a, b in zip(tr["pts"], tr["pts"][1:]):
            total += math.dist(a, b)
            keep += 1
            if total > 320:
                break
        del tr["pts"][keep:]
        self._fut_trails = trails
        path = list(tr["pts"])
        # not enough history yet (just launched): continue straight back along its velocity
        sp = math.hypot(o["vx"], o["vy"]) or 1.0
        if total < 300:
            ex, ey = path[-1]
            if len(path) >= 2:
                dx, dy = path[-1][0] - path[-2][0], path[-1][1] - path[-2][1]
                d = math.hypot(dx, dy) or 1.0
                ux, uy = dx / d, dy / d
            else:
                ux, uy = -o["vx"] / sp, -o["vy"] / sp
            path.append((ex + ux * (300 - total), ey + uy * (300 - total)))
        return _smooth(path)

    def draw_futile_orb(self, surf, o, off):
        """A black spiked core inside a translucent pink sphere, red glare rays, thin red streaks behind it."""
        x, y = o["x"] + off[0], o["y"] + off[1]
        r = o["r"]
        T = self.T
        path = self.futile_path(o)  # its recent trajectory, newest first (world coordinates)
        for i, (side, ln) in enumerate(((-0.55, 210), (0.0, 280), (0.55, 190), (-0.25, 140), (0.3, 160))):
            pts = _offset_along(path, r * side, ln)
            if len(pts) >= 2:
                pygame.draw.lines(surf, (255, 40, 70) if i < 3 else (255, 120, 160), False,
                                  [(px + off[0], py + off[1]) for px, py in pts], 2 if i < 3 else 1)
        size = int(r * 6)
        g = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        for k, col in ((2.6, (235, 30, 70, 30)), (1.9, (255, 50, 110, 55)), (1.35, (255, 80, 170, 80))):
            pygame.draw.circle(g, col, (c, c), int(r * k))
        for i in range(10):  # flickering red glare rays
            a = TAU * i / 10 + T * 0.7 + 0.2 * math.sin(T * 13 + i)
            ln = r * (2.3 + 0.5 * math.sin(T * 9 + i * 1.7))
            pygame.draw.line(g, (255, 40, 80, 150), (c, c), (c + math.cos(a) * ln, c + math.sin(a) * ln), 2)
        pygame.draw.circle(g, (255, 120, 210, 95), (c, c), int(r))
        pygame.draw.circle(g, (255, 210, 245, 170), (c, c), int(r), 2)
        surf.blit(g, (x - c, y - c))
        for i in range(12):  # long thin black spikes from the core
            a = TAU * i / 12 + T * 1.6
            ln = r * (2.4 if i % 2 == 0 else 1.6)
            w = 0.14
            tip = (x + math.cos(a) * ln, y + math.sin(a) * ln)
            l1 = (x + math.cos(a + w) * r * 0.55, y + math.sin(a + w) * r * 0.55)
            l2 = (x + math.cos(a - w) * r * 0.55, y + math.sin(a - w) * r * 0.55)
            pygame.draw.polygon(surf, (255, 50, 110), [l1, tip, l2], 3)
            pygame.draw.polygon(surf, (8, 0, 12), [l1, tip, l2])
        pygame.draw.circle(surf, (8, 0, 12), (int(x), int(y)), int(r * 0.6))
        pygame.draw.circle(surf, (255, 60, 120), (int(x), int(y)), int(r * 0.6), 2)

    def draw_rift(self, surf, x, y):
        """The vertical pink rift she sinks into during FUTILE."""
        k = 1 - self.alpha / 255
        w, h = int(150 * k + 20), int(360 * k + 40)
        g = pygame.Surface((w * 2, h + 40), pygame.SRCALPHA)
        cx, cy = w, (h + 40) // 2
        for f, al in ((1.0, 40), (0.75, 70), (0.5, 120), (0.3, 190)):
            ew, eh = int(w * f), int(h * (0.6 + 0.4 * f))
            pygame.draw.ellipse(g, (255, 70, 200, int(al * k)), (cx - ew // 2, cy - eh // 2, ew, eh))
        pygame.draw.ellipse(g, (20, 0, 25, int(220 * k)), (cx - w // 10, cy - h // 3, w // 5, int(h / 1.5)))
        surf.blit(g, (x - cx, y - cy))

    # ================================================================== net
    def to_net(self):
        d = super().to_net()
        d.update(ty="cel", an=self.anim, at=round(self.anim_t, 2), asp=self.anim_speed, ln=self.line,
                 lc=round(self.line_c, 1), atn=self.attack_name, att=round(self.attack_name_t, 2), al=self.alpha,
                 tg=self.target, bc=self.beacons,
                 si=[int(self._standin.pos.x), int(self._standin.pos.y)] if getattr(self, "_standin", None) else None)
        return d

    def load(self, d):
        super().load(d)
        self.anim, self.anim_t, self.anim_speed = d["an"], d["at"], d["asp"]
        self.line, self.line_c = d["ln"], d["lc"]
        self.beacons = d.get("bc", [])
        self.standin_pos = d.get("si")
        self.attack_name, self.attack_name_t, self.alpha = d["atn"], d["att"], d["al"]
        self.target = d.get("tg")

    def client_update(self, dt, inp=None):
        super().client_update(dt, inp)
        self.anim_t += dt * self.anim_speed
        if self.line:
            self.line_c += dt * 34
        self.attack_name_t = max(0.0, self.attack_name_t - dt)

    def bpos_view(self):
        return self.boss_pos


from .entities import INTERACTABLE_CLASSES as _IC  # noqa: E402
_IC["Pylon"] = Pylon
_IC["CelestialVision"] = CelestialVision
from .void_enemies import Scrapmaw as _Scrapmaw  # noqa: E402
_IC["Scrapmaw"] = _Scrapmaw
