"""Host -> client state sync: snapshot encoding (host) and the mirrored ClientWorld (client)."""
import math
import pygame
from .settings import ROOM
from .util import V, keep_in_room, circle_rect_resolve, vec_from_angle
from .world import World
from .fx import FX
from .dungeon import Room
from .player import Player, PLAYER_COLORS, BASE_STATS
from .enemies import Enemy, resistance
from .entities import Bullet, Pickup, Hazard, Beam, Turret, Decoy, MedStation, INTERACTABLE_CLASSES
from . import celestial as _celestial  # noqa: F401  (registers the Pylon interactable)
from . import content as C
from . import shots

KIND_CODE = {None: 0, "coin": 1, "card": 2, "rain": 3, "note": 4, "petal": 5, "shard": 6, "heal": 7}
CODE_KIND = {v: k for k, v in KIND_CODE.items()}


def ci(c):
    return (int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2])


def cu(i):
    return ((i >> 16) & 255, (i >> 8) & 255, i & 255)


# =============================================================================== host side
def floor_msg(run):
    rooms = []
    for (gx, gy), r in run.rooms.items():
        rooms.append([gx, gy, r.kind, r.reward, r.god, {d: list(t) for d, t in r.doors.items()},
                      "".join(sorted(r.locked)), [[o.x, o.y, o.w, o.h] for o in r.obstacles],
                      [[o.x, o.y, o.w, o.h] for o in getattr(r, "walls", [])],
                      [[o.x, o.y, o.w, o.h] for o in getattr(r, "pits", [])], list(getattr(r, "size", ())),
                      dict(getattr(r, "door_off", {}))])
    return {"t": "floor", "fl": run.floor_idx, "lp": run.loop, "sb": run.sub, "rooms": rooms}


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
                 (p.sick_t > 0) * 32 | (p.bubble_t > 0) * 64 | bool(p.boon_choice) * 128 | p.dead * 256)
        pr = run.room_of(p) if hasattr(run, "room_of") else run.room
        pl.append([p.pid, p.name, p.char["id"], r(p.pos.x), r(p.pos.y), r(p.vel.x), r(p.vel.y), round(p.hp, 1),
                   p.max_hp, flags, r(p.aim * 100), p.weapon.id, r(p.walk_t * 100), r(p.revive_t * 100),
                   r(p.dash_dir.x * 100), r(p.dash_dir.y * 100), r(p.inv * 100), [pr.gx, pr.gy]])
    en = []
    for e in run.enemies:
        if e.dead:
            continue
        flags = ((e.flash > 0) * 1 | (e.chill_t > 0) * 2 | (e.burn_t > 0) * 4 | (e.facing < 0) * 8 | e.boss * 16)
        jt = getattr(e, "jump_to", None)
        en.append([e.nid, e.sprite, r(e.pos.x), r(e.pos.y), r(e.vel.x), r(e.vel.y), r(e.hp), r(e.max_hp),
                   r(e.height), r(e.radius), e.state, round(e.st, 2), flags, e.elite or "", int(e.alpha),
                   r(e.lock_ang * 100), r(jt.x) if jt else 0, r(jt.y) if jt else 0, e.ai,
                   r(max(0, e.spawn_t) * 100), r(e.elite_shield), r(e.max_elite_shield), e.name if e.boss else "",
                   e.key, resistance(e, run)])
    bu = []
    for b in run.bullets:
        if not b.alive:
            continue
        flags = (b.owner == "player") * 1 | bool(b.streak) * 2 | bool(b.fade) * 4
        bu.extend([r(b.pos.x), r(b.pos.y), r(b.vel.x), r(b.vel.y), int(b.size), ci(b.color), flags,
                   KIND_CODE.get(b.kind, 0), r(100 * max(0, b.range) / max(1, b.max_range)), shots.LOOK_CODE.get(b.look, 0)])
    hz = [[r(h.pos.x), r(h.pos.y), r(h.radius), h.kind, ci(h.color), round(h.life, 2), round(h.fuse, 2)]
          for h in run.hazards]
    bm = [[r(b.origin.x), r(b.origin.y), round(b.angle, 3), r(b.length), r(b.width), round(b.telegraph, 2),
           ci(b.color)] for b in run.beams]
    al = [[1 if a.decoy else (2 if isinstance(a, MedStation) else 0), r(a.pos.x), r(a.pos.y), round(a.life, 2), getattr(a, "sprite", ""),
           r(getattr(a, "radius", 0)), round(getattr(a, "max_life", 0), 2)]
          for a in run.allies]
    pk = [[k.kind, r(k.pos.x), r(k.pos.y), k.value, round(k.t, 2)] for k in run.room.pickups]
    it = [_interactable(i) for i in run.room.interactables if i.alive]
    mk = [[r(m[0].x), r(m[0].y), r(m[1]), round(m[2], 2), ci(m[3])] for m in run.markers]
    hl = [[r(h[0].x), r(h[0].y), r(h[1].pos.x), r(h[1].pos.y), round(h[2], 2)] for h in run.heal_lines]
    zp = [[[[r(p.x), r(p.y)] for p in z[0]], round(z[1], 2), ci(z[2])] for z in run.zaps]
    sw = [[r(w[0]), r(w[1]), int(round(w[2] * 100)), int(w[3]), r(w[4]), int(round(w[5] * 100))] for w in run.swings]
    rs = [[gx, gy, int(rm.visited), int(rm.cleared), "".join(sorted(rm.locked)), int(getattr(rm, "quest_board", False))]
          for (gx, gy), rm in run.rooms.items()]
    return {"t": "snap", "tm": round(run.time, 2), "co": round(run.coef, 3), "fl": run.floor_idx, "lp": run.loop,
            "rm": [run.room.gx, run.room.gy], "rs": rs, "qs": run.quest_view, "pl": pl, "en": en, "bu": bu, "hz": hz, "bm": bm,
            "al": al, "pk": pk, "it": it, "mk": mk, "hl": hl, "zp": zp, "sw": sw,
            "bn": run.banner_data, "fd": round(run.fade, 2), "ev": events, "st": run.stats,
            "ov": run.over, "ff": run.final.to_net() if run.final is not None else None,
            "fs": [run.floor_idx, run.loop, len(run.rooms), run.sub], "sb": run.sub}


def room_snapshot(run, common, room):
    """The snapshot for a client who walked into another room alone: that room's things, nothing of the fight-free
    group room's effects."""
    snap = dict(common)
    snap.update(rm=[room.gx, room.gy], en=[], bu=[], hz=[], bm=[], al=[], mk=[], hl=[], zp=[], sw=[], ev=[],
                pk=[[k.kind, int(k.pos.x), int(k.pos.y), k.value, round(k.t, 2)] for k in room.pickups],
                it=[_interactable(i) for i in room.interactables if i.alive])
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
        self.over = None
        self.quest_view = None
        self.room = Room(0, 0, "start")
        self.rooms = {(0, 0): self.room}
        self.it_t = {}
        self.got_snapshot = False
        self.fx.shake_enabled = app.meta.settings.get("screen_shake", True)
        self.fx.numbers_enabled = app.meta.settings.get("damage_numbers", True)

    # ---------------------------------------------------------------- floor

    def here(self, p):
        """Players in another room (co-op, split up) aren't drawn in yours."""
        rk = getattr(p, "room_key", None)
        return rk is None or self.room is None or rk == (self.room.gx, self.room.gy)
    def apply_floor(self, m):
        self.floor_idx = m["fl"]
        self.loop = m["lp"]
        self.sub = m.get("sb", 0)
        self.rooms = {}
        for row in m["rooms"]:
            gx, gy, kind, reward, god, doors, locked, obs = row[:8]
            r = Room(gx, gy, kind)
            r.reward, r.god = reward, god
            r.doors = {d: tuple(t) for d, t in doors.items()}
            r.locked = set(locked)
            r.obstacles = [pygame.Rect(*o) for o in obs]
            if len(row) > 9:
                r.walls = [pygame.Rect(*o) for o in row[8]]
                r.pits = [pygame.Rect(*o) for o in row[9]]
            if len(row) > 10 and row[10]:
                r.size = tuple(row[10])
            if len(row) > 11 and isinstance(row[11], dict):  # where the doors sit (older hosts don't send it)
                for d, f in row[11].items():  # a bad value from the host can't put a door off its wall
                    try:
                        if d in ("N", "S", "W", "E"):
                            r.door_off[d] = min(1, max(0, float(f)))
                    except (TypeError, ValueError):
                        pass
            self.rooms[(gx, gy)] = r
        self.room = self.rooms.get((0, 0)) or next(iter(self.rooms.values()))
        self.floor_sig = [self.floor_idx, self.loop, len(self.rooms), self.sub]

    # ----------------------------------------------------------------- snap
    def apply_snap(self, s, local_input_dash=False):
        self.got_snapshot = True
        self.snap_age = 0.0
        self.need_floor = s.get("fs") is not None and s["fs"] != getattr(self, "floor_sig", None)
        self.time = s["tm"]
        self._coef = s["co"]
        self.floor_idx, self.loop = s["fl"], s["lp"]
        self.sub = s.get("sb", self.sub)
        self.stats = s.get("st", self.stats)
        self.over = s.get("ov")
        self.quest_view = s.get("qs")
        for gx, gy, vis, clr, locked, *qb in s["rs"]:
            r = self.rooms.get((gx, gy))
            if r:
                r.visited, r.cleared, r.locked = bool(vis), bool(clr), set(locked)
                r.quest_board = bool(qb and qb[0])
        if tuple(s["rm"]) == (99, 99):  # the final boss arena is not part of the floor map
            if self.room.kind != "final":
                from .dungeon import Room
                self.final_room = Room(99, 99, "final")
                self.final_room.visited = True
            new_room = getattr(self, "final_room", self.room)
        else:
            new_room = self.rooms.get(tuple(s["rm"]), self.room)
        room_changed = new_room is not self.room
        if room_changed:
            self.room = new_room
            from .settings import set_room_size
            set_room_size(getattr(new_room, "size", None))
            self.fx.clear()
        self.banner_data = s.get("bn")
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
            v.room_key = tuple(rest[0]) if rest else None  # co-op: which room this player is in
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
        for o in self.room.obstacles + getattr(self.room, "pits", []):
            circle_rect_resolve(me.pos, me.radius, o)
        keep_in_room(me.pos, me.radius)
        server = me.target + me.net_vel * min(0.1, self.snap_age) if hasattr(me, "net_vel") else me.target
        err = server - me.pos
        if err.length() > 160:
            me.pos = V(server)
        elif err.length() > 6:
            me.pos += err * min(1.0, dt * (3 if me.vel.length() > 30 else 8))
