"""Balance report: how strong a build gets compared with what it fights, floor by floor.

    python tools/balance.py [--chars ham,ali] [--seed 1] [--minutes 70] [--probe 6] [--json out.json]

A god-mode bot plays a whole solo run, taking everything it finds. At the start of every floor and after every boss
beaten on it (the tile map's "stages": F2-1 = floor 2 before its first boss, F2-2 after one boss...) its build (items,
upgrades, guns) is copied onto that floor at that depth, into its open boss zone (the boss is not started), where it
fires at dummies for a few seconds:
    dps1   damage per second on one dummy (no RES, no boss caps, never dies): what a boss sees before its caps
    dps5   the same, summed over a pack of 5 dummies (pierce, explosions, chains, procs count here)
    ttk    seconds to kill that floor's average enemy (its HP and RES), from dps1
    boss   seconds for the next boss of that stage with no caps (HP x RES); weak stages and caps make real fights longer
    fight  the bot's real fight against that boss (god mode, so it never dies), from the arena locking to its end
    ehp    HP + shield, through armor and block
    hits   how many average enemy bullets that floor takes to bring the build down
Watch the trend: ttk should stay roughly flat from floor 1 to floor 6, and hits should not climb.
"""
import argparse
import copy
import json
import os
import random
import statistics
import sys
import time
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("GG_RAISE", "1")
os.environ.setdefault("GG_NO_UPNP", "1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_argv, sys.argv = sys.argv, ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
sys.argv = _argv

from game import content as C  # noqa: E402
from game.run import Run  # noqa: E402
from game.player import Weapon  # noqa: E402
from game.enemies import Enemy, base_resist, BOSS_HP_EASE  # noqa: E402
from game.scenes import GameScene, ResultScene  # noqa: E402
from game.session import Session  # noqa: E402
from game.settings import ROOM  # noqa: E402
from game.util import V  # noqa: E402


def stage_of(run):
    """Bosses beaten on this floor: the tile map's stand-in for the old subfloor."""
    return getattr(run, "bosses_beaten", 0)


def snapshot(run):
    p = run.player
    return dict(floor=run.floor_idx, sub=stage_of(run), t=round(run.time), level=getattr(p, "level", 1),
                items=dict(p.items), order=list(p.item_order),
                abil=dict(p.abil), boons=copy.deepcopy(p.boons), slots=dict(p.slots), weapons=[w.id for w in p.weapons], cur=p.cur,
                active=p.active, gold=p.gold, char=p.char["id"], meta=dict(p.meta),
                quests=copy.deepcopy([q for q in run.quests.active if q["state"] == "active"]))


ITEM_LOG = []
REF_GUN = None  # --ref-gun: probe every build with this gun
QUEST_LOG = []  # (floor, "taken" | "done" | "failed", quest id, kind)


def track_quests():
    """Log every quest taken, finished and failed, with the floor it happened on."""
    from game.quests import QuestLog
    if getattr(QuestLog, "_tracked", False):
        return
    QuestLog._tracked = True
    take, done, fail = QuestLog.take, QuestLog._done, QuestLog._fail

    def t(self, qid):
        ok = take(self, qid)
        if ok:
            q = self.active[-1]
            QUEST_LOG.append((self.run.floor_idx, "taken", q["id"], q["kind"]))
        return ok

    def d(self, q):
        QUEST_LOG.append((self.run.floor_idx, "done", q["id"], q["kind"]))
        return done(self, q)

    def f(self, q, why):
        QUEST_LOG.append((self.run.floor_idx, "failed", q["id"], q["kind"]))
        return fail(self, q, why)
    QuestLog.take, QuestLog._done, QuestLog._fail = t, d, f


def quest_items(items):
    return sum(n for i, n in items.items() if C.ITEMS.get(i, {}).get("rarity") == "quest")


def track_items():
    """Record where every item comes from (boss / treasure / shop / chest:small ...)."""
    import inspect
    from game import entities as EN
    if getattr(Run, "_tracked", False):
        return
    Run._tracked = True
    for name in dir(EN):
        cls = getattr(EN, name)
        if isinstance(cls, type) and issubclass(cls, EN.Interactable) and cls is not EN.Pedestal and                 "interact" in cls.__dict__:
            def wrap(orig, tag):
                def interact(self, run, player, *a, **k):
                    before = set(map(id, run.room.interactables))
                    r = orig(self, run, player, *a, **k)
                    for it in run.room.interactables:
                        if id(it) not in before and isinstance(it, EN.Pedestal):
                            it.origin = tag + (":" + self.tier if hasattr(self, "tier") else "")
                    return r
                return interact
            cls.interact = wrap(cls.__dict__["interact"], name.lower())
    orig_give = Run.give_item

    def give_item(self, iid, player, quiet=False):
        src = "quest" if C.ITEMS[iid]["rarity"] == "quest" else "other"
        for fr in inspect.stack()[1:8] if src == "other" else ():
            if fr.function == "choose_level_item":
                src = "level"
                break
            me = fr.frame.f_locals.get("self")
            if isinstance(me, EN.Pedestal):
                src = getattr(me, "origin", None) or (f"group:{me.group}" if me.group is not None else
                                                      "shop" if me.price else "pedestal")
                break
            if fr.function in ("__init__",) and isinstance(me, Run):
                src = "start"
                break
        ITEM_LOG.append(dict(f=self.floor_idx, sub=stage_of(self), iid=iid, rarity=C.ITEMS[iid]["rarity"], src=src,
                             pid=player.pid))
        return orig_give(self, iid, player, quiet)
    Run.give_item = give_item


def progress(char, seed, minutes, meta):
    """God-mode bot run; returns one snapshot per subfloor (taken on arrival) plus boss fight times."""
    track_items()
    track_quests()
    random.seed(seed)
    app = A.fresh_app(f"bal_{os.getpid()}_{char}")  # one save file per process (runs go in parallel)
    s = Session.solo(app)
    s.me["char"] = char
    s.me["upgrades"] = dict(meta)
    roster = s.roster()
    for r in roster:
        r["upgrades"] = dict(meta)
    run = Run(app, roster, 1, {"god": True}, 0)
    bot = A.Bot()
    app.set_scene(GameScene(app, run, s, autopilot=bot))
    snaps, seen, fights, bosses = [], set(), {}, {}
    boss_in = None
    last_prog, last_key = 0.0, None
    for f in range(int(minutes * 3600)):
        key = (run.floor_idx, stage_of(run), run.loop)
        if key not in seen and run.final is None:
            seen.add(key)
            snaps.append(snapshot(run))
        if key != last_key:
            last_key, last_prog = key, run.time
        z = run.arena
        if z is not None and z.kind == "boss" and not z.cleared:
            if boss_in is None:
                boss_in = (key, run.time)
                bosses[f"{key[0]}-{key[1]}"] = getattr(run, "last_boss", None) or z.boss
        elif boss_in is not None:
            fights[f"{boss_in[0][0]}-{boss_in[0][1]}"] = round(run.time - boss_in[1], 1)
            boss_in = None
        if run.time - last_prog > 900:  # 15 game-minutes on one stage: a stuck bot or a stuck map, say where
            lv = run.level
            print(f"STUCK F{run.floor_idx + 1} after {stage_of(run)} bosses, keys {getattr(run, 'boss_keys', 0)}/3, "
                  f"player={tuple(map(int, run.player.pos))} zone={getattr(run.player.zone, 'kind', None)} "
                  f"arena={getattr(run.arena, 'kind', None)}")
            if lv is not None:
                print("  zones:", [(zz.kind, zz.cleared, zz.boss) for zz in lv.zones if zz.kind in
                                   ("boss", "pylon", "combat", "exit")][:16])
            print("  enemies:", [(e.key, round(e.hp), e.active, e.dead) for e in run.enemies][:12])
            break
        try:
            app.step(1 / 60, [])
        except Exception:
            traceback.print_exc()
            break
        if isinstance(app.scene, ResultScene) or run.over or run.loop:
            break
    if run.final is not None or run.final_beaten:
        snaps.append(dict(snapshot(run), final=True))
    run.boss_ids = bosses
    return snaps, fights, run


def load_build(p, snap, endless=True):
    """Give a player the items, upgrades and guns of a saved build (endless: found guns never run dry)."""
    p.items = dict(snap["items"])
    p.item_order = list(snap["order"])
    p.boons = copy.deepcopy(snap["boons"])
    # ability cards the bot took (BAL_NO_ABIL=1 leaves them out: the same build without cards, to measure them alone)
    p.abil = {} if os.environ.get("BAL_NO_ABIL") else dict(snap.get("abil", {}))
    p.slots = dict(snap["slots"])
    p.weapons = [Weapon(w, starter=(i == 0)) for i, w in enumerate(snap["weapons"])]
    p.cur = min(snap["cur"], len(p.weapons) - 1)
    p.recalc()
    for w in p.weapons:
        w.ammo = None if endless else w.max_ammo(p)  # measuring damage, not ammo
    p.hp = p.max_hp
    return p


def floor_enemies(fi):
    pool = C.FLOORS[fi]["enemies"]
    return [e for e in pool if e in C.ENEMIES]


def probe(app, snap, secs, group):
    """Copy the build into a sealed room on its subfloor and shoot dummies for `secs`."""
    fi, sub = snap["floor"], snap["sub"]
    roster = [dict(pid=0, name="P", char=snap["char"], upgrades=snap["meta"])]
    run = Run(app, roster, 1, {"start_floor": fi, "god": True}, 0)
    run.bosses_beaten = sub  # the stage's depth: enemy HP/damage scale with it
    if REF_GUN:  # every build fires the same gun: its items, levels and upgrades, without the luck of the gun found
        snap = dict(snap, weapons=[REF_GUN], cur=0)
    p = load_build(run.player, snap)
    run.room.interactables = []
    run.enemies = []
    run.bullets = []
    zone = max((z for z in run.level.zones if z.kind in ("boss", "pylon", "exit", "start")),
               key=lambda z: z.rect.width * z.rect.height)  # the biggest open zone: the boss arena, not started
    from game.settings import set_room_rect
    set_room_rect(zone.rect)
    p.pos = V(zone.rect.centerx - 250, zone.rect.centery)
    rng = p.weapon.d["range"] * p.stats["range"]
    dist = max(120, min(320, rng * 0.55))
    melee = bool(p.weapon.d.get("melee"))
    if melee:  # a blade: the dummies stand inside its reach, and the build stays put (Blink Strike would carry it off)
        dist = p.weapon.d["reach"] * p.reach_mult() * 0.6
    start = V(p.pos)
    eid = sorted(floor_enemies(fi), key=lambda e: C.ENEMIES[e]["hp"])[len(floor_enemies(fi)) // 2]
    dummies = []
    for i in range(group):
        off = V(0, 0) if i == 0 else V((i % 2) * 40 - 20, (i - 2.5) * 46)
        e = Enemy(run, eid, p.pos + V(dist, 0) + off, None)
        e.resist = 0
        e.max_hp = 1e9  # a dummy never dies: on-kill items would otherwise chain every frame and inflate DPS
        e.spawn_t = 0
        e.active = True
        dummies.append(e)
    homes = [V(e.pos) for e in dummies]
    run.enemies = list(dummies)
    hp0 = run.stats["damage"]
    inp = dict(move=V(), aim=V(dummies[0].pos), fire=True, pressed=set(), focus=False)
    for fr in range(int(secs * 60)):
        pressed = {"special"} if p.special_cd <= 0 else set()
        run.update(1 / 60, {0: dict(inp, pressed=pressed)})
        if melee:
            p.pos = V(start)
        for e, home in zip(dummies, homes):
            e.stun_t = 1.0
            e.active = True
            e.dead = False
            e.hp = e.max_hp * 0.6  # below the Steel Ruler's 90% line, like most of a fight (and never 0)
            e.pos = V(home)
            if e not in run.enemies:
                run.enemies.append(e)
        run.bullets = [b for b in run.bullets if b.owner != "enemy"]
    return (run.stats["damage"] - hp0) / secs, run, p, eid


def boss_for(fi, sub, met=None):
    """The boss of that stage: the one the bot met there, else the floor's list (the Void's pylons have none)."""
    bid = (met or {}).get(f"{fi}-{sub}")
    if bid in C.BOSSES:
        return bid
    f = C.FLOORS[fi]
    if f.get("style") == "void":
        return None
    if f.get("style") == "vault":
        return "golden" if sub >= 3 else C.VAULT_GUARDS[sub % len(C.VAULT_GUARDS)]
    return f["bosses"][sub % len(f["bosses"])]


def report(char, seed, minutes, secs, meta, saved=None):
    """saved: a previous --json output for this character: re-test its builds instead of playing again."""
    t0 = time.time()
    if saved:
        snaps, fights, met = saved["snaps"], saved.get("fights", {}), saved.get("bosses", {})
        prun = type("R", (), dict(over=saved.get("over"), time=saved.get("time", 0),
                                  final_beaten=saved.get("final", False)))()
    else:
        snaps, fights, prun = progress(char, seed, minutes, meta)
        met = getattr(prun, "boss_ids", {})
    papp = A.fresh_app(f"bal_probe_{os.getpid()}")
    rows = []
    for sn in snaps:
        if sn.get("final"):
            continue
        dps1, run, p, eid = probe(papp, sn, secs, 1)
        dps5, *_ = probe(papp, sn, secs, 5)
        fi = sn["floor"]
        pool = floor_enemies(fi)
        hm = run.hp_mult() * run.coop_hp_scale()
        avg_hp = statistics.mean(C.ENEMIES[e]["hp"] * 1.5 * hm for e in pool)
        avg_res = statistics.mean(base_resist("enemy:" + e, C.ENEMIES[e]["hp"], fi) for e in pool) / 100
        avg_dmg = statistics.mean(C.ENEMIES[e]["dmg"] for e in pool) * run.dmg_mult()
        s = p.stats
        ehp = (p.max_hp + s["shield"]) / max(0.05, (1 - s["armor"]) * (1 - s["block"]))
        bid = boss_for(fi, sn["sub"], met)
        boss_t = None
        if bid:
            bd = C.BOSSES[bid]
            bhp = bd["hp"] * run.hp_mult() * run.late_hp() * run.coop_boss_scale() * BOSS_HP_EASE
            bres = base_resist("boss:" + bid, floor_idx=fi, final=bool(bd.get("final"))) / 100
            boss_t = bhp / max(1e-6, dps1 * (1 - bres))
        rows.append(dict(stage=f"F{fi + 1}-{sn['sub'] + 1}", t=sn["t"], lvl=sn.get("level", 1),
                         items=sum(sn["items"].values()), qst=quest_items(sn["items"]),
                         boons=sum(b[1] for b in sn["boons"].values()), gun=run.player.weapon.id,
                         dmg=round(p.damage_mult(), 2), rate=round(s["firerate"], 2), proj=s["proj"],
                         crit=round(s["crit"], 2), dps1=round(dps1), dps5=round(dps5),
                         ttk=round(avg_hp / max(1e-6, dps1 * (1 - avg_res)), 2), boss=bid,
                         boss_t=None if boss_t is None else round(boss_t, 1),
                         fight=fights.get(f"{fi}-{sn['sub']}"), ehp=round(ehp), regen=round(s["regen"], 1),
                         hits=round(ehp / max(1e-6, avg_dmg), 1)))
    return rows, dict(char=char, over=prun.over, time=round(prun.time), final=bool(prun.final_beaten),
                      secs=round(time.time() - t0), snaps=snaps, fights=fights, bosses=met)


def show(rows, info):
    print(f"\n== {info['char']}: run {info['over'] or 'stopped'} at {info['time']} s game time"
          f"{' (final beaten)' if info['final'] else ''}, {info['secs']} s real")
    hdr = (f"{'stage':6} {'t':>5} {'lvl':>3} {'itm':>3} {'qst':>3} {'upg':>3} {'gun':10} {'dmg':>4} {'rate':>4} {'prj':>3} {'crit':>4} "
           f"{'dps1':>6} {'dps5':>6} {'ttk':>5} {'boss':>8} {'fight':>5} {'ehp':>5} {'rgn':>4} {'hits':>5}")
    print(hdr)
    for r in rows:
        print(f"{r['stage']:6} {r['t']:>5} {r.get('lvl', 1):>3} {r['items']:>3} {r.get('qst', 0):>3} {r['boons']:>3} {r['gun'][:10]:10} {r['dmg']:>4} "
              f"{r['rate']:>4} {r['proj']:>3} {r['crit']:>4} {r['dps1']:>6} {r['dps5']:>6} {r['ttk']:>5} "
              f"{'' if r['boss_t'] is None else r['boss_t']:>8} {'' if r['fight'] is None else r['fight']:>5} "
              f"{r['ehp']:>5} {r['regen']:>4} {r['hits']:>5}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chars", default="ham")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--minutes", type=float, default=70)
    ap.add_argument("--probe", type=float, default=6)
    ap.add_argument("--meta", default="", help="mirror upgrades, e.g. vitality=5,might=5")
    ap.add_argument("--json", default=None)
    ap.add_argument("--reprobe", default=None, help="a previous --json file: re-test its builds, no new run")
    ap.add_argument("--no-quests", action="store_true", help="the bot never uses the quest board (the baseline)")
    ap.add_argument("--ref-gun", default=None, help="probe every build with this gun (e.g. revolver): build power "
                                                     "without the luck of which gun was found")
    a = ap.parse_args()
    global REF_GUN
    REF_GUN = a.ref_gun
    if a.no_quests:
        os.environ["GG_BOT_NO_QUESTS"] = "1"
    meta = {k: int(v) for k, v in (kv.split("=") for kv in a.meta.split(",") if kv)}
    out = {}
    from collections import Counter
    for i, ch in enumerate(a.chars.split(",")):
        ITEM_LOG.clear()
        QUEST_LOG.clear()
        saved = json.load(open(a.reprobe, encoding="utf-8"))[ch]["info"] if a.reprobe else None
        rows, info = report(ch, a.seed + i, a.minutes, a.probe, meta, saved)
        show(rows, info)
        src = Counter(x["src"] for x in ITEM_LOG)
        rar = Counter(x["rarity"] for x in ITEM_LOG)
        per_floor = Counter(x["f"] + 1 for x in ITEM_LOG)
        dup = sum(1 for k, v in Counter(x["iid"] for x in ITEM_LOG).items() if v > 1)
        print(f"   items {len(ITEM_LOG)}  by source {dict(src)}\n   by rarity {dict(rar)}  per floor "
              f"{dict(sorted(per_floor.items()))}  items held twice or more: {dup}")
        print(f"   quests ({'off: --no-quests' if a.no_quests else 'on'}), per floor taken / done / failed:")
        for fl in sorted({x[0] for x in QUEST_LOG}):
            got = {k: [f"{x[2]}{'*' if x[3] == 'greater' else ''}" for x in QUEST_LOG if x[0] == fl and x[1] == k]
                   for k in ("taken", "done", "failed")}
            print(f"     F{fl + 1}: " + "  ".join(f"{k} {len(v)} ({', '.join(v)})" for k, v in got.items()))
        out[ch] = dict(rows=rows, info=info, items=list(ITEM_LOG), quests=list(QUEST_LOG))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)


if __name__ == "__main__":
    main()
