"""Ability cards: in-run upgrades for a character's special, David's Heal Gun and Maikel's Cyclops Blade.

A level-up can swap its second item card for one of these (Run.open_level_choice). A player's `abil` dict is
card id -> rank (1..3); it travels in the player snapshot. This file holds the card table and the helpers every
effect reads (`rank`, `val`, `val2`, `cd_cut`); the effects live next to the ability they change.

Each card: owner (a special id, "healgun" or "blade"), name, desc (`{v}` = the value at the rank, `{w}` = the
second value when the card has one), vals = (Lv 1, Lv 2, Lv 3), optional `extra` = the second value per rank, `coop`
(only useful with teammates: left out when playing alone) and `needs` (a card to hold first; only asked of solo
players, because it is what makes this card useful alone).
"""
import random

MAX_RANK = 3
CHANCE = 0.35        # a normal level-up's second card is an ability card this often...
PITY = 3             # ...and always after this many level-ups without one
HELD_WEIGHT = 1.5    # cards you already hold (below Lv 3) are a bit likelier: building one up is the fun part
CD_CAP = 0.35        # special cooldown cards never cut more than this together
COLOR = (60, 210, 200)  # the teal of an ability card

OWNER_NAMES = {
    "fan": "FAN THE HAMMER", "slam": "DESK SLAM", "overclock": "OVERCLOCK", "orbital": "ORBITAL STRIKE",
    "bubble": "BUBBLE SHIELD", "medstation": "MED STATION", "beam": "PIERCING BEAM", "sunbathe": "SUNBATHE",
    "grenade": "GRENADE", "blink": "BLINK STRIKE", "healgun": "HEAL GUN", "blade": "CYCLOPS BLADE",
    "rocketride": "NUKE RIDE",
}

ABILITIES = {}


def _card(cid, owner, name, desc, vals, extra=None, coop=False, needs=None):
    ABILITIES[cid] = dict(owner=owner, name=name, desc=desc, vals=tuple(vals), extra=tuple(extra) if extra else None,
                          coop=coop, needs=needs)


# Fan the Hammer
_card("fan_barrels", "fan", "More Barrels", "+{v} bullets in the ring", (6, 12, 18))
_card("fan_hot", "fan", "Hot Lead", "Ring bullets deal +{v}% damage and pierce +{w}", (20, 40, 60), (1, 1, 2))
_card("fan_echo", "fan", "Echo Ring", "A second ring fires a beat later at {v}% damage", (40, 70, 100))
_card("fan_quick", "fan", "Quickdraw", "Cooldown -{v}%", (12, 22, 30))
# Desk Slam
_card("slam_big", "slam", "Bigger Desk", "Slam radius +{v}%", (20, 40, 60))
_card("slam_stun", "slam", "Concussion", "Enemies stay stunned {v} s longer", (0.5, 1.0, 1.5))
_card("slam_after", "slam", "Aftershock", "A second slam follows a beat later at {v}% damage", (40, 60, 80))
_card("slam_armor", "slam", "Paperwork Armor", "After a slam, take {v}% less damage for a few seconds", (15, 25, 35))
# Overclock
_card("oc_long", "overclock", "Long Shift", "Overclock lasts {v} s longer", (1.5, 3, 4.5))
_card("oc_coolant", "overclock", "Coolant", "Cooldown -{v}%", (12, 22, 30))
_card("oc_rush", "overclock", "Rush", "+{v}% move speed while overclocked", (15, 25, 35))
_card("oc_discharge", "overclock", "Discharge", "When it ends, a shock ring hits nearby enemies for {v} damage",
      (40, 70, 100))
# Orbital Strike
_card("orb_big", "orbital", "Bigger Blast", "Blast radius +{v}%", (20, 35, 50))
_card("orb_fast", "orbital", "Fast Uplink", "The strike lands {w} s sooner and the cooldown is {v}% shorter",
      (8, 15, 22), (0.15, 0.3, 0.4))
_card("orb_barrage", "orbital", "Barrage", "+{v} extra strikes around the cursor at reduced damage", (1, 2, 3))
_card("orb_fire", "orbital", "Scorched Earth", "Leaves fire that burns for {v} damage a second", (15, 25, 35))
# Bubble Shield
_card("bub_thick", "bubble", "Thicker Bubble", "The bubble lasts {v} s longer", (1, 2, 3))
_card("bub_pop", "bubble", "Pop!", "When it ends it bursts: one bullet back for every bullet it ate, at {v}% damage",
      (60, 90, 120))
_card("bub_foam", "bubble", "Lucky Foam", "Every bullet it eats has a {v}% chance to drop a coin", (5, 10, 15))
_card("bub_soap", "bubble", "Quick Soap", "Cooldown -{v}%", (12, 22, 30))
# Med Station
_card("med_big", "medstation", "Bigger Station", "Station radius +{v}%", (20, 40, 60))
_card("med_strong", "medstation", "Stronger Meds", "Healing +{v}%", (50, 100, 150))
_card("med_long", "medstation", "Long Shift", "The station lasts {v} s longer", (3, 6, 9))
_card("med_defib", "medstation", "Defibrillator",
      "Downed teammates inside it get back up on their own, at {v}% of the normal revive speed", (25, 50, 75),
      coop=True)
# Piercing Beam
_card("beam_wide", "beam", "Wide Beam", "Beam width +{v}%", (40, 80, 120))
_card("beam_over", "beam", "Overcharge", "Beam damage +{v}%", (25, 50, 75))
_card("beam_split", "beam", "Split Beam", "Two side beams fire at an angle for {v}% damage", (40, 60, 80))
_card("beam_mark", "beam", "Marked", "Enemies it hits take +{v}% damage from everything for a few seconds",
      (10, 15, 20))
# Sunbathe
_card("sun_tan", "sunbathe", "Deep Tan", "Heals {v}% more of your max HP (teammates +{w}%)", (5, 10, 15), (3, 6, 9))
_card("sun_heat", "sunbathe", "Heatwave", "Burn radius +{v}% and burn damage +{w}%", (25, 50, 75), (40, 80, 120))
_card("sun_siesta", "sunbathe", "Siesta", "Cooldown -{v}%", (12, 22, 30))
_card("sun_spf", "sunbathe", "SPF 50", "After sunbathing you get {v} shield", (15, 25, 35))
# Grenade
_card("gren_cluster", "grenade", "Cluster", "The blast throws {v} bomblets that pop for reduced damage", (2, 3, 4))
_card("gren_boom", "grenade", "Big Boom", "Blast radius +{v}% and damage +{w}%", (20, 35, 50), (15, 30, 45))
_card("gren_sticky", "grenade", "Sticky", "Leaves a slowing field for {v} s", (1.5, 2, 2.5))
_card("gren_pin", "grenade", "Quick Pin", "Cooldown -{v}%", (12, 22, 30))
# Blink Strike
_card("blink_long", "blink", "Long Blink", "Blink distance +{v}%", (25, 50, 75))
_card("blink_razor", "blink", "Razor Line", "Damage +{v}% and the cut is {w} px wider", (25, 50, 75), (15, 30, 45))
_card("blink_after", "blink", "Afterimage", "The path cuts again a beat later for {v}% damage", (40, 60, 80))
_card("blink_echo", "blink", "Echo Blink", "After a Blink Strike you can blink once more at {v}% damage",
      (50, 75, 100))
# Nuke Ride
_card("ride_boom", "rocketride", "Bigger Payload", "Blast radius +{v}% and damage +{w}%", (20, 35, 50), (15, 30, 45))
_card("ride_fuel", "rocketride", "Thrusters", "Reaches top speed {v}% sooner and steers {w}% sharper", (25, 45, 65),
      (20, 40, 60))
_card("ride_napalm", "rocketride", "Napalm Trail", "The nuke leaves a trail of fire burning for {v} damage a second",
      (15, 25, 35))
_card("ride_eject", "rocketride", "Eject!", "After the blast you get {v} barrier", (15, 30, 45))
# Heal Gun
_card("heal_triage", "healgun", "Triage", "Heals +{v}% more", (30, 60, 90), coop=True)
_card("heal_rapid", "healgun", "Rapid Doses", "Fires {v}% faster", (15, 30, 45), needs="heal_antidote")
_card("heal_overdose", "healgun", "Overdose", "Shots can hit a teammate at full HP and give them {v} barrier",
      (4, 7, 10), coop=True)
_card("heal_medic", "healgun", "Field Medic", "Every heal that lands also heals you for {v}% of it", (20, 35, 50),
      coop=True)
_card("heal_antidote", "healgun", "Antidote Rounds", "Heal shots also hit enemies for {v} damage and chill them",
      (8, 14, 20))
# Cyclops Blade
_card("blade_edge", "blade", "Long Edge", "Reach +{v}%", (12, 24, 36))
_card("blade_wide", "blade", "Wide Swing", "Swing arc +{v}°", (15, 30, 45))
_card("blade_flurry", "blade", "Flurry", "Swings {v}% faster", (10, 20, 30))
_card("blade_riposte", "blade", "Riposte", "Batted bullets deal +{v}% more damage and fly faster", (40, 80, 120))
_card("blade_wave", "blade", "Crescent Wave", "Every third swing also sends a piercing wave for {v}% of the swing",
      (35, 50, 70))  # trimmed from 50/75/100: it multiplies with Flurry

# the card of each special that shortens its cooldown (its value is the percentage cut)
CD_CARDS = ("fan_quick", "oc_coolant", "orb_fast", "bub_soap", "sun_siesta", "gren_pin")


def rank(p, aid):
    """The player's rank in a card (0 = not held). Works on any player-like object, also one without `abil`."""
    return getattr(p, "abil", None) and p.abil.get(aid, 0) or 0


def val(p, aid):
    """The card's value at the player's rank (0 when not held)."""
    r = rank(p, aid)
    return ABILITIES[aid]["vals"][min(r, MAX_RANK) - 1] if r > 0 else 0


def val2(p, aid):
    """The card's second value at the player's rank (0 when not held or the card has none)."""
    r = rank(p, aid)
    ex = ABILITIES[aid]["extra"]
    return ex[min(r, MAX_RANK) - 1] if r > 0 and ex else 0


def text(aid, r):
    """The card's description with the numbers of rank `r` (1..3) filled in."""
    c = ABILITIES[aid]
    i = max(1, min(MAX_RANK, r)) - 1
    return c["desc"].format(v=f"{c['vals'][i]:g}", w=f"{c['extra'][i]:g}" if c["extra"] else "")


def cd_cut(p):
    """Total special cooldown cut from cards (a fraction), never more than CD_CAP."""
    return min(CD_CAP, sum(val(p, a) for a in CD_CARDS) / 100)


def _holds(p, wid):
    return any(getattr(w, "id", None) == wid for w in getattr(p, "weapons", ()))


def pool(p, solo):
    """The cards this player can be offered: their special's, plus the Heal Gun's / blade's while they hold that
    weapon; never a card at Lv 3. Alone, `coop` cards are left out and a card with `needs` waits for that card."""
    owners = {getattr(p, "special", None)}
    owners |= {w for w in ("healgun", "blade") if _holds(p, w)}
    out = []
    for aid, c in ABILITIES.items():
        if c["owner"] not in owners or rank(p, aid) >= MAX_RANK:
            continue
        if solo and (c["coop"] or (c["needs"] and not rank(p, c["needs"]))):
            continue
        out.append(aid)
    return out


def roll(run, p):
    """One card for `p`'s level-up (held cards 1.5x likelier), or None when nothing is left to offer."""
    cards = pool(p, not run.multiplayer)
    if not cards:
        return None
    return random.choices(cards, [HELD_WEIGHT if rank(p, a) else 1.0 for a in cards])[0]
