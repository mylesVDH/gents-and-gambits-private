"""New content: every active item, the item synergies and daily runs (same floors for everyone).

    python tools/contenttest.py
"""
import math
import os
import random
import sys
import traceback

os.environ.setdefault("GG_NO_UPNP", "1")
os.environ.setdefault("GG_RAISE", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ONLY = sys.argv[1:]  # section names to run (all when empty), e.g. `contenttest.py "ability cards a"`
sys.argv = ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
from game import content as C  # noqa: E402
from game import abilities as AB  # noqa: E402
from game.session import Session  # noqa: E402
from game.run import Run  # noqa: E402
from game.scenes import GameScene  # noqa: E402
from game.util import V  # noqa: E402
from game.entities import Bullet  # noqa: E402


def new_run(app, opts, seed=1):
    random.seed(seed)
    s = Session.solo(app)
    run = Run(app, s.roster(), 1, opts, 0)
    sc = GameScene(app, run, s, autopilot=A.Bot())
    app.set_scene(sc)
    return run, sc


def actives(app):
    ok = True
    for aid in C.ACTIVES:
        run, sc = new_run(app, {"start_floor": 1, "god": True})
        for _ in range(60 * 25):  # until a fight is on
            app.step(1 / 60, [])
            if sum(1 for e in run.enemies if e.active) >= 3:
                break
        me = run.player
        me.active, me.active_cd = aid, 0.0
        hp0 = sum(e.hp for e in run.enemies)
        me.use_active(run, me.pos + V(100, 0))
        for _ in range(90):
            app.step(1 / 60, [])
        used = me.active_cd > 0
        print(f"  {aid:10s} used: {'OK' if used else 'FAIL'}   enemy HP {hp0:.0f} -> {sum(e.hp for e in run.enemies):.0f}"
              f"   allies {len(run.allies)}  hazards {len(run.hazards)}  shield {me.hit_shield}")
        ok &= used
    return ok


def synergies(app):
    ok = True
    run, sc = new_run(app, {"start_floor": 0, "god": True})
    me = run.player
    for sd in C.SYNERGIES:
        me.items, me.item_order = {}, []
        me.recalc()
        before = dict(me.stats)
        run.give_item(sd["items"][0], me, quiet=True)
        mid = list(me.synergies)
        run.give_item(sd["items"][1], me, quiet=True)
        on = sd["id"] in me.synergies and sd["id"] not in mid
        toast = any("Synergy!" in t[0] and sd["name"] in t[0] for t in me.toasts)
        grew = all(me.stats[k] > before[k] for k in sd.get("stats", {}))
        print(f"  {sd['name']:18s} on: {'OK' if on else 'FAIL'}  toast: {'OK' if toast else 'FAIL'}  "
              f"stats: {'OK' if grew else 'FAIL'}")
        ok &= on and toast and grew
        me.toasts = []
    return ok


def layout(run):
    return sorted((c, r.kind, r.reward, len(r.obstacles)) for c, r in run.rooms.items())


def daily(app):
    seed = 20261128
    a, _ = new_run(app, {"mode": "daily", "seed": seed}, seed=1)
    la = layout(a)
    random.seed(999)  # play differently in between: the floor must not change
    for _ in range(200):
        random.random()
    b, _ = new_run(app, {"mode": "daily", "seed": seed}, seed=77)
    lb = layout(b)
    c, _ = new_run(app, {"mode": "daily", "seed": seed + 1}, seed=1)
    same = la == lb
    differs = la != layout(c)
    # the next subfloor too, after different amounts of play
    for r_, n in ((a, 10), (b, 500)):
        for _ in range(n):
            random.random()
        r_.next_floor()
    same2 = layout(a) == layout(b)
    print(f"  same seed, same first floor: {'OK' if same else 'FAIL'}; next subfloor too: {'OK' if same2 else 'FAIL'};"
          f" another day differs: {'OK' if differs else 'FAIL'}")
    return same and same2 and differs


def fresh_fight(app, extra_items=(), boons=None):
    """A sealed room on F2 with one plain enemy standing still, and the player holding these items."""
    from game.enemies import Enemy
    run, sc = new_run(app, {"start_floor": 1, "god": True})
    me = run.player
    me.god = False
    for iid in extra_items:
        run.give_item(iid, me, quiet=True)
    for bid, v in (boons or {}).items():
        me.boons[bid] = [v, 1, 0]
    me.recalc()
    run.room.interactables, run.room.obstacles, run.room.pits = [], [], []
    run.room.cleared, run.room.waves_left, run.room.trickle = False, 0, 0
    run.enemies = []
    e = Enemy(run, "default", me.pos + V(250, 0), None)
    e.spawn_t, e.active, e.resist = 0, True, 0
    e.hp = e.max_hp = 10 ** 6
    run.enemies.append(e)
    return run, me, e


def new_content(app):
    """v0.14's items, upgrades and elites each do what their card says."""
    from game.entities import Bullet
    from game.enemies import Enemy
    res = {}
    # Eraser: a kill wipes nearby enemy bullets
    run, me, e = fresh_fight(app, ["eraser"])
    run.bullets.append(Bullet(e.pos + V(30, 0), V(0, 0), 5, "enemy", (255, 0, 0), 6, 900))
    e.hp = 1
    run.damage_enemy(e, 50, src=me)
    res["eraser"] = not any(b.alive and b.owner == "enemy" for b in run.bullets)
    # Highlighter: hits mark the enemy, and marked enemies take +8% (compared with no Highlighter)
    run, me, e = fresh_fight(app)
    hp = e.hp
    run.damage_enemy(e, 100, src=me)
    plain = hp - e.hp
    run, me, e = fresh_fight(app, ["highlighter"])
    hp = e.hp
    run.damage_enemy(e, 100, src=me)
    res["highlighter"] = abs((hp - e.hp) / plain - 1.08) < 0.01 and run.time < e.mark_until
    # Stapler: some hits pin the enemy
    run, me, e = fresh_fight(app, ["stapler"])
    for _ in range(200):
        run.on_hit_procs(e, 10, False, 1.0, None, me)
    res["stapler"] = e.stun_t > 0
    # Thermos: +15 HP, and a new room heals 3
    run, me, e = fresh_fight(app, ["thermos"])
    me.hp = 50
    room = next(r for r in run.rooms.values() if not r.visited and r.kind == "combat")
    run.enter_room(room, "N")
    res["thermos"] = me.max_hp == 115 and abs(me.hp - 53) < 0.01
    # Umbrella: the first hit in a room is blocked, the second one lands
    run, me, e = fresh_fight(app, ["umbrella"])
    run.enter_room(next(r for r in run.rooms.values() if not r.visited), "N")
    a = me.hurt(10, run)
    me.inv = 0
    b = me.hurt(10, run)
    res["umbrella"] = (a is False) and (b is True)
    # Time-Out Card: once per floor
    run, me, e = fresh_fight(app, ["timeout"])
    me.hp = 5
    me.hurt(50, run)
    saved = not me.dead and abs(me.hp - me.max_hp * 0.3) < 1 and e.stun_t > 2
    me.inv, me.hp = 0, 5
    me.hurt(50, run)
    res["timeout"] = saved and me.dead
    # Fidget Spinner: a dash fires a ring
    run, me, e = fresh_fight(app, ["fidget"])
    n0 = len(run.bullets)
    me.start_dash(run, V(1, 0))
    res["fidget"] = len(run.bullets) - n0 == 8
    # Metronome: +15% fire rate after 3 s of firing
    run, me, e = fresh_fight(app, ["metronome"])
    me.fire_hold = 3.5
    res["metronome"] = abs(me.metronome_mult() - 1.15) < 1e-6
    # Lunchbox: room clears sometimes drop a heart
    random.seed(4)
    hearts = 0
    for i in range(40):
        run, me, e = fresh_fight(app, ["lunchbox"])
        random.seed(100 + i)  # (fresh_fight seeds the same run every time)
        run.enemies = []
        run.room.reward = "gold"
        run.clear_room()
        hearts += sum(1 for pk in run.room.pickups if pk.kind == "heart")
    res["lunchbox"] = 4 <= hearts <= 20
    # Valedictorian Sash
    run, me, e = fresh_fight(app, ["sash"])
    res["sash"] = abs(me.stats["dmg"] - 1.08) < 1e-6 and me.max_hp == 110
    # upgrades
    run, me, e = fresh_fight(app, boons={"inf_kindling": 10})
    hp = e.hp
    run.damage_enemy(e, 100, src=me)
    plain = hp - e.hp
    e.burn_t = 2.0
    hp = e.hp
    run.damage_enemy(e, 100, src=me)
    res["inf_kindling"] = abs((hp - e.hp) / plain - 1.10) < 0.01
    run, me, e = fresh_fight(app, boons={"fr_brittle": 100})
    e.chill_t = 2.0
    hp = e.hp
    run.damage_enemy(e, 100, src=me)
    res["fr_brittle"] = (hp - e.hp) > 150
    run, me, e = fresh_fight(app, boons={"gr_halo": 20})
    me.hp = 50
    me.heal(10, run)
    res["gr_halo"] = abs(me.hp - 62) < 0.01
    run, me, e = fresh_fight(app, boons={"bw_stand": 20})
    me.hp = 20
    me.hurt(10, run)
    res["bw_stand"] = abs(me.hp - 12) < 0.01
    run, me, e = fresh_fight(app, boons={"ch_theory": 15})
    res["ch_theory"] = me.stats["bounce"] == 1 and abs(me.stats["shot_speed"] - 1.15) < 1e-6
    run, me, e = fresh_fight(app, boons={"md_lucky": 100})
    g0 = me.gold
    pk = run.make_pickup(me.pos, "coin", 5)
    run.collect(pk, me)
    res["md_lucky"] = me.gold - g0 == int(10 * C.GOLD_GAIN)  # a doubled coin of 5, x GOLD_GAIN
    # Second Wind: one extra life at exactly the HP on its card (it used to add 40% on top)
    run, me, e = fresh_fight(app)
    run.apply_boon(me, "gr_defy", 0)
    me.inv, me.hp = 0, 5  # (picking an upgrade gives a moment of invulnerability)
    me.hurt(50, run)
    first = not me.dead and abs(me.hp - me.max_hp * me.boon("gr_defy") / 100) < 1
    me.inv, me.hp = 0, 5
    me.hurt(50, run)
    res["gr_defy"] = first and me.dead and me.boon("gr_defy") == 20
    # Recess: enemy bullets at half speed
    run, me, e = fresh_fight(app)
    me.active, me.active_cd = "recess", 0
    sp = run.enemy_bullet_speed()
    me.use_active(run, me.pos + V(100, 0))
    res["recess"] = abs(run.enemy_bullet_speed() - sp * 0.5) < 1e-6
    # Field Trip: a blink toward the cursor
    run, me, e = fresh_fight(app)
    me.active, me.active_cd = "fieldtrip", 0
    p0 = V(me.pos)
    me.use_active(run, me.pos + V(0, 200))
    res["fieldtrip"] = 150 < me.pos.distance_to(p0) < 330
    # elites
    run, me, e = fresh_fight(app)
    b = Enemy(run, "default", me.pos + V(300, 100), "brood")
    b.spawn_t, b.active = 0, True
    run.enemies.append(b)
    run.kill_enemy(b, src=me)
    res["brood"] = sum(1 for x in run.enemies if x.minion and not x.dead) >= 2
    for k, v in res.items():
        print(f"  {k:13s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def pick(run, p, i):
    """Choose in a picker as a player would, after its short input lock."""
    if p.boon_choice:
        p.boon_choice["opened"] = -99.0
    run.choose_boon(p, i)


def levels(app):
    """Player levels: kills give XP, a level-up banks a pick, the picker opens once the room is clear and offers 3
    different non-boss items; two banked levels are picked one after the other; minions give a quarter."""
    from game.enemies import Enemy
    res = {}
    run, me, e = fresh_fight(app)
    me.first_level_done = True  # (the first level-up of a run is 3 blessings: see blessing_levels)
    need = C.need_xp(1)
    res["starts at level 1"] = me.level == 1 and me.xp == 0 and me.level_bank == 0
    run.give_xp(need / run.xp_mult())  # every gain is x xp_mult (XP_GAIN, XP_SOLO alone)
    res["level 2 after need_xp(1)"] = me.level == 2 and me.level_bank == 1
    run.room.cleared = False
    for _ in range(5):
        run.update(1 / 60, {})
    res["no pick mid-fight"] = not me.boon_choice
    run.enemies = []
    run.room.cleared = True
    for _ in range(3):
        run.update(1 / 60, {})
    bc = me.boon_choice or {}
    offers = [o[0] for o, t in zip(bc.get("offers", []), bc.get("types", [])) if t == "item"]
    res["picker opens when clear"] = bc.get("kind") == "level"
    res["2 different non-boss items + a blessing"] = len(set(offers)) == 2 and all(
        C.ITEMS[i]["rarity"] != "boss" for i in offers) and bc["types"].count("boon") == 1
    n0 = sum(me.items.values())
    pick(run, me, 1)
    res["pick gives that item"] = sum(me.items.values()) == n0 + 1 and me.items.get(offers[1]) and \
        not me.boon_choice and me.level_bank == 0
    run.give_xp((C.need_xp(2) + C.need_xp(3) + 0.01) / run.xp_mult())  # (+0.01: float rounding)
    res["two levels bank two picks"] = me.level == 4 and me.level_bank == 2
    for _ in range(3):
        run.update(1 / 60, {})
    pick(run, me, 0)
    for _ in range(3):
        run.update(1 / 60, {})
    res["second pick follows"] = bool(me.boon_choice) and me.boon_choice.get("kind") == "level"
    pick(run, me, 0)
    res["bank empty"] = me.level_bank == 0
    # kill XP: spawn cost, minions a quarter
    run, me, e = fresh_fight(app)
    cost = C.ENEMIES["default"]["cost"]
    e.hp = 1
    run.damage_enemy(e, 50, src=me)
    res["kill gives its cost x1.1 (x1.25 solo)"] = C.XP_GAIN == 1.1 and C.XP_SOLO == 1.25 and abs(me.xp - cost * 1.375) < 1e-6
    m = Enemy(run, "default", me.pos + V(200, 0), minion=True)
    m.spawn_t, m.active, m.resist = 0, True, 0
    run.enemies.append(m)
    x0 = me.xp
    m.hp = 1
    run.damage_enemy(m, 50, src=me)
    res["minion gives a quarter"] = abs((me.xp - x0) - cost * 0.25 * run.xp_mult()) < 1e-6
    for k, v in res.items():
        print(f"  {k:28s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def blessing_levels(app):
    """God blessings come from level-ups: 2 items + 1 blessing card (the first level of a run: 3 blessings from 3
    gods), taking one applies it like the old orb, and no god orb is ever placed."""
    import inspect
    from game import dungeon as D
    from game.entities import BoonOrb
    from game.settings import set_room_size
    res = {}
    run, me, e = fresh_fight(app)
    me.first_level_done = True

    def open_level(p):
        p.level_bank = max(1, p.level_bank)
        p.boon_choice = None
        run.open_level_choice(p)
        return p.boon_choice

    ok = True
    for _ in range(40):
        bc = open_level(me)
        items = [o[0] for o, t in zip(bc["offers"], bc["types"]) if t == "item"]
        ok &= len(bc["offers"]) == 3 and bc["types"].count("boon") == 1 and len(set(items)) == 2
    res["normal level: 2 distinct items + 1 blessing"] = ok
    # the first level of a fresh player: 3 blessings from 3 different gods; the second level has 1
    run, me, e = fresh_fight(app)
    res["first_level_done starts False"] = me.first_level_done is False
    bc = open_level(me)
    gods = [C.BOONS[o[0]]["god"] for o in bc["offers"]]
    res["first level: 3 blessings, 3 gods"] = bc["types"] == ["boon"] * 3 and len(set(gods)) == 3
    pick(run, me, 0)
    res["first level done after taking it"] = me.first_level_done is True
    bc = open_level(me)
    res["second level: 1 blessing"] = bc["types"].count("boon") == 1 and len(bc["offers"]) == 3
    me.boon_choice = None
    # taking the blessing card applies it like apply_boon; taking an item card still gives the item
    run, me, e = fresh_fight(app)
    me.first_level_done = True
    me.level_bank = 2
    bc = open_level(me)
    bi = bc["types"].index("boon")
    bid, ri = bc["offers"][bi]
    slot = C.BOONS[bid]["slot"]
    bank0 = me.level_bank
    pick(run, me, bi)
    res["blessing card applies the blessing"] = me.boons.get(bid, [0, 0])[1] == 1 and not me.boon_choice and         (slot == "passive" or me.slots.get(slot) == bid) and me.inv >= 1.0
    res["blessing card consumes one banked level"] = me.level_bank == bank0 - 1
    bc = open_level(me)
    ii = bc["types"].index("item")
    iid = bc["offers"][ii][0]
    n0 = sum(me.items.values())
    pick(run, me, ii)
    res["item card still gives the item"] = sum(me.items.values()) == n0 + 1 and me.items.get(iid, 0) >= 1
    # a god with nothing left still yields a blessing (from another god)
    run, me, e = fresh_fight(app)
    me.first_level_done = True
    for bid, d in C.BOONS.items():
        if d["god"] == "frost" and d.get("unique"):
            me.boons[bid] = [1, 1, 0]
    ok = True
    for _ in range(60):
        r = run.roll_blessing(me, god="frost")
        ok &= r is not None and r[0] in C.BOONS and r[1] in (0, 1, 2, 3)
        r = run.roll_blessing(me, exclude_gods=("frost",))
        ok &= r is not None and C.BOONS[r[0]]["god"] != "frost"
    res["roll_blessing: valid when a god is exhausted"] = ok
    for bid, d in C.BOONS.items():
        if d.get("unique"):
            me.boons[bid] = [1, 1, 0]
    for _ in range(20):
        bc = open_level(me)
        ok &= len(bc["offers"]) == 3 and bc["types"].count("boon") <= 1
        for o, t in zip(bc["offers"], bc["types"]):
            ok &= (o[0] in C.BOONS) if t == "boon" else (o[0] in C.ITEMS)
    res["level picker valid when blessings run out"] = ok
    # co-op: player 2's pick changes player 2 only
    random.seed(2)
    s = Session.solo(app)
    run2 = Run(app, s.roster() + [dict(pid=1, name="B", char="mika", upgrades={})], 1, {"start_floor": 1}, 0)
    a, b = run2.players
    a.god = b.god = False
    a.first_level_done = b.first_level_done = True
    run = run2
    b.level_bank = 1
    bcb = open_level(b)
    bi = bcb["types"].index("boon")
    bid = bcb["offers"][bi][0]
    pick(run2, b, bi)
    res["co-op: player 2's blessing is theirs"] = bid in b.boons and bid not in a.boons and not a.boons
    # an old orb-style picker still applies
    run, me, e = fresh_fight(app)
    run.open_boon_choice("frost", me)
    obid = me.boon_choice["offers"][0][0]
    pick(run, me, 0)
    res["old orb picker still applies"] = me.boons.get(obid, [0, 0])[1] == 1 and not me.boon_choice
    # no orbs, no blessing rooms
    ok = True
    for fl in range(30):
        rooms = D.generate_floor(8, fl % 6, None, None)
        ok &= all(r.reward != "boon" for r in rooms.values())
    res["30 floors: no room has reward boon"] = ok
    ok = True
    for fl in range(4):
        random.seed(50 + fl)
        r3, sc3 = new_run(app, {"start_floor": fl % 3, "god": True})
        ok &= not any(isinstance(i, BoonOrb) for rm in r3.rooms.values() for i in rm.interactables)
        for rm in list(r3.rooms.values()):
            if rm.kind not in ("combat", "boss"):
                continue
            r3.room = rm
            set_room_size(rm.size)
            r3.enemies = []
            r3.clear_room()
            ok &= not any(isinstance(i, BoonOrb) for i in rm.interactables)
    res["no BoonOrb placed in first/boss/reward rooms"] = ok
    res["BoonOrb( absent from run.py"] = "BoonOrb(" not in inspect.getsource(sys.modules["game.run"])
    for k, v in res.items():
        print(f"  {k:46s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def sources(app):
    """Option A: chests, treasure, challenge, altar, slots and reward rooms give XP / coins, never items."""
    from game.entities import Chest, Altar, Shrine, Pedestal
    import game.entities as EN
    res = {}

    def items_on_offer(run, room=None):
        room = room or run.room
        return [i for i in room.interactables if isinstance(i, Pedestal) and i.kind == "item"]

    def xp_drops(run, room=None):
        return [k for k in (room or run.room).pickups if k.kind == "xp"]

    run, me, e = fresh_fight(app)
    pk = run.make_pickup(me.pos, "xp", 0.5)
    run.collect(pk, me)
    res["xp pickup gives its share"] = abs(me.xp - 0.5 * C.need_xp(1) * run.xp_mult()) < 1e-6
    run, me, e = fresh_fight(app)
    me.keys = 2
    ch = Chest(me.pos + V(40, 0), "small", cost_key=1)
    run.room.interactables.append(ch)
    random.seed(3)
    ch.interact(run, me)
    res["key chest: XP, no item"] = not items_on_offer(run) and bool(xp_drops(run))
    run, me, e = fresh_fight(app)
    al = Altar(me.pos + V(60, 0))
    run.room.interactables.append(al)
    al.interact(run, me)
    res["altar: XP, no item"] = not items_on_offer(run) and bool(xp_drops(run))
    run, me, e = fresh_fight(app)
    room = next((r for r in run.rooms.values() if r.kind == "treasure"), None)
    if room is not None:
        run.populate(room)
        res["treasure: XP, no item"] = not items_on_offer(run, room) and bool(xp_drops(run, room))
    run, me, e = fresh_fight(app)
    run.room.kind = "challenge"
    run.enemies = []
    run.clear_room()
    res["challenge: XP + coins, no item"] = not items_on_offer(run) and bool(xp_drops(run)) and any(
        k.kind == "coin" for k in run.room.pickups)
    run, me, e = fresh_fight(app)
    run.room.reward = "xp"
    run.enemies = []
    run.clear_room()
    res["xp reward room"] = bool(xp_drops(run)) and not items_on_offer(run)
    run, me, e = fresh_fight(app)
    sh = Shrine(me.pos + V(60, 0))
    run.room.interactables.append(sh)
    me.gold = 999
    orig = EN.roll
    EN.roll = lambda *a, **k: True  # a win
    sh.interact(run, me)
    for _ in range(60):
        sh.update(1 / 60, run)
    EN.roll = orig
    res["slots: no item"] = not items_on_offer(run) and (bool(xp_drops(run)) or any(
        k.kind == "coin" for k in run.room.pickups))
    import game.dungeon as DG
    res["no item rooms rolled"] = "item" not in dict(DG.REWARD_WEIGHTS)
    for k, v in res.items():
        print(f"  {k:30s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def picker_safe(app):
    """In an upgrade / level picker you can't be hurt, chilled or knocked about, enemies go for a teammate instead,
    and you get 1 s of invulnerability after you pick."""
    random.seed(1)
    s = Session.solo(app)
    roster = s.roster() + [dict(pid=1, name="B", char="mika", upgrades={})]
    run = Run(app, roster, 1, {"start_floor": 1}, 0)
    a, b = run.players
    a.god = b.god = False
    b.pos = a.pos + V(400, 0)
    res = {}
    for kind in ("upgrade", "level"):
        a.inv = 0
        if kind == "upgrade":
            run.open_boon_choice("frost", a)
        else:
            a.level_bank = 1
            run.open_level_choice(a)
        hp = a.hp
        res[f"{kind}: no damage"] = a.hurt(30, run) is False and a.hp == hp
        a.chill_t, a.vel = 1.5, V(900, 0)
        a.update(1 / 60, run, {})
        res[f"{kind}: no chill or knockback"] = a.chill_t == 0 and a.vel.length() < 1
        res[f"{kind}: enemies go for the teammate"] = run.target_player(a.pos + V(5, 0)) is b
        pick(run, a, 0)
        res[f"{kind}: 1 s invulnerable after"] = a.inv >= 1.0 and not a.boon_choice
    for k, v in res.items():
        print(f"  {k:38s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def quest_defs(app):
    from game import quests as Q
    from game.entities import random_item
    res = {}
    fields = ("name", "desc", "fail", "track", "target")
    tracks = {"elites", "kills", "chests", "boss_clean", "no_down", "sweep", "speed", "survive"}
    res["main entries"] = len(Q.MAIN) == 7 and all(
        all(f in d for f in fields) and d["track"] in tracks for d in Q.MAIN.values())
    res["greater entries"] = len(Q.GREATER) == 6 and all(
        all(f in d for f in fields) and d["track"] in tracks and d["handicap"] and d["mod"]
        for d in Q.GREATER.values())
    res["quest items defined"] = all(i in C.ITEMS and C.ITEMS[i]["rarity"] == "quest" for i in Q.QUEST_ITEMS)
    res["not in pools"] = not any(i in pool for pool in C.ITEM_POOLS.values() for i in Q.QUEST_ITEMS)
    run, sc = new_run(app, {"start_floor": 1, "god": True})
    me = run.player
    qi = set(Q.QUEST_ITEMS)
    drawn = {random_item(r, run) for r in ("common", "uncommon", "legendary") for _ in range(2000)}
    res["random_item clean"] = not (drawn & qi)
    seen = set()
    for _ in range(300):
        run.open_level_choice(me)
        seen |= {o[0] for o in me.boon_choice["offers"]}
        me.boon_choice = None
    res["level picks clean"] = not (seen & qi)
    shop = set()
    for _ in range(50):
        room = run.rooms[(0, 0)]
        room.kind, room.interactables = "shop", []
        run.populate(room)
        shop |= {getattr(it, "ident", None) for it in room.interactables}
    res["shop clean"] = not (shop & qi)
    res["no raw +40% dmg"] = all(C.ITEMS[i].get("stats", {}).get("dmg", 0) < 0.4 for i in qi)
    res["quest giver art"] = run.assets.get("NPC/Quest Giver", 120).get_height() > 100
    log = Q.QuestLog(run)
    res["QuestLog skeleton"] = log.active == [] and log.offers == []
    # item effects
    run2, me2, e = fresh_fight(app, ("qmedal", "qovertime", "qboots", "qtrophy"))
    res["medal blank"] = me2.blanks_per_floor == 2 + me2.meta.get("blanks", 0) // 2 + 1
    res["overtime dash"] = me2.stats["dash"] >= 2
    me2.chill_t = 2.0
    me2.update(1 / 60, run2, {})
    res["boots no chill"] = me2.chill_t == 0
    e.elite, e.resist = "swift", 0
    hp = e.hp
    run2.damage_enemy(e, 100, src=me2)
    with_trophy = hp - e.hp
    e.hp = hp
    me2.items.pop("qtrophy")
    run2.damage_enemy(e, 100, src=me2)
    plain = hp - e.hp
    res["trophy +20% vs elite"] = plain > 0 and abs(with_trophy / plain - 1.2) < 0.01
    # Battle Standard: a room clear gives everyone +15% fire rate for 10 s
    run3, me3, _e = fresh_fight(app, ("qstandard",))
    def delay(p):
        w = p.weapons[p.cur]
        w.cool, w.reload_t, w.mag_left = 0, 0, 99
        w.try_fire(p, run3, 0.0)
        return w.cool

    run3.enemies = []
    d0 = delay(me3)
    run3.clear_room()
    res["standard on"] = abs(me3.standard_t - 10.0) < 0.01 and abs(d0 / delay(me3) - 1.15) < 0.01
    me3.tick_timers(10.5, run3)
    res["standard off"] = me3.standard_t == 0 and abs(delay(me3) - d0) < 1e-6
    # Unbreakable: a hit shield on entering a boss fight (not other rooms), spent by a hit
    me3.god = False
    me3.items["qunbreak"] = 1
    me3.recalc()
    me3.hit_shield = 0
    kind0 = run3.room.kind
    run3.room.kind = "combat"
    run3.enter_room(run3.room, None)
    plain_room = me3.hit_shield == 0
    run3.room.kind = "boss"
    run3.enter_room(run3.room, None)
    run3.room.kind = kind0
    res["unbreakable shield"] = plain_room and me3.hit_shield >= 1
    me3.inv = me3.sick_t = me3.dash_t = 0
    hp = me3.hp
    me3.hurt(20, run3)
    res["unbreakable absorbs"] = me3.hit_shield == 0 and me3.hp == hp
    # Golden Ledger: exactly one free item in a new shop
    run4, me4, _e = fresh_fight(app, ("qledger",))
    room = run4.rooms[(0, 0)]
    room.kind, room.interactables = "shop", []
    run4.populate(room)
    peds = [i for i in room.interactables if getattr(i, "kind", "") == "item"]
    res["ledger one free"] = sum(1 for i in peds if i.price == 0 and i.free) == 1
    room2 = next(r for c, r in run4.rooms.items() if c != (0, 0))  # the floor's second shop: no free item
    room2.kind, room2.interactables = "shop", []
    run4.populate(room2)
    res["ledger once a floor"] = not any(getattr(i, "free", False) for i in room2.interactables)
    run4.floor_idx += 1  # a new floor: free again
    room2.interactables = []
    run4.populate(room2)
    res["ledger next floor"] = sum(1 for i in room2.interactables if getattr(i, "free", False)) == 1
    # Pathfinder's Map: the holder's own minimap shows the whole floor, a teammate's does not (same on every machine)
    from game import ui as _ui
    run5, me5, _e = fresh_fight(app, ("qmap",))
    res["map reveals floor"] = _ui._known(run5) == set(run5.rooms)
    run5.players.append(type(me5).__new__(type(me5)))  # a teammate without the map
    run5.players[-1].items = {}
    me5.items.pop("qmap")
    run5.players[0].items = me5.items
    run5.players[-1].items = {"qmap": 1}
    res["map only for the holder"] = _ui._known(run5) != set(run5.rooms)
    for k, v in res.items():
        print(f"  {k:22s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def quest_progress(app):
    """Quests: slots, counting, failing, and the Greater handicaps (applied while active, undone after)."""
    from game.quests import GREATER as Q_GREATER
    from game.enemies import Boss
    res = {}
    run, me, e = fresh_fight(app)
    Q = run.quests
    Q.offers = [["elites", "main"], ["untouchable", "main"], ["exterminator", "main"], ["bloodmoon", "greater"]]
    res["take two mains"] = Q.take("elites") and Q.take("untouchable")
    res["third main refused"] = not Q.take("exterminator") and ["exterminator", "main"] in Q.offers
    el = Q.active[0]
    res["target solo"] = el["n"] == 12 and ["elites", "main"] not in Q.offers
    from game.enemies import Enemy
    def kill(elite):
        x = Enemy(run, "default", me.pos + V(100, 0), "blazing" if elite else None)
        x.hp = x.max_hp = 1
        run.enemies.append(x)
        run.kill_enemy(x, src=me)
    kill(False)
    res["non-elite not counted"] = el["p"] == 0
    for _ in range(12):
        kill(True)
    res["12 elites done"] = el["state"] == "done"
    ut = Q.active[1]
    b = Boss(run, "mario", me.pos + V(300, 0))
    run.enemies.append(b)
    me.inv = 0
    me.hurt(1, run)
    res["hit in boss fight fails"] = ut["state"] == "failed" and bool(ut["why"])
    base = run.dmg_mult()
    res["take greater"] = Q.take("bloodmoon") and abs(run.dmg_mult() - base * Q_GREATER["bloodmoon"]["mod"]["enemy_dmg"]) < 1e-9
    Q.on_board()
    bm = Q.active[-1]
    res["bloodmoon done, undone"] = bm["state"] == "done" and abs(run.dmg_mult() - base) < 1e-9
    # glass bones
    mx = me.max_hp
    Q.offers = [["glass", "greater"], ["famine", "greater"], ["nobody", "main"], ["ironbosses", "greater"]]
    Q.take("glass")
    res["glass -30% hp"] = me.max_hp == int(mx * 0.7) or abs(me.max_hp - mx * 0.7) <= 1
    Q.on_board()
    res["glass restored"] = me.max_hp == mx and me.stats["max_hp"] >= mx
    Q.take("famine")
    me.hp = 1
    me.heal(100, run, quiet=True)
    res["famine halves heals"] = abs(me.hp - 51) < 1e-6
    Q.on_board()
    me.hp = me.max_hp
    # nobody left behind: a Time-Out save still counts as going down
    run.give_item("timeout", me, quiet=True)
    me.god = False
    me.hp = me.max_hp
    Q.take("nobody")
    nb = Q.active[-1]
    me.inv = 0
    me.hurt(10 ** 6, run)
    res["timeout save fails nobody"] = nb["state"] == "failed" and me.hp > 0
    # iron bosses: +40% HP except the Celestial
    from game import content as C
    # (The Celestial and Ali's final are engines of their own, not Boss objects, and never read the handicap)
    import inspect
    from game import celestial as _cel, finalboss as _fb
    hp0 = Boss(run, "mario", me.pos).max_hp
    Q.take("ironbosses")
    hp1 = Boss(run, "mario", me.pos).max_hp
    res["ironbosses boss hp"] = abs(hp1 - hp0 * 1.4) < 1e-6 and "celestial" not in C.BOSSES and         "boss_hp" not in inspect.getsource(_cel) and "boss_hp" not in inspect.getsource(_fb)
    Q.on_board()
    res["handicap gone after"] = Q.mod("boss_hp") == 1.0
    def fresh(*ids):
        Q.active, Q.offers = [], [[i, "greater" if i in Q_GREATER else "main"] for i in ids]
        return [Q.take(i) for i in ids]

    # iron bosses counts its 3 bosses with a real target (the panel shows p/3 from the view)
    fresh("ironbosses")
    ib = Q.active[-1]
    Q.event("boss_kill")
    Q.event("boss_kill")
    two = ib["state"] == "active" and ib["p"] == 2
    Q.event("boss_kill")
    res["ironbosses target 3"] = ib["n"] == 3 and two and ib["state"] == "done" and Q.view()["a"][-1][3] == 3
    # sweep / speed / chests / survive / greater no_down
    fresh("sweep")
    Q.event("subfloor_end", all_cleared=True)
    still = Q.active[0]["state"] == "active"
    Q.on_board()
    res["sweep done at board"] = still and Q.active[0]["state"] == "done"
    fresh("sweep")
    Q.event("subfloor_end", all_cleared=False)
    res["sweep fails uncleared"] = Q.active[0]["state"] == "failed"
    fresh("speedrun")
    Q.event("boss_room", sub_time=100.0)
    ok = Q.active[0]["state"] == "active"
    Q.on_board()
    res["speed done at board"] = ok and Q.active[0]["state"] == "done"
    fresh("speedrun")
    Q.event("boss_room", sub_time=200.0)
    res["speed fails slow boss room"] = Q.active[0]["state"] == "failed"
    fresh("speedrun")
    run.boss_room_reached = False
    run.subfloor_started = run.time - 100
    Q.event("tick", dt=0.016)
    early = Q.active[0]["state"] == "active"
    run.subfloor_started = run.time - 160
    Q.event("tick", dt=0.016)
    res["tick fails speed at 150s"] = early and Q.active[0]["state"] == "failed"
    fresh("speedrun")
    run.boss_room_reached = True
    Q.event("tick", dt=0.016)
    res["tick ok once boss reached"] = Q.active[0]["state"] == "active"
    run.subfloor_started = run.time
    fresh("treasure")
    for _ in range(3):
        Q.event("chest")
    three = Q.active[0]["state"] == "active"
    Q.event("chest")
    res["chests count to 4"] = three and Q.active[0]["state"] == "done"
    fresh("bloodmoon")
    Q.event("down")
    res["greater no_down fails"] = Q.active[0]["state"] == "failed" and Q.mod("enemy_dmg") == 1.0
    fresh("famine")
    Q.on_board()
    res["survive done at board"] = Q.active[0]["state"] == "done" and Q.mod("heal") == 1.0
    # elite handicap: 3x the roll, capped at 0.8
    room = run.room
    c0 = run.elite_chance(room)
    fresh("elitenight")
    res["elite night 3x"] = abs(run.elite_chance(room) - min(0.8, c0 * 3)) < 1e-9 and c0 * 3 <= 0.8
    room.kind = "challenge"
    res["elite cap 0.8"] = run.elite_chance(room) <= 0.8 + 1e-9
    room.kind = "combat"
    # enemy speed handicap in steer
    e.vel = V()
    e.steer(V(100, 0), 1.0, rate=1.0)
    v0 = e.vel.x
    fresh("rush")
    e.vel = V()
    e.steer(V(100, 0), 1.0, rate=1.0)
    res["rush speeds enemies"] = abs(e.vel.x - v0 * Q_GREATER["rush"]["mod"]["enemy_speed"]) < 1e-6
    # count factor in co-op, Quest Master
    fresh("elites", "exterminator", "treasure")
    base = [q["n"] for q in Q.active]
    s2 = Session.solo(app)
    run2 = Run(app, s2.roster() + [dict(pid=1, name="B", char="mika", upgrades={})], 1, {"start_floor": 1}, 0)
    run2.quests.offers = [["elites", "main"], ["exterminator", "main"]]
    run2.quests.take("elites")
    run2.quests.take("exterminator")
    cnt = run2.coop()["count"]
    res["coop count factor"] = cnt > 1 and run2.quests.active[0]["n"] == round(12 * cnt) and \
        run2.quests.active[1]["n"] == round(250 * cnt)
    me.items["qmaster"] = 1
    fresh("elites", "treasure")
    res["qmaster 0.75"] = [q["n"] for q in Q.active] == [9, 3]
    me.items.pop("qmaster")
    # a Greater still running when the run loops ends, handicap and all; main quests carry on
    fresh("glass", "elites")
    mx2 = me.max_hp
    run.continue_loop()
    res["loop ends greater"] = Q.active[0]["state"] == "failed" and Q.active[1]["state"] == "active" and \
        Q.mod("max_hp") == 1.0 and me.max_hp > mx2
    # Treasure Hunter counts chests that are opened, not level-ups (the Firework Pack celebrates those)
    from game.entities import Chest
    fresh("treasure")
    run.give_xp(10 ** 7, [me])
    res["levelup not a chest"] = Q.active[0]["p"] == 0
    ch = Chest(me.pos + V(40, 0), "small")
    ch.interact(run, me)
    res["real chest counts"] = Q.active[0]["p"] == 1
    # Clean Sweep / Rush Hour settle when the last boss' board appears (clear_room places it before next_floor)
    from game import content as _C
    for qid in ("sweep", "rush"):
        for others_cleared in (False, True):
            fresh(qid)
            run.sub = _C.SUBFLOORS - 1
            run.room.kind = "boss"
            run.room.cleared = False
            for r in run.rooms.values():
                r.cleared = others_cleared
            run.room.cleared = False
            run.clear_room()
            st = Q.active[0]["state"]
            res[f"{qid} board check {'clean' if others_cleared else 'uncleared'}"] = st == ("done" if others_cleared else "failed")
            Q.active = []
    # Quest Master pays the XP bonus too
    run.sub = 0
    for r in run.rooms.values():
        r.cleared = False
    run.room.kind = "combat"
    me.xp, me.level = 0, 5
    Q.active = [dict(id="exterminator", kind="main", p=1, n=1, state="done", why="")]
    Q.claim([me])
    xp_plain = me.xp
    me.xp = 0
    me.items["qmaster"] = 1
    Q.active = [dict(id="exterminator", kind="main", p=1, n=1, state="done", why="")]
    Q.claim([me])
    res["qmaster pays 25% more xp"] = xp_plain > 0 and abs(me.xp - xp_plain * 1.25) < 1e-6
    me.items.pop("qmaster")
    # Iron Bosses: finished by its 3rd boss, failed when the board comes first; not offered before the Void
    fresh("ironbosses")
    Q.event("boss_kill")
    Q.on_board()
    res["ironbosses fails short at board"] = Q.active[0]["state"] == "failed" and Q.mod("boss_hp") == 1.0
    voidi = next(i for i, f in enumerate(_C.FLOORS) if f.get("style") == "void")
    seen = set()
    for fl in (voidi - 1, 0):
        run.floor_idx = fl
        for sub in range(60):
            run.sub = sub % _C.SUBFLOORS
            Q.active = []
            Q.spawn_board(run.room, me.pos + V(90, 0))
            if fl == voidi - 1:
                seen |= {o[0] for o in Q.offers}
            else:
                seen.add("")
    res["no ironbosses before the void"] = "ironbosses" not in seen
    Q.active = []
    # Unbreakable gives its hit shield in Ali's final too
    me.items["qunbreak"] = 1
    me.hit_shield = 0
    run.start_final()
    res["unbreakable in final"] = me.hit_shield >= 1
    # a run without a quest log (and a player stub on one) ignores events and handicaps
    run.quests = None
    try:
        run.quest_event("kill", elite=True)
        me.heal(5, run, quiet=True)
        me.recalc()
        res["no log: no-op"] = True
    except Exception:
        res["no log: no-op"] = False
    for k, v in res.items():
        print(f"  {k:22s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def quest_board(app):
    """The quest board: placement, taking, closing, co-op races, claiming and the quest upgrade pick."""
    from game.entities import QuestBoard, Pedestal, BoonOrb, Portal
    from game import quests as Qm
    res = {}
    random.seed(3)
    run, sc = new_run(app, {})
    me = run.player
    boards = [i for i in run.room.interactables if isinstance(i, QuestBoard)]
    Q = run.quests
    res["f1 one board"] = len(boards) == 1 and not boards[0].claim_only and getattr(run.room, "quest_board", False)
    res["f1 offers 3+1"] = [k for _, k in Q.offers].count("main") == 3 and [k for _, k in Q.offers].count("greater") == 1
    board = boards[0]
    me.pos = V(board.pos)
    board.interact(run, me)
    bc = me.boon_choice
    res["interact opens picker"] = bool(bc) and bc["kind"] == "quests" and len(bc["offers"]) == 4
    first = bc["offers"][0][0]
    pick(run, me, 0)
    res["pick takes offer"] = [q["id"] for q in Q.active] == [first] and len(Q.offers) == 3 and         me.boon_choice is not None and len(me.boon_choice["offers"]) == 3
    run.choose_boon(me, -1)
    res["close leaves"] = me.boon_choice is None and len(Q.active) == 1
    n_act = len(Q.active)
    run.choose_boon(me, 5)
    run.choose_boon(me, -1)
    res["stale pick no-op"] = me.boon_choice is None and len(Q.active) == n_act
    me.boon_choice = dict(kind="quests", offers=[list(o) for o in Q.offers], opened=-99.0)
    run.choose_boon(me, 9)
    res["bad index no-op"] = me.boon_choice is not None and len(Q.active) == n_act
    me.boon_choice = None
    # two players race for an offer
    random.seed(4)
    s2 = Session.solo(app)
    run2 = Run(app, s2.roster() + [dict(pid=1, name="B", char="mika", upgrades={})], 1, {}, 0)
    a, b = run2.players[0], run2.players[1]
    bd = next(i for i in run2.room.interactables if isinstance(i, QuestBoard))
    bd.interact(run2, a)
    bd.interact(run2, b)
    off0 = a.boon_choice["offers"][0][0]
    pick(run2, a, 0)
    Q2 = run2.quests
    res["coop B still lists it"] = any(o[0] == off0 for o in b.boon_choice["offers"])
    cnt = len(Q2.active)
    b.toasts = []
    pick(run2, b, [o[0] for o in b.boon_choice["offers"]].index(off0))
    res["coop already taken"] = len(Q2.active) == cnt and any("Already taken" in t[0] for t in b.toasts)
    # claiming
    random.seed(5)
    run3, _ = new_run(app, {"start_floor": 2})
    me3 = run3.player
    Q3 = run3.quests
    Q3.offers = [["elites", "main"], ["bloodmoon", "greater"]]
    Q3.take("elites")
    Q3._done(Q3.active[0])
    g0, xp0, lv0 = me3.gold, me3.xp, me3.level
    need = C.need_xp(me3.level)
    paid = Q3.claim(run3.players)
    res["claim pays main"] = paid == 1 and me3.gold == g0 + Qm.GOLD_BASE + Qm.GOLD_FLOOR * 2 and not Q3.active and         abs((me3.xp - xp0) - Qm.XP_SHARE["main"] * need * run3.xp_mult()) < 1e-6 and me3.quest_bank == 0
    Q3.offers = [["bloodmoon", "greater"]]
    Q3.take("bloodmoon")
    Q3._done(Q3.active[0])
    g0 = me3.gold
    run3.room.cleared = True
    run3.enemies = []
    Q3.claim(run3.players)
    res["claim greater"] = me3.gold == g0 + int(round((Qm.GOLD_BASE + Qm.GOLD_FLOOR * 2) * Qm.GREATER_GOLD)) and me3.quest_bank == 1 and not Q3.active
    run3.open_banked_levels()
    bc = me3.boon_choice
    res["reward picker"] = bool(bc) and bc["kind"] == "quest_reward" and len(set(o[0] for o in bc["offers"])) == 2 and         all(o[0] in Qm.QUEST_ITEMS for o in bc["offers"])
    iid = bc["offers"][1][0]
    pick(run3, me3, 1)
    res["reward gives item"] = me3.items.get(iid) == 1 and me3.quest_bank == 0 and me3.boon_choice is None
    # a failed quest is removed at the board without pay
    Q3.offers = [["treasure", "main"]]
    Q3.take("treasure")
    Q3._fail(Q3.active[0], "x")
    g0 = me3.gold
    res["failed removed unpaid"] = Q3.claim(run3.players) == 0 and not Q3.active and me3.gold == g0
    # a player who left gets no pick
    run2.quests.offers = [["bloodmoon", "greater"]]
    run2.quests.active = []
    run2.quests.take("bloodmoon")
    run2.quests._done(run2.quests.active[0])
    run2.remove_player(1)
    run2.quests.claim(run2.players)
    run2.room.cleared = True
    run2.enemies = []
    a.boon_choice = b.boon_choice = None
    run2.open_banked_levels()
    res["left player no pick"] = a.boon_choice is not None and a.boon_choice["kind"] == "quest_reward" and         b.quest_bank == 0 and not b.boon_choice
    # boss rooms
    def boss_room(floor, sub, last="x"):
        r, _ = new_run(app, {"start_floor": floor, "start_sub": sub})
        r.room.kind = "boss"
        r.last_boss = last
        r.room.interactables = []
        r.enemies = []
        r.clear_room()
        return r, [i for i in r.room.interactables if isinstance(i, QuestBoard)]
    r, bs = boss_room(0, 2)
    others = [i for i in r.room.interactables if isinstance(i, (Pedestal, BoonOrb, Portal))]
    res["f1-3 board clear"] = len(bs) == 1 and others and all(bs[0].pos.distance_to(o.pos) > 90 for o in others)         and not bs[0].claim_only and len(r.quests.offers) == 4
    r, bs = boss_room(5, 1)
    res["f6-2 claim only"] = len(bs) == 1 and bs[0].claim_only and not r.quests.offers
    r, bs = boss_room(4, 0, "pylon")
    res["f5-1 no board"] = not bs
    r, bs = boss_room(4, 1, "pylon")
    res["f5-2 no board"] = not bs
    r, bs = boss_room(5, 0)
    res["f6-1 no board"] = not bs
    # review fixes: inv on close, bad client input, placement, ordering, claim-only, daily determinism
    rr, _ = new_run(app, {})
    m = rr.player
    bd = next(i for i in rr.room.interactables if isinstance(i, QuestBoard))
    bd.interact(rr, m)
    m.inv = 0
    rr.choose_boon(m, -1)
    res["close gives inv"] = m.inv >= 1.0
    bd.interact(rr, m)
    for bad in ("0", 1.0, True, None, [0], {"a": 1}):
        rr.choose_boon(m, bad)
    res["bad client index ignored"] = m.boon_choice is not None and not rr.quests.active
    far = [i for i in rr.room.interactables if not isinstance(i, QuestBoard)]
    res["f1-1 board clear of the rest"] = all(bd.pos.distance_to(o.pos) > 90 for o in far)
    r, bs = boss_room(5, 1)
    far = [i for i in r.room.interactables if not isinstance(i, QuestBoard)]
    res["f6-2 board clear"] = far and all(bs[0].pos.distance_to(o.pos) > 90 for o in far)
    bs[0].interact(r, r.player)
    res["claim-only no picker"] = r.player.boon_choice is None
    r.quests.offers = [["elites", "main"]]
    bs[0].interact(r, r.player)
    res["claim-only never offers"] = r.player.boon_choice is None
    # ordering: quest reward before level-up, one picker at a time, never mid-fight
    m.boon_choice = None
    m.quest_bank, m.level_bank = 1, 1
    rr.room.cleared = True
    from game.enemies import Enemy
    en = Enemy(rr, "default", m.pos + V(200, 0), None)
    rr.enemies = [en]
    rr.open_banked_levels()
    res["no picker mid-fight"] = m.boon_choice is None
    rr.enemies = []
    rr.open_banked_levels()
    k1 = m.boon_choice and m.boon_choice["kind"]
    first = m.boon_choice
    rr.open_banked_levels()
    res["reward before level"] = k1 == "quest_reward" and m.boon_choice is first
    pick(rr, m, 0)
    rr.open_banked_levels()
    res["then the level-up"] = m.boon_choice is not None and m.boon_choice["kind"] == "level"
    # daily determinism
    offs = []
    for _ in range(2):
        random.seed(11 + _)
        rd, _x = new_run(app, {"seed": "2026-11-30"})
        offs.append([list(o) for o in rd.quests.offers])
    res["daily same offers"] = offs[0] == offs[1] and len(offs[0]) == 4
    # the board rides the loop
    r, _ = new_run(app, {})
    r.quests.offers = [["elites", "main"]]
    r.quests.take("elites")
    r.continue_loop()
    res["loop keeps log+board"] = len(r.quests.active) == 1 and         sum(isinstance(i, QuestBoard) for i in r.room.interactables) == 1
    for k, v in res.items():
        print(f"  {k:22s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def medic(app):
    """David the Medic: the Heal Gun's shots home in on teammates and heal them (never hurt, never heal the shooter)."""
    from game.enemies import Enemy
    from game.player import REVIVE_TIME
    res = {}

    def setup(extra=None):
        random.seed(3)
        s = Session.solo(app)
        roster = [dict(pid=0, name="A", char="david", upgrades={}), dict(pid=1, name="B", char="mika", upgrades={})]
        run = Run(app, roster, 1, {"start_floor": 1}, 0)
        run.enemies.clear()
        run.bullets.clear()
        a, b = run.players
        a.god = b.god = False
        a.pos, b.pos = V(600, 500), V(1000, 500)
        a.aim = 0.0
        return run, a, b

    def step(run, n=1):
        for _ in range(n):
            for bl in run.bullets:
                if bl.alive:
                    bl.update(1 / 60, run)
            run.resolve_bullets()
            run.bullets = [bl for bl in run.bullets if bl.alive]

    def shoot(run, a, n, gun=0):
        a.cur = gun
        for _ in range(n):
            a.weapon.cool = 0
            a.weapon.mag_left = a.weapon.mag_size(a)
            a.weapon.try_fire(a, run, a.aim)

    run, a, b = setup()
    res["two guns"] = [w.id for w in a.weapons] == ["healgun", "fieldpistol"] and all(w.ammo is None for w in a.weapons)
    res["special + title"] = a.special == "medstation" and next(
        c for c in C.CHARACTERS if c["id"] == "david")["title"] == "The Medic"
    res["lobby weapon"] = C.starter_weapon(next(c for c in C.CHARACTERS if c["id"] == "david")) == "healgun"
    hg = C.WEAPONS["healgun"]
    res["healgun values"] = (hg["name"], hg["dmg"], hg["delay"], hg["mag"], hg["reload"], hg["speed"], hg["range"],
                             hg["size"], hg["color"], hg["heal"]) == (
        "Heal Gun", 0.015, 0.22, 12, 1.0, 900, 1600, 7, (110, 255, 150), True)
    # straight at B, with an enemy in the path and A hurt
    b.hp = b.max_hp * 0.5
    a.hp = a.max_hp * 0.5
    en = Enemy(run, "default", V(800, 500), None)
    run.enemies.append(en)
    en_hp, a_hp, b_hp = en.hp, a.hp, b.hp
    for _ in range(10):
        shoot(run, a, 1)
        step(run, 70)
    gain = (b.hp - b_hp) / b.max_hp
    res["10 shots heal ~15%"] = abs(gain - 0.15) <= 0.016
    res["enemy untouched"] = en.hp == en_hp
    res["shooter not healed"] = a.hp == a_hp
    # off to the side, within the cone: homing reaches
    run, a, b = setup()
    b.pos = a.pos + V(300, 200)
    b.hp = b.max_hp * 0.5
    h0 = b.hp
    shoot(run, a, 1)
    step(run, 90)
    res["homing reaches side target"] = b.hp > h0
    # items that change bullets can't make it hurt
    run, a, b = setup()
    a.stats["proj"] += 1
    a.stats["pierce"] += 2
    a.stats["bounce"] += 2
    a.stats["homing"] += 1
    a.items["volcano"] = 1
    en = Enemy(run, "default", V(800, 500), None)
    run.enemies.append(en)
    b.hp = b.max_hp * 0.5
    shoot(run, a, 3)
    heal_only = all(bl.owner == "heal" and bl.pierce == 0 and bl.bounce == 0 and not bl.explode for bl in run.bullets)
    step(run, 90)
    res["items can't make heal shots hurt"] = heal_only and en.hp == en.max_hp and len(run.bullets) <= 1
    # downed teammate: revive progress
    run, a, b = setup()
    b.downed, b.hp, b.revive_t = True, 0, 0.0
    for _ in range(5):
        shoot(run, a, 1)
        step(run, 70)
    res["downed: 5 shots = 0.75 s"] = abs(b.revive_t - 0.75) < 1e-6 and b.hp == 0 and REVIVE_TIME > 0.75
    # ranged revive: heal shots from 400 px finish it (17 hits x 0.15 s), never bank past REVIVE_TIME, once
    run, a, b = setup()
    toasts = []
    run.toast = lambda *x, **k: toasts.append(x)
    b.downed, b.hp, b.revive_t = True, 0, 0.0
    peak, shots = 0.0, 0
    while b.downed and shots < 40:
        shoot(run, a, 1)
        shots += 1
        step(run, 70)
        peak = max(peak, b.revive_t)
    res["ranged revive: 17 hits"] = (not b.downed) and shots == 17 and peak <= REVIVE_TIME and abs(b.hp - b.max_hp * 0.4) < 1e-6
    shoot(run, a, 3)
    step(run, 140)
    res["ranged revive: once"] = len(toasts) == 1 and run.stats["revives"] == 1 and b.revive_t == 0
    run, a, b = setup()
    b.downed, b.hp, b.revive_t = True, 0, 2.45
    shoot(run, a, 1)
    step(run, 70)
    res["revive_t never banks past max"] = not b.downed and b.revive_t == 0
    # room split: a teammate in another room is not healed or steered at
    run, a, b = setup()
    b.hp = b.max_hp * 0.5
    h0 = b.hp
    run._split = True
    b.room = object()
    shoot(run, a, 3)
    step(run, 90)
    res["split room: not healed"] = b.hp == h0 and not any(bl.heal_target(b, run) for bl in run.bullets)
    # solo David starts on the Field Pistol, with a friend on the Heal Gun
    random.seed(3)
    Session.solo(app)
    solo = Run(app, [dict(pid=0, name="A", char="david", upgrades={})], 1, {"start_floor": 1}, 0)
    res["solo david: field pistol"] = solo.players[0].weapon.id == "fieldpistol"
    run, a, b = setup()
    res["coop david: heal gun"] = a.weapon.id == "healgun"
    # a client rebuilds a heal shot as a heal shot (not an enemy bullet)
    run, a, b = setup()
    shoot(run, a, 1)
    shoot(run, a, 1, gun=1)
    try:
        from game import netsync as ns
        snap = ns.common_snapshot(run, [])
        cw = ns.ClientWorld(app, 0)
        cw.floor_sig = snap.get("fs")
        cw.apply_snap(dict(snap))
        owners = sorted(bl.owner for bl in cw.bullets)
        res["client: heal shot owner"] = owners == ["heal", "player"]
    except Exception as ex:
        print("   client rebuild error:", repr(ex))
        res["client: heal shot owner"] = False
    # picker: ignored
    run, a, b = setup()
    b.hp = b.max_hp * 0.5
    h0 = b.hp
    b.boon_choice = dict(god="frost", offers=[], opened=0)
    shoot(run, a, 3)
    step(run, 120)
    res["picker: not healed"] = b.hp == h0
    # solo: fades, no error
    run, a, b = setup()
    run.players.remove(b)
    shoot(run, a, 2)
    step(run, 200)
    res["solo: shots fade"] = not run.bullets
    # famine halves healing through Player.heal
    run, a, b = setup()
    b.hp = b.max_hp * 0.5
    h0 = b.hp
    class Q:
        def mod(self, k):
            return 0.5 if k == "heal" else 1.0
    run.quests = Q()
    shoot(run, a, 1)
    step(run, 70)
    res["famine halves it"] = abs((b.hp - h0) - 0.5 * 0.015 * b.max_hp) < 0.01
    # field pistol dps
    fp, tp = C.WEAPONS["fieldpistol"], C.WEAPONS["pistol"]
    res["field pistol 88-92% dps"] = 0.88 <= (fp["dmg"] / fp["delay"]) / (tp["dmg"] / tp["delay"]) <= 0.92
    run, a, b = setup()
    shoot(run, a, 1, gun=1)
    res["field pistol hurts"] = run.bullets and run.bullets[0].owner == "player" and run.bullets[0].dmg > 0
    # Med Station
    run, a, b = setup()
    res["special def"] = C.SPECIALS["medstation"] == dict(name="Med Station", cd=14.0)
    a.use_special(run, a.pos + V(100, 0))
    from game.entities import MedStation
    ms = [x for x in run.allies if isinstance(x, MedStation)]
    res["station dropped"] = len(ms) == 1 and not ms[0].decoy and ms[0].life == 8.0
    if ms:
        b.pos = ms[0].pos + V(100, 0)
        a.hp = a.max_hp * 0.5
        b.hp = b.max_hp * 0.5
        h_b, h_a = b.hp, a.hp
        for _ in range(int(8.5 * 60)):
            run.update(1 / 60, {})
        res["inside healed 16 pulses"] = abs((b.hp - h_b) / b.max_hp - 0.16) < 0.011 and a.hp > h_a
        res["station gone after 8 s"] = not any(isinstance(x, MedStation) for x in run.allies)
        run, a, b = setup()
        a.use_special(run, a.pos)
        ms = [x for x in run.allies if isinstance(x, MedStation)][0]
        b.pos = ms.pos + V(400, 0)
        b.hp = b.max_hp * 0.5
        h_b = b.hp
        for _ in range(240):
            run.update(1 / 60, {})
        res["outside gets nothing"] = b.hp == h_b
    # revive speed
    for who, want in (("a", 1.25), ("b", 2.5)):
        run, a, b = setup()
        helper, down = (a, b) if who == "a" else (b, a)
        down.downed, down.hp, down.revive_t = True, 0, 0.0
        helper.pos = down.pos + V(30, 0)
        t = 0
        while down.downed and t < 400:
            run.update(1 / 60, {})
            t += 1
        res[f"revive {want}s ({who})"] = abs(t / 60 - want) <= 2 / 60
    # revive rate = 1 + 0.5*(n-1) + davids
    def rate(chars, downed_david_near=False):
        random.seed(3)
        Session.solo(app)
        roster = [dict(pid=i, name=f"P{i}", char=c, upgrades={}) for i, c in enumerate(chars)]
        run = Run(app, roster, 1, {"start_floor": 1}, 0)
        run.enemies.clear()
        ps = run.players
        for q in ps:
            q.god = False
            q.pos = V(600, 500)
        ps[0].downed, ps[0].hp, ps[0].revive_t = True, 0, 0.0
        if downed_david_near:
            ps[1].downed, ps[1].hp = True, 0
        run.update(1 / 60, {})
        return ps[0].revive_t * 60
    res["rate: 1 mika"] = abs(rate(["mika", "mika"]) - 1.0) < 1e-6
    res["rate: 2 non-david = 1.5"] = abs(rate(["mika", "mika", "mika"]) - 1.5) < 1e-6
    res["rate: david alone = 2"] = abs(rate(["mika", "david"]) - 2.0) < 1e-6
    res["rate: david + other = 2.5"] = abs(rate(["mika", "david", "mika"]) - 2.5) < 1e-6
    res["rate: downed david no help"] = abs(rate(["mika", "david", "mika"], True) - 1.0) < 1e-6
    # snapshot allies
    run, a, b = setup()
    from game.entities import Turret, Decoy
    run.allies = [Turret(V(1, 2), 5.0, 1), Decoy(V(3, 4), 1, "x"), MedStation(V(5, 6))]
    from game import netsync
    snap = netsync.common_snapshot(run, [])
    res["allies snapshot types"] = snap is not None and [x[0] for x in snap["al"]] == [0, 1, 2]
    for k, v in res.items():
        print(f"  {k:38s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def melee(app):
    """Maikel Cyclaas and the Cyclops Blade: swings hit everything in the arc, bat enemy bullets back, and take the
    usual item effects; it never fires a bullet of its own."""
    import pygame
    from game.settings import ROOM
    from game.enemies import Enemy
    from game.entities import Bullet, Beam, Hazard
    res = {}

    def setup():
        random.seed(5)
        roster = [dict(pid=0, name="M", char="maikel", upgrades={})]
        run = Run(app, roster, 1, {"start_floor": 1}, 0)
        run.enemies.clear()
        run.bullets.clear()
        me = run.players[0]
        me.god = False
        me.stats["crit"] = 0.0
        me.pos = V(600, 500)
        me.aim = 0.0
        return run, me

    def foe(run, dx, dy=0, hp=10 ** 6):
        e = Enemy(run, "default", V(600 + dx, 500 + dy), None)
        e.spawn_t, e.active, e.resist = 0, True, 0
        e.hp = e.max_hp = hp
        run.enemies.append(e)
        return e

    def step(run, n):
        for _ in range(n):
            for bl in run.bullets:
                if bl.alive:
                    bl.update(1 / 60, run)
            run.resolve_bullets()
            run.bullets = [bl for bl in run.bullets if bl.alive]

    ch = next(c for c in C.CHARACTERS if c["id"] == "maikel")
    run, me = setup()
    blade = C.WEAPONS["blade"]
    res["one weapon, no gun"] = [w.id for w in me.weapons] == ["blade"] and C.starter_weapon(ch) == "blade"
    res["blade values"] = (blade["name"], blade["dmg"], blade["delay"], blade["arc"], blade["reach"], blade["mag"],
                           blade["reload"], blade["ammo"], blade["color"], blade["melee"]) == (
        "Cyclops Blade", 26, 0.32, 110, 105, 999, 0, None, (255, 120, 220), True)
    res["character"] = (ch["name"], ch["title"], ch["special"], ch["cost"], ch["stats"]) == (
        "Maikel Cyclaas", "The Cyclops", "blink", 60, dict(speed=0.2, dash=2, max_hp=40)) and "blink" in C.SPECIALS
    res["sprite file"] = os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                     "assets", "sprites", "Everyoen", "Maikel Cyclaas.png"))
    res["scrap default"] = me.scrap == 0 and me.melee_mult() == 1.0
    me.scrap = 5
    res["melee_mult"] = abs(me.melee_mult() - 1.4) < 1e-9
    me.scrap = 0

    # damage: 80 px ahead is hit, 80 px behind is not, a big boss body 120 px ahead is hit
    run, me = setup()
    front, back = foe(run, 80), foe(run, -80)
    n = me.swing(run, 0.0, blade)
    lost = front.max_hp - front.hp
    res["front hit for blade dmg x damage_mult"] = n == 1 and abs(lost - 26 * me.damage_mult()) < 0.01
    res["behind untouched"] = back.hp == back.max_hp
    run, me = setup()
    big = foe(run, 120)
    big.radius = 60
    me.swing(run, 0.0, blade)
    res["big body 120 px ahead hit"] = big.hp < big.max_hp
    run, me = setup()
    far = foe(run, 240)
    me.swing(run, 0.0, blade)
    res["out of reach untouched"] = far.hp == far.max_hp
    # one swing hits every enemy in the arc
    run, me = setup()
    trio = [foe(run, 80), foe(run, 70, -35), foe(run, 70, 35)]
    n = me.swing(run, 0.0, blade)
    res["3 in the arc, 3 hit"] = n == 3 and all(e.hp < e.max_hp for e in trio)

    # reflecting enemy bullets
    run, me = setup()
    bul = Bullet(me.pos + V(60, 0), V(-300, 0), 8, "enemy", (255, 0, 0), 6, 900, homing=1.0)
    behind = Bullet(me.pos + V(-60, 0), V(-300, 0), 8, "enemy", (255, 0, 0), 6, 900)
    run.bullets += [bul, behind]
    tgt = foe(run, 400)
    n_b = len(run.bullets)
    beam = Beam(me.pos, 0.0, 300, 20, 5, 1.0, "enemy")
    haz = Hazard(me.pos + V(50, 0), 40, 5, 3.0, "enemy")
    run.beams.append(beam)
    run.hazards.append(haz)
    me.swing(run, 0.0, blade)
    res["bullet reflected"] = bul.owner == "player" and bul.src is me and (bul.homing == 0 and bul.vel.x > 0 and abs(bul.vel.y) < 1e-6
                                and abs(bul.vel.length() - 360) < 1e-6)
    res["reflect damage 60%"] = abs(bul.dmg - 0.6 * 26 * me.damage_mult()) < 0.01
    res["bullet behind kept"] = behind.owner == "enemy"
    res["beam and hazard untouched"] = (beam.side == "enemy" and haz.side == "enemy" and beam.alive and haz.life == 3.0
                                       and len(run.bullets) == n_b)
    step(run, 60)
    res["reflected bullet hurts"] = tgt.hp < tgt.max_hp
    res["swing recorded"] = len(run.swings) == 1 and run.swings[0][3:5] == [110, 105.0]
    run.update(0.1, {})
    res["swing lives 0.18 s"] = len(run.swings) == 1
    run.update(0.1, {})
    res["swing ages out"] = run.swings == []

    # item effects
    run, me = setup()
    me.stats["firerate"] = 1.5
    me.weapon.cool = 0
    me.weapon.try_fire(me, run, 0.0)
    res["fire rate shortens the swing"] = abs(me.weapon.cool - 0.32 / 1.5) < 1e-9
    run, me = setup()
    me.stats["proj"] = 1
    me.swing(run, 0.0, blade)
    res["+1 projectile widens to 125"] = run.swings[-1][3] == 125
    run, me = setup()
    me.stats["shot_speed"] = 3.0
    me.swing(run, 0.0, blade)
    res["reach capped at x1.6"] = abs(run.swings[-1][4] - 105 * 1.6) < 1e-6
    run, me = setup()
    e = foe(run, 80)
    me.stats["pierce"] = 2
    me.swing(run, 0.0, blade)
    res["pierce +10% per point"] = abs((e.max_hp - e.hp) - 26 * me.damage_mult() * 1.2) < 0.01
    run, me = setup()
    e = foe(run, 80)
    me.scrap = 5
    me.swing(run, 0.0, blade)
    res["scrap multiplies"] = abs((e.max_hp - e.hp) - 26 * me.damage_mult() * 1.4) < 0.01
    run, me = setup()
    e = foe(run, 200)
    me.stats["homing"] = 1.0
    x0 = me.pos.x
    me.swing(run, 0.0, blade)
    res["homing lunge"] = e.hp == e.max_hp and abs(me.pos.x - x0) < 1e-6  # 200 px is out of reach: no lunge
    e.pos = V(me.pos.x + 90, me.pos.y)
    me.swing(run, 0.0, blade)
    res["homing lunge toward the foe"] = me.pos.x > x0 + 20
    run, me = setup()
    foe(run, 80)
    b0 = len(run.bullets)
    for _ in range(5):
        me.weapon.cool = 0
        me.weapon.try_fire(me, run, 0.0)
    res["try_fire adds no bullet"] = len(run.bullets) == b0 and me.weapon.mag_left == blade["mag"]
    run, me = setup()
    off = foe(run, 60, -110)
    off.radius = 60
    me.swing(run, 0.0, blade)
    res["off-axis big body hit (asin slack)"] = off.hp < off.max_hp

    # the homing lunge stops at walls
    run, me = setup()
    wall = pygame.Rect(620, 400, 30, 200)
    run.room.obstacles, run.room.pits = [wall], []
    behind_wall = foe(run, 150)
    behind_wall.radius = 60
    me.stats["homing"] = 1.0
    me.swing(run, 0.0, blade)
    gap = V(me.pos.x - max(wall.left, min(me.pos.x, wall.right)), me.pos.y - max(wall.top, min(me.pos.y, wall.bottom)))
    res["lunge never ends inside a wall"] = gap.length() >= me.radius - 1e-6 and me.pos.x < wall.left

    def dash_through(run, me, move=(1, 0)):
        me.dash_charges = 1.0
        me.update(1 / 60, run, {"pressed": ("dash",), "move": move, "aim": me.pos + V(100, 0)})
        for _ in range(30):
            me.update(1 / 60, run, {"move": (0, 0), "aim": me.pos + V(100, 0)})

    run, me = setup()
    dash_through(run, me)
    ctrl = me.dash_charges
    run, me = setup()
    d1, d2 = foe(run, 80), foe(run, 160)
    dash_through(run, me)
    swing_dmg = C.WEAPONS["blade"]["dmg"] * me.damage_mult()
    res["dash hits each foe once for 60%"] = all(abs((e.max_hp - e.hp) - 0.6 * swing_dmg) < 0.01 for e in (d1, d2))
    res["dash refunds 0.25 per foe"] = abs(me.dash_charges - ctrl - 0.5) < 1e-6
    run, me = setup()
    me.stats["dash"] = 1
    for dx in (70, 100, 130, 160, 190):  # five refunds of 0.25 would overshoot a max of 1
        foe(run, dx)
    dash_through(run, me)
    res["dash refund capped at max"] = me.dash_charges == 1.0

    # Blink Strike
    run, me = setup()
    run.room.obstacles, run.room.pits = [pygame.Rect(800, 300, 60, 400)], []
    mid = foe(run, 100)
    me.use_special(run, V(1000, 500))
    res["blink stops before the wall"] = (me.pos.x > 600 + 100 and me.pos.x < 800 - me.radius + 1e-6 and
                                          abs(me.pos.y - 500) < 1e-6)
    res["blink hits the foe on the path"] = abs((mid.max_hp - mid.hp) - 90 * me.special_mult()) < 0.01
    res["blink invulnerable 0.3 s"] = me.inv >= 0.3
    res["blink cooldown 6 s"] = me.special_cd == 6.0
    res["blink path in zaps"] = len(run.zaps) == 1 and len(run.zaps[0][0]) >= 2 and run.zaps[0][1] > 0
    run, me = setup()
    run.room.obstacles, run.room.pits = [], []
    me.scrap = 5
    mid = foe(run, 100)
    me.use_special(run, V(1500, 500))
    res["blink max 380 px"] = abs(me.pos.x - 980) < 1e-6 and abs((mid.max_hp - mid.hp) - 90 * me.special_mult() * 1.4) < 0.01
    run, me = setup()
    run.room.obstacles, run.room.pits = [], [pygame.Rect(750, 300, 50, 400)]
    me.use_special(run, V(1500, 500))
    res["blink stops at a pit"] = me.pos.x < 750 - me.radius + 1e-6
    run, me = setup()
    run.room.obstacles, run.room.pits = [], []
    me.pos = V(ROOM.left + 100, 500)
    me.use_special(run, V(-3000, 500))
    res["blink stays in the room"] = me.pos.x >= ROOM.left + me.radius - 1e-6
    run, me = setup()
    run.room.obstacles, run.room.pits = [], []
    from game.entities import Interactable
    box = Interactable(V(800, 500))
    run.room.interactables.append(box)
    me.use_special(run, V(1000, 500))
    res["blink stops before a solid interactable"] = (me.pos.x > 650 and
                                                      me.pos.distance_to(box.pos) >= me.radius + box.radius - 1e-6)
    for flag in ("downed", "picker"):
        run, me = setup()
        run.room.obstacles, run.room.pits = [], []
        foe(run, 80)
        x0 = me.pos.x
        if flag == "downed":
            me.downed = True
        else:
            me.boon_choice = dict(kind="level", offers=[], left=1, opened=-99.0)
        me.update(1 / 60, run, {"pressed": ("special",), "fire": True, "aim": V(900, 500)})
        res[f"{flag}: no blink, no swing"] = me.pos.x == x0 and not run.swings and me.special_cd == 0

    # Scrap Steel
    run, me = setup()
    run.give_weapon("pistol", me.pos, me)
    res["gun becomes scrap"] = (me.scrap == 1 and [w.id for w in me.weapons] == ["blade"] and
                                any("Scrap Steel" in str(t) for t in (me.item_toast or [])))
    e = foe(run, 80)
    me.swing(run, 0.0, blade)
    res["scrap swing 1.08x"] = abs((e.max_hp - e.hp) - C.WEAPONS["blade"]["dmg"] * me.damage_mult() * 1.08) < 0.01

    # --- final review fixes
    # 1. lobbed shots and rain are not reflected
    run, me = setup()
    lobbed = Bullet(me.pos + V(60, 0), V(-100, 0), 8, "enemy", (255, 0, 0), 6, 900)
    lobbed.lob = [V(me.pos.x + 60, me.pos.y), V(me.pos.x - 200, me.pos.y), 0.2, 1.0, 50]
    rain = Bullet(me.pos + V(50, 0), V(0, 300), 8, "enemy", (255, 0, 0), 6, 900, kind="rain")
    run.bullets += [lobbed, rain]
    me.swing(run, 0.0, blade)
    res["lobbed shot not reflected"] = lobbed.owner == "enemy" and lobbed.lob is not None
    res["rain not reflected"] = rain.owner == "enemy"
    # 6/7. reflected hovering bullets get a real speed, and the blade's colour
    run, me = setup()
    hov = Bullet(me.pos + V(60, 0), V(-5, 0), 8, "enemy", (255, 0, 0), 6, 900, delay=0.8)
    slow = Bullet(me.pos + V(60, 20), V(-300, 0), 8, "enemy", (255, 0, 0), 6, 900)
    run.bullets += [hov, slow]
    me.swing(run, 0.0, blade)
    res["reflected hover bullet >= 420 px/s"] = hov.owner == "player" and abs(hov.vel.length() - 420) < 1e-6
    res["reflected bullet takes blade colour"] = hov.color == blade["color"] and slow.color == blade["color"]

    # 2. dash chains can't keep him invulnerable
    run, me = setup()
    for dx in (60, 120, 180, 240):
        foe(run, dx)
    me.inv = 0.0
    vulnerable, n_dash = 0, 0
    for f in range(360):
        pr = ()
        if me.dash_charges >= 1 and me.dash_t <= 0:
            pr = ("dash",)
            n_dash += 1
        me.update(1 / 60, run, {"pressed": pr, "move": (1 if (n_dash % 2) else -1, 0), "aim": me.pos + V(100, 0)})
        vulnerable += me.inv <= 0
    res["dash chain leaves gaps and drains charges"] = vulnerable > 30 and me.dash_charges < me.stats["dash"] - 0.5
    run, me = setup()
    for dx in (60, 90, 120, 150, 180):
        foe(run, dx)
    c0 = me.stats["dash"]
    me.dash_charges = 1.0
    me.update(1 / 60, run, {"pressed": ("dash",), "move": (1, 0), "aim": me.pos + V(100, 0)})
    for _ in range(30):
        me.update(1 / 60, run, {"move": (0, 0), "aim": me.pos + V(100, 0)})
    res["dash refund capped at 0.5 per dash"] = me.dash_charges <= 0.5 + 1.0 / 0.75 * 0.6 + 1e-6 and \
        me.dash_charges < 0.5 + 0.5 + 1e-6 + 30 / 60 / 0.75

    # 3. Blink Strike goes only as far as the cursor (120-380 px)
    for cur, want in ((150, 150), (40, 120), (900, 380)):
        run, me = setup()
        run.room.obstacles, run.room.pits = [], []
        me.use_special(run, V(600 + cur, 500))
        res[f"blink cursor {cur} px -> {want} px"] = abs(me.pos.x - (600 + want)) < 1e-6

    # 4. the lunge never ends in contact
    run, me = setup()
    near = foe(run, 70)
    me.stats["homing"] = 1.0
    me.swing(run, 0.0, blade)
    res["lunge keeps the bodies apart"] = me.pos.distance_to(near.pos) >= near.radius + me.radius + 3.9
    run, me = setup()
    touching = foe(run, 40)
    me.stats["homing"] = 1.0
    x0 = me.pos.x
    me.swing(run, 0.0, blade)
    res["no lunge when already touching"] = me.pos.x == x0

    # 5. on-hit procs that need a bullet roll on swings; Volcano pops
    run, me = setup()
    me.stats["crit"] = 1.0
    me.items["deck"] = me.stacks["deck"] = 1
    first, second = foe(run, 80), foe(run, 250)
    me.swing(run, 0.0, blade)
    res["Dealer's Deck chains from a swing crit"] = second.hp < second.max_hp
    run, me = setup()
    me.slots["attack"] = "ch_attack"
    me.boons["ch_attack"] = [200, 1]
    foe(run, 80)
    me.swing(run, 0.0, blade)
    res["Wild Rounds fires on a swing"] = sum(1 for bl in run.bullets if bl.owner == "player") == 3
    run, me = setup()
    me.items["volcano"] = me.stacks["volcano"] = 1
    foe(run, 80)
    pops = []
    real = run.explode
    run.explode = lambda *a, **k: (pops.append(a), real(*a, **k))[1]
    me.swing(run, 0.0, blade)
    res["Volcano pops on a swing hit"] = len(pops) == 1 and pops[0][1] == 75
    run, me = setup()
    foe(run, 80)
    pops = []
    real = run.explode
    run.explode = lambda *a, **k: (pops.append(a), real(*a, **k))[1]
    me.swing(run, 0.0, blade)
    res["no pop without Volcano"] = not pops

    # 8. Blink skips airborne / faded enemies
    run, me = setup()
    run.room.obstacles, run.room.pits = [], []
    flying, faded, solid = foe(run, 60), foe(run, 100), foe(run, 140)
    flying.state, faded.alpha = "air", 50
    me.use_special(run, V(900, 500))
    res["blink skips air and faded"] = (flying.hp == flying.max_hp and faded.hp == faded.max_hp and
                                        solid.hp < solid.max_hp)

    # 9. Scrap Steel caps at 5
    run, me = setup()
    for _ in range(7):
        run.give_weapon("pistol", me.pos, me)
    res["scrap capped at 5 (+40%)"] = me.scrap == 5 and abs(me.melee_mult() - 1.4) < 1e-9
    res["capped scrap still toasts"] = any("max" in str(t).lower() for t in (me.item_toast or []))

    # 10. no magazine for a blade: no reload sound, no clip offers
    run, me = setup()
    played = []
    run.sound.play = lambda *a, **k: played.append(a)
    me.weapon.mag_left = 100
    me.update(1 / 60, run, {"pressed": ("reload",), "aim": me.pos + V(100, 0)})
    res["R does nothing with a blade"] = me.weapon.reload_t == 0 and not any(a and a[0] == "reload" for a in played)
    run, me = setup()
    clip_seen = False
    for _ in range(400):
        run.open_level_choice(me)
        clip_seen |= any(o[0] == "clip" for o in me.boon_choice["offers"])
    res["no Extra Clip offered to a blade-only player"] = not clip_seen

    # 11. pedestal prompt for a melee-only player
    from game.entities import Pedestal
    run, me = setup()
    ped = Pedestal(V(700, 500), "weapon", "minigun")
    res["pedestal says Scrap Steel for Maikel"] = "Minigun" in ped.prompt(run, me) and "Scrap Steel" in ped.prompt(run, me)
    run2 = Run(app, [dict(pid=0, name="H", char="ham", upgrades={})], 1, {"start_floor": 1}, 0)
    res["pedestal plain for a gunner"] = "Scrap" not in ped.prompt(run2, run2.players[0])

    # 12. a client alone in another room gets no swings
    from game import netsync
    run, me = setup()
    me.swing(run, 0.0, blade)
    res["room snapshot has no swings"] = netsync.room_snapshot(run, netsync.common_snapshot(run, []), run.room)["sw"] == []

    # 14. the lobby's special line
    res["Maikel's description explains the special"] = (
        "Special: Blink Strike - " in ch["desc"] and ch["desc"].split(" Special:")[1].split(" - ", 1)[-1].strip() != "Blink Strike.")
    for k, v in res.items():
        print(f"  {k:38s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def shots(app):
    """Every gun has its own player-shot look: set by make_bullet, cached, synced to co-op clients."""
    import time
    import pygame
    from game import shots as S
    from game import entities
    from game import netsync as ns
    from game.entities import Bullet
    res = {}
    gun_ids = [w for w in C.WEAPONS if w not in ("healgun", "blade")]
    res["22 looks, every gun has one"] = len(S.LOOKS) == 22 and all(C.WEAPONS[w].get("look") in S.LOOKS for w in gun_ids)
    res["fieldpistol looks like the pistol"] = C.WEAPONS["fieldpistol"]["look"] == "pistol"
    res["heal gun and blade have none"] = not C.WEAPONS["healgun"].get("look") and not C.WEAPONS["blade"].get("look")
    run, me, e = fresh_fight(app)
    b = me.make_bullet(run, me.pos, 0.0, C.WEAPONS["shotgun"])
    res["make_bullet sets the look"] = b.look == "shotgun"
    bx = me.make_bullet(run, me.pos, 0.0, C.WEAPONS["shotgun"], extra=True)
    res["extra projectile keeps the look"] = bx.look == "shotgun"
    bi = me.bullet(me.pos, 0.0, 500, 5, (255, 0, 0), 5, 300)
    res["item shot has no look"] = bi.look is None
    ok = True
    for lk in S.LOOKS:
        im = S.shot_image(lk, 6, 0.3, (255, 200, 100))
        ok &= im.get_width() > 0 and im.get_height() > 0 and S.shot_image(lk, 6, 0.3, (255, 200, 100)) is im
    res["shot_image: every look drawn and cached"] = ok
    # warm up, then steady state: no new surfaces, and fast
    real_ticks = pygame.time.get_ticks
    pygame.time.get_ticks = lambda: 5000
    try:
        rnd = random.Random(3)
        scr = pygame.Surface((1280, 720))
        bl = []
        for i in range(600):
            bb = Bullet((rnd.uniform(0, 1280), rnd.uniform(0, 720)), V(1, 0).rotate(rnd.uniform(0, 360)) * 500, 1,
                        "player", (255, 200, 100), rnd.randint(4, 9))
            bb.look = S.LOOKS[i % len(S.LOOKS)]
            bb.range, bb.max_range = rnd.uniform(0, 300), 300
            bl.append(bb)
        sizes, t0 = {}, 0.0
        for f in range(30):
            if f == 5:
                t0 = time.perf_counter()
            for bb in bl:
                bb.draw(scr, (0, 0))
            sizes[f] = S.cache_size()
        dt = time.perf_counter() - t0
    finally:
        pygame.time.get_ticks = real_ticks
    print(f"   cache {sizes[4]} -> {sizes[29]} entries; 25 frames of 600 shots: {dt:.2f}s")
    res["cache steady after warm-up"] = sizes[4] == sizes[29]
    res["600 shots x 25 frames under 3 s"] = dt < 3.0
    # memory: warm every look at its gun's size and a crit's (+1), glow on and off (high contrast = off, 0.7 x size)
    S._BASE.clear()
    S._ROT.clear()
    S._OFF.clear()
    for lk in S.LOOKS:
        n0 = C.WEAPONS[lk]["size"] if lk in C.WEAPONS else 5
        for sz in (n0, n0 + 1):
            for glow_on in (True, False):
                for st in (range(8) if lk == "flamer" else (0, 1, 2) if lk == "zapper" else (0,)):
                    for stp in range(S.ROT_STEPS.get(lk, S.STEPS)):
                        a = math.tau * stp / S.ROT_STEPS.get(lk, S.STEPS)
                        S.shot_image(lk, sz if glow_on else max(2, sz * 0.7), a, (255, 200, 100), st, glow_on)
                        if lk in S.SPIN and lk + "~" in S._DRAW:
                            S.shot_image(lk + "~", sz, a, (255, 200, 100), 0, glow_on)
    mb = S.cache_bytes() / 1e6
    print(f"   full warm-up: {S.cache_size()} surfaces, {mb:.1f} MB")
    res["shot cache under 80 MB at full warm-up"] = mb < 80
    # nothing is clipped by its working canvas (sizes 4-10, glow on and off)
    clipped = []
    for lk in list(S.LOOKS) + [k for k in S._DRAW if k.endswith("~")]:
        for sz in range(4, 11):
            for glow_on in (True, False):
                for st in (range(8) if lk == "flamer" else (0, 1, 2) if lk == "zapper" else (0,)):
                    cv = S._canvas(lk, sz, (255, 200, 100), st, glow_on)
                    rr = cv.get_bounding_rect()
                    if rr.left <= 0 or rr.top <= 0 or rr.right >= cv.get_width() or rr.bottom >= cv.get_height():
                        clipped.append((lk, sz, st, glow_on))
    res["no look touches its canvas edge"] = not clipped
    if clipped:
        print("   clipped:", clipped[:6])
    # the crop keeps the bullet's centre where it was: the pivot is inside the image and the unrotated one is the canvas centre
    piv_ok = True
    for lk in S.LOOKS:
        im0 = S.shot_image(lk, 6, 0.0, (255, 200, 100))
        px, py = S.shot_pivot(im0)
        cv = S._canvas(lk, 6, (255, 200, 100), 0, True)
        rr = cv.get_bounding_rect()
        piv_ok &= 0 <= px <= im0.get_width() and 0 <= py <= im0.get_height()
        piv_ok &= abs(px - (cv.get_width() / 2 - rr.x)) < 0.01 and abs(py - (cv.get_height() / 2 - rr.y)) < 0.01
    res["crop keeps the bullet centre (pivot)"] = piv_ok
    # spinning looks turn with the distance flown: own phase per shot, frozen while the game is paused
    scr2 = pygame.Surface((200, 200), pygame.SRCALPHA)

    def spin_pic(rng_left, ticks):
        pygame.time.get_ticks = lambda: ticks
        sb = Bullet((100, 100), V(500, 0), 1, "player", (255, 200, 100), 7)
        sb.look, sb.max_range, sb.range = "starcannon", 300, rng_left
        scr2.fill((0, 0, 0, 0))
        S.draw_shot(scr2, sb, 100, 100)
        return pygame.image.tobytes(scr2, "RGBA")
    try:
        a1, a2, a3 = spin_pic(250, 1000), spin_pic(250, 9000), spin_pic(100, 1000)
    finally:
        pygame.time.get_ticks = real_ticks
    res["spinning shots don't turn with the clock"] = a1 == a2
    res["spinning shots turn with distance flown"] = a1 != a3
    # co-op: the look travels in the snapshot; a legacy / unknown record still rebuilds and draws
    run, me, e = fresh_fight(app)
    run.bullets.append(me.make_bullet(run, me.pos, 0.0, C.WEAPONS["shotgun"]))
    run.bullets.append(Bullet(me.pos, V(100, 0), 1, "enemy", (255, 0, 0), 6))
    snap = ns.common_snapshot(run, [])
    scr = pygame.Surface((400, 300))

    def rebuild(sn):
        cw = ns.ClientWorld(app, 0)
        cw.floor_sig = sn.get("fs")
        cw.apply_snap(dict(sn))
        for cb in cw.bullets:
            cb.draw(scr, (0, 0))
        return cw.bullets

    got = rebuild(snap)
    res["client: shotgun look arrives"] = [g.look for g in got if g.owner == "player"] == ["shotgun"]
    res["client: enemy bullet has none"] = [g.look for g in got if g.owner == "enemy"] == [None]
    bad = dict(snap)
    bad["bu"] = list(snap["bu"])
    bad["bu"][9] = 99
    res["client: unknown look code -> none"] = all(g.look is None for g in rebuild(bad))
    old = dict(snap)
    old["bu"] = [v for i, v in enumerate(snap["bu"]) if i % 10 != 9]
    res["client: 9-int legacy record"] = len(old["bu"]) % 9 == 0 and all(g.look is None for g in rebuild(old))         and len(rebuild(old)) == 2
    # enemy bullets never use the player look, with high contrast on or off
    calls = []
    real = S.draw_shot
    S.draw_shot = lambda *a, **k: calls.append(1)
    old_c = entities.CONTRAST
    try:
        for cv in (False, True):
            entities.CONTRAST = cv
            eb = Bullet((50, 50), V(1, 0), 1, "enemy", (255, 0, 0), 6)
            eb.look = "shotgun"
            eb.draw(scr, (0, 0))
    finally:
        S.draw_shot = real
        entities.CONTRAST = old_c
    res["enemy bullets skip draw_shot"] = not calls
    # the Flamethrower: name, growing flames by range used, stable cache, long-nozzle model
    from game import guns
    import hashlib
    res["flamer is the Flamethrower"] = C.WEAPONS["flamer"]["name"] == "Flamethrower" and all(
        C.WEAPONS["flamer"][k] == v for k, v in dict(dmg=5.5, delay=0.04, mag=90, reload=1.4, spread=18, speed=540,
                                                      range=310, pierce=1, burn=6, fade=True).items())
    young, old_f = S.shot_image("flamer", 7, 0, (255, 140, 40), stage=0), S.shot_image("flamer", 7, 0, (255, 140, 40), stage=7)
    res["flame grows with age"] = young.get_bounding_rect().width < old_f.get_bounding_rect().width

    def flame_stage(used):
        got = []
        real_si = S.shot_image
        S.shot_image = lambda look, size, ang, col, stage=0, glow=True: got.append(stage) or real_si(look, size, ang, col, stage, glow)
        try:
            fb = Bullet((50, 50), V(1, 0) * 500, 1, "player", (255, 140, 40), 7, 310)
            fb.look = "flamer"
            fb.range = fb.max_range * (1 - used)
            S.draw_shot(scr, fb, 50, 50)
        finally:
            S.shot_image = real_si
        return got[-1]
    res["flame stage 0-1 at 10% used, 7 at 95%"] = flame_stage(0.10) <= 1 and flame_stage(0.95) == 7 and flame_stage(0.0) == 0
    pygame.time.get_ticks = lambda: 5000
    try:
        rnd = random.Random(4)
        fl = []
        for i in range(600):
            bb = Bullet((rnd.uniform(0, 1280), rnd.uniform(0, 720)), V(1, 0).rotate(rnd.uniform(0, 360)) * 540, 1,
                        "player", (255, 140, 40), 7, 310)
            bb.look = "flamer"
            bb.range = rnd.uniform(0, 310)
            fl.append(bb)
        fsz, t0 = {}, 0.0
        for f in range(30):
            if f == 5:
                t0 = time.perf_counter()
            for bb in fl:
                bb.draw(scr, (0, 0))
            fsz[f] = S.cache_size()
        fdt = time.perf_counter() - t0
    finally:
        pygame.time.get_ticks = real_ticks
    res["600 flames: cache steady, < 3 s"] = fsz[4] == fsz[29] and fdt < 3.0
    gi = guns.gun_image("flamer")
    res["flamethrower model: long nozzle, cached"] = (gi.get_width() >= 2 * gi.get_height() and gi is guns.gun_image("flamer")
        and hashlib.md5(pygame.image.tobytes(gi, "RGBA")).hexdigest() != "64ee2e2124d594a2d4637df81b5971f9")
    for k, v in res.items():
        print(f"  {k:38s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def rocket(app):
    """Rocket Launcher: 75 damage, 130 blast, rockets steer toward the cursor (not enemies) and stop at it."""
    from game.entities import Bullet
    res = {}
    W = C.WEAPONS["rocket"]
    res["rocket: dmg 100, mag 4, explode 130, guided"] = W["dmg"] == 100 and W["mag"] == 4 and W["explode"] == 130 and W.get("guided") is True

    def heading(b):
        return math.atan2(b.vel.y, b.vel.x)

    def adiff(a, b):
        return abs((a - b + math.pi) % (2 * math.pi) - math.pi)

    def fire(me, run, cursor, ang=0.0):
        me.pos = V(640, 400)
        me.aim_pos = V(me.pos) + V(cursor)
        return me.make_bullet(run, V(me.pos), ang, W)

    run, me, e = fresh_fight(app)
    run.enemies = []
    b = fire(me, run, (0, -400))
    res["rocket: bullet flagged guided"] = b.guided is True and b.guide_done is False
    h0 = heading(b)
    for _ in range(6):
        b.update(1 / 60, run)
    d = adiff(heading(b), h0)
    res["rocket: 0.1 s turn in (0.2, 0.31]"] = 0.2 < d <= 0.31
    best = 1e9
    for _ in range(90):
        b.update(1 / 60, run)
        best = min(best, b.pos.distance_to(me.aim_pos))
    res["rocket: passes within 40 px of cursor"] = best <= 40
    # cursor behind: no instant flip
    b = fire(me, run, (-400, 0))
    h0, el = heading(b), 0.0
    ok = True
    for _ in range(20):
        b.update(1 / 60, run)
        el += 1 / 60
        ok &= adiff(heading(b), h0) <= 3.0 * el + 0.01
    res["rocket: cursor behind, no instant flip"] = ok and adiff(heading(b), h0) > 0.5
    # arrival: guide_done, then straight
    b = fire(me, run, (0, -400))
    for _ in range(200):
        b.update(1 / 60, run)
        if b.guide_done:
            break
    res["rocket: guide_done on arrival"] = b.guide_done
    h1 = heading(b)
    for _ in range(30):
        b.update(1 / 60, run)
    res["rocket: no orbit after arrival"] = adiff(heading(b), h1) < 1e-6
    # homing item must not take over
    run, me, e = fresh_fight(app)
    me.stats["homing"] = 2
    e.pos = me.pos + V(0, 250)
    me.aim_pos = V(me.pos) + V(400, 0)
    b = me.make_bullet(run, V(me.pos), -math.pi / 2 + 0.0, W)
    res["rocket: homing item ignored (homing 0)"] = b.homing == 0
    for _ in range(12):
        b.update(1 / 60, run)
    # fired straight up, cursor to the right -> must turn clockwise toward +x, not toward the enemy below
    res["rocket: follows cursor, not enemy"] = b.vel.x > 0
    # shooter downed / gone
    run, me, e = fresh_fight(app)
    run.enemies = []
    b = fire(me, run, (0, -400))
    me.downed = True
    h0 = heading(b)
    for _ in range(10):
        b.update(1 / 60, run)
    ok = adiff(heading(b), h0) < 1e-6
    me.downed = False
    b = fire(me, run, (0, -400))
    b.src = None
    h0 = heading(b)
    for _ in range(10):
        b.update(1 / 60, run)
    ok &= adiff(heading(b), h0) < 1e-6
    me.dead = True
    b = fire(me, run, (0, -400))
    h0 = heading(b)
    for _ in range(10):
        b.update(1 / 60, run)
    ok &= adiff(heading(b), h0) < 1e-6
    me.dead = False
    res["rocket: downed/dead/no shooter -> straight"] = ok
    # blast
    run, me, e = fresh_fight(app)
    e.pos = V(me.pos) + V(120, 0)
    e.hp = e.max_hp = 10 ** 6
    hp0 = e.hp
    rb = me.make_bullet(run, V(me.pos), 0.0, W)
    rb.crit = False
    rb.die(run)  # the real explosion path (blast = 0.8 x the shot's damage, as for every explosive)
    lost = hp0 - e.hp
    res["rocket: blast hits at 120 px for 100 x mult"] = lost > 0 and abs(lost - 100 * me.damage_mult() * 0.8) < 0.1 * 100 * me.damage_mult()
    for k, v in res.items():
        print(f"  {k:38s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def doors(app):
    """Sliding doors: offsets, geometry, placement through doors (solo and split co-op), touch, art, netsync, speed."""
    import json
    import time
    import pygame
    from game import dungeon as D
    from game import settings as S
    from game.netsync import floor_msg, ClientWorld
    res = {}
    OPPS = {"N": "S", "S": "N", "W": "E", "E": "W"}

    # 1. generated floors: combat rooms slide their doors, everything else stays centred, every layout stays connected
    n_combat = n_off = 0
    in_range = centred = connected = True
    for i in range(40):
        random.seed(i)
        fi = 1 + i % 6
        rooms = D.generate_floor(10, fi, S.room_size_for(fi), S.boss_room_size_for(fi), treasure=True)
        for r in rooms.values():
            S.set_room_size(r.size)
            if r.kind == "combat":
                for d in r.doors:
                    f = D.door_frac(r, d)
                    in_range &= 0.25 <= f <= 0.75
                    n_combat += 1
                    n_off += abs(f - 0.5) >= 0.05
            else:
                centred &= all(D.door_frac(r, d) == 0.5 for d in r.doors)
            connected &= D.layout_ok(r.obstacles + r.pits, r.door_off, list(r.doors))
    S.set_room_size(None)
    res["40 floors: combat doors in [0.25, 0.75]"] = in_range and n_combat > 0
    res[f"  off-centre doors >= 30% ({n_off}/{n_combat})"] = n_off >= 0.3 * n_combat
    res["  every other room kind keeps centred doors"] = centred
    res["  every room passes layout_ok with its own doors"] = connected

    # 2. door_rect follows the offset along its own wall
    S.set_room_size(S.room_size_for(3))
    room = D.Room(0, 0, "combat")
    ok = True
    for d in "NSWE":
        base = D.door_rect(d)
        room.door_off = {d: 0.3}
        mv = D.door_rect(d, room)
        if d in "NS":
            ok &= abs(mv.centerx - (S.ROOM.left + 0.3 * S.ROOM.width)) <= 1 and (mv.y, mv.w, mv.h) == (base.y, base.w, base.h)
        else:
            ok &= abs(mv.centery - (S.ROOM.top + 0.3 * S.ROOM.height)) <= 1 and (mv.x, mv.w, mv.h) == (base.x, base.w, base.h)
        ok &= D.door_rect(d, None) == base and D.door_rect(d, D.Room(1, 1)) == base
    res["door_rect moves along its wall (N S W E)"] = ok
    room.door_off = {"N": 0.3}
    pn, pe, pc = D.door_pos("N", room), D.door_pos("E", room, inset=5), D.door_pos("N")
    res["door_pos is inset px inside, in front of the door"] = (
        abs(pn.x - D.door_rect("N", room).centerx) <= 1 and pn.y == S.ROOM.top + 50
        and pe == V(S.ROOM.right - 5, S.ROOM.centery) and pc.x == S.ROOM.centerx)
    S.set_room_size(None)

    # 3. solo: through a door lands at the matching door of the next room; the touch test follows the door
    run, _sc = new_run(app, {"start_floor": 1, "god": True}, seed=11)
    A = run.room
    d = next(iter(A.doors))
    B = run.rooms[tuple(A.doors[d])]
    A.locked.clear()
    B.cleared = True
    A.door_off = {d: 0.3}
    B.door_off = {OPPS[d]: 0.7}
    p = run.player
    with run.in_room(A):
        p.pos = D.door_pos(d, A, 5)
        touched = run.door_touched(p, A)
        p.pos = D.door_pos(d, None, 5)  # the centre of the wall
        centre = run.door_touched(p, A)
        p.pos = D.door_pos(d, A, 5)
    res["door_touched: fires at the moved door, not at the centre"] = touched == d and centre is None
    run.check_doors()
    with run.in_room(B):
        want = D.door_pos(OPPS[d], B)
        got = V(p.pos)
    res["solo: arrives at the next room's matching (moved) door"] = run.room is B and (got - want).length() <= 2

    # 4. co-op, split: two players through different doors at once each land at their own room's door
    random.seed(5)
    roster = [dict(pid=i, name=f"P{i}", char=C.CHARACTERS[0]["id"], upgrades={}) for i in range(2)]
    run = Run(app, roster, 1, {"start_floor": 1, "god": True}, 0)
    for _ in range(40):
        if len(run.room.doors) >= 2:
            break
        run = Run(app, roster, 1, {"start_floor": 1, "god": True}, 0)
    A = run.room
    d1, d2 = list(A.doors)[:2]
    A.locked.clear()
    ts = {}
    for dd, f in ((d1, 0.7), (d2, 0.2)):
        T = run.rooms[tuple(A.doors[dd])]
        T.cleared, T.kind, T.locked = True, "treasure", set()
        T.door_off = {OPPS[dd]: f}
        ts[dd] = T
    A.door_off = {d1: 0.35, d2: 0.65}
    p0, p1 = run.players
    with run.in_room(A):
        p0.pos, p1.pos = D.door_pos(d1, A, 5), D.door_pos(d2, A, 5)
    run.check_doors()
    run.check_doors()
    good = run.room_of(p0) is ts[d1] and run.room_of(p1) is ts[d2]
    for p, dd in ((p0, d1), (p1, d2)):
        with run.in_room(ts[dd]):
            good &= (V(p.pos) - D.door_pos(OPPS[dd], ts[dd])).length() <= 2
    res["co-op split: each player lands at their own target door"] = good

    # 5. a locked door draws at its moved rect
    A = run.rooms[(0, 0)]
    S.set_room_size(A.size)
    run.room = A
    A.cleared, A.door_off = True, {d1: 0.3}
    A.locked = {d1}
    surf = pygame.Surface(S.world_size())
    surf.fill((1, 2, 3))
    try:
        run.draw_doors(surf, (0, 0))
        drawn = surf.get_at(D.door_rect(d1, A).center)[:3] != (1, 2, 3)
    except Exception:
        traceback.print_exc()
        drawn = False
    res["locked door draws at its moved rect"] = drawn

    # 6. netsync: door_off crosses the wire (JSON), and a row without it still rebuilds with centred doors
    run.room = run.rooms[(0, 0)]
    msg = json.loads(json.dumps(floor_msg(run)))
    cw = ClientWorld(app, 0)
    cw.apply_floor(msg)
    same = (all(cw.rooms[k].door_off == r.door_off for k, r in run.rooms.items())
            and any(r.door_off for r in run.rooms.values()))
    msg["rooms"] = [row[:11] for row in msg["rooms"]]
    try:
        cw.apply_floor(msg)
        legacy = all(D.door_frac(r, dd) == 0.5 for r in cw.rooms.values() for dd in r.doors)
    except Exception:
        traceback.print_exc()
        legacy = False
    res["netsync: floor message keeps door_off"] = same
    res["netsync: a row without door_off rebuilds centred"] = legacy

    # 6b. a door-side key off the wire that is only a substring of "NSWE" is not a side ("NS" used to pass)
    msg = json.loads(json.dumps(floor_msg(run)))
    msg["rooms"][0][11] = {"NS": 0.9, "N": 0.4}
    cw.apply_floor(msg)
    row0 = cw.rooms[(msg["rooms"][0][0], msg["rooms"][0][1])]
    res["netsync: only N / S / W / E count as door sides"] = "NS" not in row0.door_off and row0.door_off.get("N") == 0.4

    # 6c. Maikel's Blink Strike tail and its lobby line read Chinese in the zh lobby
    from game import i18n
    i18n.load("zh")
    tail = i18n.tr("zip toward the cursor, cutting everything on the way.")
    line = i18n.tr("Blink Strike · 6s · zip toward the cursor, cutting everything on the way.")
    i18n.load("en")
    res["zh lobby: Blink Strike tail and line are translated"] = (
        any("\u4e00" <= ch <= "\u9fff" for ch in tail) and "zip" not in tail and "zip" not in line and "6" in line)

    # 7. ten new room shapes: subrooms, hallways and odd walls that respect the sliding doors
    NEW = ["four", "twin", "chamber", "zigzag", "crossroads", "ring", "diagonal", "ubay", "fingers", "alcoves"]
    res["SHAPES has the ten new ids, each once"] = all(D.SHAPES.count(n) == 1 for n in NEW)
    counts = {n: 0 for n in NEW}
    connected = clear = inside = chamber_ok = True
    for seed in range(200):
        random.seed(seed)
        S.set_room_size(S.room_size_for(1 + seed % 6))
        r = D.Room(0, 0, "combat")
        D.build_combat_room(r)
        counts[r.shape] = counts.get(r.shape, 0) + 1
        connected &= D.layout_ok(r.obstacles + r.pits, r.door_off)
        L, T, R_, B = S.ROOM.left, S.ROOM.top, S.ROOM.right, S.ROOM.bottom
        c = {d: D._door_c(d, D.door_frac(r, d)) for d in "NSWE"}
        d_ = 3 * D._CW // 2
        cors = [pygame.Rect(c["N"] - D._CW, T, 2 * D._CW, d_), pygame.Rect(c["S"] - D._CW, B - d_, 2 * D._CW, d_),
                pygame.Rect(L, c["W"] - D._CW, d_, 2 * D._CW), pygame.Rect(R_ - d_, c["E"] - D._CW, d_, 2 * D._CW)]
        clear &= not any(w.colliderect(k) for w in r.walls for k in cors)
        inside &= all(S.ROOM.contains(w) for w in r.walls)
        if r.shape == "chamber":  # the reward spot (the room's middle) is never inside the side chamber
            r.reward = "gold"
            chamber_ok &= not any(w.collidepoint(S.ROOM.center) for w in r.walls)
    S.set_room_size(None)
    print("  shape counts over 200 rooms:", {k: v for k, v in sorted(counts.items())})
    res["200 rooms: every new shape appears >= 5 times"] = all(counts[n] >= 5 for n in NEW)
    res["  every room passes layout_ok with its doors"] = connected
    res["  no wall (any shape) touches a door's corridor"] = clear
    res["  no wall lies outside ROOM"] = inside
    rr = D.Room(0, 0, "challenge")
    other = set()
    for seed in range(60):
        random.seed(seed)
        S.set_room_size(S.room_size_for(1))
        D.build_room(rr)
        other.add(rr.shape)
    S.set_room_size(None)
    res["  other room kinds never get the new shapes"] = not (other & set(NEW))

    # 7a. old shapes keep their share when doors slide: door offsets are clamped to what a shape allows, not rejected
    def shape_shares(sliding, n=900):
        cnt = {}
        ok_all = True
        for seed in range(n):
            random.seed(5000 + seed)
            S.set_room_size(S.room_size_for(1 + seed % 6))
            rr_ = D.Room(0, 0, "combat")
            for dd in random.sample("NSWE", random.choice([2, 3, 3, 4, 4])):  # a real room has doors on some sides
                rr_.doors[dd] = (1, 1)
            D.build_combat_room(rr_, sliding)
            cnt[rr_.shape] = cnt.get(rr_.shape, 0) + 1
            if sliding:
                ok_all &= D.layout_ok(rr_.obstacles + rr_.pits, rr_.door_off, list(rr_.doors))
                L, T, R_, B = S.ROOM.left, S.ROOM.top, S.ROOM.right, S.ROOM.bottom
                c = {dd: D._door_c(dd, D.door_frac(rr_, dd)) for dd in rr_.doors}
                dd_ = 3 * D._CW // 2
                cr = {"N": pygame.Rect(c.get("N", 0) - D._CW, T, 2 * D._CW, dd_), "S": pygame.Rect(c.get("S", 0) - D._CW, B - dd_, 2 * D._CW, dd_),
                      "W": pygame.Rect(L, c.get("W", 0) - D._CW, dd_, 2 * D._CW), "E": pygame.Rect(R_ - dd_, c.get("E", 0) - D._CW, dd_, 2 * D._CW)}
                ok_all &= not any(w.colliderect(cr[dd]) for w in rr_.walls for dd in rr_.doors)
        S.set_room_size(None)
        return cnt, ok_all
    base_cnt, _ = shape_shares(False)
    slide_cnt, slide_ok = shape_shares(True)
    OLD = ["normal", "small", "hall", "tall", "plus", "lcorner", "pillar"]
    print("  shape share over 900 combat rooms (centred -> sliding):",
          {k: f"{base_cnt.get(k, 0) / 9:.1f}% -> {slide_cnt.get(k, 0) / 9:.1f}%" for k in OLD + NEW})
    res["900 rooms: each old shape keeps >= 70% of its centred share"] = all(
        slide_cnt.get(k, 0) >= 0.7 * base_cnt.get(k, 0) for k in OLD)
    res["  each new shape still appears with sliding doors"] = all(slide_cnt.get(k, 0) >= 5 for k in NEW)
    res["  doors, spawn points and corridors hold (only door sides checked)"] = slide_ok

    # 7b. enemies never spawn walled off: every point random_room_point can return is reachable from the doors
    stuck = 0
    for seed in range(600):
        random.seed(seed)
        S.set_room_size(S.room_size_for(1 + seed % 6))
        r = D.Room(0, 0, "combat")
        D.build_combat_room(r)
        obs = r.blockers()
        fo = r.door_off
        st = 20
        cols, rows = S.ROOM.width // st, S.ROOM.height // st
        def cells(pad):
            return {(x, y) for x in range(cols) for y in range(rows)
                    if not any(o.inflate(2 * pad, 2 * pad).collidepoint(S.ROOM.left + x * st + 10, S.ROOM.top + y * st + 10)
                               for o in obs)}
        free, spawn = cells(22), cells(25)  # where a player walks / where random_room_point may put an enemy
        sx0 = int((S.ROOM.centerx if not fo else S.ROOM.left + fo.get("N", 0.5) * S.ROOM.width) - S.ROOM.left) // st
        seen, q = {(sx0, 2)}, [(sx0, 2)]
        while q:
            cx_, cy_ = q.pop()
            for nb in ((cx_ + 1, cy_), (cx_ - 1, cy_), (cx_, cy_ + 1), (cx_, cy_ - 1)):
                if nb in free and nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        # every cell random_room_point could pick (60 px in from the walls, 25 px off every blocker)
        if any((x, y) not in seen for (x, y) in spawn if 3 <= x < cols - 3 and 3 <= y < rows - 3):
            stuck += 1
    S.set_room_size(None)
    res["600 rooms: no spawn point is walled off"] = stuck == 0

    # 8. speed: sliding doors cost at most 1.5x a floor's generation time
    def gen_time(offsets):
        best = 9e9
        for _rep in range(5):
            t0 = time.perf_counter()
            for i in range(10):
                random.seed(100 + i)
                fi = 1 + i % 6
                D.generate_floor(10, fi, S.room_size_for(fi), S.boss_room_size_for(fi), door_offsets=offsets)
            best = min(best, time.perf_counter() - t0)
        return best / 10
    base, slid = gen_time(False), gen_time(True)
    S.set_room_size(None)
    print(f"  floor generation: centred {base * 1000:.1f} ms, sliding {slid * 1000:.1f} ms ({slid / base:.2f}x)")
    res["generation <= 1.5x the centred time"] = slid <= 1.5 * base
    random.seed(7)
    rooms = D.generate_floor(10, 2, S.room_size_for(2), S.boss_room_size_for(2), door_offsets=False)
    S.set_room_size(None)
    res["door_offsets=False keeps every door centred"] = all(not r.door_off for r in rooms.values())

    for k, v in res.items():
        print(f"  {k:55s} {'OK' if v else 'FAIL'}")
    return all(res.values())


class FakePipe:
    """Stands in for Discord's local pipe: answers every frame, records what the game sent."""

    def __init__(self, log, fail_write=False, hang=None, chatty=False):
        import queue
        self.log, self.fail_write, self.hang, self.chatty = log, fail_write, hang, chatty
        self.replies = queue.Queue()
        self.closed = False

    def write(self, data):
        import json
        import struct
        if self.fail_write:
            raise BrokenPipeError("Discord went away")
        op, n = struct.unpack("<II", data[:8])
        msg = json.loads(data[8:8 + n].decode("utf-8"))
        self.log.append((op, msg))
        if op == 4:  # a PONG needs no answer
            return
        frames = []
        if self.chatty and op == 1:  # Discord may ping, or send an event, before it answers
            frames += [(3, {"ping": 1}), (1, {"evt": "SOMETHING_ELSE", "nonce": None})]
        frames.append((1, {"evt": "READY"} if op == 0 else {"cmd": msg.get("cmd"), "nonce": msg.get("nonce")}))
        for fop, fmsg in frames:
            body = json.dumps(fmsg).encode()
            for b in struct.pack("<II", fop, len(body)) + body:
                self.replies.put(bytes([b]))

    def read(self, n):
        if self.hang is not None:
            self.hang.wait()
        return b"".join(self.replies.get(timeout=5) for _ in range(n))

    def close(self):
        self.closed = True


def discord(app):
    """Discord Rich Presence: never blocks or raises without Discord, reconnects, clears when off, and the status
    follows the scene."""
    import threading
    import time
    from game import discord_rpc as D
    from game.lobby import MainMenu
    from game.scenes import ResultScene
    res = {}

    def wait(cond, secs=3.0):
        t = time.time()
        while time.time() - t < secs:
            if cond():
                return True
            time.sleep(0.01)
        return False

    log, tries = [], []

    def connect():  # Discord closed at first, open on the second try
        tries.append(1)
        if len(tries) == 1:
            raise OSError("no Discord")
        return FakePipe(log)

    p = D.Presence(connect=connect)
    p.RETRY, p.MIN_GAP = 0.05, 0.0
    t = time.perf_counter()
    p.set({"details": "In the main menu"})
    res["set() returns at once"] = time.perf_counter() - t < 0.01
    res["reconnects once Discord is there"] = wait(lambda: p.connected and any(op == 1 for op, _ in log))
    hand = next((m for op, m in log if op == 0), {})
    res["handshake uses the app id"] = hand.get("client_id") == D.CLIENT_ID == "1577029047857455144"
    acts = [m for op, m in log if op == 1 and m.get("cmd") == "SET_ACTIVITY"]
    res["activity sent"] = bool(acts) and acts[-1]["args"]["activity"]["details"] == "In the main menu"
    n = len(log)
    p.enabled = False
    res["off clears the status"] = wait(lambda: any(op == 1 and "activity" not in m["args"] for op, m in log[n:]))
    n = len(log)
    p.set({"details": "x"})
    time.sleep(0.2)
    res["off sends nothing more"] = len(log) == n
    p.close()

    log2, pipes = [], []

    def connect2():  # the first connection breaks on its first write, the next one works
        pipes.append(FakePipe(log2, fail_write=not pipes))
        return pipes[-1]

    p = D.Presence(connect=connect2)
    p.RETRY, p.MIN_GAP = 0.05, 0.0
    p.set({"details": "F1-1"})
    res["broken pipe: reconnects"] = wait(lambda: len(pipes) >= 2 and any(op == 1 for op, _ in log2))
    res["broken pipe: old one closed"] = pipes[0].closed
    p.close()

    hang = threading.Event()
    p = D.Presence(connect=lambda: FakePipe([], hang=hang))
    p.RETRY, p.MIN_GAP = 0.05, 0.0
    p.set({"details": "a"})
    time.sleep(0.1)
    t = time.perf_counter()
    for i in range(50):
        p.set({"details": str(i)})
    res["Discord hanging never blocks set()"] = time.perf_counter() - t < 0.05
    t = time.perf_counter()
    p.close()
    res["close() never hangs"] = time.perf_counter() - t < 0.5
    hang.set()

    def no_discord():
        raise OSError("no Discord")

    p = D.Presence(connect=no_discord)
    p.RETRY = 0.01
    p.set({"details": "a"})
    time.sleep(0.1)
    res["no Discord: quiet, not connected"] = not p.connected and p.sent == 0
    p.close()

    # switched off and quickly on again: back at once, not after the 15 s retry wait
    log4 = []
    p = D.Presence(connect=lambda: FakePipe(log4))
    p.RETRY, p.MIN_GAP = 10.0, 0.0
    p.set({"details": "a"})
    wait(lambda: p.sent >= 1)
    p.enabled = False
    wait(lambda: not p.connected)
    n = len(log4)
    p.enabled = True
    p.set({"details": "a"})
    res["off then on: back at once"] = wait(lambda: any(op == 1 and "activity" in m.get("args", {}) for op, m in log4[n:]),
                                            1.5)
    p.close()

    # Discord pings and sends other events: pings get a PONG, and every reply is matched to its request
    log5, pipes5 = [], []
    p = D.Presence(connect=lambda: pipes5.append(FakePipe(log5, chatty=True)) or pipes5[-1])
    p.RETRY, p.MIN_GAP = 0.05, 0.0
    p.set({"details": "a"})
    wait(lambda: p.sent >= 1)
    p.set({"details": "b"})
    wait(lambda: p.sent >= 2)
    time.sleep(0.1)
    res["ping answered with pong"] = any(op == 4 for op, _ in log5)
    res["replies matched (nothing left unread)"] = p.sent >= 2 and pipes5 and pipes5[-1].replies.empty() and len(pipes5) == 1
    p.close()

    # a restarted Discord is found even when the status never changes: the same status is sent again now and then
    log3 = []
    p = D.Presence(connect=lambda: FakePipe(log3))
    p.RETRY, p.MIN_GAP, p.KEEPALIVE = 0.05, 0.0, 0.2
    p.set({"details": "In the main menu"})
    res["same status re-sent (finds a restarted Discord)"] = wait(
        lambda: sum(op == 1 and m.get("cmd") == "SET_ACTIVITY" for op, m in log3) >= 3)
    p.close()

    # Discord alive but never answering: the read gives up and it tries again (a real Windows pipe that stays silent)
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateNamedPipeW.restype = wintypes.HANDLE
        k32.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR] + [wintypes.DWORD] * 6 + [ctypes.c_void_p]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        name = rf"\\.\pipe\gg-discord-test-{os.getpid()}"
        servers = [k32.CreateNamedPipeW(name, 3, 0, 255, 4096, 4096, 0, None) for _ in range(4)]
        tries = []

        def silent():  # counts only connections that really reached the pipe
            conn = D._win_open(name, timeout=0.2)
            tries.append(1)
            return conn

        p = D.Presence(connect=silent)
        p.RETRY, p.MIN_GAP = 0.05, 0.0
        p.set({"details": "a"})
        res["silent Discord: gives up and retries"] = wait(lambda: len(tries) >= 2) and not p.connected
        p.close()
        time.sleep(0.3)
        for h in servers:
            k32.CloseHandle(h)

    # the status for each scene
    res["setting defaults on"] = app.meta.settings.get("discord") is True
    app.set_scene(MainMenu(app))
    st = D.status_for(app) or {}
    res["menu status"] = st.get("details") == "In the main menu" and st["assets"]["large_image"] == "logo"
    run, sc = new_run(app, {})
    app.set_scene(sc)
    st = D.status_for(app) or {}
    name = run.players[0].char["name"]
    res["run status: character and floor"] = st.get("details", "").startswith(name) and "F1-1" in st["details"]
    res["run status: solo"] = st.get("state") == "Solo"
    start = st.get("timestamps", {}).get("start")
    res["run status: start time"] = isinstance(start, int) and abs(start - (time.time() - run.time)) < 2
    run.time += 30
    res["start time stays put"] = (D.status_for(app) or {}).get("timestamps", {}).get("start") == start
    run.room.kind, run.room.cleared = "boss", False
    res["boss status"] = (D.status_for(app) or {}).get("details", "").startswith("Boss fight")
    run.room.kind, run.room.cleared = "final", True
    res["final fight is a boss fight"] = (D.status_for(app) or {}).get("details", "").startswith("Boss fight")
    run.final_beaten = True
    res["no boss fight once Ali is beaten"] = not (D.status_for(app) or {}).get("details", "").startswith("Boss fight")
    run.final_beaten = False
    run.room.kind, run.room.cleared = "start", True
    app.set_scene(ResultScene(app, sc.session, run=run))
    res["result status"] = (D.status_for(app) or {}).get("details") == "Run over"
    from game.lobby import CrashScene
    app.set_scene(CrashScene(app, "boom", ""))
    res["crash screen status"] = (D.status_for(app) or {}).get("details") == "Run over"
    # a co-op guest before the host's first snapshot: the lobby's player count, never "Co-op 0/8"
    from game.scenes import ClientGameScene
    cs = Session(app, "client")
    cs.players = {0: dict(pid=0, name="Host", char="ham", ready=True, upgrades={}),
                  1: dict(pid=1, name="Me", char="mika", ready=True, upgrades={})}
    cs.local_pid = 1
    app.set_scene(ClientGameScene(app, cs))
    res["guest before first snapshot: Co-op 2/8"] = (D.status_for(app) or {}).get("state") == "Co-op 2/8"
    app.set_scene(MainMenu(app))

    for k, v in res.items():
        print(f"  {k:55s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def no_ability_cards(fn):
    """Run a section with ability cards switched off in level-ups (it counts items and blessings in its pickers)."""
    def run_it(app):
        chance, pity = AB.CHANCE, AB.PITY
        AB.CHANCE, AB.PITY = 0.0, 10 ** 9
        try:
            return fn(app)
        finally:
            AB.CHANCE, AB.PITY = chance, pity
    return run_it


def abilities(app):
    """Ability cards in level-ups: the offer rules, picking, co-op, the card table and its Chinese."""
    import json
    from game import i18n as I
    from game import netsync as ns
    res = {}

    def mk(cid, extra=()):
        roster = [dict(pid=0, name="A", char=cid, upgrades={})] + [
            dict(pid=i + 1, name="B", char=c, upgrades={}) for i, c in enumerate(extra)]
        random.seed(5)
        run = Run(app, roster, 1, {"start_floor": 1}, 0)
        for q in run.players:
            q.god = False
            q.first_level_done = True
        return run, run.players[0]

    def open_level(run, p):
        p.level_bank = max(1, p.level_bank)
        p.boon_choice = None
        run.open_level_choice(p)
        return p.boon_choice

    def seen(run, p, rolls=600):
        out = set()
        for _ in range(rolls):
            p.abil_dry = 3
            bc = open_level(run, p)
            out |= {o[0] for o, t in zip(bc["offers"], bc["types"]) if t == "ability"}
        return out

    run, me = mk("mika")
    n, ok = 0, True
    for _ in range(2000):
        me.abil_dry = 0
        bc = open_level(run, me)
        if "ability" in bc["types"]:
            n += 1
            ok &= bc["types"] == ["item", "ability", "boon"] and bc["offers"][1][0].startswith("slam_") \
                and bc["offers"][1][1] == 1
    res["ability card share 30-40%"] = 0.30 <= n / 2000 <= 0.40
    res["a picker with one: item, ability, blessing; a slam card at Lv 1"] = ok and n > 0
    ok = True
    for _ in range(100):
        me.abil_dry = AB.PITY
        ok &= "ability" in open_level(run, me)["types"]
    res["pity: 3 dry level-ups -> the next has one"] = ok
    chance, AB.CHANCE = AB.CHANCE, 0.0
    me.abil_dry = 0
    for _ in range(3):
        open_level(run, me)
    dry = me.abil_dry
    bc = open_level(run, me)
    AB.CHANCE = chance
    res["dry counter counts up, then the pity card comes and resets it"] = dry == 3 and \
        "ability" in bc["types"] and me.abil_dry == 0
    run, me = mk("mika")
    me.first_level_done = False
    me.abil_dry = 3
    bc = open_level(run, me)
    res["the first level picker never has one"] = bc["types"] == ["boon"] * 3 and me.abil_dry == 3

    run, me = mk("david")
    s = seen(run, me)
    res["david solo: no coop cards, no Rapid Doses before Antidote"] = bool(s) and not any(
        AB.ABILITIES[a]["coop"] for a in s) and "heal_rapid" not in s and "heal_antidote" in s
    me.abil["heal_antidote"] = 1
    res["david solo: Rapid Doses after Antidote"] = "heal_rapid" in seen(run, me)
    run, me = mk("david", ["mika"])
    res["david in co-op: coop cards and Rapid Doses"] = {"heal_triage", "heal_overdose", "heal_medic", "med_defib",
                                                         "heal_rapid"} <= seen(run, me)
    run, me = mk("maikel")
    res["maikel: blink and blade cards"] = {AB.ABILITIES[a]["owner"] for a in seen(run, me)} == {"blink", "blade"}
    run, me = mk("ham")
    res["ham: only fan cards"] = {a.split("_")[0] for a in seen(run, me)} == {"fan"}

    # Lv 3 is never offered; nothing left -> a normal item card
    run, me = mk("mika")
    me.abil["slam_big"] = 3
    res["a Lv 3 card is never offered"] = "slam_big" not in seen(run, me)
    for a, c in AB.ABILITIES.items():
        if c["owner"] == "slam":
            me.abil[a] = 3
    me.abil_dry = 3
    bc = open_level(run, me)
    res["all cards at Lv 3: the second card is an item"] = bc["types"] == ["item", "item", "boon"] and \
        AB.roll(run, me) is None

    # picking: +1 rank, one banked level, the next picker rolls afresh
    run, me = mk("mika")
    me.abil_dry = 3
    me.level_bank = 2
    bc = open_level(run, me)
    aid = bc["offers"][1][0]
    pick(run, me, 1)
    res["picking raises the rank and consumes a level"] = me.abil == {aid: 1} and me.level_bank == 1 and \
        not me.boon_choice and me.inv >= 1.0
    me.abil_dry = 3
    bc = open_level(run, me)
    res["the next picker rolls afresh"] = bc["types"][1] == "ability" and bc["left"] == 1
    me.abil = {aid: 2}
    me.boon_choice = dict(kind="level", level=3, offers=[["x", 1], [aid, 3], ["y", 1]],
                          types=["item", "ability", "boon"], opened=-99.0, left=1)
    me.level_bank = 1
    pick(run, me, 1)
    res["a Lv 2 card picked goes to Lv 3"] = me.abil[aid] == 3
    me.boon_choice = dict(kind="level", level=3, offers=[["x", 1], [aid, 4], ["y", 1]],
                          types=["item", "ability", "boon"], opened=-99.0, left=1)
    me.level_bank = 1
    pick(run, me, 1)
    res["a rank never goes past Lv 3"] = me.abil[aid] == 3

    # co-op: player 2 picks, only their cards change; a client sees the same
    run, a = mk("mika", ["maikel"])
    b = run.players[1]
    b.abil_dry = 3
    b.level_bank = 1
    bc = open_level(run, b)
    aid = bc["offers"][1][0]
    pick(run, b, 1)
    res["co-op: player 2's card is theirs"] = b.abil == {aid: 1} and not a.abil
    try:
        snap = ns.common_snapshot(run, [])
        snap["me"] = json.loads(json.dumps(ns.me_snapshot(b)))
        cw = ns.ClientWorld(app, 1)
        cw.floor_sig = snap.get("fs")
        cw.apply_snap(json.loads(json.dumps(snap)))
        res["co-op: the client's abil equals the host's"] = cw.pviews[1].abil == b.abil
    except Exception:
        traceback.print_exc()
        res["co-op: the client's abil equals the host's"] = False

    # old pickers and players without `abil` still work
    run, me = mk("mika")
    iid = next(i for i, d in C.ITEMS.items() if d["rarity"] != "boss")
    me.level_bank = 1
    me.boon_choice = dict(kind="level", level=2, offers=[[iid, "common"]], opened=-99.0, left=1)
    try:
        run.choose_boon(me, 0)
        ok = me.items.get(iid) == 1 and not me.boon_choice
    except Exception:
        traceback.print_exc()
        ok = False
    res["an old picker (no types) still takes the item"] = ok
    bare = type("Bare", (), {})()
    res["val/rank/cd_cut on a player without abil"] = AB.val(bare, "slam_big") == 0 and AB.rank(bare, "slam_big") == 0 \
        and AB.cd_cut(bare) == 0 and AB.val2(bare, "fan_hot") == 0 and AB.pool(bare, True) == []
    me.abil = {"fan_quick": 3, "oc_coolant": 3, "bub_soap": 3}
    res["cd_cut is capped at 35%"] = AB.cd_cut(me) == AB.CD_CAP
    me.abil = {"fan_hot": 2}
    res["val and val2 read the rank"] = AB.val(me, "fan_hot") == 40 and AB.val2(me, "fan_hot") == 1

    # the table: 50 cards, 3 values, a name, text with {v}; every English text has Chinese
    per = {}
    for c in AB.ABILITIES.values():
        per[c["owner"]] = per.get(c["owner"], 0) + 1
    res["50 cards: 4 per special, 5 heal gun, 5 blade"] = len(AB.ABILITIES) == 50 and per.pop("healgun") == 5 and \
        per.pop("blade") == 5 and set(per) == set(AB.OWNER_NAMES) - {"healgun", "blade"} and \
        all(v == 4 for v in per.values())
    prefixes = ("fan", "slam", "oc", "orb", "bub", "med", "beam", "sun", "gren", "blink", "heal", "blade")
    res["every card: 3 vals, a name, {v} in the text, an owner prefix"] = all(
        len(c["vals"]) == 3 and c["name"] and "{v}" in c["desc"] and a.split("_")[0] in prefixes and
        (not c["needs"] or c["needs"] in AB.ABILITIES) and ("{w}" in c["desc"]) == bool(c["extra"])
        for a, c in AB.ABILITIES.items())
    I.load("zh")
    try:
        texts = [c["name"] for c in AB.ABILITIES.values()] + list(AB.OWNER_NAMES.values()) + \
            [AB.text(a, r) for a in AB.ABILITIES for r in (1, 2, 3)]
        missing = [t for t in texts if I.tr(t) == t]
    finally:
        I.load("en")
    if missing:
        print("   no Chinese for:", missing[:6])
    res["every name and text has Chinese"] = not missing
    for k, v in res.items():
        print(f"  {k:28s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def _ab_fight(app, special, abil, dist=250):
    """A fresh fight with the player holding `special` and the cards `abil` (invulnerable: the cards are measured on
    the enemy `dist` px away and on timers, not on how the fight goes)."""
    run, me, e = fresh_fight(app)
    me.special, me.abil, me.special_cd = special, dict(abil), 0.0
    me.god = True
    e.pos = me.pos + V(dist, 0)
    run.timers = []
    return run, me, e


def _ab_step(run, secs, pin=None):
    """Run the game for `secs`; `pin` = (enemy, position) keeps that enemy where it stands (nothing else moves it)."""
    for _ in range(int(round(secs * 60))):
        if pin:
            pin[0].pos, pin[0].knock = V(pin[1]), V()
        run.update(1 / 60, {})


def _ab_count(obj, name):
    """Wrap obj.name so every call is logged (and passed on); returns the log."""
    calls, real = [], getattr(obj, name)

    def wrapped(*a, **k):
        calls.append((a, k))
        return real(*a, **k)
    setattr(obj, name, wrapped)
    return calls


def abilities_a(app):
    """Ability cards of Fan the Hammer, Desk Slam, Overclock, Orbital Strike and Bubble Shield: each card's effect at
    Lv 3 against none, the cooldown cap, and the spawned effects staying bounded."""
    res = {}

    def top(*ids):
        return {a: 3 for a in ids}

    # --- Fan the Hammer
    def fan(abil, wait=0.0):
        run, me, e = _ab_fight(app, "fan", abil)
        shots = _ab_count(me, "bullet")
        me.use_special(run, me.pos + V(100, 0))
        mine = [b for b in run.bullets if b.owner == "player"]
        _ab_step(run, wait, (e, e.pos))
        return me, shots, mine
    me, shots, mine0 = fan({})
    me3, shots3, mine3 = fan(top("fan_barrels"))
    res["fan: 18 bullets, 36 with More Barrels"] = len(shots) == 18 and len(shots3) == 36 and len(mine3) == 36
    res["fan: base bullet 22 x special_mult, pierce 1"] = abs(mine0[0].dmg - 22 * me.special_mult()) < 1e-6 and \
        mine0[0].pierce == 1
    me3, shots3, mine3 = fan(top("fan_hot"))
    res["fan: Hot Lead dmg x1.6, pierce +2"] = abs(mine3[0].dmg / mine0[0].dmg - 1.6) < 1e-6 and mine3[0].pierce == 3
    me3, shots3, mine3 = fan(top("fan_echo"), 0.1)
    res["fan: no second ring before 0.25 s"] = len(shots3) == 18
    me3, shots3, mine3 = fan(top("fan_echo"), 0.3)
    res["fan: Echo Ring, a second ring at 100%"] = len(shots3) == 36
    echo_proc = []
    for rk in (1, 2, 3):
        run, me3, e = _ab_fight(app, "fan", {"fan_echo": rk})
        me3.use_special(run, me3.pos + V(100, 0))
        first = {id(b) for b in run.bullets}
        _ab_step(run, 0.3, (e, e.pos))
        second = [b for b in run.bullets if b.owner == "player" and id(b) not in first]
        echo_proc.append(len(second) == 18 and all(b.proc == 0 for b in second) and all(b.proc == 1 for b in run.bullets if id(b) in first))
    res["fan: Echo Ring bullets roll no on-hit effects at every rank"] = all(echo_proc)
    run, me3, e = _ab_fight(app, "fan", top("fan_echo"))
    shots3 = _ab_count(me3, "bullet")
    me3.use_special(run, me3.pos + V(100, 0))
    _ab_step(run, 2.5, (e, e.pos))
    res["fan: Echo Ring is bounded (36 bullets, nothing after 2 s)"] = len(shots3) == 36
    run, me, e = _ab_fight(app, "fan", {})
    me.use_special(run, me.pos)
    run2, me2, e2 = _ab_fight(app, "fan", top("fan_quick"))
    me2.use_special(run2, me2.pos)
    res["fan: Quickdraw cooldown x0.70"] = abs(me.special_cd - 6.0) < 1e-6 and abs(me2.special_cd - 4.2) < 1e-6

    # --- Desk Slam
    def slam(abil, dist, wait=0.0):
        run, me, e = _ab_fight(app, "slam", abil, dist)
        pos, hp = V(e.pos), e.hp
        me.use_special(run, me.pos + V(100, 0))
        first, stun = hp - e.hp, e.stun_t
        _ab_step(run, wait, (e, pos))
        return first, stun, hp - e.hp
    run, me, e = _ab_fight(app, "slam", {})
    out = 190 + e.radius + 20  # outside the normal slam, inside a 1.6x one
    res["slam: Bigger Desk widens the hit (+60%)"] = slam({}, out)[0] == 0 and slam(top("slam_big"), out)[0] > 0
    res["slam: stun 0.6 s, 2.1 s with Concussion"] = abs(slam({}, 100)[1] - 0.6) < 1e-6 and \
        abs(slam(top("slam_stun"), 100)[1] - 2.1) < 1e-6
    base = slam({}, 100, 1.0)
    early = slam(top("slam_after"), 100, 0.4)
    late = slam(top("slam_after"), 100, 0.6)
    res["slam: no Aftershock before 0.5 s"] = abs(early[2] - early[0]) < 1e-6 and abs(base[2] - base[0]) < 1e-6
    res["slam: Aftershock hits 0.5 s later for 80%"] = abs(late[2] - base[0] * 1.8) < 1e-3 * base[0]
    run, me, e = _ab_fight(app, "slam", top("slam_after"), 100)
    calls = _ab_count(me, "slam_hit")
    me.use_special(run, me.pos)
    _ab_step(run, 2.5, (e, e.pos))
    res["slam: Aftershock is bounded (one extra slam)"] = len(calls) == 2
    run, me, e = _ab_fight(app, "slam", top("slam_armor"), 100)
    me.god, me.max_hp, me.hp, e.active = False, 10 ** 6, 10 ** 6, False
    me.use_special(run, me.pos)
    me.inv = 0
    me.hurt(100, run)
    cut = 10 ** 6 - me.hp
    me.hp = 10 ** 6
    _ab_step(run, 3.1)
    me.hp, me.inv = 10 ** 6, 0
    me.hurt(100, run)
    res["slam: Paperwork Armor takes 35% less for 3 s"] = abs(cut - 65) < 1e-6 and abs(10 ** 6 - me.hp - 100) < 1e-6

    # --- Overclock
    run, me, e = _ab_fight(app, "overclock", {})
    spd = me.speed()
    me.use_special(run, me.pos)
    res["overclock: lasts 4 s, cooldown 12 s"] = abs(me.overclock_t - 4.0) < 1e-6 and abs(me.special_cd - 12.0) < 1e-6
    run, me, e = _ab_fight(app, "overclock", top("oc_long", "oc_coolant", "oc_rush"))
    me.use_special(run, me.pos)
    res["overclock: Long Shift lasts 8.5 s (free ammo too)"] = abs(me.overclock_t - 8.5) < 1e-6 and \
        abs(me.free_ammo_t - 8.5) < 1e-6
    res["overclock: Coolant cooldown x0.70"] = abs(me.special_cd - 8.4) < 1e-6
    res["overclock: Rush move speed x1.35 while active"] = abs(me.speed() - spd * 1.35) < 1e-6
    me.overclock_t = 0.0
    res["overclock: Rush ends with it"] = abs(me.speed() - spd) < 1e-6
    run, me, e = _ab_fight(app, "overclock", top("oc_discharge"), 100)
    me.use_special(run, me.pos)
    hp = e.hp
    me.tick_timers(3.9, run)
    res["overclock: no Discharge while it runs"] = e.hp == hp and me.overclock_t > 0
    me.tick_timers(0.2, run)
    res["overclock: Discharge on end = 100 x special_mult"] = abs((hp - e.hp) - 100 * me.special_mult()) < 1e-3 and \
        me.overclock_t == 0
    hp = e.hp
    me.tick_timers(1.0, run)
    res["overclock: Discharge fires once"] = e.hp == hp
    run, me, e = _ab_fight(app, "overclock", {}, 100)
    me.use_special(run, me.pos)
    hp = e.hp
    me.tick_timers(5.0, run)
    res["overclock: no Discharge without the card"] = e.hp == hp

    # --- Orbital Strike
    def orbital(abil, dist=0):
        run, me, e = _ab_fight(app, "orbital", abil)
        aim = me.pos + V(300, 0)
        e.pos = aim + V(dist, 0)
        booms, real = [], run.explode
        run.explode = lambda *a, **k: (booms.append((V(a[0]), a[1], a[2])), real(*a, **k))[1]
        me.use_special(run, aim)
        return run, me, e, aim, booms
    run, me, e, aim, booms = orbital({})
    res["orbital: lands after 0.75 s, cooldown 8 s"] = abs(min(t[0] for t in run.timers) - 0.75) < 1e-6 and \
        abs(me.special_cd - 8.0) < 1e-6
    _ab_step(run, 1.0, (e, e.pos))
    res["orbital: one blast of 150 for 140 x special_mult"] = len(booms) == 1 and booms[0][1] == 150 and \
        abs(booms[0][2] - 140 * me.special_mult()) < 1e-6
    res["orbital: no fire without the card"] = not run.hazards
    far = 150 + e.radius + 30  # outside the normal blast, inside a 1.5x one
    run, me, e, aim, booms = orbital({}, far)
    _ab_step(run, 1.0, (e, e.pos))
    res["orbital: an enemy outside 150 is not hit"] = e.hp == e.max_hp
    run, me, e, aim, booms = orbital(top("orb_big"), far)
    _ab_step(run, 1.0, (e, e.pos))
    res["orbital: Bigger Blast radius x1.5"] = booms[0][1] == 225 and e.hp < e.max_hp
    run, me, e, aim, booms = orbital(top("orb_fast"))
    res["orbital: Fast Uplink lands 0.35 s, cooldown x0.78"] = abs(min(t[0] for t in run.timers) - 0.35) < 1e-6 and \
        abs(me.special_cd - 6.24) < 1e-6
    run, me, e, aim, booms = orbital(top("orb_barrage"))
    _ab_step(run, 2.5, (e, e.pos))
    full = 140 * me.special_mult()
    res["orbital: Barrage = 3 extra strikes at 60%, bounded"] = len(booms) == 4 and \
        sorted(round(b[2] / full, 3) for b in booms) == [0.6, 0.6, 0.6, 1.0]
    run, me, e, aim, booms = orbital(top("orb_fire"))
    _ab_step(run, 0.7, (e, e.pos))
    res["orbital: no fire before it lands"] = not run.hazards
    _ab_step(run, 0.2, (e, e.pos))
    hz = run.hazards[0] if run.hazards else None
    res["orbital: Scorched Earth fire, 35/s x special_mult for 3 s"] = hz is not None and hz.side == "player" and \
        abs(hz.dps - 35 * me.special_mult()) < 1e-6 and 2.5 < hz.life <= 3.0 and hz.pos.distance_to(aim) < 1
    hp = e.hp
    _ab_step(run, 1.0, (e, e.pos))
    res["orbital: the fire burns the enemy standing in it"] = e.hp < hp

    # --- Bubble Shield
    def eat(me, run, n):
        for _ in range(n):
            run.bullets.append(Bullet(me.pos + V(10, -20), V(0, 0), 5, "enemy", (255, 0, 0), 5, 100))
        _ab_step(run, 1 / 30, (run.enemies[0], run.enemies[0].pos))
    run, me, e = _ab_fight(app, "bubble", {})
    me.use_special(run, me.pos)
    res["bubble: lasts 3 s, cooldown 11 s"] = abs(me.bubble_t - 3.0) < 1e-6 and abs(me.special_cd - 11.0) < 1e-6
    run, me, e = _ab_fight(app, "bubble", top("bub_thick", "bub_soap"))
    me.use_special(run, me.pos)
    res["bubble: Thicker Bubble lasts 6 s, Quick Soap x0.70"] = abs(me.bubble_t - 6.0) < 1e-6 and \
        abs(me.special_cd - 7.7) < 1e-6
    run, me, e = _ab_fight(app, "bubble", top("bub_pop"))
    me.use_special(run, me.pos)
    eat(me, run, 7)
    res["bubble: it counts the bullets it eats"] = me.bubble_eaten == 7 and \
        not [b for b in run.bullets if b.owner == "enemy" and b.alive]
    shots = _ab_count(me, "bullet")
    me.bubble_t = 0.01
    _ab_step(run, 0.1, (e, e.pos))
    pops = [b for b in run.bullets if b.owner == "player"]
    res["bubble: Pop! fires one bullet per eaten bullet at 120% of 20 x special_mult"] = len(shots) == 7 and \
        len(pops) == 7 and all(abs(b.dmg - 20 * me.special_mult() * 1.2) < 1e-6 and b.proc == 0.0 for b in pops)
    _ab_step(run, 2.0, (e, e.pos))
    res["bubble: Pop! is bounded (nothing more after 2 s)"] = len(shots) == 7 and me.bubble_eaten == 0
    run, me, e = _ab_fight(app, "bubble", {})
    me.use_special(run, me.pos)
    eat(me, run, 5)
    shots = _ab_count(me, "bullet")
    me.bubble_t = 0.01
    _ab_step(run, 0.1, (e, e.pos))
    res["bubble: no Pop! without the card"] = not shots

    def coins(abil):
        run, me, e = _ab_fight(app, "bubble", abil)
        me.use_special(run, me.pos)
        made = _ab_count(run, "make_pickup")  # (the player picks coins up as they fall)
        random.seed(7)
        for _ in range(30):  # casts of 10 bullets: the cap of 5 a cast does not bite
            me.bubble_coins = 0
            eat(me, run, 10)
        return sum(1 for a, k in made if a[1] == "coin")
    c0, c3 = coins({}), coins(top("bub_foam"))
    res["bubble: Lucky Foam drops a coin for ~15% of the eaten bullets (seeded)"] = c0 == 0 and 25 <= c3 <= 65

    run, me, e = _ab_fight(app, "bubble", top("bub_foam"))
    me.use_special(run, me.pos)
    run.room.pickups = []
    random.seed(3)
    eat(me, run, 300)
    res["bubble: Lucky Foam drops at most 5 coins a cast"] = sum(1 for pk in run.room.pickups if pk.kind == "coin") == 5
    run, me, e = _ab_fight(app, "bubble", {})
    me.use_special(run, me.pos)
    eat(me, run, 3)
    res["bubble: no Lucky Foam card, no coin roll"] = not [pk for pk in run.room.pickups if pk.kind == "coin"]

    # --- a downed player's delayed effects and endings do not fire
    run, me, e = _ab_fight(app, "orbital", top("orb_barrage"))
    booms = _ab_count(run, "explode")
    me.use_special(run, me.pos + V(300, 0))
    me.downed = True
    _ab_step(run, 2.0, (e, e.pos))
    res["downed: no Barrage strikes land"] = not booms
    run, me, e = _ab_fight(app, "fan", top("fan_echo"))
    shots = _ab_count(me, "bullet")
    me.use_special(run, me.pos)
    me.downed = True
    _ab_step(run, 0.5, (e, e.pos))
    res["downed: no Echo Ring"] = len(shots) == 18
    run, me, e = _ab_fight(app, "slam", top("slam_after"), 100)
    calls = _ab_count(me, "slam_hit")
    me.use_special(run, me.pos)
    me.downed = True
    _ab_step(run, 0.7, (e, e.pos))
    res["downed: no Aftershock"] = len(calls) == 1
    run, me, e = _ab_fight(app, "overclock", top("oc_discharge"), 100)
    me.use_special(run, me.pos)
    hp = e.hp
    me.downed = True
    me.tick_timers(9.0, run)
    res["downed: no Discharge"] = e.hp == hp
    run, me, e = _ab_fight(app, "bubble", top("bub_pop"))
    me.use_special(run, me.pos)
    eat(me, run, 4)
    shots = _ab_count(me, "bullet")
    me.downed = True
    me.tick_timers(9.0, run)
    res["downed: no Pop!"] = not shots

    # --- the HUD reads the real cooldown
    run, me, e = _ab_fight(app, "fan", top("fan_quick"))
    me.use_special(run, me.pos)
    res["HUD: the special tile is empty right after a cast with Quickdraw"] =         abs(1 - me.special_cd / me.special_cd_for(me.special)) < 1e-9
    import pygame
    from game import ui
    tiles = []
    real_tile = ui._ability_tile
    ui._ability_tile = lambda surf, rect, frac, *a, **k: tiles.append(frac)
    try:
        ui._abilities(pygame.Surface((1280, 720)), run, me, 600)
    finally:
        ui._ability_tile = real_tile
    res["HUD: the drawn tile fraction is 0 after the cast"] = bool(tiles) and abs(tiles[0]) < 1e-9
    from game.netsync import PlayerView
    res["HUD: a co-op view has special_cd_for too"] = hasattr(PlayerView, "special_cd_for")

    # --- the cooldown cut is capped at 35% in total
    me.abil = top("fan_quick", "oc_coolant", "bub_soap", "orb_fast", "sun_siesta", "gren_pin")
    res["cooldown cut capped: never below 65% of the base"] = all(
        me.special_cd_for(sp) >= 0.65 * C.SPECIALS[sp]["cd"] - 1e-9 for sp in C.SPECIALS) and \
        abs(me.special_cd_for("fan") - 0.65 * 6.0) < 1e-9
    me.abil = {}
    res["no cards: special_cd_for is the base cooldown"] = all(
        me.special_cd_for(sp) == C.SPECIALS[sp]["cd"] for sp in C.SPECIALS)
    for k, v in res.items():
        print(f"  {k:70s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def _ab_pair(app, special="medstation"):
    """A two-player run (A holds `special`, B is Mika) with one plain enemy standing still, in a sealed room."""
    from game.enemies import Enemy
    random.seed(3)
    Session.solo(app)
    roster = [dict(pid=0, name="A", char="david", upgrades={}), dict(pid=1, name="B", char="mika", upgrades={})]
    run = Run(app, roster, 1, {"start_floor": 1}, 0)
    a, b = run.players
    a.god = b.god = True
    a.special, a.special_cd, a.abil = special, 0.0, {}
    run.room.interactables, run.room.obstacles, run.room.pits = [], [], []
    run.room.cleared, run.room.waves_left, run.room.trickle = False, 0, 0
    run.enemies, run.bullets, run.timers = [], [], []
    a.pos, b.pos = V(600, 500), V(1000, 500)
    e = Enemy(run, "default", V(800, 700), None)
    e.spawn_t, e.active, e.resist = 0, True, 0
    e.hp = e.max_hp = 10 ** 6
    run.enemies.append(e)
    return run, a, b, e


def abilities_b(app):
    """Ability cards of Med Station, Piercing Beam, Sunbathe, Grenade and Blink Strike (and the Marked debuff): each
    card's effect at Lv 3 against none, queued effects that must not outlive their owner, and nothing chaining."""
    from game.entities import MedStation, Beam
    from game.settings import ROOM
    res = {}

    def top(*ids):
        return {a: 3 for a in ids}

    # --- Med Station
    def med(abil):
        run, me, e = _ab_fight(app, "medstation", abil)
        me.max_hp = 200
        me.use_special(run, me.pos + V(100, 0))
        return run, me, [a for a in run.allies if isinstance(a, MedStation)][0]
    run, me, st = med({})
    res["med: 170 px, 8 s, 1% a pulse, cooldown 14 s"] = (st.radius, st.life, st.heal_frac) == (170, 8.0, 0.01) and \
        abs(me.special_cd - 14.0) < 1e-6
    run, me, st = med(top("med_big", "med_strong", "med_long"))
    res["med: Bigger Station radius x1.6, Long Shift lasts 17 s"] = abs(st.radius - 272) < 1e-6 and \
        abs(st.life - 17.0) < 1e-6
    pulse = []
    for abil in ({}, top("med_strong")):
        run, me, st = med(abil)
        me.pos = V(st.pos)
        me.hp = 100
        st.update(0.01, run)
        pulse.append(me.hp - 100)
    res["med: Stronger Meds heal x2.5 a pulse"] = abs(pulse[0] - 2.0) < 1e-6 and abs(pulse[1] - 5.0) < 1e-6
    run, me, st = med(top("med_big"))
    me.pos = V(st.pos) + V(250, 0)  # outside 170, inside 272
    me.hp = 100
    st.update(0.01, run)
    res["med: a bigger ring reaches a player 250 px out"] = me.hp > 100

    def defib(abil, gap, secs=1.0):
        run, a, b, e = _ab_pair(app)
        a.abil = dict(abil)
        a.use_special(run, a.pos + V(100, 0))
        st = [x for x in run.allies if isinstance(x, MedStation)][0]
        b.downed, b.revive_t, b.hp = True, 0.0, 1
        b.pos = V(st.pos) + V(gap, 0)
        a.pos = V(st.pos) + V(0, 120)  # in the ring but more than 80 px from B: no ordinary revive
        for _ in range(int(secs * 60)):
            run.update(1 / 60, {})
        return run, a, b
    run, a, b = defib({}, 100)
    res["med: no revive without Defibrillator"] = b.downed and b.revive_t == 0
    run, a, b = defib(top("med_defib"), 100)
    res["med: Defibrillator revives at 75% speed (1 s = 0.75 s of the bar)"] = b.downed and \
        abs(b.revive_t - 0.75) < 0.03
    run, a, b = defib({"med_defib": 1}, 100)
    res["med: Defibrillator Lv 1 is 25% speed"] = abs(b.revive_t - 0.25) < 0.02
    run, a, b = defib(top("med_defib"), 100, 3.5)
    res["med: Defibrillator brings a downed teammate up on their own"] = not b.downed and b.hp > 1
    run, a, b = defib(top("med_defib"), 400)
    res["med: Defibrillator does nothing outside the ring"] = b.downed and b.revive_t == 0
    run, a, b = defib(top("med_defib"), 100, 0)
    st = [x for x in run.allies if isinstance(x, MedStation)][0]
    a.special_cd = 0.0
    a.use_special(run, st.pos)
    run.allies[-1].pos = V(st.pos)  # a second station on the same spot
    for _ in range(60):
        run.update(1 / 60, {})
    res["med: two Defibrillator stations together revive at normal speed at most"] = \
        len([x for x in run.allies if isinstance(x, MedStation)]) == 2 and b.downed and abs(b.revive_t - 1.0) < 0.03

    # the client draws a host's station with its own size and length
    from game import netsync as ns
    import json
    import pygame
    run, a, b, e = _ab_pair(app)
    a.abil = top("med_big", "med_long")
    a.use_special(run, a.pos + V(100, 0))
    host = [x for x in run.allies if isinstance(x, MedStation)][0]
    ok = old_ok = False
    try:
        snap = ns.common_snapshot(run, [])
        snap["me"] = ns.me_snapshot(b)
        snap = json.loads(json.dumps(snap))
        cw = ns.ClientWorld(app, 1)
        cw.floor_sig = snap.get("fs")
        cw.apply_snap(snap)
        cs = [x for x in cw.allies if isinstance(x, MedStation)][0]
        cs.draw(pygame.Surface((1600, 1000)), V(), app.assets)
        ok = abs(cs.radius - host.radius) < 1 and abs(cs.max_life - host.max_life) < 1e-6
        snap["al"] = [row[:5] for row in snap["al"]]  # a row from an older host
        cw.apply_snap(snap)
        cs = [x for x in cw.allies if isinstance(x, MedStation)][0]
        cs.draw(pygame.Surface((1600, 1000)), V(), app.assets)
        old_ok = cs.radius == 170 and cs.max_life == 8.0
    except Exception:
        traceback.print_exc()
    res["med: a client draws a Bigger / Long Shift station with the host's radius and length"] = ok
    res["med: a client draws a station from an old snapshot row (defaults)"] = old_ok

    # --- Piercing Beam
    def beam(abil):
        run, me, e = _ab_fight(app, "beam", abil, 250)
        me.aim = 0.0
        me.use_special(run, me.pos + V(300, 0))
        return run, me, e
    run, me, e = beam({})
    m = me.special_mult()
    res["beam: 30 px wide, 110 x special_mult, one beam, cooldown 7 s"] = len(run.beams) == 1 and \
        run.beams[0].width == 30 and abs(run.beams[0].dmg - 110 * m) < 1e-6 and abs(me.special_cd - 7.0) < 1e-6
    run, me, e = beam(top("beam_wide", "beam_over"))
    res["beam: Wide Beam x2.2, Overcharge x1.75"] = abs(run.beams[0].width - 66) < 1e-6 and \
        abs(run.beams[0].dmg - 110 * m * 1.75) < 1e-6
    run, me, e = beam(top("beam_split"))
    sides = run.beams[1:]
    res["beam: Split Beam, two side beams at +-15 deg and 80%"] = len(run.beams) == 3 and sorted(
        round(math.degrees(bm.angle - me.aim)) for bm in sides) == [-15, 15] and all(
        abs(bm.dmg - 110 * m * 0.8) < 1e-6 and bm.width == 30 for bm in sides)
    _ab_step(run, 1.0, (e, e.pos))
    res["beam: the side beams are bounded (gone after the shot)"] = not run.beams

    def marked_fight(rank=3):
        from game.enemies import Boss
        run, a, b, e = _ab_pair(app, "beam")
        bo = Boss(run, "mario", V(0, 0))
        bo.spawn_t, bo.active, bo.resist = 0, True, 0
        run.enemies.append(bo)
        for x in (e, bo):
            x.hp = x.max_hp = 10 ** 7
        a.abil = {"beam_mark": rank}
        a.aim = 0.0
        b.pos = V(a.pos) + V(0, 400)
        a.use_special(run, a.pos + V(300, 0))
        run.beams[0].dmg = 0.0001  # the beam only tags; the damage is measured with other hits
        return run, a, b, e, bo

    def step(run, a, e, bo, secs):
        for _ in range(int(round(secs * 60))):
            e.pos, bo.pos, e.knock, bo.knock = V(a.pos) + V(300, 0), V(a.pos) + V(500, 0), V(), V()
            run.update(1 / 60, {})

    def hit(run, who, x):
        hp = x.hp
        run.damage_enemy(x, 100, src=who, proc=0.0)
        return hp - x.hp
    run, a, b, e, bo = marked_fight()
    step(run, a, e, bo, 0.2)
    res["beam: Marked tags every enemy it hits, a boss too (+20%, 4 s)"] = all(
        3.5 < x.marked_t <= 4.0 and abs(x.marked_mult - 1.2) < 1e-6 for x in (e, bo))
    d_marked = (hit(run, b, e), hit(run, b, bo))
    step(run, a, e, bo, 3.5)
    still = e.marked_t > 0 and bo.marked_t > 0
    step(run, a, e, bo, 0.7)
    d_after = (hit(run, b, e), hit(run, b, bo))
    res["beam: another player's hit takes x1.20 while marked, x1.00 after 4.1 s, bosses too"] = still and \
        e.marked_t == 0 and bo.marked_t == 0 and abs(d_marked[0] / d_after[0] - 1.2) < 1e-3 and \
        abs(d_marked[1] / d_after[1] - 1.2) < 1e-3
    run, a, b, e, bo = marked_fight()
    step(run, a, e, bo, 0.2)
    boom = []
    for marked in (True, False):
        e.marked_t = 2.0 if marked else 0.0
        hp = e.hp
        run.explode(e.pos, 50, 100, "player", (255, 0, 0), src=b)
        boom.append(hp - e.hp)
    burn = []
    for marked in (True, False):
        e.marked_t, e.burn_t, e.burn_dps, e.burn_tick = 2.0 if marked else 0.0, 1.0, 30.0, 0.0
        hp = e.hp
        e.update(0.01, run)
        burn.append(hp - e.hp)
    res["marked: explosions and burn ticks read it too"] = abs(boom[0] / boom[1] - 1.2) < 1e-3 and \
        abs(burn[0] / burn[1] - 1.2) < 1e-3
    run, a, b, e, bo = marked_fight(1)
    e.marked_t, e.marked_mult = 1.0, 1.2
    run.beams.append(Beam(a.pos, 0.0, 1500, 30, 0.0001, 0.25, "player", telegraph=0.0, src=a))
    step(run, a, e, bo, 0.1)
    res["marked: a second hit refreshes it, a weaker one never lowers it, nothing stacks"] = \
        3.5 < e.marked_t <= 4.0 and abs(e.marked_mult - 1.2) < 1e-6
    run, me, e = _ab_fight(app, "beam", {}, 250)
    me.aim = 0.0
    me.use_special(run, me.pos + V(300, 0))
    _ab_step(run, 0.3, (e, e.pos))
    res["marked: no card, no mark"] = e.marked_t == 0 and e.marked_mult == 1

    # the tagging hit is not boosted; a later source is (real beam damage)
    run, a, b, e, bo = marked_fight()
    run.beams[0].dmg = 110 * a.special_mult()
    hp = e.hp
    step(run, a, e, bo, 0.2)
    first = hp - e.hp
    res["marked: the beam's own tagging hit is not boosted"] = abs(first - run.beams[0].dmg) < 1e-6 and e.marked_t > 0
    res["marked: a second source afterwards deals x1.2"] = abs(hit(run, b, e) / 100 - 1.2) < 1e-6

    # --- Sunbathe
    def sun(abil, dist=300):
        run, a, b, e = _ab_pair(app, "sunbathe")
        a.abil = dict(abil)
        a.max_hp = b.max_hp = 100
        a.hp, b.hp = 1, 1
        b.pos = V(a.pos) + V(150, 0)
        e.pos = V(a.pos) + V(dist, 0)
        a.use_special(run, a.pos)
        return run, a, b, e
    run, a, b, e = sun({}, 200)
    res["sun: heals 15%, teammates 8%, cooldown 16 s, burn 15 x special_mult"] = abs(a.hp - 16) < 1e-6 and \
        abs(b.hp - 9) < 1e-6 and abs(a.special_cd - 16.0) < 1e-6 and e.burn_t > 0 and \
        abs(e.burn_dps - 15 * a.special_mult()) < 1e-6
    res["sun: no shield without the card"] = a.shield_hp == 0
    run, a, b, e = sun(top("sun_tan", "sun_heat", "sun_siesta", "sun_spf"))
    res["sun: Deep Tan heals 30% (teammate 17%)"] = abs(a.hp - 31) < 1e-6 and abs(b.hp - 18) < 1e-6
    res["sun: Siesta cooldown x0.70, SPF 50 +35 shield"] = abs(a.special_cd - 11.2) < 1e-6 and \
        abs(a.shield_hp - 35) < 1e-6
    res["sun: Heatwave burn dps x2.2, fire pools x2.2"] = abs(e.burn_dps - 15 * a.special_mult() * 2.2) < 1e-6 and \
        len(run.hazards) == 8 and all(abs(h.dps - 25 * a.special_mult() * 2.2) < 1e-6 for h in run.hazards)
    run, a, b, e = sun(top("sun_spf"))
    for _ in range(3):
        a.special_cd = 0.0
        a.use_special(run, a.pos)
    res["sun: SPF 50 never stacks past shield cap + 35 over three casts"] = abs(a.shield_hp - 35) < 1e-6
    a.stats["shield"] = 20
    a.shield_hp = 20
    for _ in range(3):
        a.special_cd = 0.0
        a.use_special(run, a.pos)
    res["sun: ...with a shield stat it tops out at cap + 35"] = abs(a.shield_hp - 55) < 1e-6
    run, a, b, e = sun({}, 330)
    run3, a3, b3, e3 = sun(top("sun_heat"), 330)
    res["sun: Heatwave burn radius x1.75 (a foe 330 px out burns only with it)"] = e.burn_t == 0 and e3.burn_t > 0
    run3, a3, b3, e3 = sun(top("sun_heat"), 220 * 1.75 + 20)
    res["sun: ...and not beyond 385 px"] = e3.burn_t == 0

    # --- Grenade
    def gren(abil, dist=250):
        run, me, e = _ab_fight(app, "grenade", abil, dist)
        me.aim = 0.0
        booms, real = [], run.explode
        run.explode = lambda *a, **k: (booms.append((V(a[0]), a[1], a[2])), real(*a, **k))[1]
        me.use_special(run, me.pos + V(dist, 0))
        return run, me, e, booms
    run, me, e, booms = gren({})
    gb = [b for b in run.bullets if b.owner == "player"][0]
    m = me.special_mult()
    res["grenade: 130 blast, 90 x special_mult, cooldown 5 s"] = gb.explode == 130 and \
        abs(gb.dmg - 90 * m) < 1e-6 and abs(me.special_cd - 5.0) < 1e-6
    _ab_step(run, 1.5, (e, e.pos))
    res["grenade: no bomblets and no field without the cards"] = len(booms) == 1 and not run.hazards
    run, me, e, booms = gren(top("gren_boom", "gren_pin"))
    gb = [b for b in run.bullets if b.owner == "player"][0]
    res["grenade: Big Boom radius x1.5, damage x1.45, Quick Pin x0.70"] = gb.explode == 195 and \
        abs(gb.dmg - 90 * m * 1.45) < 1e-6 and abs(me.special_cd - 3.5) < 1e-6
    run, me, e, booms = gren(top("gren_cluster"))
    _ab_step(run, 2.5, (e, e.pos))
    main = booms[0][2]
    res["grenade: Cluster = 4 bomblets of 60 px at 35%, nothing chains"] = len(booms) == 5 and booms[0][1] == 130 \
        and all(b[1] == 60 and abs(b[2] - main * 0.35) < 1e-6 for b in booms[1:])
    run, me, e, booms = gren(top("gren_cluster"))
    _ab_step(run, 0.5, (e, e.pos))
    me.downed = True
    _ab_step(run, 2.0, (e, e.pos))
    res["grenade: a downed owner's bomblets do not pop"] = len(booms) == 1
    run, me, e, booms = gren(top("gren_sticky"))
    _ab_step(run, 0.6, (e, e.pos))
    fz = [h for h in run.hazards if h.kind == "frost"]
    res["grenade: Sticky leaves a chill field for 2.5 s"] = len(fz) == 1 and fz[0].side == "player" and \
        fz[0].dps == 0 and 1.8 < fz[0].life <= 2.5 and e.chill_t > 0
    hp = e.hp
    _ab_step(run, 3.0, (e, e.pos))
    res["grenade: the field ends on time and deals no damage"] = not run.hazards and e.hp == hp

    # --- Blink Strike
    def blink(abil, off=0, wait=0.0):
        run, me, e = _ab_fight(app, "blink", abil, 100)
        me.pos = V(ROOM.left + 150, ROOM.centery)
        me.aim = 0.0
        e.pos = me.pos + V(100, off)
        start = V(me.pos)
        cuts = _ab_count(run, "damage_enemy")
        me.use_special(run, me.pos + V(1000, 0))
        _ab_step(run, wait, (e, e.pos))
        return run, me, e, start, cuts
    run, me, e, start, cuts = blink({})
    base = cuts[0][0][1]
    res["blink: 380 px, 90 x special_mult x blade, cooldown 6 s"] = abs(me.pos.distance_to(start) - 380) < 9 and \
        abs(base - 90 * me.special_mult() * me.melee_mult()) < 1e-6 and abs(me.special_cd - 6.0) < 1e-6
    run, me, e, start, cuts = blink(top("blink_long"))
    res["blink: Long Blink distance x1.75 (665 px)"] = abs(me.pos.distance_to(start) - 665) < 9
    run, me, e, start, cuts = blink({}, 40 + 20 + 25)
    res["blink: a foe 25 px outside the cut is missed"] = len(cuts) == 0
    run, me, e, start, cuts = blink(top("blink_razor"), 40 + 20 + 25)
    res["blink: Razor Line is 45 px wider and cuts x1.75"] = len(cuts) == 1 and abs(cuts[0][0][1] / base - 1.75) < 1e-6
    run, me, e, start, cuts = blink(top("blink_after"), 0, 0.3)
    res["blink: no second cut before 0.4 s"] = len(cuts) == 1
    run, me, e, start, cuts = blink(top("blink_after"), 0, 0.5)
    res["blink: Afterimage cuts the path again at 80%"] = len(cuts) == 2 and abs(cuts[1][0][1] / base - 0.8) < 1e-6
    run, me, e, start, cuts = blink(top("blink_after"))
    me.downed = True
    _ab_step(run, 1.0, (e, e.pos))
    res["blink: a downed owner's Afterimage does not fire"] = len(cuts) == 1
    run, me, e, start, cuts = blink(top("blink_echo"))
    cd = me.special_cd
    me.use_special(run, e.pos - V(80, 0))
    res["blink: Echo Blink, a second blink at 100% costs no cooldown"] = len(cuts) == 2 and \
        abs(cuts[1][0][1] / base - 1.0) < 1e-6 and abs(me.special_cd - cd) < 1e-6
    here = V(me.pos)
    me.use_special(run, me.pos + V(300, 0))
    res["blink: a third blink does not"] = len(cuts) == 2 and me.pos == here
    run, me, e, start, cuts = blink(top("blink_echo"))
    me.tick_timers(1.6, run)
    here = V(me.pos)
    me.use_special(run, e.pos - V(80, 0))
    res["blink: the echo window closes after 1.5 s"] = len(cuts) == 1 and me.pos == here
    run, me, e, start, cuts = blink({})
    me.use_special(run, e.pos - V(80, 0))
    res["blink: no echo without the card"] = len(cuts) == 1
    for k, v in res.items():
        print(f"  {k:70s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def abilities_c(app):
    """Ability cards of the Heal Gun and the Cyclops Blade: rank 0 against rank 3, each effect measured; the index
    ABILITIES tab draws for every character."""
    from game.entities import Bullet
    from game.enemies import Enemy
    from game import abilities as AB
    res = {}
    HG, BL = C.WEAPONS["healgun"], C.WEAPONS["blade"]

    def top(*ids):
        return {a: 3 for a in ids}

    # --- Heal Gun
    def shot_at(run, a, target):
        """A Heal Gun shot of `a` lying on `target` (a player or an enemy): resolved once."""
        b = a.make_heal_shot(V(target.pos) - V(0, 14), 0.0, HG)
        run.bullets.append(b)
        run.resolve_heal_shot(b)
        return b

    run, a, b, e = _ab_pair(app)
    amts = []
    for abil in ({}, top("heal_triage")):
        a.abil = dict(abil)
        amts.append(a.make_heal_shot(a.pos, 0.0, HG).dmg)
    res["heal: Triage Lv 3 heals x1.9 per shot"] = abs(amts[0] - 0.015) < 1e-9 and abs(amts[1] / amts[0] - 1.9) < 1e-9
    cools = []
    for abil in ({}, top("heal_rapid")):
        a.abil = dict(abil)
        w = a.weapons[0]
        w.cool, w.reload_t, w.mag_left, a.cur = 0.0, 0.0, 12, 0
        w.try_fire(a, run, 0.0)
        cools.append(w.cool)
    res["heal: Rapid Doses Lv 3 fires 1.45x as often"] = abs(cools[0] / cools[1] - 1.45) < 1e-6
    # Overdose: a full-HP teammate takes the shot and gets a barrier, never more than the card's value
    run, a, b, e = _ab_pair(app)
    b.hp, b.shield_hp = b.max_hp, 0
    b.stats["shield"] = 0
    a.abil = {}
    pb = shot_at(run, a, b)
    res["heal: without Overdose a full-HP teammate is passed through"] = pb.alive and b.shield_hp == 0
    a.abil = top("heal_overdose")
    pb = shot_at(run, a, b)
    res["heal: Overdose gives a full-HP teammate 10 barrier and the shot is spent"] = \
        not pb.alive and abs(b.shield_hp - 10) < 1e-9 and b.hp == b.max_hp
    pb = shot_at(run, a, b)
    res["heal: the Overdose barrier never stacks past 10; a full barrier lets the shot through"] = \
        pb.alive and abs(b.shield_hp - 10) < 1e-9 and not pb.heal_target(b, run)
    b.hp = b.max_hp - 50
    pb = shot_at(run, a, b)
    res["heal: a hurt teammate is healed as always (no barrier on top)"] = \
        not pb.alive and abs(b.hp - (b.max_hp - 50 + 0.015 * b.max_hp)) < 1e-6 and abs(b.shield_hp - 10) < 1e-9
    # Field Medic: David heals half of what he gives
    run, a, b, e = _ab_pair(app)
    b.max_hp, b.hp = 1000, 500
    a.max_hp, a.hp = 200, 100
    a.abil = top("heal_medic")
    shot_at(run, a, b)
    res["heal: Field Medic heals David for 50% of the 15 he gives"] = abs(b.hp - 515) < 1e-6 and abs(a.hp - 107.5) < 1e-6
    a.abil = {}
    a.hp = 100
    shot_at(run, a, b)
    res["heal: no Field Medic, no self heal"] = a.hp == 100
    b.hp = b.max_hp
    a.abil = top("heal_medic")
    shot_at(run, a, b)
    res["heal: Field Medic needs a heal to land (a full-HP teammate gives nothing)"] = a.hp == 100
    # Antidote Rounds: a shot hitting an enemy deals 20 x damage_mult through damage_enemy (Marked applies), chills
    run, a, b, e = _ab_pair(app)
    calls = _ab_count(run, "damage_enemy")
    a.abil = {}
    pb = shot_at(run, a, e)
    res["heal: without Antidote a shot passes through an enemy"] = pb.alive and e.hp == e.max_hp and not calls
    a.abil = top("heal_antidote")
    a.stats["dmg"] = 1.5
    pb = shot_at(run, a, e)
    res["heal: Antidote Lv 3 deals 20 x damage_mult and chills, spending the shot"] = \
        not pb.alive and abs((e.max_hp - e.hp) - 30) < 1e-6 and e.chill_t > 0 and len(calls) == 1
    e.hp, e.marked_t, e.marked_mult = e.max_hp, 3.0, 1.2
    shot_at(run, a, e)
    res["heal: Antidote damage goes through damage_enemy, so Marked adds to it"] = abs((e.max_hp - e.hp) - 36) < 1e-6
    run, a, b, e = _ab_pair(app)
    a.abil = top("heal_antidote")
    b.hp = 1
    pb = shot_at(run, a, b)
    res["heal: Antidote leaves teammates healed as before"] = not pb.alive and b.hp > 1
    # in flight: a shot fired at an enemy hits it (the run loop, not just the resolver)
    run, a, b, e = _ab_pair(app)
    a.abil = top("heal_antidote")
    e.pos = V(900, 500)
    a.pos, b.pos = V(500, 500), V(500, 900)
    w = a.weapons[0]
    w.cool, w.reload_t, w.mag_left, a.cur = 0.0, 0.0, 12, 0
    w.try_fire(a, run, 0.0)
    for _ in range(40):
        run.update(1 / 60, {})
    res["heal: a fired Antidote shot reaches and hurts an enemy"] = e.hp < e.max_hp and e.chill_t > 0

    # --- Cyclops Blade
    def setup(abil):
        random.seed(5)
        run = Run(app, [dict(pid=0, name="M", char="maikel", upgrades={})], 1, {"start_floor": 1}, 0)
        run.enemies.clear()
        run.bullets.clear()
        me = run.players[0]
        me.god, me.abil = True, dict(abil)
        me.stats["crit"] = 0.0
        me.pos, me.aim = V(600, 500), 0.0
        return run, me

    def foe(run, dx, dy=0):
        e = Enemy(run, "default", V(600 + dx, 500 + dy), None)
        e.spawn_t, e.active, e.resist = 0, True, 0
        e.hp = e.max_hp = 10 ** 6
        run.enemies.append(e)
        return e

    def step(run, n):
        for _ in range(n):
            for bl in run.bullets:
                if bl.alive:
                    bl.update(1 / 60, run)
            run.resolve_bullets()
            run.bullets = [bl for bl in run.bullets if bl.alive]

    def swing_base(me):
        return BL["dmg"] * me.damage_mult() * me.melee_mult() * (1 + 0.1 * me.stats["pierce"])

    geo = []
    for abil in ({}, top("blade_edge", "blade_wide")):
        run, me = setup(abil)
        me.swing(run, 0.0, BL)
        geo.append(run.swings[-1])
    res["blade: Long Edge Lv 3 reach x1.36"] = abs(geo[1][4] / geo[0][4] - 1.36) < 1e-6
    res["blade: Wide Swing Lv 3 arc +45 degrees"] = abs((geo[1][3] - geo[0][3]) - 45) < 1e-6
    hit = []
    for abil in ({}, top("blade_edge")):
        run, me = setup(abil)
        far = foe(run, 150)
        me.swing(run, 0.0, BL)
        hit.append(far.hp < far.max_hp)
    res["blade: an enemy 150 px out is only reached with Long Edge"] = hit == [False, True]
    hit = []
    for abil in ({}, top("blade_wide")):
        run, me = setup(abil)
        side = foe(run, 20, 80)
        me.swing(run, 0.0, BL)
        hit.append(side.hp < side.max_hp)
    res["blade: an enemy off to the side is only reached with Wide Swing"] = hit == [False, True]
    cools = []
    for abil in ({}, top("blade_flurry")):
        run, me = setup(abil)
        me.weapons[0].cool = 0.0
        me.weapons[0].try_fire(me, run, 0.0)
        cools.append(me.weapons[0].cool)
    res["blade: Flurry Lv 3 swings 1.3x as often"] = abs(cools[0] / cools[1] - 1.3) < 1e-6
    # Riposte: a batted bullet
    bat = []
    for abil in ({}, top("blade_riposte")):
        run, me = setup(abil)
        eb = Bullet(me.pos + V(60, 0), V(-300, 0), 5, "enemy", (255, 0, 0), 6, 900)
        run.bullets.append(eb)
        me.swing(run, 0.0, BL)
        bat.append((eb.owner, eb.dmg / swing_base(me), eb.vel.length()))
    res["blade: a batted bullet deals 0.6 x the swing and flies 1.2 x faster"] = \
        bat[0][0] == "player" and abs(bat[0][1] - 0.6) < 1e-6 and abs(bat[0][2] - 360) < 1e-6
    res["blade: Riposte Lv 3 batted bullets x2.2 damage and x1.2 speed"] = \
        abs(bat[1][1] / bat[0][1] - 2.2) < 1e-6 and abs(bat[1][2] / bat[0][2] - 1.2) < 1e-6
    # Crescent Wave: every 3rd swing, once, piercing, 300 px, 100% of the swing, no chaining
    run, me = setup({})
    for _ in range(6):
        me.swing(run, 0.0, BL)
    res["blade: no Crescent Wave without the card"] = not run.bullets
    run, me = setup(top("blade_wave"))
    counts = []
    for _ in range(7):
        me.swing(run, 0.0, BL)
        counts.append(len(run.bullets))
    res["blade: a wave on swings 3 and 6 only"] = counts == [0, 0, 1, 1, 1, 2, 2]
    run, me = setup(top("blade_wave"))
    near, mid, edge, beyond = foe(run, 250), foe(run, 250, 5), foe(run, 280), foe(run, 480)
    for _ in range(3):
        me.swing(run, 0.0, BL)
    wv = run.bullets[0]
    base = swing_base(me)
    step(run, 60)
    res["blade: the wave pierces and deals 70% of the swing (Lv 3)"] = all(
        abs((x.max_hp - x.hp) - base * 0.7) < 1e-6 for x in (near, mid, edge))
    res["blade: the wave stops at 300 px"] = beyond.hp == beyond.max_hp and not wv.alive and wv.max_range == 300
    res["blade: the wave never chains and rolls no on-hit procs"] = wv.chain == 0 and wv.proc == 0 and wv.explode == 0
    run, me = setup(top("blade_wave"))
    for _ in range(3):
        me.swing(run, 0.0, BL)
    n = len(run.bullets)
    step(run, 60)
    res["blade: a wave spawns no further waves"] = n == 1 and not run.bullets
    run, me = setup({"blade_wave": 1})
    x = foe(run, 250)
    for _ in range(3):
        me.swing(run, 0.0, BL)
    step(run, 60)
    res["blade: Crescent Wave Lv 1 is 35% of the swing"] = abs((x.max_hp - x.hp) - swing_base(me) * 0.35) < 1e-6

    # --- the index ABILITIES tab draws for every character, and lists every card
    from game.lobby import IndexScene
    import pygame
    sc = IndexScene(app, app.scene)
    sc.set_tab("abilities")
    surf = pygame.Surface((1280, 720))
    ok, seen = True, set()
    try:
        for ch in C.CHARACTERS:
            sc.set_sub(ch["id"])
            sc.draw(surf)
            held = set(ch.get("weapons") or [ch.get("weapon")])
            seen |= {aid for aid, c in AB.ABILITIES.items() if c["owner"] == ch["special"] or c["owner"] in held}
    except Exception:
        traceback.print_exc()
        ok = False
    res["index: the ABILITIES tab draws for every character"] = ok
    res["index: all 50 cards belong to a character the tab lists"] = len(seen) == 50 == len(AB.ABILITIES)
    for k, v in res.items():
        print(f"  {k:70s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def main():
    app = A.fresh_app("content")
    good = True
    sections = (("actives", actives), ("synergies", synergies), ("daily", daily),
                     ("new content", new_content), ("levels", no_ability_cards(levels)), ("blessing levels", no_ability_cards(blessing_levels)), ("abilities", abilities), ("ability cards a", abilities_a), ("ability cards b", abilities_b), ("ability cards c", abilities_c),
                     ("item sources", sources), ("picker safety", picker_safe), ("medic", medic), ("melee", melee), ("shots", shots), ("rocket", rocket), ("quest defs", quest_defs), ("quest progress", quest_progress),
                     ("quest board", quest_board), ("doors", doors), ("discord", discord))
    unknown = [n for n in ONLY if n not in dict(sections)]
    if unknown:
        print("UNKNOWN SECTION:", unknown, "- known:", [n for n, _ in sections])
        return False
    for name, fn in sections:
        if ONLY and name not in ONLY:
            continue
        print(name.upper())
        try:
            r = fn(app)
        except Exception:
            traceback.print_exc()
            r = False
        good &= r
    print("ALL OK" if good else "FAILURES")
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
