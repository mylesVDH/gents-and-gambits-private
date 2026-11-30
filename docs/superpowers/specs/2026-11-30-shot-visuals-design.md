# New player-shot looks and Thierry's Flamethrower (short design)

Date: 2026-11-30 · Branch: coop-voice-final · Game: Gents & Gambits

## What the user asked for, and decided

- "Rework the visual of each projectile": **player shots only** (user's pick). Enemy shots keep their current
  high-contrast look (black and white rims) so they stay readable.
- Every one of the 22 guns gets its own shot look. The user approved the sample sheet
  (`docs/superpowers/specs/shot-visuals/sheet.png`, drawn by `sheet_spike.py` in the same folder), after asking for the
  Pump Shotgun to be reworked; its approved look is "hot buckshot": each pellet a short yellow-white tracer with an
  orange tail, fanning out in a cone, a few sparks.
- "Remodel Thierry's hair sprayer to an actual flame thrower": the gun becomes a real flamethrower, renamed
  **Flamethrower**: a fuel tank, a hose and a long nozzle with a pilot flame; its shots are flames that start small and
  bright at the nozzle and grow into flickering orange fire that fades to smoke (as on the sheet). Same stats
  (damage, fire rate, range, burn).

## Rocket Launcher (user request, same batch)

- **Buff** (my numbers, the user can correct): damage 55 -> 75, explosion radius 110 -> 130 (about 73 -> 100 damage
  per second plus a bigger splash; it was one of the weaker found guns).
- **Rockets follow the mouse with a limited turning speed:** each rocket steers toward its shooter's cursor position
  (`Player.aim_pos`; clients already send their aim to the host) at about 3 rad/s (roughly half a turn per second),
  and flies straight once within ~30 px of the cursor. This replaces enemy-seeking homing for rockets. Bots steer to
  their target. Co-op: each player's rockets follow that player's own cursor.

## The looks (from the approved sheet)

Revolver brass slug + short trail · Pump Shotgun hot buckshot tracers · Pocket SMG green tracer dashes · Laser Rifle
pink beam bolt with glow · Bubble Blaster translucent bubble with a highlight · Trusty Pistol small cream slug + trail ·
Sniper Rifle long white tracer, bright head · Flamethrower growing flame puffs to smoke · Bee Hive striped bee with
wings · Minigun tiny yellow tracers · Rocket Launcher rocket with red nose/fins, exhaust and smoke trail · Railgun cyan
rail with rings · Crossbow wooden bolt, steel head, red fletching · Ricochet Rifle spinning disc with sparks · Triple
Barrel pink slugs · Star Cannon spinning glowing star · Lightning Gun electric ball with crackling arcs · Golden Gun gold
slug, gold streak and sparkles · Freeze Ray ice shard with frost specks · Boomerang Ruler spinning wooden ruler ·
Paper Plane Launcher folded paper plane · Curveball Pitcher stitched baseball.

## Constraints

- Shots point along their flight direction; spinning ones (star, ruler, ricochet disc, baseball) spin.
- Glows are smaller in the game than on the sheet (the sheet is at 2x) and must never hide enemies or enemy bullets;
  the accessibility "contrast" setting (`CONTRAST` in entities.py) keeps player shots quieter, as today.
- Performance: hundreds of shots on screen (minigun, flamethrower, co-op): pre-render each look once per size/colour
  and cache rotations (like `guns.gun_image_at`), no per-frame Surface allocations.
- Co-op: clients draw the same looks. The bullet snapshot today sends colour, size, a few flags and a small `kind` code;
  it needs to carry which look to draw (e.g. a look code per weapon), as plain data. Bullets from items/procs that
  aren't a gun's own shot keep a simple look.
- Item effects that change bullets (bigger, bouncing, homing, extra projectiles) keep working; the look follows the gun.
- David's Heal Gun shots and Maikel's swings/reflected bullets get their looks from their own plans.
- "Flamethrower" and the gun model text need Chinese entries; the weapon id `flamer` stays (saves/stats keep working).

## Left to the builder

Exact pixel art per look (follow the sheet), cache sizes, how reflected/odd bullets look, tests (a ui_smoke shot of
every look in game, a perf check with a minigun + flamethrower in co-op).
