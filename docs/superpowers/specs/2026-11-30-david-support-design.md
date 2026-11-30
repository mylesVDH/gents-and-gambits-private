# David van Es: co-op support / healer (design)

Date: 2026-11-30 · Branch: coop-voice-final · Game: Gents & Gambits

## Intent

Rework the playable character **David van Es** (`game/content.py` `CHARACTERS`, id `david`, today "The Engineer":
Trusty Pistol + Turret special, +0.8 regen, +10 max HP, unlock 60 essence) into a **co-op support / healer**, so a
co-op team can bring someone who keeps the others alive.

## Decided with the user

- David starts with **two guns**:
  - **Heal Gun:** shoots healing shots with **a lot of range** that **home in on teammates** and heal them.
  - **A damage gun** that is **a little weaker than the other weapons**.
- He is a co-op support/healer first.

## My calls (from the kit the user was shown; correct any)

- **Heal Gun details:** shots fly through enemies without hurting them; they seek the nearest
  hurt (or downed) teammate in front of David; they never heal David himself. Each hit heals a share of the target's
  max HP (so it keeps up on late floors). A hit on a **downed** teammate adds revive progress, so David can revive
  from range (slower than standing next to them).
- **Damage gun:** "Field Pistol", the Trusty Pistol at about 90% of its damage per second (the pistol is already one
  of the plainer starting guns, so this is "a little weaker" without being useless).
- **Special: Med Station** replaces the Turret: David drops a station that heals every player standing near it
  (David included) for 8 s, on a 14 s cooldown like the Turret. It's also his only healing in solo.
- **Revives:** David revives teammates twice as fast as others.
- **Solo:** the Heal Gun has nothing to heal; solo David plays with the Field Pistol and the Med Station. He is meant
  to be a co-op pick.
- Unlock cost, sprite, name stay. Title becomes "The Medic"; description and the character card explain the kit.

## Approaches considered

1. Med-Tech Engineer (Med Station special, faster revives, a pistol that heals allies): my first pick.
2. Field Medic with a healing gun (heal gun as main healing, special: team burst heal + shield).
3. Aura support (passive regen/damage aura, team shield special).

The user took the healing gun from 2 and asked for a separate damage gun; the Med Station and faster revives come
from 1. Aura support (3) was not chosen: little to do, useless solo.

## Constraints

- Healing must not make co-op easy again (the v0.13–v0.16 rebalance). Tune heal per hit / station heal with
  `tools/danger.py` in co-op (2 and 3 players), so a team with David takes clearly less damage but still goes down
  on late floors when it plays badly. A cap on healing per second per target is fine if needed.
- Host-authoritative co-op: heal shots are bullets the clients already draw (`run.bullets` in the snapshot); give them
  a look of their own (green, a cross) so teammates see they're friendly. No pickled network data.
- New strings (gun names, Med Station, character text) need Chinese translations in `game/lang/zh.json`.
- Items that change bullets (pierce, bounce, homing, procs, extra projectiles) should not turn the Heal Gun into a
  damage gun; procs from heal shots stay off (`proc=0`).

## Left to the builder

- Exact numbers (heal %, fire rate, range, homing strength, revive progress per hit, station radius and heal rate).
- How a character starts with two guns (`Player.weapons` today starts with one `Weapon(char["weapon"], starter=True)`).
- How the autoplay bot plays David in co-op (it should heal teammates so `tools/autoplay.py coop` exercises it).
- Changelog note (English + Chinese), and the Mirror/character screen text.

## Testing

- `tools/contenttest.py`: Heal Gun shots heal a hurt teammate and don't hurt enemies or David; they home toward a
  teammate; a hit on a downed teammate adds revive progress; the Med Station heals players near it; David revives
  twice as fast; the Field Pistol's damage per second is a bit below the Trusty Pistol's.
- `tools/ui_smoke.py` (en + zh): David's character card.
- `tools/autoplay.py coop --players 3 --char david` (or the tool's equivalent): no crashes, a client sees heal shots.
