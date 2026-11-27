"""A single run: floors, rooms, combat resolution, procs, rewards and world drawing."""
import math
import random
import pygame
from .settings import ROOM, ROOM_OUTER, WALL, DOOR_W, W, H, GOLD, RARITY_COL, BOON_RARITY
from .util import V, vec_from_angle, angle_to, roll, random_room_point, draw_text, point_seg_dist
from .entities import (Bullet, Pickup, Hazard, Pedestal, Chest, Shrine, Portal, Shopkeeper, BoonOrb,
                       random_item, roll_rarity)
from .enemies import Enemy, Boss
from .player import Player, Weapon
from .dungeon import generate_floor, door_rect, OPP
from .fx import FX
from . import content as C


class Run:
    def __init__(self, app, char, difficulty):
        self.app = app
        self.assets = app.assets
        self.sound = app.sound
        self.meta = app.meta
        self.char = char
        self.difficulty = difficulty
        self.diff_mult = C.DIFFICULTIES[difficulty]["mult"]
        self.fx = FX(self.assets)
        self.time = 0.0
        self.loop = 0
        self.floor_idx = 0
        self.stats = dict(kills=0, damage=0, rooms=0, hits_taken=0, bosses=0, elites=0, gold_earned=0)
        self.player = Player(self, char, app.meta)
        self.enemies = []
        self.bullets = []
        self.hazards = []
        self.beams = []
        self.allies = []
        self.markers = []
        self.heal_lines = []
        self.zaps = []
        self.timers = []
        self.toasts = []
        self.item_toast = None
        self.banner_data = None
        self.flash = None
        self.fade = 0.0
        self.boon_choice = None
        self.over = None  # "dead" | "victory"
        self.dealer_fight = False
        self.wave_delay = 0.0
        if app.meta.upgrades.get("headstart"):
            for _ in range(app.meta.upgrades["headstart"]):
                self.give_item(random_item("common"), quiet=True)
        self.start_floor()

    # ============================================================ properties
    @property
    def floor_def(self):
        return C.FLOORS[self.floor_idx]

    @property
    def pickups(self):
        return self.room.pickups

    @property
    def coef(self):
        return (1 + (self.time / 60) * 0.11 * self.diff_mult + self.floor_idx * 0.4 * self.diff_mult
                + self.loop * 1.6)

    def hp_mult(self):
        return self.coef ** 0.92

    def dmg_mult(self):
        return 1 + (self.coef - 1) * 0.28

    def enemy_bullet_speed(self):
        return (1 - min(0.5, self.player.boon("fr_perma") / 100)) * (1 + 0.04 * self.loop)

    def diff_label(self):
        lab = C.DIFF_LABELS[0]
        for entry in C.DIFF_LABELS:
            if self.coef >= entry[0]:
                lab = entry
        return lab

    def is_final_floor(self):
        return self.floor_idx >= len(C.FLOORS) - 1

    def price(self, base):
        mult = (1 + 0.25 * self.floor_idx + 0.5 * self.loop) * (1 - min(0.6, self.player.boon("md_bribe") / 100))
        return max(1, int(base * mult))

    def target_pos(self):
        for a in self.allies:
            if getattr(a, "decoy", False) and a.alive:
                return a.pos
        return self.player.pos

    # ================================================================ floors
    def start_floor(self):
        self.rooms = generate_floor(self.floor_def["rooms"] + self.loop, self.floor_idx)
        gods = list(C.GODS)
        for r in self.rooms.values():
            if r.reward == "boon":
                r.god = random.choice(gods)
        self.room = self.rooms[(0, 0)]
        self.player.blanks = max(self.player.blanks, self.player.blanks_per_floor)
        self.player.pos = V(ROOM.centerx, ROOM.centery + 120)
        self.enter_room(self.room, None)
        sub = f"Floor {self.floor_idx + 1}" + (f"  -  Loop {self.loop}" if self.loop else "")
        self.banner(self.floor_def["name"].upper(), sub)
        if self.floor_idx == 0 and self.loop == 0:
            self.room.interactables.append(BoonOrb(V(ROOM.centerx, ROOM.centery - 60), random.choice(gods)))

    def next_floor(self):
        if self.is_final_floor():
            self.over = "victory"
            return
        self.floor_idx += 1
        self.player.essence += 5
        self.player.heal(self.player.max_hp * 0.25, self)
        self.sound.play("door")
        self.fade = 0.6
        self.start_floor()

    def continue_loop(self):
        self.over = None
        self.loop += 1
        self.floor_idx = 0
        self.fade = 0.6
        self.start_floor()

    # ================================================================= rooms
    def clear_transients(self):
        self.enemies = []
        self.bullets = []
        self.hazards = []
        self.beams = []
        self.allies = []
        self.markers = []
        self.heal_lines = []
        self.zaps = []
        self.timers = []
        self.fx.clear()

    def enter_room(self, room, came_from):
        self.clear_transients()
        self.room = room
        first = not room.visited
        room.visited = True
        if came_from is not None:
            d = OPP[came_from]  # side of the new room we enter from
            p = self.player
            if d == "N":
                p.pos = V(ROOM.centerx, ROOM.top + 50)
            elif d == "S":
                p.pos = V(ROOM.centerx, ROOM.bottom - 50)
            elif d == "W":
                p.pos = V(ROOM.left + 50, ROOM.centery)
            else:
                p.pos = V(ROOM.right - 50, ROOM.centery)
            p.vel = V()
            p.dash_t = 0
        if first:
            self.populate(room)
        if not room.cleared and not room.started:
            room.started = True
            if room.kind == "boss":
                self.start_boss()
            else:
                f = self.floor_idx
                room.waves_left = random.choice([[1, 2], [2], [2, 3], [2, 3]][min(3, f)]) + (1 if self.loop else 0)
                self.wave_delay = 0.4
                self.sound.play("door")

    def populate(self, room):
        c = V(ROOM.center)
        if room.kind == "treasure":
            for i, dx in enumerate((-110, 110)):
                rar = roll_rarity(self, 0.25)
                room.interactables.append(Pedestal(c + V(dx, 0), "item", random_item(rar), group=1))
            self.toast("Choose one!", (255, 230, 150))
        elif room.kind == "shop":
            room.interactables.append(Shopkeeper(V(ROOM.centerx, ROOM.top + 90)))
            goods = []
            rar = roll_rarity(self, 0.15)
            goods.append(("item", random_item(rar), {"common": 45, "uncommon": 90, "legendary": 190}[rar]))
            goods.append(("item", random_item("common"), 45))
            goods.append(("heal", None, 30))
            goods.append(random.choice([("key", None, 25), ("blank", None, 25)]))
            goods.append(random.choice([("weapon", random.choice(C.FOUND_WEAPONS), 60),
                                        ("active", random.choice(list(C.ACTIVES)), 70),
                                        ("ammo", None, 20)]))
            for i, (k, ident, price) in enumerate(goods):
                x = ROOM.centerx - 320 + i * 160
                room.interactables.append(Pedestal(V(x, ROOM.centery + 90), k, ident, price=price))
        elif room.kind == "shrine":
            room.interactables.append(Shrine(c))
            if random.random() < 0.5:
                room.interactables.append(Chest(c + V(220, 60), "small", cost_gold=25))

    def spawn_wave(self):
        room = self.room
        room.waves_left -= 1
        budget = (5 + self.floor_idx * 3 + self.coef * 2.6) * random.uniform(0.85, 1.15)
        pool = self.floor_def["enemies"]
        elite_chance = min(0.4, 0.03 + (self.coef - 1) * 0.06)
        n = 0
        while budget >= 1 and n < 10:
            choices = [e for e in pool if C.ENEMIES[e]["cost"] <= budget]
            if not choices:
                break
            eid = random.choice(choices)
            cost = C.ENEMIES[eid]["cost"]
            elite = None
            if random.random() < elite_chance and budget >= cost * 2.5:
                elite = random.choice(list(C.ELITES))
                cost *= 2.5
            budget -= cost
            pos = random_room_point(70, self.player.pos, 280, room.obstacles)
            self.enemies.append(Enemy(self, eid, pos, elite))
            n += 1

    def start_boss(self):
        bid = random.choice(self.floor_def["bosses"])
        b = Boss(self, bid, V(ROOM.centerx, ROOM.top + 160))
        self.enemies.append(b)
        partner = C.BOSSES[bid].get("partner")
        if partner:
            b.pos.x -= 200
            b2 = Boss(self, partner, V(ROOM.centerx + 200, ROOM.top + 160))
            self.enemies.append(b2)
            self.banner(f"{b.name.upper()} & {b2.name.upper()}", "the dynamic duo")
        else:
            self.banner(b.name.upper(), "boss")
        self.sound.play("boss")
        self.room.waves_left = 0
        self.wave_delay = 99

    def start_dealer_fight(self, pos):
        self.dealer_fight = True
        self.room.cleared = False
        self.room.started = True
        self.room.waves_left = 0
        self.wave_delay = 99
        b = Boss(self, "dealer", pos)
        b.spawn_t = 0.3
        self.enemies.append(b)
        self.banner("BLACKJACK DEALER", "the house always wins")
        self.sound.play("boss")

    def clear_room(self):
        room = self.room
        room.cleared = True
        p = self.player
        self.stats["rooms"] += 1
        self.sound.play("door")
        c = V(ROOM.center)
        p.essence += 1
        if p.boon("gr_mercy"):
            p.heal(p.max_hp * p.boon("gr_mercy") / 100, self)
        if p.items.get("essheart"):
            p.heal(p.max_hp * 0.1 * p.items["essheart"], self)
        if p.boon("md_interest"):
            gain = min(30 * p.boons["md_interest"][1], int(p.gold * p.boon("md_interest") / 100))
            if gain > 0:
                p.gold += gain
                self.fx.text(p.pos - V(0, 80), f"+${gain} interest", GOLD, 22)
        if self.dealer_fight:
            self.dealer_fight = False
            room.interactables.append(Pedestal(c + V(0, -60), "item", "deck"))
            for it in room.interactables:
                if isinstance(it, Pedestal):
                    it.price = 0
            self.toast("Everything is free now.", GOLD)
            return
        if room.kind == "boss":
            self.stats["bosses"] += 1
            p.essence += 10 + 5 * self.floor_idx
            boss_item = random.choice(C.ITEM_POOLS["boss"])
            room.interactables.append(Pedestal(c + V(-120, -40), "item", boss_item))
            room.interactables.append(BoonOrb(c + V(120, -40), random.choice(list(C.GODS))))
            room.interactables.append(Portal(c + V(0, 120)))
            room.pickups.append(self.make_pickup(c + V(0, 20), "heart"))
            self.toast("Boss defeated!", GOLD)
            return
        r = room.reward
        if r == "boon":
            room.interactables.append(BoonOrb(c, room.god or random.choice(list(C.GODS))))
        elif r == "gold":
            for _ in range(5 + self.floor_idx * 2):
                room.pickups.append(self.make_pickup(c, "coin", 5))
        elif r == "item":
            room.interactables.append(Chest(c, "small"))
        elif r == "heal":
            room.pickups.append(self.make_pickup(c, "heart"))
        elif r == "essence":
            room.pickups.append(self.make_pickup(c, "essence", random.randint(4, 7)))
        elif r == "weapon":
            owned = {w.id for w in p.weapons}
            choices = [w for w in C.FOUND_WEAPONS if w not in owned]
            room.interactables.append(Pedestal(c, "weapon", random.choice(choices)))
        elif r == "key":
            room.pickups.append(self.make_pickup(c, "key"))
        elif r == "blank":
            room.pickups.append(self.make_pickup(c, "blank"))
        # RoR2: sometimes a chest you can buy
        if random.random() < 0.28:
            pos = random_room_point(90, c, 150, room.obstacles)
            if random.random() < 0.2:
                room.interactables.append(Chest(pos, "large", cost_gold=55))
            else:
                room.interactables.append(Chest(pos, "small", cost_gold=25))
        elif random.random() < 0.08:
            room.interactables.append(Chest(random_room_point(90, c, 150, room.obstacles), "small", cost_key=1))

    def change_room(self, d):
        target = self.rooms[self.room.doors[d]]
        self.fade = 0.25
        self.sound.play("door", 0.2)
        self.enter_room(target, d)

    # ============================================================ messaging
    def toast(self, text, color=(255, 255, 255)):
        self.toasts.append([text, color, 2.2])
        self.toasts = self.toasts[-4:]

    def banner(self, title, sub=""):
        self.banner_data = [title, sub, 2.6]

    def flash_screen(self, color, dur=0.2):
        self.flash = [color, dur, dur]

    def schedule(self, delay, fn):
        self.timers.append([delay, fn])

    # =============================================================== giving
    def give_item(self, iid, quiet=False):
        p = self.player
        if iid not in p.items:
            p.item_order.append(iid)
        p.items[iid] = p.items.get(iid, 0) + 1
        p.recalc()
        if iid == "hoodie":
            p.shield_hp = p.stats["shield"]
        if not quiet:
            d = C.ITEMS[iid]
            self.item_toast = [d["name"], d["desc"], RARITY_COL[d["rarity"]], 3.0]
            self.sound.play("item")

    def drop_spot(self, pos):
        """A spot next to pos, nudged toward the room centre so it never blocks a doorway."""
        c = V(ROOM.center)
        d = c - pos
        spot = pos + (d.normalize() * 80 if d.length() > 1 else V(0, 80))
        spot.x = max(ROOM.left + 90, min(ROOM.right - 90, spot.x))
        spot.y = max(ROOM.top + 90, min(ROOM.bottom - 90, spot.y))
        return spot

    def give_active(self, aid, pos):
        p = self.player
        if p.active:
            self.room.interactables.append(Pedestal(self.drop_spot(pos), "active", p.active))
        p.active = aid
        p.active_cd = 0
        d = C.ACTIVES[aid]
        self.item_toast = [d["name"], d["desc"], RARITY_COL["active"], 3.0]
        self.sound.play("item")

    def give_weapon(self, wid, pos):
        p = self.player
        for i, w in enumerate(p.weapons):
            if w.id == wid:
                w.ammo = w.max_ammo(p) if w.ammo is not None else None
                p.cur = i
                self.toast(f"{w.name} ammo refilled", (150, 255, 150))
                return
        nw = Weapon(wid)
        if len(p.weapons) < p.max_weapons():
            p.weapons.append(nw)
            p.cur = len(p.weapons) - 1
        else:
            idx = p.cur if not p.weapons[p.cur].starter else len(p.weapons) - 1
            old = p.weapons[idx]
            self.room.interactables.append(Pedestal(self.drop_spot(pos), "weapon", old.id))
            p.weapons[idx] = nw
            p.cur = idx
        self.item_toast = [nw.name, f"{nw.d['dmg']:g} dmg - {nw.ammo} ammo", (200, 220, 255), 2.5]
        self.sound.play("reload")

    def make_pickup(self, pos, kind, value=1):
        return Pickup(pos, kind, value)

    def collect(self, pk):
        p = self.player
        k = pk.kind
        if k == "coin":
            gain = max(1, int(round(pk.value * p.stats["gold"])))
            p.gold += gain
            self.stats["gold_earned"] += gain
            self.sound.play("coin", 0.04)
        elif k == "heart":
            if p.hp >= p.max_hp:
                return False
            p.heal(p.max_hp * 0.25, self)
            self.sound.play("pickup")
        elif k == "orb":
            p.heal(pk.value, self, quiet=True)
            self.sound.play("pickup", 0.1)
        elif k == "key":
            p.keys += 1
            self.sound.play("pickup")
        elif k == "blank":
            p.blanks += 1
            self.sound.play("pickup")
        elif k == "ammo":
            if not any(w.ammo is not None and w.ammo < w.max_ammo(p) for w in p.weapons):
                return False
            p.refill_ammo(0.4)
            self.sound.play("reload")
        elif k == "essence":
            p.essence += pk.value
            self.fx.text(p.pos - V(0, 80), f"+{pk.value} essence", (200, 140, 255), 22)
            self.sound.play("item")
        return True

    def on_chest_open(self, pos):
        n = self.player.items.get("fireworks", 0)
        for i in range(6 * n):
            a = random.uniform(0, math.tau)
            self.bullets.append(Bullet(pos, vec_from_angle(a, 500), 25 * self.player.damage_mult(), "player",
                                       random.choice([(255, 90, 90), (90, 255, 140), (120, 160, 255)]), 5, 900,
                                       homing=2.0, explode=50, proc=0.2))

    # ================================================================ boons
    def open_boon_choice(self, god):
        p = self.player
        pool = [b for b, d in C.BOONS.items() if d["god"] == god and not (d.get("unique") and b in p.boons)]
        random.shuffle(pool)
        offers = []
        favor = self.meta.upgrades.get("favor", 0)
        for bid in pool[:3]:
            r = random.random() + 0.1 * favor + 0.03 * p.stats["luck"]
            ri = 3 if r > 0.985 else 2 if r > 0.9 else 1 if r > 0.66 else 0
            offers.append((bid, ri))
        self.boon_choice = dict(god=god, offers=offers)
        self.sound.play("item")

    def boon_value(self, bid, ri):
        v = C.BOONS[bid]["v"] * BOON_RARITY[ri][1]
        return round(v, 1) if isinstance(C.BOONS[bid]["v"], float) else int(round(v))

    def apply_boon(self, bid, ri):
        p = self.player
        d = C.BOONS[bid]
        slot = d["slot"]
        if slot != "passive":
            old = p.slots.get(slot)
            if old and old != bid:
                p.boons.pop(old, None)
            p.slots[slot] = bid
        val = self.boon_value(bid, ri)
        cur = p.boons.get(bid, [0, 0, 0])
        p.boons[bid] = [cur[0] + val, cur[1] + 1, max(cur[2], ri)]
        if bid == "gr_defy":
            p.defiance += 1
        p.recalc()
        self.boon_choice = None
        g = C.GODS[d["god"]]
        self.item_toast = [d["name"], d["desc"].format(v=p.boons[bid][0]), g["color"], 3.0]
        self.sound.play("item")

    # =============================================================== combat
    def nearest_enemy(self, pos, maxd=99999, exclude=()):
        best, bd = None, maxd
        for e in self.enemies:
            if not e.active or e.dead or id(e) in exclude:
                continue
            d = e.pos.distance_to(pos)
            if d < bd:
                best, bd = e, d
        return best

    def clear_enemy_bullets(self, pos, radius):
        for b in self.bullets:
            if b.owner == "enemy" and b.alive and b.pos.distance_to(pos) < radius:
                b.alive = False
                self.fx.trail(b.pos, (200, 220, 255), 4, 0.3)

    def explode(self, pos, radius, dmg, side, color, crit=False, burn=0):
        self.fx.ring(pos, radius, color, 0.35)
        self.fx.burst(pos, color, 18, radius * 3, 0.4, 5)
        self.fx.add_shake(min(10, radius / 20))
        self.sound.play("explode", 0.06)
        if side == "player":
            for e in list(self.enemies):
                if e.active and not e.dead and e.pos.distance_to(pos) < radius + e.radius:
                    self.damage_enemy(e, dmg, crit=crit, color=color, proc=0.3, burn=burn)
        else:
            p = self.player
            if p.pos.distance_to(pos) < radius + p.radius:
                p.hurt(dmg, self)

    def damage_enemy(self, e, dmg, crit=False, color=None, proc=1.0, quiet=False, burn=0, chill=0, dot=False,
                     bullet=None):
        if e.dead or not e.active:
            return
        p = self.player
        if p.items.get("ruler") and e.hp >= e.max_hp * 0.9:
            dmg *= 1 + 0.75 * p.items["ruler"]
        if e.chill_t > 0 and p.slots["attack"] == "fr_attack":
            dmg *= 1 + p.boon("fr_attack") / 100
        if e.elite_shield > 0:
            take = min(e.elite_shield, dmg)
            e.elite_shield -= take
            dmg -= take
        e.hp -= dmg
        e.since_hit = 0
        self.stats["damage"] += dmg
        if not dot:
            e.flash = 0.06
        if not quiet or crit:
            col = (255, 230, 80) if crit else (color or (255, 255, 255))
            self.fx.text(e.pos - V(0, e.height * 0.8), f"{int(max(1, dmg))}{'!' if crit else ''}", col,
                         26 if crit else 20, 0.6)
        if burn:
            e.burn_t = 3.0
            e.burn_dps = max(e.burn_dps, burn * p.damage_mult())
        if chill:
            e.chill_t = max(e.chill_t, 2.5)
        if proc > 0:
            self.on_hit_procs(e, dmg, crit, proc, bullet)
        if e.hp <= 0 and not e.dead:
            self.kill_enemy(e)

    def on_hit_procs(self, e, dmg, crit, proc, bullet):
        p = self.player
        it = p.items
        luck = p.stats["luck"]
        if it.get("juicebox") and proc >= 0.5:
            p.heal(it["juicebox"], self, quiet=True)
        if p.slots["attack"] == "gr_attack" and roll(p.boon("gr_attack") / 100 * proc, luck):
            p.heal(2, self, quiet=True)
        if p.slots["attack"] == "md_attack" and roll(p.boon("md_attack") / 100 * proc, luck):
            self.room.pickups.append(self.make_pickup(e.pos, "coin", 1))
        if it.get("icepack") and roll(0.15 * it["icepack"] * proc, luck):
            e.chill_t = max(e.chill_t, 2.5)
        chain = 0
        if it.get("charger") and roll(0.25 * proc, luck):
            chain = 2 + it["charger"]
        if bullet is not None and bullet.chain and roll(bullet.chain * proc, luck):
            chain = max(chain, 2)
        if chain:
            self.chain_lightning(e, dmg * 0.8, chain)
        if it.get("planes") and roll(0.1 * proc, luck):
            a = random.uniform(0, math.tau)
            self.bullets.append(Bullet(p.pos, vec_from_angle(a, 550), dmg * 3 * it["planes"] if dmg < 400 else 1200,
                                       "player", (255, 255, 255), 6, 1400, homing=3.0, proc=0.5))
        if it.get("gum") and roll(0.09 * it["gum"] * proc, luck):
            self.hazards.append(Hazard(e.pos, 70, 0, 0, "player", "bomb", (255, 120, 200), fuse=1.0,
                                       burst=dmg * 1.8))
        if p.slots["attack"] == "ch_attack" and bullet is not None and roll(p.boon("ch_attack") / 100 * proc, luck):
            for i in range(3):
                b = Bullet(e.pos, vec_from_angle(random.uniform(0, math.tau), 650), dmg * 0.5, "player",
                           (220, 120, 255), 4, 400, proc=0.3)
                b.hit_ids.add(id(e))
                self.bullets.append(b)
        if crit:
            if it.get("badge"):
                p.heal(3 * it["badge"], self, quiet=True)
            if it.get("caffeine"):
                p.caffeine_stacks = min(3 * it["caffeine"], p.caffeine_stacks + 1)
                p.caffeine_t = 3.0
            if it.get("deck") and proc >= 0.5:
                self.chain_lightning(e, dmg * 0.6, it["deck"], color=(255, 80, 80))

    def chain_lightning(self, src, dmg, n, color=(170, 200, 255)):
        hit = {id(src)}
        cur = src
        pts = [V(src.pos)]
        for _ in range(n):
            nxt = self.nearest_enemy(cur.pos, 320, exclude=hit)
            if nxt is None:
                break
            hit.add(id(nxt))
            pts.append(V(nxt.pos))
            self.damage_enemy(nxt, dmg, color=color, proc=0.2)
            cur = nxt
        if len(pts) > 1:
            self.zaps.append([pts, 0.18, color])
            self.sound.play("zap", 0.08)

    def kill_enemy(self, e, silent_drops=False):
        if e.dead:
            return
        e.dead = True
        e.hp = 0
        p = self.player
        p.kills += 1
        self.stats["kills"] += 1
        self.fx.burst(e.pos, (255, 255, 255), 10, 200)
        self.fx.burst(e.pos, (230, 60, 80), 14, 260, 0.6, 5)
        self.sound.play("kill", 0.04)
        if e.boss:
            self.fx.add_shake(16)
            self.fx.burst(e.pos, GOLD, 60, 500, 1.0, 6)
            self.clear_enemy_bullets(e.pos, 3000)
            self.beams = []
            alive = [b for b in self.enemies if b.boss and not b.dead]
            for b in alive:
                b.rage = 1.6
            if not alive:
                for m in self.enemies:
                    if not m.dead:
                        m.dead = True
                        self.fx.burst(m.pos, (255, 255, 255), 8, 160)
            for _ in range(8 + self.floor_idx * 3):
                self.room.pickups.append(self.make_pickup(e.pos, "coin", 5))
        luck = p.stats["luck"]
        if not silent_drops and not e.boss:
            gold_v = e.gold * (1 + 0.5 * self.floor_idx)
            ncoins = 1 if random.random() < 0.65 else 0
            if e.elite:
                ncoins = 4
                self.stats["elites"] += 1
            if p.items.get("piggy"):
                ncoins += 1 if random.random() < 0.3 * p.items["piggy"] else 0
            for _ in range(ncoins):
                self.room.pickups.append(self.make_pickup(e.pos, "coin", max(1, int(round(gold_v)))))
            if roll(0.03, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "heart"))
            if roll(0.02, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "key"))
            if roll(0.01, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "blank"))
            if any(w.ammo is not None for w in p.weapons) and roll(0.07, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "ammo"))
            if e.elite and roll(0.35, luck):
                self.room.pickups.append(self.make_pickup(e.pos, "essence", 2))
        # on-kill items
        it = p.items
        m = p.damage_mult()
        if it.get("cinnamon"):
            self.room.pickups.append(self.make_pickup(e.pos, "orb", 6 * it["cinnamon"]))
        if it.get("hallpass"):
            p.barrier = min(p.max_hp, p.barrier + 15 * it["hallpass"])
        if it.get("stinkbomb"):
            self.explode(e.pos, 120, 35 * m * it["stinkbomb"], "player", (150, 220, 80))
        if it.get("lighter"):
            for o in self.enemies:
                if o is not e and o.active and not o.dead and o.pos.distance_to(e.pos) < 160:
                    o.burn_t = 3.0
                    o.burn_dps = max(o.burn_dps, 10 * m * it["lighter"])
            self.fx.ring(e.pos, 160, (255, 140, 40), 0.3)
        if it.get("compass"):
            for i in range(3 * it["compass"]):
                a = random.uniform(0, math.tau)
                self.bullets.append(Bullet(e.pos, vec_from_angle(a, 600), 30 * m, "player", (230, 230, 255), 4, 1000,
                                           homing=3.0, proc=0.3, streak=True))
        if p.boon("inf_combust") and e.burn_t > 0:
            self.explode(e.pos, 95, p.boon("inf_combust") * m, "player", (255, 100, 40))
        if p.boon("fr_shatter") and e.chill_t > 0:
            k = int(p.boon("fr_shatter"))
            for i in range(k):
                self.bullets.append(Bullet(e.pos, vec_from_angle(math.tau * i / k, 700), 15 * m, "player",
                                           (180, 230, 255), 5, 500, proc=0.2, streak=True))
        if it.get("detention") and e.elite:
            p.special_cd = 0
            p.active_cd = 0
            p.dash_charges = p.stats["dash"]
            self.toast("Cooldowns reset!", (255, 120, 120))
        e.on_death(self)

    # =============================================================== update
    def update(self, dt, inp):
        if self.over:
            return
        self.time += dt
        p = self.player
        self.fade = max(0.0, self.fade - dt)
        # timers (callbacks may schedule new timers into the fresh list)
        timers, self.timers = self.timers, []
        for t in timers:
            t[0] -= dt
            if t[0] <= 0:
                t[1]()
            else:
                self.timers.append(t)

        p.update(dt, self, inp)
        if p.dead:
            self.over = "dead"
            return

        # interact
        if "interact" in inp["pressed"]:
            it = self.nearest_interactable()
            if it is not None:
                it.interact(self)
        for it in self.room.interactables:
            if it.alive:
                it.update(dt, self)
                if isinstance(it, BoonOrb) and it.pos.distance_to(p.pos) < it.radius + p.radius:
                    it.interact(self)
        self.room.interactables = [i for i in self.room.interactables if i.alive]

        # waves / room clear
        room = self.room
        if room.started and not room.cleared:
            alive = [e for e in self.enemies if not e.dead]
            if not alive:
                if room.waves_left > 0:
                    self.wave_delay -= dt
                    if self.wave_delay <= 0:
                        self.wave_delay = 0.6
                        self.spawn_wave()
                else:
                    self.clear_room()

        for e in self.enemies:
            if not e.dead:
                e.update(dt, self)
        for b in self.bullets:
            if b.alive:
                b.update(dt, self)
        self.resolve_bullets()
        for h in self.hazards:
            h.update(dt, self)
        for bm in self.beams:
            bm.update(dt, self)
        for a in self.allies:
            a.update(dt, self)
        for pk in self.room.pickups:
            pk.update(dt, self)
        self.enemies = [e for e in self.enemies if not e.dead]
        self.bullets = [b for b in self.bullets if b.alive]
        if len(self.bullets) > 1400:
            self.bullets = self.bullets[-1400:]
        self.hazards = [h for h in self.hazards if h.alive]
        self.beams = [b for b in self.beams if b.alive]
        self.allies = [a for a in self.allies if a.alive]
        self.room.pickups = [pk for pk in self.room.pickups if pk.alive]
        for mk in self.markers:
            mk[2] -= dt
        self.markers = [m for m in self.markers if m[2] > 0]
        for hl in self.heal_lines:
            hl[2] -= dt
        self.heal_lines = [h for h in self.heal_lines if h[2] > 0 and not h[1].dead]
        for z in self.zaps:
            z[1] -= dt
        self.zaps = [z for z in self.zaps if z[1] > 0]

        # doors
        if room.cleared:
            self.check_doors()

        self.fx.update(dt)
        for t in self.toasts:
            t[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]
        if self.item_toast:
            self.item_toast[3] -= dt
            if self.item_toast[3] <= 0:
                self.item_toast = None
        if self.banner_data:
            self.banner_data[2] -= dt
            if self.banner_data[2] <= 0:
                self.banner_data = None
        if self.flash:
            self.flash[1] -= dt
            if self.flash[1] <= 0:
                self.flash = None

    def resolve_bullets(self):
        p = self.player
        shopkeeper = None
        for it in self.room.interactables:
            if isinstance(it, Shopkeeper):
                shopkeeper = it
        for b in self.bullets:
            if not b.alive:
                continue
            if b.owner == "player":
                for e in self.enemies:
                    if not e.active or e.dead or id(e) in b.hit_ids:
                        continue
                    if e.state == "air" or e.alpha < 90:
                        continue
                    hr = e.radius + b.size
                    cy = e.pos.y - e.height * 0.25
                    if abs(b.pos.x - e.pos.x) < hr and abs(b.pos.y - cy) < hr + e.height * 0.2:
                        b.hit_ids.add(id(e))
                        self.damage_enemy(e, b.dmg, crit=b.crit, color=b.color, proc=b.proc,
                                          burn=b.burn, chill=b.chill, bullet=b)
                        if b.knock and not e.boss:
                            e.knock += b.vel.normalize() * b.knock
                        self.sound.play("hit", 0.03)
                        if b.pierce > 0:
                            b.pierce -= 1
                        else:
                            b.die(self)
                            break
                if b.alive and shopkeeper is not None and shopkeeper.alive:
                    if b.pos.distance_to(shopkeeper.pos - V(0, 20)) < 40:
                        b.alive = False
                        shopkeeper.on_shot(self)
            else:
                if p.bubble_t > 0 and b.pos.distance_to(p.pos - V(0, 20)) < 62:
                    b.alive = False
                    self.fx.trail(b.pos, (150, 220, 255), 4)
                    continue
                if b.pos.distance_to(p.pos - V(0, 14)) < p.radius * 0.75 + b.size:
                    if p.dash_t > 0 or p.inv > 0 or p.sick_t > 0:
                        continue  # dodge-rolled through it
                    if p.hurt(b.dmg, self) and b.chill:
                        p.chill_t = 2.0
                    b.alive = False

    def nearest_interactable(self):
        best, bd = None, 90
        for it in self.room.interactables:
            if not it.alive:
                continue
            d = it.pos.distance_to(self.player.pos) - it.radius
            if d < bd:
                best, bd = it, d
        return best

    def check_doors(self):
        p = self.player
        r = p.radius + 3
        for d, target in self.room.doors.items():
            if d == "N":
                inside = abs(p.pos.x - ROOM.centerx) < DOOR_W / 2 - 10 and p.pos.y - r <= ROOM.top + 1
            elif d == "S":
                inside = abs(p.pos.x - ROOM.centerx) < DOOR_W / 2 - 10 and p.pos.y + r >= ROOM.bottom - 1
            elif d == "W":
                inside = abs(p.pos.y - ROOM.centery) < DOOR_W / 2 - 10 and p.pos.x - r <= ROOM.left + 1
            else:
                inside = abs(p.pos.y - ROOM.centery) < DOOR_W / 2 - 10 and p.pos.x + r >= ROOM.right - 1
            if not inside:
                continue
            if d in self.room.locked:
                if p.keys > 0:
                    p.keys -= 1
                    self.room.locked.discard(d)
                    other = self.rooms[target]
                    other.locked.discard(OPP[d])
                    self.toast("Unlocked!", (230, 230, 240))
                    self.sound.play("pickup")
                else:
                    if not self.toasts or self.toasts[-1][0] != "Locked - needs a key":
                        self.toast("Locked - needs a key", (255, 150, 150))
                    continue
            self.change_room(d)
            return

    # ================================================================= draw
    def room_bg(self, room):
        if room.bg is not None:
            return room.bg
        fd = self.floor_def
        s = pygame.Surface((W, H))
        s.fill((12, 10, 18))
        wall = fd["wall"]
        pygame.draw.rect(s, wall, ROOM_OUTER, border_radius=10)
        pygame.draw.rect(s, tuple(min(255, c + 30) for c in wall), ROOM_OUTER, 4, border_radius=10)
        rng = random.Random(hash(room.pos) + self.floor_idx * 977)
        # brick pattern on walls
        dark = tuple(max(0, c - 22) for c in wall)
        for y in range(ROOM_OUTER.top + 4, ROOM_OUTER.bottom - 4, 18):
            off = 0 if (y // 18) % 2 else 20
            for x in range(ROOM_OUTER.left + 4 + off, ROOM_OUTER.right - 4, 40):
                pygame.draw.rect(s, dark, (x, y, 38, 16), 1)
        tile = 58
        for ty in range(ROOM.top, ROOM.bottom, tile):
            for tx in range(ROOM.left, ROOM.right, tile):
                col = fd["floor"] if ((tx - ROOM.left) // tile + (ty - ROOM.top) // tile) % 2 else fd["floor2"]
                v = rng.randint(-4, 4)
                col = tuple(max(0, min(255, c + v)) for c in col)
                pygame.draw.rect(s, col, (tx, ty, min(tile, ROOM.right - tx), min(tile, ROOM.bottom - ty)))
        pygame.draw.rect(s, (0, 0, 0), ROOM, 3)
        # inner shadow at top wall
        shade = pygame.Surface((ROOM.width, 26), pygame.SRCALPHA)
        for i in range(26):
            pygame.draw.line(shade, (0, 0, 0, int(110 * (1 - i / 26))), (0, i), (ROOM.width, i))
        s.blit(shade, ROOM.topleft)
        for o in room.obstacles:
            pygame.draw.rect(s, (0, 0, 0), o.move(4, 8), border_radius=6)
            base = (120, 84, 58)
            pygame.draw.rect(s, tuple(c - 40 for c in base), o, border_radius=6)
            top = o.inflate(-6, -12).move(0, -4)
            pygame.draw.rect(s, base, top, border_radius=5)
            pygame.draw.rect(s, (160, 120, 85), top, 2, border_radius=5)
        if room.kind == "start" and self.floor_idx == 0 and self.loop == 0:
            f = self.assets.font(24)
            lines = ["WASD move   MOUSE aim/shoot   SPACE/SHIFT dash   RMB special",
                     "Q active item   E interact   F blank   R reload   1-4/wheel swap gun   TAB map   ESC pause"]
            for i, l in enumerate(lines):
                img = f.render(l, True, tuple(min(255, c + 40) for c in fd["floor"]))
                s.blit(img, img.get_rect(center=(ROOM.centerx, ROOM.bottom - 70 + i * 26)))
        room.bg = s
        return s

    def draw_doors(self, surf, off):
        room = self.room
        open_ = room.cleared
        for d, target in room.doors.items():
            r = door_rect(d).move(off)
            tr = self.rooms[target]
            pygame.draw.rect(surf, (8, 6, 12), r)
            frame = (200, 60, 60) if tr.kind == "boss" else (220, 190, 60) if tr.kind == "treasure" else \
                (90, 200, 120) if tr.kind == "shop" else (180, 120, 255) if tr.kind == "shrine" else (70, 60, 90)
            pygame.draw.rect(surf, frame, r, 4)
            if not open_:
                # bars
                if r.width > r.height:
                    for x in range(r.left + 8, r.right - 4, 14):
                        pygame.draw.line(surf, (150, 150, 160), (x, r.top + 2), (x, r.bottom - 2), 4)
                else:
                    for y in range(r.top + 8, r.bottom - 4, 14):
                        pygame.draw.line(surf, (150, 150, 160), (r.left + 2, y), (r.right - 2, y), 4)
            elif d in room.locked:
                pygame.draw.rect(surf, (200, 170, 60), r.inflate(-8, -8))
                pygame.draw.circle(surf, (60, 40, 10), r.center, 6)
            # reward preview (Hades style)
            if not tr.visited:
                self.draw_reward_icon(surf, tr, r.center, d)

    def draw_reward_icon(self, surf, tr, center, d):
        x, y = center
        if d == "N":
            y += 44
        elif d == "S":
            y -= 44
        elif d == "W":
            x += 44
        else:
            x -= 44
        kind = tr.kind
        icon_r = 17
        pygame.draw.circle(surf, (15, 12, 22), (x, y), icon_r + 3)
        if kind == "boss":
            pygame.draw.circle(surf, (200, 40, 40), (x, y), icon_r)
            draw_text(surf, self.assets.font(26, True), "!", (x, y), (255, 255, 255), "center")
            return
        if kind in ("treasure", "shop", "shrine"):
            col = {"treasure": (230, 200, 60), "shop": (90, 210, 120), "shrine": (180, 120, 255)}[kind]
            ch = {"treasure": "T", "shop": "$", "shrine": "?"}[kind]
            pygame.draw.circle(surf, col, (x, y), icon_r)
            draw_text(surf, self.assets.font(26, True), ch, (x, y), (20, 20, 20), "center", shadow=False)
            return
        rw = tr.reward
        if rw == "boon" and tr.god:
            img = self.assets.token(C.GODS[tr.god]["sprite"], 36)
            pygame.draw.circle(surf, C.GODS[tr.god]["color"], (x, y), icon_r + 1)
            surf.blit(img, img.get_rect(center=(x, y)))
            return
        col = {"gold": GOLD, "item": (200, 200, 200), "heal": (255, 90, 110), "essence": (190, 110, 255),
               "weapon": (120, 180, 255), "key": (230, 230, 240), "blank": (140, 200, 255)}.get(rw, (150, 150, 150))
        ch = {"gold": "$", "item": "I", "heal": "+", "essence": "E", "weapon": "G", "key": "K", "blank": "B"}.get(rw, "?")
        pygame.draw.circle(surf, col, (x, y), icon_r)
        draw_text(surf, self.assets.font(24, True), ch, (x, y), (20, 20, 20), "center", shadow=False)

    def draw_world(self, surf):
        off = self.fx.offset()
        surf.blit(self.room_bg(self.room), off)
        self.draw_doors(surf, off)
        for h in self.hazards:
            h.draw(surf, off)
        for mk in self.markers:
            pos, rad, t, col = mk
            pygame.draw.circle(surf, col, (int(pos.x + off[0]), int(pos.y + off[1])), int(rad), 2)
            pygame.draw.circle(surf, col, (int(pos.x + off[0]), int(pos.y + off[1])),
                               int(rad * (1 - t / 0.75)), 1)
        for pk in self.room.pickups:
            pk.draw(surf, off, self.assets)
        drawables = []
        for it in self.room.interactables:
            drawables.append((it.pos.y, 0, it))
        for e in self.enemies:
            drawables.append((e.pos.y, 1, e))
        for a in self.allies:
            drawables.append((a.pos.y, 2, a))
        drawables.append((self.player.pos.y, 3, self.player))
        drawables.sort(key=lambda d: (d[0], d[1]))
        for _, _, obj in drawables:
            obj.draw(surf, off, self.assets)
        for hl in self.heal_lines:
            pygame.draw.line(surf, (120, 255, 140), hl[0] + off, hl[1].pos + off, 3)
        for z in self.zaps:
            pts = [(pt.x + off[0] + random.uniform(-4, 4), pt.y + off[1] - 20 + random.uniform(-4, 4)) for pt in z[0]]
            pygame.draw.lines(surf, z[2], False, pts, 3)
            pygame.draw.lines(surf, (255, 255, 255), False, pts, 1)
        for b in self.bullets:
            b.draw(surf, off)
        for bm in self.beams:
            bm.draw(surf, off)
        self.fx.draw_world(surf, off)
        self.fx.draw_texts(surf, off)
        # interact prompt
        it = self.nearest_interactable()
        if it is not None:
            txt = it.prompt(self)
            if txt:
                f = self.assets.font(24, True)
                pos = (it.pos.x, it.pos.y - 92)
                img = f.render(txt, True, (255, 255, 255))
                box = img.get_rect(center=pos).inflate(18, 10)
                box.clamp_ip(ROOM)
                pygame.draw.rect(surf, (15, 12, 22), box, border_radius=6)
                pygame.draw.rect(surf, (150, 130, 200), box, 2, border_radius=6)
                surf.blit(img, img.get_rect(center=box.center))
                if isinstance(it, Pedestal) and it.desc():
                    f2 = self.assets.font(21)
                    img2 = f2.render(it.desc(), True, (210, 205, 225))
                    box2 = img2.get_rect(midtop=(box.centerx, box.bottom + 2)).inflate(12, 6)
                    box2.clamp_ip(ROOM)
                    pygame.draw.rect(surf, (15, 12, 22), box2, border_radius=6)
                    surf.blit(img2, img2.get_rect(center=box2.center))
