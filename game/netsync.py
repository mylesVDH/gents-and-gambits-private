"""Host -> client state sync: snapshot encoding (host) and the mirrored ClientWorld (client)."""
import math
import pygame
from .settings import ROOM
from .util import V, keep_in_room, circle_rect_resolve, vec_from_angle
from .world import World
from .fx import FX
from .tilemap import TileMap, Level, ArenaRoom
from .player import Player, PLAYER_COLORS, BASE_STATS
from .enemies import Enemy, resistance
from .entities import Bullet, Pickup, Hazard, Beam, Turret, Decoy, MedStation, INTERACTABLE_CLASSES
from . import celestial as _celestial  # noqa: F401  (registers the Pylon interactable)
from . import content as C
from . import shots

KIND_CODE = {None: 0, "coin": 1, "card": 2, "rain": 3, "note": 4, "petal": 5, "shard": 6, "heal": 7, "house": 8}
CODE_KIND = {v: k for k, v in KIND_CODE.items()}


def ci(c):
    return (int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2])


def cu(i):
    return ((i >> 16) & 255, (i >> 8) & 255, i & 255)


# =============================================================================== host side
def floor_msg(run):
    """The floor's map, sent once a floor: the tiles (run-length text) and the zones. Plain JSON."""
    lv = run.level
    return {"t": "floor", "fl": run.floor_idx, "lp": run.loop, "tw": lv.w, "th": lv.h, "grid": lv.encode(),
            "zones": lv.zone_rows(), "keys": getattr(run, "boss_keys", 0), "gev": getattr(run, "event", None)}


def _blackout(run):
    from .events import snap
    return snap(run)


SNAP_RANGE = 1900  # a client gets what is within ~1.5 screens of its player (and every player)


def _interactable(it):
    d = {"c": type(it).__name__, "x": int(it.pos.x), "y": int(it.pos.y)}
    for k in ("kind", "ident", "price", "tier", "cost_gold", "cost_key", "cost", "wins", "spin", "anger", "say",
              "say_t", "flash", "god", "claimed", "charge", "done", "surv", "seq", "vt", "path", "phase", "pt", "free", "claim_only"):
        if hasattr(it, k):
            v = getattr(it, k)
            if isinstance(v, float):
                v = round(v, 2)
            d[k] = v
    if hasattr(it, "group"):
        g = it.group
        d["group"] = g
    return d


def common_snapshot(run, events):
    def r(v):
        return int(round(v))

    pl = []
    for p in run.players:
        flags = ((p.inv > 0) * 1 | (p.dash_t > 0) * 2 | (p.facing < 0) * 4 | (p.flash > 0) * 8 | p.downed * 16 |
                 (p.sick_t > 0) * 32 | (p.bubble_t > 0) * 64 | bool(p.boon_choice) * 128 | p.dead * 256 |
                 (p.ride_t > 0) * 512)
        pl.append([p.pid, p.name, p.char["id"], r(p.pos.x), r(p.pos.y), r(p.vel.x), r(p.vel.y), round(p.hp, 1),
                   p.max_hp, flags, r(p.aim * 100), p.weapon.id, r(p.walk_t * 100), r(p.revive_t * 100),
                   r(p.dash_dir.x * 100), r(p.dash_dir.y * 100), r(p.inv * 100), [0, 0]])
    en = []
    for e in run.enemies:
        if e.dead:
            continue
        flags = ((e.flash > 0) * 1 | (e.chill_t > 0) * 2 | (e.burn_t > 0) * 4 | (e.facing < 0) * 8 | e.boss * 16 |
                 (getattr(e, "mode", "alert") != "alert") * 32)
        jt = getattr(e, "jump_to", None)
        en.append([e.nid, e.sprite, r(e.pos.x), r(e.pos.y), r(e.vel.x), r(e.vel.y), r(e.hp), r(e.max_hp),
                   r(e.height), r(e.radius), e.state, round(e.st, 2), flags, e.elite or "", int(e.alpha),
                   r(e.lock_ang * 100), r(jt.x) if jt else 0, r(jt.y) if jt else 0, e.ai,
                   r(max(0, e.spawn_t) * 100), r(e.elite_shield), r(e.max_elite_shield), e.name if e.boss else "",
                   e.key, resistance(e, run), r(max(0.0, e.weak_t) * 100), e.weak_word])
    bu = []
    for b in run.bullets:
        if not b.alive:
            continue
        flags = (b.owner == "player") * 1 | bool(b.streak) * 2 | bool(b.fade) * 4
        bu.extend([r(b.pos.x), r(b.pos.y), r(b.vel.x), r(b.vel.y), int(b.size), ci(b.color), flags,
                   KIND_CODE.get(b.kind, 0), r(100 * max(0, b.range) / max(1, b.max_range)), shots.LOOK_CODE.get(b.look, 0)])
    hz = [[r(h.pos.x), r(h.pos.y), r(h.radius), h.kind, ci(h.color), round(h.life, 2), round(h.fuse, 2)]
          for h in run.hazards]
    bm = [[r(b.start().x), r(b.start().y), round(b.angle, 3), r(b.end().distance_to(b.start())), r(b.width), round(b.telegraph, 2),
           ci(b.color)] for b in run.beams if not b.walls or b.a1 - b.a0 >= 1]
    al = [[1 if a.decoy else (2 if isinstance(a, MedStation) else 0), r(a.pos.x), r(a.pos.y), round(a.life, 2), getattr(a, "sprite", ""),
           r(getattr(a, "radius", 0)), round(getattr(a, "max_life", 0), 2)]
          for a in run.allies]
    pk = [[k.kind, r(k.pos.x), r(k.pos.y), k.value, round(k.t, 2)] for k in run.room.pickups]
    it = [_interactable(i) for i in run.room.interactables if i.alive]
    mk = [[r(m[0].x), r(m[0].y), r(m[1]), round(m[2], 2), ci(m[3])] for m in run.markers]
    hl = [[r(h[0].x), r(h[0].y), r(h[1].pos.x), r(h[1].pos.y), round(h[2], 2)] for h in run.heal_lines]
    zp = [[[[r(p.x), r(p.y)] for p in z[0]], round(z[1], 2), ci(z[2])] for z in run.zaps]
    sw = [[r(w[0]), r(w[1]), int(round(w[2] * 100)), int(w[3]), r(w[4]), int(round(w[5] * 100))] for w in run.swings]
    lv = getattr(run, "level", None)
    zs = [[z.id, int(z.cleared), int(z.seen), int(z.gate_open), int(z.beaten), int(z.visited)]
          for z in lv.zones] if lv is not None else []
    arena = getattr(run, "arena", None)
    return {"t": "snap", "tm": round(run.time, 2), "co": round(run.coef, 3), "fl": run.floor_idx, "lp": run.loop,
            "rm": [run.room.gx, run.room.gy], "zs": zs, "ar": arena.id if arena is not None else -1,
            "bk": getattr(run, "boss_keys", 0), "qs": run.quest_view, "pl": pl, "en": en, "bu": bu, "hz": hz,
            "bm": bm, "al": al, "pk": pk, "it": it, "mk": mk, "hl": hl, "zp": zp, "sw": sw,
            "bn": run.banner_data, "fd": round(run.fade, 2), "ev": events, "st": run.stats, "bo": _blackout(run),
            "ov": run.over, "ff": run.final.to_net() if run.final is not None else None,
            "fs": [run.floor_idx, run.loop, len(lv.zones) if lv is not None else 0, 0],
            "tc": lv.changes if lv is not None else []}


def client_snapshot(run, common, player):
    """One client's snapshot: on the map only what is near its player (every player is always in); in a locked
    fight or Ali's arena everything."""
    snap = dict(common)
    if getattr(run, "level", None) is None or getattr(run, "arena", None) is not None or \
            type(run.room).__name__ != "Level":
        return snap
    px, py = player.pos.x, player.pos.y
    r2 = SNAP_RANGE * SNAP_RANGE

    def near(x, y):
        return (x - px) ** 2 + (y - py) ** 2 < r2
    snap["en"] = [e for e in common["en"] if near(e[2], e[3])]
    bu = common["bu"]
    snap["bu"] = [v for i in range(0, len(bu), 10) if near(bu[i], bu[i + 1]) for v in bu[i:i + 10]]
    snap["hz"] = [h for h in common["hz"] if near(h[0], h[1])]
    snap["bm"] = [b for b in common["bm"] if near(b[0], b[1])]
    snap["al"] = [a for a in common["al"] if near(a[1], a[2])]
    snap["pk"] = [k for k in common["pk"] if near(k[1], k[2])]
    snap["it"] = [i for i in common["it"] if near(i["x"], i["y"])]
    snap["mk"] = [m for m in common["mk"] if near(m[0], m[1])]
    snap["sw"] = [w for w in common["sw"] if near(w[0], w[1])]
    return snap


def me_snapshot(p):
    return {
        "id": p.pid, "gold": p.gold, "keys": p.keys, "blanks": p.blanks, "ess": p.essence, "def": p.defiance,
        "items": p.items, "order": p.item_order, "active": p.active, "acd": round(p.active_cd, 2),
        "special": p.special, "scd": round(p.special_cd, 2), "dashc": round(p.dash_charges, 2),
        "stats": p.stats, "boons": p.boons, "slots": p.slots, "abil": p.abil, "shield": round(p.shield_hp, 1),
        "barrier": round(p.barrier, 1), "cur": p.cur, "kills": p.kills,
        "weapons": [[w.id, w.mag_left, w.mag_size(p), w.ammo, round(max(0, w.reload_t), 2), w.starter]
                    for w in p.weapons],
        "toasts": p.toasts, "itoast": p.item_toast, "flash": p.screen_flash, "boon": p.boon_choice,
        "hs": p.hit_shield, "lv": [p.level, round(p.xp, 1), C.need_xp(p.level), p.level_bank],
        "op": [getattr(p, "op_state", ""), round(getattr(p, "op_t", 0.0), 2), bool(getattr(p, "op_move", False))],
    }


# =============================================================================== client side
class WeaponView:
    def __init__(self, wid):
        self.id = wid
        self.d = C.WEAPONS[wid]
        self.name = self.d["name"]
        self.mag_left = self.d["mag"]
        self._size = self.d["mag"]
        self.ammo = None
        self.reload_t = 0.0
        self.starter = True

    def mag_size(self, p=None):
        return self._size


class PlayerView(Player):
    """A remote (or locally predicted) player built from snapshots. Reuses Player's drawing code."""

    def __init__(self, pid):  # noqa: deliberately skips Player.__init__
        self.pid = pid
        self.name = "?"
        self.color = PLAYER_COLORS[pid % len(PLAYER_COLORS)]
        self.char = C.CHARACTERS[0]
        self.sprite = self.char["sprite"]
        self.pos, self.vel, self.target = V(ROOM.center), V(), V(ROOM.center)
        self.radius, self.height = 17, 70
        self.items, self.item_order, self.boons = {}, [], {}
        self.abil = {}
        self.slots = {"attack": None, "dash": None, "special": None}
        self.weapons = [WeaponView("pistol")]
        self.cur = 0
        self.stats = dict(BASE_STATS)
        self.max_hp, self.hp = 100, 100
        self.shield_hp = self.barrier = 0
        self.gold = self.keys = self.blanks = self.essence = self.defiance = 0
        self.active, self.active_cd = None, 0.0
        self.special, self.special_cd = self.char["special"], 0.0
        self.dash_charges = 1
        self.inv = self.dash_t = self.sick_t = self.bubble_t = self.flash = 0.0
        self.walk_t = self.revive_t = 0.0
        self.dash_dir = V(1, 0)
        self.facing, self.aim = 1, 0.0
        self.downed = self.dead = False
        self.boon_choice = None
        self.level, self.xp, self.need, self.level_bank = 1, 0.0, 1, 0
        self.toasts, self.item_toast, self.screen_flash = [], None, None
        self.kills = 0
        self.hit_shield = 0
        self.meta = {}

    def set_char(self, cid):
        if self.char["id"] != cid:
            self.char = next((c for c in C.CHARACTERS if c["id"] == cid), C.CHARACTERS[0])
            self.sprite = self.char["sprite"]


class EnemyView(Enemy):
    def __init__(self, nid):  # noqa: deliberately skips Enemy.__init__
        self.nid = nid
        self.pos, self.vel, self.target = V(), V(), V()
        self.dead = False
        self.active = True
        self.minion = False
        self.boss = False
        self.d = {}
        self.key = ""


class _Pt:
    def __init__(self, x, y):
        self.pos = V(x, y)
        self.dead = False


def _new(cls, **kw):
    o = cls.__new__(cls)
    o.__dict__.update(kw)
    return o


class ClientWorld(World):
    def __init__(self, app, local_pid):
        super().__init__(app.assets, app.sound, FX(app.assets))
        self.app = app
        self.local_pid = local_pid
        self.multiplayer = True
        self.pviews = {}
        self.eviews = {}
        self.snap_age = 0.0
        self.host_paused = False  # (the host's pause menu is open: set by every snapshot)
        self.over = None
        self.quest_view = None
        self.level = None
        self.arena = None
        self.boss_keys = 0
        self.room = Level(self)
        self.rooms = {}
        self.it_t = {}
        self.got_snapshot = False
        self.fx.apply_settings(app.meta.settings)

    # ---------------------------------------------------------------- floor

    def solids(self, rect, walker=True):
        if self.level is None or isinstance(self.room, ArenaRoom):
            r = self.room
            return list(getattr(r, "obstacles", [])) + (list(getattr(r, "pits", [])) if walker else [])
        return self.level.solids_near(rect, walker)

    def apply_floor(self, m):
        """The host's floor map: tiles and zones (sent once a floor)."""
        from .settings import set_room_rect
        self.floor_idx = m["fl"]
        self.loop = m["lp"]
        lv = TileMap.decode(int(m["tw"]), int(m["th"]), m["grid"])
        lv.load_zones(m["zones"])
        for z in lv.zones:
            if z.seen:
                self._reveal_zone(lv, z)
        self.level = lv
        self.arena = None
        self.boss_keys = m.get("keys", 0)
        self.event = m.get("gev")  # the floor's global event (Lights Out...)
        self.room = Level(self)
        self.final_room = None
        set_room_rect(lv.rect)
        self.fx.clear()
        self.floor_sig = [self.floor_idx, self.loop, len(lv.zones), 0]

    @staticmethod
    def _reveal_zone(lv, z):
        """A zone a teammate has seen shows on this machine's map too."""
        from .tilemap import TILE
        r = z.rect.inflate(2 * TILE, 2 * TILE)
        for ty in range(max(0, r.top // TILE), min(lv.h, r.bottom // TILE)):
            for tx in range(max(0, r.left // TILE), min(lv.w, r.right // TILE)):
                i = ty * lv.w + tx
                if not lv.seen[i]:
                    lv.seen[i] = 1
                    lv.fresh.append(i)

    # ----------------------------------------------------------------- snap
    def apply_snap(self, s, local_input_dash=False):
        self.got_snapshot = True
        self.snap_age = 0.0
        self.host_paused = bool(s.get("pz"))  # the host's pause menu is open: the game is stopped for everyone
        self.need_floor = s.get("fs") is not None and s["fs"] != getattr(self, "floor_sig", None)
        self.time = s["tm"]
        self._coef = s["co"]
        self.floor_idx, self.loop = s["fl"], s["lp"]
        self.boss_keys = s.get("bk", self.boss_keys)
        self.stats = s.get("st", self.stats)
        self.over = s.get("ov")
        self.quest_view = s.get("qs")
        from .settings import set_room_size, set_room_rect
        lv = self.level
        room_changed = False
        if lv is not None and not self.need_floor:
            for zid, clr, seen, gate, beaten, *vis in s.get("zs", []):
                if 0 <= zid < len(lv.zones):
                    z = lv.zones[zid]
                    z.cleared, z.beaten = bool(clr), bool(beaten)
                    z.visited = bool(vis and vis[0])
                    if seen and not z.seen:
                        z.seen = True
                        self._reveal_zone(lv, z)
                    if z.gates and bool(gate) != z.gate_open:
                        lv.set_gate(z, bool(gate))
            for i, k in s.get("tc", []):  # crates and cracked walls broken on the host
                if 0 <= i < len(lv.grid) and lv.grid[i] != k:
                    lv.set(i % lv.w, i // lv.w, k)
            ar = s.get("ar", -1)
            arena = lv.zones[ar] if 0 <= ar < len(lv.zones) else None
            if arena is not self.arena:
                self.arena = arena
                set_room_rect(arena.rect if arena is not None else lv.rect)
                room_changed = True
        if tuple(s["rm"]) == (99, 99):  # the final boss arena is not part of the floor map
            if not isinstance(self.room, ArenaRoom):
                self.final_room = ArenaRoom("final")
                self.room = self.final_room
                set_room_size(self.final_room.size)
                self.fx.clear()
                room_changed = True
        elif isinstance(self.room, ArenaRoom):
            self.room = Level(self)
            if lv is not None:
                set_room_rect(lv.rect)
            room_changed = True
        self.banner_data = s.get("bn")
        self.blackout = s.get("bo")  # a Blackout's dark and red lights (events.snap)
        self.fade = max(self.fade, s.get("fd", 0))
        # players
        seen = set()
        for row in s["pl"]:
            (pid, name, cid, x, y, vx, vy, hp, mhp, flags, aim, wid, walk, rev, ddx, ddy, inv, *rest) = row
            seen.add(pid)
            v = self.pviews.get(pid)
            if v is None:
                v = self.pviews[pid] = PlayerView(pid)
                v.pos = V(x, y)
            v.name = name
            v.set_char(cid)
            v.target = V(x, y)
            v.net_vel = V(vx, vy)
            v.hp, v.max_hp = hp, mhp
            v.inv = inv / 100
            v.dash_t = 0.1 if flags & 2 else 0.0
            if pid != self.local_pid:
                v.facing = -1 if flags & 4 else 1
                v.aim = aim / 100
                v.vel = V(vx, vy)
            v.flash = 0.1 if flags & 8 else 0
            v.downed = bool(flags & 16)
            v.sick_t = 1 if flags & 32 else 0
            v.bubble_t = 1 if flags & 64 else 0
            v.dead = bool(flags & 256)
            v.ride_t = 1.0 if flags & 512 else 0.0
            v.walk_t = walk / 100
            v.revive_t = rev / 100
            v.dash_dir = V(ddx / 100, ddy / 100)
            if v.weapons[0].id != wid and pid != self.local_pid:
                v.weapons = [WeaponView(wid)]
                v.cur = 0
            if room_changed or pid != self.local_pid and v.pos.distance_to(v.target) > 200:
                v.pos = V(x, y)
        for pid in list(self.pviews):
            if pid not in seen:
                del self.pviews[pid]
        self.players = [self.pviews[p] for p in sorted(self.pviews)]
        me = s.get("me")
        if me and self.local_pid in self.pviews:
            self._apply_me(self.pviews[self.local_pid], me)
        # enemies
        seen = set()
        for row in s["en"]:
            (nid, sprite, x, y, vx, vy, hp, mhp, h, rad, state, st, flags, elite, alpha, lock, jx, jy, ai, spawn,
             esh, mesh, name, key, *rest) = row
            seen.add(nid)
            e = self.eviews.get(nid)
            if e is None:
                e = self.eviews[nid] = EnemyView(nid)
                e.pos = V(x, y)
            e.sprite, e.target, e.vel = sprite, V(x, y), V(vx, vy)
            e.hp, e.max_hp, e.height, e.radius = hp, mhp, h, rad
            e.state, e.st = state, st
            e.flash = 0.05 if flags & 1 else 0
            e.chill_t = 1 if flags & 2 else 0
            e.burn_t = 1 if flags & 4 else 0
            e.facing = -1 if flags & 8 else 1
            e.boss = bool(flags & 16)
            e.mode = "patrol" if flags & 32 else "alert"
            e.elite = elite or None
            e.alpha = alpha
            e.lock_ang = lock / 100
            e.jump_to = V(jx, jy)
            e.ai = ai
            e.spawn_t = spawn / 100
            e.elite_shield, e.max_elite_shield = esh, mesh
            e.name = name
            e.key = key
            e.resist = rest[0] if rest else 0
            e.weak_t = rest[1] / 100 if len(rest) > 1 else 0.0
            e.weak_word = rest[2] if len(rest) > 2 else ""
            if room_changed or e.pos.distance_to(e.target) > 250:
                e.pos = V(x, y)
        for nid in list(self.eviews):
            if nid not in seen:
                del self.eviews[nid]
        self.enemies = list(self.eviews.values())
        # bullets
        bl = []
        bu = s["bu"]
        stride = 9 if len(bu) % 10 != 0 and len(bu) % 9 == 0 else 10  # 9 ints: a record from before the looks
        for i in range(0, len(bu), stride):
            x, y, vx, vy, size, col, flags, kind, rng = bu[i:i + 9]
            look = shots.CODE_LOOK.get(bu[i + 9]) if stride == 10 else None
            b = _new(Bullet, pos=V(x, y), vel=V(vx, vy), size=size, color=cu(col),
                     owner="player" if flags & 1 else "heal" if kind == 7 else "enemy", streak=bool(flags & 2), fade=bool(flags & 4),
                     kind=CODE_KIND.get(kind), range=rng, max_range=100, alive=True, look=look)
            bl.append(b)
        self.bullets = bl
        self.hazards = [_new(Hazard, pos=V(x, y), radius=rad, kind=kind, color=cu(col), life=life, fuse=fuse,
                             alive=True) for x, y, rad, kind, col, life, fuse in s["hz"]]
        self.beams = [_new(Beam, origin=V(x, y), angle=a, length=ln, width=w, telegraph=t, color=cu(col),
                           alive=True) for x, y, a, ln, w, t, col in s["bm"]]
        def ally(kind, x, y, life, spr, rad=0, ml=0, *_):  # radius / max_life: rows from older hosts lack them
            if kind == 1:
                return _new(Decoy, pos=V(x, y), life=life, sprite=spr, alive=True)
            if kind == 2:
                return _new(MedStation, pos=V(x, y), life=life, alive=True, radius=rad or MedStation.radius,
                            max_life=ml or MedStation.max_life)
            return _new(Turret, pos=V(x, y), life=life, alive=True)
        self.allies = [ally(*row) for row in s["al"]]
        self.room.pickups = [_new(Pickup, pos=V(x, y), kind=k, value=v, t=t, alive=True, radius=12)
                             for k, x, y, v, t in s["pk"]]
        its = []
        for d in s["it"]:
            cls = INTERACTABLE_CLASSES.get(d.get("c"))
            if cls is None:
                continue
            key = (d["c"], d["x"], d["y"])
            fields = {k: v for k, v in d.items() if k not in ("c", "x", "y")}
            o = _new(cls, pos=V(d["x"], d["y"]), alive=True, t=self.it_t.get(key, 0.0), _key=key, **fields)
            its.append(o)
        self.room.interactables = its
        self.markers = [[V(x, y), rad, t, cu(col)] for x, y, rad, t, col in s["mk"]]
        self.heal_lines = [[V(x, y), _Pt(tx, ty), t] for x, y, tx, ty, t in s["hl"]]
        self.zaps = [[[V(p[0], p[1]) for p in pts], t, cu(col)] for pts, t, col in s["zp"]]
        self.swings = [[x, y, a / 100, arc, reach, t / 100] for x, y, a, arc, reach, t in s.get("sw", [])]
        ff = s.get("ff")
        if ff:
            cls_name = "CelestialEngine" if ff.get("ty") == "cel" else "AliEngine"
            if self.final_view is None or type(self.final_view).__name__ != cls_name:
                if cls_name == "CelestialEngine":
                    from .celestial import CelestialEngine as Eng
                else:
                    from .finalboss import AliEngine as Eng
                self.final_view = Eng(self, view=True)
            self.final_view.load(ff)
        else:
            self.final_view = None
        return room_changed

    def _apply_me(self, v, me):
        v.gold, v.keys, v.blanks, v.essence, v.defiance = me["gold"], me["keys"], me["blanks"], me["ess"], me["def"]
        v.items, v.item_order, v.active, v.active_cd = me["items"], me["order"], me["active"], me["acd"]
        v.special, v.special_cd, v.dash_charges = me["special"], me["scd"], me["dashc"]
        v.stats, v.boons, v.slots = me["stats"], me["boons"], me["slots"]
        v.abil = me.get("abil", {})
        v.shield_hp, v.barrier, v.kills = me["shield"], me["barrier"], me["kills"]
        ws = []
        for wid, mag, size, ammo, rel, starter in me["weapons"]:
            w = WeaponView(wid)
            w.mag_left, w._size, w.ammo, w.reload_t, w.starter = mag, size, ammo, rel, starter
            ws.append(w)
        v.weapons = ws or v.weapons
        v.cur = min(me["cur"], len(v.weapons) - 1)
        v.toasts, v.item_toast, v.screen_flash = me["toasts"], me["itoast"], me["flash"]
        v.boon_choice = me["boon"]
        v.hit_shield = me.get("hs", 0)
        v.level, v.xp, v.need, v.level_bank = me.get("lv", [1, 0.0, 1, 0])
        v.op_state, v.op_t, v.op_move = me.get("op", ["", 0.0, False])

    # --------------------------------------------------------------- update
    def update(self, dt, inp):
        self.snap_age += dt
        self.fade = max(0.0, self.fade - dt)
        k = min(1.0, dt * 14)
        me = self.player
        for v in self.players:
            if v is me:
                continue
            tgt = v.target + getattr(v, "net_vel", V()) * min(0.15, self.snap_age)
            v.pos += (tgt - v.pos) * k
        for e in self.enemies:
            tgt = e.target + e.vel * min(0.15, self.snap_age)
            e.pos += (tgt - e.pos) * k
        for b in self.bullets:
            b.pos += b.vel * dt
        for it in self.room.interactables:
            it.t += dt
            self.it_t[it._key] = it.t
        for pk in self.room.pickups:
            pk.t += dt
        if self.final_view is not None:
            self.final_view.client_update(dt, inp)
        if me is not None:
            self.predict_local(me, dt, inp)
        self.fx.update(dt)
        if self.banner_data:
            self.banner_data[2] -= dt
            if self.banner_data[2] <= 0:
                self.banner_data = None

    def predict_local(self, me, dt, inp):
        """Move our own player immediately (client-side prediction), then ease toward the host's truth."""
        mouse = V(inp.get("aim", me.pos))
        if mouse.distance_to(me.pos) > 1:
            me.aim = math.atan2(mouse.y - me.pos.y, mouse.x - me.pos.x)
        me.facing = 1 if math.cos(me.aim) >= 0 else -1
        if me.downed or me.dead or me.boon_choice:
            me.pos += (me.target - me.pos) * min(1.0, dt * 10)
            return
        mv = V(inp.get("move", (0, 0)))
        if mv.length_squared() > 0:
            mv = mv.normalize()
        local = getattr(me, "local_dash", 0.0)
        if "dash" in inp.get("pressed", ()) and me.dash_charges >= 1 and local <= 0:
            me.local_dash = 0.15
            me.local_dash_dir = mv if mv.length_squared() > 0 else vec_from_angle(me.aim)
        if getattr(me, "local_dash", 0) > 0:
            me.local_dash -= dt
            me.vel = me.local_dash_dir * 1350
        else:
            sp = 290 * me.stats.get("speed", 1.0)
            me.vel += (mv * sp - me.vel) * min(1.0, 18 * dt)
        if me.vel.length() > 30:
            me.walk_t += dt
        me.pos += me.vel * dt
        for o in self.solids(pygame.Rect(int(me.pos.x) - 80, int(me.pos.y) - 80, 160, 160)):
            circle_rect_resolve(me.pos, me.radius, o)
        keep_in_room(me.pos, me.radius)
        server = me.target + me.net_vel * min(0.1, self.snap_age) if hasattr(me, "net_vel") else me.target
        err = server - me.pos
        if err.length() > 160:
            me.pos = V(server)
        elif err.length() > 6:
            me.pos += err * min(1.0, dt * (3 if me.vel.length() > 30 else 8))
