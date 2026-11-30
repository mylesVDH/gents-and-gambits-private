# Maikel Cyclaas (melee) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new playable character, Maikel Cyclaas "The Cyclops": melee-only, fast, with swings that hit everything
in an arc and reflect enemy bullets, dash strikes that refund dashes, and a Blink Strike special.

**Architecture:** Melee is a weapon in the existing weapon system: `C.WEAPONS["blade"]` with `melee=True`.
`Weapon.try_fire` calls a new `Player.swing(run, ang, d)` instead of spawning bullets, so fire-rate items, the weapon
HUD and procs keep working. Swings and Blink Strikes are shown to co-op clients through a new snapshot list
(`run.swings`) and the existing `run.zaps`. Runs after the quests plan and the David plan (David's task 1 makes
`CHARACTERS[...]["weapons"]` a list; use it).

**Tech Stack:** Python 3.12, pygame-ce 2.5; the project's headless test scripts (`tools/contenttest.py`,
`tools/ui_smoke.py`, `tools/autoplay.py`, `tools/balance.py`, `tools/danger.py`).

**Spec:** `docs/superpowers/specs/2026-11-30-maikel-melee-design.md`

## Global Constraints

- Melee-only: Maikel never holds a gun. Taking a gun turns it into Scrap Steel (+8% melee damage per gun).
- Reflected enemy bullets turn around and hurt enemies; they are never just deleted.
- Stats: +20% speed, +2 dashes, +30 max HP. Unlock 60 essence. Title "The Cyclops".
- No upgrade gives raw +40% damage.
- Host-authoritative co-op; snapshot data plain lists/dicts; never pickle network data.
- The photo is of a real person: repo/exe only, never uploaded to a hosted page.
- New strings get Chinese entries (`python tools/i18n_extract.py`, `game/lang/zh.json`).
- Commit after every task (local only).

## Review Focus

1. **Swinging at a boss / big enemy whose centre is outside the arc** but whose body overlaps it: it is hit (test the
   arc against enemy radius, not centre). Test in Task 1.
2. **Reflecting a beam, a lobbed shot, a hazard or a homing enemy bullet:** beams/lobs/hazards untouched; a homing
   enemy bullet that is reflected stops homing on players. Test in Task 1.
3. **Blink Strike into a wall, pit or the room edge:** Maikel stops at the obstacle, never ends inside a wall or out of
   the room. Test in Task 2.
4. **Maikel in a picker / downed:** he can't swing or dash-strike; reflected bullets already in flight keep going.
   Test in Task 2.
5. **Co-op client with Maikel:** a client player as Maikel swings (input goes to the host like shooting) and every
   player sees the swing arc. Test in Task 3 (autoplay coop with `--char maikel`).

---

### Task 1: The blade: swings, reflect, item effects

**Files:**
- Modify: `game/content.py` (`WEAPONS["blade"]`, `CHARACTERS` new entry, `SPECIALS["blink"]`), `game/player.py`
  (`Weapon.try_fire` melee branch, `Player.swing`), `game/run.py` (`self.swings` list, aged and dropped),
  `game/entities.py` (draw a swing arc)
- Copy: the user's photo (once they saved it in the project, e.g. `assets/raw/Maikel Cyclaas.png`) cut out from its
  white background to `assets/sprites/Everyoen/Maikel Cyclaas.png`; until then use a copy of another `Everyoen`
  portrait tinted, and note it in the report.
- Test: `tools/contenttest.py` (new section `melee`)

**Interfaces:**
- Produces:
  - `C.WEAPONS["blade"]`: name "Cyclops Blade", `melee=True`, dmg 26, delay 0.32, arc 110 (degrees), reach 95 (px),
    mag 999, reload 0, `ammo=None`, colour (255, 120, 220).
  - `C.CHARACTERS` entry: `id="maikel"`, name "Maikel Cyclaas", title "The Cyclops", sprite
    `"Everyoen/Maikel Cyclaas"`, `weapons=["blade"]`, `special="blink"`, cost 60, stats `dict(speed=0.2, dash=2,
    max_hp=30)`, desc `Fast and fearless, melee only. Swings hit everything in front of him and bat bullets back.
    Special: Blink Strike.`
  - `Player.swing(run, ang: float, d: dict) -> int` — hits every active enemy whose body overlaps the arc
    (`reach × reach_mult`, `arc + 15 × stats["proj"]` degrees) once, damage `d["dmg"] × damage_mult() × melee_mult()`
    (+10% per `pierce` point), crits/burn/chill/procs as for bullets (proc normalised by swing rate like guns);
    homing ≥ 1 adds a 40 px lunge toward the nearest enemy in the arc; returns the number of enemies hit. Reflects
    every `owner == "enemy"` `Bullet` inside the arc: owner becomes `"player"`, `src` = Maikel, velocity = aim
    direction × 1.2 × its speed, damage = 60% of the swing, homing turned off, `bounce += stats["bounce"]`.
    Appends `[x, y, ang, arc_deg, reach, 0.18]` to `run.swings`.
  - `Player.melee_mult() -> float` — `1 + 0.08 × self.scrap` (Scrap Steel count, attribute `scrap`, default 0).
  - `reach_mult` = `min(1.6, stats["shot_speed"])` (range items lengthen the reach, capped).
- [ ] **Step 1: Write the failing test** `melee(app)` with `fresh_fight` and a Maikel player:
  - starts with exactly one weapon `blade`, no gun;
  - an enemy 80 px ahead loses 26 × damage_mult HP per swing; one 80 px behind loses nothing; a boss whose centre is
    120 px ahead but radius 60 is hit;
  - 3 enemies in the arc are all hit by one swing (`swing` returns 3);
  - an enemy bullet 60 px ahead becomes `owner "player"`, flies along the aim, and damages an enemy it reaches;
    a beam and a hazard in the arc are untouched; a homing enemy bullet has `homing == 0` after the reflect;
  - fire-rate +50% → the swing cooldown is 0.32 / 1.5; +1 projectile → arc 125°;
  - `try_fire` with the blade never adds a bullet of its own to `run.bullets`.
- [ ] **Step 2: Run** `python tools/contenttest.py` — `melee` FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python tools/contenttest.py` — all OK.
- [ ] **Step 5: Commit** `Maikel Cyclaas: the Cyclops Blade (swings, reflect, item effects)`.

### Task 2: Dash strikes, Blink Strike, Scrap Steel

**Files:**
- Modify: `game/player.py` (`start_dash`, dash update, `use_special`), `game/run.py` (`give_weapon`),
  `game/content.py`
- Test: `tools/contenttest.py` (`melee` section, more checks)

**Interfaces:**
- Consumes: `Player.swing`, `Player.melee_mult`, `run.swings`.
- Produces:
  - Dash strikes (Maikel only, i.e. a character whose `weapons` are all melee): during `dash_t > 0`, every enemy the
    dash passes through (body overlap) takes 60% of a swing once per dash (`self.dash_hit` set, reset in
    `start_dash`), and each one refunds 0.25 dash charge, capped at the max.
  - `C.SPECIALS["blink"] = dict(name="Blink Strike", cd=6.0)`; `use_special` "blink": move up to 380 px toward the
    cursor along a straight line, stopping before walls/obstacles/pits/the room edge; every enemy within 40 px of the
    path takes 90 × `special_mult()` × `melee_mult()`; `inv = max(inv, 0.3)`; appends the path to `run.zaps`.
  - `Run.give_weapon(wid, pos, player)`: for a melee-only player, `player.scrap += 1`, item toast
    `Scrap Steel · +8% melee damage`, no weapon added.
- [ ] **Step 1: Extend `melee`:** a dash through 2 enemies hits each once (0.6 × swing) and refunds 0.5 dash; a second
  overlap in the same dash doesn't hit again; Blink Strike toward a wall 200 px away stops before it (inside the room,
  not in an obstacle) and hits an enemy on the path for 90 × special_mult; a downed Maikel / one in a picker can't swing
  or blink; taking a gun gives `scrap == 1`, no new weapon, and a swing deals 1.08×.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `python tools/contenttest.py` — all OK.
- [ ] **Step 5: Commit** `Maikel Cyclaas: dash strikes, Blink Strike, Scrap Steel`.

### Task 3: Co-op, screens, bot, balance, text

**Files:**
- Modify: `game/netsync.py` (snapshot `"sw": run.swings` as `[x, y, ang×100, arc, reach, t×100]` ints; client
  rebuilds `self.swings`; swings drawn on both), `game/lobby.py` (character card text if it hard-codes guns),
  `tools/autoplay.py` (`Bot`), `game/lang/zh.json`, `game/changelog.py`

**Interfaces:**
- Produces: the bot playing a melee character closes to ~70 px of its target, swings, dashes through groups when
  2+ dashes are ready, and uses Blink Strike toward a target 200–380 px away.
- [ ] **Step 1:** Sync + drawing + bot. Run `python tools/autoplay.py solo --char maikel --minutes 3` and
  `python tools/autoplay.py coop --players 3 --char maikel --minutes 3` (all players Maikel if `--char` applies to
  everyone; otherwise make it do so for this test) — `ALL OK`, a client sees swings (`sw` non-empty in a snapshot).
- [ ] **Step 2:** `python tools/balance.py --char maikel` and `python tools/danger.py --char maikel` (add the option
  if missing) against the same runs with `ham` (Myles van de Slop): Maikel's build power per floor within ±15% of
  `ham`'s and damage taken per floor within ±25%; tune blade damage/delay, reflect damage and dash-strike numbers
  until it is. Record both tables in the commit message.
- [ ] **Step 3:** `python tools/i18n_extract.py`; Chinese for every new string; changelog: add Maikel to the `0.17`
  entry (English + Chinese).
- [ ] **Step 4: Run everything:** contenttest, ui_smoke (en + zh; Maikel's card in the lobby), autoplay solo / coop
  3 / bosses with `--char maikel` — all OK.
- [ ] **Step 5: Commit** `Maikel Cyclaas: co-op sync, bot, balance, Chinese text, v0.17 notes`.
