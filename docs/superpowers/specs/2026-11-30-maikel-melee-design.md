# Maikel Cyclaas: melee character (design)

Date: 2026-11-30 · Branch: coop-voice-final · Game: Gents & Gambits

## Intent

A new playable character, **Maikel Cyclaas**: **fast, movement-based, melee-only**. The game has no melee today
(every character and most items are built around bullets), so he brings a new way to play: get in close, chain dashes
through enemies, and bat enemy bullets back at them.

## Decided with the user

- New playable character Maikel Cyclaas, a fast, movement-based **melee** character.
- **Melee-only:** he never uses guns.
- His swings **reflect** enemy bullets they touch (the bullet turns around and hurts enemies) instead of deleting them.
- The kit below was shown to the user and taken as OK apart from the reflect change.

## The kit

- **Weapon – a blade swing** in an arc where he aims. Every enemy in the arc is hit once per swing.
  First guesses: 110° arc, 95 px reach, 26 damage, one swing every 0.32 s (about 20% more damage per second than the
  Trusty Pistol, since he has to stand next to enemies).
- **Reflect:** an enemy bullet inside a swing's arc turns into a player bullet flying the way Maikel aims, 20% faster,
  dealing about 60% of a swing's damage (it carries his on-hit effects). Lobbed shots, beams and hazards are not
  bullets and are not reflected.
- **Dash strikes:** dashing through an enemy hits it for 60% of a swing (each enemy once per dash), and every enemy hit
  by a dash gives back 0.25 of a dash charge, so a good player chains dashes through a room.
- **Stats:** +20% speed, +2 dashes, +30 max HP (the user asked for a bit more base HP than the first +15).
- **Special – Blink Strike** (6 s cooldown): he zips up to 380 px toward the cursor (stopping at walls and pits),
  slashing every enemy along the path for 90 damage (× the special multiplier), invulnerable while zipping.
- **Items that change bullets get melee versions** (my call; numbers are first guesses):
  - fire rate → faster swings (the same multiplier guns use);
  - +projectile → +15° of arc per extra projectile;
  - range / shot speed → longer reach (capped, so it never becomes a screen-wide sweep);
  - homing → a short lunge (about 40 px) toward the nearest enemy in the arc;
  - pierce → +10% swing damage per point (the arc already hits everything in it);
  - bounce → reflected bullets bounce;
  - crit, burn, chill, procs and on-kill items work as for bullets (procs normalised per swing rate like guns).
- **Guns he finds (my call):** he can't hold them. Taking a gun from a pedestal or chest instead turns it into
  **Scrap Steel**: +8% melee damage per gun. In co-op, teammates can still take guns normally.
- **Look:** the user's photo (a man with one big eye on his forehead), cut out from its white background and saved
  like the other character portraits (`assets/sprites/Everyoen/Maikel Cyclaas.png`). Title "The Cyclops". Swings
  draw a bright arc; reflected bullets change colour to the player's bullets.
- **Unlock:** 60 essence (like David and Ali).

## Goals / non-goals / anti-goals

- Goal: a melee character that feels fast and is as strong as the others overall (measured with the balance tools).
- Non-goal: melee weapons for other characters; melee enemies; a melee item pool.
- Anti-goal: Maikel being a free win (reflect + dash invulnerability could make him untouchable) or useless late
  (bullet items doing nothing for him). Tune with `tools/balance.py` and `tools/danger.py` with `--char maikel`.

## Constraints

- Host-authoritative co-op: swings and Blink Strikes must show on clients (snapshot data, plain lists/dicts; never
  pickle). Reflected bullets are ordinary bullets, so clients already see them.
- Picture: a photo of a real person; in the repo/exe only, never uploaded to a hosted page.
- New strings get Chinese translations.

## Approaches considered

1. **Melee as a weapon in the existing weapon system (chosen):** a `WEAPONS` entry with `melee=True`; firing does a
   swing instead of spawning bullets. Weapon switching, fire-rate items, procs and the HUD keep working.
2. A separate attack system outside weapons: cleaner in theory but every item/HUD/bot path would need a second branch.
3. Melee as very short-range bullets: least work, but reflecting, arcs and "every enemy in the arc once" don't fit.

## Left to the builder

- Exact numbers (tune with the balance tools), swing visuals, the cut-out of the photo.
- How the autoplay bot plays a melee character (it must close in, swing and dash through enemies), so the balance
  tools can measure him.
- Changelog/zh text.

## Needed from the user

- The photo as a file in the project (it arrived in chat only).
