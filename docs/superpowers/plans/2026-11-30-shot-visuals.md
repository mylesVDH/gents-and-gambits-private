# Player Shot Looks, Flamethrower and Guided Rockets Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every one of the 22 guns fires its own player-shot look (from the approved sheet), Thierry's Hair-Spray
Flamer becomes a real Flamethrower, and the Rocket Launcher is buffed and its rockets follow the shooter's cursor.

**Architecture:** A new module `game/shots.py` owns all shot art: one draw function per look (ported from the sheet
spike), pre-rendered once per (look, size, angle step[, stage]) into a cache like `guns.gun_image_at`, and a single
`draw_shot(surf, b, x, y)` entry point. Bullets carry a `look` (the weapon id, set in `Player.make_bullet`);
`Bullet.draw` hands player bullets with a look to `shots.draw_shot` and keeps today's simple circle for everything
else. The bullet snapshot gains a 10th int (look code) so co-op clients draw the same looks. Rockets get a `guided`
flag steered in `Bullet.update` toward `src.aim_pos`.

**Tech Stack:** Python 3.12, pygame-ce 2.5; headless test scripts `tools/contenttest.py`, `tools/ui_smoke.py`,
`tools/autoplay.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-shot-visuals-design.md` (approved sheet:
`docs/superpowers/specs/shot-visuals/sheet.png`, drawn by `sheet_spike.py` in the same folder — the art reference).

## Global Constraints

- Player shots only. Enemy shots keep their current high-contrast look (black and white rims); untouched.
- Shots point along their flight direction; spinning ones (star, ruler, ricochet disc, baseball) spin.
- Glows are smaller in the game than on the sheet (the sheet is at 2x) and must never hide enemies or enemy bullets.
- `CONTRAST` (entities.py) on → player shots quieter (smaller, no glow), as today.
- Performance: pre-render each look once per size/colour and cache rotations (like `guns.gun_image_at`); no
  per-frame Surface allocations once warm.
- Co-op: clients draw the same looks; the snapshot carries a look code as plain ints. Never pickle network data.
- Bullets from items/procs that aren't a gun's own shot keep the simple look.
- Item effects (bigger, bouncing, homing, extra projectiles) keep working; the look follows the gun.
- David's Heal Gun (`kind == "heal"`) and Maikel's blade/reflected bullets are not changed by this plan.
- Weapon id `flamer` stays; display name becomes "Flamethrower"; same stats (dmg 5.5, delay 0.04, range 310, burn 6).
- Rocket Launcher: dmg 55 → 75, explode 110 → 130; rockets steer to their shooter's `aim_pos` at 3.0 rad/s and fly
  straight once within 30 px of it; this replaces enemy-seeking homing for rockets.
- New strings get Chinese entries (`python tools/i18n_extract.py`, `game/lang/zh.json`).
- Commit after every task (local only, never push).

## Review Focus

1. **A rocket whose shooter is downed, dead, left the room or disconnected:** it keeps flying straight, never raises.
   Test in Task 3.
2. **Cursor behind the shooter / on top of the rocket:** the rocket turns at most 3 rad/s (no instant flip) and stops
   steering within 30 px (no orbiting the cursor). Test in Task 3.
3. **Homing items with the Rocket Launcher** (Fridge Magnet etc.): the rocket still follows the cursor, not enemies
   (`homing == 0` on a guided rocket). Test in Task 3.
4. **Hundreds of shots on screen** (minigun + flamethrower in co-op): the cache stops growing after warm-up and a
   600-shot frame draws in reasonable time. Test in Task 1 (all looks) and Task 2 (flames).
5. **A co-op client receiving an old-style 9-int bullet record or an unknown look code:** draws the simple circle,
   never raises. Test in Task 1.

---

### Task 1: Shot looks for every gun (plumbing, art, cache, co-op)

**Files:**
- Create: `game/shots.py`
- Modify: `game/content.py` (a `look` per weapon), `game/player.py` (`make_bullet` sets `b.look`),
  `game/entities.py` (`Bullet.look = None` class attribute; `Bullet.draw` player branch), `game/netsync.py`
  (bullet record 9 → 10 ints, client rebuild)
- Test: `tools/contenttest.py` (new section `shots`), `tools/ui_smoke.py` (one screenshot of every look in game)

**Interfaces:**
- Produces:
  - `C.WEAPONS[wid]["look"]`: set for every weapon after the table (`d.setdefault("look", wid)`), except
    `fieldpistol` → `"pistol"`, and none for `healgun` and `blade` (`look=None`).
  - `shots.LOOKS: tuple[str, ...]` — the 22 look ids, in a fixed order: `revolver, shotgun, smg, laser, bubble,
    pistol, sniper, flamer, beehive, minigun, rocket, railgun, crossbow, ricochet, triple, starcannon, zapper, golden,
    frostgun, boomerang, paperplane, curveball`. `LOOK_CODE = {look: i + 1}`, code 0 = no look.
  - `shots.SPIN: frozenset` = `{"starcannon", "boomerang", "ricochet", "curveball"}`.
  - `shots.shot_image(look: str, size: int, angle: float, color: tuple, stage: int = 0) -> pygame.Surface` — cached;
    angle quantised to 3° steps (120 steps) like `gun_image_at`; `stage` 0-7 is used only by the flame look (Task 2).
  - `shots.draw_shot(surf, b, x: float, y: float) -> None` — draws `b` (a `Bullet`) centred at (x, y): angle = flight
    direction, or for `SPIN` looks a spin angle from `pygame.time.get_ticks()`; size from `b.size`; `CONTRAST` →
    0.7× size and no glow.
  - `Bullet.look: str | None` (class attribute default `None`).
- [ ] **Step 1: Write the failing test** `shots(app)` in contenttest:
  - every weapon in `C.WEAPONS` except `healgun`/`blade` has `d["look"] in shots.LOOKS`; `len(shots.LOOKS) == 22`;
  - `make_bullet` with the shotgun gives `b.look == "shotgun"`; `Player.bullet(...)` (item shots) gives `b.look is None`;
    an extra projectile (`extra=True`) keeps the gun's look;
  - for every look, `shot_image(look, 6, 0.3, (255,200,100))` returns a Surface with non-zero size, and calling it
    again returns the same object (cached);
  - warm-up then steady state: draw 600 bullets (mixed looks, random angles, sizes 4-9) for 30 frames onto a
    1280×720 surface → the cache size after frame 5 equals the size after frame 30, and the 30 frames take < 3 s;
  - netsync round trip: a host snapshot with a shotgun bullet → client bullet has `look == "shotgun"`; a record with
    an unknown look code (e.g. 99) and a 9-int legacy record both rebuild with `look None` and draw without raising;
  - enemy bullets drawn with `CONTRAST` on and off still go through the old enemy branch (`shots.draw_shot` not
    called for `owner == "enemy"`).
- [ ] **Step 2: Run** `python tools/contenttest.py` — `shots` FAIL.
- [ ] **Step 3: Implement.** Port each spike function to draw into a cached SRCALPHA surface at game scale (the sheet
  is 2x: halve its sizes, glows at most ~1.5× the shot's radius). Pump Shotgun = "hot buckshot": short yellow-white
  tracer, orange tail, a couple of sparks. Spinning looks get their angle from the clock, not the flight direction.
  The flame look may be a plain placeholder in this task (Task 2 replaces it). Netsync: append
  `shots.LOOK_CODE.get(b.look, 0)` as the 10th int; the client reads stride 10 and tolerates a 9-int stride
  (`len(bu) % 10 != 0 and len(bu) % 9 == 0` → legacy).
- [ ] **Step 4: Run** `python tools/contenttest.py` — all OK; `python tools/ui_smoke.py` — OK, including a new shot
  `shots_all` that spawns one bullet of every look in a room and saves the screenshot.
- [ ] **Step 5: Commit** `Shot looks: every gun gets its own player shot (cached, synced to co-op)`.

### Task 2: The Flamethrower (model, flames, name)

**Files:**
- Modify: `game/guns.py` (`_draw("flamer")`), `game/shots.py` (the `flamer` look), `game/content.py` (name),
  `game/lang/zh.json`
- Test: `tools/contenttest.py` (`shots` section, more checks)

**Interfaces:**
- Consumes: `shots.shot_image(..., stage)`, `shots.draw_shot`, `Bullet.look`.
- Produces: `C.WEAPONS["flamer"]["name"] == "Flamethrower"`; the flame look's stage =
  `min(7, int(8 * (1 - b.range / b.max_range)))` (young = 0: small, bright yellow-white at the nozzle; old = 7: big
  flickering orange fading to grey smoke), so clients (which get the range fraction) draw the same stage.
- [ ] **Step 1: Extend `shots`:** the flamer's name is "Flamethrower" and its stats are unchanged (dmg 5.5, delay 0.04,
  mag 90, reload 1.4, spread 18, speed 540, range 310, pierce 1, burn 6, fade True); `shot_image("flamer", 7, 0, col,
  stage=0)` is smaller than at `stage=7`; a flamer bullet at 10% range used draws stage 0-1 and at 95% stage 7; 600
  flame bullets for 30 frames keep the cache stable after warm-up and run < 3 s; `guns.gun_image("flamer")` differs
  from the old image (shape check: wider than tall by at least 2:1 — a long nozzle) and is cached.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** the model (fuel tank, hose, long nozzle, small pilot flame at the
  tip, in the style of the other `_draw` models) and the 8 flame stages (as on the sheet). Add the zh name
  ("火焰喷射器") and update any text that says "Hair-Spray"; `python tools/i18n_extract.py`.
- [ ] **Step 4: Run** `python tools/contenttest.py` and `python tools/ui_smoke.py` (en + zh; Thierry's card shows the
  new model and name) — all OK.
- [ ] **Step 5: Commit** `Thierry's Flamethrower: new model, growing flames`.

### Task 3: Rocket Launcher buff and cursor-guided rockets, notes

**Files:**
- Modify: `game/content.py` (`rocket`: dmg 75, explode 130, `guided=True`), `game/player.py` (`make_bullet`:
  `b.guided`, homing 0 for guided), `game/entities.py` (`Bullet.update` steering), `game/changelog.py`
  (`0.17` entry, English + Chinese), `game/lang/zh.json`
- Test: `tools/contenttest.py` (new section `rocket`)

**Interfaces:**
- Consumes: `Player.aim_pos` (set from input on the host for every player, bots included).
- Produces: `Bullet.guided: bool` (class attribute `False`), `Bullet.guide_done: bool` (class attribute `False`);
  `ROCKET_TURN = 3.0` (rad/s) and `ROCKET_ARRIVE = 30` (px) in entities.py. Each update of a guided player bullet with a
  live `src` that has `aim_pos`: if the distance to `src.aim_pos` < `ROCKET_ARRIVE` → `guide_done = True`; while not
  done, rotate `vel` toward the cursor by at most `ROCKET_TURN × dt`, keeping speed. `src` None, downed (`src.downed`),
  or not alive → no steering (straight).
- [ ] **Step 1: Write the failing test** `rocket(app)` with `fresh_fight`:
  - `C.WEAPONS["rocket"]` has dmg 75, explode 130, `guided` True;
  - a rocket fired at angle 0 with `aim_pos` 400 px straight up: after 0.1 s its heading changed by ≤ 0.3 rad + 0.01
    and > 0.2 rad; after 1.5 s it has passed within 40 px of the cursor;
  - cursor directly behind the shooter: heading changes by ≤ 3.0 × elapsed (no instant flip);
  - after arriving within 30 px, `guide_done` is True and the heading stays constant for 0.5 s (no orbit);
  - with `stats["homing"] = 2` (homing item) and an enemy off to the side, a fired rocket has `homing == 0` and still
    turns toward the cursor, not the enemy;
  - shooter downed / `src = None` mid-flight: no exception, heading constant;
  - a rocket explosion deals 75 × damage_mult in a 130 px radius (an enemy at 120 px is hit).
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `python tools/contenttest.py` — all OK;
  `python tools/autoplay.py solo --minutes 3` and `python tools/autoplay.py coop --players 3 --minutes 3` — ALL OK.
- [ ] **Step 5:** Changelog `0.17`: "Every gun has its own shot look", "Thierry's Hair-Spray Flamer is now a real
  Flamethrower", "Rocket Launcher: 75 damage, bigger blast, rockets follow your cursor" (English + Chinese);
  `python tools/i18n_extract.py`; run contenttest + ui_smoke (en + zh) — OK.
- [ ] **Step 6: Commit** `Rocket Launcher: buffed, rockets follow the cursor; v0.17 notes`.
