"""Bullets, pickups, hazards, beams, allies and interactable objects (multi-player aware)."""
import math
import random
import pygame
from .settings import ROOM, GOLD, GREEN, RARITY_COL, WHITE
from .util import V, circle_rect_resolve, point_seg_dist, vec_from_angle, angle_to, draw_text, roll
from . import content as C
from . import runlog
from . import shots
from . import abilities as AB

CONTRAST = False  # Settings > Game > Enemy bullets: High contrast (bright core, white and black rims)


ROCKET_TURN = 3.0   # rad/s a guided rocket can turn
ROCKET_ARRIVE = 30  # px: within this of the cursor it stops steering
BALLROOM_KINDS = ("note", "petal", "shard")
PRICE_FN = None  # set by World.draw_world: base price -> the price the local player pays


def shown_price(base):
    """The price a label should show: the same one the [E] prompt asks and the purchase takes."""
    return PRICE_FN(base) if PRICE_FN is not None else base  # The Ball Room's bullets (drawn in game/ballroom_enemies.py)


# ============================================================================ bullets
_HOUSE_CACHE = {}


def house_image(size):
    """Thierry Blossom's house (his HOUSE CALL attack), drawn in code: a stone footing, pink walls between wooden
    corner posts, a door and a window, under a three-step plank roof. `size` is its half-width."""
    img = _HOUSE_CACHE.get(size)
    if img is not None:
        return img
    import random as _r
    rng = _r.Random(7)
    w = size * 2
    s = pygame.Surface((w, w), pygame.SRCALPHA)
    u = w / 32.0  # one "pixel" of the house

    def box(x, y, bw, bh, col):
        pygame.draw.rect(s, col, (round(x * u), round(y * u), max(1, round(bw * u)), max(1, round(bh * u))))

    for yy in range(25, 31):  # stone footing
        for xx in range(4, 28):
            g = rng.randint(95, 150)
            box(xx, yy, 1, 1, (g, g, g + 4))
    box(4, 13, 24, 12, (236, 182, 214))  # pink walls
    for xx in (4, 26):  # corner posts
        box(xx, 13, 2, 18, (176, 128, 70))
        box(xx + 1, 13, 1, 18, (150, 106, 58))
    box(9, 17, 5, 11, (128, 84, 44))  # door
    for dy in (18, 21, 24):
        box(10, dy, 1.4, 2, (176, 128, 80))
        box(12, dy, 1.4, 2, (176, 128, 80))
    box(12.8, 23, 0.8, 0.8, (60, 60, 70))
    box(18, 17, 5, 4, (110, 70, 140))  # window, purple glass
    box(18.6, 17.6, 1.6, 1.4, (215, 190, 240))
    for (x0, y0, x1) in ((0, 9, 32), (3, 5, 29), (8, 1, 24)):  # the roof, three steps of planks
        y1 = y0 + 4
        box(x0, y0, x1 - x0, y1 - y0, (186, 140, 84))
        box(x0, y1 - 1, x1 - x0, 1, (128, 92, 50))
        for py in range(y0, y1 - 1):
            off = 3 if py % 2 else 0
            for px in range(x0 + off, x1, 6):
                box(px, py, 0.4, 1, (150, 110, 62))
    _HOUSE_CACHE[size] = s
    return s


class Bullet:
    spin = 0.0     # rad/s: curving bullets
    rev = 0.0      # seconds until the bullet reverses (boomerang)
    split = 0      # enemy bullets: shrapnel count when it dies
    lob = None     # [from, to, t, T, arc]: lobbed projectile, lands at "to"
    haz = None     # (radius, dps, life, kind, color): hazard left where a lob lands
    guided = False     # Rocket Launcher: steers toward its owner's cursor until it gets there
    guide_done = False  # reached the cursor: flies straight from then on (no orbiting)
    look = None    # player shots: which gun's look to draw (game/shots.py); None = the plain round shot
    cluster = 0    # Grenade, Cluster card: bomblets thrown where it blows
    sticky = 0.0   # Grenade, Sticky card: seconds of chill field left where it blows

    def __init__(self, pos, vel, dmg, owner, color, size=6, rng=800, pierce=0, bounce=0, homing=0.0,
                 explode=0, crit=False, burn=0, chill=0, chain=0, proc=1.0, streak=False, fade=False,
                 kind=None, delay=0.0, ghost=False, knock=0, src=None):
        self.src = src  # owning Player (for item procs), None for enemy bullets
        self.by = runlog.label(runlog.SOURCE) if owner == "enemy" else None  # who fired it (the run log)
        self.pos = V(pos)
        self.vel = V(vel)
        self.dmg = dmg
        self.owner = owner  # "player" | "enemy"
        self.color = color
        self.size = size
        self.range = rng
        self.max_range = rng
        self.pierce = pierce
        self.bounce = bounce
        self.homing = homing
        self.explode = explode
        self.crit = crit
        self.burn = burn
        self.chill = chill
        self.chain = chain
        self.proc = proc
        self.streak = streak
        self.fade = fade
        self.kind = kind
        self.delay = delay
        self.ghost = ghost
        self.knock = knock
        self.alive = True
        self.hit_ids = set()
        self.t = 0.0

    def update(self, dt, run):
        self.t += dt
        if self.lob is not None:
            fr, to, t, T, arc = self.lob
            t += dt
            self.lob[2] = t
            k = min(1.0, t / T)
            self.pos = fr.lerp(to, k)
            self.z = math.sin(k * math.pi) * arc
            if k >= 1:
                self.lob = None
                self.die(run)
            return
        if self.spin:
            self.vel.rotate_ip_rad(self.spin * dt)
        if self.rev and self.t >= self.rev:  # boomerang: turns round and comes back
            self.rev = 0.0
            self.vel *= -1
            self.range = max(self.range, 1200)
            if self.owner == "player":  # on the way back it may hit the same enemies again (bosses once)
                self.hit_ids = set(getattr(self, "boss_hits", ()))
        if self.delay > 0:  # stop in the air, then fly at the nearest player
            self.delay -= dt
            self.vel *= max(0.0, 1 - 6 * dt)
            if self.delay <= 0:
                tgt = run.target_pos(self.pos)
                self.vel = vec_from_angle(angle_to(self.pos, tgt), 430 * run.enemy_bullet_speed())
            return
        if self.owner == "heal":
            self.steer_heal(dt, run)
        if self.guided and not self.guide_done and self.owner == "player":
            src = self.src
            aim = getattr(src, "aim_pos", None) if src is not None else None
            if aim is not None and not src.dead and not src.downed:
                to = V(aim) - self.pos
                if to.length() < ROCKET_ARRIVE:
                    self.guide_done = True
                elif self.vel.length_squared() > 1:
                    diff = math.atan2(self.vel.cross(to), self.vel.dot(to))
                    lim = ROCKET_TURN * dt
                    self.vel.rotate_ip_rad(max(-lim, min(lim, diff)))
        if self.homing and self.owner == "player":
            tgt = run.nearest_enemy(self.pos, 420, exclude=self.hit_ids)
            if tgt is not None:
                desired = (tgt.pos - self.pos)
                if desired.length_squared() > 1:
                    sp = self.vel.length()
                    desired.scale_to_length(sp)
                    self.vel += (desired - self.vel) * min(1.0, 4.5 * self.homing * dt)
                    if self.vel.length_squared() > 1:
                        self.vel.scale_to_length(sp)
        step = self.vel * dt
        self.pos += step
        self.range -= step.length()
        if self.range <= 0:
            self.die(run)
            return
        r = self.size
        hit_wall = False
        if self.pos.x < ROOM.left + r or self.pos.x > ROOM.right - r:
            hit_wall = True
            if self.bounce > 0:
                self.vel.x *= -1
                self.pos.x = max(ROOM.left + r, min(ROOM.right - r, self.pos.x))
        if self.pos.y < ROOM.top + r or self.pos.y > ROOM.bottom - r:
            if self.kind == "rain" and self.pos.y < ROOM.top + r:
                hit_wall = False
            else:
                hit_wall = True
                if self.bounce > 0:
                    self.vel.y *= -1
                    self.pos.y = max(ROOM.top + r, min(ROOM.bottom - r, self.pos.y))
        if not hit_wall and not self.ghost:
            lv = getattr(run, "level", None)
            if lv is not None and type(run.room).__name__ == "Level":  # the map: one tile lookup per step
                tile = lv.solid_tile(lv.kind_at(self.pos), walker=False)
                if tile and self.owner == "player" and hasattr(run, "damage_tile"):  # crates / cracked walls break
                    from .tilemap import TILE
                    if run.damage_tile(int(self.pos.x) // TILE, int(self.pos.y) // TILE, self.dmg):
                        tile, hit_wall = False, True  # the shot is spent on what it broke
                near = lv.solids_near(pygame.Rect(int(self.pos.x) - 2, int(self.pos.y) - 2, 4, 4), False) if tile else ()
            else:
                near = run.room.obstacles
            for o in near:
                if o.collidepoint(self.pos):
                    hit_wall = True
                    if self.bounce > 0:
                        p = V(self.pos) - step
                        n = circle_rect_resolve(p, r + 1, o)
                        if n is not None and abs(n.x) > abs(n.y):
                            self.vel.x *= -1
                        else:
                            self.vel.y *= -1
                        self.pos = p
                    break
        if hit_wall:
            if self.bounce > 0:
                self.bounce -= 1
                self.hit_ids = set(getattr(self, 'boss_hits', ()))  # a bounce may re-hit enemies, not bosses
            else:
                self.die(run)

    def heal_target(self, p, run):
        """Can this teammate be healed by this shot right now? (Not one who is in another room.)"""
        if p is self.src or p.dead or not run.here(p) or p.boon_choice:
            return False
        if p.downed or p.hp < p.max_hp:
            return True
        od = AB.val(self.src, "heal_overdose")  # Overdose: a full-HP teammate still takes it, until the barrier is full
        return bool(od) and p.shield_hp < p.stats["shield"] + od

    def steer_heal(self, dt, run):
        """Heal shots bend towards the nearest hurt teammate within 700 px and a 120 degree cone ahead."""
        sp = self.vel.length()
        if sp < 1:
            return
        fwd = self.vel / sp
        best, bd = None, 700.0
        for p in run.players:
            if not self.heal_target(p, run):
                continue
            to = (p.pos - V(0, 14)) - self.pos
            d = to.length()
            if d >= bd or d < 1:
                continue
            if fwd.dot(to / d) < math.cos(math.radians(60)):
                continue
            best, bd = to, d
        if best is None:
            return
        diff = math.atan2(fwd.cross(best), fwd.dot(best))
        turn = max(-8.0 * dt, min(8.0 * dt, diff))
        self.vel.rotate_ip_rad(turn)

    def die(self, run):
        if not self.alive:
            return
        self.alive = False
        if self.explode:
            if self.owner == "player":
                run.explode(self.pos, self.explode, self.dmg * getattr(self, "explode_mult", 0.8), "player",
                            (255, 150, 60), crit=self.crit,
                            src=self.src)
                nap = getattr(self, "napalm", None)
                if nap:  # Glup's Flash rockets: a pool of fire where it bursts
                    run.hazards.append(Hazard(self.pos, nap[0], nap[1], nap[2], "player", "fire", (255, 120, 40),
                                              src=self.src))
                if self.src is not None and (self.cluster or self.sticky):
                    self.src.grenade_after(run, self.pos, self.explode, self.dmg * getattr(self, "explode_mult", 0.8),
                                           self.cluster, self.sticky)
            else:
                run.explode(self.pos, self.explode, self.dmg, "enemy", (255, 80, 120))
        else:
            run.fx.burst(self.pos, self.color, 3, 90, 0.2, 2)
        if self.owner == "player" and getattr(self, "shards", 0):  # Star Cannon: a burst of shards
            for i in range(self.shards):
                a = math.tau * i / self.shards + random.uniform(-0.1, 0.1)
                sh = Bullet(self.pos, vec_from_angle(a, 520), self.dmg * self.shard_dmg, "player", self.color,
                            5, 260, proc=0.25, src=self.src)
                sh.hit_ids = set(self.hit_ids)  # not the enemy the star just hit
                run.bullets.append(sh)
        if self.owner == "enemy" and self.split:
            for i in range(self.split):
                a = math.tau * i / self.split + random.uniform(-0.1, 0.1)
                run.bullets.append(Bullet(self.pos, vec_from_angle(a, 220 * run.enemy_bullet_speed()),
                                          self.dmg * 0.7, "enemy", self.color, max(4, self.size - 4), 900))
        if self.haz is not None:
            r, dps, life, kind, col = self.haz
            run.hazards.append(Hazard(self.pos, r, dps, life, "enemy", kind, col))

    def draw(self, surf, off):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        if self.kind == "heal":  # a green shot with a small white cross
            c, s = (int(x), int(y)), self.size
            pygame.draw.circle(surf, (20, 70, 40), c, s + 2)
            pygame.draw.circle(surf, self.color, c, s)
            k = max(2, s - 2)
            pygame.draw.line(surf, WHITE, (c[0] - k, c[1]), (c[0] + k, c[1]), 2)
            pygame.draw.line(surf, WHITE, (c[0], c[1] - k), (c[0], c[1] + k), 2)
            return
        if self.owner == "player":
            if self.look:
                shots.draw_shot(surf, self, x, y)
                return
            if self.streak and self.vel.length_squared() > 1:
                tail = self.pos - self.vel.normalize() * min(42, self.max_range - self.range)
                pygame.draw.line(surf, self.color, (tail.x + off[0], tail.y + off[1]), (x, y), self.size)
                pygame.draw.circle(surf, WHITE, (int(x), int(y)), max(2, self.size // 2))
            else:
                s = self.size
                if self.fade:
                    k = max(0.25, self.range / max(1, self.max_range))
                    s = max(2, int(self.size * (1.6 - k)))
                if CONTRAST:  # quieter player shots, so the enemy bullets stand out
                    pygame.draw.circle(surf, self.color, (int(x), int(y)), max(2, int(s * 0.7)))
                    return
                pygame.draw.circle(surf, self.color, (int(x), int(y)), s)
                pygame.draw.circle(surf, WHITE, (int(x), int(y)), max(1, s // 2))
        else:
            if self.kind == "house":  # Thierry Blossom's house: it tumbles as it flies (turned by where it is, so a
                # co-op client's copy tumbles the same without knowing its age)
                img = pygame.transform.rotate(house_image(int(self.size)), (self.pos.x + self.pos.y) * 0.6 % 360)
                pygame.draw.circle(surf, (170, 90, 220), (int(x), int(y)), int(self.size * 1.15), 3)
                surf.blit(img, img.get_rect(center=(int(x), int(y))))
                return
            if CONTRAST:  # every enemy bullet gets a black and a white rim: readable on any floor, for any eyes
                z0 = getattr(self, "z", 0) if self.lob is not None else 0
                if z0:  # a lobbed shot: its shadow shows where it lands
                    pygame.draw.ellipse(surf, (0, 0, 0), (x - self.size, y - self.size * 0.4, self.size * 2,
                                                          self.size * 0.8))
                c = (int(x), int(y - z0))
                pygame.draw.circle(surf, (0, 0, 0), c, self.size + 5)
                pygame.draw.circle(surf, (255, 255, 255), c, self.size + 3)
                if self.kind not in BALLROOM_KINDS and self.kind not in ("coin", "card"):
                    pygame.draw.circle(surf, (0, 0, 0), c, self.size + 1)
                    pygame.draw.circle(surf, self.color, c, self.size)
                    pygame.draw.circle(surf, (255, 255, 255), c, max(1, self.size // 2 - 1))
                    return
            if self.kind in BALLROOM_KINDS:
                from .ballroom_enemies import draw_bullet
                draw_bullet(self, surf, x, y)
                return
            z = getattr(self, "z", 0) if self.lob is not None else 0
            if z:
                pygame.draw.ellipse(surf, (0, 0, 0), (x - self.size, y - self.size * 0.4, self.size * 2, self.size * 0.8))
                y -= z
            if self.kind == "coin":
                pygame.draw.circle(surf, (120, 80, 0), (int(x), int(y)), self.size + 2)
                pygame.draw.circle(surf, GOLD, (int(x), int(y)), self.size)
                pygame.draw.circle(surf, (255, 250, 200), (int(x - 2), int(y - 2)), max(1, self.size // 3))
            elif self.kind == "card":
                rect = pygame.Rect(0, 0, self.size * 1.6, self.size * 2.2)
                rect.center = (x, y)
                pygame.draw.rect(surf, (30, 10, 20), rect.inflate(4, 4), border_radius=3)
                pygame.draw.rect(surf, (250, 245, 240), rect, border_radius=3)
                pygame.draw.circle(surf, (220, 30, 50), rect.center, max(2, self.size // 2))
            else:
                from . import fx as FXM
                if FXM.GLOW:  # a soft glow, and a short tail tapering off behind it (not for a lobbed shot)
                    h = FXM.halo(self.color, self.size * 2.6 + 4)
                    h.set_alpha(115)
                    surf.blit(h, (x - h.get_width() / 2, y - h.get_height() / 2))
                    sp2 = self.vel.length_squared()
                    if not z and sp2 > 400:
                        k = self.size * 0.8 / math.sqrt(sp2)
                        vx, vy = self.vel.x * k, self.vel.y * k
                        for i, f in ((2, 0.4), (1, 0.65)):
                            pygame.draw.circle(surf, self.color, (int(x - vx * i), int(y - vy * i)),
                                               max(1, int(self.size * f)))
                pygame.draw.circle(surf, (40, 0, 20), (int(x), int(y)), self.size + 2)
                pygame.draw.circle(surf, self.color, (int(x), int(y)), self.size)
                pygame.draw.circle(surf, (255, 235, 245), (int(x - 1), int(y - 1)), max(1, self.size // 2 - 1))


# ============================================================================ pickups
# ---------------------------------------------------------------- pickup shapes (they must never look like a bullet)
_COIN_DARK, _COIN_EDGE = (120, 80, 0), (210, 150, 20)


def _draw_coin(surf, x, y, t, pile=False):
    r = 9 if pile else 8
    w = max(3, int(abs(math.cos(t * 3)) * r))
    for dx, dy in ((-6, 4), (6, 4), (0, -2)) if pile else ((0, 0),):
        rr = pygame.Rect(0, 0, w * 2, r * 2)
        rr.center = (x + dx, y + dy)
        pygame.draw.ellipse(surf, _COIN_DARK, rr.inflate(4, 4))
        pygame.draw.ellipse(surf, GOLD, rr)
        if w > 5:
            pygame.draw.ellipse(surf, _COIN_EDGE, rr.inflate(-int(w * 0.9), -int(r * 0.9)), 2)
        pygame.draw.line(surf, (255, 250, 220), (rr.left + w // 2, rr.top + 3), (rr.left + w // 2, rr.bottom - 5), 2)


def _draw_heart(surf, x, y, col=(255, 90, 140)):
    dark = (90, 20, 40)
    pygame.draw.circle(surf, dark, (x - 5, y - 3), 7)
    pygame.draw.circle(surf, dark, (x + 5, y - 3), 7)
    pygame.draw.polygon(surf, dark, [(x - 12, y - 1), (x + 12, y - 1), (x, y + 12)])
    pygame.draw.circle(surf, col, (x - 5, y - 3), 5)
    pygame.draw.circle(surf, col, (x + 5, y - 3), 5)
    pygame.draw.polygon(surf, col, [(x - 10, y - 1), (x + 10, y - 1), (x, y + 10)])
    pygame.draw.circle(surf, (255, 220, 230), (x - 6, y - 5), 2)


def _draw_shield(surf, x, y):
    pts = [(x - 10, y - 10), (x + 10, y - 10), (x + 10, y + 1), (x, y + 12), (x - 10, y + 1)]
    pygame.draw.polygon(surf, (20, 40, 90), [(px + (1 if px > x else -1), py + (1 if py > y else -1)) for px, py in pts])
    pygame.draw.polygon(surf, (90, 160, 255), pts)
    pygame.draw.polygon(surf, (220, 240, 255), pts, 2)
    pygame.draw.line(surf, WHITE, (x, y - 6), (x, y + 6), 2)


def _draw_key(surf, x, y):
    pygame.draw.circle(surf, _COIN_DARK, (x - 7, y), 8)
    pygame.draw.circle(surf, GOLD, (x - 7, y), 6)
    pygame.draw.circle(surf, (52, 46, 70), (x - 7, y), 2)
    pygame.draw.rect(surf, _COIN_DARK, (x - 3, y - 3, 18, 6))
    pygame.draw.rect(surf, GOLD, (x - 2, y - 2, 16, 4))
    pygame.draw.rect(surf, GOLD, (x + 9, y, 3, 6))
    pygame.draw.rect(surf, GOLD, (x + 4, y, 3, 5))


class Pickup:
    def __init__(self, pos, kind, value=1, vel=None):
        self.pos = V(pos)
        self.kind = kind
        self.value = value
        self.vel = V(vel) if vel is not None else vec_from_angle(random.uniform(0, math.tau), random.uniform(80, 220))
        self.t = 0.0
        self.alive = True
        self.radius = 12

    def update(self, dt, run):
        self.t += dt
        self.vel *= max(0.0, 1 - 5 * dt)
        p = run.nearest_player(self.pos)
        if p is not None:
            d = p.pos - self.pos
            dist = d.length()
            magnet = 150 if self.kind in ("coin", "orb", "essence", "xp") else 70
            if run.room.cleared and self.kind in ("coin", "essence", "xp"):
                magnet = 2000
            if self.t > 0.35 and 1 < dist < magnet:
                self.vel += d.normalize() * 1800 * dt
                self.vel *= 0.9
        self.pos += self.vel * dt
        self.pos.x = max(ROOM.left + 10, min(ROOM.right - 10, self.pos.x))
        self.pos.y = max(ROOM.top + 10, min(ROOM.bottom - 10, self.pos.y))
        if p is not None and self.t > 0.25 and p.pos.distance_to(self.pos) < p.radius + self.radius:
            if run.collect(self, p):
                self.alive = False

    def draw(self, surf, off, assets):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1] + math.sin(self.t * 5) * 3)
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 9, int(self.pos.y + off[1]) + 8, 18, 6))
        k = self.kind
        if k == "coin":  # a spinning coin (a little pile when it is worth more) - never a plain dot like a bullet
            _draw_coin(surf, x, y, self.t, self.value >= 5)
        elif k == "heart":
            img = assets.token("StreurPack1/Cinnamon Rolls", 30)
            surf.blit(img, img.get_rect(center=(x, y)))
        elif k == "orb":  # healing orb: a little heart
            _draw_heart(surf, x, y)
        elif k == "key":
            _draw_key(surf, x, y)
        elif k == "blank":  # a shield badge
            _draw_shield(surf, x, y)
        elif k == "ammo":
            r = pygame.Rect(0, 0, 22, 14)
            r.center = (x, y)
            pygame.draw.rect(surf, (40, 90, 40), r, border_radius=3)
            pygame.draw.rect(surf, (140, 230, 140), r, 2, border_radius=3)
        elif k == "essence":
            img = assets.token("DPack1/David van Essence", 30)
            surf.blit(img, img.get_rect(center=(x, y)))
        elif k == "xp":  # a glowing study guide
            glow = 0.5 + 0.5 * math.sin(self.t * 6)
            pygame.draw.circle(surf, (60, 140, 190), (x, y), int(15 + 3 * glow), 2)
            r = pygame.Rect(0, 0, 18, 22)
            r.center = (x, y)
            pygame.draw.rect(surf, (40, 110, 170), r, border_radius=3)
            pygame.draw.rect(surf, (150, 230, 255), r, 2, border_radius=3)
            pygame.draw.line(surf, (230, 250, 255), (x - 4, y - 4), (x + 4, y - 4), 2)
            pygame.draw.line(surf, (230, 250, 255), (x - 4, y + 1), (x + 4, y + 1), 2)


# ============================================================================ hazards
_FLAME = {}
_GLOW = {}


def _flame_frame(h, frame, col):
    """One flame tongue, h px tall, in animation frame 0..7 (it sways and stretches): a dark-red outer flame, the
    hazard's colour, then a yellow-white core. Cached: hundreds of fires cost one blit per tongue."""
    key = (h, frame, col)
    img = _FLAME.get(key)
    if img is not None:
        return img
    w = max(6, int(h * 0.62))
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    ph = frame / 8 * math.tau
    sway = math.sin(ph) * w * 0.18
    stretch = 0.86 + 0.14 * math.sin(ph * 2 + 1)
    outer = (max(0, col[0] - 60), max(0, col[1] - 90), max(0, col[2] - 30))
    core = (255, 244, 190)
    for scale, c, a in ((1.0, outer, 150), (0.72, col, 215), (0.42, core, 235)):
        r = w * 0.5 * scale
        cx, base = w / 2, h - 1 - r * 0.15
        tip = (cx + sway * scale, h - 1 - (h - 2) * stretch * scale)
        pts = [tip]
        for i in range(13):  # the round bottom of the teardrop
            t = math.pi * (1.0 + i / 12)
            pts.append((cx + math.cos(t) * r * -1, base - r + math.sin(t) * -r))
        pygame.draw.polygon(s, (*c, a), pts)
    _FLAME[key] = s
    return s


def _fire_glow(rad, col):
    """The scorched, glowing ground under a fire (an ellipse, darker at the edge)."""
    key = (rad, col)
    img = _GLOW.get(key)
    if img is None:
        img = pygame.Surface((rad * 2, int(rad * 1.3)), pygame.SRCALPHA)
        r = img.get_rect()
        pygame.draw.ellipse(img, (40, 10, 5, 110), r)
        pygame.draw.ellipse(img, (*col, 70), r.inflate(-rad * 0.35, -rad * 0.25))
        pygame.draw.ellipse(img, (255, 220, 140, 60), r.inflate(-rad * 1.1, -rad * 0.75))
        _GLOW[key] = img
    return img


def draw_fire(h, surf, x, y):
    """A fire hazard: the glow, a few flickering tongues spread over it and embers floating up. Every fire gets its
    own layout and timing (made the first time it is drawn, so a co-op client's copy has one too)."""
    lay = getattr(h, "_flames", None)
    if lay is None:
        rng = random.Random(id(h))
        n = max(3, min(9, int(h.radius / 9)))
        lay = []
        for i in range(n):
            a = rng.uniform(0, math.tau)
            d = rng.uniform(0, 0.62) ** 0.7
            lay.append((math.cos(a) * d * h.radius, math.sin(a) * d * h.radius * 0.6, rng.uniform(0.6, 1.0),
                        rng.uniform(0, 8), rng.uniform(9, 14)))
        lay.sort(key=lambda f: f[1])  # back to front
        h._flames = lay
    k = min(1.0, h.life / 0.5) if h.life < 0.5 else 1.0  # dying fires sink down
    col = tuple(int(c) // 8 * 8 for c in h.color)
    rad = max(4, int(h.radius) // 4 * 4)
    glow = _fire_glow(rad, col)
    surf.blit(glow, glow.get_rect(center=(x, y)))
    now = pygame.time.get_ticks() / 1000.0
    for ox, oy, hs, ph, fps in lay:
        fh = int(h.radius * 1.05 * hs * k) // 3 * 3
        if fh < 6:
            continue
        img = _flame_frame(fh, int(now * fps + ph) % 8, col)
        surf.blit(img, img.get_rect(midbottom=(int(x + ox), int(y + oy + 4))))
    for i in range(3):  # embers drifting up
        t = (now * 0.9 + i * 0.33 + lay[0][3]) % 1.0
        ex = x + math.sin(now * 3 + i * 2.1) * h.radius * 0.4
        ey = y - t * h.radius * 1.6
        pygame.draw.circle(surf, (255, 200 - int(120 * t), 80), (int(ex), int(ey)), 2 if t < 0.6 else 1)


class Hazard:
    """Ground effect. side 'enemy' hurts players, 'player' hurts enemies."""
    grow = 0.0  # px/s radius growth (clouds)

    def __init__(self, pos, radius, dps, life, side, kind="fire", color=(255, 120, 40), fuse=0.0, burst=0,
                 src=None):
        self.src = src
        self.by = runlog.label(runlog.SOURCE) if side == "enemy" else None
        self.pos = V(pos)
        self.radius = radius
        self.dps = dps
        self.life = self.max_life = life
        self.side = side
        self.kind = kind
        self.color = color
        self.fuse = fuse
        self.burst = burst
        self.tick = 0.0
        self.alive = True

    def update(self, dt, run):
        if self.kind in ("bomb", "pipe"):
            self.fuse -= dt
            if self.fuse <= 0:
                self.alive = False
                if self.kind == "pipe":  # an organ pipe (The Ball Room's Organist)
                    from .ballroom_enemies import pipe_blast
                    pipe_blast(self, run)
                else:
                    run.explode(self.pos, self.radius, self.burst, self.side, self.color, src=self.src)
            return
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return
        if self.grow:
            self.radius += self.grow * dt
        self.tick -= dt
        if self.tick <= 0:
            self.tick = 0.25
            dmg = self.dps * 0.25
            if self.side == "enemy":
                for p in run.alive_players():
                    if p.pos.distance_to(self.pos) < self.radius + p.radius * 0.5:
                        p.hurt(dmg, run, soft=True)
                        if self.kind == "frost":
                            p.chill_t = 1.5
            else:
                for e in run.enemies:
                    if e.active and e.pos.distance_to(self.pos) < self.radius + e.radius * 0.6:
                        if dmg > 0:  # a pure chill field (the Grenade's Sticky card) deals nothing
                            run.damage_enemy(e, dmg, color=self.color, proc=0.0, quiet=True, src=self.src)
                        if self.kind == "frost":
                            e.chill_t = max(e.chill_t, 1.5)

    def draw(self, surf, off):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1])
        if self.kind == "pipe":
            from .ballroom_enemies import draw_pipe_hazard
            draw_pipe_hazard(self, surf, off)
            return
        if self.kind == "bomb":
            blink = int(self.fuse * 12) % 2 == 0
            pygame.draw.circle(surf, (60, 40, 0), (x, y), 12)
            pygame.draw.circle(surf, GOLD if blink else (255, 90, 40), (x, y), 9)
            pygame.draw.circle(surf, (255, 120, 60), (x, y), int(self.radius), 1)
            return
        if self.kind == "fire":
            draw_fire(self, surf, x, y)
            return
        k = min(1.0, self.life / 0.4) if self.life < 0.4 else 1.0
        rad = max(2, int(self.radius * (0.85 + 0.15 * math.sin(self.life * 9))))
        s = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
        pygame.draw.circle(s, (*self.color, int(110 * k)), (rad + 1, rad + 1), rad)
        pygame.draw.circle(s, (*self.color, int(200 * k)), (rad + 1, rad + 1), max(2, rad // 2))
        surf.blit(s, (x - rad - 1, y - rad - 1))


class Beam:
    """Rotating or static line attack. Telegraph phase deals no damage."""

    def __init__(self, origin, angle, length, width, dmg, life, side, telegraph=0.7, rot=0.0, follow=None,
                 color=(255, 60, 90), once=False, src=None, mark=0.0, proc=1.0, walls=True, pivot=0.0):
        self.src = src
        # walls: the laser stops at walls (a0..a1 is the part of it in the open). pivot: how far along it the point
        # that matters is (a laser that sweeps across a room from outside it): it is cut both ways from there.
        self.walls = walls
        self.pivot = pivot
        self.a0, self.a1 = 0.0, length
        self.mark = mark  # Marked card: enemies it hits take this x damage from everything for a few seconds
        self.proc = proc
        self.by = runlog.label(runlog.SOURCE) if side == "enemy" else None
        self.origin = V(origin)
        self.angle = angle
        self.length = length
        self.width = width
        self.dmg = dmg
        self.life = life
        self.side = side
        self.telegraph = telegraph
        self.rot = rot
        self.follow = follow
        self.color = color
        self.once = once
        self.hit = set()
        self.alive = True

    def end(self):
        if not getattr(self, "walls", True):  # (through walls: always its full, current length)
            return self.origin + vec_from_angle(self.angle, self.length)
        return self.origin + vec_from_angle(self.angle, getattr(self, "a1", self.length))

    def start(self):
        a0 = getattr(self, "a0", 0.0) if getattr(self, "walls", True) else 0.0
        return self.origin + vec_from_angle(self.angle, a0) if a0 else V(self.origin)

    def clip(self, run):
        """Cut the laser at the walls (a0..a1: the part in the open)."""
        lv = getattr(run, "level", None)
        if not self.walls or lv is None or not hasattr(lv, "beam_span"):
            self.a0, self.a1 = 0.0, self.length
            return
        if self.pivot:
            p = self.origin + vec_from_angle(self.angle, self.pivot)
            fwd = lv.beam_reach(p, self.angle, self.length - self.pivot)
            back = lv.beam_reach(p, self.angle + math.pi, self.pivot)
            self.a0, self.a1 = self.pivot - back, self.pivot + fwd
        else:
            self.a0, self.a1 = lv.beam_span(self.origin, self.angle, self.length)

    def update(self, dt, run):
        if self.follow is not None:
            if getattr(self.follow, "dead", False):
                self.alive = False
                return
            self.origin = V(self.follow.pos)
        if self.telegraph > 0:
            self.telegraph -= dt
            self.clip(run)  # (the warning line shows where it will stop too)
            return
        self.life -= dt
        self.angle += self.rot * dt
        if self.life <= 0:
            self.alive = False
            return
        self.clip(run)
        a, b = self.start(), self.end()
        if self.walls and self.a1 - self.a0 < 1:
            return
        if self.walls and self.dmg > 0 and self.a1 < self.length - 1:  # it hits a wall: burns it, throws sparks
            d = vec_from_angle(self.angle, 1)
            r = max(10, self.width * 0.8)
            spot = b - d * (r * 0.2)  # on the wall's edge: half on the wall, half on the floor in front of it
            last = getattr(self, "burn_at", None)
            gap = spot.distance_to(last) if last is not None else 0.0
            if last is not None and r * 0.5 < gap < r * 6:  # a sweep: a continuous scorch line, not dots
                n = int(gap / (r * 0.45))
                for i in range(1, n + 1):
                    run.fx.burn(last.lerp(spot, i / (n + 1)), r, self.color)
            run.fx.burn(spot, r, self.color)
            self.burn_at = V(spot)
            self.spark_t = getattr(self, "spark_t", 0.0) - dt
            if self.spark_t <= 0:
                self.spark_t = 0.06
                run.fx.burst(b - d * 4, self.color, 3, 260, 0.28, 2)
            self.hiss_t = getattr(self, "hiss_t", 0.0) - dt
            if self.hiss_t <= 0:  # the wall sizzles where it burns
                self.hiss_t = 0.25
                run.sound.play("sizzle", 0.12, b)
        if self.side == "enemy":
            for p in run.alive_players():
                if point_seg_dist(p.pos, a, b) < self.width / 2 + p.radius * 0.5:
                    p.hurt(self.dmg, run)
        else:
            for e in run.enemies:
                if e.active and id(e) not in self.hit and point_seg_dist(e.pos, a, b) < self.width / 2 + e.radius:
                    self.hit.add(id(e))
                    run.damage_enemy(e, self.dmg, crit=False, color=self.color, proc=self.proc, src=self.src)
                    if self.mark and not e.dead:  # the tagging hit itself is not boosted
                        if e.marked_t <= 0:
                            run.fx.ring(e.pos, e.radius * 1.6, (255, 90, 90), 0.3)
                        e.marked_mult = max(self.mark, e.marked_mult if e.marked_t > 0 else 1.0)
                        e.marked_t = 4.0

    def visible(self):
        return not getattr(self, "walls", True) or getattr(self, "a1", 1) - getattr(self, "a0", 0) >= 1

    def flick(self):
        return 0.85 + 0.15 * math.sin(pygame.time.get_ticks() * 0.047 + self.angle * 13)

    def draw_glow(self, layer, off, origin):
        """The soft glow round the beam, drawn on a shared layer (draw_beams: one layer for every beam)."""
        if self.telegraph > 0 or not self.visible():
            return
        w = max(1, int(self.width))
        f = self.flick()
        a = self.start() + off - origin
        b = self.end() + off - origin
        pygame.draw.line(layer, (*self.color, int(55 * f)), a, b, int(w * 2.4) + 6)
        pygame.draw.line(layer, (*self.color, int(110 * f)), a, b, int(w * 1.5) + 2)

    def draw(self, surf, off, glow=True):
        if not self.visible():
            return
        from . import fx as FXM
        a = self.start() + off
        b = self.end() + off
        col = self.color
        if self.telegraph > 0:  # the warning: a thin line and a pulsing dot where it will land
            pygame.draw.line(surf, col, a, b, 2)
            if self.width > 6:
                pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.02)
                pygame.draw.circle(surf, col, (int(b.x), int(b.y)), int(3 + 3 * pulse))
            return
        w = max(1, int(self.width))
        flick = self.flick()
        if glow and FXM.GLOW:  # (on its own: its glow on a layer of its own)
            draw_beams(surf, off, [self], cores=False)
        core = max(2, int(w * (0.3 + 0.08 * flick)))
        pygame.draw.line(surf, col, a, b, w)
        pygame.draw.line(surf, WHITE, a, b, core)
        for p in (a, b):  # round ends instead of square cuts
            pygame.draw.circle(surf, col, (int(p.x), int(p.y)), max(1, w // 2))
            pygame.draw.circle(surf, WHITE, (int(p.x), int(p.y)), max(1, core // 2))
        if FXM.GLOW:  # a flare where it comes from and a hot, flickering one where it hits
            for p, k in ((a, 0.8), (b, 1.25)):
                h = FXM.halo(col, (w * 1.6 + 12) * k * flick)
                h.set_alpha(int(200 * flick))
                surf.blit(h, (p.x - h.get_width() / 2, p.y - h.get_height() / 2))
            hot = FXM.halo((255, 255, 235), (w * 0.8 + 6) * flick)
            hot.set_alpha(230)
            surf.blit(hot, (b.x - hot.get_width() / 2, b.y - hot.get_height() / 2))


_BEAM_LAYER = [None]


def draw_beams(surf, off, beams, cores=True):
    """Every beam: their glows together on one see-through layer (one blit, however many beams), then each beam."""
    from . import fx as FXM
    if FXM.GLOW and any(b.telegraph <= 0 and b.visible() for b in beams):
        sw, sh = surf.get_size()
        pad = 120
        layer = _BEAM_LAYER[0]
        if layer is None or layer.get_size() != (sw + 2 * pad, sh + 2 * pad):
            layer = _BEAM_LAYER[0] = pygame.Surface((sw + 2 * pad, sh + 2 * pad), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 0))
        origin = V(-pad, -pad)
        for b in beams:
            b.draw_glow(layer, off, origin)
        surf.blit(layer, (-pad, -pad))
    if cores:
        for b in beams:
            b.draw(surf, off, glow=False)


# ============================================================================ allies
class Turret:
    decoy = False

    def __init__(self, pos, life, dmg, src=None):
        self.src = src
        self.pos = V(pos)
        self.life = life
        self.dmg = dmg
        self.cool = 0.0
        self.alive = True

    def update(self, dt, run):
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            run.fx.burst(self.pos, (180, 180, 200), 12, 160)
            return
        self.cool -= dt
        if self.cool <= 0:
            e = run.nearest_enemy(self.pos, 700)
            if e is not None:
                self.cool = 0.22
                ang = angle_to(self.pos, e.pos)
                run.bullets.append(Bullet(self.pos, vec_from_angle(ang, 900), self.dmg, "player",
                                          (150, 255, 255), 5, 800, proc=0.5, src=self.src))
                run.sound.play("shoot", 0.08, self.pos)

    def draw(self, surf, off, assets):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1])
        pygame.draw.circle(surf, (40, 50, 60), (x, y), 16)
        pygame.draw.circle(surf, (150, 255, 255), (x, y), 16, 3)
        pygame.draw.circle(surf, (150, 255, 255), (x, y), 5)
        pygame.draw.arc(surf, (255, 255, 255), (x - 20, y - 20, 40, 40), 0, math.tau * max(0, self.life) / 9.0, 2)


class MedStation:
    """David's Med Station: pulses a little healing to everyone standing in its ring."""
    decoy = False
    radius = 170
    heal_frac = 0.01
    every = 0.5
    cool = 0.0
    max_life = 8.0  # clients build stations without __init__ (netsync): the ring arc needs this

    def __init__(self, pos, life=8.0, radius=170, heal_frac=0.01, every=0.5, defib=0.0, src=None):
        self.src = src
        self.pos = V(pos)
        self.life = self.max_life = life
        self.defib = defib  # Defibrillator card: a downed player in the ring revives alone at this share of normal speed
        self.radius = radius
        self.heal_frac = heal_frac
        self.every = every
        self.cool = 0.0
        self.alive = True

    def update(self, dt, run):
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            run.fx.burst(self.pos, (120, 255, 150), 12, 160)
            return
        if self.defib:
            from .player import REVIVE_TIME
            for p in run.players:
                if p is not self.src and p.downed and not p.dead and run.here(p) and p.pos.distance_to(self.pos) <= self.radius:
                    # several stations add up, but never past the normal revive speed (1.0) in one frame
                    t, used = getattr(p, "defib_used", (None, 0.0))
                    used = used if t == run.time else 0.0
                    add = min(self.defib, 1.0 - used)
                    if add <= 0:
                        continue
                    p.defib_used = (run.time, used + add)
                    p.revive_t += dt * add
                    if p.revive_t >= REVIVE_TIME:
                        run.finish_revive(p, [self.src] if self.src is not None else [p])
        self.cool -= dt
        if self.cool <= 0:
            self.cool += self.every
            for p in run.alive_players():
                if p.pos.distance_to(self.pos) <= self.radius:
                    p.heal(p.max_hp * self.heal_frac, run, quiet=True)
            run.fx.ring(self.pos, self.radius, (120, 255, 150), 0.3)

    def draw(self, surf, off, assets):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1])
        pygame.draw.circle(surf, (120, 255, 150), (x, y), int(self.radius), 2)
        pygame.draw.circle(surf, (30, 60, 40), (x, y), 16)
        pygame.draw.circle(surf, (120, 255, 150), (x, y), 16, 3)
        pygame.draw.rect(surf, (120, 255, 150), (x - 3, y - 10, 6, 20))
        pygame.draw.rect(surf, (120, 255, 150), (x - 10, y - 3, 20, 6))
        pygame.draw.arc(surf, (255, 255, 255), (x - 20, y - 20, 40, 40), 0, math.tau * max(0, self.life) / self.max_life, 2)


class Decoy:
    decoy = True

    def __init__(self, pos, dmg, sprite, src=None):
        self.src = src
        self.pos = V(pos)
        self.life = 3.0
        self.dmg = dmg
        self.sprite = sprite
        self.alive = True

    def update(self, dt, run):
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            run.explode(self.pos, 130, self.dmg, "player", (200, 90, 255), src=self.src)

    def draw(self, surf, off, assets):
        img = assets.get(self.sprite, 60, variant="tint", tint=(200, 90, 255))
        img.set_alpha(150)
        surf.blit(img, img.get_rect(midbottom=(self.pos.x + off[0], self.pos.y + off[1] + 20)))
        img.set_alpha(255)


# ============================================================================ interactables
class Interactable:
    radius = 26
    solid = True

    def __init__(self, pos):
        self.pos = V(pos)
        self.alive = True
        self.t = 0.0

    def prompt(self, run, player):
        return ""

    def interact(self, run, player):
        pass

    def update(self, dt, run):
        self.t += dt

    def draw(self, surf, off, assets):
        pass


def roll_rarity(run, bias=0.0, player=None):
    player = player or run.players[0]
    luck = player.stats["luck"]
    r = random.random()
    for _ in range(int(max(0, luck))):
        r = max(r, random.random() * 0.92)  # luck helps, but a legendary stays rare
    r += bias
    if r > 0.985:
        return "legendary"
    if r > 0.78:
        return "uncommon"
    return "common"


def random_item(rarity, run=None):
    """An item of that rarity. Given the run: one nobody holds yet and that isn't already on offer in this room
    (copies only turn up once a rarity's whole pool has been handed out)."""
    pool = C.ITEM_POOLS[rarity]
    if run is not None:
        taken = {i for p in run.players for i in p.items}
        taken |= {getattr(it, "ident", None) for it in getattr(getattr(run, "room", None), "interactables", ())}
        fresh = [i for i in pool if i not in taken]
        if fresh:
            return random.choice(fresh)
    return random.choice(pool)


def draw_item_icon(surf, assets, item_id, center, size=40, kind="item"):
    """Procedural icon: rarity-coloured badge with initials (or a sprite for some items)."""
    if kind == "weapon":
        from .guns import gun_image
        col = C.WEAPONS[item_id]["color"]
        r = pygame.Rect(0, 0, int(size * 1.5), int(size * 0.8))
        r.center = center
        pygame.draw.rect(surf, (20, 18, 28), r.inflate(6, 6), border_radius=8)
        pygame.draw.rect(surf, tuple(int(c * 0.3) for c in col), r, border_radius=8)
        pygame.draw.rect(surf, col, r, 2, border_radius=8)
        img = gun_image(item_id, int(size * 1.35))
        surf.blit(img, img.get_rect(center=r.center))
        return
    d = C.ITEMS.get(item_id) or C.ACTIVES.get(item_id)
    col = RARITY_COL[d["rarity"]]
    r = pygame.Rect(0, 0, size, size)
    r.center = center
    pygame.draw.rect(surf, (20, 18, 28), r.inflate(6, 6), border_radius=8)
    pygame.draw.rect(surf, tuple(int(c * 0.35) for c in col), r, border_radius=8)
    pygame.draw.rect(surf, col, r, 3, border_radius=8)
    if d.get("icon"):
        img = assets.token(d["icon"], int(size * 0.85))
        surf.blit(img, img.get_rect(center=r.center))
    else:
        from .i18n import tr, has_cjk
        name = tr(d["name"])
        if has_cjk(name):  # Chinese: the first two characters of the name
            txt = name[:2]
            f = assets.font(int(size * 0.5), True)
        else:
            words = d["name"].replace("'", "").split()
            txt = "".join(w[0] for w in words[:2]).upper()
            f = assets.font(int(size * 0.62), True)
        draw_text(surf, f, txt, r.center, col, anchor="center")


def _mini_pickup(surf, kind, center, assets):
    p = Pickup.__new__(Pickup)
    p.pos, p.kind, p.value, p.t = V(0, 0), kind, 1, 0.0
    p.draw(surf, center, assets)


class Pedestal(Interactable):
    """Holds an item / active / weapon. Optional price and choice group (one pick per player)."""
    solid = False

    def __init__(self, pos, kind, ident, price=0, group=None):
        super().__init__(pos)
        self.kind = kind  # "item" | "active" | "weapon" | "heal" | "key" | "blank" | "ammo"
        self.ident = ident
        self.price = price
        self.free = False  # a priced good the Golden Ledger made free: shows FREE
        self.group = group

    def name(self):
        if self.kind == "item":
            return C.ITEMS[self.ident]["name"]
        if self.kind == "active":
            return C.ACTIVES[self.ident]["name"]
        if self.kind == "weapon":
            return C.WEAPONS[self.ident]["name"]
        return {"heal": "Cinnamon Roll (+35% HP)", "key": "Key", "blank": "Blank", "ammo": "Ammo Crate"}[self.kind]

    def desc(self):
        if self.kind == "item":
            return C.ITEMS[self.ident]["desc"]
        if self.kind == "active":
            return C.ACTIVES[self.ident]["desc"]
        if self.kind == "weapon":
            w = C.WEAPONS[self.ident]
            return f"{w['dmg']:g} dmg  mag {w['mag']}  ammo {w['ammo'] or 'inf'}"
        return ""

    def prompt(self, run, player):
        if self.group is not None and player.pid in run.room.group_claims.get(self.group, ()):
            return "You already took one - the rest is for your team"
        price = run.price(self.price, player) if self.price else 0
        p = f"[E] {self.name()}"
        if self.kind == "weapon" and player.melee_only():  # a blade-carrier melts guns down
            p = f"[E] {self.name()} → Scrap Steel"
        if price:
            p += f"  -  ${price}"
        return p

    def interact(self, run, player):
        claims = None
        if self.group is not None:
            claims = run.room.group_claims.setdefault(self.group, set())
            if player.pid in claims:
                run.toast("You already took one!", (255, 160, 120), player)
                return
        price = run.price(self.price, player) if self.price else 0
        if price and player.gold < price:
            run.toast("Not enough gold!", (255, 120, 120), player)
            run.sound.play("hurt", pos=player.pos)
            return
        player.gold -= price
        if self.kind == "item":
            run.give_item(self.ident, player)
        elif self.kind == "active":
            run.give_active(self.ident, self.pos, player)
        elif self.kind == "weapon":
            run.give_weapon(self.ident, self.pos, player)
        elif self.kind == "heal":
            player.heal(player.max_hp * 0.35, run)
            run.sound.play("pickup", pos=player.pos)
        elif self.kind == "key":
            player.keys += 1
            run.sound.play("pickup", pos=player.pos)
        elif self.kind == "blank":
            player.blanks += 1
            run.sound.play("pickup", pos=player.pos)
        elif self.kind == "ammo":
            player.refill_ammo(1.0)
            run.sound.play("reload", pos=player.pos)
        self.alive = False
        if claims is not None:
            claims.add(player.pid)
            if len(claims) >= len(run.players):
                for o in run.room.interactables:
                    if o is not self and getattr(o, "group", None) == self.group and o.alive:
                        o.alive = False
                        run.fx.burst(o.pos, (200, 200, 255), 14, 160)

    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        base = pygame.Rect(0, 0, 54, 22)
        base.midtop = (x, y + 6)
        pygame.draw.rect(surf, (70, 64, 90), base, border_radius=4)
        pygame.draw.rect(surf, (120, 110, 150), base, 2, border_radius=4)
        bob = math.sin(self.t * 3) * 4
        cy = y - 18 + bob
        if self.kind in ("item", "active", "weapon"):
            draw_item_icon(surf, assets, self.ident, (x, cy), 40, "weapon" if self.kind == "weapon" else "item")
        else:
            _mini_pickup(surf, {"heal": "heart", "key": "key", "blank": "blank", "ammo": "ammo"}[self.kind],
                         (x, cy), assets)
        if self.price:
            draw_text(surf, assets.font(22, True), f"${shown_price(self.price)}", (x, y + 34), GOLD, anchor="midtop")
        elif self.free:
            draw_text(surf, assets.font(22, True), "FREE", (x, y + 34), GREEN, anchor="midtop")


class Chest(Interactable):
    def __init__(self, pos, tier="small", cost_gold=0, cost_key=0):
        super().__init__(pos)
        self.tier = tier  # small | large | legendary
        self.cost_gold = cost_gold
        self.cost_key = cost_key

    def prompt(self, run, player):
        if self.cost_key:
            return f"[E] Open locked chest (key x{self.cost_key})"
        if self.cost_gold:
            return f"[E] Open chest  -  ${run.price(self.cost_gold, player)}"
        return "[E] Open chest"

    def interact(self, run, player):
        p = player
        if self.cost_key:
            if p.keys < self.cost_key:
                run.toast("Need a key!", (255, 120, 120), p)
                return
            p.keys -= self.cost_key
        elif self.cost_gold:
            price = run.price(self.cost_gold, p)
            if p.gold < price:
                run.toast("Not enough gold!", (255, 120, 120), p)
                return
            p.gold -= price
        self.alive = False
        big = self.tier != "small"
        # items come from levels now: a chest holds XP and coins, sometimes a heart or an active item
        if random.random() < (0.25 if big else 0.12):
            run.room.interactables.append(Pedestal(self.pos, "active", random.choice(list(C.ACTIVES))))
        run.room.pickups.append(run.make_pickup(self.pos, "xp", C.XP_SHARE["chest"] * (1.6 if big else 1.0)))
        for _ in range(3 + run.floor_idx + (3 if big else 0)):
            run.room.pickups.append(run.make_pickup(self.pos, "coin", 5))
        if random.random() < 0.3:
            run.room.pickups.append(run.make_pickup(self.pos, "heart"))
        run.fx.burst(self.pos, RARITY_COL["uncommon" if big else "common"], 26, 260)
        run.sound.play("item", pos=self.pos)
        run.quest_event("chest")
        run.on_chest_open(self.pos, p)

    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        col = {"small": (150, 100, 50), "large": (90, 140, 80), "legendary": (200, 60, 60)}[self.tier]
        if self.cost_key:
            col = (200, 170, 60)
        r = pygame.Rect(0, 0, 48, 34)
        r.center = (x, y)
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 26, y + 12, 52, 10))
        pygame.draw.rect(surf, tuple(c // 2 for c in col), r.inflate(4, 4), border_radius=5)
        pygame.draw.rect(surf, col, r, border_radius=5)
        pygame.draw.line(surf, tuple(c // 2 for c in col), (r.left, r.top + 12), (r.right, r.top + 12), 3)
        pygame.draw.rect(surf, GOLD, (x - 5, r.top + 8, 10, 10), border_radius=2)
        if self.cost_gold:
            draw_text(surf, assets.font(22, True), f"${shown_price(self.cost_gold)}", (x, y + 22), GOLD, anchor="midtop")


class Shrine(Interactable):
    """Slot machine shrine of chance."""

    def __init__(self, pos):
        super().__init__(pos)
        self.cost = 15
        self.wins = 0
        self.spin = 0.0
        self.radius = 34
        self.user = None

    def prompt(self, run, player):
        if self.wins >= 1:
            return "The slots are broken."
        return f"[E] Pull the lever  -  ${run.price(self.cost, player)}  (chance for an item)"

    def interact(self, run, player):
        if self.wins >= 1 or self.spin > 0:
            return
        price = run.price(self.cost, player)
        if player.gold < price:
            run.toast("Not enough gold!", (255, 120, 120), player)
            return
        player.gold -= price
        self.user = player
        self.cost = int(self.cost * 1.45) + 2
        self.spin = 0.6
        run.sound.play("slots", pos=self.pos)

    def update(self, dt, run):
        super().update(dt, run)
        if self.spin > 0:
            self.spin -= dt
            if self.spin <= 0:
                user = self.user or run.players[0]
                if roll(0.3, user.stats["luck"]):  # was 0.42: upgrades are harder to get
                    self.wins += 1
                    run.emit("jackpot", user)
                    if random.random() < 0.5:  # XP for everyone, or a shower of coins
                        run.room.pickups.append(run.make_pickup(self.pos + V(random.choice([-90, 90]), 50), "xp",
                                                                C.XP_SHARE["slots"]))
                    else:
                        for _ in range(8 + 2 * run.floor_idx):
                            run.room.pickups.append(run.make_pickup(self.pos + V(0, 50), "coin", 5))
                    run.toast(f"{user.name} hit the JACKPOT!", GOLD)
                    run.fx.burst(self.pos, GOLD, 40, 300)
                    run.sound.play("item", pos=self.pos)
                else:
                    run.toast("Nothing...", (200, 200, 200), user)
                    run.fx.text(self.pos - V(0, 60), "BUST", (200, 200, 200), 28)

    def draw(self, surf, off, assets):
        img = assets.get("StreurPack1/Slots", 110)
        if self.spin > 0:
            off = (off[0] + random.uniform(-3, 3), off[1])
        surf.blit(img, img.get_rect(midbottom=(self.pos.x + off[0], self.pos.y + off[1] + 30)))


class Portal(Interactable):
    radius = 40
    solid = False

    def prompt(self, run, player):
        return f"[E] {run.portal_label()}"

    def interact(self, run, player):
        run.next_floor()

    def draw(self, surf, off, assets):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1])
        for i in range(5):
            r = 46 - i * 8 + int(math.sin(self.t * 4 + i) * 3)
            col = (80 + i * 30, 40 + i * 20, 160 + i * 18)
            pygame.draw.circle(surf, col, (x, y), max(4, r), 0 if i == 4 else 4)


class Shopkeeper(Interactable):
    """The Blackjack Dealer. Shoot him enough and he stops dealing fairly."""
    radius = 34

    LINES = ["Place your bets.", "House always wins, kid.", "No refunds.", "Feeling lucky?",
             "Don't even think about it."]

    def __init__(self, pos):
        super().__init__(pos)
        self.anger = 0
        self.say = random.choice(self.LINES)
        self.say_t = 0.0
        self.flash = 0.0

    def prompt(self, run, player):
        return "[E] Talk to the Dealer"

    def interact(self, run, player):
        self.say = random.choice(self.LINES)
        self.say_t = 2.5

    def update(self, dt, run):
        super().update(dt, run)
        self.say_t -= dt
        self.flash -= dt

    def on_shot(self, run):
        from . import events as EV
        if EV.powered_off(run):  # (no fight with him in the Blackout: he just waits in the dark)
            return
        self.anger += 1
        self.flash = 0.1
        warn = ["Hey!", "Watch it.", "Last warning.", "...", "YOU'RE DONE."]
        self.say = warn[min(len(warn) - 1, self.anger - 1)]
        self.say_t = 1.5
        if self.anger >= 6:
            self.alive = False
            run.start_dealer_fight(self.pos)

    def draw(self, surf, off, assets):
        img = assets.get("Random shit/Blackjack Dealer", 120, variant="flash" if self.flash > 0 else None)
        pos = (self.pos.x + off[0], self.pos.y + off[1] + 40)
        surf.blit(img, img.get_rect(midbottom=pos))
        if self.say_t > 0:
            f = assets.font(24, True)
            t = f.render(self.say, True, (20, 20, 20))
            box = t.get_rect(midbottom=(pos[0], pos[1] - 128)).inflate(16, 10)
            pygame.draw.rect(surf, (250, 250, 240), box, border_radius=8)
            surf.blit(t, t.get_rect(center=box.center))


class BoonOrb(Interactable):
    """A god's blessing. In co-op every player may claim it once."""
    solid = False
    radius = 30

    def __init__(self, pos, god):
        super().__init__(pos)
        self.god = god
        self.claimed = []

    def prompt(self, run, player):
        if player.pid in self.claimed:
            return "You already have this blessing"
        return f"[E] Accept the blessing of {C.GODS[self.god]['name']}"

    def interact(self, run, player):
        if player.pid in self.claimed or player.downed:
            return
        self.claimed.append(player.pid)
        if len(self.claimed) >= len(run.players):
            self.alive = False
        run.open_boon_choice(self.god, player)

    def draw(self, surf, off, assets):
        g = C.GODS[self.god]
        x, y = self.pos.x + off[0], self.pos.y + off[1] + math.sin(self.t * 3) * 6
        for i in range(3):
            pygame.draw.circle(surf, g["color"], (int(x), int(y)), 34 + i * 6 + int(math.sin(self.t * 5 + i) * 3), 2)
        img = assets.token(g["sprite"], 62)
        surf.blit(img, img.get_rect(center=(x, y)))
        if self.claimed:
            draw_text(surf, assets.font(20, True), f"{len(self.claimed)} blessed", (x, y + 44), g["color"], "midtop")


class Altar(Interactable):
    """Sacrifice room: pay in blood (a share of your max HP, never lethal) for an item, twice at most."""

    def __init__(self, pos):
        super().__init__(pos)
        self.radius = 36
        self.cost = 30  # % of max HP
        self.wins = 0

    def prompt(self, run, player):
        if self.wins >= 2:
            return "The altar is sated."
        return f"[E] Sacrifice {self.cost}% of your max HP for an item"

    def interact(self, run, player):
        if self.wins >= 2:
            return
        dmg = player.max_hp * self.cost / 100
        if player.hp <= dmg + 1:
            run.toast("Not enough blood...", (255, 120, 120), player)
            return
        player.hp -= dmg
        player.flash = 0.3
        self.wins += 1
        self.cost += 10
        run.room.pickups.append(run.make_pickup(self.pos + V(-110 if self.wins == 1 else 110, 50), "xp",
                                                C.XP_SHARE["altar"]))
        run.fx.burst(self.pos, (220, 30, 50), 36, 280)
        run.fx.text(player.pos - V(0, 70), f"-{int(dmg)} HP", (255, 80, 90), 26)
        run.sound.play("hurt", pos=self.pos)
        run.sound.play("item", pos=self.pos)

    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        sated = self.wins >= 2
        glow = pygame.Surface((160, 110), pygame.SRCALPHA)
        a = 30 if sated else int(60 + 30 * math.sin(self.t * 3))
        pygame.draw.ellipse(glow, (200, 20, 40, a), glow.get_rect())
        surf.blit(glow, glow.get_rect(center=(x, y + 10)))
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 50, y + 16, 100, 18))
        body = pygame.Rect(0, 0, 92, 44)
        body.center = (x, y + 8)
        pygame.draw.rect(surf, (70, 64, 72), body, border_radius=4)
        top = pygame.Rect(0, 0, 104, 16)
        top.midbottom = (x, body.top + 4)
        pygame.draw.rect(surf, (110, 102, 112), top, border_radius=3)
        pygame.draw.rect(surf, (40, 34, 42), body, 2, border_radius=4)
        rune = (90, 20, 30) if sated else (230, 40, 60)
        pygame.draw.polygon(surf, rune, [(x, body.top + 10), (x + 9, body.centery + 4), (x, body.bottom - 6),
                                         (x - 9, body.centery + 4)], 2)
        for dx in (-40, 40):  # candles
            pygame.draw.rect(surf, (230, 220, 200), (x + dx - 3, top.top - 16, 6, 16))
            if not sated:
                pygame.draw.ellipse(surf, (255, 160, 60), (x + dx - 4, top.top - 27 + math.sin(self.t * 9 + dx) * 1.5,
                                                           8, 12))
        if not sated:
            pygame.draw.circle(surf, (140, 0, 20), (int(x), int(top.top - 2)), 7)  # the offering bowl


class Fountain(Interactable):
    """Fountain room: everyone can drink once - heals half your max HP."""

    def __init__(self, pos):
        super().__init__(pos)
        self.radius = 52
        self.claimed = []

    def prompt(self, run, player):
        if player.pid in self.claimed:
            return "You already drank."
        return "[E] Drink  (heal 50% of your max HP, once)"

    def interact(self, run, player):
        if player.pid in self.claimed:
            return
        self.claimed = list(self.claimed) + [player.pid]
        player.heal(player.max_hp * 0.5, run)
        run.fx.burst(self.pos, (120, 200, 255), 30, 220)
        run.sound.play("revive", pos=self.pos)

    def draw(self, surf, off, assets):
        x, y = self.pos.x + off[0], self.pos.y + off[1]
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 70, y - 22, 140, 64))
        pygame.draw.ellipse(surf, (150, 146, 160), (x - 66, y - 30, 132, 60))
        pygame.draw.ellipse(surf, (60, 120, 200), (x - 56, y - 24, 112, 46))
        for k in range(3):  # ripples
            r = (self.t * 18 + k * 14) % 42
            pygame.draw.ellipse(surf, (170, 220, 255), (x - r, y - 1 - r * 0.42, r * 2, r * 0.84), 1)
        pygame.draw.rect(surf, (170, 166, 180), (x - 8, y - 50, 16, 30), border_radius=4)
        pygame.draw.circle(surf, (190, 186, 200), (int(x), int(y - 52)), 11)
        for k in range(5):  # the spout
            a = self.t * 4 + k * 1.3
            pygame.draw.circle(surf, (150, 210, 255), (int(x + math.sin(a) * 10), int(y - 60 + (k * 7 + self.t * 30) % 34)), 2)


class BossAltar(Interactable):
    """In a boss / pylon / challenge room: pressed (E) with the whole team gathered round it, the room's gate shuts and
    the fight starts. kind: the zone kind (boss | pylon | challenge)."""
    radius = 34
    NEAR = 320  # every living player within this of the altar

    def __init__(self, pos, kind="boss"):
        super().__init__(pos)
        self.kind = kind

    def prompt(self, run, player):
        verb = {"pylon": "Wake the pylon", "challenge": "Start the challenge"}.get(self.kind, "Summon the boss")
        return f"[E] {verb}" + ("  (everyone gathers here)" if getattr(run, "multiplayer", False) else "")

    def interact(self, run, player):
        if hasattr(run, "activate_altar"):
            run.activate_altar(self, player)

    def draw(self, surf, off, assets):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1])
        glow = 0.5 + 0.5 * math.sin(self.t * 3)
        col = {"pylon": (255, 90, 200), "challenge": (255, 140, 60)}.get(self.kind, (230, 50, 60))
        pygame.draw.ellipse(surf, (0, 0, 0), (x - 50, y - 6, 100, 30))
        g = pygame.Surface((160, 160), pygame.SRCALPHA)
        pygame.draw.circle(g, (*col, int(40 + 50 * glow)), (80, 80), 70)
        surf.blit(g, (x - 80, y - 110))
        pygame.draw.polygon(surf, (70, 64, 80), [(x - 44, y + 10), (x + 44, y + 10), (x + 34, y - 30), (x - 34, y - 30)])
        pygame.draw.polygon(surf, (110, 104, 124), [(x - 44, y + 10), (x + 44, y + 10), (x + 34, y - 30), (x - 34, y - 30)], 3)
        pygame.draw.rect(surf, (90, 84, 100), (x - 40, y - 42, 80, 14), border_radius=4)
        pygame.draw.circle(surf, col, (x, y - 64), int(13 + 4 * glow))
        pygame.draw.circle(surf, (255, 240, 240), (x, y - 64), int(5 + 2 * glow))
        for k in range(3):  # a rune ring
            a = self.t * 1.5 + k * 2.09
            pygame.draw.circle(surf, col, (int(x + math.cos(a) * 26), int(y - 64 + math.sin(a) * 10)), 3)


class QuestBoard(Interactable):
    """The quest board with the quest giver beside it. Claims finished quests and offers new ones; never goes away.
    claim_only: it only pays out (the Ball Room's board, where nothing taken could pay out)."""
    solid = False
    radius = 44

    def __init__(self, pos, claim_only=False):
        super().__init__(pos)
        self.claim_only = bool(claim_only)

    def prompt(self, run, player):
        return "[E] Quest board"

    def interact(self, run, player):
        if player.downed:
            return
        run.quests.claim(run.players)
        offers = [list(o) for o in run.quests.offers]
        if offers and not self.claim_only and not player.boon_choice:
            player.boon_choice = run.quests.picker()
            run.sound.play("item", pos=player.pos)

    def draw(self, surf, off, assets):
        x, y = int(self.pos.x + off[0]), int(self.pos.y + off[1])
        bob = math.sin(self.t * 2.4) * 2
        wood, dark = (118, 78, 44), (70, 44, 24)
        pygame.draw.rect(surf, dark, (x - 6, y - 10, 12, 52))  # the post
        board = pygame.Rect(x - 40, y - 58, 80, 56)
        pygame.draw.rect(surf, wood, board, border_radius=4)
        pygame.draw.rect(surf, dark, board, 3, border_radius=4)
        for i, (dx, dy, c) in enumerate(((-28, -46, (240, 235, 210)), (2, -48, (240, 220, 160)),
                                         (-14, -26, (225, 235, 240)), (14, -28, (240, 235, 210)))):
            pygame.draw.rect(surf, c, (x + dx, y + dy, 20, 16))
            pygame.draw.circle(surf, (200, 50, 50), (x + dx + 10, y + dy + 2), 2)
        draw_text(surf, assets.font(22, True), "QUESTS", (x, y - 66 + bob), GOLD, "midbottom")
        img = assets.get("NPC/Quest Giver", 110)
        surf.blit(img, img.get_rect(midbottom=(x + 78, y + 44)))


INTERACTABLE_CLASSES = {c.__name__: c for c in (Pedestal, Chest, Shrine, Portal, Shopkeeper, BoonOrb, Altar,
                                                 Fountain, QuestBoard, BossAltar)}


# ---------------------------------------------------------------- Maikel's rapier (the Cyclops Blade)
_RAPIER = {}
RAPIER_PINK = (255, 120, 220)


def _rapier_base():
    """The rapier pointing right, its grip at the image centre (so rotating keeps the grip in the hand): a gold
    pommel and swept guard, a dark grip, a long needle blade with a pink fuller."""
    if "base" in _RAPIER:
        return _RAPIER["base"]
    L = 74
    s = pygame.Surface((2 * L + 8, 26), pygame.SRCALPHA)
    cx, cy = L + 4, 13
    dark, gold, gold_d = (28, 18, 32), (240, 200, 90), (150, 110, 30)
    steel, steel_l = (196, 202, 220), (245, 248, 255)
    pygame.draw.circle(s, dark, (cx - 14, cy), 5)
    pygame.draw.circle(s, gold, (cx - 14, cy), 4)                                       # pommel
    pygame.draw.rect(s, dark, (cx - 11, cy - 3, 13, 6))
    pygame.draw.rect(s, (60, 44, 70), (cx - 10, cy - 2, 11, 4))                         # grip
    for gx in (cx - 8, cx - 4):
        pygame.draw.line(s, gold_d, (gx, cy - 2), (gx + 2, cy + 2), 1)
    pygame.draw.arc(s, dark, (cx - 3, cy - 11, 16, 22), -1.6, 1.6, 4)
    pygame.draw.arc(s, gold, (cx - 3, cy - 11, 16, 22), -1.6, 1.6, 2)                  # swept guard
    pygame.draw.rect(s, dark, (cx + 1, cy - 5, 5, 10))
    pygame.draw.rect(s, gold, (cx + 2, cy - 4, 3, 8))                                   # cross-guard
    tip = (cx + L, cy)
    blade = [(cx + 5, cy - 2), (cx + L - 6, cy - 1), tip, (cx + L - 6, cy + 1), (cx + 5, cy + 2)]
    pygame.draw.polygon(s, dark, blade, 3)
    pygame.draw.polygon(s, steel, blade)
    pygame.draw.line(s, RAPIER_PINK, (cx + 7, cy), (cx + L - 10, cy), 1)                # pink fuller
    pygame.draw.line(s, steel_l, (cx + 8, cy - 1), (cx + L - 14, cy - 1), 1)
    _RAPIER["base"] = s
    return s


def rapier_image(angle, alpha=255):
    """The rapier rotated to `angle` (3-degree steps, cached), at one of a few fixed transparencies."""
    step = int(round(math.degrees(angle) / 3.0)) % 120
    a = 255 if alpha >= 250 else max(20, int(alpha) // 40 * 40)
    key = (step, a)
    if key not in _RAPIER:
        img = pygame.transform.rotate(_rapier_base(), -step * 3.0)
        if a < 255:
            img = img.copy()
            img.set_alpha(a)
        _RAPIER[key] = img
    return _RAPIER[key]


def draw_rapier(surf, x, y, angle, alpha=255):
    """Maikel's rapier held at (x, y) (the hand), pointing along `angle`."""
    img = rapier_image(angle, alpha)
    surf.blit(img, img.get_rect(center=(int(x), int(y))))


def draw_swing(surf, off, sw):
    """A blade swing [x, y, angle, arc_deg, reach, life] over 0.18 s: the rapier itself sweeps through the arc,
    leaving fading afterimages and a tapered pink crescent (thin at the ends, full in the middle)."""
    x, y, ang, arc, reach, life = sw
    k = max(0.0, min(1.0, life / 0.18))
    p = 1.0 - k                                    # swing progress 0 -> 1
    half = math.radians(arc) / 2
    hx, hy = x + off[0], y + off[1] - 12           # the hand
    cx, cy = x + off[0], y + off[1] - 14
    n = 18
    span = 2 * half * min(1.0, p * 1.25 + 0.15)
    outer, inner = [], []
    for i in range(n + 1):
        t = i / n
        a = ang - half + span * t
        w = math.sin(math.pi * t) * 0.34 * reach
        outer.append((cx + math.cos(a) * reach, cy + math.sin(a) * reach))
        inner.append((cx + math.cos(a) * (reach - w), cy + math.sin(a) * (reach - w)))
    size = int(reach * 2 + 12)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    ox, oy = cx - size / 2, cy - size / 2
    fade = 0.35 + 0.65 * k
    pygame.draw.polygon(layer, RAPIER_PINK + (int(150 * fade),), [(px - ox, py - oy) for px, py in outer + inner[::-1]])
    pygame.draw.lines(layer, (255, 245, 255, int(255 * fade)), False, [(px - ox, py - oy) for px, py in outer], 3)
    surf.blit(layer, (ox, oy))
    blade_a = ang - half + span
    for g in (3, 2, 1):                            # afterimages trailing the blade
        ga = blade_a - g * 0.22 * (2 * half)
        if ga > ang - half:
            draw_rapier(surf, hx, hy, ga, alpha=200 - g * 55)
    draw_rapier(surf, hx, hy, blade_a)
