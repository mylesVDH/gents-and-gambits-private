"""ALI SHALILEH - ENRAGED: the ultimate final boss.

A port of the Ali Shalileh fight from Five Nights at SWD4 (same structure, attack set, numbers, dialogue and
music), adapted for 1-8 players: STRIKE timing bar -> dodge his attack inside the box, 5 phases.
Everything that needs to be drawn lives in plain dicts/lists so the host can send it to clients as JSON.
"""
import math
import random
import pygame
from .settings import W, H
from .util import V, draw_text

# ------------------------------------------------------------------ data (from the original config / boss.py)
CFG = dict(hp=380, player_hp=35, dmg=5, inv=0.8, heal=8, overheal=10, strike_max=13, crit_mult=1.6,
           crit_width=0.07, strike_time=1.0, density=0.85, attack_time=[8.5, 9.0, 9.5, 10.0, 10.5],
           speed=[1.3, 1.4, 1.5, 1.6, 1.7])
INTRO = ["Six AM. You really think you get to go home?",
         "Five nights. FIVE NIGHTS you shut that door in my face.",
         "Every night I walked the whole west wing just to say hello.",
         "I smiled. I wore my best suit. And you turned on a LIGHT and CLOSED THE DOOR.",
         "No more doors. No more cameras. Just you and me.",
         "I'll never forget this."]
FLAVOR = ["Shalileh straightens his tie. Angrily.", "Shalileh is breathing very loudly through his nose.",
          "The hallway smells like expensive aftershave.", "Shalileh is still smiling. That's the scary part.",
          "Somewhere, Patric is grading tests.", "Your shift ended an hour ago."]
TAUNTS = [["Stand still!", "I ironed this suit for YOU!", "You call that a door?", "Hold still, I just want to talk!"],
          ["My tie costs more than your salary!", "Four twenty an hour? I'll pay double if you STAND STILL!",
           "Who taught you to dodge like that?!", "Petitjean never dodges. Be like Petitjean!"],
          ["I WILL NEVER FORGET THIS!", "EVERY NIGHT! THE SAME DOOR!", "I just wanted... to say... HELLO!",
           "I'm not even tired. This is sweat from EARLIER."]]
PHASE_LINES = {2: "Okay. OKAY. Now I'm actually angry.", 3: "You think this is FUNNY?!",
               4: "Fine. No more Mister Nice Teacher.", 5: "THIS IS MY SCHOOL! MY HALLWAY! MY NIGHT!"}
PHASE_LABELS = {2: "HE'S GETTING ANGRIER", 3: "HE'S LOSING IT", 4: "HE'S DONE BEING NICE", 5: "FINAL PHASE"}
DEFEAT = ["...Fine.", "FINE. Keep your little office.", "But mark my words, night guard.", "I'll never forget this.",
          "...see you Monday."]
WIN_LINES = ["Again? I can do this all night. Literally. I work nights now.", "Is that it? I'm not even tired.",
             "You should have just opened the door."]

PATTERNS = {
    1: [["ties"], ["cheese"], ["doors"], ["math"], ["papers", "ties"], ["hats"], ["dash"], ["corners"],
        ["ties", "cheese"], ["math", "doors"], ["hats", "dash"], ["corners", "math"], ["cheese", "hats"]],
    2: [["crush", "buttons"], ["phone"], ["sidebuttons"], ["rulers"], ["corridor"], ["beams"], ["spot"],
        ["rulers", "beams"], ["phone", "sidebuttons"], ["spot", "buttons"], ["crush", "beams"],
        ["sidebuttons", "buttons"]],
    3: [["ring"], ["eyes"], ["tiles"], ["bolts"], ["burst"], ["spiral"], ["x_bombs"], ["x_heads"],
        ["ring", "eyes"], ["burst", "spiral"], ["x_bombs", "eyes"], ["x_heads", "ring"], ["tiles", "bolts"],
        ["bolts", "burst"], ["x_heads", "tiles"]],
    4: [["slam"], ["projectors"], ["aimed"], ["x_chaos"], ["x_swords"], ["x_scythe", "aimed"], ["x_scythe"],
        ["crumble"], ["projectors", "aimed"], ["x_swords", "aimed"], ["x_scythe", "projectors"], ["x_chaos", "aimed"]],
    5: [["fall"], ["futile"], ["pizza"], ["x_slash"], ["x_blaster"], ["x_rotslash"], ["x_zone"], ["x_tunnel"],
        ["fall", "futile"], ["futile", "pizza"]],
}
INTERVALS = {"ties": 0.28, "doors": 1.1, "buttons": 0.48, "beams": 0.8, "cheese": 0.9, "math": 0.24, "crush": 3.6,
             "spot": 1.9, "papers": 0.48, "hats": 0.65, "dash": 0.95, "ring": 1.5, "eyes": 1.6, "tiles": 1.45,
             "phone": 3.2, "bolts": 0.6, "spiral": 0.16, "sidebuttons": 0.3, "burst": 1.3, "aimed": 0.85,
             "corners": 1.4, "rulers": 0.95, "slam": 2.35, "projectors": 0.92, "corridor": 0.17, "fall": 1.02,
             "futile": 1.35, "crumble": 1.5, "pizza": 99.0, "x_bombs": 1.0, "x_scythe": 3.2, "x_chaos": 1.0,
             "x_heads": 0.85, "x_swords": 0.26, "x_slash": 1.6, "x_blaster": 1.25, "x_zone": 99.0,
             "x_rotslash": 0.2, "x_tunnel": 0.1}
FIRST = {"crush": 0.4, "phone": 0.3, "tiles": 0.3, "slam": 0.2, "corridor": 0.4, "pizza": 0.1, "fall": 0.7,
         "futile": 0.7, "crumble": 0.7, "spiral": 0.1, "x_zone": 0.1, "x_scythe": 0.3}

TEXT_BOX = pygame.Rect(170, 318, 940, 196)
RED, PINK, ORANGE, WHITE = (230, 40, 50), (255, 90, 200), (255, 150, 40), (240, 240, 245)
COLS = {"r": RED, "p": PINK, "o": ORANGE, "w": WHITE, "b": (60, 170, 255), "y": (255, 230, 80)}
SUIT_COLS = [(30, 30, 40), (230, 40, 60), (30, 30, 40), (230, 40, 60)]


def _r(v, n=1):
    return round(v, n)


class FinalFight:
    def __init__(self, run, view=False):
        self.run = run
        self.view = view
        self.mode = "intro"
        self.t = 0.0
        self.T = 0.0
        self.phase = 1
        n = max(1, len(run.players))
        self.S = min(1.45, 1 + 0.08 * (n - 1))
        self.max_hp = int(CFG["hp"] * (1 + 0.55 * (n - 1)) * (1 + 0.3 * run.loop))
        self.hp = self.max_hp
        self.hp_trail = self.hp
        self.turn = 0
        self.pattern = []
        self.atk_len = 0.0
        self.atk_t = 0.0
        self.fbox = self._fight_box()
        self.box = [TEXT_BOX.x, TEXT_BOX.y, TEXT_BOX.w, TEXT_BOX.h]
        self.say = ""
        self.say_t = 0.0
        self.label = ""
        self.label_t = 0.0
        self.flavor = "Ali Shalileh blocks the exit. He is NOT letting you go home."
        self.intro_i = 0
        self.intro_c = 0.0
        self.objs = []
        self.spc = {}
        self.timers = {}
        self.hearts = {}
        self.strike = dict(t=0.0, crit=0.5, res={})
        self.popups = []
        self.flash = 0.0
        self.shake = 0.0
        self.glitch = 0.0
        self.end_lines = []
        self.end_i = 0
        self.end_c = 0.0
        self.hits0 = {}
        self.embers = []
        self._face_cache = {}
        self._glow = None
        if not view:
            hp_bonus = 0
            for p in run.players:
                bonus = max(0, int((p.max_hp - 100) / 10))
                self.hearts[str(p.pid)] = dict(x=self.fbox.centerx, y=self.fbox.centery, hp=CFG["player_hp"] + bonus,
                                               mx=CFG["player_hp"] + bonus, inv=0.0, down=0, rev=0.0, mv=0, gv=0.0,
                                               name=p.name, spr=p.sprite, col=list(p.color))
                self.hits0[p.pid] = 0
            self.place_hearts()
            run.sound.play("boss")

    @property
    def speed(self):
        return CFG["speed"][self.phase - 1]

    @property
    def wscale(self):
        return 1 / (0.7 + 0.3 * self.speed)

    def _fight_box(self):
        w, h = int(460 * self.S), int(220 * self.S)
        return pygame.Rect(W // 2 - w // 2, 304 if h < 300 else 290, w, h)

    def place_hearts(self):
        hs = list(self.hearts.values())
        for i, h in enumerate(hs):
            h["x"] = self.fbox.centerx + (i - (len(hs) - 1) / 2) * 26
            h["y"] = self.fbox.centery + 30
            h["gv"] = 0.0

    # ================================================================== net
    def to_net(self):
        objs = []
        for o in self.objs:
            d = {}
            for k, v in o.items():
                if k.startswith("_"):
                    continue
                d[k] = _r(v, 2) if isinstance(v, float) else v
            objs.append(d)
        spc = {k: v for k, v in self.spc.items() if k in ("crush", "grav", "safe", "spiral_x")}
        return dict(m=self.mode, t=_r(self.t, 2), T=_r(self.T, 2), ph=self.phase, hp=self.hp, mhp=self.max_hp,
                    box=[int(v) for v in self.box], fb=[self.fbox.x, self.fbox.y, self.fbox.w, self.fbox.h],
                    say=self.say, st=_r(self.say_t, 2), lb=self.label, lt=_r(self.label_t, 2), fl=self.flavor,
                    ii=self.intro_i, ic=_r(self.intro_c, 1), objs=objs, spc=spc, hearts=self.hearts,
                    sk=dict(t=_r(self.strike["t"], 3), crit=_r(self.strike["crit"], 3), res=self.strike["res"]),
                    pop=self.popups, fx=_r(self.flash, 2), gl=_r(self.glitch, 2), el=self.end_lines,
                    ei=self.end_i, ec=_r(self.end_c, 1), atl=_r(self.atk_len, 2), att=_r(self.atk_t, 2))

    def load(self, d):
        self.mode, self.t, self.T, self.phase = d["m"], d["t"], d["T"], d["ph"]
        self.hp, self.max_hp = d["hp"], d["mhp"]
        self.box = d["box"]
        self.fbox = pygame.Rect(*d["fb"])
        self.say, self.say_t, self.label, self.label_t, self.flavor = d["say"], d["st"], d["lb"], d["lt"], d["fl"]
        self.intro_i, self.intro_c = d["ii"], d["ic"]
        self.objs, self.spc = d["objs"], d["spc"]
        local = self.hearts.get(str(self.run.local_pid))
        self.hearts = d["hearts"]
        mine = self.hearts.get(str(self.run.local_pid))
        if local and mine and mine["down"] == 0 and self.mode == "attack":
            # keep our predicted position, ease toward the host
            mine["_px"], mine["_py"] = local.get("_px", mine["x"]), local.get("_py", mine["y"])
        self.strike = d["sk"]
        self.popups, self.flash, self.glitch = d["pop"], d["fx"], d["gl"]
        self.end_lines, self.end_i, self.end_c = d["el"], d["ei"], d["ec"]
        self.atk_len, self.atk_t = d["atl"], d["att"]
        self._snap_age = 0.0

    def local_cursor(self):
        return self.strike["t"] / CFG["strike_time"] + getattr(self, "_snap_age", 0.0)

    def client_update(self, dt, inp):
        self._snap_age = getattr(self, "_snap_age", 0.0) + dt
        self.T += dt
        for o in self.objs:
            if "vx" in o:
                o["x"] += o["vx"] * dt
                o["y"] += o["vy"] * dt
        me = self.hearts.get(str(self.run.local_pid))
        if me and self.mode == "attack" and not me["down"]:
            px, py = me.get("_px", me["x"]), me.get("_py", me["y"])
            mv = V(inp.get("move", (0, 0)))
            if not self.spc.get("grav") and mv.length_squared() > 0:
                mv = mv.normalize()
                sp = (95 if inp.get("focus") else 180) * self.S
                px += mv.x * sp * dt
                py += mv.y * sp * dt
            b = self.fbox
            px = max(b.x + 9, min(b.right - 9, px))
            py = max(b.y + 11, min(b.bottom - 11, py))
            px += (me["x"] - px) * min(1.0, dt * 5)
            py += (me["y"] - py) * min(1.0, dt * 5)
            me["_px"], me["_py"] = px, py
        self.flash = max(0.0, self.flash - dt)
        self.update_embers(dt)

    # ================================================================ update
    def alive_hearts(self):
        return [(int(pid), h) for pid, h in self.hearts.items() if not h["down"]]

    def tgt(self):
        al = self.alive_hearts()
        if not al:
            return None
        return random.choice(al)[1]

    def update(self, dt, inputs):
        run = self.run
        self.T += dt
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.glitch = max(0.0, self.glitch - dt)
        self.say_t = max(0.0, self.say_t - dt)
        self.label_t = max(0.0, self.label_t - dt)
        self.hp_trail += (self.hp - self.hp_trail) * min(1.0, dt * 3)
        for p in self.popups:
            p[3] -= dt
        self.popups = [p for p in self.popups if p[3] > 0]
        tb = TEXT_BOX if self.mode != "attack" else self.fbox
        k = min(1.0, dt * 12)
        self.box = [self.box[i] + ([tb.x, tb.y, tb.w, tb.h][i] - self.box[i]) * k for i in range(4)]
        pressed = {pid: inputs.get(pid, {}).get("pressed", ()) for pid in (p.pid for p in run.players)}
        any_press = any(("strike" in pr or "dash" in pr or "interact" in pr) for pr in pressed.values())
        getattr(self, "m_" + self.mode)(dt, inputs, pressed, any_press)
        self.update_embers(dt)

    # --- intro: "6:00 AM", then his lines typed out
    def m_intro(self, dt, inputs, pressed, any_press):
        if self.t < 1.4:
            return
        if self.intro_i >= len(INTRO) or (any_press and self.t > 2.0):
            self.mode, self.t = "menu", 0.0
            self.flash = 0.8
            self.run.sound.play("blank")
            return
        line = INTRO[self.intro_i]
        self.intro_c += dt * 40
        if self.intro_c >= len(line) + 48:  # ~1.2 s hold after typing
            self.intro_i += 1
            self.intro_c = 0.0
        elif int(self.intro_c) % 3 == 0 and self.intro_c < len(line):
            self.run.sound.play("hover", 0.04)

    # --- menu: flavor text, then the strike bar
    def m_menu(self, dt, inputs, pressed, any_press):
        if self.t > 1.3:
            self.mode, self.t = "strike", 0.0
            cw = CFG["crit_width"]
            self.strike = dict(t=0.0, crit=random.uniform(0.06 + cw / 2, 0.94 - cw / 2), res={})

    def m_strike(self, dt, inputs, pressed, any_press):
        st = self.strike
        st["t"] = self.t
        x_now = self.t / CFG["strike_time"]
        for pid, h in self.alive_hearts():
            key = str(pid)
            if key in st["res"]:
                continue
            pr = pressed.get(pid, ())
            if "strike" in pr or "dash" in pr or "interact" in pr:
                sx = inputs.get(pid, {}).get("sx")
                x = x_now if (sx is None or pid == self.run.local_pid) else sx
                st["res"][key] = self.strike_result(pid, x)
        done = all(str(pid) in st["res"] for pid, _ in self.alive_hearts())
        if x_now > 1.15 or done:
            for pid, h in self.alive_hearts():
                st["res"].setdefault(str(pid), dict(x=1.2, d=0, c=0))
            total = sum(r["d"] for r in st["res"].values())
            self.hp = max(0, self.hp - total)
            if total > 0:
                self.glitch = 0.4
                self.flash = 0.15
                self.run.sound.play("explode")
                self.run.fx.add_shake(6)
                crit = any(r["c"] for r in st["res"].values())
                self.popups.append(["CRIT! " + str(total) if crit else str(total), W // 2 + random.randint(-60, 60),
                                    150, 1.2, "c" if crit else "r"])
            else:
                self.popups.append(["MISS", W // 2, 150, 1.0, "w"])
            self.mode, self.t = "result", 0.0

    def strike_result(self, pid, x):
        p = self.run.player_by_id(pid)
        mult = min(2.5, 0.75 + 0.25 * (p.damage_mult() if p else 1.0))
        if x > 1.0:
            return dict(x=x, d=0, c=0)
        cr = self.strike["crit"]
        if abs(x - cr) <= CFG["crit_width"] / 2:
            self.run.sound.play("achievement", 0.05)
            return dict(x=x, d=int(round(CFG["strike_max"] * CFG["crit_mult"] * mult)), c=1)
        off = min(1.0, abs(x - 0.5) * 2)
        self.run.sound.play("hit", 0.03)
        return dict(x=x, d=int(max(1, round(CFG["strike_max"] * (1 - off) ** 0.8 * mult))), c=0)

    def m_result(self, dt, inputs, pressed, any_press):
        if self.t < 0.9:
            return
        if self.hp <= 0:
            self.mode, self.t = "beaten", 0.0
            self.run.sound.play("downed")
            pygame.mixer.music.fadeout(800) if pygame.mixer.get_init() else None
            return
        new_phase = max(1, min(5, 1 + int((1 - self.hp / self.max_hp) * 5)))
        if new_phase != self.phase:
            self.phase = new_phase
            self.label, self.label_t = PHASE_LABELS[new_phase], 1.8
            self.flash = 0.6
            self.run.fx.add_shake(16)
            self.run.fx.burst((W // 2, 140), (255, 60, 60), 40, 400)
            self.say, self.say_t = PHASE_LINES[new_phase], 2.4
            self.run.sound.play("boss")
            self.mode, self.t = "taunt", -1.0
        else:
            self.say, self.say_t = random.choice(TAUNTS[min(2, (self.phase - 1) // 2)]), 1.6
            self.mode, self.t = "taunt", 0.0

    def m_taunt(self, dt, inputs, pressed, any_press):
        if self.t > 1.2:
            self.start_attack()

    def start_attack(self):
        self.mode, self.t = "attack", 0.0
        self.turn += 1
        pats = PATTERNS[self.phase]
        self.pattern = pats[(self.turn - 1) % len(pats)] if self.turn <= len(pats) else random.choice(pats)
        self.atk_len = CFG["attack_time"][self.phase - 1]
        self.atk_t = 0.0
        self.objs = []
        self.spc = {}
        self.timers = {k: FIRST.get(k, 0.6) for k in self.pattern}
        self.heal_due = self.turn % 2 == 0
        self.place_hearts()

    def next_spawn(self, k):
        return INTERVALS[k] / (0.8 + 0.2 * self.speed) * (1.3 if len(self.pattern) > 1 else 1.0) * CFG["density"]

    def m_attack(self, dt, inputs, pressed, any_press):
        self.atk_t += dt
        left = self.atk_len - self.atk_t
        if left > 1.0:
            for k in self.pattern:
                self.timers[k] -= dt
                if self.timers[k] <= 0:
                    self.timers[k] += self.next_spawn(k)
                    getattr(self, "sp_" + k)()
        if self.heal_due and self.atk_t >= 2.5:
            self.heal_due = False
            b = self.fbox
            self.objs.append(dict(k="heal", x=random.uniform(b.x + 20, b.right - 20),
                                  y=random.uniform(b.y + 20, b.bottom - 20), life=7.0))
        self.move_hearts(dt, inputs)
        self.update_objs(dt)
        self.update_special(dt)
        self.check_hits(dt)
        self.revive_hearts(dt)
        if not self.alive_hearts():
            self.mode, self.t = "lost", 0.0
            self.say, self.say_t = random.choice(WIN_LINES), 4.0
            self.run.sound.play("downed")
            return
        if self.atk_t >= self.atk_len:
            self.objs = []
            self.spc = {}
            self.flavor = random.choice(FLAVOR)
            self.mode, self.t = "menu", 0.0

    def m_beaten(self, dt, inputs, pressed, any_press):
        self.glitch = 0.3
        self.run.fx.add_shake(3)
        if random.random() < 0.3:
            self.run.fx.burst((W // 2 + random.randint(-90, 90), 140 + random.randint(-80, 80)),
                              random.choice([(255, 255, 255), (255, 60, 60)]), 6, 260)
        if self.t > 2.6:
            self.mode, self.t = "ending", 0.0
            self.end_lines = DEFEAT
            self.flash = 1.0

    def m_ending(self, dt, inputs, pressed, any_press):
        if self.end_i >= len(self.end_lines) or (any_press and self.t > 1.5):
            self.run.final_done(True)
            return
        self.end_c += dt * 30
        if self.end_c >= len(self.end_lines[self.end_i]) + 40:
            self.end_i += 1
            self.end_c = 0.0

    def m_lost(self, dt, inputs, pressed, any_press):
        if self.t > 3.0:
            self.run.final_done(False)

    # ================================================================= hearts
    def move_hearts(self, dt, inputs):
        b = self.fbox
        grav = self.spc.get("grav")
        for pid, h in self.alive_hearts():
            inp = inputs.get(pid, {})
            mv = V(inp.get("move", (0, 0)))
            mx, my = (0 if abs(mv.x) < 0.3 else (1 if mv.x > 0 else -1)), (0 if abs(mv.y) < 0.3 else (1 if mv.y > 0 else -1))
            sp = (95 if inp.get("focus") else 180) * self.S
            h["mv"] = int(bool(mx or my))
            lo_x, hi_x, lo_y, hi_y = b.x + 9, b.right - 9, b.y + 11, b.bottom - 11
            if not grav:
                n = math.hypot(mx, my) or 1
                h["x"] = max(lo_x, min(hi_x, h["x"] + mx / n * sp * dt))
                h["y"] = max(lo_y, min(hi_y, h["y"] + my / n * sp * dt))
                continue
            gx, gy = {"down": (0, 1), "up": (0, -1), "left": (-1, 0), "right": (1, 0)}[grav]
            if gx == 0:
                h["x"] = max(lo_x, min(hi_x, h["x"] + mx * sp * dt))
                on_wall = (h["y"] >= hi_y - 0.5) if gy > 0 else (h["y"] <= lo_y + 0.5)
                if on_wall and my == -gy:
                    h["gv"] = -390 * self.S
                h["gv"] += 1150 * self.S * dt
                h["y"] = max(lo_y, min(hi_y, h["y"] + gy * h["gv"] * dt))
                if (gy > 0 and h["y"] >= hi_y) or (gy < 0 and h["y"] <= lo_y):
                    h["gv"] = 0.0
            else:
                h["y"] = max(lo_y, min(hi_y, h["y"] + my * sp * dt))
                on_wall = (h["x"] >= hi_x - 0.5) if gx > 0 else (h["x"] <= lo_x + 0.5)
                if on_wall and mx == -gx:
                    h["gv"] = -390 * self.S
                h["gv"] += 1150 * self.S * dt
                h["x"] = max(lo_x, min(hi_x, h["x"] + gx * h["gv"] * dt))
                if (gx > 0 and h["x"] >= hi_x) or (gx < 0 and h["x"] <= lo_x):
                    h["gv"] = 0.0
        for _, h in self.hearts.items():
            h["inv"] = max(0.0, h["inv"] - dt)

    def hurt(self, pid, h):
        if h["inv"] > 0 or h["down"]:
            return
        p = self.run.player_by_id(pid)
        if p is not None and p.god:
            return
        h["hp"] -= CFG["dmg"]
        h["inv"] = CFG["inv"]
        self.run.fx.add_shake(7)
        self.run.sound.play("hurt")
        self.run.flash_screen((255, 40, 40), 0.25, p)
        if p is not None:
            p.hits_taken += 1
        if h["hp"] <= 0:
            if p is not None and p.items.get("spare"):
                p.items["spare"] -= 1
                if not p.items["spare"]:
                    del p.items["spare"]
                    p.item_order.remove("spare")
                h["hp"], h["inv"] = h["mx"], 2.0
                self.run.toast("SPARE UNIFORM!", (255, 230, 120), p)
                return
            if p is not None and p.defiance > 0:
                p.defiance -= 1
                h["hp"], h["inv"] = h["mx"], 2.0
                self.run.toast("DEATH DEFIANCE!", (255, 230, 120), p)
                self.run.sound.play("revive")
                return
            h["hp"] = 0
            h["down"] = 1
            h["rev"] = 0.0
            self.run.fx.burst((h["x"], h["y"]), (220, 30, 40), 30, 300)
            self.run.sound.play("downed")

    def revive_hearts(self, dt):
        for pid, h in self.hearts.items():
            if not h["down"]:
                continue
            near = [q for _, q in self.alive_hearts() if math.hypot(q["x"] - h["x"], q["y"] - h["y"]) < 26]
            if near:
                h["rev"] += dt
                if h["rev"] >= 1.5:
                    h["down"], h["hp"], h["inv"], h["rev"] = 0, 15, 1.5, 0.0
                    self.run.sound.play("revive")
                    p = self.run.player_by_id(int(pid))
                    self.run.toast(f"{h['name']} is back up!", (120, 255, 140))
            else:
                h["rev"] = max(0.0, h["rev"] - dt * 0.5)

    # ================================================================ objects
    def update_objs(self, dt):
        b = self.fbox
        keep = []
        bounds = b.inflate(420, 420)
        for o in self.objs:
            k = o["k"]
            o["_age"] = o.get("_age", 0.0) + dt
            if "life" in o:
                o["life"] -= dt
                if o["life"] <= 0:
                    continue
            if k == "ray":
                if o["warn"] > 0:
                    o["warn"] -= dt
                    o["a"] += o.get("rot", 0.0) * dt * (o.get("wr", 1.0))
                    if o.get("trk") is not None and o["warn"] > o.get("lock", 0.4):
                        h = self.hearts.get(str(o["trk"]))
                        if h and not h["down"]:
                            want = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                            o["a"] = want
                    if o["warn"] <= 0:
                        self.run.sound.play("zap", 0.05)
                else:
                    o["act"] -= dt
                    o["a"] += o.get("rot", 0.0) * dt
                    if o["act"] <= 0:
                        continue
                keep.append(o)
                continue
            if k == "zone":
                if o.get("fol") is not None and o["warn"] > o.get("lock", 0.25):
                    h = self.hearts.get(str(o["fol"]))
                    if h:
                        d = V(h["x"] - o["x"], h["y"] - o["y"])
                        if d.length() > 1:
                            step = min(d.length(), o.get("fs", 100) * dt)
                            d.scale_to_length(step)
                            o["x"] += d.x
                            o["y"] += d.y
                if o.get("pull") and o["warn"] > 0:
                    for _, h in self.alive_hearts():
                        d = V(o["x"] - h["x"], o["y"] - h["y"])
                        if 1 < d.length() < 170:
                            d.scale_to_length(110 * self.S * dt)
                            h["x"] += d.x
                            h["y"] += d.y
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
                if o.get("mx") is not None:  # moving marker (thrown bomb / blaster flying in)
                    f = min(1.0, o["_age"] / o.get("mt", 0.7))
                    o["x"] = o["sx"] + (o["mx"] - o["sx"]) * f
                    o["y"] = o["sy"] + (o["my"] - o["sy"]) * f - math.sin(f * math.pi) * o.get("arc", 0)
                if o["trig"] <= 0:
                    if self.fire_mark(o):
                        keep.append(o)
                    continue
                keep.append(o)
                continue
            if k == "heal":
                keep.append(o)
                continue
            # ---- projectiles
            if k == "phone" or k == "ball":
                if o.get("home", 0) > 0:
                    o["home"] -= dt
                    h = self.hearts.get(str(o.get("trk")))
                    if h and not h["down"]:
                        want = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                        cur = math.atan2(o["vy"], o["vx"])
                        diff = (want - cur + math.pi) % math.tau - math.pi
                        cur += max(-o["turn"] * dt, min(o["turn"] * dt, diff))
                        sp = math.hypot(o["vx"], o["vy"])
                        o["vx"], o["vy"] = math.cos(cur) * sp, math.sin(cur) * sp
            if k == "paper":
                o["vx"] = math.cos(o["_age"] * 2.4 + o.get("sw", 0)) * 70 * self.S
            if "g" in o:
                o["vy"] += o["g"] * dt
            if k == "scythe":
                o["a"] += 7.8 * dt
            o["x"] += o["vx"] * dt
            o["y"] += o["vy"] * dt
            if o.get("b", 0) > 0 or k == "scythe":
                hw = o.get("w", 20) / 2
                hh = o.get("h", 20) / 2
                if o["x"] - hw < b.x and o["vx"] < 0 or o["x"] + hw > b.right and o["vx"] > 0:
                    o["vx"] *= -1
                    o["b"] = o.get("b", 99) - 1
                if o["y"] - hh < b.y and o["vy"] < 0 or o["y"] + hh > b.bottom and o["vy"] > 0:
                    o["vy"] *= -1
                    o["b"] = o.get("b", 99) - 1
            if not bounds.collidepoint(o["x"], o["y"]):
                continue
            keep.append(o)
        self.objs = keep

    def fire_mark(self, o):
        """A telegraph finished. Returns True to keep the marker (multi-shot)."""
        a = o["a"] if "a" in o else 0.0
        s = self.S
        sp = self.speed
        kind = o["m"]
        if kind == "ring":
            n = 10 + 2 * self.phase
            for i in range(n):
                ang = math.tau * i / n
                self.btn(o["x"], o["y"], ang, 150 * sp * s)
        elif kind == "corners":
            b = self.fbox
            for cx, cy in ((b.x, b.y), (b.right, b.y), (b.x, b.bottom), (b.right, b.bottom)):
                self.btn(cx, cy, math.atan2(b.centery - cy, b.centerx - cx), 130 * sp * s, r=7)
        elif kind == "burst":
            for i in range(9):
                self.btn(o["x"], o["y"], math.pi * i / 8, 120 * sp * s)
        elif kind == "dashrow":
            side = o["side"]
            b = self.fbox
            self.objs.append(dict(k="block", x=b.x - 40 if side > 0 else b.right + 40, y=o["y"], w=60, h=o["h"],
                                  vx=side * 900 * sp * s, vy=0.0))
            self.run.sound.play("dash", 0.05)
        elif kind == "bomb":
            for ang in (0.0, math.pi / 2):
                self.ray(o["x"], o["y"], ang, 26, 0.12, 0.32, "o")
            self.run.sound.play("explode", 0.05)
        elif kind == "head":
            h = self.hearts.get(str(o.get("trk"))) or self.tgt()
            if h:
                o["a"] = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
            self.btn(o["x"], o["y"], o["a"], 300 * min(1.3, sp) * 1.15 * s, r=7)
            o["n"] = o.get("n", 4) - 1
            o["trig"] = 0.13
            return o["n"] > 0
        elif kind == "aimed":
            h = self.tgt()
            if h:
                base = math.atan2(h["y"] - o["y"], h["x"] - o["x"])
                for d in (-0.25, 0.0, 0.25):
                    ang = base + d
                    self.objs.append(dict(k="sym", ch=random.choice("+-×÷="), x=o["x"], y=o["y"], r=8,
                                          vx=math.cos(ang) * 170 * sp * s, vy=math.sin(ang) * 170 * sp * s))
        elif kind == "chaos":
            n = 14 if self.phase >= 4 else 12
            for i in range(n):
                ang = math.tau * i / n
                v = 135 * min(1.3, sp) * 1.03 * s
                self.objs.append(dict(k="suit", su=i % 4, x=o["x"], y=o["y"], r=8, vx=math.cos(ang) * v,
                                      vy=math.sin(ang) * v))
            self.run.sound.play("explode", 0.05)
        elif kind == "orbs":
            for i in range(8):
                ang = math.tau * i / 8
                self.objs.append(dict(k="spike", x=o["x"], y=o["y"], r=6, a=ang, vx=math.cos(ang) * 150 * s,
                                      vy=math.sin(ang) * 150 * s))
        elif kind == "crack":
            h = self.hearts.get(str(o.get("trk"))) or self.tgt()
            ang = math.atan2(h["y"] - o["y"], h["x"] - o["x"]) if h else 0
            v = 175 * sp * s
            self.objs.append(dict(k="ball", x=o["x"], y=o["y"], r=22 * s, vx=math.cos(ang) * v, vy=math.sin(ang) * v,
                                  home=1.9, turn=2.1, trk=o.get("trk")))
        elif kind == "sword":
            self.objs.append(dict(k="sword", x=o["x"], y=o["y"], a=o["a"], L=70 * s, vx=math.cos(o["a"]) * 610 * s,
                                  vy=math.sin(o["a"]) * 610 * s))
            self.run.sound.play("dash", 0.05)
        elif kind == "scythe":
            ang = random.uniform(0, math.tau)
            v = 150 * sp * s
            self.objs.append(dict(k="scythe", x=o["x"], y=o["y"], a=0.0, L=80 * s, vx=math.cos(ang) * v,
                                  vy=math.sin(ang) * v, b=99, life=6.0, w=20, h=20))
        elif kind == "spiral_on":
            self.spc["spiral_x"] = [o["x"], o["y"]]
        return False

    # ---------------------------------------------------------- primitives
    def btn(self, x, y, ang, v, r=6):
        self.objs.append(dict(k="btn", x=x, y=y, r=r, vx=math.cos(ang) * v, vy=math.sin(ang) * v))

    def ray(self, x, y, a, wd, warn, act, col="r", rot=0.0, one=False, trk=None, lock=0.4, wr=1.0, hx=4):
        o = dict(k="ray", x=x, y=y, a=a, wd=wd, warn=warn, w0=max(0.01, warn), act=act, c=col, rot=rot, wr=wr,
                 hx=hx)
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
        b, s = self.fbox, self.S
        self.objs.append(dict(k="tie", x=random.uniform(b.x + 7, b.right - 7), y=b.y - 24, w=14, h=40, vx=0.0,
                              vy=random.uniform(130, 210) * self.speed * s))

    def sp_cheese(self):
        b, s = self.fbox, self.S
        a = random.uniform(0.5, 2.6)
        v = 150 * self.speed * s
        self.objs.append(dict(k="cheese", x=random.uniform(b.x + 20, b.right - 20), y=b.y + 10, w=24, h=14,
                              vx=math.cos(a) * v, vy=math.sin(a) * v, b=3))

    def sp_doors(self):
        b, s = self.fbox, self.S
        side = random.choice([-1, 1])
        gap = 64 * s
        gy = random.uniform(b.y + gap / 2 + 4, b.bottom - gap / 2 - 4)
        x = b.x - 20 if side > 0 else b.right + 20
        v = side * 150 * self.speed * s
        top_h = gy - gap / 2 - b.y
        bot_h = b.bottom - (gy + gap / 2)
        if top_h > 2:
            self.objs.append(dict(k="door", x=x, y=b.y + top_h / 2, w=34, h=top_h, vx=v, vy=0.0))
        if bot_h > 2:
            self.objs.append(dict(k="door", x=x, y=b.bottom - bot_h / 2, w=34, h=bot_h, vx=v, vy=0.0))

    def sp_math(self):
        b, s = self.fbox, self.S
        self.objs.append(dict(k="sym", ch=random.choice("+-×÷="), x=random.uniform(b.x + 8, b.right - 8), y=b.y - 12,
                              r=8, vx=random.choice([-1, 1]) * random.uniform(30, 70) * s,
                              vy=random.uniform(150, 210) * self.speed * s))

    def sp_papers(self):
        b, s = self.fbox, self.S
        self.objs.append(dict(k="paper", x=random.uniform(b.x + 10, b.right - 10), y=b.y - 14, w=18, h=22, vx=0.0,
                              vy=random.uniform(55, 90) * min(1.2, self.speed) * s, sw=random.uniform(0, 6)))

    def sp_hats(self):
        b, s = self.fbox, self.S
        self.objs.append(dict(k="hat", x=random.uniform(b.x + 15, b.right - 15), y=b.bottom + 20, w=30, h=26,
                              vx=random.choice([-1, 1]) * 70 * s,
                              vy=-random.uniform(330, 420) * min(1.25, self.speed) * s, g=430 * s))

    def sp_dash(self):
        b = self.fbox
        h = 36
        y = random.uniform(b.y + h / 2, b.bottom - h / 2)
        self.mark("dashrow", b.centerx, y, 0.75 * self.wscale, h=h, side=random.choice([-1, 1]))

    def sp_corners(self):
        b = self.fbox
        self.mark("corners", b.centerx, b.centery, 0.5)

    # ============================================================== PHASE 2
    def sp_crush(self):
        if "crush" in self.spc:
            return
        b = self.fbox
        self.spc["crush"] = dict(st="warn", t=1.0 * self.wscale, gap=random.uniform(b.x + 50, b.right - 50), wl=0.0,
                                 wr=0.0, t0=1.0 * self.wscale)

    def sp_buttons(self):
        x, y = self.edge_point("LRT")
        h = self.tgt()
        if h:
            self.btn(x, y, math.atan2(h["y"] - y, h["x"] - x), 190 * self.speed * self.S)

    def sp_phone(self):
        b, s = self.fbox, self.S
        cx, cy = random.choice([(b.x + 10, b.y + 10), (b.right - 10, b.y + 10), (b.x + 10, b.bottom - 10),
                                (b.right - 10, b.bottom - 10)])
        pid = self.heart_pid()
        v = 120 * self.speed * s
        h = self.hearts.get(str(pid))
        a = math.atan2(h["y"] - cy, h["x"] - cx) if h else 0
        self.objs.append(dict(k="phone", x=cx, y=cy, r=10, w=16, h=24, vx=math.cos(a) * v, vy=math.sin(a) * v,
                              home=99, turn=2.0, trk=pid, life=min(4.5, self.atk_len - self.atk_t - 0.5)))

    def sp_sidebuttons(self):
        b = self.fbox
        side = random.choice([-1, 1])
        y = random.uniform(b.y + 8, b.bottom - 8)
        x = b.x - 10 if side > 0 else b.right + 10
        self.objs.append(dict(k="btn", x=x, y=y, r=6, vx=side * random.uniform(150, 220) * self.speed * self.S,
                              vy=0.0))

    def sp_rulers(self):
        b, s = self.fbox, self.S
        col = "b" if random.random() < 0.6 else "o"
        if random.random() < 0.7:
            side = random.choice([-1, 1])
            self.objs.append(dict(k="ruler", c=col, x=b.x - 8 if side > 0 else b.right + 8, y=b.centery, w=10,
                                  h=b.h, vx=side * 165 * self.speed * s, vy=0.0))
        else:
            side = random.choice([-1, 1])
            self.objs.append(dict(k="ruler", c=col, x=b.centerx, y=b.y - 8 if side > 0 else b.bottom + 8, w=b.w,
                                  h=10, vx=0.0, vy=side * 165 * 0.8 * self.speed * s))

    def sp_corridor(self):
        b, s = self.fbox, self.S
        self.spc["cor"] = self.spc.get("cor", random.uniform(0, 6)) + 0.32
        half = 31 * s
        mid = b.centery + math.sin(self.spc["cor"]) * (b.h / 2 - half - 12)
        v = -150 * self.speed * s
        th, bh = mid - half - b.y, b.bottom - (mid + half)
        if th > 1:
            self.objs.append(dict(k="ruler", c="w", x=b.right + 10, y=b.y + th / 2, w=14, h=th, vx=v, vy=0.0))
        if bh > 1:
            self.objs.append(dict(k="ruler", c="w", x=b.right + 10, y=b.bottom - bh / 2, w=14, h=bh, vx=v, vy=0.0))

    def sp_beams(self):
        b = self.fbox
        warn = 0.75 / self.speed
        if random.random() < 0.5:
            self.zone("rect", b.centerx, random.uniform(b.y + 17, b.bottom - 17), warn, 0.35, w=b.w, h=34)
        else:
            self.zone("rect", random.uniform(b.x + 17, b.right - 17), b.centery, warn, 0.35, w=34, h=b.h)

    def sp_spot(self):
        b, s = self.fbox, self.S
        cx, cy = random.choice([(b.x + 40, b.y + 40), (b.right - 40, b.y + 40), (b.x + 40, b.bottom - 40),
                                (b.right - 40, b.bottom - 40)])
        self.zone("circ", cx, cy, 1.5 / (0.6 + 0.4 * self.speed), 0.3, col="y", r=34 * s, fol=self.heart_pid(),
                  fs=95 * self.speed * s, lock=0.25)

    # ============================================================== PHASE 3
    def sp_ring(self):
        for _ in range(20):
            x, y = self.rand_in_box(24)
            if all(math.hypot(h["x"] - x, h["y"] - y) > 50 for _, h in self.alive_hearts()):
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
        for _ in range(30):
            lit = set(random.sample(cells, random.choice([7, 8])))
            ok = all(any((i + di, j + dj) in cells and (i + di, j + dj) not in lit
                         for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))) for i, j in lit)
            if ok:
                break
        for i, j in lit:
            self.zone("rect", b.x + cw * (i + 0.5), b.y + ch * (j + 0.5), 0.85 * self.wscale, 0.4, w=cw - 4,
                      h=ch - 4, tile=1)

    def sp_bolts(self):
        b = self.fbox
        h = self.tgt()
        x = h["x"] if (h and random.random() < 0.4) else random.uniform(b.x + 8, b.right - 8)
        self.zone("rect", x, b.centery, 0.65 * self.wscale, 0.28, col="y", w=16, h=b.h, bolt=1)

    def sp_burst(self):
        b = self.fbox
        self.mark("burst", random.uniform(b.x + 30, b.right - 30), b.y + 2, 0.35)

    def sp_spiral(self):
        b, s = self.fbox, self.S
        if "spiral" not in self.spc:
            self.spc["spiral"] = 0.0
            self.mark("spiral_on", b.centerx, b.y + 22, 1.0, warm=1)
            self.spc["spiral_wait"] = 1.0
            return
        if self.spc.get("spiral_x") is None:
            return
        self.spc["spiral"] += 0.55
        a = self.spc["spiral"]
        v = 80 * min(1.3, self.speed) * s
        for k in (0, math.pi):
            aa = a + k
            self.objs.append(dict(k="sym", ch=random.choice("+-×÷="), x=b.centerx, y=b.y + 22, r=8,
                                  vx=math.cos(aa) * v, vy=abs(math.sin(aa)) * v + 25))

    def sp_x_bombs(self):
        x, y = self.rand_in_box(20)
        self.mark("bomb", x, y, 1.3 * self.wscale)

    def sp_x_heads(self):
        x, y = self.edge_point("LRT")
        pid = self.heart_pid()
        h = self.hearts.get(str(pid))
        a = math.atan2(h["y"] - y, h["x"] - x) if h else 0
        self.mark("head", x, y, 0.5 * self.wscale, a=a, trk=pid, n=4)

    # ============================================================== PHASE 4
    def sp_slam(self):
        first = "grav" not in self.spc
        g = "down" if first else random.choice(["down", "up", "left", "right"])
        self.spc["grav"] = g
        b, s = self.fbox, self.S
        for _, h in self.alive_hearts():
            h["gv"] = 760 * s
        n = random.choice([3, 4])
        v = 172 * self.speed * s
        self.run.fx.add_shake(5)
        for i in range(n):
            hh = random.uniform(18, 34) * s
            if g in ("down", "up"):
                y = b.bottom - hh / 2 if g == "down" else b.y + hh / 2
                self.objs.append(dict(k="ruler", c="w", x=b.right + 20 + i * 74 * s, y=y, w=12, h=hh, vx=-v, vy=0.0))
            else:
                x = b.right - hh / 2 if g == "right" else b.x + hh / 2
                self.objs.append(dict(k="ruler", c="w", x=x, y=b.bottom + 20 + i * 74 * s, w=hh, h=12, vx=0.0,
                                      vy=-v))

    def sp_projectors(self):
        b = self.fbox
        side = random.choice("LRTB")
        for k, sd in enumerate([side] + ([{"L": "R", "R": "L", "T": "B", "B": "T"}[side]]
                                         if random.random() < 0.4 else [])):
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
        tx, ty = self.rand_in_box(30)
        sx = random.uniform(b.x, b.right)
        o = self.mark("chaos", sx, b.y - 30, 1.3, sx=sx, sy=b.y - 30, mx=tx, my=ty, mt=0.7, arc=60)

    def sp_x_swords(self):
        b = self.fbox
        h = self.tgt()
        if h and random.random() < 0.5:
            px, py = h["x"], h["y"]
        else:
            px, py = self.rand_in_box(10)
        a = random.uniform(0, math.tau)
        diag = math.hypot(b.w, b.h) / 2 + 60
        sx, sy = px - math.cos(a) * diag, py - math.sin(a) * diag
        warn = 0.47 * self.wscale
        self.ray(px, py, a, 4, warn, 0.0, "w")
        self.mark("sword", sx, sy, warn, a=a)

    def sp_x_scythe(self):
        if any(o["k"] == "scythe" for o in self.objs) or any(o.get("m") == "scythe" for o in self.objs):
            return
        x, y = self.rand_in_box(40)
        self.mark("scythe", x, y, 0.9)

    def sp_crumble(self):
        st = self.spc.get("crumble", 0)
        self.spc["crumble"] = st + 1
        h = self.tgt()
        if not h:
            return
        s, w = self.S, self.wscale
        step = st % 3
        if step == 0:
            pts = [(h["x"], h["y"])]
            for _ in range(200):
                if len(pts) >= 9:
                    break
                x, y = self.rand_in_box(20)
                if all(math.hypot(x - px, y - py) >= 44 for px, py in pts):
                    pts.append((x, y))
            for x, y in pts:
                self.zone("circ", x, y, 1.0 * w, 0.25, col="p", r=26 * s)
        elif step == 1:
            a = random.uniform(0, math.tau)
            self.zone("circ", h["x"] + math.cos(a) * 55, h["y"] + math.sin(a) * 55, 1.25 * w, 0.25, col="p",
                      r=56 * s, pull=1)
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
                x, y = h["x"] + math.cos(a) * 50, h["y"] + math.sin(a) * 50
                self.zone("circ", x, y, 0.9 * w, 0.15, col="r", r=22 * self.S, orb=1)
                self.mark("orbs", x, y, 0.9 * w, hidden=1)
        else:
            rot = random.choice([-1, 1]) * 0.95
            base = random.uniform(0, math.pi)
            for i in range(4):
                self.ray(b.centerx, b.centery, base + i * math.pi / 4, 24, 1.2 * w, 0.32, "r", rot=rot, wr=1.0)

    def sp_futile(self):
        b = self.fbox
        x, y = self.edge_point("LRTB")
        x = min(max(x, b.x), b.right)
        y = min(max(y, b.y), b.bottom)
        self.mark("crack", x, y, 0.7 * self.wscale, trk=self.heart_pid())

    def sp_pizza(self):
        b = self.fbox
        n = 3 if self.phase >= 5 else 2
        rot = random.choice([-1, 1]) * (0.43 + 0.035 * self.phase) * min(1.15, self.speed)
        base = random.uniform(0, math.pi)
        for i in range(n):
            self.ray(b.centerx, b.centery, base + i * math.pi / n, 10, 1.2, self.atk_len, "p", rot=rot, wr=0.4, hx=0)

    def sp_x_slash(self):
        b = self.fbox
        a = random.uniform(0.35, 0.8) * random.choice([-1, 1])
        cx, cy = b.centerx + random.uniform(-40, 40), b.centery + random.uniform(-20, 20)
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
            rs["c"] = list(self.rand_in_box(40))
            rs["base"] = random.uniform(0, math.pi)
        self.ray(rs["c"][0], rs["c"][1], rs["base"] + rs["i"] * 0.3, 25, 0.5 * self.wscale, 0.22, "p")
        rs["i"] += 1
        if rs["i"] >= 18:
            rs.update(i=0, pause=0.8, c=None)

    def sp_x_zone(self):
        if "safe" in self.spc:
            return
        b = self.fbox
        size = (96 if self.phase >= 4 else 115) * self.S
        wps = [list(self.rand_in_box(size / 2 + 4)) for _ in range(12)]
        self.spc["safe"] = dict(x=b.centerx, y=b.centery, s=size, warn=1.6, wps=wps)

    def sp_x_tunnel(self):
        b, s = self.fbox, self.S
        self.spc["tun"] = self.spc.get("tun", random.uniform(0, 6)) + 0.11
        a = self.spc["tun"]
        gap = (58 if self.phase >= 4 else 64) * s
        mid = b.centery + (math.sin(a) * 0.65 + math.sin(2.3 * a + 1) * 0.35) * (b.h / 2 - gap / 2 - 8)
        v = -200 * min(1.3, self.speed) * s
        th, bh = mid - gap / 2 - b.y, b.bottom - (mid + gap / 2)
        if th > 1:
            self.objs.append(dict(k="tsword", x=b.right + 10, y=b.y + th / 2, w=12, h=th, vx=v, vy=0.0, up=1))
        if bh > 1:
            self.objs.append(dict(k="tsword", x=b.right + 10, y=b.bottom - bh / 2, w=12, h=bh, vx=v, vy=0.0, up=0))

    # ---------------------------------------------------------- specials
    def update_special(self, dt):
        b = self.fbox
        c = self.spc.get("crush")
        if c:
            v = 130 * self.speed * self.S
            if c["st"] == "warn":
                c["t"] -= dt
                if c["t"] <= 0:
                    c["st"] = "close"
            elif c["st"] == "close":
                lt, rt = c["gap"] - 22 * self.S - b.x, b.right - (c["gap"] + 22 * self.S)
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
            spd = 96 * self.S * (0.5 if z["warn"] > 0 else 1.0)
            if d.length() < spd * dt + 1:
                z["x"], z["y"] = tx, ty
                z["wps"].pop(0)
            else:
                d.scale_to_length(spd * dt)
                z["x"] += d.x
                z["y"] += d.y
            z["warn"] = max(0.0, z["warn"] - dt)

    # ---------------------------------------------------------------- hits
    def check_hits(self, dt):
        b = self.fbox
        c = self.spc.get("crush")
        z = self.spc.get("safe")
        for pid, h in self.alive_hearts():
            if h["inv"] > 0:
                for o in self.objs:
                    if o["k"] == "heal" and math.hypot(o["x"] - h["x"], o["y"] - h["y"]) < 16:
                        self.take_heal(h, o)
                continue
            hx, hy = h["x"], h["y"]
            hit = False
            if c and c["st"] != "warn" and (hx < b.x + c["wl"] or hx > b.right - c["wr"]):
                hit = True
            if z and z["warn"] <= 0 and (abs(hx - z["x"]) > z["s"] / 2 or abs(hy - z["y"]) > z["s"] / 2):
                hit = True
            for o in self.objs:
                if hit:
                    break
                k = o["k"]
                if k == "heal":
                    if math.hypot(o["x"] - hx, o["y"] - hy) < 16:
                        self.take_heal(h, o)
                    continue
                if k == "mark":
                    continue
                if k == "ray":
                    if o["warn"] > 0 or o["act"] <= 0 or o["wd"] <= 4:
                        continue
                    ca, sa = math.cos(o["a"]), math.sin(o["a"])
                    dx, dy = hx - o["x"], hy - o["y"]
                    along = dx * ca + dy * sa
                    if o.get("one") and along < 0:
                        continue
                    if abs(-dx * sa + dy * ca) < o["wd"] / 2 + o.get("hx", 4):
                        hit = True
                    continue
                if k == "zone":
                    if o["warn"] > 0 or o["act"] <= 0:
                        continue
                    if o["s"] == "circ":
                        hit = math.hypot(o["x"] - hx, o["y"] - hy) < o["r"] + 3
                    else:
                        hit = abs(o["x"] - hx) < o["w"] / 2 + 3 and abs(o["y"] - hy) < o["h"] / 2 + 4
                    continue
                if k == "ruler" and ((o["c"] == "b" and not h["mv"]) or (o["c"] == "o" and h["mv"])):
                    continue
                if k in ("sword", "scythe"):
                    L = o["L"]
                    a = o["a"]
                    if k == "sword":
                        x1, y1 = o["x"] - math.cos(a) * L, o["y"] - math.sin(a) * L
                        x2, y2 = o["x"], o["y"]
                    else:
                        x1, y1 = o["x"] - math.cos(a) * L / 2, o["y"] - math.sin(a) * L / 2
                        x2, y2 = o["x"] + math.cos(a) * L / 2, o["y"] + math.sin(a) * L / 2
                    vx, vy = x2 - x1, y2 - y1
                    l2 = vx * vx + vy * vy or 1
                    tt = max(0.0, min(1.0, ((hx - x1) * vx + (hy - y1) * vy) / l2))
                    hit = math.hypot(x1 + vx * tt - hx, y1 + vy * tt - hy) < 7
                    continue
                if "r" in o and k not in ("phone",):
                    hit = math.hypot(o["x"] - hx, o["y"] - hy) < o["r"] + 3
                else:
                    hit = abs(o["x"] - hx) < o.get("w", 10) / 2 + 3 and abs(o["y"] - hy) < o.get("h", 10) / 2 + 4
            if hit:
                self.hurt(pid, h)

    def take_heal(self, h, o):
        if o.get("_used"):
            return
        o["_used"] = 1
        o["life"] = 0.0
        h["hp"] = min(h["mx"] + CFG["overheal"], h["hp"] + CFG["heal"])
        self.run.sound.play("pickup")

    # ================================================================ draw
    def update_embers(self, dt):
        rate = 10 + 6 * self.phase
        if random.random() < rate * dt:
            self.embers.append([random.uniform(0, W), H + 5, random.uniform(-15, 15), random.uniform(-60, -30),
                                random.uniform(2, 4)])
        for e in self.embers:
            e[0] += e[2] * dt
            e[1] += e[3] * dt
        self.embers = [e for e in self.embers if e[1] > -10][-200:]

    def face(self, assets, rage):
        key = int(rage * 8)
        if key not in self._face_cache:
            img = assets.get("Final/Ali Enraged", 220).copy()
            k = key / 8
            img.fill((255, int(255 - 115 * k), int(255 - 125 * k)), special_flags=pygame.BLEND_MULT)
            self._face_cache[key] = img
        return self._face_cache[key]

    def draw(self, surf, world):
        a = world.assets
        T = self.T
        beat = (1 - (T % 0.4) / 0.4) ** 3
        surf.fill((8, 2, 4))
        if self._glow is None:
            g = pygame.Surface((W, H), pygame.SRCALPHA)
            for i in range(28, 0, -1):
                pygame.draw.circle(g, (120, 10, 15, 9), (W // 2, 180), i * 24)
            self._glow = g
        self._glow.set_alpha(int(150 + 100 * beat))
        surf.blit(self._glow, (0, 0))
        gc = (min(255, 26 + 12 * self.phase), 4, 6)
        off = (T * 20) % 48
        for x in range(0, W + 48, 48):
            pygame.draw.line(surf, gc, (x - off, 0), (x - off, H))
        for y in range(0, H + 48, 48):
            pygame.draw.line(surf, gc, (0, y + off), (W, y + off))
        for e in self.embers:
            pygame.draw.circle(surf, (255, 90 + int(e[4] * 20), 40), (int(e[0]), int(e[1])), int(e[4]))
        if self.mode == "intro" and self.t < 1.4:
            self.draw_static(surf)
            draw_text(surf, a.font(96, True), "6:00 AM", (W // 2, H // 2), (240, 240, 240), "center")
            return
        self.draw_face(surf, a, beat)
        self.draw_bar(surf, a)
        bx = pygame.Rect(*[int(v) for v in self.box])
        pulse = beat if self.mode == "attack" else 0
        pygame.draw.rect(surf, (0, 0, 0), bx)
        if self.mode == "attack":
            self.draw_attack(surf, a, bx)
        pygame.draw.rect(surf, (255, int(255 - 200 * pulse), int(255 - 200 * pulse)), bx, 4)
        if self.mode == "attack" and self.atk_len:
            frac = max(0.0, 1 - self.atk_t / self.atk_len)
            pygame.draw.rect(surf, (90, 90, 100), (bx.x, bx.bottom + 6, int(bx.w * frac), 4))
        if self.mode in ("intro",):
            self.draw_typed(surf, a, bx, INTRO, self.intro_i, self.intro_c)
        elif self.mode in ("menu", "taunt", "result"):
            for j, line in enumerate(self.wrap(a, "* " + self.flavor, bx.w - 60)):
                draw_text(surf, a.font(32), line, (bx.x + 30, bx.y + 28 + j * 34), WHITE)
        elif self.mode == "strike":
            self.draw_strike(surf, a, bx, world)
        elif self.mode in ("ending",):
            self.draw_typed(surf, a, bx, self.end_lines, self.end_i, self.end_c)
        elif self.mode == "lost":
            draw_text(surf, a.font(64, True), "GAME OVER", bx.center, (230, 40, 50), "center")
        if self.mode == "result" and self.strike.get("res"):
            self.draw_strike(surf, a, bx, world, frozen=True)
        self.draw_hearts_panel(surf, a, world)
        for txt, x, y, t, c in self.popups:
            col = {"c": (90, 230, 255), "r": (255, 70, 70), "w": (220, 220, 220)}.get(c, WHITE)
            draw_text(surf, a.font(56, True), txt, (x, y - (1.2 - t) * 40), col, "center")
        if self.say_t > 0 and self.say:
            self.draw_bubble(surf, a, self.say)
        if self.label_t > 0 and self.label:
            f = a.font(84, True)
            for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
                draw_text(surf, f, self.label, (W // 2 + dx, H // 2 - 40 + dy), (0, 0, 0), "center", shadow=False)
            draw_text(surf, f, self.label, (W // 2, H // 2 - 40), (255, 60, 60), "center", shadow=False)
        if self.flash > 0:
            fl = pygame.Surface((W, H))
            fl.fill((255, 255, 255))
            fl.set_alpha(int(255 * min(1.0, self.flash)))
            surf.blit(fl, (0, 0))

    def wrap(self, a, text, width):
        from .util import wrap_text
        return wrap_text(a.font(32), text, width)

    def draw_typed(self, surf, a, bx, lines, i, c):
        if i >= len(lines):
            return
        line = lines[i][:int(c)]
        for j, ln in enumerate(self.wrap(a, line, bx.w - 60)):
            draw_text(surf, a.font(34, True), ln, (bx.x + 30, bx.y + 30 + j * 36), WHITE)
        draw_text(surf, a.font(20), "SPACE / click to skip", (bx.right - 12, bx.bottom - 10), (130, 120, 130),
                  "bottomright")

    def draw_static(self, surf):
        for _ in range(500):
            x, y = random.randrange(W), random.randrange(H)
            c = random.randint(30, 140)
            surf.fill((c, c, c), (x, y, 3, 2))

    def draw_face(self, surf, a, beat):
        rage = (self.phase - 1) / 4
        img = self.face(a, rage)
        jit = (self.phase - 1) * 1.2
        cx = W // 2 + random.uniform(-jit, jit) * (0.3 + rage)
        cy = 30 + math.sin(self.T * 2.2) * 3
        rect = img.get_rect(midtop=(cx, cy))
        if self.phase >= 3:
            glow = self.face(a, 1.0).copy()
            glow.fill((255, 40, 40, 70), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(glow, rect.move(random.randint(-6, 6), random.randint(-4, 4)))
        glitching = self.glitch > 0 or random.random() < 0.035 * self.phase
        if glitching:
            red = img.copy()
            red.fill((255, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            blue = img.copy()
            blue.fill((0, 120, 255, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(red, rect.move(-6, 0), special_flags=pygame.BLEND_ADD)
            surf.blit(blue, rect.move(6, 0), special_flags=pygame.BLEND_ADD)
            for _ in range(4):
                y = random.randint(0, rect.h - 12)
                hgt = random.randint(4, 14)
                surf.blit(img, (rect.x + random.randint(-20, 20), rect.y + y), (0, y, rect.w, hgt))
        else:
            surf.blit(img, rect)
        for i in range(0, rect.h, 4):
            pygame.draw.line(surf, (0, 0, 0), (rect.x, rect.y + i), (rect.right, rect.y + i))
        er = 3 + self.phase
        for fx, fy in ((0.276, 0.385), (0.605, 0.378)):
            ex, ey = int(rect.x + rect.w * fx), int(rect.y + rect.h * fy)
            pygame.draw.circle(surf, (120, 0, 0), (ex, ey), er + 4)
            pygame.draw.circle(surf, (255, 40, 40), (ex, ey), er)
            pygame.draw.circle(surf, (255, 220, 220), (ex, ey), max(1, er // 3))

    def draw_bar(self, surf, a):
        bw = 400
        r = pygame.Rect(W // 2 - bw // 2, 274, bw, 16)
        draw_text(surf, a.font(22, True), "ALI SHALILEH  -  ENRAGED", (r.x, r.y - 4), (255, 90, 90), "bottomleft")
        draw_text(surf, a.font(22, True), f"PHASE {self.phase} / 5", (r.right, r.y - 4), WHITE, "bottomright")
        pygame.draw.rect(surf, (40, 0, 0), r)
        trail = getattr(self, "hp_trail", self.hp)
        pygame.draw.rect(surf, (255, 255, 255), (r.x, r.y, int(bw * max(0, trail) / self.max_hp), r.h))
        pygame.draw.rect(surf, (220, 30, 40), (r.x, r.y, int(bw * max(0, self.hp) / self.max_hp), r.h))
        for i in range(1, 5):
            x = r.x + bw * i // 5
            pygame.draw.line(surf, (0, 0, 0), (x, r.y), (x, r.bottom), 2)
        pygame.draw.rect(surf, WHITE, r, 2)

    def draw_strike(self, surf, a, bx, world, frozen=False):
        bar = pygame.Rect(bx.x + 60, bx.centery - 30, bx.w - 120, 60)
        cols = [(200, 40, 40), (220, 90, 40), (230, 150, 40), (220, 210, 60), (90, 210, 80), (90, 210, 80),
                (220, 210, 60), (230, 150, 40), (220, 90, 40), (200, 40, 40)]
        for i, c in enumerate(cols):
            pygame.draw.rect(surf, c, (bar.x + bar.w * i // 10, bar.y, bar.w // 10 + 1, bar.h))
        cw = CFG["crit_width"]
        cr = self.strike.get("crit", 0.5)
        pygame.draw.rect(surf, (60, 170, 255), (bar.x + int(bar.w * (cr - cw / 2)), bar.y, int(bar.w * cw), bar.h))
        draw_text(surf, a.font(18, True), "CRIT", (bar.x + int(bar.w * cr), bar.y - 2), (120, 200, 255), "midbottom")
        pygame.draw.rect(surf, WHITE, bar, 3)
        res = self.strike.get("res", {})
        local = str(world.local_pid)
        for pid, h in self.hearts.items():
            if h["down"]:
                continue
            col = tuple(h.get("col", (255, 255, 255)))
            if pid in res:
                x = res[pid]["x"]
            elif frozen:
                continue
            else:
                x = (self.local_cursor() if self.view else self.strike.get("t", 0) / CFG["strike_time"])
            if x > 1.05:
                continue
            px = bar.x + int(bar.w * min(1.0, x))
            wdt = 6 if pid == local else 3
            pygame.draw.line(surf, (0, 0, 0), (px, bar.y - 12), (px, bar.bottom + 12), wdt + 4)
            pygame.draw.line(surf, WHITE if pid == local else col, (px, bar.y - 12), (px, bar.bottom + 12), wdt)
            if pid in res:
                d = res[pid]
                txt = "MISS" if d["d"] == 0 else (f"CRIT {d['d']}" if d["c"] else str(d["d"]))
                draw_text(surf, a.font(20, True), txt, (px, bar.bottom + 14), col, "midtop")
        if not frozen and local not in res:
            draw_text(surf, a.font(30, True), "STRIKE!  [SPACE / CLICK]", (bx.centerx, bx.y + 18), (255, 220, 120),
                      "midtop")

    def draw_bubble(self, surf, a, text):
        f = a.font(28, True)
        from .util import wrap_text
        lines = wrap_text(f, text, 320)
        w = max(f.size(l)[0] for l in lines) + 30
        h = len(lines) * 30 + 20
        r = pygame.Rect(W // 2 + 150, 60, w, h)
        pygame.draw.rect(surf, WHITE, r, border_radius=12)
        pygame.draw.polygon(surf, WHITE, [(r.x, r.y + 30), (r.x - 22, r.y + 44), (r.x + 4, r.y + 46)])
        for i, l in enumerate(lines):
            draw_text(surf, f, l, (r.x + 15, r.y + 10 + i * 30), (10, 10, 10), shadow=False)

    def draw_hearts_panel(self, surf, a, world):
        me = self.hearts.get(str(world.local_pid))
        if me:
            y = int(self.box[1] + self.box[3] + 22)
            x = W // 2 - 140
            draw_text(surf, a.font(26, True), me["name"].upper(), (x, y + 10), WHITE, "midright")
            r = pygame.Rect(x + 14, y, 120 + int(me["mx"] - 35), 20)
            pygame.draw.rect(surf, (90, 0, 0), r)
            frac = min(1.0, max(0, me["hp"]) / me["mx"])
            low = me["hp"] < me["mx"] * 0.3 and int(self.T * 6) % 2 == 0
            pygame.draw.rect(surf, (255, 230, 60) if not low else (255, 120, 60), (r.x, r.y, int(r.w * frac), r.h))
            if me["hp"] > me["mx"]:
                over = (me["hp"] - me["mx"]) / CFG["overheal"]
                pygame.draw.rect(surf, (90, 170, 255), (r.x, r.y, int(r.w * over), r.h))
            draw_text(surf, a.font(24, True), f"{max(0, int(me['hp']))} / {me['mx']}", (r.right + 12, y + 10), WHITE,
                      "midleft")
        others = [(pid, h) for pid, h in self.hearts.items() if pid != str(world.local_pid)]
        for i, (pid, h) in enumerate(others):
            y = 300 + i * 30
            col = tuple(h.get("col", (255, 255, 255)))
            draw_text(surf, a.font(20, True), h["name"][:12], (20, y), col)
            pygame.draw.rect(surf, (60, 0, 0), (130, y + 4, 60, 10))
            if not h["down"]:
                pygame.draw.rect(surf, (90, 220, 110), (130, y + 4, int(60 * max(0, h["hp"]) / h["mx"]), 10))
            else:
                draw_text(surf, a.font(18, True), "DOWN", (196, y), (255, 110, 110))

    # ---------------------------------------------------------- attack draw
    def draw_attack(self, surf, a, bx):
        layer = pygame.Surface(bx.size, pygame.SRCALPHA)
        ox, oy = bx.x, bx.y
        T = self.T
        c = self.spc.get("crush")
        for o in self.objs:
            k = o["k"]
            if k == "zone":
                col = COLS.get(o["c"], RED)
                if o["warn"] > 0:
                    kk = 1 - o["warn"] / o["w0"]
                    al = int(min(200, 35 + 95 * kk + 25 * kk * math.sin(T * 20)))
                    fill = (*col, al)
                    width = 0
                else:
                    fill = (*col, 235)
                    width = 0
                if o["s"] == "circ":
                    pygame.draw.circle(layer, fill, (int(o["x"] - ox), int(o["y"] - oy)), int(o["r"]), width)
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
                L = 1600
                x, y = o["x"] - ox, o["y"] - oy
                p1 = (x, y) if o.get("one") else (x - ca * L, y - sa * L)
                p2 = (x + ca * L, y + sa * L)
                if o["warn"] > 0:
                    kk = 1 - o["warn"] / o["w0"]
                    al = int(min(200, 35 + 95 * kk + 25 * kk * math.sin(T * 20)))
                    pygame.draw.line(layer, (*col, al), p1, p2, max(2, int(o["wd"])))
                else:
                    pygame.draw.line(layer, (*col, 255), p1, p2, max(2, int(o["wd"])))
                    pygame.draw.line(layer, (255, 255, 255, 255), p1, p2, max(1, int(o["wd"]) // 3))
        if c:
            al = 230 if c["st"] != "warn" else int(80 + 80 * math.sin(T * 20))
            pygame.draw.rect(layer, (110, 70, 60, al), (0, 0, int(c["wl"]) if c["st"] != "warn" else 0, bx.h))
            pygame.draw.rect(layer, (110, 70, 60, al), (bx.w - int(c["wr"]), 0, int(c["wr"]), bx.h))
            if c["st"] == "warn":
                gx = int(c["gap"] - ox)
                g = int(22 * self.S)
                pygame.draw.rect(layer, (255, 40, 40, int(70 + 60 * math.sin(T * 20))), (0, 0, gx - g, bx.h))
                pygame.draw.rect(layer, (255, 40, 40, int(70 + 60 * math.sin(T * 20))), (gx + g, 0, bx.w - gx - g, bx.h))
                pygame.draw.rect(layer, (80, 255, 120, 120), (gx - g, 0, 2 * g, bx.h))
        z = self.spc.get("safe")
        if z:
            al = 210 if z["warn"] <= 0 else int(60 + 60 * math.sin(T * 20))
            outside = pygame.Surface(bx.size, pygame.SRCALPHA)
            outside.fill((255, 40, 40, al))
            sr = pygame.Rect(0, 0, int(z["s"]), int(z["s"]))
            sr.center = (int(z["x"] - ox), int(z["y"] - oy))
            outside.fill((0, 0, 0, 0), sr)
            layer.blit(outside, (0, 0))
            pygame.draw.rect(layer, (120, 255, 140, 255), sr, 2)
        surf.blit(layer, bx.topleft)
        for o in self.objs:
            self.draw_obj(surf, a, o)
        for pid, h in self.hearts.items():
            self.draw_heart(surf, a, pid, h)

    def draw_obj(self, surf, a, o):
        k = o["k"]
        x, y = int(o["x"]), int(o["y"])
        if k in ("zone", "ray"):
            if k == "ray" and o.get("eye"):
                pygame.draw.ellipse(surf, WHITE, (x - 14, y - 9, 28, 18))
                pygame.draw.circle(surf, RED, (x + int(math.cos(o["a"]) * 5), y + int(math.sin(o["a"]) * 4)), 5)
            elif k == "ray" and (o.get("proj") or o.get("blaster")):
                col = (120, 120, 140) if o.get("proj") else (230, 230, 240)
                pts = [(x + math.cos(o["a"] + d) * r, y + math.sin(o["a"] + d) * r) for d, r in
                       ((0, 16), (2.4, 14), (-2.4, 14))]
                pygame.draw.polygon(surf, col, pts)
            elif k == "zone" and o.get("bolt") and o["warn"] <= 0:
                pts = [(x + (10 if i % 2 else -10), o["y"] - o["h"] / 2 + o["h"] * i / 8) for i in range(9)]
                pygame.draw.lines(surf, (255, 240, 120), False, pts, 4)
            return
        if k == "mark":
            if o.get("hidden"):
                return
            m = o["m"]
            kk = 1 - max(0.0, o["trig"]) / o["t0"]
            if m in ("ring", "burst", "corners", "aimed", "spiral_on"):
                rad = int(44 * (1 - kk) + 6) if m == "ring" else 44
                if m == "corners":
                    b = self.fbox
                    for cx, cy in ((b.x, b.y), (b.right, b.y), (b.x, b.bottom), (b.right, b.bottom)):
                        pygame.draw.circle(surf, RED, (cx, cy), 10 + int(4 * math.sin(self.T * 20)), 2)
                    return
                pygame.draw.circle(surf, RED, (x, y), max(4, rad + int(3 * math.sin(self.T * 20))), 3)
            elif m == "dashrow":
                b = self.fbox
                if int(self.T * 10) % 2 == 0:
                    pygame.draw.rect(surf, RED, (b.x, y - o["h"] / 2, b.w, o["h"]), 2)
            elif m == "bomb":
                pygame.draw.circle(surf, (30, 30, 30), (x, y), 10)
                pygame.draw.circle(surf, ORANGE if int(self.T * 12) % 2 else RED, (x, y), 10, 3)
                pygame.draw.line(surf, ORANGE, (x - 14, y), (x + 14, y), 1)
                pygame.draw.line(surf, ORANGE, (x, y - 14), (x, y + 14), 1)
            elif m == "head":
                pygame.draw.circle(surf, (200, 180, 160), (x, y), 12)
                pygame.draw.circle(surf, RED, (x + int(math.cos(o["a"]) * 6), y + int(math.sin(o["a"]) * 6)), 4)
            elif m == "chaos":
                pygame.draw.circle(surf, (40, 40, 40), (x, y), 11)
                pygame.draw.circle(surf, PINK, (x, y), 11, 2)
            elif m == "crack":
                for i in range(5):
                    pygame.draw.line(surf, (255, 80, 80), (x, y), (x + random.randint(-18, 18), y + random.randint(-18, 18)), 2)
            elif m == "sword":
                pass
            elif m == "scythe":
                pygame.draw.circle(surf, RED, (x, y), 30 + int(4 * math.sin(self.T * 20)), 2)
            return
        if k == "heal":
            pygame.draw.circle(surf, (40, 160, 60), (x, y), 9)
            pygame.draw.line(surf, WHITE, (x - 5, y), (x + 5, y), 3)
            pygame.draw.line(surf, WHITE, (x, y - 5), (x, y + 5), 3)
            return
        w, h = int(o.get("w", 12)), int(o.get("h", 12))
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (x, y)
        if k == "tie":
            pygame.draw.polygon(surf, (200, 20, 40), [(x - 4, y - h / 2), (x + 4, y - h / 2), (x + 7, y + h / 2 - 6),
                                                      (x, y + h / 2), (x - 7, y + h / 2 - 6)])
            pygame.draw.rect(surf, (140, 10, 25), (x - 5, y - h / 2, 10, 6))
        elif k == "cheese":
            pygame.draw.rect(surf, (250, 200, 60), rect, border_radius=6)
            pygame.draw.rect(surf, (200, 140, 30), rect, 2, border_radius=6)
        elif k == "door":
            pygame.draw.rect(surf, (120, 80, 50), rect)
            pygame.draw.rect(surf, (70, 40, 20), rect, 3)
            pygame.draw.circle(surf, (230, 200, 90), (rect.right - 8, rect.centery), 3)
        elif k == "sym" or k == "suit":
            if k == "sym":
                draw_text(surf, a.font(30, True), o["ch"], (x, y), WHITE, "center")
            else:
                self.draw_suit(surf, x, y, o.get("su", 0))
        elif k == "paper":
            pygame.draw.rect(surf, (245, 245, 235), rect)
            for i in range(3):
                pygame.draw.line(surf, (120, 140, 200), (rect.x + 3, rect.y + 6 + i * 5), (rect.right - 3, rect.y + 6 + i * 5))
            draw_text(surf, a.font(16, True), "F", (rect.right - 5, rect.y + 2), RED, "topright", shadow=False)
        elif k == "hat":
            pygame.draw.rect(surf, (25, 25, 30), (x - 9, y - h / 2, 18, h - 6))
            pygame.draw.rect(surf, (25, 25, 30), (x - w / 2, y + h / 2 - 7, w, 6))
            pygame.draw.rect(surf, (180, 30, 40), (x - 9, y + h / 2 - 12, 18, 4))
        elif k == "block":
            pygame.draw.rect(surf, (230, 40, 50), rect)
        elif k == "btn":
            r = int(o.get("r", 6))
            pygame.draw.circle(surf, (230, 230, 235), (x, y), r + 1)
            for dx, dy in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
                pygame.draw.circle(surf, (60, 60, 70), (x + dx, y + dy), 1)
        elif k == "phone":
            pygame.draw.rect(surf, (20, 20, 30), rect, border_radius=4)
            pygame.draw.rect(surf, (90, 190, 255), rect.inflate(-6, -8), border_radius=2)
        elif k == "ruler":
            col = COLS.get(o["c"], WHITE)
            pygame.draw.rect(surf, col, rect)
            step = 8
            if rect.h > rect.w:
                for yy in range(rect.y, rect.bottom, step):
                    pygame.draw.line(surf, (0, 0, 0), (rect.x, yy), (rect.x + rect.w // 2, yy))
            else:
                for xx in range(rect.x, rect.right, step):
                    pygame.draw.line(surf, (0, 0, 0), (xx, rect.y), (xx, rect.y + rect.h // 2))
        elif k == "sword" or k == "scythe":
            L = o["L"]
            ang = o["a"]
            if k == "sword":
                p1 = (x - math.cos(ang) * L, y - math.sin(ang) * L)
                pygame.draw.line(surf, (210, 215, 230), p1, (x, y), 5)
                pygame.draw.circle(surf, WHITE, (x, y), 3)
            else:
                p1 = (x - math.cos(ang) * L / 2, y - math.sin(ang) * L / 2)
                p2 = (x + math.cos(ang) * L / 2, y + math.sin(ang) * L / 2)
                pygame.draw.line(surf, (120, 80, 50), p1, p2, 4)
                pygame.draw.arc(surf, (220, 225, 240), (p2[0] - 18, p2[1] - 18, 36, 36), ang, ang + 2.4, 4)
        elif k == "tsword":
            pygame.draw.rect(surf, (210, 215, 230), rect)
            pygame.draw.rect(surf, (120, 120, 140), rect, 2)
        elif k == "spike":
            ang = o.get("a", 0)
            pts = [(x + math.cos(ang) * 10, y + math.sin(ang) * 10), (x + math.cos(ang + 2.5) * 5, y + math.sin(ang + 2.5) * 5),
                   (x + math.cos(ang - 2.5) * 5, y + math.sin(ang - 2.5) * 5)]
            pygame.draw.polygon(surf, RED, pts)
        elif k == "ball":
            r = int(o["r"])
            pygame.draw.circle(surf, (120, 0, 10), (x, y), r)
            pygame.draw.circle(surf, (255, 60, 60), (x, y), r, 3)

    def draw_suit(self, surf, x, y, su):
        col = SUIT_COLS[su]
        if su == 1:  # diamond
            pygame.draw.polygon(surf, col, [(x, y - 9), (x + 7, y), (x, y + 9), (x - 7, y)])
        elif su == 3:  # heart
            pygame.draw.circle(surf, col, (x - 4, y - 2), 5)
            pygame.draw.circle(surf, col, (x + 4, y - 2), 5)
            pygame.draw.polygon(surf, col, [(x - 9, y), (x + 9, y), (x, y + 9)])
        elif su == 0:  # spade
            pygame.draw.circle(surf, col, (x - 4, y + 1), 5)
            pygame.draw.circle(surf, col, (x + 4, y + 1), 5)
            pygame.draw.polygon(surf, col, [(x - 9, y), (x + 9, y), (x, y - 10)])
            pygame.draw.line(surf, col, (x, y + 2), (x, y + 9), 3)
        else:  # club
            for dx, dy in ((0, -5), (-5, 2), (5, 2)):
                pygame.draw.circle(surf, col, (x + dx, y + dy), 5)
            pygame.draw.line(surf, col, (x, y), (x, y + 9), 3)
        pygame.draw.circle(surf, WHITE, (x, y), 11, 1)

    def draw_heart(self, surf, a, pid, h):
        x, y = h.get("_px", h["x"]), h.get("_py", h["y"])
        tok = a.token(h["spr"], 38)
        if h["down"]:
            g = a.get(h["spr"], tok.get_height(), variant="dark")
            surf.blit(g, g.get_rect(center=(x, y)))
            pygame.draw.arc(surf, (120, 255, 140), (x - 20, y - 20, 40, 40), 0, math.tau * h["rev"] / 1.5, 3)
            return
        if h["inv"] > 0 and int(h["inv"] * 15) % 2 == 0:
            return
        if self.spc.get("grav"):
            pygame.draw.circle(surf, (60, 140, 255), (int(x), int(y)), 22, 2)
        surf.blit(tok, tok.get_rect(center=(x, y)))
        pygame.draw.circle(surf, (255, 255, 255), (int(x), int(y)), 3)
        pygame.draw.circle(surf, tuple(h.get("col", (255, 0, 0))), (int(x), int(y)), 2)
