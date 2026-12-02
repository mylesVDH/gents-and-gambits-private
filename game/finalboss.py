"""ALI SHALILEH - ENRAGED: the ultimate final boss (remastered).

The owner of ALLES, waiting in The Ball Room. A twin-stick boss fight (you shoot him, he has an HP bar) with a
5-phase attack set built on what he is: a casino owner in a ballroom. Cards that stop mid-air and fly at you, coins
tossed all over the room, organ pipes erupting in a TOCCATA, a ROULETTE wheel over the whole floor (only one pocket
pays), the marble floor striking square by square (CHECKMATE), INVOICES that hunt you and burst, a 3/4 WALTZ where
he dashes round you, and ALL IN: a lattice of gold beams. The older school attacks (ties, doors, rulers, eyes,
swords...) stay in the mix. No Celestial-style attacks any more (no FALL, FUTILE, CRUMBLE or cutters).
The room starts as the calm grand ballroom; when he enrages it turns into a burning, cracking ballroom that gets
worse every phase.

Everything that has to be drawn lives in plain dicts/lists so the host can send it to clients as JSON.
"""
import math
import random
import pygame
from .settings import W, H, ROOM, ROOM_OUTER
from .util import V, draw_text, wrap_text
from .enemies import Enemy
from . import content as C

CFG = dict(attack_time=[9.0, 9.5, 10.0, 10.5, 11.0], speed=[1.45, 1.6, 1.75, 1.9, 2.05], density=0.6,  # was 0.72 (lower = denser)
           breather=1.25)
INTRO = ["So. You made it through every floor.",
         "The Classroom. David's Domain. The Storm. Even The Void.",
         "Every item. Every blessing. Every coin in my Vault... taken.",
         "Did you really think ALLES was free?",
         "Everything here has a price. And I always collect.",
         "ALLES... OR NOTHING."]
TAUNTS = [["Is that all you've got?", "Nice gun. I'll take it after.", "Every bullet costs you.",
           "You're dodging. I'm counting."],
          ["Your Mirror can't save you in here.", "The gods don't answer this deep.",
           "I built every floor you crawled through.", "Keep shooting. It tickles."],
          ["ALLES OR NOTHING!", "I OWN EVERY FLOOR OF THIS PLACE!", "YOU WILL LEAVE WITH NOTHING!",
           "EVERYTHING HAS A PRICE!"]]
PHASE_LINES = {2: "Fine. Let's raise the stakes.", 3: "You think you EARNED this?!",
               4: "No more rules. No more mercy.", 5: "IF I CAN'T HAVE ALLES... NOBODY CAN!"}
PHASE_LABELS = {2: "HE'S RAISING THE STAKES", 3: "HE'S LOSING IT", 4: "NO MORE MERCY", 5: "ALL OR NOTHING"}
DEFEAT = ["...Impossible.", "You actually... took it all.", "Then take it. ALLES is yours.", "But remember...",
          "...everything has a price."]

PATTERNS = {  # mostly one attack at a time; never more than two together
    1: [["cards"], ["ties"], ["coins"], ["doors"], ["math"], ["hats"], ["dash"], ["corners"], ["cheese"],
        ["papers"]],
    2: [["toccata"], ["invoices"], ["crush", "buttons"], ["rulers"], ["phone"], ["corridor"], ["spot"],
        ["sidebuttons"], ["beams"], ["cards"]],
    3: [["roulette"], ["ring"], ["bolts"], ["spiral"], ["x_heads"], ["eyes"], ["tiles"], ["invoices"],
        ["toccata"], ["eyes", "cards"], ["roulette", "coins"]],
    4: [["waltz"], ["roulette"], ["toccata"], ["slam"], ["projectors"], ["x_chaos"], ["x_swords"],
        ["x_scythe"], ["waltz", "cards"], ["projectors", "aimed"], ["toccata", "coins"]],
    5: [["allin"], ["roulette"], ["waltz"], ["toccata"], ["x_blaster"], ["roulette", "waltz"],
        ["allin", "cards"], ["x_blaster", "invoices"], ["toccata", "coins"]],
}
# OVERWHELM: on top of every attack he keeps a constant pressure layer going (at PRESSURE_SLOW x its usual interval)
PRESSURE = {1: [], 2: [], 3: ["cards"], 4: ["cards"], 5: ["cards"]}  # phase 3 joined (was from 4)
PRESSURE_SLOW = 2.2
# His weak stage: once per phase, right after his heaviest attack of that phase ends (see AliEngine.end_attack).
HEAVY = {1: "math", 2: "toccata", 3: "roulette", 4: "waltz", 5: "allin"}
WEAK_SECS, WEAK_WORD = 3.0, "OUT OF CHIPS!"
BREATHER = [1.0, 0.85, 0.7, 0.55, 0.4]  # the pause between attacks shrinks every phase (was 1.25 ... 0.6)
INTERVALS = {"ties": 0.28, "doors": 1.1, "buttons": 0.48, "beams": 0.8, "cheese": 0.9, "math": 0.24, "crush": 3.6,
             "spot": 1.9, "papers": 0.48, "hats": 0.65, "dash": 0.95, "ring": 1.5, "eyes": 1.6, "tiles": 1.45,
             "phone": 3.2, "bolts": 0.6, "spiral": 0.16, "sidebuttons": 0.3, "burst": 1.3, "aimed": 0.85,
             "corners": 1.4, "rulers": 0.95, "slam": 2.35, "projectors": 0.92, "corridor": 0.5, "fall": 1.02,
             "futile": 1.35, "crumble": 1.5, "pizza": 99.0, "x_bombs": 1.0, "x_scythe": 3.2, "x_chaos": 1.0,
             "x_heads": 0.85, "x_swords": 0.26, "x_slash": 1.6, "x_blaster": 1.25, "x_zone": 99.0,
             "x_rotslash": 0.2, "x_tunnel": 0.1,
             # the remaster's own attacks
             "cards": 1.55, "coins": 1.7, "toccata": 4.3, "roulette": 4.6, "checker": 3.9, "invoices": 1.5,
             "waltz": 5.6, "allin": 2.3}
FIRST = {"crush": 0.4, "phone": 0.3, "tiles": 0.3, "slam": 0.2, "corridor": 0.4, "pizza": 0.1, "fall": 0.7,
         "futile": 0.7, "crumble": 0.7, "spiral": 0.1, "x_zone": 0.1, "x_scythe": 0.3,
         "cards": 0.3, "coins": 0.4, "toccata": 0.3, "roulette": 0.2, "checker": 0.3, "invoices": 0.5, "waltz": 0.4,
         "allin": 0.4}

RED, PINK, ORANGE, WHITE = (230, 40, 50), (255, 90, 200), (255, 150, 40), (240, 240, 245)
GOLD = (255, 205, 70)
GOLD_DARK = (150, 100, 30)
COLS = {"r": RED, "p": PINK, "o": ORANGE, "w": WHITE, "b": (60, 170, 255), "y": (255, 230, 80), "g": GOLD}
SUIT_COLS = [(30, 30, 40), (230, 40, 60), (30, 30, 40), (230, 40, 60)]
S = 1.6    # speed / geometry scale from the original 460x220 box to the room
SZ = 1.4   # projectile / beam size scale
HIT_R = 9  # player hitbox radius vs his attacks


class PT:
    """Lets the ported attack code treat a Player like the original 'heart' dict."""
    __slots__ = ("p",)

    def __init__(self, p):
        self.p = p

    def __getitem__(self, k):
        p = self.p
        if k == "x":
            return p.pos.x
        if k == "y":
            return p.pos.y - 14
        if k == "mv":
            return 1 if p.vel.length() > 30 else 0
        if k == "down":
            return 0 if p.alive else 1
        raise KeyError(k)

    def __setitem__(self, k, v):
        if k == "x":
            self.p.pos.x = v
        elif k == "y":
            self.p.pos.y = v + 14

    def get(self, k, d=None):
        try:
            return self[k]
        except KeyError:
            return d


def _r(v, n=1):
    return round(v, n)


# =============================================================================== the boss entity
class AliBoss(Enemy):
    boss = True

    def __init__(self, run, engine):
        C.ENEMIES["_boss_ali_final"] = dict(sprite="Final/Ali Enraged", name="ALI SHALILEH - ENRAGED", ai="boss",
                                            hp=1, speed=120, dmg=16, height=170, cost=0, gold=0)
        super().__init__(run, "_boss_ali_final", V(ROOM.centerx, ROOM.top + 140))
        self.engine = engine
        self.bid = "ali_final"
        self.name = "ALI SHALILEH - ENRAGED"
        self.hp = self.max_hp = 4200 * run.hp_mult(late=False) * run.coop_boss_scale() * (1 + 0.25 * run.loop)
        self.dmg = 26 * run.diff_mult  # touching him (his WALTZ dash) hits for the same flat 26
        self.radius = 52
        self.spawn_t = 0.0
        self.active = True
        self.invuln = True
        self.final = True

    def update(self, dt, run):
        self.stun_t = 0.0
        self.knock = V()
        self.chill_t = 0.0
        super().update(dt, run)

    def contact_enabled(self):
        """His body doesn't hurt to touch (the picture is far bigger than him); only his WALTZ dash hits on contact."""
        wz = self.engine.spc.get("waltz")
        return not self.invuln and self.weak_t <= 0 and wz is not None and wz.get("st") == "dash"

    def think(self, dt, run):
        e = self.engine
        self.t += dt
        if self.weak_t > 0:  # a weak stage: he stands there, barely moving
            self.vel *= 0.85
            return
        wz = e.spc.get("waltz")
        if wz:  # WALTZ: hold still on the warning, then dash to the shown spot
            if wz["st"] == "dash":
                d = V(wz["x"], wz["y"]) - self.pos
                if d.length() > 1:
                    self.vel = d.normalize() * min(760 * min(1.2, e.speed / 1.6), d.length() * 14)
            else:
                self.vel *= 0.75
            return
        tx = ROOM.centerx + math.sin(self.t * 0.45) * (ROOM.w * 0.32)
        ty = ROOM.top + 130 + math.sin(self.t * 0.9) * 30
        if e.mode == "intro":
            tx, ty = ROOM.centerx, ROOM.top + 150
        d = V(tx, ty) - self.pos
        if d.length() > 4:
            self.steer(d.normalize() * min(self.speed, d.length() * 3), dt, 3)
        else:
            self.vel *= 0.9

    def on_death(self, run):
        self.engine.beaten()

    def draw(self, surf, off, assets):
        self.engine.draw_boss(surf, self, off, assets)


# =============================================================================== attack engine + arena
class AliEngine:
    def log_label(self):
        """For the run log: the boss and the attack pattern that is running."""
        name = getattr(getattr(self, "boss", None), "name", None) or "ALI SHALILEH"
        pat = getattr(self, "pattern", None)
        return f"{name}: {'+'.join(pat)}" if self.mode == "fight" and pat else name

    def __init__(self, run, view=False):
        self.run = run
        self.view = view
        self.mode = "intro"   # intro | enrage | fight | breather | beaten | done
        self.t = 0.0
        self.T = 0.0
        self.phase = 1
        self.enraged = 0.0    # 0..1 arena transformation
        self.turn = 0
        self.phase_turns = 0   # attacks started in this phase
        self.weak_done = set() # phases whose weak stage has happened (once per phase)
        self.pattern = []
        self.atk_len = 0.0
        self.atk_t = 0.0
        self.fbox = pygame.Rect(ROOM)
        self.say = ""
        self.say_t = 0.0
        self.label = ""
        self.label_t = 0.0
        self.intro_i = 0
        self.flash = 0.0
        self.glitch = 0.0
        self.objs = []
        self.spc = {}
        self.timers = {}
        self.boss = None
        self.boss_pos = (ROOM.centerx, ROOM.top + 150)
        self.embers = []
        self._face_cache = {}
        self._glow = None
        self._hall = None
        self._arena = None
        rng = random.Random(1337)
        self.cracks = []
        for _ in range(60):
            x, y = rng.uniform(ROOM.x + 20, ROOM.right - 20), rng.uniform(ROOM.y + 20, ROOM.bottom - 20)
            pts = [(x, y)]
            a = rng.uniform(0, math.tau)
            for _k in range(rng.randint(3, 7)):
                a += rng.uniform(-0.8, 0.8)
                x += math.cos(a) * rng.uniform(12, 34)
                y += math.sin(a) * rng.uniform(12, 34)
                pts.append((x, y))
            self.cracks.append(pts)
        self.hit_dmg = 26  # was 20, 16 before that (The Celestial sets her own)
        if not view:
            self.boss = AliBoss(run, self)
            run.enemies.append(self.boss)
            self.say, self.say_t = INTRO[0], self.line_time(INTRO[0])

    def snd(self, name, gap=0.05):
        pass

    def owns_room(self, room):
        return room.kind == "final"

    @property
    def speed(self):
        return CFG["speed"][self.phase - 1]

    @property
    def wscale(self):
        return 1 / (0.7 + 0.3 * self.speed)

    @property
    def hearts(self):
        return {str(p.pid): PT(p) for p in self.run.players}

    def alive_hearts(self):
        return [(p.pid, PT(p)) for p in self.run.alive_players()]

    @staticmethod
    def line_time(text):
        return 1.6 + len(text) / 22

    # ================================================================== net
    def to_net(self):
        objs = []
        for o in self.objs:
            objs.append({k: (_r(v, 2) if isinstance(v, float) else v) for k, v in o.items() if not k.startswith("_")})
        spc = {k: v for k, v in self.spc.items() if k in ("crush", "safe", "roulette", "checker", "waltz")}
        bp = self.boss.pos if self.boss is not None else V(self.boss_pos)
        return dict(ty="ali", m=self.mode, t=_r(self.t, 2), T=_r(self.T, 2), ph=self.phase, en=_r(self.enraged, 2),
                    say=self.say, st=_r(self.say_t, 2), lb=self.label, lt=_r(self.label_t, 2), objs=objs, spc=spc,
                    fx=_r(self.flash, 2), gl=_r(self.glitch, 2), bp=[int(bp.x), int(bp.y)])

    def load(self, d):
        self.mode, self.t, self.T, self.phase, self.enraged = d["m"], d["t"], d["T"], d["ph"], d["en"]
        self.say, self.say_t, self.label, self.label_t = d["say"], d["st"], d["lb"], d["lt"]
        self.objs, self.spc, self.flash, self.glitch = d["objs"], d["spc"], d["fx"], d["gl"]
        self.boss_pos = tuple(d["bp"])

    def client_update(self, dt, inp=None):
        self.T += dt
        for o in self.objs:
            if "vx" in o:
                o["x"] += o["vx"] * dt
                o["y"] += o["vy"] * dt
        self.flash = max(0.0, self.flash - dt)
        self.update_embers(dt)

    # =============================================================== update
    def tgt(self):
        al = self.alive_hearts()
        return random.choice(al)[1] if al else None

    def update(self, dt, inputs):
        run = self.run
        self.T += dt
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.glitch = max(0.0, self.glitch - dt)
        self.say_t = max(0.0, self.say_t - dt)
        self.label_t = max(0.0, self.label_t - dt)
        if self.boss is not None and not self.boss.dead:
            self.boss_pos = (self.boss.pos.x, self.boss.pos.y)
        skip = any("interact" in inputs.get(p.pid, {}).get("pressed", ()) for p in run.players)
        getattr(self, "m_" + self.mode)(dt, skip)
        self.update_embers(dt)

    def m_intro(self, dt, skip):
        if self.say_t <= 0 or (skip and self.t > 0.6):
            self.intro_i += 1
            self.t = 0.0
            if self.intro_i >= len(INTRO):
                self.mode, self.t = "enrage", 0.0
                self.label, self.label_t = "ALI SHALILEH - ENRAGED", 2.2
                self.flash = 1.0
                self.glitch = 1.2
                self.run.fx.add_shake(18)
                self.run.sound.play("boss")
                self.run.sound.play("explode")
                self.say_t = 0
                return
            self.say, self.say_t = INTRO[self.intro_i], self.line_time(INTRO[self.intro_i])

    def m_enrage(self, dt, skip):
        self.enraged = min(1.0, self.t / 1.2)
        if random.random() < 0.4:
            self.run.fx.burst((random.uniform(ROOM.x, ROOM.right), random.uniform(ROOM.y, ROOM.bottom)),
                              (255, 60, 60), 5, 200)
        if self.t > 1.6:
            self.enraged = 1.0
            if self.boss is not None:
                self.boss.invuln = False
            self.start_attack()

    def start_attack(self):
        self.mode, self.t = "fight", 0.0
        self.turn += 1
        self.phase_turns += 1
        pats = PATTERNS[self.phase]
        self.pattern = pats[(self.turn - 1) % len(pats)] if self.turn <= len(pats) else random.choice(pats)
        if self.phase not in self.weak_done and self.phase_turns >= 3 and HEAVY[self.phase] not in self.pattern:
            self.pattern = [HEAVY[self.phase]]  # a phase never goes by without his heavy attack coming
        forced = self.run.options.get("boss_attack")  # cheat menu: attack test (just that attack, no pressure)
        stack = self.run.options.get("boss_stack")     # ... or with the real fight's stacking
        if forced and hasattr(self, "sp_" + forced):
            combos = [p for p in PATTERNS[self.phase] if forced in p and len(p) > 1] if stack else []
            self.pattern = list(random.choice(combos)) if combos else [forced]
        self.atk_len = CFG["attack_time"][self.phase - 1]
        self.atk_t = 0.0
        self.objs = []
        self.spc = {}
        self.timers = {k: FIRST.get(k, 0.6) for k in self.pattern}
        self.pressure = {k: 0.8 + 0.4 * i for i, k in enumerate(PRESSURE.get(self.phase, [])) if k not in self.pattern}
        if forced and hasattr(self, "sp_" + forced) and not stack:
            self.pressure = {}
        if self.turn % 3 == 0:  # a heal pickup every 3rd attack (was every 2nd)
            from .entities import Pickup
            x, y = self.rand_in_box(60)
            self.run.room.pickups.append(Pickup((x, y), "heart", vel=(0, 0)))

    def next_spawn(self, k):
        n = len(self.run.players)
        coop = 1 / (1 + 0.12 * (n - 1))
        return INTERVALS[k] / (0.8 + 0.2 * self.speed) * (1.3 if len(self.pattern) > 1 else 1.0) * CFG["density"] * coop

    def m_fight(self, dt, skip):
        self.check_phase()
        if self.mode != "fight":
            return
        self.atk_t += dt
        left = self.atk_len - self.atk_t
        if left > 1.0:
            for k in self.pattern:
                self.timers[k] -= dt
                if self.timers[k] <= 0:
                    self.timers[k] += self.next_spawn(k)
                    getattr(self, "sp_" + k)()
            for k in list(getattr(self, "pressure", {})):  # the never-ending pressure layer
                self.pressure[k] -= dt
                if self.pressure[k] <= 0:
                    self.pressure[k] += self.next_spawn(k) * PRESSURE_SLOW
                    getattr(self, "sp_" + k)()
        self.update_props(dt)
        self.update_objs(dt)
        self.update_special(dt)
        self.check_hits()
        if self.atk_t >= self.atk_len:
            self.objs = []
            self.spc = {}
            self.mode, self.t = "breather", 0.0
            self.say, self.say_t = random.choice(TAUNTS[min(2, (self.phase - 1) // 2)]), 1.7
            self.end_attack()

    def end_attack(self):
        """His heaviest attack of the phase just ended: he is out of chips, once per phase."""
        b = self.boss
        if (b is None or b.dead or self.view or self.phase in self.weak_done or HEAVY[self.phase] not in self.pattern):
            return
        self.weak_done.add(self.phase)
        b.go_weak(self.run, WEAK_SECS, WEAK_WORD)

    def m_breather(self, dt, skip):
        self.check_phase()
        weak = self.boss is not None and self.boss.weak_t > 0  # no new attack while he is weak
        if self.mode == "breather" and self.t > BREATHER[self.phase - 1] and not weak:
            self.start_attack()

    def check_phase(self):
        b = self.boss
        if b is None or b.dead:
            return
        new_phase = max(1, min(5, 1 + int((1 - b.hp / b.max_hp) * 5)))
        if new_phase > self.phase:
            self.phase = new_phase
            self.phase_turns = 0
            b.weak_t, b.weak_word = 0.0, ""  # a new phase ends his weak stage
            self.label, self.label_t = PHASE_LABELS[new_phase], 1.8
            self.say, self.say_t = PHASE_LINES[new_phase], 2.4
            self.flash = 0.6
            self.glitch = 0.6
            self.run.fx.add_shake(16)
            self.run.fx.burst(b.pos, (255, 60, 60), 40, 400)
            self.run.clear_enemy_bullets(b.pos, 3000)
            self.run.sound.play("boss")
            self.objs = []
            self.spc = {}
            self.mode, self.t = "breather", -0.6

    def beaten(self):
        self.mode, self.t = "beaten", 0.0
        self.objs = []
        self.spc = {}
        self.intro_i = 0
        self.say, self.say_t = DEFEAT[0], self.line_time(DEFEAT[0])
        self.glitch = 2.0
        self.flash = 1.0
        self.run.sound.play("downed")

    def m_beaten(self, dt, skip):
        if self.say_t <= 0 or (skip and self.t > 0.6):
            self.intro_i += 1
            self.t = 0.0
            if self.intro_i >= len(DEFEAT):
                self.mode = "done"
                self.run.final_done(True)
                return
            self.say, self.say_t = DEFEAT[self.intro_i], self.line_time(DEFEAT[self.intro_i])

    def m_done(self, dt, skip):
        pass

    # ================================================================ objects
    def update_objs(self, dt):
        b = self.fbox
        keep = []
        bounds = b.inflate(500, 500)
        for o in self.objs:
            k = o["k"]
            o["_age"] = o.get("_age", 0.0) + dt
            if "life" in o:
                o["life"] -= dt
                if o["life"] <= 0:
                    continue
            if k == "ray":
                if o.get("fb") and self.boss is not None and not self.boss.dead:
                    o["x"], o["y"] = self.boss.pos.x, self.boss.pos.y
                if o.get("trk") is not None and (o["warn"] > o.get("lock", 0.4) or o.get("tact")):
                    h = self.hearts.get(str(o["trk"]))
                    if h and not h["down"]:
                        want = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                        if o.get("turn"):
                            diff = (want - o["a"] + math.pi) % math.tau - math.pi
                            turn = o["turn"]
                            if o.get("ns"):  # slower the closer the target is to the beam's origin
                                turn *= max(0.3, min(1.0, math.hypot(h["x"] - o["x"], h["y"] - o["y"]) / 380))
                            o["a"] += max(-turn * dt, min(turn * dt, diff))
                        else:
                            o["a"] = want
                if o.get("held"):  # how long a stored slash has been waiting (it fades as it waits)
                    o["ht"] = o.get("ht", 0.0) + dt
                if o["warn"] > 0:
                    o["warn"] -= dt
                    spin = o.get("rot", 0.0) * dt * o.get("wr", 1.0)
                    if o.get("ease"):  # spins fast, decelerates to a near stop right as it fires
                        spin *= max(0.0, o["warn"] / o["w0"]) ** 2
                    o["a"] += spin
                    if o["warn"] <= 0 and o["wd"] > 4 and not o.get("q"):
                        self.run.sound.play("zap", 0.05, (o["x"], o["y"]))
                else:
                    o["act"] -= dt
                    if not (o.get("ease") or o.get("fz")):  # eased/frozen beams stay exactly where they were drawn
                        o["a"] += o.get("rot", 0.0) * dt
                    if o["act"] <= 0:
                        continue
                keep.append(o)
                continue
            if k == "zone":
                if o.get("mv"):  # slides in a straight line, bouncing off the walls, until it locks
                    if o["warn"] > o.get("dlock", 0.2):
                        o["x"] += o["vx"] * dt
                        o["y"] += o["vy"] * dt
                        r = o.get("r", 0)
                        if not b.left + r < o["x"] < b.right - r:
                            o["vx"] = -o["vx"]
                            o["x"] = max(b.left + r, min(b.right - r, o["x"]))
                        if not b.top + r < o["y"] < b.bottom - r:
                            o["vy"] = -o["vy"]
                            o["y"] = max(b.top + r, min(b.bottom - r, o["y"]))
                    elif o["vx"] or o["vy"]:
                        o["vx"] = o["vy"] = 0.0
                if o.get("drift") and o["warn"] > 0.35:
                    if "dx" not in o or math.hypot(o["dx"] - o["x"], o["dy"] - o["y"]) < 8:
                        o["dx"] = max(b.x + 30, min(b.right - 30, o.get("cx", o["x"]) + random.uniform(-260, 260)))
                        o["dy"] = max(b.y + 30, min(b.bottom - 30, o.get("cy", o["y"]) + random.uniform(-200, 200)))
                    d = V(o["dx"] - o["x"], o["dy"] - o["y"])
                    if d.length() > 1:
                        d.scale_to_length(min(d.length(), o["drift"] * dt))
                        o["x"] += d.x
                        o["y"] += d.y
                if o.get("fol") is not None and o["warn"] > o.get("lock", 0.25):
                    h = self.hearts.get(str(o["fol"]))
                    if h:
                        d = V(h["x"] - o["x"], h["y"] - o["y"])
                        if d.length() > 1:
                            d.scale_to_length(min(d.length(), o.get("fs", 100) * dt))
                            o["x"] += d.x
                            o["y"] += d.y
                if o.get("pull") and o["warn"] > 0:
                    for _, h in self.alive_hearts():
                        d = V(o["x"] - h["x"], o["y"] - h["y"])
                        if 1 < d.length() < 170 * S:
                            d.scale_to_length(110 * S * dt)
                            h["x"] = h["x"] + d.x
                            h["y"] = h["y"] + d.y
                if o["warn"] > 0:
                    o["warn"] -= dt
                else:
                    o["act"] -= dt
                    if o["act"] <= 0:
                        continue
                keep.append(o)
                continue
            if k == "mark":
                o["trig"] -= dt
                if o.get("mx") is not None:
                    f = min(1.0, o["_age"] / o.get("mt", 0.7))
                    o["x"] = o["sx"] + (o["mx"] - o["sx"]) * f
                    o["y"] = o["sy"] + (o["my"] - o["sy"]) * f - math.sin(f * math.pi) * o.get("arc", 0)
                if o["trig"] <= 0:
                    if self.fire_mark(o):
                        keep.append(o)
                    continue
                keep.append(o)
                continue
            if k == "dagger":
                h = self.hearts.get(str(o.get("trk")))
                if o["st"] == "orbit":
                    o["oa"] += o["os"] * dt
                    if h:
                        o["cx"], o["cy"] = h["x"], h["y"]
                    o["x"] = o["cx"] + math.cos(o["oa"]) * o["orad"]
                    o["y"] = o["cy"] + math.sin(o["oa"]) * o["orad"]
                    o["a"] = math.atan2(o["cy"] - o["y"], o["cx"] - o["x"])
                    o["t1"] -= dt
                    if o["t1"] <= 0:
                        o["st"], o["t1"] = "aim", o.get("aim_t", 0.45)
                        self.snd("Silence_Daggers_Aim", 0.15)
                elif o["st"] == "aim":
                    if h:
                        o["a"] = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                    o["t1"] -= dt
                    if o["t1"] <= 0:
                        o["st"] = "fly"
                        sp = o.get("spd", 760)
                        o["vx"], o["vy"] = math.cos(o["a"]) * sp, math.sin(o["a"]) * sp
                        self.snd("Silence_Daggers_Fire", 0.15)
                else:
                    o["x"] += o["vx"] * dt
                    o["y"] += o["vy"] * dt
                    if not bounds.collidepoint(o["x"], o["y"]):
                        continue
                keep.append(o)
                continue
            # projectiles
            if k in ("phone", "ball") and o.get("home", 0) > 0:
                o["home"] -= dt
                h = self.hearts.get(str(o.get("trk")))
                if h and not h["down"]:
                    tx, ty = h["x"], h["y"]
                    if o.get("icpt") and hasattr(h, "p"):
                        sp0 = max(1.0, math.hypot(o["vx"], o["vy"]))
                        lead = min(1.2, math.hypot(tx - o["x"], ty - o["y"]) / sp0)
                        tx, ty = tx + h.p.vel.x * lead, ty + h.p.vel.y * lead
                    want = math.atan2(ty - o["y"], tx - o["x"])
                    cur = math.atan2(o["vy"], o["vx"])
                    diff = (want - cur + math.pi) % math.tau - math.pi
                    cur += max(-o["turn"] * dt, min(o["turn"] * dt, diff))
                    sp = math.hypot(o["vx"], o["vy"])
                    o["vx"], o["vy"] = math.cos(cur) * sp, math.sin(cur) * sp
            if k == "paper":
                o["vx"] = math.cos(o["_age"] * 2.4 + o.get("sw", 0)) * 70 * S
            if "g" in o:
                o["vy"] += o["g"] * dt
            if k == "scythe":
                o["a"] += 7.8 * dt
            o["x"] += o["vx"] * dt
            o["y"] += o["vy"] * dt
            if o.get("b", 0) > 0 or k == "scythe":
                hw, hh = o.get("w", 20) * SZ / 2, o.get("h", 20) * SZ / 2
                if (o["x"] - hw < b.x and o["vx"] < 0) or (o["x"] + hw > b.right and o["vx"] > 0):
                    o["vx"] *= -1
                    o["b"] = o.get("b", 99) - 1
                if (o["y"] - hh < b.y and o["vy"] < 0) or (o["y"] + hh > b.bottom and o["vy"] > 0):
                    o["vy"] *= -1
                    o["b"] = o.get("b", 99) - 1
            if not bounds.collidepoint(o["x"], o["y"]):
                continue
            keep.append(o)
        self.objs = keep

    def fire_mark(self, o):
        sp = self.speed
        kind = o["m"]
        if kind == "ring":
            n = 10 + 2 * self.phase
            for i in range(n):
                self.btn(o["x"], o["y"], math.tau * i / n, 150 * sp * S)
        elif kind == "corners":
            b = self.fbox
            for cx, cy in ((b.x, b.y), (b.right, b.y), (b.x, b.bottom), (b.right, b.bottom)):
                ang = math.atan2(b.centery - cy, b.centerx - cx)
                for dd in (-0.12, 0, 0.12):
                    self.btn(cx, cy, ang + dd, 130 * sp * S, r=7)
        elif kind == "burst":
            for i in range(9):
                self.btn(o["x"], o["y"], math.pi * i / 8, 120 * sp * S)
        elif kind == "dashrow":
            b = self.fbox
            side = o["side"]
            self.objs.append(dict(k="block", x=b.x - 40 if side > 0 else b.right + 40, y=o["y"], w=60, h=o["h"],
                                  vx=side * 900 * sp * S, vy=0.0))
            self.run.sound.play("dash", 0.05)
        elif kind == "bomb":
            for ang in (0.0, math.pi / 2):
                self.ray(o["x"], o["y"], ang, 26, 0.12, 0.32, "o")
            self.run.sound.play("explode", 0.05, (o["x"], o["y"]))
        elif kind == "head":
            h = self.hearts.get(str(o.get("trk"))) or self.tgt()
            if h:
                o["a"] = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
            self.btn(o["x"], o["y"], o["a"], 300 * min(1.3, sp) * 1.15 * S, r=7)
            o["n"] = o.get("n", 4) - 1
            o["trig"] = 0.13
            return o["n"] > 0
        elif kind == "aimed":
            h = self.tgt()
            if h:
                base = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                for d in (-0.25, 0.0, 0.25):
                    a = base + d
                    self.objs.append(dict(k="sym", ch=random.choice("+-×÷="), x=o["x"], y=o["y"], r=8,
                                          vx=math.cos(a) * 170 * sp * S, vy=math.sin(a) * 170 * sp * S))
        elif kind == "chaos":
            n = 14 if self.phase >= 4 else 12
            for i in range(n):
                a = math.tau * i / n
                v = 135 * min(1.3, sp) * 1.03 * S
                self.objs.append(dict(k="suit", su=i % 4, x=o["x"], y=o["y"], r=8, vx=math.cos(a) * v,
                                      vy=math.sin(a) * v))
            self.run.sound.play("explode", 0.05, (o["x"], o["y"]))
        elif kind == "orbs":
            for i in range(8):
                a = math.tau * i / 8
                self.objs.append(dict(k="spike", x=o["x"], y=o["y"], r=6, a=a, vx=math.cos(a) * 150 * S,
                                      vy=math.sin(a) * 150 * S))
        elif kind == "crack":
            h = self.hearts.get(str(o.get("trk"))) or self.tgt()
            a = math.atan2(h["y"] - o["y"], h["x"] - o["x"]) if h else 0
            v = 175 * sp * S
            self.objs.append(dict(k="ball", x=o["x"], y=o["y"], r=22 * S, vx=math.cos(a) * v, vy=math.sin(a) * v,
                                  home=1.9, turn=2.1, trk=o.get("trk")))
        elif kind == "sword":
            self.objs.append(dict(k="sword", x=o["x"], y=o["y"], a=o["a"], L=70 * S, vx=math.cos(o["a"]) * 610 * S,
                                  vy=math.sin(o["a"]) * 610 * S))
            self.run.sound.play("dash", 0.05)
        elif kind == "scythe":
            a = random.uniform(0, math.tau)
            v = 150 * sp * S
            self.objs.append(dict(k="scythe", x=o["x"], y=o["y"], a=0.0, L=80 * S, vx=math.cos(a) * v,
                                  vy=math.sin(a) * v, b=99, life=6.0, w=20, h=20))
        elif kind == "spiral_on":
            self.spc["spiral_on"] = 1
        elif kind == "slam":  # SLAM lands: two staggered rings and four floor cracks
            n = 14 + self.phase
            for i in range(n):
                self.btn(o["x"], o["y"], math.tau * i / n, 150 * min(1.4, self.speed) * S)
                self.btn(o["x"], o["y"], math.tau * (i + 0.5) / n, 95 * min(1.4, self.speed) * S)
            base = random.uniform(0, math.pi / 2)
            for k in range(4):
                self.ray(o["x"], o["y"], base + k * math.pi / 2, 16, 0.45, 0.25, "o", one=True)
            self.run.fx.add_shake(12)
            self.run.fx.ring((o["x"], o["y"]), 160, (255, 120, 60), 0.4)
            self.run.sound.play("explode", 0.05, (o["x"], o["y"]))
        elif kind == "coin":  # GOLD RUSH: a tossed coin lands and bursts
            n = 5 + (1 if self.phase >= 4 else 0)  # nerfed: was 6-8, faster
            off = random.uniform(0, math.tau)
            for i in range(n):
                self.btn(o["x"], o["y"], off + math.tau * i / n, 100 * min(1.4, self.speed) * S, r=6)
            self.run.fx.burst((o["x"], o["y"]), GOLD, 10, 220)
            self.run.sound.play("coin", 0.05, (o["x"], o["y"]))
        return False

    # ---------------------------------------------------------- primitives
    def btn(self, x, y, ang, v, r=6):
        self.objs.append(dict(k="btn", x=x, y=y, r=r, vx=math.cos(ang) * v, vy=math.sin(ang) * v))

    def ray(self, x, y, a, wd, warn, act, col="r", rot=0.0, one=False, trk=None, lock=0.4, wr=1.0, hx=4, **kw):
        o = dict(k="ray", x=x, y=y, a=a, wd=wd, warn=warn, w0=max(0.01, warn), act=act, c=col, rot=rot, wr=wr, hx=hx)
        o.update(kw)  # ease (spin slows to a stop), nd (harmless hit), q (no zap), held (stored indicator)
        if one:
            o["one"] = 1
        if trk is not None:
            o["trk"], o["lock"] = trk, lock
        self.objs.append(o)
        return o

    def zone(self, shape, x, y, warn, act, col="r", r=0, w=0, h=0, **kw):
        o = dict(k="zone", s=shape, x=x, y=y, r=r, w=w, h=h, warn=warn, w0=max(0.01, warn), act=act, c=col)
        o.update(kw)
        self.objs.append(o)
        return o

    def mark(self, m, x, y, trig, **kw):
        o = dict(k="mark", m=m, x=x, y=y, trig=trig, t0=max(0.01, trig))
        o.update(kw)
        self.objs.append(o)
        return o

    def heart_pid(self):
        al = self.alive_hearts()
        return random.choice(al)[0] if al else None

    def rand_in_box(self, margin=20):
        b = self.fbox
        return random.uniform(b.x + margin, b.right - margin), random.uniform(b.y + margin, b.bottom - margin)

    def edge_point(self, sides="LRT"):
        b = self.fbox
        side = random.choice(sides)
        if side == "L":
            return b.x - 14, random.uniform(b.y + 10, b.bottom - 10)
        if side == "R":
            return b.right + 14, random.uniform(b.y + 10, b.bottom - 10)
        if side == "T":
            return random.uniform(b.x + 10, b.right - 10), b.y - 14
        return random.uniform(b.x + 10, b.right - 10), b.bottom + 14

    # ============================================================== PHASE 1
    def sp_ties(self):
        b = self.fbox
        for _ in range(2):
            self.objs.append(dict(k="tie", x=random.uniform(b.x + 7, b.right - 7), y=b.y - 24, w=14, h=40, vx=0.0,
                                  vy=random.uniform(130, 210) * self.speed * S))

    def sp_cheese(self):
        b = self.fbox
        a = random.uniform(0.5, 2.6)
        v = 150 * self.speed * S
        self.objs.append(dict(k="cheese", x=random.uniform(b.x + 20, b.right - 20), y=b.y + 10, w=24, h=14,
                              vx=math.cos(a) * v, vy=math.sin(a) * v, b=3))

    def sp_doors(self):
        b = self.fbox
        side = random.choice([-1, 1])
        gap = 64 * S * 1.3
        gy = random.uniform(b.y + gap / 2 + 4, b.bottom - gap / 2 - 4)
        x = b.x - 20 if side > 0 else b.right + 20
        v = side * 150 * self.speed * S
        top_h, bot_h = gy - gap / 2 - b.y, b.bottom - (gy + gap / 2)
        if top_h > 2:
            self.objs.append(dict(k="door", x=x, y=b.y + top_h / 2, w=34, h=top_h / SZ, vx=v, vy=0.0))
        if bot_h > 2:
            self.objs.append(dict(k="door", x=x, y=b.bottom - bot_h / 2, w=34, h=bot_h / SZ, vx=v, vy=0.0))

    def sp_math(self):
        b = self.fbox
        for _ in range(2):
            self.objs.append(dict(k="sym", ch=random.choice("+-×÷="), x=random.uniform(b.x + 8, b.right - 8),
                                  y=b.y - 12, r=8, vx=random.choice([-1, 1]) * random.uniform(30, 70) * S,
                                  vy=random.uniform(150, 210) * self.speed * S))

    def sp_papers(self):
        b = self.fbox
        self.objs.append(dict(k="paper", x=random.uniform(b.x + 10, b.right - 10), y=b.y - 14, w=18, h=22, vx=0.0,
                              vy=random.uniform(55, 90) * min(1.2, self.speed) * S, sw=random.uniform(0, 6)))

    def sp_hats(self):
        b = self.fbox
        self.objs.append(dict(k="hat", x=random.uniform(b.x + 15, b.right - 15), y=b.bottom + 20, w=30, h=26,
                              vx=random.choice([-1, 1]) * 70 * S,
                              vy=-random.uniform(330, 420) * min(1.25, self.speed) * S * 1.25, g=430 * S * 1.2))

    def sp_dash(self):
        b = self.fbox
        h = 36 * SZ
        y = random.uniform(b.y + h / 2, b.bottom - h / 2)
        self.mark("dashrow", b.centerx, y, 0.75 * self.wscale, h=36, side=random.choice([-1, 1]))

    def sp_corners(self):
        self.mark("corners", self.fbox.centerx, self.fbox.centery, 0.5)

    # ============================================================== PHASE 2
    def sp_crush(self):
        if "crush" in self.spc:
            return
        b = self.fbox
        self.spc["crush"] = dict(st="warn", t=1.0 * self.wscale, gap=random.uniform(b.x + 90, b.right - 90), wl=0.0,
                                 wr=0.0, g=44 * S * (1 + 0.15 * (len(self.run.players) - 1)))

    def sp_buttons(self):
        x, y = self.edge_point("LRT")
        h = self.tgt()
        if h:
            self.btn(x, y, math.atan2(h["y"] - y, h["x"] - x), 190 * self.speed * S)

    def sp_phone(self):
        b = self.fbox
        cx, cy = random.choice([(b.x + 10, b.y + 10), (b.right - 10, b.y + 10), (b.x + 10, b.bottom - 10),
                                (b.right - 10, b.bottom - 10)])
        pid = self.heart_pid()
        v = 120 * self.speed * S
        h = self.hearts.get(str(pid))
        a = math.atan2(h["y"] - cy, h["x"] - cx) if h else 0
        self.objs.append(dict(k="phone", x=cx, y=cy, r=10, w=16, h=24, vx=math.cos(a) * v, vy=math.sin(a) * v,
                              home=99, turn=2.0, trk=pid, life=min(4.5, self.atk_len - self.atk_t - 0.5)))

    def sp_sidebuttons(self):
        b = self.fbox
        side = random.choice([-1, 1])
        y = random.uniform(b.y + 8, b.bottom - 8)
        x = b.x - 10 if side > 0 else b.right + 10
        self.objs.append(dict(k="btn", x=x, y=y, r=6, vx=side * random.uniform(150, 220) * self.speed * S, vy=0.0))

    def sp_rulers(self):
        b = self.fbox
        col = "b" if random.random() < 0.6 else "o"
        side = random.choice([-1, 1])
        if random.random() < 0.7:
            self.objs.append(dict(k="ruler", c=col, x=b.x - 8 if side > 0 else b.right + 8, y=b.centery, w=10,
                                  h=b.h / SZ, vx=side * 165 * self.speed * S, vy=0.0))
        else:
            self.objs.append(dict(k="ruler", c=col, x=b.centerx, y=b.y - 8 if side > 0 else b.bottom + 8, w=b.w / SZ,
                                  h=10, vx=0.0, vy=side * 165 * 0.8 * self.speed * S))

    def sp_corridor(self):
        """CORRIDOR: ruler walls scroll in from the right with a winding gap. Fixed spacing, gap size and drift
        (it no longer tightens with his speed - that made it impossible to follow)."""
        b = self.fbox
        self.spc["cor"] = self.spc.get("cor", random.uniform(0, 6)) + 0.18
        half = 85
        mid = b.centery + math.sin(self.spc["cor"]) * (b.h / 2 - half - 12)
        v = -200 * S
        th, bh = mid - half - b.y, b.bottom - (mid + half)
        if th > 1:
            self.objs.append(dict(k="ruler", c="w", x=b.right + 10, y=b.y + th / 2, w=14, h=th / SZ, vx=v, vy=0.0))
        if bh > 1:
            self.objs.append(dict(k="ruler", c="w", x=b.right + 10, y=b.bottom - bh / 2, w=14, h=bh / SZ, vx=v,
                                  vy=0.0))

    def sp_beams(self):
        b = self.fbox
        warn = 0.75 / self.speed
        if random.random() < 0.5:
            self.zone("rect", b.centerx, random.uniform(b.y + 30, b.bottom - 30), warn, 0.35, w=b.w, h=34 * SZ)
        else:
            self.zone("rect", random.uniform(b.x + 30, b.right - 30), b.centery, warn, 0.35, w=34 * SZ, h=b.h)

    def sp_spot(self):
        b = self.fbox
        cx, cy = random.choice([(b.x + 60, b.y + 60), (b.right - 60, b.y + 60), (b.x + 60, b.bottom - 60),
                                (b.right - 60, b.bottom - 60)])
        self.zone("circ", cx, cy, 1.5 / (0.6 + 0.4 * self.speed), 0.3, col="y", r=34 * S, fol=self.heart_pid(),
                  fs=95 * self.speed * S, lock=0.25)

    # ============================================================== PHASE 3
    def sp_ring(self):
        x, y = self.rand_in_box(40)
        for _ in range(20):
            x, y = self.rand_in_box(40)
            if all(math.hypot(h["x"] - x, h["y"] - y) > 90 for _, h in self.alive_hearts()):
                break
        self.mark("ring", x, y, 0.8)

    def sp_eyes(self):
        x, y = self.edge_point("LRT")
        pid = self.heart_pid()
        h = self.hearts.get(str(pid))
        a = math.atan2(h["y"] - y, h["x"] - x) if h else 0
        o = self.ray(x, y, a, 18, 1.1 * self.wscale, 0.35, "r", one=True, trk=pid, lock=0.4, hx=0)
        o["eye"] = 1

    def sp_tiles(self):
        b = self.fbox
        cw, ch = b.w / 5, b.h / 3
        cells = [(i, j) for i in range(5) for j in range(3)]
        lit = set()
        for _ in range(30):
            lit = set(random.sample(cells, random.choice([7, 8])))
            if all(any((i + di, j + dj) in cells and (i + di, j + dj) not in lit
                       for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))) for i, j in lit):
                break
        for i, j in lit:
            self.zone("rect", b.x + cw * (i + 0.5), b.y + ch * (j + 0.5), 0.85 * self.wscale, 0.4, w=cw - 6,
                      h=ch - 6, tile=1)

    def sp_bolts(self):
        b = self.fbox
        h = self.tgt()
        x = h["x"] if (h and random.random() < 0.4) else random.uniform(b.x + 8, b.right - 8)
        self.zone("rect", x, b.centery, 0.65 * self.wscale, 0.28, col="y", w=16 * SZ, h=b.h, bolt=1)

    def sp_burst(self):
        b = self.fbox
        self.mark("burst", random.uniform(b.x + 30, b.right - 30), b.y + 2, 0.35)

    def sp_spiral(self):
        b = self.fbox
        if "spiral" not in self.spc:
            self.spc["spiral"] = 0.0
            self.mark("spiral_on", b.centerx, b.y + 22, 1.0)
            return
        if not self.spc.get("spiral_on"):
            return
        self.spc["spiral"] += 0.55
        a = self.spc["spiral"]
        v = 80 * min(1.3, self.speed) * S
        ex, ey = (self.boss.pos.x, self.boss.pos.y) if self.boss else (b.centerx, b.y + 22)
        for k in (0, math.pi):
            aa = a + k
            self.objs.append(dict(k="sym", ch=random.choice("+-×÷="), x=ex, y=ey, r=8,
                                  vx=math.cos(aa) * v, vy=abs(math.sin(aa)) * v + 25 * S))

    def sp_x_bombs(self):
        x, y = self.rand_in_box(30)
        self.mark("bomb", x, y, 1.3 * self.wscale)

    def sp_x_heads(self):
        x, y = self.edge_point("LRT")
        pid = self.heart_pid()
        h = self.hearts.get(str(pid))
        a = math.atan2(h["y"] - y, h["x"] - x) if h else 0
        self.mark("head", x, y, 0.5 * self.wscale, a=a, trk=pid, n=4)

    # ============================================================== PHASE 4
    def sp_slam(self):
        """SLAM: a red circle marks where you stand; ~0.85 s later he slams down there - two staggered rings of
        buttons burst out and four cracks run across the floor from the impact (each shown first)."""
        h = self.tgt()
        if not h:
            return
        w = self.wscale
        x, y = h["x"], h["y"]
        self.zone("circ", x, y, 0.85 * w, 0.2, col="r", r=88)
        self.mark("slam", x, y, 0.85 * w, hidden=1)
        self.run.sound.play("dash", 0.1)

    def sp_projectors(self):
        side = random.choice("LRTB")
        sides = [side] + ([{"L": "R", "R": "L", "T": "B", "B": "T"}[side]] if random.random() < 0.4 else [])
        for k, sd in enumerate(sides):
            x, y = self.edge_point(sd)
            h = self.tgt()
            if not h:
                return
            a = math.atan2(h["y"] + random.uniform(-10, 10) - y, h["x"] + random.uniform(-10, 10) - x)
            o = self.ray(x, y, a, 36, (0.66 if k == 0 else 0.9) * self.wscale, 0.4, "w", one=True, hx=0)
            o["proj"] = 1

    def sp_aimed(self):
        b = self.fbox
        self.mark("aimed", random.uniform(b.x + 20, b.right - 20), b.y - 10, 0.3)

    def sp_x_chaos(self):
        b = self.fbox
        tx, ty = self.rand_in_box(40)
        sx = random.uniform(b.x, b.right)
        self.mark("chaos", sx, b.y - 30, 1.3, sx=sx, sy=b.y - 30, mx=tx, my=ty, mt=0.7, arc=80)

    def sp_x_swords(self):
        b = self.fbox
        h = self.tgt()
        px, py = (h["x"], h["y"]) if (h and random.random() < 0.5) else self.rand_in_box(10)
        a = random.uniform(0, math.tau)
        diag = math.hypot(b.w, b.h) / 2 + 60
        sx, sy = px - math.cos(a) * diag, py - math.sin(a) * diag
        warn = 0.47 * self.wscale
        self.ray(px, py, a, 4, warn, 0.0, "w")
        self.mark("sword", sx, sy, warn, a=a)

    def sp_x_scythe(self):
        if sum(1 for o in self.objs if o["k"] == "scythe" or o.get("m") == "scythe") >= 1 + len(self.run.players) // 3:
            return
        x, y = self.rand_in_box(60)
        self.mark("scythe", x, y, 0.9)

    def sp_crumble(self):
        st = self.spc.get("crumble", 0)
        self.spc["crumble"] = st + 1
        h = self.tgt()
        if not h:
            return
        w = self.wscale
        step = st % 3
        if step == 0:
            pts = [(h["x"], h["y"])]
            for _ in range(300):
                if len(pts) >= 9 + 3 * (len(self.run.players) - 1):
                    break
                x, y = self.rand_in_box(30)
                if all(math.hypot(x - px, y - py) >= 44 * S for px, py in pts):
                    pts.append((x, y))
            for x, y in pts:
                self.zone("circ", x, y, 1.0 * w, 0.25, col="p", r=26 * S)
        elif step == 1:
            a = random.uniform(0, math.tau)
            self.zone("circ", h["x"] + math.cos(a) * 55 * S, h["y"] + math.sin(a) * 55 * S, 1.25 * w, 0.25, col="p",
                      r=56 * S, pull=1)
        else:
            base = random.uniform(0, math.pi)
            for i in range(3):
                self.ray(h["x"], h["y"], base + i * math.pi / 3, 21, 0.8 * w, 0.32, "p")

    # ============================================================== PHASE 5
    def sp_fall(self):
        st = self.spc.get("fall", 0)
        self.spc["fall"] = st + 1
        h = self.tgt()
        if not h:
            return
        w = self.wscale
        b = self.fbox
        step = st % 6
        if step <= 2:
            self.ray(h["x"], h["y"], random.uniform(0, math.pi), 36, 0.68 * w, 0.32, "r")
        elif step == 3:
            base = random.uniform(0, math.pi)
            for i in range(4):
                self.ray(h["x"], h["y"], base + i * math.pi / 4, 30, 0.85 * w, 0.32, "r")
        elif step == 4:
            for i in range(4):
                a = math.tau * i / 4 + math.pi / 4
                x, y = h["x"] + math.cos(a) * 50 * S, h["y"] + math.sin(a) * 50 * S
                self.zone("circ", x, y, 0.9 * w, 0.15, col="r", r=22 * S)
                self.mark("orbs", x, y, 0.9 * w, hidden=1)
        else:
            rot = random.choice([-1, 1]) * 0.95
            base = random.uniform(0, math.pi)
            for i in range(4):
                self.ray(b.centerx, b.centery, base + i * math.pi / 4, 24, 1.2 * w, 0.32, "r", rot=rot)

    def sp_futile(self):
        b = self.fbox
        x, y = self.edge_point("LRTB")
        self.mark("crack", min(max(x, b.x), b.right), min(max(y, b.y), b.bottom), 0.7 * self.wscale,
                  trk=self.heart_pid())

    def sp_pizza(self):
        b = self.fbox
        n = 3 if self.phase >= 5 else 2
        rot = random.choice([-1, 1]) * (0.43 + 0.035 * self.phase) * min(1.15, self.speed)
        base = random.uniform(0, math.pi)
        cx, cy = (self.boss.pos.x, self.boss.pos.y) if self.boss else b.center
        for i in range(n):
            self.ray(cx, cy, base + i * math.pi / n, 10, 1.2, self.atk_len, "p", rot=rot, wr=0.4, hx=2)

    def sp_x_slash(self):
        b = self.fbox
        a = random.uniform(0.35, 0.8) * random.choice([-1, 1])
        cx, cy = b.centerx + random.uniform(-120, 120), b.centery + random.uniform(-60, 60)
        self.ray(cx, cy, a, 48, 0.82 * self.wscale, 0.32, "p")
        self.ray(cx, cy, -a, 48, 1.12 * self.wscale, 0.32, "p")

    def sp_x_blaster(self):
        k = 2 if self.phase >= 3 else 1
        for i in range(k):
            x, y = self.edge_point("LRTB")
            h = self.tgt()
            if not h:
                return
            a = math.atan2(h["y"] + random.uniform(-20, 20) - y, h["x"] + random.uniform(-20, 20) - x)
            o = self.ray(x, y, a, 48, (1.05 + 0.4 * i) * self.wscale, 0.32, "w", one=True, hx=0)
            o["blaster"] = 1

    def sp_x_rotslash(self):
        rs = self.spc.setdefault("rot", dict(i=0, pause=0.0, c=None, base=0.0))
        if rs["pause"] > 0:
            rs["pause"] -= self.next_spawn("x_rotslash")
            return
        if rs["c"] is None:
            h = self.tgt()
            rs["c"] = [h["x"], h["y"]] if h else list(self.rand_in_box(60))
            rs["base"] = random.uniform(0, math.pi)
        self.ray(rs["c"][0], rs["c"][1], rs["base"] + rs["i"] * 0.3, 25, 0.5 * self.wscale, 0.22, "p")
        rs["i"] += 1
        if rs["i"] >= 18:
            rs.update(i=0, pause=0.8, c=None)

    def sp_x_zone(self):
        if "safe" in self.spc:
            return
        b = self.fbox
        size = (96 if self.phase >= 4 else 115) * S * 1.6 * (1 + 0.15 * (len(self.run.players) - 1))
        wps = [list(self.rand_in_box(size / 2 + 4)) for _ in range(12)]
        self.spc["safe"] = dict(x=b.centerx, y=b.centery, s=size, warn=1.6, wps=wps)

    def sp_x_tunnel(self):
        b = self.fbox
        self.spc["tun"] = self.spc.get("tun", random.uniform(0, 6)) + 0.11
        a = self.spc["tun"]
        gap = (58 if self.phase >= 4 else 64) * S * 1.3
        mid = b.centery + (math.sin(a) * 0.65 + math.sin(2.3 * a + 1) * 0.35) * (b.h / 2 - gap / 2 - 8)
        v = -200 * min(1.3, self.speed) * S
        th, bh = mid - gap / 2 - b.y, b.bottom - (mid + gap / 2)
        if th > 1:
            self.objs.append(dict(k="tsword", x=b.right + 10, y=b.y + th / 2, w=12, h=th / SZ, vx=v, vy=0.0))
        if bh > 1:
            self.objs.append(dict(k="tsword", x=b.right + 10, y=b.bottom - bh / 2, w=12, h=bh / SZ, vx=v, vy=0.0))

    # ======================================================= THE REMASTER'S ATTACKS
    def boss_xy(self):
        return (self.boss.pos.x, self.boss.pos.y) if self.boss is not None else self.fbox.center

    def sp_cards(self):
        """CARDS: he deals a fan of cards; they slide out, stop mid-air, aim at you, and fly."""
        bx, by = self.boss_xy()
        n = 5 + self.phase // 2
        base = random.uniform(0, math.tau)
        pid = self.heart_pid()
        for i in range(n):
            a = base + math.tau * i / n
            v = random.uniform(330, 420) * S
            self.objs.append(dict(k="card", x=bx, y=by, r=7, vx=math.cos(a) * v, vy=math.sin(a) * v, st="out",
                                  t1=0.5 + 0.06 * i, a=a, su=i % 4, trk=pid))
        self.run.sound.play("dash", 0.05)

    def sp_coins(self):
        """GOLD RUSH: coins tossed in high arcs land all over the room (some right on you) and burst."""
        bx, by = self.boss_xy()
        for _ in range(2 + self.phase // 2):  # nerfed: was 2 + phase coins
            tx, ty = self.rand_in_box(40)
            h = self.tgt()
            if h and random.random() < 0.25:
                tx = min(self.fbox.right - 20, max(self.fbox.x + 20, h["x"] + random.uniform(-50, 50)))
                ty = min(self.fbox.bottom - 20, max(self.fbox.y + 20, h["y"] + random.uniform(-50, 50)))
            t = random.uniform(0.85, 1.15) * self.wscale
            self.mark("coin", bx, by, t, sx=bx, sy=by, mx=tx, my=ty, mt=t, arc=170)

    def sp_toccata(self):
        """TOCCATA: organ pipes erupt column by column across the room; the gap between them wanders like a melody."""
        b = self.fbox
        step = 78
        cols = int(b.w // step)
        ltr = random.random() < 0.5
        gap = max(150, 195 - 9 * self.phase)  # nerfed: was 150 - 10 per phase (min 100)
        y = random.uniform(b.y + gap, b.bottom - gap)
        w = self.wscale
        for i in range(cols):
            x = b.x + step / 2 + (i if ltr else cols - 1 - i) * step
            y = min(b.bottom - gap / 2 - 10, max(b.y + gap / 2 + 10, y + random.choice((-1, 0, 0, 1)) * 36))
            top_h = (y - gap / 2) - b.y
            bot_h = b.bottom - (y + gap / 2)
            warn = (1.0 + i * 0.11) * w  # nerfed: a slower sweep
            if top_h > 4:
                self.zone("rect", x, b.y + top_h / 2, warn, 0.26, col="y", w=step - 10, h=top_h, pipe=1, end=1)
            if bot_h > 4:
                self.zone("rect", x, b.bottom - bot_h / 2, warn, 0.26, col="y", w=step - 10, h=bot_h, pipe=1, end=-1)
        self.run.sound.play("br_organ", 0.2)

    def sp_roulette(self):
        """ROULETTE: a wheel over the whole floor spins, slows, shows the one pocket that pays (never the one you are
        standing in, and it keeps turning), then every other pocket strikes."""
        if "roulette" in self.spc:
            return
        b = self.fbox
        n = 8 if self.phase < 5 else 10
        self.spc["roulette"] = dict(x=b.centerx, y=b.centery, a=random.uniform(0, math.tau),
                                    sp=random.choice((-1, 1)) * 6.5, n=n, st="spin", t=1.5 * self.wscale, win=-1,
                                    ball=0.0)
        self.run.sound.play("slots", 0.1)

    @staticmethod
    def sector(r, x, y):
        ang = math.atan2(y - r["y"], x - r["x"]) - r["a"]
        return int((ang % math.tau) / (math.tau / r["n"])) % r["n"]

    def sp_checker(self):
        """CHECKMATE: the marble floor strikes square by square - one colour, then the other, a few times over."""
        if "checker" in self.spc:
            return
        b = self.fbox
        self.spc["checker"] = dict(x=b.centerx, y=b.centery, par=random.randint(0, 1), st="warn",
                                   t=0.95 * self.wscale, n=3 + (1 if self.phase >= 5 else 0), s=92)

    @staticmethod
    def parity(c, x, y):
        u = ((x - c["x"]) + (y - c["y"])) / c["s"]
        v = ((x - c["x"]) - (y - c["y"])) / c["s"]
        return (math.floor(u) + math.floor(v)) % 2

    def sp_invoices(self):
        """INVOICES: bills flutter out of him, hunt you down, and burst when they come due."""
        bx, by = self.boss_xy()
        for i in range(1 + self.phase // 2):
            a = random.uniform(0, math.tau)
            v = 230 * S
            self.objs.append(dict(k="bill", x=bx, y=by, r=9, vx=math.cos(a) * v, vy=math.sin(a) * v,
                                  trk=self.heart_pid(), fuse=(2.3 + 0.35 * i) * self.wscale, w=18, h=12))

    def sp_waltz(self):
        """WALTZ: he dances at you in 3/4 - three dashes in a triangle round you; every step lands with a ring of
        card suits. Each dash is shown first."""
        if "waltz" in self.spc or self.boss is None:
            return
        self.spc["waltz"] = dict(a0=random.uniform(0, math.tau), k=0, st="warn", t=0.85 * self.wscale, x=0.0, y=0.0)
        self.waltz_target(self.spc["waltz"])

    def waltz_target(self, wz):
        b = self.fbox
        h = self.tgt()
        cx, cy = (h["x"], h["y"]) if h else b.center
        a = wz["a0"] + wz["k"] * math.tau / 3 * (1 if wz["k"] < 3 else -1)
        wz["x"] = min(b.right - 60, max(b.x + 60, cx + math.cos(a) * 200))
        wz["y"] = min(b.bottom - 60, max(b.y + 60, cy + math.sin(a) * 200))

    def sp_allin(self):
        """ALL IN: a lattice of gold beams across the whole room; the open squares shift every time."""
        b = self.fbox
        st = self.spc.get("allin_i", 0)
        self.spc["allin_i"] = st + 1
        sx, sy = 150, 140
        ox, oy = (st % 2) * sx / 2, (st % 2) * sy / 2
        w = self.wscale
        x = b.x + 40 + ox
        while x < b.right - 10:
            self.ray(x, b.centery, math.pi / 2, 16, 1.0 * w, 0.3, "g", q=1)
            x += sx
        y = b.y + 40 + oy
        while y < b.bottom - 10:
            self.ray(b.centerx, y, 0.0, 16, 1.0 * w, 0.3, "g", q=1)
            y += sy
        self.run.sound.play("zap", 0.1)

    def update_props(self, dt):
        """Stop-and-go cards and homing invoices (update_objs then moves them)."""
        for o in list(self.objs):
            k = o["k"]
            if k == "card":
                o["t1"] -= dt
                if o["st"] == "out":
                    f = math.exp(-4.5 * dt)
                    o["vx"] *= f
                    o["vy"] *= f
                    if o["t1"] <= 0:
                        o["st"], o["t1"] = "hold", 0.42 * self.wscale
                        o["vx"] = o["vy"] = 0.0
                elif o["st"] == "hold":
                    h = self.hearts.get(str(o.get("trk"))) or self.tgt()
                    if h:
                        o["a"] = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                    if o["t1"] <= 0:
                        o["st"] = "go"
                        v = 540 * S * min(1.35, self.speed / 1.45)
                        o["vx"], o["vy"] = math.cos(o["a"]) * v, math.sin(o["a"]) * v
            elif k == "bill":
                o["fuse"] -= dt
                h = self.hearts.get(str(o.get("trk")))
                if h and not h["down"]:
                    want = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                    cur = math.atan2(o["vy"], o["vx"])
                    diff = (want - cur + math.pi) % math.tau - math.pi
                    cur += max(-1.7 * dt, min(1.7 * dt, diff))
                    sp = math.hypot(o["vx"], o["vy"])
                    o["vx"], o["vy"] = math.cos(cur) * sp, math.sin(cur) * sp
                if o["fuse"] <= 0 and "life" not in o:
                    n = 8 if self.phase < 4 else 10
                    off = random.uniform(0, math.tau)
                    for i in range(n):
                        self.btn(o["x"], o["y"], off + math.tau * i / n, 150 * min(1.4, self.speed) * S)
                    self.run.fx.burst((o["x"], o["y"]), (255, 80, 80), 12, 200)
                    self.run.sound.play("explode", 0.08, (o["x"], o["y"]))
                    o["life"] = 0.0

    # ---------------------------------------------------------- specials
    def update_special(self, dt):
        b = self.fbox
        r = self.spc.get("roulette")
        if r:
            r["t"] -= dt
            r["a"] += r["sp"] * dt
            r["ball"] -= r["sp"] * 1.7 * dt
            if r["st"] == "spin":
                r["sp"] *= math.exp(-0.8 * dt)
                if r["t"] <= 0:
                    r["st"], r["t"] = "settle", max(0.75, 1.0 * self.wscale)
                    taken = {self.sector(r, h["x"], h["y"]) for _, h in self.alive_hearts()}
                    pockets = [i for i in range(r["n"]) if i not in taken] or list(range(r["n"]))
                    r["win"] = random.choice(pockets)
                    self.run.sound.play("coin", 0.1)
            elif r["st"] == "settle":
                r["sp"] *= math.exp(-2.4 * dt)
                if r["t"] <= 0:
                    r["st"], r["t"] = "pay", 0.4
                    self.run.fx.add_shake(10)
                    self.run.sound.play("explode", 0.1)
            elif r["t"] <= 0:
                del self.spc["roulette"]
        c = self.spc.get("checker")
        if c:
            c["t"] -= dt
            if c["st"] == "warn" and c["t"] <= 0:
                c["st"], c["t"] = "act", 0.3
                self.run.fx.add_shake(5)
                self.run.sound.play("blank", 0.1)
            elif c["st"] == "act" and c["t"] <= 0:
                c["n"] -= 1
                if c["n"] <= 0:
                    del self.spc["checker"]
                else:
                    c["par"] ^= 1
                    c["st"], c["t"] = "warn", 0.72 * self.wscale
        wz = self.spc.get("waltz")
        if wz:
            wz["t"] -= dt
            if wz["st"] == "warn":
                if wz["t"] <= 0:
                    wz["st"], wz["t"] = "dash", 0.0
                    self.run.sound.play("dash", 0.05)
            elif self.boss is None or self.boss.dead:
                del self.spc["waltz"]
            else:
                bp = self.boss.pos
                if math.hypot(wz["x"] - bp.x, wz["y"] - bp.y) < 24 or wz["t"] < -0.7:
                    n = 8 + self.phase
                    off = random.uniform(0, math.tau)
                    for i in range(n):
                        a = off + math.tau * i / n
                        v = 120 * min(1.3, self.speed) * S
                        self.objs.append(dict(k="suit", su=i % 4, x=bp.x, y=bp.y, r=8, vx=math.cos(a) * v,
                                              vy=math.sin(a) * v))
                    self.run.fx.add_shake(7)
                    self.run.fx.ring(bp, 120, GOLD, 0.35)
                    self.run.sound.play("explode", 0.05, bp)
                    wz["k"] += 1
                    if wz["k"] >= 3:  # one bar of 3/4 (was two)
                        del self.spc["waltz"]
                    else:
                        self.waltz_target(wz)
                        wz["st"], wz["t"] = "warn", 0.5 * self.wscale
        c = self.spc.get("crush")
        if c:
            v = 130 * self.speed * S
            if c["st"] == "warn":
                c["t"] -= dt
                if c["t"] <= 0:
                    c["st"] = "close"
            elif c["st"] == "close":
                lt, rt = c["gap"] - c["g"] / 2 - b.x, b.right - (c["gap"] + c["g"] / 2)
                c["wl"] = min(lt, c["wl"] + v * dt)
                c["wr"] = min(rt, c["wr"] + v * dt)
                if c["wl"] >= lt and c["wr"] >= rt:
                    c["st"], c["t"] = "hold", 0.9
            elif c["st"] == "hold":
                c["t"] -= dt
                if c["t"] <= 0:
                    c["st"] = "open"
            else:
                c["wl"] = max(0.0, c["wl"] - v * 1.4 * dt)
                c["wr"] = max(0.0, c["wr"] - v * 1.4 * dt)
                if c["wl"] <= 0 and c["wr"] <= 0:
                    del self.spc["crush"]
        z = self.spc.get("safe")
        if z:
            if not z["wps"]:
                z["wps"] = [list(self.rand_in_box(z["s"] / 2 + 4)) for _ in range(12)]
            tx, ty = z["wps"][0]
            d = V(tx - z["x"], ty - z["y"])
            spd = 96 * S * (0.5 if z["warn"] > 0 else 1.0)
            if d.length() < spd * dt + 1:
                z["x"], z["y"] = tx, ty
                z["wps"].pop(0)
            else:
                d.scale_to_length(spd * dt)
                z["x"] += d.x
                z["y"] += d.y
            z["warn"] = max(0.0, z["warn"] - dt)

    # ---------------------------------------------------------------- hits
    def check_hits(self):
        run = self.run
        b = self.fbox
        c = self.spc.get("crush")
        z = self.spc.get("safe")
        # Ali hits for a flat amount (only the difficulty scales it); The Celestial scales with depth as before
        dmg = getattr(self, "hit_dmg", 16) * (run.diff_mult if self.FLAT_DMG else run.dmg_mult())
        for p in run.alive_players():
            if p.inv > 0 or p.dash_t > 0 or p.sick_t > 0 or p.boon_choice:
                continue
            hx, hy = p.pos.x, p.pos.y - 14
            moving = p.vel.length() > 30
            hit = False
            if c and c["st"] != "warn" and (hx < b.x + c["wl"] or hx > b.right - c["wr"]):
                hit = True
            if z and z["warn"] <= 0 and (abs(hx - z["x"]) > z["s"] / 2 or abs(hy - z["y"]) > z["s"] / 2):
                hit = True
            ro = self.spc.get("roulette")
            if ro and ro["st"] == "pay" and self.sector(ro, hx, hy) != ro["win"]:
                hit = True
            ck = self.spc.get("checker")
            if ck and ck["st"] == "act" and self.parity(ck, hx, hy) == ck["par"]:
                hit = True
            for o in self.objs:
                if hit:
                    break
                k = o["k"]
                if k == "mark":
                    continue
                if k == "ray":
                    if o["warn"] > 0 or o["act"] <= 0 or o["wd"] <= 4 or o.get("nd"):
                        continue
                    ca, sa = math.cos(o["a"]), math.sin(o["a"])
                    dx, dy = hx - o["x"], hy - o["y"]
                    if o.get("one") and dx * ca + dy * sa < 0:
                        continue
                    hit = abs(-dx * sa + dy * ca) < o["wd"] * SZ / 2 + o.get("hx", 4) + HIT_R * 0.5
                    continue
                if k == "zone":
                    if o["warn"] > 0 or o["act"] <= 0:
                        continue
                    if o["s"] == "circ":
                        hit = math.hypot(o["x"] - hx, o["y"] - hy) < o["r"] + HIT_R * 0.5
                    else:
                        hit = abs(o["x"] - hx) < o["w"] / 2 + 3 and abs(o["y"] - hy) < o["h"] / 2 + 4
                    continue
                if k == "ruler" and ((o["c"] == "b" and not moving) or (o["c"] == "o" and moving)):
                    continue
                if k == "dagger":
                    if o["st"] != "fly":
                        continue
                    hit = math.hypot(o["x"] - hx, o["y"] - hy) < o.get("hr", 16) + HIT_R * 0.5
                    continue
                if k in ("sword", "scythe"):
                    L, a = o["L"], o["a"]
                    if k == "sword":
                        x1, y1, x2, y2 = o["x"] - math.cos(a) * L, o["y"] - math.sin(a) * L, o["x"], o["y"]
                    else:
                        x1, y1 = o["x"] - math.cos(a) * L / 2, o["y"] - math.sin(a) * L / 2
                        x2, y2 = o["x"] + math.cos(a) * L / 2, o["y"] + math.sin(a) * L / 2
                    vx, vy = x2 - x1, y2 - y1
                    l2 = vx * vx + vy * vy or 1
                    tt = max(0.0, min(1.0, ((hx - x1) * vx + (hy - y1) * vy) / l2))
                    hit = math.hypot(x1 + vx * tt - hx, y1 + vy * tt - hy) < 8 + HIT_R * 0.5
                    continue
                if "r" in o and k != "phone":
                    hit = math.hypot(o["x"] - hx, o["y"] - hy) < o["r"] * SZ + HIT_R * 0.6
                else:
                    hit = (abs(o["x"] - hx) < o.get("w", 10) * SZ / 2 + HIT_R * 0.5 and
                           abs(o["y"] - hy) < o.get("h", 10) * SZ / 2 + HIT_R * 0.5)
            if hit:
                p.hurt(dmg, run)

    # ================================================================= draw
    def update_embers(self, dt):
        if self.enraged <= 0:
            return
        rate = (3 + 2 * self.phase) * self.enraged
        if random.random() < rate * dt:
            self.embers.append([random.uniform(0, W), H + 5, random.uniform(-15, 15), random.uniform(-70, -30),
                                random.uniform(2, 4)])
        for e in self.embers:
            e[0] += e[2] * dt
            e[1] += e[3] * dt
        self.embers = [e for e in self.embers if e[1] > -10][-220:]

    def hallway(self, world):
        """The calm 'before': the grand ballroom of The Ball Room, ALLES inlaid in the dance-floor rosette."""
        if self._hall is None:
            from .ballroomart import final_hall
            self._hall = final_hall(world.assets)
        return self._hall

    def arena_base(self, world=None):
        """The enraged arena: the grand ballroom, darkened and burning (made once)."""
        if self._arena is None:
            if world is not None:
                s = self.hallway(world).copy()
            else:
                s = pygame.Surface((W, H))
                s.fill((40, 20, 24))
            s.fill((62, 40, 50), special_flags=pygame.BLEND_MULT)  # dark and muted: his attacks must read on it
            vig = pygame.Surface((W, H), pygame.SRCALPHA)
            for i in range(18):  # dark vignette toward the walls
                pygame.draw.rect(vig, (0, 0, 0, 12), pygame.Rect(0, 0, W, H).inflate(-i * 34, -i * 20), 18)
            s.blit(vig, (0, 0))
            pygame.draw.rect(s, GOLD_DARK, ROOM, 3)
            self._arena = s
        return self._arena

    def draw_arena(self, world, surf, off):
        e = self.enraged
        if e < 1.0:
            surf.blit(self.hallway(world), off)
        if e <= 0:
            return
        layer = self.arena_base(world).copy()
        T = self.T
        beat = (1 - (T % 0.4) / 0.4) ** 3  # 150 bpm, the boss tune's tempo
        if self._glow is None:
            g = pygame.Surface((W, H), pygame.SRCALPHA)
            for i in range(26, 0, -1):
                pygame.draw.circle(g, (150, 24, 20, 8), (W // 2, H // 2), i * 26)
            self._glow = g
        self._glow.set_alpha(int(40 + 12 * self.phase + 35 * beat))
        layer.blit(self._glow, (0, 0))
        prev = layer.get_clip()
        layer.set_clip(ROOM)
        # the marble cracks open as he loses it: glowing red-gold fissures
        n_cracks = int(len(self.cracks) * min(1.0, (self.phase - 1) / 4 + 0.15))
        hot = (70 + int(30 * beat) + 8 * self.phase, 14, 18)  # dim: they must never look like an attack
        for pts in self.cracks[:n_cracks]:
            pygame.draw.lines(layer, (22, 6, 8), False, pts, 4)
            pygame.draw.lines(layer, hot, False, pts, 1)
        if self.phase >= 4:  # his face looming under the floor
            face = self.face(world.assets, 1.0, 420)
            ghost = face.copy()
            ghost.set_alpha(int(10 + 8 * beat))
            layer.blit(ghost, ghost.get_rect(center=(ROOM.centerx, ROOM.centery + 20)))
        layer.set_clip(prev)
        # chandeliers swinging overhead (they flicker red as the fight goes on)
        for k, cx in enumerate((ROOM.x + ROOM.w * 0.22, ROOM.centerx, ROOM.x + ROOM.w * 0.78)):
            sw = math.sin(T * (1.1 + 0.15 * self.phase) + k * 1.7) * (8 + 5 * self.phase)
            top = (int(cx), ROOM_OUTER.y - 4)
            hub = (int(cx + sw), ROOM.y + 26)
            pygame.draw.line(layer, (40, 30, 22), top, hub, 2)
            pygame.draw.ellipse(layer, (70, 52, 30), (hub[0] - 46, hub[1] - 6, 92, 14), 2)
            for c in range(6):
                pygame.draw.circle(layer, (120, 90, 60), (hub[0] - 40 + c * 16, hub[1] - 6), 2)
        for em in self.embers:  # a few dim embers (never bright: they would look like bullets)
            pygame.draw.circle(layer, (110, 40, 26), (int(em[0]), int(em[1])), max(1, int(em[4] * 0.6)))
        pulse = int(90 + 70 * beat) if self.mode in ("fight", "breather") else 110
        pygame.draw.rect(layer, (pulse, int(pulse * 0.25), 30), ROOM, 3)
        if e < 1.0:
            layer.set_alpha(int(255 * e))
        surf.blit(layer, off)

    def draw_under(self, surf, off):
        """Telegraphs, zones, beams, crush walls, safe zone (under the entities)."""
        b = self.fbox
        layer = pygame.Surface(b.size, pygame.SRCALPHA)
        ox, oy = b.x, b.y
        T = self.T
        for o in self.objs:
            k = o["k"]
            if k == "zone":
                col = COLS.get(o["c"], RED)
                if o["warn"] > 0:
                    kk = 1 - o["warn"] / o["w0"]
                    fill = (*col, int(min(200, 35 + 95 * kk + 25 * kk * math.sin(T * 20))))
                else:
                    fill = (*col, 235)
                if o["s"] == "circ":
                    pygame.draw.circle(layer, fill, (int(o["x"] - ox), int(o["y"] - oy)), int(o["r"]))
                    if o["warn"] > 0:
                        pygame.draw.circle(layer, (*col, 255), (int(o["x"] - ox), int(o["y"] - oy)), int(o["r"]), 2)
                else:
                    rr = pygame.Rect(0, 0, int(o["w"]), int(o["h"]))
                    rr.center = (int(o["x"] - ox), int(o["y"] - oy))
                    pygame.draw.rect(layer, fill, rr)
                    if o["warn"] > 0 and int(T * 10) % 2 == 0:
                        pygame.draw.rect(layer, (*col, 255), rr, 2)
            elif k == "ray":
                col = COLS.get(o["c"], RED)
                ca, sa = math.cos(o["a"]), math.sin(o["a"])
                L = 2000
                x, y = o["x"] - ox, o["y"] - oy
                p1 = (x, y) if o.get("one") else (x - ca * L, y - sa * L)
                p2 = (x + ca * L, y + sa * L)
                wd = max(2, int(o["wd"] * SZ))
                if o.get("shard"):  # FUTILE's black shards with glowing pink edges
                    if o["warn"] > 0:
                        kk = 1 - o["warn"] / o["w0"]
                        pygame.draw.line(layer, (255, 70, 150, int(50 + 120 * kk)), p1, p2, max(2, wd // 3))
                    else:
                        pygame.draw.line(layer, (255, 60, 170, 235), p1, p2, wd + 10)
                        pygame.draw.line(layer, (8, 0, 12, 255), p1, p2, wd)
                elif o["warn"] > 0 and o.get("held"):  # a stored slash waiting in the arena, slowly fading out
                    # older slashes all but disappear (4%), the newest stay bright
                    fade = max(0.05, max(0.0, 1.0 - o.get("ht", 0.0) / 5.5) ** 1.6)  # slower fade (was 3.4 s)
                    pygame.draw.line(layer, (*col, int((95 + 30 * math.sin(T * 6)) * fade)), p1, p2, wd)
                    pygame.draw.line(layer, (255, 230, 250, int(150 * fade)), p1, p2, 1)
                elif o["warn"] > 0:
                    kk = 1 - o["warn"] / o["w0"]
                    pygame.draw.line(layer, (*col, int(min(200, 35 + 95 * kk + 25 * kk * math.sin(T * 20)))), p1, p2, wd)
                else:
                    pygame.draw.line(layer, (*col, 255), p1, p2, wd)
                    pygame.draw.line(layer, (255, 255, 255, 255), p1, p2, max(1, wd // 3))
        c = self.spc.get("crush")
        if c:
            al = 230 if c["st"] != "warn" else int(80 + 80 * math.sin(T * 20))
            if c["st"] != "warn":
                pygame.draw.rect(layer, (110, 70, 60, al), (0, 0, int(c["wl"]), b.h))
                pygame.draw.rect(layer, (110, 70, 60, al), (b.w - int(c["wr"]), 0, int(c["wr"]), b.h))
            else:
                gx, g = int(c["gap"] - ox), int(c["g"] / 2)
                pygame.draw.rect(layer, (255, 40, 40, int(60 + 50 * math.sin(T * 20))), (0, 0, gx - g, b.h))
                pygame.draw.rect(layer, (255, 40, 40, int(60 + 50 * math.sin(T * 20))), (gx + g, 0, b.w - gx - g, b.h))
                pygame.draw.rect(layer, (80, 255, 120, 110), (gx - g, 0, 2 * g, b.h))
        self.draw_specials(layer, ox, oy, T)
        z = self.spc.get("safe")
        if z:
            al = 200 if z["warn"] <= 0 else int(60 + 60 * math.sin(T * 20))
            outside = pygame.Surface(b.size, pygame.SRCALPHA)
            outside.fill((255, 40, 40, al))
            sr = pygame.Rect(0, 0, int(z["s"]), int(z["s"]))
            sr.center = (int(z["x"] - ox), int(z["y"] - oy))
            outside.fill((0, 0, 0, 0), sr)
            layer.blit(outside, (0, 0))
            pygame.draw.rect(layer, (120, 255, 140, 255), sr, 3)
        surf.blit(layer, (b.x + off[0], b.y + off[1]))
        for o in self.objs:
            if o["k"] in ("zone", "ray"):
                self.draw_fixture(surf, o, off)

    def draw_specials(self, layer, ox, oy, T):
        r = self.spc.get("roulette")
        if r:
            cx, cy = r["x"] - ox, r["y"] - oy
            n = r["n"]
            for i in range(n):
                a0 = r["a"] + i * math.tau / n
                pts = [(cx, cy)] + [(cx + math.cos(a0 + f * math.tau / n) * 1500, cy + math.sin(a0 + f * math.tau / n) * 1500)
                                    for f in (0, 0.25, 0.5, 0.75, 1.0)]
                win = i == r["win"]
                if r["st"] == "spin":
                    col = (170, 20, 30, 55) if i % 2 else (10, 8, 12, 80)
                elif r["st"] == "settle":
                    col = (60, 230, 120, 110) if win else (255, 50, 50, int(60 + 50 * math.sin(T * 24)))
                else:
                    col = (60, 230, 120, 70) if win else (255, 40, 40, 205)
                pygame.draw.polygon(layer, col, pts)
            for i in range(n):  # pocket dividers
                a0 = r["a"] + i * math.tau / n
                pygame.draw.line(layer, (*GOLD, 150), (cx, cy), (cx + math.cos(a0) * 1500, cy + math.sin(a0) * 1500), 2)
            pygame.draw.circle(layer, (40, 10, 8, 230), (int(cx), int(cy)), 78)
            pygame.draw.circle(layer, (*GOLD, 255), (int(cx), int(cy)), 78, 5)
            pygame.draw.circle(layer, (*GOLD_DARK, 255), (int(cx), int(cy)), 50, 3)
            bx, by = cx + math.cos(r["ball"]) * 64, cy + math.sin(r["ball"]) * 64
            pygame.draw.circle(layer, (255, 255, 255, 255), (int(bx), int(by)), 7)
        c = self.spc.get("checker")
        if c:
            s = c["s"]
            cx, cy = c["x"] - ox, c["y"] - oy
            if c["st"] == "warn":
                k = 1 - c["t"] / max(0.01, 0.95 * self.wscale)
                fill = (255, 60, 60, int(50 + 90 * k + 30 * math.sin(T * 22)))
            else:
                fill = (255, 40, 40, 225)
            span = int(math.hypot(self.fbox.w, self.fbox.h) / s) + 2
            for i in range(-span, span):
                for j in range(-span, span):
                    if (i + j) % 2 != c["par"]:
                        continue
                    quad = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                    pts = [(cx + (u + v) * s / 2, cy + (u - v) * s / 2) for u, v in quad]
                    if all(not (-60 < px < self.fbox.w + 60 and -60 < py < self.fbox.h + 60) for px, py in pts):
                        continue
                    pygame.draw.polygon(layer, fill, pts)
                    if c["st"] == "act":
                        pygame.draw.polygon(layer, (255, 230, 200, 255), pts, 2)
        wz = self.spc.get("waltz")
        if wz and wz["st"] == "warn":
            bx, by = self.boss_pos
            x0, y0, x1, y1 = bx - ox, by - oy, wz["x"] - ox, wz["y"] - oy
            d = math.hypot(x1 - x0, y1 - y0) or 1
            for f in range(0, int(d), 26):  # a dashed gold path
                a, bb = f / d, min(1.0, (f + 14) / d)
                pygame.draw.line(layer, (*GOLD, 230), (x0 + (x1 - x0) * a, y0 + (y1 - y0) * a),
                                 (x0 + (x1 - x0) * bb, y0 + (y1 - y0) * bb), 5)
            pygame.draw.circle(layer, (*GOLD, 255), (int(x1), int(y1)), 34 + int(4 * math.sin(T * 20)), 3)

    FLAT_DMG = True   # his attacks hit for exactly hit_dmg (x the difficulty), not scaled by floor depth
    POP_HALOS = True  # Ali: a soft bright halo under every projectile so it reads on the floor (not The Celestial)

    def halo(self, r):
        key = ("halo", r)
        h = self._face_cache.get(key)
        if h is None:
            h = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            for i in range(r, 0, -2):
                a = int(70 * (1 - i / r) ** 0.7)
                pygame.draw.circle(h, (255, 245, 230, a), (r, r), i)
            self._face_cache[key] = h
        return h

    def draw_over(self, surf, off, assets):
        """Projectiles and markers (over the entities)."""
        if self.POP_HALOS:
            for o in self.objs:
                k = o["k"]
                if k in ("zone", "ray", "ruler", "block", "tsword", "mark", "dagger"):
                    continue
                if "r" in o:
                    r = int(o["r"] * SZ + 12)
                else:
                    r = int(max(o.get("w", 12), o.get("h", 12)) * SZ / 2 + 10)
                if r > 60:
                    continue
                r = (r // 4) * 4 + 4
                surf.blit(self.halo(r), (o["x"] + off[0] - r, o["y"] + off[1] - r))
        for o in self.objs:
            if o["k"] not in ("zone", "ray"):
                self.draw_obj(surf, assets, o, off)

    def draw_overlay(self, world, surf):
        a = world.assets
        if self.say_t > 0 and self.say:
            self.draw_bubble(surf, a, self.say)
        if self.label_t > 0 and self.label:
            f = a.font(80, True)
            for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
                draw_text(surf, f, self.label, (W // 2 + dx, H // 2 - 40 + dy), (0, 0, 0), "center", shadow=False)
            draw_text(surf, f, self.label, (W // 2, H // 2 - 40), (255, 60, 60), "center", shadow=False)
        if self.mode == "intro":
            draw_text(surf, a.font(22), "[E] skip", (ROOM.right - 10, ROOM.bottom - 10), (200, 190, 180), "bottomright")
        if self.flash > 0:
            fl = pygame.Surface((W, H))
            fl.fill((255, 255, 255))
            fl.set_alpha(int(255 * min(1.0, self.flash)))
            surf.blit(fl, (0, 0))

    def draw_bubble(self, surf, a, text):
        f = a.font(28, True)
        lines = wrap_text(f, text, 360)
        w = max(f.size(ln)[0] for ln in lines) + 30
        h = len(lines) * 30 + 20
        bx, by = self.boss_pos
        r = pygame.Rect(int(bx + 90), int(by - 110), w, h)
        if r.right > ROOM.right:
            r.right = int(bx - 90)
        r.clamp_ip(pygame.Rect(0, 0, W, H))
        pygame.draw.rect(surf, WHITE, r, border_radius=12)
        tip = (r.x - 18, r.y + 46) if r.x > bx else (r.right + 18, r.y + 46)
        base_x = r.x + 2 if r.x > bx else r.right - 2
        pygame.draw.polygon(surf, WHITE, [(base_x, r.y + 24), tip, (base_x, r.y + 40)])
        for i, ln in enumerate(lines):
            draw_text(surf, f, ln, (r.x + 15, r.y + 10 + i * 30), (10, 10, 10), shadow=False)

    def face(self, assets, rage, height=185):
        key = (int(rage * 8), height)
        if key not in self._face_cache:
            img = assets.get("Final/Ali Enraged", height).copy()
            k = key[0] / 8
            img.fill((255, int(255 - 115 * k), int(255 - 125 * k)), special_flags=pygame.BLEND_MULT)
            self._face_cache[key] = img
        return self._face_cache[key]

    def draw_boss(self, surf, boss, off, assets):
        rage = (self.phase - 1) / 4 * self.enraged
        img = self.face(assets, rage)
        jit = (self.phase - 1) * 1.2 * self.enraged
        x = boss.pos.x + off[0] + random.uniform(-jit, jit)
        y = boss.pos.y + off[1] + math.sin(self.T * 2.2) * 3
        rect = img.get_rect(center=(x, y))
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 80, rect.bottom - 10, 160, 24))
        if self.enraged > 0:  # a golden roulette halo behind him, and coins orbiting him (more every phase)
            beat = (1 - (self.T % 0.4) / 0.4) ** 3
            rr = int(112 + 6 * beat)
            halo = pygame.Surface((rr * 2 + 8, rr * 2 + 8), pygame.SRCALPHA)
            c = rr + 4
            pygame.draw.circle(halo, (200, 30, 30, int(40 + 50 * beat)), (c, c), rr)
            pygame.draw.circle(halo, (*GOLD, 220), (c, c), rr, 4)
            for i in range(16):
                a = self.T * 0.8 + i * math.tau / 16
                pygame.draw.line(halo, (*GOLD, 200), (c + math.cos(a) * (rr - 14), c + math.sin(a) * (rr - 14)),
                                 (c + math.cos(a) * rr, c + math.sin(a) * rr), 3)
            halo.set_alpha(int(255 * self.enraged))
            surf.blit(halo, halo.get_rect(center=(x, y)))
            for i in range(2 + self.phase):
                a = -self.T * 1.6 + i * math.tau / (2 + self.phase)
                cx, cy = x + math.cos(a) * 138, y + math.sin(a) * 62
                wdt = 16 * abs(math.sin(self.T * 6 + i))
                pygame.draw.ellipse(surf, GOLD, (cx - wdt / 2 - 2, cy - 9, wdt + 4, 18))
                pygame.draw.ellipse(surf, GOLD_DARK, (cx - wdt / 2 - 2, cy - 9, wdt + 4, 18), 2)
        if self.enraged > 0.5 and self.phase >= 3:
            glow = self.face(assets, 1.0).copy()
            glow.fill((255, 40, 40, 70), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(glow, rect.move(random.randint(-6, 6), random.randint(-4, 4)))
        hit = getattr(boss, "flash", 0) > 0
        if self.glitch > 0 or random.random() < 0.035 * self.phase * self.enraged:
            red = img.copy()
            red.fill((255, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            blue = img.copy()
            blue.fill((0, 120, 255, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(img, rect)
            red.set_alpha(110)
            blue.set_alpha(110)
            surf.blit(red, rect.move(-5, 0))
            surf.blit(blue, rect.move(5, 0))
        else:
            surf.blit(img, rect)
        if hit:  # subtle hit tint (he is shot constantly, a full white flash would hide him)
            key = ("hit", img.get_height())
            if key not in self._face_cache:
                w = assets.get("Final/Ali Enraged", img.get_height(), variant="flash").copy()
                w.set_alpha(55)
                self._face_cache[key] = w
            surf.blit(self._face_cache[key], rect)
        if self.enraged > 0:
            er = 3 + self.phase
            for fx, fy in ((0.267, 0.383), (0.587, 0.376)):
                ex, ey = int(rect.x + rect.w * fx), int(rect.y + rect.h * fy)
                pygame.draw.circle(surf, (120, 0, 0), (ex, ey), er + 4)
                pygame.draw.circle(surf, (255, 40, 40), (ex, ey), er)
                pygame.draw.circle(surf, (255, 220, 220), (ex, ey), max(1, er // 3))

    def draw_fixture(self, surf, o, off):
        x, y = int(o["x"] + off[0]), int(o["y"] + off[1])
        if o["k"] == "ray" and o.get("eye"):
            pygame.draw.ellipse(surf, WHITE, (x - 18, y - 11, 36, 22))
            pygame.draw.circle(surf, RED, (x + int(math.cos(o["a"]) * 6), y + int(math.sin(o["a"]) * 5)), 6)
        elif o["k"] == "ray" and (o.get("proj") or o.get("blaster")):
            col = (120, 120, 140) if o.get("proj") else (230, 230, 240)
            pts = [(x + math.cos(o["a"] + d) * r, y + math.sin(o["a"] + d) * r) for d, r in
                   ((0, 22), (2.4, 18), (-2.4, 18))]
            pygame.draw.polygon(surf, col, pts)
        elif o["k"] == "zone" and o.get("pipe"):
            r = pygame.Rect(0, 0, int(o["w"]), int(o["h"]))
            r.center = (x, y)
            if o["warn"] > 0:
                k = 1 - o["warn"] / o["w0"]
                if k > 0.55:  # the pipe rises out of the floor just before it sounds
                    pr = r.inflate(-r.w * 0.55, 0)
                    pygame.draw.rect(surf, GOLD_DARK, pr, 2)
            else:
                body = r.inflate(-14, 0)
                pygame.draw.rect(surf, GOLD_DARK, body)
                pygame.draw.rect(surf, GOLD, body.inflate(-8, 0))
                pygame.draw.line(surf, (255, 245, 200), (body.x + 8, body.y), (body.x + 8, body.bottom), 3)
                my = body.bottom - 14 if o.get("end", 1) > 0 else body.y + 6
                pygame.draw.ellipse(surf, (30, 10, 10), (body.centerx - 12, my, 24, 8))  # the mouth
        elif o["k"] == "zone" and o.get("bolt") and o["warn"] <= 0:
            pts = [(x + (14 if i % 2 else -14), o["y"] + off[1] - o["h"] / 2 + o["h"] * i / 10) for i in range(11)]
            pygame.draw.lines(surf, (255, 240, 120), False, pts, 5)

    def draw_obj(self, surf, a, o, off):
        k = o["k"]
        x, y = int(o["x"] + off[0]), int(o["y"] + off[1])
        T = self.T
        if k == "mark":
            if o.get("hidden"):
                return
            m = o["m"]
            kk = 1 - max(0.0, o["trig"]) / o["t0"]
            if m == "corners":
                b = self.fbox
                for cx, cy in ((b.x, b.y), (b.right, b.y), (b.x, b.bottom), (b.right, b.bottom)):
                    pygame.draw.circle(surf, RED, (cx + off[0], cy + off[1]), 16 + int(4 * math.sin(T * 20)), 3)
            elif m in ("ring", "burst", "aimed", "spiral_on"):
                rad = int(60 * (1 - kk) + 8) if m == "ring" else 44
                pygame.draw.circle(surf, RED, (x, y), max(4, rad + int(3 * math.sin(T * 20))), 3)
            elif m == "dashrow":
                b = self.fbox
                if int(T * 10) % 2 == 0:
                    h = o["h"] * SZ
                    pygame.draw.rect(surf, RED, (b.x + off[0], y - h / 2, b.w, h), 3)
            elif m == "bomb":
                pygame.draw.circle(surf, (30, 30, 30), (x, y), 14)
                pygame.draw.circle(surf, ORANGE if int(T * 12) % 2 else RED, (x, y), 14, 3)
            elif m == "head":
                pygame.draw.circle(surf, (200, 180, 160), (x, y), 16)
                pygame.draw.circle(surf, RED, (x + int(math.cos(o["a"]) * 8), y + int(math.sin(o["a"]) * 8)), 5)
            elif m == "chaos":
                pygame.draw.circle(surf, (40, 40, 40), (x, y), 14)
                pygame.draw.circle(surf, PINK, (x, y), 14, 3)
            elif m == "crack":
                for _ in range(6):
                    pygame.draw.line(surf, (255, 80, 80), (x, y), (x + random.randint(-26, 26), y + random.randint(-26, 26)), 3)
            elif m == "scythe":
                pygame.draw.circle(surf, RED, (x, y), 40 + int(4 * math.sin(T * 20)), 3)
            elif m == "coin":  # a tossed coin, spinning, and where it will land
                lx, ly = int(o["mx"] + (x - o["x"])), int(o["my"] + (y - o["y"]))
                pygame.draw.circle(surf, RED, (lx, ly), int(14 + 26 * (1 - kk)), 2)
                pygame.draw.ellipse(surf, GOLD, (x - 11 * abs(math.sin(T * 9)) - 2, y - 11, 22 * abs(math.sin(T * 9)) + 4, 22))
                pygame.draw.ellipse(surf, GOLD_DARK, (x - 11 * abs(math.sin(T * 9)) - 2, y - 11, 22 * abs(math.sin(T * 9)) + 4, 22), 2)
            return
        w, h = int(o.get("w", 12) * SZ), int(o.get("h", 12) * SZ)
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (x, y)
        if k == "tie":
            pygame.draw.polygon(surf, (255, 235, 235), [(x - 8, y - h / 2 - 2), (x + 8, y - h / 2 - 2),
                                                         (x + 12, y + h / 2 - 7), (x, y + h / 2 + 2),
                                                         (x - 12, y + h / 2 - 7)])
            pygame.draw.polygon(surf, (200, 20, 40), [(x - 6, y - h / 2), (x + 6, y - h / 2), (x + 10, y + h / 2 - 8),
                                                      (x, y + h / 2), (x - 10, y + h / 2 - 8)])
            pygame.draw.rect(surf, (140, 10, 25), (x - 7, y - h / 2, 14, 8))
        elif k == "cheese":
            pygame.draw.rect(surf, (250, 200, 60), rect, border_radius=8)
            pygame.draw.rect(surf, (200, 140, 30), rect, 2, border_radius=8)
        elif k == "door":
            pygame.draw.rect(surf, (120, 80, 50), rect)
            pygame.draw.rect(surf, (70, 40, 20), rect, 3)
            pygame.draw.circle(surf, (230, 200, 90), (rect.right - 10, rect.centery), 4)
        elif k == "sym":
            draw_text(surf, a.font(40, True), o["ch"], (x, y), WHITE, "center")
        elif k == "suit":
            self.draw_suit(surf, x, y, o.get("su", 0))
        elif k == "paper":
            pygame.draw.rect(surf, (245, 245, 235), rect)
            for i in range(3):
                pygame.draw.line(surf, (120, 140, 200), (rect.x + 3, rect.y + 8 + i * 7), (rect.right - 3, rect.y + 8 + i * 7))
            draw_text(surf, a.font(20, True), "F", (rect.right - 5, rect.y + 2), RED, "topright", shadow=False)
        elif k == "hat":
            pygame.draw.rect(surf, (230, 230, 235), (x - 15, y - h / 2 - 2, 30, h - 4))
            pygame.draw.rect(surf, (230, 230, 235), (x - w / 2 - 2, y + h / 2 - 11, w + 4, 12))
            pygame.draw.rect(surf, (25, 25, 30), (x - 13, y - h / 2, 26, h - 8))
            pygame.draw.rect(surf, (25, 25, 30), (x - w / 2, y + h / 2 - 9, w, 8))
            pygame.draw.rect(surf, (180, 30, 40), (x - 13, y + h / 2 - 16, 26, 5))
        elif k == "block":
            pygame.draw.rect(surf, (230, 40, 50), rect)
        elif k == "btn":
            r = int(o.get("r", 6) * SZ)
            pygame.draw.circle(surf, (40, 0, 10), (x, y), r + 2)
            pygame.draw.circle(surf, (230, 230, 235), (x, y), r)
            for dx, dy in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
                pygame.draw.circle(surf, (60, 60, 70), (x + dx, y + dy), 1)
        elif k == "phone":
            pygame.draw.rect(surf, (20, 20, 30), rect, border_radius=5)
            pygame.draw.rect(surf, (90, 190, 255), rect.inflate(-8, -10), border_radius=3)
        elif k == "ruler":
            col = COLS.get(o["c"], WHITE)
            pygame.draw.rect(surf, col, rect)
            if rect.h > rect.w:
                for yy in range(rect.y, rect.bottom, 10):
                    pygame.draw.line(surf, (0, 0, 0), (rect.x, yy), (rect.x + rect.w // 2, yy))
            else:
                for xx in range(rect.x, rect.right, 10):
                    pygame.draw.line(surf, (0, 0, 0), (xx, rect.y), (xx, rect.y + rect.h // 2))
        elif k in ("sword", "scythe"):
            L, ang = o["L"], o["a"]
            if k == "sword":
                p1 = (x - math.cos(ang) * L, y - math.sin(ang) * L)
                pygame.draw.line(surf, (210, 215, 230), p1, (x, y), 7)
                pygame.draw.circle(surf, WHITE, (x, y), 4)
            else:
                p1 = (x - math.cos(ang) * L / 2, y - math.sin(ang) * L / 2)
                p2 = (x + math.cos(ang) * L / 2, y + math.sin(ang) * L / 2)
                pygame.draw.line(surf, (120, 80, 50), p1, p2, 5)
                pygame.draw.arc(surf, (220, 225, 240), (p2[0] - 24, p2[1] - 24, 48, 48), ang, ang + 2.4, 5)
        elif k == "tsword":
            pygame.draw.rect(surf, (210, 215, 230), rect)
            pygame.draw.rect(surf, (120, 120, 140), rect, 2)
        elif k == "spike":
            ang = o.get("a", 0)
            pts = [(x + math.cos(ang) * 14, y + math.sin(ang) * 14), (x + math.cos(ang + 2.5) * 7, y + math.sin(ang + 2.5) * 7),
                   (x + math.cos(ang - 2.5) * 7, y + math.sin(ang - 2.5) * 7)]
            pygame.draw.polygon(surf, RED, pts)
        elif k == "ball":
            r = int(o["r"])
            col = tuple(o.get("col", (255, 60, 60)))
            pygame.draw.circle(surf, tuple(c // 3 for c in col), (x, y), r)
            pygame.draw.circle(surf, col, (x, y), r, 3)
            pygame.draw.circle(surf, (255, 255, 255), (x, y), max(2, r // 4))
        elif k == "card":
            card = pygame.Surface((24, 34), pygame.SRCALPHA)
            pygame.draw.rect(card, (250, 246, 238), card.get_rect(), border_radius=4)
            pygame.draw.rect(card, (30, 20, 20), card.get_rect(), 2, border_radius=4)
            sc = SUIT_COLS[o.get("su", 0) % 4]
            pygame.draw.circle(card, sc, (12, 17), 6)
            rot = -math.degrees(o.get("a", 0)) - 90 if o["st"] != "out" else (self.T * 900 + id(o) % 360)
            img = pygame.transform.rotate(card, rot)
            surf.blit(img, img.get_rect(center=(x, y)))
            if o["st"] == "hold":
                ang = o["a"]
                pygame.draw.line(surf, (255, 80, 80), (x, y), (x + math.cos(ang) * 240, y + math.sin(ang) * 240), 1)
        elif k == "bill":
            due = o.get("fuse", 1) < 0.6 and int(self.T * 14) % 2 == 0
            r = pygame.Rect(0, 0, 30, 20)
            r.center = (x, y)
            pygame.draw.rect(surf, (255, 90, 90) if due else (230, 240, 220), r, border_radius=3)
            pygame.draw.rect(surf, (40, 90, 50), r, 2, border_radius=3)
            draw_text(surf, a.font(20, True), "$", r.center, (40, 90, 50), "center", shadow=False)
        elif k == "dagger":
            ang = o["a"]
            tip = (x + math.cos(ang) * 26, y + math.sin(ang) * 26)
            tail = (x - math.cos(ang) * 18, y - math.sin(ang) * 18)
            side = (math.cos(ang + 1.57) * 6, math.sin(ang + 1.57) * 6)
            col = (255, 255, 255) if o["st"] != "orbit" else (255, 140, 220)
            pygame.draw.polygon(surf, col, [tip, (tail[0] + side[0], tail[1] + side[1]),
                                            (tail[0] - side[0], tail[1] - side[1])])
            pygame.draw.polygon(surf, (255, 60, 180), [tip, (tail[0] + side[0], tail[1] + side[1]),
                                                       (tail[0] - side[0], tail[1] - side[1])], 2)
            if o["st"] == "aim":
                pygame.draw.line(surf, (255, 60, 180), (x, y), (x + math.cos(ang) * 600, y + math.sin(ang) * 600), 1)

    def draw_suit(self, surf, x, y, su):
        col = SUIT_COLS[su]
        s = 1.4
        pygame.draw.circle(surf, (20, 10, 14), (x, y), 17)  # a white poker chip behind the suit
        pygame.draw.circle(surf, (245, 242, 235), (x, y), 15)
        if su == 1:
            pygame.draw.polygon(surf, col, [(x, y - 9 * s), (x + 7 * s, y), (x, y + 9 * s), (x - 7 * s, y)])
        elif su == 3:
            pygame.draw.circle(surf, col, (x - 5, y - 3), 7)
            pygame.draw.circle(surf, col, (x + 5, y - 3), 7)
            pygame.draw.polygon(surf, col, [(x - 12, y), (x + 12, y), (x, y + 13)])
        elif su == 0:
            pygame.draw.circle(surf, col, (x - 5, y + 2), 7)
            pygame.draw.circle(surf, col, (x + 5, y + 2), 7)
            pygame.draw.polygon(surf, col, [(x - 12, y), (x + 12, y), (x, y - 14)])
            pygame.draw.line(surf, col, (x, y + 2), (x, y + 13), 4)
        else:
            for dx, dy in ((0, -7), (-7, 3), (7, 3)):
                pygame.draw.circle(surf, col, (x + dx, y + dy), 7)
            pygame.draw.line(surf, col, (x, y), (x, y + 13), 4)
        pygame.draw.circle(surf, WHITE, (x, y), 15, 1)
