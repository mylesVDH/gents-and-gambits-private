"""All game data: characters, guns, items, boons, enemies, bosses, floors, meta upgrades."""

# --------------------------------------------------------------------------- weapons
# dmg, delay (s between shots), mag, reload (s), spread (deg), pellets, speed, range (px),
# ammo (None = infinite), size, colour, plus optional flags.
WEAPONS = {
    "revolver": dict(name="Revolver", dmg=20, delay=0.26, mag=6, reload=0.9, spread=2, pellets=1,
                     speed=950, range=720, ammo=None, size=6, color=(255, 230, 120)),
    "shotgun": dict(name="Pump Shotgun", dmg=9, delay=0.65, mag=4, reload=1.2, spread=28, pellets=6,
                    speed=760, range=430, ammo=None, size=5, color=(255, 190, 90)),
    "smg": dict(name="Pocket SMG", dmg=7, delay=0.075, mag=32, reload=1.1, spread=9, pellets=1,
                speed=880, range=620, ammo=None, size=4, color=(200, 255, 140)),
    "laser": dict(name="Laser Rifle", dmg=15, delay=0.2, mag=14, reload=1.0, spread=1, pellets=1,
                  speed=1400, range=950, ammo=None, size=4, color=(255, 80, 120), pierce=2, streak=True),
    "bubble": dict(name="Bubble Blaster", dmg=15, delay=0.15, mag=20,  # v0.23: was 11 / 0.17 / 16
                   reload=1.0, spread=6, pellets=1,
                   speed=540, range=1000, ammo=None, size=9, color=(140, 220, 255), bounce=3),
    "pistol": dict(name="Trusty Pistol", dmg=13, delay=0.19, mag=10, reload=0.8, spread=4, pellets=1,
                   speed=900, range=700, ammo=None, size=5, color=(255, 255, 200)),
    "fieldpistol": dict(name="Field Pistol", dmg=16, delay=0.16,  # v0.23: was 11.7 / 0.19
                        mag=10, reload=0.8, spread=4, pellets=1,
                        speed=900, range=700, ammo=None, size=5, color=(255, 255, 200)),
    "healgun": dict(name="Heal Gun", dmg=0.015, delay=0.22, mag=12, reload=1.0, spread=0, pellets=1,
                    speed=900, range=1600, ammo=None, size=7, color=(110, 255, 150), heal=True),
    # melee: a swing, not a bullet. arc = degrees, reach = px from the player; hits everything in front and bats
    # enemy bullets back. mag/reload are unused (it never runs dry).
    "blade": dict(name="Cyclops Blade", dmg=26, delay=0.32, mag=999, reload=0.0, spread=0, pellets=1, speed=0,
                  range=0, ammo=None, size=0, color=(255, 120, 220), melee=True, arc=110, reach=105),
    "sniper": dict(name="Sniper Rifle", dmg=75, delay=0.85, mag=4, reload=1.5, spread=0, pellets=1,
                   speed=2100, range=1400, ammo=None, size=6, color=(255, 255, 255), pierce=3, streak=True),
    "flamer": dict(name="Flamethrower", dmg=5.5, delay=0.04, mag=90, reload=1.4, spread=18, pellets=1,
                   speed=540, range=310, ammo=None, size=7, color=(255, 140, 40), pierce=1, burn=6, fade=True),
    "beehive": dict(name="Bee Hive", dmg=7, delay=0.1, mag=26, reload=1.1, spread=24, pellets=1,
                    speed=480, range=800, ammo=None, size=5, color=(255, 220, 40), homing=1.0),
    # ---- found guns (finite ammo)
    "minigun": dict(name="Minigun", dmg=6, delay=0.045, mag=150, reload=2.4, spread=12, pellets=1,
                    speed=900, range=650, ammo=900, size=4, color=(255, 255, 160)),
    "rocket": dict(name="Rocket Launcher", dmg=100, delay=0.75, mag=4, reload=1.4, spread=0, pellets=1,
                   speed=620, range=900, ammo=48, size=9, color=(255, 120, 60), explode=130, guided=True),
    # Glup's: an M202-style four-tube incendiary launcher. Four rockets, a long reload; every rocket bursts and
    # leaves a pool of fire (napalm = radius, burn damage a second, seconds)
    "flash": dict(name="Flash Quad Launcher", dmg=36, delay=0.32, mag=4, reload=2.3, spread=12, pellets=1,
                  speed=400, range=820, ammo=None, size=9, color=(255, 130, 50), explode=100, burn=8,
                  napalm=(55, 10, 2.0), look="rocket", wobble=0.5),  # v0.22: was dmg 55, burn 15, napalm 22/s for 2.5 s
    "railgun": dict(name="Railgun", dmg=110, delay=1.1, mag=2, reload=1.6, spread=0, pellets=1,
                    speed=2800, range=1500, ammo=30, size=6, color=(120, 255, 255), pierce=99, streak=True),
    "crossbow": dict(name="Crossbow", dmg=34, delay=0.42, mag=1, reload=0.45, spread=0, pellets=1,
                     speed=1200, range=900, ammo=120, size=5, color=(220, 180, 120), pierce=2, streak=True),
    "ricochet": dict(name="Ricochet Rifle", dmg=16, delay=0.14, mag=20, reload=1.2, spread=5, pellets=1,
                     speed=950, range=1300, ammo=300, size=5, color=(200, 200, 255), bounce=3),
    "triple": dict(name="Triple Barrel", dmg=12, delay=0.3, mag=9, reload=1.1, spread=16, pellets=3,
                   speed=850, range=650, ammo=240, size=6, color=(255, 200, 200)),
    # one star at the target that bursts into `shards` where it hits or runs out (was a 360-degree ring of 10)
    "starcannon": dict(name="Star Cannon", dmg=46, delay=0.48, mag=6, reload=1.2, spread=3, pellets=1,
                       speed=640, range=620, ammo=150, size=10, color=(255, 255, 120), shards=8, shard_dmg=0.3),
    "zapper": dict(name="Lightning Gun", dmg=10, delay=0.12, mag=25, reload=1.2, spread=4, pellets=1,
                   speed=1100, range=700, ammo=350, size=5, color=(170, 200, 255), chain=1.0),
    # the jackpot gun: the strongest shot in the game, but short on ammo and the rarest find (FOUND_WEIGHT)
    "golden": dict(name="Golden Gun", dmg=160, delay=0.5, mag=1, reload=1.3, spread=0, pellets=1,
                   speed=2400, range=1500, ammo=30, size=8, color=(255, 210, 40), pierce=99, streak=True),
    "frostgun": dict(name="Freeze Ray", dmg=9, delay=0.09, mag=40, reload=1.3, spread=6, pellets=1,
                     speed=700, range=600, ammo=400, size=6, color=(160, 230, 255), chill=1.0),
    # rev: seconds until the shot turns round and flies back (it can hit again on the way back)
    "boomerang": dict(name="Boomerang Cane", dmg=18, delay=0.36, mag=5, reload=1.1, spread=2, pellets=1,
                      speed=720, range=1100, ammo=150, size=8, color=(230, 200, 120), pierce=3, rev=0.42),
    "paperplane": dict(name="Paper Plane Launcher", dmg=36, delay=0.40, mag=6, reload=1.2, spread=10, pellets=1,
                       speed=460, range=1300, ammo=160, size=7, color=(240, 240, 255), homing=1.6),
    # curve: two shots swing out this far (rad) to either side and curve back in to meet at the cursor
    "curveball": dict(name="Curveball Pitcher", dmg=10, delay=0.2, mag=16, reload=1.1, spread=0, pellets=2,
                      speed=760, range=1100, ammo=300, size=7, color=(255, 140, 140), curve=0.35),
}
for _wid, _d in WEAPONS.items():  # which player-shot look (game/shots.py) a gun's bullets get
    if _wid not in ("healgun", "blade"):
        _d.setdefault("look", "pistol" if _wid == "fieldpistol" else _wid)
FOUND_WEAPONS = ["minigun", "rocket", "railgun", "crossbow", "ricochet", "triple", "starcannon",
                 "zapper", "golden", "frostgun", "shotgun", "smg", "laser", "bubble", "sniper", "flamer",
                 "beehive", "boomerang", "paperplane", "curveball"]
FOUND_WEIGHT = {"golden": 0.35}  # how often a gun turns up compared with the others (1 by default)


def roll_found_weapon(exclude=()):
    """A gun to find: one nobody holds if possible, the Golden Gun rarely."""
    import random
    pool = [w for w in FOUND_WEAPONS if w not in exclude] or list(FOUND_WEAPONS)
    return random.choices(pool, weights=[FOUND_WEIGHT.get(w, 1.0) for w in pool])[0]

# --------------------------------------------------------------------------- characters
CHARACTERS = [
    dict(id="ham", name="Myles van de Slop", title="The Kid", sprite="Everyoen/Myles van der Ham",
         weapon="revolver", special="fan", cost=0,
         desc="Balanced gunslinger. Special: Fan the Hammer - a ring of bullets.",
         stats=dict(crit=0.10)),
    dict(id="mika", name="Mika ten Hake", title="The Tank", sprite="Everyoen/Mika ten Hake",
         weapon="shotgun", special="slam", cost=0,
         desc="Tough brawler. Special: Desk Slam - shockwave that knocks enemies away.",
         stats=dict(max_hp=35, armor=0.08)),
    dict(id="joshua", name="Joshua Eastell", title="The Speedster", sprite="Everyoen/Joshua Eastell",
         weapon="smg", special="overclock", cost=0,
         desc="Fast and frantic. Special: Overclock - double fire rate for 4s.",
         stats=dict(speed=0.15, dash=1)),
    dict(id="yuhan", name="Yuhan Peng", title="The Laser", sprite="Everyoen/Yuhan Peng",
         weapon="laser", special="orbital", cost=40,
         desc="Precise and deadly. Special: Orbital Strike at the cursor.",
         stats=dict(dmg=0.15)),
    dict(id="kaas", name="Myles van der Kaas", title="The Lucky", sprite="Everyoen/Myles van der Kaas",
         weapon="bubble", special="bubble", cost=40,
         desc="Things just work out. Special: Bubble Shield eats bullets for 3s.",
         stats=dict(luck=1, gold=0.2)),
    dict(id="david", name="David van Es", title="The Medic", sprite="Everyoen/David van Es",
         weapons=["healgun", "fieldpistol"], special="medstation", cost=60,
         desc="Co-op healer. Heal Gun: long-range shots that home in on teammates. Special: Med Station heals "
              "everyone near it.",
         stats=dict(regen=0.8, max_hp=10)),
    dict(id="maikel", name="Maikel Cyclaas", title="The Cyclops", sprite="Everyoen/Maikel Cyclaas",
         weapons=["blade"], special="blink", cost=60,
         desc="Fast and fearless, melee only. Swings hit everything in front of him and bat bullets back. "
              "Special: Blink Strike - zip toward the cursor, cutting everything on the way.",
         stats=dict(speed=0.2, dash=2, max_hp=40)),
    dict(id="ali", name="Ali Shali", title="The Sharpshooter", sprite="Everyoen/Ali Shali",
         weapon="sniper", special="beam", cost=60,
         desc="One shot, one kill. Special: Piercing Beam across the room.",
         stats=dict(crit=0.15, critdmg=0.5)),
    dict(id="thierry", name="Thierry Petitjean", title="The Sunbather", sprite="Everyoen/Thierry Petitjean",
         weapon="flamer", special="sunbathe", cost=80,
         desc="Too relaxed to die. Special: Sunbathe - heal 15% and burn nearby foes.",
         stats=dict(shield=30, regen=0.6, max_hp=20, armor=0.05)),
    dict(id="angela", name="Angela Streur", title="The Leopard", sprite="Everyoen/Angela Streur",
         weapon="beehive", special="grenade", cost=80,
         desc="Sharp claws, sharper bees. Special: lob a Grenade at the cursor.",
         stats=dict(speed=0.08, dash=1, crit=0.05)),
    dict(id="glup", name="Glup", title="The Bombardier", sprite="Everyoen/Glup",
         weapon="flash", special="rocketride", cost=2500,
         desc="Slow, armoured and very hard to kill. Flash Quad Launcher: four incendiary rockets that leave fire. "
              "Special: Nuke Ride - ride a nuke, steered with the mouse, into an enemy.",
         stats=dict(max_hp=50, armor=0.10, speed=-0.2)),
]

def starter_weapon(ch):
    """The first weapon a character starts with (David starts with two: `weapons`)."""
    return ch["weapons"][0] if "weapons" in ch else ch["weapon"]


SPECIALS = {
    "fan": dict(name="Fan the Hammer", cd=6.0),
    "slam": dict(name="Desk Slam", cd=7.0),
    "overclock": dict(name="Overclock", cd=12.0),
    "orbital": dict(name="Orbital Strike", cd=8.0),
    "bubble": dict(name="Bubble Shield", cd=11.0),
    "turret": dict(name="Turret", cd=14.0),
    "medstation": dict(name="Med Station", cd=14.0),
    "beam": dict(name="Piercing Beam", cd=7.0),
    "sunbathe": dict(name="Sunbathe", cd=16.0),
    "grenade": dict(name="Grenade", cd=5.0),
    "blink": dict(name="Blink Strike", cd=6.0),
    "rocketride": dict(name="Nuke Ride", cd=14.0),  # (id from when it was a rocket)
}

# --------------------------------------------------------------------------- items
# Stat keys: max_hp dmg firerate speed crit critdmg luck armor regen dash pierce bounce proj
#            homing mag shield shot_speed range gold block
ITEMS = {
    # common
    "energy": dict(name="Energy Drink", rarity="common", desc="+10% fire rate", stats=dict(firerate=0.10)),
    "teddy": dict(name="Teddy Bear", rarity="common", desc="10% chance to block damage", stats=dict(block=0.10)),
    "glasses": dict(name="Reading Glasses", rarity="common", desc="+7% crit chance", stats=dict(crit=0.07)),
    "sneakers": dict(name="Sneakers", rarity="common", desc="+14% move speed", stats=dict(speed=0.14)),
    "bandaid": dict(name="Band-Aid", rarity="common", desc="Heal 10 HP shortly after getting hurt (every 6 s at most)"),
    "ruler": dict(name="Steel Ruler", rarity="common", desc="+30% damage to enemies above 90% HP (half on bosses)"),
    "fireworks": dict(name="Firework Pack", rarity="common", desc="Levelling up or opening a chest launches homing fireworks"),
    "cinnamon": dict(name="Cinnamon Roll", rarity="common", desc="Kills drop small healing orbs",
                     icon="StreurPack1/Cinnamon Rolls"),
    "gum": dict(name="Gum Bomb", rarity="common", desc="9% chance on hit to stick a bomb (180% dmg)"),
    "pillow": dict(name="Nap Pillow", rarity="common", desc="Stand still to heal 4% HP/s"),
    "hallpass": dict(name="VIP Pass", rarity="common", desc="Kills grant 10 temporary barrier (max 40% HP)"),
    "hoodie": dict(name="Hoodie", rarity="common", desc="+20 slowly regenerating shield", stats=dict(shield=20)),
    "lighter": dict(name="Lighter Fluid", rarity="common", desc="Kills ignite nearby enemies"),
    "clip": dict(name="Extra Clip", rarity="common", desc="+30% magazine size", stats=dict(mag=0.3)),
    "calculator": dict(name="Calculator", rarity="common", desc="+8% damage", stats=dict(dmg=0.08)),
    "pencil": dict(name="Sharp Pencil", rarity="common", desc="Bullets pierce +1 enemy", stats=dict(pierce=1)),
    "granola": dict(name="Granola Bar", rarity="common", desc="+20 max HP", stats=dict(max_hp=20)),
    "rubberband": dict(name="Rubber Band", rarity="common", desc="+20% shot speed and range",
                       stats=dict(shot_speed=0.2, range=0.2)),
    "eraser": dict(name="Eraser", rarity="common", desc="Kills wipe out enemy bullets close to the enemy"),
    "thermos": dict(name="Thermos", rarity="common", desc="+15 max HP. Heal 3 HP when you walk into a new room",
                    stats=dict(max_hp=15)),
    "highlighter": dict(name="Highlighter", rarity="common",
                        desc="Hits mark enemies for 3s: marked enemies take 8% more damage from everyone"),
    "stapler": dict(name="Stapler", rarity="common", desc="8% chance on hit to staple an enemy in place (not bosses)"),
    # uncommon
    "charger": dict(name="Phone Charger", rarity="uncommon", desc="25% chance on hit: chain lightning"),
    "planes": dict(name="Paper Planes", rarity="uncommon", desc="8% chance on hit: homing missile (200%)"),
    "caffeine": dict(name="Caffeine Pills", rarity="uncommon", desc="+5% crit. Crits boost fire rate briefly",
                     stats=dict(crit=0.05)),
    "stinkbomb": dict(name="Stink Bomb", rarity="uncommon", desc="Enemies explode on death"),
    "trampoline": dict(name="Trampoline", rarity="uncommon", desc="+1 dash charge", stats=dict(dash=1)),
    "badge": dict(name="Sheriff Badge", rarity="uncommon", desc="+5% crit. Crits heal 3 HP",
                  stats=dict(crit=0.05)),
    "juicebox": dict(name="Juice Box", rarity="uncommon", desc="30% of hits heal 1 HP"),
    "copier": dict(name="Photocopier", rarity="uncommon", desc="+1 projectile", stats=dict(proj=1)),
    "bouncy": dict(name="Bouncy Ball", rarity="uncommon", desc="Bullets bounce off walls +2",
                   stats=dict(bounce=2)),
    "magnet": dict(name="Fridge Magnet", rarity="uncommon", desc="Bullets home in on enemies",
                   stats=dict(homing=1.0)),
    "backpack": dict(name="Backpack", rarity="uncommon", desc="+1 gun slot, +50% ammo, +30% mag",
                     stats=dict(mag=0.3), icon="StreurPack1/Backpack"),
    "piggy": dict(name="Piggy Bank", rarity="uncommon", desc="+35% gold", stats=dict(gold=0.35)),
    "icepack": dict(name="Ice Pack", rarity="uncommon", desc="15% chance on hit to chill enemies"),
    "lunchbox": dict(name="Lunchbox", rarity="uncommon", desc="Clearing a room: 25% chance to drop a heart"),
    "metronome": dict(name="Metronome", rarity="uncommon",
                      desc="Keep firing: fire rate builds up to +15% over 3s (resets when you stop)"),
    "fidget": dict(name="Fidget Spinner", rarity="uncommon", desc="Dashing fires a ring of 8 bullets"),
    "umbrella": dict(name="Umbrella", rarity="uncommon", desc="Blocks the first hit you take in every room"),
    # legendary
    "sock": dict(name="Lucky Sock", rarity="legendary", desc="+1 luck: every chance effect is 50% likelier",
                 stats=dict(luck=1)),
    "volcano": dict(name="Volcano Kit", rarity="legendary", desc="All bullets explode"),
    "compass": dict(name="Compass Set", rarity="legendary", desc="Kills fire 3 homing needles"),
    "spare": dict(name="Spare Suit", rarity="legendary", desc="Revive once with full HP (consumed)"),
    "detention": dict(name="Encore Ticket", rarity="legendary", desc="Killing elites resets all cooldowns"),
    "d20": dict(name="Lucky D20", rarity="legendary", desc="+1 projectile, +1 luck, +8% damage",
                stats=dict(proj=1, luck=1, dmg=0.08)),
    "laserpointer": dict(name="Laser Pointer", rarity="legendary", desc="+2 pierce, +10% dmg, +40% shot speed",
                         stats=dict(pierce=2, dmg=0.1, shot_speed=0.4)),
    "goldcalc": dict(name="Golden Calculator", rarity="legendary", desc="+15% damage, +25% crit damage",
                     stats=dict(dmg=0.15, critdmg=0.25)),
    "sash": dict(name="Champion's Sash", rarity="legendary",
                 desc="+8% damage, +8% fire rate, +5% crit, +10 max HP",
                 stats=dict(dmg=0.08, firerate=0.08, crit=0.05, max_hp=10)),
    "timeout": dict(name="Time-Out Card", rarity="legendary",
                    desc="Once per floor: a hit that would take you down instead freezes every enemy for 3s and leaves you at 30% HP"),
    # boss items
    "tie": dict(name="Marcel's Tie", rarity="boss", desc="+30 max HP, take 8% less damage",
                stats=dict(max_hp=30, armor=0.08)),
    "mustache": dict(name="Mustache of Power", rarity="boss", desc="+1 projectile, +8% fire rate",
                     stats=dict(proj=1, firerate=0.08)),
    "essheart": dict(name="Essence Heart", rarity="boss", desc="Heal 10% HP on room clear, +1 regen",
                     stats=dict(regen=1.0)),
    "suit": dict(name="Ali's Suit", rarity="boss", desc="+20% speed, +1 dash", stats=dict(speed=0.2, dash=1)),
    "bluepaint": dict(name="Blue Face Paint", rarity="boss", desc="Bullets always chill, +8% dmg",
                      stats=dict(dmg=0.08)),
    "goldtooth": dict(name="Gold Tooth", rarity="boss", desc="+1% damage per 20 gold (max +25%)"),
    "blossom": dict(name="Blossom", rarity="boss", desc="TO MAKE THINGS EVEN. +1 dash, longer floaty dashes",
                    stats=dict(dash=1), icon="Celestial/Portrait"),
    "deck": dict(name="Dealer's Deck", rarity="boss", desc="+10% crit. Crits chain to a nearby foe",
                 stats=dict(crit=0.10)),
    # quest upgrades: only from Greater quests (game/quests.py), never in a draw, shop or chest
    "qshirt": dict(name="Quest Giver's Shirt", rarity="quest", desc="+8% damage, +8% fire rate, +15 max HP",
                   stats=dict(dmg=0.08, firerate=0.08, max_hp=15)),
    "qstandard": dict(name="Battle Standard", rarity="quest",
                      desc="After a room is cleared, everyone gets +15% fire rate for 10 s"),
    "qbarrels": dict(name="Twin Barrels", rarity="quest", desc="+1 projectile", stats=dict(proj=1)),
    "qunbreak": dict(name="Unbreakable", rarity="quest", desc="Take 10% less damage, +1 hit shield in every boss fight",
                     stats=dict(armor=0.10)),
    "qledger": dict(name="Golden Ledger", rarity="quest", desc="One item in each floor's first shop is free"),
    "qmaster": dict(name="Quest Master", rarity="quest", desc="Later quests need 25% less and pay 25% more"),
    "qtrophy": dict(name="Hunter's Trophy", rarity="quest", desc="+20% damage to elites and bosses"),
    "qmedal": dict(name="Medal of Valor", rarity="quest", desc="+1 blank per floor, +15 max HP",
                   stats=dict(max_hp=15)),
    "qboots": dict(name="Veteran's Boots", rarity="quest", desc="+12% speed, can't be chilled",
                   stats=dict(speed=0.12)),
    "qovertime": dict(name="Overtime", rarity="quest", desc="+1 dash, dashes recharge 20% faster",
                      stats=dict(dash=1)),
    "qmap": dict(name="Pathfinder's Map", rarity="quest", desc="Each new floor's map is revealed, +10% speed",
                 stats=dict(speed=0.10)),
}

ACTIVES = {
    "alarm": dict(name="Fire Alarm", rarity="active", cd=40, desc="Q: 250% damage to all enemies, stun"),
    "sicknote": dict(name="Vanishing Act", rarity="active", cd=35, desc="Q: invulnerable + fast for 3s"),
    "shredder": dict(name="Paper Shredder", rarity="active", cd=22, desc="Q: 3 waves of 30 bullets"),
    "lunch": dict(name="Pocket Money", rarity="active", cd=55, desc="Q: heal 40% HP"),
    "bell": dict(name="Last Call Bell", rarity="active", cd=30, desc="Q: enemy bullets turn into coins"),
    "megaphone": dict(name="Megaphone", rarity="active", cd=16, desc="Q: blast cone, 200% damage"),
    "drill": dict(name="Fire Drill", rarity="active", cd=28, desc="Q: a ring of fire where you stand (5s)"),
    "reading": dict(name="Stare Down", rarity="active", cd=32,
                    desc="Q: the 4 nearest enemies freeze for 4s (bosses 1s)"),
    "cutout": dict(name="Cardboard Cutout", rarity="active", cd=24,
                   desc="Q: a cardboard you that enemies go after; it bursts after 4s"),
    "projector": dict(name="Slide Projector", rarity="active", cd=30, desc="Q: a turret that shoots for 8s"),
    "espresso": dict(name="Double Espresso", rarity="active", cd=34, desc="Q: +50% fire rate and +25% speed for 6s"),
    "groupwork": dict(name="Team Huddle", rarity="active", cd=30,
                      desc="Q: you and teammates near you block the next hit"),
    "lostfound": dict(name="Lost & Found", rarity="active", cd=45,
                      desc="Q: every pickup in the room flies to you, plus some coins"),
    "fieldtrip": dict(name="Quick Step", rarity="active", cd=12, desc="Q: blink toward the cursor (a short hop)"),
    "recess": dict(name="Slow Dance", rarity="active", cd=30, desc="Q: enemy bullets move at half speed for 5s"),
    "squadron": dict(name="Paper Squadron", rarity="active", cd=26, desc="Q: 8 homing paper planes"),
}

# --------------------------------------------------------------------------- synergies
# Two items that work together: holding both turns this on (stats are added; the others are checked where they act)
SYNERGIES = [
    dict(id="sugar_rush", name="Sugar Rush", items=("energy", "caffeine"), desc="+8% fire rate",
         stats=dict(firerate=0.08)),
    dict(id="track_star", name="Track Star", items=("sneakers", "trampoline"), desc="+8% speed, +1 dash",
         stats=dict(speed=0.08, dash=1)),
    dict(id="bedtime", name="Bedtime Story", items=("teddy", "pillow"), desc="+8% block, +0.5 HP/s regen",
         stats=dict(block=0.08, regen=0.5)),
    dict(id="olympiad", name="Number Cruncher", items=("calculator", "goldcalc"),
         desc="+8% damage, +15% crit damage", stats=dict(dmg=0.08, critdmg=0.15)),
    dict(id="prefect", name="Eagle Eye", items=("glasses", "badge"), desc="+5% crit chance", stats=dict(crit=0.05)),
    dict(id="layers", name="Layered Up", items=("hoodie", "hallpass"), desc="+20 shield", stats=dict(shield=20)),
    dict(id="copy_that", name="Copy That", items=("copier", "mustache"), desc="+1 projectile", stats=dict(proj=1)),
    dict(id="ricochet", name="Trick Shot", items=("bouncy", "pencil"), desc="+1 bounce, +1 pierce",
         stats=dict(bounce=1, pierce=1)),
    dict(id="deep_freeze", name="Deep Freeze", items=("icepack", "bluepaint"),
         desc="Chilled enemies take 15% more damage"),
    dict(id="chemistry", name="Big Bang", items=("gum", "stinkbomb"), desc="Your explosions are 40% bigger"),
    dict(id="wildfire", name="Wildfire", items=("lighter", "volcano"), desc="Your explosions set enemies on fire"),
    dict(id="snack_time", name="Snack Time", items=("cinnamon", "juicebox"), desc="Healing orbs heal twice as much"),
    dict(id="interest", name="Compound Interest", items=("piggy", "goldtooth"),
         desc="Gold Tooth goes up to +40% damage"),
    dict(id="study_group", name="Marked Men", items=("highlighter", "glasses"),
         desc="Marks last 6s and add 12% instead of 8%"),
    dict(id="packed_lunch", name="Packed Lunch", items=("lunchbox", "thermos"),
         desc="Room clears drop a heart half the time; new rooms heal 6 HP"),
    dict(id="spin_class", name="Spin Class", items=("fidget", "sneakers"), desc="Your dash ring fires twice"),
    dict(id="in_rhythm", name="In Rhythm", items=("metronome", "energy"), desc="The Metronome builds up to +25%"),
    dict(id="rainy_day", name="Rainy Day", items=("umbrella", "teddy"),
         desc="The Umbrella blocks the first two hits in a room"),
]
SYN_BY_ID = {s["id"]: s for s in SYNERGIES}


def synergies_for(items):
    """The synergies these items turn on (items: a dict or list of item ids)."""
    return [s for s in SYNERGIES if all(i in items for i in s["items"])]

ITEM_POOLS = {
    r: [k for k, v in ITEMS.items() if v["rarity"] == r and k != "blossom"]
    for r in ("common", "uncommon", "legendary", "boss")
}

# --------------------------------------------------------------------------- boons (gods)
GODS = {
    "inferno": dict(name="Demon", title="Lord of Inferno", sprite="Pack1/Demon", color=(255, 90, 40)),
    "frost": dict(name="Blue David", title="the Frostbitten", sprite="DPack1/Blue David", color=(120, 200, 255)),
    "grace": dict(name="Angel Streur", title="Saint of Grace", sprite="StreurPack1/Angel Streur",
                  color=(255, 240, 170)),
    "midas": dict(name="Golden David", title="the Gilded", sprite="DPack1/Golden David", color=(255, 200, 40)),
    "bulwark": dict(name="The Knight", title="Bulwark Eternal", sprite="DPack1/Knight", color=(190, 195, 215)),
    "chaos": dict(name="The Jester", title="Herald of Chaos", sprite="Pack2/Jester", color=(200, 90, 255)),
}

# slot: attack / dash / special / passive.  v = base value scaled by rarity.
BOONS = {
    "inf_attack": dict(god="inferno", slot="attack", name="Hellfire Rounds", v=6,
                       desc="Your shots set enemies on fire: they burn for {v} damage a second for 3 seconds"),
    "inf_dash": dict(god="inferno", slot="dash", name="Scorched Path", v=30, desc="Dashing leaves a trail of fire that burns enemies for {v} damage a second"),
    "inf_fury": dict(god="inferno", slot="passive", name="Fury", v=5, desc="You deal {v}% more damage with everything"),
    "inf_combust": dict(god="inferno", slot="passive", name="Combustion", v=30,
                        desc="Enemies that die while burning explode, dealing {v} damage around them"),
    "inf_kindling": dict(god="inferno", slot="passive", name="Kindling", v=8,
                         desc="You deal {v}% more damage to enemies that are on fire"),
    "inf_special": dict(god="inferno", slot="special", name="Infernal Special", v=25,
                        desc="Your special ability deals {v}% more damage and sets enemies on fire"),
    "fr_attack": dict(god="frost", slot="attack", name="Frostbite Rounds", v=10,
                      desc="Your shots chill enemies (they slow down), and you deal {v}% more damage to chilled enemies"),
    "fr_dash": dict(god="frost", slot="dash", name="Cold Snap", v=25, desc="When a dash ends, a burst of frost chills the enemies around you and deals {v} damage"),
    "fr_perma": dict(god="frost", slot="passive", name="Permafrost", v=8, desc="Enemy bullets fly {v}% slower"),
    "fr_shatter": dict(god="frost", slot="passive", name="Shatter", v=4,
                       desc="Chilled enemies burst into {v} icicles when they die, hitting the enemies around them"),
    "fr_ward": dict(god="frost", slot="passive", name="Glacial Ward", v=12, desc="+{v} max HP"),
    "fr_brittle": dict(god="frost", slot="passive", name="Brittle", v=10,
                       desc="Your hits on chilled enemies have an extra {v}% chance to be critical hits (double damage)"),
    "gr_attack": dict(god="grace", slot="attack", name="Blessed Rounds", v=8, desc="Each hit has a {v}% chance to heal you for 2 HP"),
    "gr_regen": dict(god="grace", slot="passive", name="Sanctuary", v=0.4, desc="Heal {v} HP every second, all the time"),
    "gr_dash": dict(god="grace", slot="dash", name="Halo Dash", v=6, desc="Each dash gives you {v} barrier: extra HP that takes damage first and fades after a few seconds"),
    "gr_mercy": dict(god="grace", slot="passive", name="Mercy", v=6, desc="Heal {v}% of your max HP every time you clear a room"),
    "gr_halo": dict(god="grace", slot="passive", name="Halo", v=20, desc="All your healing is {v}% stronger"),
    "gr_defy": dict(god="grace", slot="passive", name="Second Wind", v=25,
                    desc="An extra life: the next time you would go down, you get back up with {v}% HP", unique=True),
    "md_attack": dict(god="midas", slot="attack", name="Golden Rounds", v=6,
                      desc="Your hits have a {v}% chance to drop a coin, and every 40 gold you carry adds +1% damage (up to +15%)"),
    "md_dash": dict(god="midas", slot="dash", name="Gilded Dash", v=35, desc="Dashing drops a coin bomb that explodes a moment later for {v} damage"),
    "md_interest": dict(god="midas", slot="passive", name="Compound Interest", v=5,
                        desc="After each room you clear, you get {v}% of the gold you carry as interest"),
    "md_bribe": dict(god="midas", slot="passive", name="Bribery", v=12, desc="Everything in shops costs {v}% less"),
    "md_jackpot": dict(god="midas", slot="passive", name="Jackpot", v=4, desc="+{v}% chance for your hits to be critical hits (double damage)"),
    "md_lucky": dict(god="midas", slot="passive", name="Lucky Coin", v=15, desc="Coins have a {v}% chance to be worth double"),
    "bw_attack": dict(god="bulwark", slot="attack", name="Shield Rounds", v=5,
                      desc="Your shots go through one extra enemy, push enemies back and deal {v}% more damage"),
    "bw_dash": dict(god="bulwark", slot="dash", name="Iron Dash", v=90, desc="Dashing wipes out the enemy bullets close to you (within {v} px)"),
    "bw_plate": dict(god="bulwark", slot="passive", name="Plate Armor", v=5, desc="You take {v}% less damage from every hit"),
    "bw_thorns": dict(god="bulwark", slot="passive", name="Thorns", v=8, desc="When you get hit, you fire {v} bullets in every direction"),
    "bw_fortify": dict(god="bulwark", slot="passive", name="Fortify", v=15, desc="+{v} shield: it takes damage before your HP and refills after 5 seconds without getting hit"),
    "bw_stand": dict(god="bulwark", slot="passive", name="Last Stand", v=15,
                     desc="While you are below 30% HP, you take {v}% less damage"),
    "ch_attack": dict(god="chaos", slot="attack", name="Wild Rounds", v=20, desc="Each hit has a {v}% chance to split into 3 smaller bullets that fly off"),
    "ch_dash": dict(god="chaos", slot="dash", name="Prank Dash", v=45, desc="Dashing leaves a decoy of you that enemies chase; 3 seconds later it explodes for {v} damage"),
    "ch_cards": dict(god="chaos", slot="passive", name="Card Trick", v=4, desc="Fire 1 extra bullet with every shot (only the first time you take this), and fire {v}% faster"),
    "ch_luck": dict(god="chaos", slot="passive", name="Lucky Break", v=10, desc="+1 luck: chance effects happen more often (only the first time you take this). +{v}% gold"),
    "ch_mayhem": dict(god="chaos", slot="passive", name="Mayhem", v=7, desc="You fire {v}% faster"),
    "ch_theory": dict(god="chaos", slot="passive", name="Chaos Theory", v=15, desc="Your bullets bounce off walls one more time (only the first time you take this) and fly {v}% faster"),
}

# --------------------------------------------------------------------------- enemies
# behaviour, hp, speed, contact dmg, bullet dmg, height, cost (spawn budget), gold
E = lambda **k: k  # noqa: E731
ENEMIES = {
    # Floor 1 - The Classroom
    "default": E(sprite="Pack1/Default", name="Default Kid", ai="lunger", hp=30, speed=105, dmg=10, height=54, cost=1),
    "gangsta": E(sprite="Pack1/Gangsta", name="Gangsta", ai="driveby", hp=34, speed=80, dmg=10, height=54, cost=2),
    "gentleman": E(sprite="Pack1/Gentleman", name="Gentleman", ai="sniper", hp=30, speed=70, dmg=14, height=54, cost=3),
    "idkbro": E(sprite="Pack1/Idk bro", name="Idk Bro", ai="wanderer", hp=32, speed=70, dmg=10, height=50, cost=2),
    "kawaii": E(sprite="Pack1/Kawaii", name="Kawaii", ai="hearts", hp=36, speed=70, dmg=9, height=56, cost=3),
    "nerd": E(sprite="Pack1/Nerd", name="Nerd", ai="homework", hp=28, speed=80, dmg=10, height=54, cost=2),
    "santa": E(sprite="Pack1/Santa", name="Santa", ai="coal", hp=55, speed=55, dmg=10, height=58, cost=4),
    "skibidi": E(sprite="Pack1/Skibidi", name="Skibidi", ai="pinball", hp=45, speed=90, dmg=14, height=58, cost=3),
    "egg": E(sprite="Pack2/Egg", name="Egg", ai="egg", hp=50, speed=80, dmg=10, height=56, cost=3),
    "foggy": E(sprite="Pack2/Foggy", name="Foggy", ai="ghost", hp=34, speed=95, dmg=10, height=54, cost=2),
    "green": E(sprite="Pack2/Green", name="Green Kid", ai="poisoner", hp=40, speed=95, dmg=10, height=54, cost=2),
    "watching": E(sprite="Pack2/I'm watching you", name="Watcher", ai="stalker", hp=34, speed=0, dmg=10,
                  height=54, cost=3),
    "invert": E(sprite="Pack2/Invert", name="Invert", ai="boomerang", hp=38, speed=60, dmg=9, height=54, cost=3),
    "jason": E(sprite="Pack2/Jason", name="Jason", ai="slasher", hp=42, speed=150, dmg=14, height=58, cost=3),
    "meow": E(sprite="Pack2/Meow meow", name="Meow Meow", ai="jumper", hp=40, speed=0, dmg=12, height=56, cost=3),
    "pirate": E(sprite="Pack2/Pirate", name="Pirate", ai="cannon", hp=40, speed=75, dmg=11, height=58, cost=3),
    "princess": E(sprite="Pack2/Pretty pretty princess", name="Princess", ai="healer", hp=36, speed=80, dmg=8,
                  height=58, cost=3),
    "purple": E(sprite="Pack2/Purple Princess", name="Purple Princess", ai="decree", hp=40, speed=65, dmg=9,
                height=58, cost=3),
    "triplet": E(sprite="Pack2/Triple T", name="Triple T", ai="brute", hp=110, speed=60, dmg=18, height=64, cost=4),
    "villager": E(sprite="Pack2/Villager", name="Villager", ai="trader", hp=30, speed=60, dmg=9, height=54, cost=1,
                  gold=3),
    "yuhaned": E(sprite="Pack2/Yuhan edition", name="Yuhan Edition", ai="turret", hp=60, speed=0, dmg=9, height=58,
                 cost=4),
    # Floor 2 - David's Domain
    "davides": E(sprite="DPack1/David van Es", name="David", ai="leader", hp=55, speed=115, dmg=12, height=60, cost=2),
    "esvandavid": E(sprite="DPack1/Es van David", name="Es van David", ai="mirror", hp=50, speed=150, dmg=11,
                    height=60, cost=3),
    "sonion": E(sprite="DPack1/Sonion", name="Sonion", ai="onion", hp=70, speed=90, dmg=12, height=60, cost=3),
    "catboy": E(sprite="DPack1/Super kawaii catboy", name="Kawaii Catboy", ai="zoomies", hp=55, speed=0, dmg=13,
                height=60, cost=3),
    "zwarte": E(sprite="DPack1/Zwarte Daaf", name="Zwarte Daaf", ai="bomber", hp=40, speed=165, dmg=25, height=60,
                cost=2),
    "dmario": E(sprite="Random shit/David Mario", name="David Mario", ai="plumber", hp=60, speed=0, dmg=13,
                height=62, cost=3),
    # Floor 3 - Streur Syndicate
    "streur": E(sprite="StreurPack1/Angela Streur", name="Streur", ai="teacher", hp=60, speed=90, dmg=13, height=62,
                cost=2),
    "backpack": E(sprite="StreurPack1/Backpack", name="Backpack Streur", ai="summoner", hp=85, speed=60, dmg=12,
                  height=62, cost=4),
    "bluestreur": E(sprite="StreurPack1/Blue Streur", name="Blue Streur", ai="icepatch", hp=65, speed=80, dmg=12,
                    height=62, cost=3),
    "cinnamon": E(sprite="StreurPack1/Cinnamon Rolls", name="Cinnamon Streur", ai="baker", hp=60, speed=75, dmg=10,
                  height=62, cost=3),
    "elven": E(sprite="StreurPack1/Elven Streur", name="Elven Streur", ai="archer", hp=55, speed=80, dmg=18,
               height=62, cost=3),
    "greenstreur": E(sprite="StreurPack1/Green Streur", name="Green Streur", ai="toxic", hp=70, speed=105,
                     dmg=12, height=62, cost=2),
    "sack": E(sprite="StreurPack1/In the sack", name="Sack Streur", ai="burrow", hp=80, speed=0, dmg=15, height=62,
              cost=3),
    "lighthouse": E(sprite="StreurPack1/Lighthouse", name="Lighthouse", ai="beacon", hp=110, speed=0, dmg=11,
                    height=70, cost=4, cap=2),
    "pinkstreur": E(sprite="StreurPack1/Pink Streur", name="Pink Streur", ai="lovespiral", hp=65, speed=70, dmg=11,
                    height=62, cost=3),
    "ripped": E(sprite="StreurPack1/Ripped apart", name="Ripped Streur", ai="splitter", hp=85, speed=95, dmg=13,
                height=62, cost=3),
    "trash": E(sprite="StreurPack1/Trash Streur", name="Trash Streur", ai="garbage", hp=180, speed=65, dmg=22,
               height=70, cost=5, cap=2),
    "whitestreur": E(sprite="StreurPack1/White Streur", name="White Streur", ai="teleporter", hp=55, speed=0,
                     dmg=12, height=62, cost=3),
    # ---- The Void (NULLSCAPE). Heavy hitters; cap = most alive at once (per room, scales in co-op)
    "baby": dict(sprite="Void/Baby", name="Baby", ai="baby", hp=65, speed=0, dmg=28, height=66, cost=5, cap=3,
                 no_elite=True),
    "icbm": dict(sprite="Void/ICBM", name="ICBM", ai="icbm", hp=35, speed=0, dmg=0, height=80, cost=6, cap=2,
                 no_elite=True),
    "mart": dict(sprite="Void/Mart", name="Mart", ai="mart", hp=75, speed=150, dmg=26, height=62, cost=4, cap=3,
                 no_elite=True),
    "guardian": dict(sprite="Void/Guardian", name="Guardian", ai="guardian", hp=95, speed=0, dmg=0, height=80, cost=6,
                     cap=2, no_elite=True),
    # Voidbound variants: the same idea, better overall, and rarer (weight = how often they are rolled)
    "vbaby": dict(sprite="Void/VoidboundBaby", name="Voidbound Baby", ai="vbaby", hp=95, speed=0, dmg=34,
                  height=70, cost=8, cap=1, weight=0.25, no_elite=True),
    "vbicbm": dict(sprite="Void/VoidboundICBM", name="Voidbound ICBM", ai="vbicbm", hp=55, speed=0, dmg=0, height=90,
                   cost=9, cap=1, weight=0.25, no_elite=True),
    "vbguardian": dict(sprite="Void/VoidboundGuardian", name="Voidbound Guardian", ai="vbguardian", hp=130, speed=0,
                       dmg=0, height=84, cost=9, cap=1, weight=0.25, no_elite=True),
    # The Ball Room's enemies (game/ballroom_enemies.py): the Musical Gents, a band playing along with its Bach piece
    "drummer": dict(sprite="Musical/Drummer Thierry", name="Drummer Thierry", ai="mg_drums", hp=110, speed=0, dmg=14,
                    height=96, cost=8, cap=1, weight=0.8),
    "ballet": dict(sprite="Musical/Eastell Ballet", name="Eastell Ballet", ai="mg_ballet", hp=70, speed=165, dmg=18,
                   height=86, cost=6, cap=3),
    "harp": dict(sprite="Musical/Harpnoud van Breukelen", name="Harpnoud van Breukelen", ai="mg_harp", hp=80,
                 speed=105, dmg=14, height=90, cost=6, cap=2),
    "keyboard": dict(sprite="Musical/Keyboard van Es", name="Keyboard van Es", ai="mg_keys", hp=120, speed=0, dmg=24,
                     height=96, cost=9, cap=1, weight=0.7),
    "bass": dict(sprite="Musical/Mika Bass", name="Mika Bass", ai="mg_bass", hp=100, speed=85, dmg=22, height=96,
                 cost=8, cap=2, weight=0.8),
    "mozart": dict(sprite="Musical/Mozart Braas", name="Mozart Braas", ai="mg_mozart", hp=72, speed=100, dmg=16,
                   height=84, cost=7, cap=1, weight=0.6),
    "pianist": dict(sprite="Musical/Myles van der Pianist", name="Myles van der Pianist", ai="mg_pianist", hp=66,
                    speed=135, dmg=14, height=86, cost=6, cap=2),
    "trumpet": dict(sprite="Musical/Trumpeng", name="Trumpeng", ai="mg_trumpet", hp=64, speed=120, dmg=15, height=82,
                    cost=6, cap=2),
    # the Braas Infection (a global event: events.py) - they come with it and nowhere else
    "braas_ali": dict(sprite="Braas/Ali Braasileh", name="Ali Braasileh", ai="braas", hp=30, speed=150, dmg=10,
                      height=62, cost=1),
    "braas_arnoud": dict(sprite="Braas/Arnoud van Braas", name="Arnoud van Braas", ai="braas", hp=40, speed=135,
                         dmg=11, height=62, cost=1),
    "braas_david": dict(sprite="Braas/David van Braas", name="David van Braas", ai="braas", hp=36, speed=140, dmg=10,
                        height=62, cost=1),
    "braas_marcel": dict(sprite="Braas/Marcel van Braas", name="Marcel van Braas", ai="braas", hp=48, speed=125,
                         dmg=12, height=64, cost=1),
    "braas_mika": dict(sprite="Braas/Mika ten Brase", name="Mika ten Brase", ai="braas", hp=30, speed=155, dmg=9,
                       height=60, cost=1),
    "braas_myles": dict(sprite="Braas/Myles van der Braas", name="Myles van der Braas", ai="braas", hp=38, speed=140,
                        dmg=10, height=62, cost=1),
    "braas_thierry": dict(sprite="Braas/Thierry Petitbraas", name="Thierry Petitbraas", ai="braas", hp=26, speed=165,
                          dmg=9, height=56, cost=1),
    "braas_the": dict(sprite="Braas/The Braas", name="The Braas", ai="braas", hp=160, speed=115, dmg=16, height=88,
                      cost=3),
}

# The whole game is about twice as hard as it used to be: every enemy and boss (not The Celestial) gets this much
# more HP and damage, and rooms spawn this many more enemies.
HARDER = dict(hp=1.4, dmg=1.4, budget=1.2)
# ... but it builds up over the first floors instead of hitting from the very first room: on F1-1 it is HARDER_START,
# and it reaches HARDER after HARDER_RAMP subfloors (F3-1). From LATE_FROM on, enemy HP grows LATE_HP more per subfloor,
# so late enemies keep up with late builds (regular bosses too; not The Celestial or Ali's final).
HARDER_START = dict(hp=1.15, dmg=1.15, budget=1.0)
HARDER_RAMP = 6
LATE_FROM, LATE_HP = 8, 0.03  # was 0.05: late enemies were tanky but harmless
DMG_DEPTH = 0.45  # enemy damage grows (coef - 1) x this with depth (was 0.28; HP grows coef^HP_DEPTH)
# Enemy and boss HP grows coef ** HP_DEPTH with depth. Was 0.92; on the big-map floors builds grow slower (fewer items
# by each stage), so time to kill an average enemy climbed from ~1 s on F1 to ~3 s from F3 on and F4 boss fights ran
# 100-170 s (tools/balance.py, all characters, 2026-12-02). The Celestial and Ali's final keep 0.92.
HP_DEPTH = 0.55

# --------------------------------------------------------------------------- bosses
BOSSES = {
    "marcel": dict(name="Marcel van Ginkel", sprite="Everyoen/Marcel van Ginkel", hp=2200, height=136, dmg=16,
                   attacks=["bulldoze", "quake", "desk_toss", "roar", "rampage"], move="chase", subtitle="the bulldozer",
                   item="tie", speed=135),
    "mario": dict(name="Mario", sprite="Random shit/Mario", hp=620, height=110,
                  attacks=["stomp_chain", "fireball_bounce", "coin_rain"], move="hop", item="mustache", speed=120,
                  partner="davidmario"),
    "davidmario": dict(name="David Mario", sprite="Random shit/David Mario", hp=620, height=120,
                       attacks=["shell_kick", "pipe_warp", "ground_pound"], move="hop", item="mustache", speed=120),
    "ginkel": dict(name="David van Ginkel", sprite="DPack1/David van Ginkel", hp=1700, height=140,
                   attacks=["clone_army", "spiral_arms", "swap_dash", "david_wall"], move="orbit", subtitle="the twin master", item="essheart", speed=120),
    "shalileh": dict(name="Ali Shalileh", sprite="Everyoen/Ali Shalileh", hp=1950, height=150,
                     attacks=["briefcase", "stock_crash", "contract", "tie_whip"], move="kite", subtitle="the businessman", item="suit", speed=110),
    "maikel": dict(name="Maikel J. Braas", sprite="Everyoen/Maikel J. Braas", hp=2300, height=135,
                   attacks=["chalk_board", "pop_quiz", "chalk_spray", "summon_students"], move="stalk", subtitle="the lecturer", item="bluepaint", speed=100,
                   phase2=dict(name="Maikel-Blaas", sprite="Random shit/Maikel-Blaas",
                               attacks=["frost_rings", "cross_lasers", "pop_quiz", "chalk_board"])),
    "blaas": dict(name="Maikel-Blaas", sprite="Random shit/Maikel-Blaas", hp=2800, height=135,  # (was 2500)
                  attacks=["frost_rings", "glacier_wall", "cross_lasers", "snowball", "icicle_rain", "freeze_field"],
                  move="drift", subtitle="cold as ice", item="bluepaint", speed=125),  # (speed was 115)
    "arnoud": dict(name="Arnoud van Breukelen", sprite="Everyoen/Arnoud van Breukelen", hp=3800, height=150,
                   attacks=["board_meeting", "memo_storm", "executive_order", "hire"], move="hover", subtitle="the director", item="goldtooth",
                   speed=110),
    "golden": dict(name="Golden Arnoud", sprite="Random shit/Golden Arnoud", hp=3900, height=170,
                   attacks=["coin_shower", "gold_bars", "midas_touch", "jackpot"], move="hover", subtitle="the gilded",
                   item="goldtooth", speed=105, final=True),
    "mikamaid": dict(name="Mika Maid", sprite="Random shit/Mika Maid", hp=3200, height=142, dmg=19,
                     attacks=["tea_service", "feather_duster", "mop_sweep", "nya_pounce", "serving_trays"],
                     move="sweep", subtitle="tea is served", item="essheart", speed=145),
    "vanmeow": dict(name="David van Meow", sprite="Random shit/David van Meow", hp=1500, height=112, dmg=14,  # was 1650 / 15
                    attacks=["yarn_ball", "zoomies", "hairball", "laser_dot", "scratch"], move="prowl",
                    subtitle="nine lives", item="suit", speed=140),
    # the Blackout's (a rare global event: events.py) - on no floor's list
    # a stalker, not a boss fight: no bar, no name cards, no weak stage, and very hard (events.py, boss_moves.mv_creep)
    "shadow": dict(name="Shadow Ginkel", sprite="Random shit/Shadow Ginkel", hp=5200, height=175, dmg=32,
                   attacks=["shadow_step", "creeping_dark", "grasp", "eye_beams"], move="creep",
                   subtitle="he found you", item="essheart", speed=125, event=True, silent=True,
                   rage={1: 1.7, 2: 2.0, 3: 2.4}),
    "kebab": dict(name="Kebab Glup", sprite="Random shit/Kebab Glup", hp=2000, height=140, dmg=15,
                  attacks=["doner_spin", "burrito_bomb", "party_popper", "skewer_throw", "big_bite"],
                  move="waddle", subtitle="party animal", item="essheart", speed=120),
    "blossom": dict(name="Thierry Blossom", sprite="Random shit/Thierry Blossom", hp=3600, height=150, dmg=19,
                    attacks=["petal_storm", "pollen", "thorn_vines", "bloom", "lounger_slide", "sunbathe",
                             "house_swing"],
                    weights=dict(house_swing=2.5),  # HOUSE CALL: ~1 attack in 5 (was 1 in 9)
                    move="bask", subtitle="in full bloom", item="essheart", speed=125),  # (was 3000 HP / 17 dmg / 115)
    "dealer": dict(name="Blackjack Dealer", sprite="Random shit/Blackjack Dealer", hp=2200, height=140, dmg=16,
                   attacks=["cards", "hit_or_stand", "roulette", "bust"], move="blink", subtitle="the house always wins", item="deck", speed=125),
}

# Every regular boss has one weak stage: its own `trigger` attack ends with it in trouble, and for `secs` seconds it
# shows `word` and takes full damage (guarded it takes 60%, see run.GUARD_MULT). The Celestial has her beacons instead;
# Ali's final has his own (game/finalboss.py).
for _bid, (_trig, _secs, _word) in {
        "marcel": ("bulldoze", 4, "DAZED!"), "mario": ("stomp_chain", 3.5, "DIZZY!"),
        "davidmario": ("ground_pound", 4, "STUCK!"), "ginkel": ("spiral_arms", 4, "DIZZY!"),
        "shalileh": ("stock_crash", 4, "SHOCKED!"), "maikel": ("pop_quiz", 4, "GRADING..."),
        "blaas": ("freeze_field", 4, "FROZEN!"), "arnoud": ("memo_storm", 4, "BURIED!"),
        "golden": ("jackpot", 3.5, "COUNTING..."), "mikamaid": ("mop_sweep", 4.5, "SLIPPED!"),
        "vanmeow": ("zoomies", 4, "CAT NAP"), "dealer": ("bust", 4, "BUST!"),
        "blossom": ("sunbathe", 4, "DOZED OFF!"), "kebab": ("big_bite", 4, "FOOD COMA!")}.items():
    BOSSES[_bid]["weak"] = dict(trigger=_trig, secs=_secs, word=_word)

# --------------------------------------------------------------------------- floors
FLOORS = [
    dict(name="The Classroom", music="floor0", rooms=9, floor=(58, 52, 70), floor2=(64, 58, 78), wall=(96, 70, 60),
         enemies=["default", "gangsta", "gentleman", "idkbro", "kawaii", "nerd", "santa", "skibidi", "egg",
                  "foggy", "green", "watching", "invert", "jason", "meow", "pirate", "princess", "purple",
                  "triplet", "villager", "yuhaned"],
         bosses=["marcel", "mario"]),
    dict(name="David's Domain", music="floor1", rooms=11, floor=(44, 56, 66), floor2=(50, 63, 74), wall=(60, 80, 110),
         enemies=["davides", "esvandavid", "sonion", "catboy", "zwarte", "dmario", "jason", "triplet", "skibidi",
                  "yuhaned", "princess", "gentleman"],
         bosses=["ginkel", "shalileh", "blaas", "vanmeow", "kebab"]),
    # cost_mult: its enemies are the tankiest for their price, so a room buys fewer of them
    dict(name="Streur Syndicate", music="floor2", rooms=13, cost_mult=1.3, floor=(62, 44, 52), floor2=(70, 50, 58), wall=(120, 70, 90),
         enemies=["streur", "backpack", "bluestreur", "cinnamon", "elven", "greenstreur", "sack", "lighthouse",
                  "pinkstreur", "ripped", "trash", "whitestreur", "zwarte"],
         bosses=["maikel", "arnoud", "mikamaid", "blossom"]),
    # Floor 4: Vault guards end subs 1-2 (VAULT_GUARDS), Golden Arnoud ends sub 3.
    # cost_mult: it borrows Streur Syndicate's tankiest enemies (Trash Streur, Lighthouse), so a room buys a few less
    # ... made a harder floor: fuller rooms (cost_mult was 1.25), regular enemies hit x1.25 and have x1.1 HP (mob_hp / mob_dmg: bosses unchanged), more elites on top of depth
    dict(name="The Golden Vault", style="vault", cost_mult=1.05, mob_hp=1.1, mob_dmg=1.25, elite_bonus=0.08,
         music="floor3", rooms=13, floor=(70, 60, 36), floor2=(78, 67, 40), wall=(150, 120, 50),
         enemies=["trash", "lighthouse", "esvandavid", "catboy", "zwarte", "elven", "bluestreur", "backpack",
                  "sonion", "triplet", "yuhaned", "jason", "ripped", "whitestreur", "gentleman", "skibidi"],
         bosses=["golden"]),
    # Floor 5, the last: inspired by NULLSCAPE. Subs 1-2 end in pylon survival rooms, sub 3 is THE CELESTIAL
    # (game/celestial.py); then Ali Shalileh. Its "bosses" list is unused.
    # cost_mult: its enemies cost twice the usual, so rooms were half empty; this fills them like other floors
    dict(name="The Void", music="void", rooms=12, style="void", cost_mult=0.5, mob_hp=1.1, mob_dmg=1.3, elite_bonus=0.08,
         floor=(16, 8, 26), floor2=(22, 12, 34), wall=(10, 4, 18),
         enemies=["baby", "icbm", "mart", "guardian", "vbaby", "vbicbm", "vbguardian"],  # NULLSCAPE's enemies (+ Operator, a per-player event) (game/void_enemies.py); more to come
         bosses=["arnoud", "maikel", "blaas"]),
    # Floor 6, the last and hardest: Ali Shalileh's ballroom (Bach is his favourite). Subs 1-2 end in a tough boss,
    # sub 3's boss door opens onto THE FINAL ENCOUNTER with Ali. hard_hp/hard_dmg = extra on top of depth scaling.
    # Its enemies are its own (game/ballroom_enemies.py).
    dict(name="The Ball Room", style="ballroom", music="ballroom", rooms=13, floor=(222, 210, 186),
         # cost_mult: its musicians cost 6-9 each, so rooms were thin and they rarely got a note in; more of them,
         # each hitting a little softer (hard_dmg was 1.3): the danger comes from how many, not from single hits
         # ... made harder: fuller rooms (cost_mult was 0.55), musicians x1.15 HP (mob_hp, bosses unchanged), more elites
         floor2=(34, 28, 30), wall=(64, 30, 18), hard_hp=1.1, hard_dmg=1.15, elite_bonus=0.12, cost_mult=0.47,
         mob_hp=1.15,
         room_cap=0.6,  # ... but every musician fills the screen with notes: rooms hold 60% as many (paying the same)
         enemies=["drummer", "ballet", "harp", "keyboard", "bass", "mozart", "pianist", "trumpet"],
         bosses=["golden", "dealer", "blaas", "arnoud", "mikamaid"]),
]

SUBFLOORS = 3  # every floor has 3 subfloors, each ending in a boss
VAULT_GUARDS = ["arnoud", "maikel", "blaas", "shalileh", "ginkel", "marcel", "vanmeow", "mikamaid"]  # Golden Vault subs 1-2

ELITES = {
    "blazing": dict(name="Blazing", color=(255, 90, 40)),
    "glacial": dict(name="Glacial", color=(140, 220, 255)),
    "overloading": dict(name="Overloading", color=(120, 160, 255)),
    "malachite": dict(name="Malachite", color=(70, 200, 120)),
    "gilded": dict(name="Gilded", color=(255, 210, 60)),
    "swift": dict(name="Swift", color=(120, 255, 225)),   # moves and acts 30% faster
    "brood": dict(name="Brood", color=(215, 125, 255)),   # splits in two small ones when it dies
}

DIFFICULTIES = [
    dict(name="Easy", mult=0.75, desc="Relaxed. Difficulty ramps slowly."),
    dict(name="Medium", mult=1.0, desc="The intended experience."),
    dict(name="Hard", mult=1.45, desc="Enemies scale fast. Bring snacks."),
    dict(name="D Mode", mult=2.0, desc="Everything scales brutally. No mercy, no excuses."),
]

DIFF_LABELS = [(1.0, "CHILL", (120, 220, 140)), (1.6, "WARM", (190, 220, 100)), (2.2, "SPICY", (240, 200, 80)),
               (2.9, "HOT", (250, 150, 60)), (3.7, "SCORCHING", (250, 100, 60)), (4.6, "INFERNO", (240, 60, 70)),
               (5.8, "MELTDOWN", (210, 50, 140)), (7.2, "UNHINGED", (160, 60, 220)),
               (9.0, "ALLES OR NOTHING", (255, 255, 255))]

# --------------------------------------------------------------------------- levels
# Items come from levelling up: every kill gives XP (the enemy's spawn cost; elites x XP_ELITE, minions x XP_MINION),
# and every level lets you pick one of LEVEL_CHOICES items. Each level needs XP_GROWTH times the XP of the last.
# Big moments give a share of the current level instead (XP_SHARE), so they stay worth it at any level.
XP_BASE, XP_GROWTH = 40, 1.08
XP_GAIN = 1.1  # every XP gain (kills, bosses, pickups) x this
XP_SOLO = 1.25  # ... and x this more when playing alone
GOLD_GAIN = 0.55  # every coin picked up is worth this much (gold came too easily); fractions carry over. v0.23: was 0.7
# Essence (kept between runs), per player. v0.23: about a third less over a run (was floor 5, boss 10 + 5/floor,
# final 60, win 50, essence room 4-7, elite drop 35%, event 6, pylon 4)
ESSENCE_ROOM = 1            # every cleared room
ESSENCE_FLOOR = 3           # every floor left
ESSENCE_BOSS = (6, 3)       # a boss: 6 + 3 per floor
ESSENCE_FINAL = 40          # the final boss
ESSENCE_WIN = 30            # banked on top for winning the run
ESSENCE_ROOM_REWARD = (2, 4)  # an essence room's enemies carry this much between them
ESSENCE_ELITE = 0.2         # an elite drops 2 essence this often
ESSENCE_PYLON = 3           # each Celestial pylon
ESSENCE_GINKEL = 200        # killing Shadow Ginkel in the Blackout
GUN_ONLY_ITEMS = ("clip",)  # useless to a blade-only player: left out of their level-up offers
LEVEL_CHOICES = 3
XP_ELITE, XP_MINION = 2.5, 0.25
XP_SHARE = dict(boss=0.2, treasure=0.15, challenge=0.25, altar=0.15, slots=0.12, chest=0.1)  # kills do most


def need_xp(level):
    """XP from this level to the next."""
    return int(round(XP_BASE * XP_GROWTH ** (max(1, level) - 1)))


# --------------------------------------------------------------------------- meta (the mirror)
META_UPGRADES = [
    dict(id="vitality", branch="SURVIVAL", name="Vitality", desc="+5 max HP", costs=[10, 20, 35, 50, 70]),
    dict(id="might", branch="POWER", name="Might", desc="+3% damage", costs=[15, 30, 45, 65, 90]),
    dict(id="swift", branch="SURVIVAL", req="vitality", name="Swiftness", desc="+1 dash charge at rank 2", costs=[40, 90]),
    dict(id="defiance", branch="SURVIVAL", req="vitality", name="Defiance", desc="+1 Death Defiance at rank 2", costs=[50, 110]),
    dict(id="wallet", branch="FORTUNE", name="Allowance", desc="+10 starting gold", costs=[10, 25, 45]),
    dict(id="blanks", branch="FORTUNE", req="wallet", name="Panic Button", desc="+1 blank per floor at rank 2", costs=[25, 60]),
    dict(id="favor", branch="POWER", req="might", name="Divine Favor", desc="+5% rarer upgrades", costs=[20, 45, 80]),
    dict(id="headstart", branch="FORTUNE", req="wallet", name="Head Start", desc="Start with a random item at rank 2", costs=[30, 80]),
]


# Picking an upgrade you already have adds less every time: level 2 adds 60% of a fresh pick, level 3 36%, ...
BOON_REPEAT = 0.6

# Upgrades nerfed again: every upgrade's value is 20% lower (counts and sizes stay whole numbers; the dash
# bullet-eraser's radius is left alone). The upgrade cards read these numbers, so they show what you get.
UPGRADE_POWER = 0.8
for _bid, _b in BOONS.items():
    if _bid in ("bw_dash",):
        continue
    _v = _b["v"] * UPGRADE_POWER
    _b["v"] = round(_v, 1) if isinstance(_b["v"], float) else max(1, int(round(_v)))
