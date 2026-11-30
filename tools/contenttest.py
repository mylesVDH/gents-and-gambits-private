"""New content: every active item, the item synergies and daily runs (same floors for everyone).

    python tools/contenttest.py
"""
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
sys.argv = ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
from game import content as C  # noqa: E402
from game.session import Session  # noqa: E402
from game.run import Run  # noqa: E402
from game.scenes import GameScene  # noqa: E402
from game.util import V  # noqa: E402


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
    res["md_lucky"] = me.gold - g0 == 10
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
    offers = [o[0] for o in bc.get("offers", [])]
    res["picker opens when clear"] = bc.get("kind") == "level"
    res["3 different non-boss items"] = len(set(offers)) == 3 and all(
        C.ITEMS[i]["rarity"] != "boss" for i in offers)
    n0 = sum(me.items.values())
    pick(run, me, 1)
    res["pick gives that item"] = sum(me.items.values()) == n0 + 1 and me.items.get(offers[1]) and \
        not me.boon_choice and me.level_bank == 0
    run.give_xp((C.need_xp(2) + C.need_xp(3)) / run.xp_mult())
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
    # Unbreakable: hit shield on room enter, spent by a hit
    me3.god = False
    me3.items["qunbreak"] = 1
    me3.recalc()
    me3.hit_shield = 0
    run3.enter_room(run3.room, None)
    res["unbreakable shield"] = me3.hit_shield >= 1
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
    # Pathfinder's Map: the whole floor is known
    from game import ui as _ui
    run5, me5, _e = fresh_fight(app, ("qmap",))
    res["map reveals floor"] = _ui._known(run5) == set(run5.rooms)
    for k, v in res.items():
        print(f"  {k:22s} {'OK' if v else 'FAIL'}")
    return all(res.values())


def quest_progress(app):
    """Quests: slots, counting, failing, and the Greater handicaps (applied while active, undone after)."""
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
    res["take greater"] = Q.take("bloodmoon") and abs(run.dmg_mult() - base * 1.25) < 1e-9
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
    C.BOSSES.setdefault("celestial", dict(C.BOSSES["mario"]))
    hp0 = {bid: Boss(run, bid, me.pos).max_hp for bid in ("celestial", "mario")}
    Q.take("ironbosses")
    hp1 = {bid: Boss(run, bid, me.pos).max_hp for bid in ("celestial", "mario")}
    res["ironbosses boss hp"] = abs(hp1["celestial"] - hp0["celestial"]) < 1e-6 and         abs(hp1["mario"] - hp0["mario"] * 1.4) < 1e-6
    Q.on_board()
    res["handicap gone after"] = Q.mod("boss_hp") == 1.0
    def fresh(*ids):
        Q.active, Q.offers = [], [[i, "greater" if i in Q_GREATER else "main"] for i in ids]
        return [Q.take(i) for i in ids]

    from game.quests import GREATER as Q_GREATER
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
    res["rush speeds enemies"] = abs(e.vel.x - v0 * 1.2) < 1e-6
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


def main():
    app = A.fresh_app("content")
    good = True
    for name, fn in (("actives", actives), ("synergies", synergies), ("daily", daily),
                     ("new content", new_content), ("levels", levels),
                     ("item sources", sources), ("picker safety", picker_safe), ("quest defs", quest_defs), ("quest progress", quest_progress)):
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
