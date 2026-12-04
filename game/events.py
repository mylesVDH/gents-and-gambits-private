"""Global events: something that changes a floor. One may roll when a floor starts (from the floor's seed, so a daily
run gets the same ones); the host sends it to co-op clients with the floor map.

  Lights Out       (common, the whole floor) the power is gone: everything is black but the players' flashlights (a
                   cone toward the cursor, stopped by walls, and a small glow round each player). No music.
  Braas Infection  (common, goes off partway through the floor) for 15 s Braas keep crawling out round every player
                   and hunt them down.
  Gold Rush        (common, the whole floor) every enemy carries double gold.
  Elite Surge      (common, goes off partway through the floor) for 20 s elites keep stepping out round every player.
  Fire Drill       (common, goes off partway through the floor) for 20 s fires keep breaking out round every player
                   (a red ring first, then the fire).
  Surviving a timed one (or finishing a Lights Out floor) pays every player essence and a share of a level.
  Blackout         (rare, goes off partway through the floor) the building goes black, every enemy vanishes, red
                   emergency lights come on... and Shadow Ginkel steps out of the dark, alone. Only his eyes glow.
                   Kill him and the lights (and the enemies) come back.

Only Lights Out, Braas Infection and the Blackout happen in a run for now: the others are switched off (off=True; a roll
that lands on one gives no event, so the ones that are on keep their odds). The cheat menu's EVENTS tab still starts a run on floor 2
with any of them (the timed ones go off after a few seconds)."""
import math
import random
import pygame

from .util import V, vec_from_angle

EVENTS = {
    "lights_out": dict(name="LIGHTS OUT", sub="global event: the power is out. Your flashlight is all you have",
                       desc="The whole floor is dark: only your flashlight (it points at your cursor) shows what is "
                            "there. No music."),
    "braas": dict(name="BRAAS INFECTION", sub="global event: they are crawling out of the walls", timed=True,
                  desc="Partway through the floor: for 15 s Braas keep crawling out round every player, and they "
                       "hunt you down."),
    "gold_rush": dict(name="GOLD RUSH", sub="global event: every enemy carries double gold", off=True,
                      desc="The whole floor: every enemy drops twice the gold."),
    "elite_surge": dict(name="ELITE SURGE", sub="global event: the elites are coming for you", timed=True, off=True,
                        desc="Partway through the floor: for 20 s elites keep stepping out round every player. "
                             "Survive it for a reward."),
    "fire_drill": dict(name="FIRE DRILL", sub="global event: this is not a drill", timed=True, off=True,
                       desc="Partway through the floor: for 20 s fires keep breaking out round every player (a red "
                            "ring shows where, a moment before). Survive it for a reward."),
    "blackout": dict(name="BLACKOUT", sub="something is in the building", timed=True, rare=True,
                     desc="Rare. Partway through the floor the building goes black, every enemy vanishes, red "
                          "lights come on... and Shadow Ginkel finds you. Kill him to bring the lights back."),
}
EVENT_CHANCE = 0.3     # per floor, from the second floor on (never on the final floor): one of the common events
BLACKOUT_CHANCE = 0.05  # ... or, rarely, the Blackout
FIRST_FLOOR = 1
TEST_DELAY = 4.0       # s: a forced timed event (cheats) goes off this soon
EVENT_ESSENCE = 4      # (v0.23: was 6) each player, for surviving a timed event / finishing a Lights Out floor
EVENT_XP = 0.12        # ... and this share of a level


def reward(run, text):
    """Everyone gets the event's reward (essence + a share of a level)."""
    for p in run.players:
        p.essence += EVENT_ESSENCE
    run.give_level_share(EVENT_XP)
    run.toast(f"{text}  +{EVENT_ESSENCE} essence", (255, 220, 120))
    run.sound.play("item")


def floor_done(run):
    """The floor's exit was taken: a whole-floor event that is a hardship pays out."""
    if getattr(run, "event", None) == "lights_out":
        reward(run, "You made it through the dark.")


def gold_mult(run):
    return 2.0 if getattr(run, "event", None) == "gold_rush" else 1.0


def roll(run, rng):
    """The floor's global event id, or None, and when a timed one goes off (run.event_at). options["event"] forces one
    (cheats, tests); "none" forces none."""
    run.event_at = None
    forced = run.options.get("event")
    if forced:
        ev = forced if forced in EVENTS else None
    elif run.floor_idx < FIRST_FLOOR or run.is_final_floor() or run.options.get("enemy_test") or run.forced_boss:
        ev = None
    else:
        r = rng.random()
        if r < BLACKOUT_CHANCE:
            ev = "blackout"
        elif r < BLACKOUT_CHANCE + EVENT_CHANCE:
            ev = rng.choice(sorted(k for k, d in EVENTS.items() if not d.get("rare")))
            if EVENTS[ev].get("off"):  # switched off: no event this floor (the ones still on keep their odds)
                ev = None
        else:
            ev = None
    if ev and EVENTS[ev].get("timed"):
        run.event_at = run.time + (TEST_DELAY if forced else rng.uniform(35, 90))
    return ev


def announce(run):
    """At the floor's start: the whole-floor events are announced after the floor's own banner (the timed ones say
    nothing until they go off)."""
    ev = run.event
    if ev and not EVENTS[ev].get("timed"):
        d = EVENTS[ev]
        run.schedule(2.7, lambda: run.banner(d["name"], d["sub"]))
        if ev == "gold_rush":
            run.schedule(2.7, lambda: run.sound.play("gold_rush"))


def update(run, dt):
    """Host side, every frame: a timed event goes off when its time comes (not during a boss / locked fight: then a
    moment later), and the running ones play out."""
    ev = getattr(run, "event", None)
    at = getattr(run, "event_at", None)
    if ev and at is not None and run.time >= at:
        if run.arena is None and not boss_fight(run) and run.level is not None and run.final is None \
                and not getattr(run, "blackout", None):
            run.event_at = None
            {"blackout": start_blackout, "braas": start_braas, "elite_surge": start_surge,
             "fire_drill": start_drill}[ev](run)
        else:
            run.event_at = run.time + 3.0
    if getattr(run, "blackout", None):
        update_blackout(run, dt, run.blackout)
    if getattr(run, "infection", None):
        update_braas(run, dt, run.infection)
    if getattr(run, "surge", None):
        update_surge(run, dt, run.surge)
    if getattr(run, "drill", None):
        update_drill(run, dt, run.drill)


def boss_fight(world):
    """A boss fight is on (host or client): no global event plays out over one."""
    if getattr(world, "final", None) is not None:
        return True
    return any(getattr(e, "boss", False) and not getattr(e, "dead", False)
               and getattr(e, "name", "") != "Shadow Ginkel" for e in getattr(world, "enemies", ()))


def dark_now(world):
    """How dark this machine's view is: 0 (lights on) .. 1 (black)."""
    if getattr(world, "event", None) == "lights_out":
        return 0.0 if boss_fight(world) else 1.0  # (the lights come on for a boss fight)
    bo = getattr(world, "blackout", None)
    if bo:
        return 1.0 if bo["ph"] != "fade" else max(0.0, bo["fade"])
    return 0.0


def music(world):
    """The song a global event wants instead of the floor's (None: no say)."""
    if getattr(world, "event", None) == "lights_out":
        return None if boss_fight(world) else "silence"
    bo = getattr(world, "blackout", None)
    if bo and bo["ph"] in ("dark", "hunt"):
        return "blackout"
    return None


# =============================================================================== Braas Infection
BRAAS_TIME = 15.0      # s they keep coming
BRAAS_EVERY = 0.85     # s between spawns, per player
BRAAS_CAP = 16         # alive at once (x players, up to 2x)
BRAAS = ["braas_ali", "braas_arnoud", "braas_david", "braas_marcel", "braas_mika", "braas_myles", "braas_thierry"]
BIG_BRAAS = "braas_the"


def start_braas(run):
    run.infection = dict(t=0.0, next=0.4)
    d = EVENTS["braas"]
    run.banner(d["name"], d["sub"])
    run.sound.play("infect")
    run.fx.add_shake(5)


def braas_spot(run, p):
    """Somewhere open 300-520 px from the player (toward a random side)."""
    for _ in range(12):
        c = p.pos + vec_from_angle(random.uniform(0, math.tau), random.uniform(300, 520))
        if run.level is None or run.level.spot_free(c, 26):
            return c
    return run.free_spot(p.pos + vec_from_angle(random.uniform(0, math.tau), 300), 30)


def update_braas(run, dt, inf):
    from .enemies import Enemy
    inf["t"] += dt
    if boss_fight(run):  # (a boss fight started: the infection is over)
        run.infection = None
        return
    if inf["t"] >= BRAAS_TIME:
        run.infection = None
        reward(run, "The infection stopped spreading.")
        return
    inf["next"] -= dt
    if inf["next"] > 0:
        return
    players = run.alive_players()
    inf["next"] = BRAAS_EVERY
    alive = sum(1 for e in run.enemies if not e.dead and e.eid.startswith("braas_"))
    cap = BRAAS_CAP * min(2.0, 1 + 0.5 * (len(players) - 1))
    for p in players:
        if alive >= cap:
            break
        eid = BIG_BRAAS if random.random() < 0.08 else random.choice(BRAAS)
        e = Enemy(run, eid, braas_spot(run, p), None)
        e.woken = True
        run.enemies.append(e)
        run.fx.burst(e.pos, (120, 200, 80), 10, 160, 0.5, 4)
        alive += 1
    run.sound.play("infect", 0.3)


# =============================================================================== Elite Surge
SURGE_TIME = 20.0      # s they keep coming
SURGE_EVERY = 2.4      # s between elites, per player
SURGE_CAP = 5          # alive at once (x players, up to 2x)


def start_surge(run):
    run.surge = dict(t=0.0, next=0.6)
    d = EVENTS["elite_surge"]
    run.banner(d["name"], d["sub"])
    run.sound.play("surge")
    run.fx.add_shake(5)


def surge_pool(run):
    from . import content as C
    pool = [e for e in run.floor_def["enemies"] if not C.ENEMIES[e].get("no_elite")]
    return pool or list(run.floor_def["enemies"])


def update_surge(run, dt, su):
    from .enemies import Enemy
    from . import content as C
    su["t"] += dt
    if boss_fight(run):
        run.surge = None
        return
    if su["t"] >= SURGE_TIME:
        run.surge = None
        reward(run, "You weathered the Elite Surge.")
        return
    su["next"] -= dt
    if su["next"] > 0:
        return
    su["next"] = SURGE_EVERY
    players = run.alive_players()
    alive = sum(1 for e in run.enemies if not e.dead and getattr(e, "surge", False))
    cap = SURGE_CAP * min(2.0, 1 + 0.5 * (len(players) - 1))
    pool = surge_pool(run)
    for p in players:
        if alive >= cap:
            break
        e = Enemy(run, random.choice(pool), braas_spot(run, p), random.choice(list(C.ELITES)))
        e.woken = True
        e.surge = True
        run.enemies.append(e)
        run.fx.burst(e.pos, C.ELITES[e.elite]["color"], 16, 200, 0.5, 4)
        alive += 1


# =============================================================================== Fire Drill
DRILL_TIME = 20.0      # s the fires keep breaking out
DRILL_EVERY = 1.0      # s between fires, per player
DRILL_WARN = 1.1       # s the red ring shows before it burns
DRILL_R = 72           # px


def start_drill(run):
    run.drill = dict(t=0.0, next=1.0)
    d = EVENTS["fire_drill"]
    run.banner(d["name"], d["sub"])
    run.sound.play("fire_alarm")


def drill_fire(run, pos):
    from .entities import Hazard
    if not getattr(run, "drill", None):
        return
    h = Hazard(pos, DRILL_R, 14 + 4 * run.floor_idx, 3.5, "enemy", kind="fire")
    h.by = "Fire Drill"
    run.hazards.append(h)
    run.fx.burst(pos, (255, 120, 40), 14, 180, 0.5, 4)


def update_drill(run, dt, dr):
    from .entities import Hazard
    dr["t"] += dt
    if boss_fight(run):
        run.drill = None
        return
    if dr["t"] >= DRILL_TIME:
        run.drill = None
        reward(run, "Drill over. Everyone made it out.")
        return
    if int(dr["t"] / 4) != int((dr["t"] - dt) / 4):  # the alarm keeps ringing
        run.sound.play("fire_alarm", 0.5)
    dr["next"] -= dt
    if dr["next"] > 0:
        return
    dr["next"] = DRILL_EVERY
    for p in run.alive_players():
        if random.random() < 0.4:  # right where you stand: keep moving
            c = V(p.pos)
        else:
            c = p.pos + vec_from_angle(random.uniform(0, math.tau), random.uniform(90, 280))
        if run.level is not None and not run.level.spot_free(c, 10):
            continue
        warn = Hazard(c, DRILL_R, 0, DRILL_WARN, "player", kind="warn", color=(255, 60, 40))
        run.hazards.append(warn)
        run.schedule(DRILL_WARN, lambda c=V(c): drill_fire(run, c))


# =============================================================================== Blackout
HUNT_TIME = 120.0      # s Shadow Ginkel hunts; then he is gone (and so is the dark)
APPEAR_AT = 60.0       # s of dark before he comes (nothing says when: he is just there one moment)
APPEAR_JITTER = 8.0    # +/- s, so it is never quite the same minute


POWERLESS = ("Altar", "BossAltar")  # what the Blackout switches off


def powered_off(run):
    """The Blackout is on (dark or hunt): altars, boss fights and the dealer don't answer."""
    bo = getattr(run, "blackout", None)
    return bool(bo) and bo.get("ph") in ("dark", "hunt")


def start_blackout(run):
    stash = [e for e in run.enemies if not e.dead]
    run.enemies = []
    run.bullets = [b for b in run.bullets if b.owner != "enemy"]
    run.beams = []
    run.hazards = [h for h in run.hazards if h.side != "enemy"]
    run.blackout = dict(ph="dark", t=0.0, fade=1.0, lights=red_lights(run), stash=stash, boss=None,
                        at=APPEAR_AT + random.uniform(-APPEAR_JITTER, APPEAR_JITTER))
    d = EVENTS["blackout"]
    run.banner(d["name"], d["sub"])
    run.sound.play("power_down")
    run.fx.add_shake(8)


def red_lights(run):
    """Emergency lights: open spots round the players (they flicker on one after another)."""
    out = []
    ps = run.alive_players() or run.players
    for i in range(10):
        p = ps[i % len(ps)]
        c = p.pos + vec_from_angle(math.tau * i / 10 + random.uniform(-0.2, 0.2), random.uniform(220, 760))
        if run.level is not None and not run.level.spot_free(c, 12):
            continue
        out.append([int(c.x), int(c.y), round(random.uniform(0, math.tau), 2), round(0.5 + 0.18 * len(out), 2)])
    return out


def spawn_shadow(run, bo):
    from .enemies import Boss
    ps = run.alive_players() or run.players
    p = random.choice(ps)
    spot = run.free_spot(p.pos - vec_from_angle(getattr(p, "aim", 0.0), 380), 70)  # behind you
    b = Boss(run, "shadow", V(spot))
    b.spawn_t = 0.6
    run.enemies.append(b)
    run.boss_hits_start = {q.pid: q.hits_taken for q in run.players}
    bo["boss"] = b
    bo["ph"] = "hunt"  # (no banner, no sound: he is just there, somewhere in the dark)


def update_blackout(run, dt, bo):
    bo["t"] += dt
    if bo["ph"] == "dark":
        if run.arena is not None:
            end_blackout(run, bo, False)
        elif bo["t"] >= bo.get("at", APPEAR_AT):
            spawn_shadow(run, bo)
    elif bo["ph"] == "hunt":
        b = bo["boss"]
        if b.dead:
            end_blackout(run, bo, True)
        elif bo["t"] > bo.get("at", APPEAR_AT) + HUNT_TIME or run.arena is not None:
            if b in run.enemies:
                run.enemies.remove(b)
            run.bullets = [x for x in run.bullets if x.owner != "enemy"]
            run.beams = []
            end_blackout(run, bo, False)
    else:
        bo["fade"] -= dt / 1.5
        if bo["fade"] <= 0:
            run.blackout = None


def end_blackout(run, bo, won):
    """The lights come back (over 1.5 s) and so does everything that vanished."""
    run.enemies.extend(e for e in bo["stash"] if not e.dead)
    bo["stash"], bo["boss"] = [], None
    bo["ph"], bo["fade"] = "fade", 1.0
    run.sound.play("door")
    if won:
        from . import content as C
        run.give_level_share(C.XP_SHARE["boss"])
        for p in run.players:
            p.essence += C.ESSENCE_GINKEL
        run.toast(f"The lights are back on.  +{C.ESSENCE_GINKEL} essence", (255, 230, 150))
        run.sound.play("item")
    else:
        run.toast("He is gone... for now.", (220, 120, 140))


def snap(run):
    """What co-op clients need to draw the Blackout (None when there is none)."""
    bo = getattr(run, "blackout", None)
    if not bo:
        return None
    return {"ph": bo["ph"], "t": round(bo["t"], 2), "fade": round(bo["fade"], 2), "lights": bo["lights"]}


# =============================================================================== the dark
LIGHT_LEN = 600      # px the flashlight reaches
LIGHT_HALF = 0.42    # rad: half the cone's width
AURA = 120           # px: the dim glow round each player (you always see yourself and what is right on you)
RAYS = 44
DARK = 252           # alpha of the dark (255 = pure black)
SCALE = 4            # the light mask is drawn at 1/SCALE size, then smoothed up (soft edges for free)
RED_R = 125          # px: an emergency light's reach
BEAM_GLOW = 0.16     # how bright a flashlight's beam shows in the air (x the player's colour), seen by everyone
LAMP_AT, LAMP_R = 30, 26  # the lamp: how far out along the aim, and its glow's radius
_CACHE = {}
# the light's falloff, outer -> inner: (length, width, glow-round-you size, darkness left)
LAYERS = ((1.0, 1.0, 1.0, 190), (0.92, 0.88, 0.85, 130), (0.84, 0.76, 0.72, 75), (0.74, 0.62, 0.6, 30),
          (0.62, 0.48, 0.48, 0))
# glowing eyes, by sprite: (x, y) as fractions of the sprite, radius as a fraction of its height
EYES = {"Random shit/Shadow Ginkel": ([(0.454, 0.146), (0.594, 0.146)], 0.056, (255, 196, 60))}


def _blocks(lv):
    """The tile test the fog of war uses: structure (walls, gates, the void, cracked walls) stops light; furniture
    inside a room doesn't."""
    from .tilemap import VOID, WALL, GATE, CRACK
    grid, zid = lv.grid, lv.zid
    return lambda i: (grid[i] in (VOID, WALL, GATE) and zid[i] < 0) or grid[i] == CRACK


def _reach(world, pos, ang, length, block):
    """How far a ray of light gets from pos before a wall (a little into it, so the wall's face is lit)."""
    if block is None:
        return length
    from .tilemap import TILE
    lv = world.level
    w, h = lv.w, lv.h
    step = 12.0
    dx, dy = math.cos(ang) * step, math.sin(ang) * step
    x, y = pos[0], pos[1]
    d = 0.0
    while d < length:
        tx, ty = int(x) // TILE, int(y) // TILE
        if not (0 <= tx < w and 0 <= ty < h) or block(ty * w + tx):
            return min(length, d + TILE * 0.4)
        x += dx
        y += dy
        d += step
    return length


def _surf(key, size, alpha):
    s = _CACHE.get(key)
    if s is None or s.get_size() != size:
        s = pygame.Surface(size, pygame.SRCALPHA) if alpha else pygame.Surface(size)
        _CACHE[key] = s
    return s


def _glow(rad, col):
    """A soft round glow (for additive blits)."""
    key = ("glow", rad, col)
    g = _CACHE.get(key)
    if g is None:
        g = pygame.Surface((rad * 2, rad * 2))
        for i in range(8, 0, -1):
            k = i / 8
            c = tuple(int(v * (1 - k) ** 1.6) for v in col)
            pygame.draw.circle(g, c, (rad, rad), max(1, int(rad * k)))
        _CACHE[key] = g
    return g


def draw_lights_out(world, surf, off):
    """Black over everything, with each player's flashlight cut out of it (soft-edged, warm) and, in a Blackout, the
    red emergency lights - drawn over the world, under the HUD. Then what still shows in the dark: glowing eyes, and
    in a Blackout his bullets and beams."""
    dark = dark_now(world)
    if dark <= 0:
        return
    sw, sh = surf.get_size()
    size = (sw // SCALE + 2, sh // SCALE + 2)
    mask = _surf("mask", size, True)
    one = _surf("one", size, True)
    base = int(DARK * dark)
    mask.fill((0, 0, 0, base))
    beam = _surf("beam", size, False)  # each flashlight's warm tint and its beam, added over the dark: everyone's shows
    beam.fill((0, 0, 0))
    lamps = []
    block = _blocks(world.level) if world.on_map() and world.level is not None else None
    k = 1.0 / SCALE
    for p in world.visible_players():
        if p.dead:
            continue
        ox, oy = (p.pos.x + off[0]) * k, (p.pos.y + off[1]) * k
        if not (-LIGHT_LEN * k < ox < size[0] + LIGHT_LEN * k and -LIGHT_LEN * k < oy < size[1] + LIGHT_LEN * k):
            continue
        aim = getattr(p, "aim", 0.0)
        rays = []
        for i in range(RAYS + 1):
            a = aim - LIGHT_HALF + 2 * LIGHT_HALF * i / RAYS
            rays.append((a, _reach(world, (p.pos.x, p.pos.y), a, LIGHT_LEN, block)))

        def cone(len_k, half_k):
            pts = [(ox, oy)]
            for a, d in rays:
                if abs(a - aim) <= LIGHT_HALF * half_k + 1e-6:
                    r = min(d, LIGHT_LEN * len_k) * k
                    pts.append((ox + math.cos(a) * r, oy + math.sin(a) * r))
            return pts if len(pts) >= 3 else None

        one.fill((0, 0, 0, base))
        # outer -> inner: each layer overwrites the alpha under it (no blending on a SRCALPHA target)
        for len_k, half_k, aura_k, alpha in LAYERS:
            alpha = min(base, alpha)
            pygame.draw.circle(one, (0, 0, 0, alpha), (int(ox), int(oy)), max(1, int(AURA * aura_k * k)))
            pts = cone(len_k, half_k)
            if pts:
                pygame.draw.polygon(one, (0, 0, 0, alpha), pts)
        mask.blit(one, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)  # several lights: the darkest wins = the most lit
        pts = cone(0.9, 0.85)
        if pts:
            pygame.draw.polygon(beam, (34, 28, 12), pts)  # a warm tint where the beam is
        col = getattr(p, "color", (255, 220, 90))  # in the player's co-op colour: you can tell whose light it is
        for len_k, half_k, kk in ((0.85, 0.55, BEAM_GLOW * 0.5), (0.6, 0.3, BEAM_GLOW)):
            pts = cone(len_k, half_k)
            if pts:
                pygame.draw.polygon(beam, tuple(int(c * kk) for c in col), pts)
        lamps.append((p.pos.x + off[0] + math.cos(aim) * LAMP_AT, p.pos.y + off[1] + math.sin(aim) * LAMP_AT, col))
    bo = getattr(world, "blackout", None)
    now = pygame.time.get_ticks() / 1000.0
    reds = []
    if bo:
        for x, y, ph, on_at in bo["lights"]:
            if bo["t"] < on_at:
                continue
            flick = 0.65 + 0.35 * math.sin(now * 2.6 + ph) + (0.25 if random.random() < 0.04 else 0)
            lx, ly = (x + off[0]) * k, (y + off[1]) * k
            if -RED_R * k < lx < size[0] + RED_R * k and -RED_R * k < ly < size[1] + RED_R * k:
                one.fill((0, 0, 0, base))
                for rk, alpha in ((1.0, 215), (0.7, 175), (0.4, 135)):
                    pygame.draw.circle(one, (0, 0, 0, min(base, alpha)), (int(lx), int(ly)), max(1, int(RED_R * rk * k)))
                mask.blit(one, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                reds.append((x + off[0], y + off[1], flick))
    if hasattr(pygame.transform, "box_blur"):  # soft edges (pygame-ce)
        mask = pygame.transform.box_blur(mask, 2)
        beam = pygame.transform.box_blur(beam, 4)
    surf.blit(pygame.transform.smoothscale(mask, (sw, sh)), (0, 0))
    if lamps:  # the beams and the lamps on the guns show through the dark, so everyone sees everyone's flashlight
        surf.blit(pygame.transform.smoothscale(beam, (sw, sh)), (0, 0), special_flags=pygame.BLEND_ADD)
        dk = round(dark, 1)  # (stepped: one cached glow per colour and step while the dark fades)
        for x, y, col in lamps:
            g = _glow(LAMP_R, tuple(int(c * dk) for c in col))
            surf.blit(g, (int(x - LAMP_R), int(y - LAMP_R)), special_flags=pygame.BLEND_ADD)
            pygame.draw.circle(surf, (255, 250, 230), (int(x), int(y)), 3)
    for x, y, flick in reds:  # the emergency lights themselves: a red wash and a bright lamp
        g = _glow(RED_R, (int(115 * flick * dark), 0, int(8 * flick * dark)))
        surf.blit(g, (int(x - RED_R), int(y - RED_R)), special_flags=pygame.BLEND_ADD)
        pygame.draw.circle(surf, (255, int(60 * flick), 60), (int(x), int(y)), 4)
    if bo and bo["ph"] == "hunt":  # his attacks glow in the dark (it would not be a fight otherwise)
        for b in world.bullets:
            if b.owner == "enemy":
                b.draw(surf, off)
        for bm in world.beams:
            bm.draw(surf, off)
    draw_eyes(world, surf, off, dark)


def draw_eyes(world, surf, off, dark=1.0):
    """Glowing eyes, over the dark: a soft halo, then the eye."""
    assets = getattr(world, "assets", None)
    if assets is None:
        return
    pulse = 0.85 + 0.15 * math.sin(pygame.time.get_ticks() / 1000.0 * 3.1)
    for e in world.enemies:
        spec = EYES.get(getattr(e, "sprite", None))
        if spec is None or e.dead or getattr(e, "spawn_t", 0) > 0:
            continue
        pts, rk, col = spec
        img = assets.get(e.sprite, e.height)
        iw, ih = img.get_size()
        x, y = e.pos.x + off[0], e.pos.y + off[1]
        top = y + e.radius * 0.6 - ih
        left = x - iw / 2
        r = max(2, int(ih * rk))
        a = getattr(e, "alpha", 255) / 255
        for fx, fy in pts:
            if getattr(e, "facing", 1) < 0:
                fx = 1 - fx
            cx, cy = int(left + fx * iw), int(top + fy * ih)
            halo = int(r * 4)
            g = _glow(halo, tuple(int(c * 0.55 * pulse * a * dark) for c in col))
            surf.blit(g, (cx - halo, cy - halo), special_flags=pygame.BLEND_ADD)
            if a > 0.3:
                pygame.draw.circle(surf, col, (cx, cy), r)
                pygame.draw.circle(surf, (255, 250, 210), (cx - r // 3, cy - r // 3), max(1, r // 3))
