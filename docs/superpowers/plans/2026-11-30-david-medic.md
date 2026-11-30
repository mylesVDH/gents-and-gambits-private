# David van Es, The Medic: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** David van Es becomes a co-op healer: a long-range Heal Gun whose shots home in on teammates, a slightly
weaker damage gun, a Med Station special and faster revives.

**Architecture:** Two new weapons in `C.WEAPONS`; a character may list several starting weapons. Heal shots are
ordinary `Bullet`s with `owner="heal"`, handled in `Run`'s bullet update (seek and heal teammates, pass through
enemies). The Med Station is a new ally like `Turret`. Clients see heal shots through a new bullet kind code and the
station through a new ally type in the snapshot.

**Tech Stack:** Python 3.12, pygame-ce 2.5; the project's headless test scripts.

**Spec:** `docs/superpowers/specs/2026-11-30-david-support-design.md`

## Global Constraints

- Host-authoritative co-op; snapshot data stays plain lists/dicts. Never pickle network data.
- New strings get Chinese entries (`python tools/i18n_extract.py`, then `game/lang/zh.json`).
- Heal shots never deal damage, never trigger item procs (`proc=0`), never heal their shooter.
- Commit after every task (local only).

## Review Focus

1. **Items that change bullets** (Twin Barrels/+projectile, pierce, bounce, homing-to-enemies items, burn/chill,
   explode, fireworks): a heal shot still only heals, never hits enemies. Test in Task 1.
2. **No teammate in range or all at full HP:** heal shots fly straight and fade at max range; no crash with 1 player.
   Test in Task 1.
3. **A teammate in a picker** (invulnerable, `boon_choice` set) or dead: not healed, not targeted. Test in Task 1.
4. **Two Davids** in one team: they heal each other, not themselves. Test in Task 1.
5. **Swapping guns mid-reload / with 1–4 keys:** both starting guns are starters (infinite ammo) and swap like any
   other weapon. Test in Task 1.

---

### Task 1: Two starting guns and heal shots

**Files:**
- Modify: `game/content.py` (`WEAPONS`, `CHARACTERS` david, `SPECIALS`), `game/player.py` (starting weapons,
  firing heal shots), `game/run.py` (heal-shot update), `game/netsync.py` (`KIND_CODE["heal"]`), `game/entities.py`
  (heal-shot look)
- Test: `tools/contenttest.py` (new section `medic`)

**Interfaces:**
- Produces:
  - `C.WEAPONS["healgun"]`: name "Heal Gun", heal per hit = 3% of the target's max HP, delay 0.22, mag 12,
    reload 1.0, infinite ammo, bullet speed 900, range 1600, size 7, colour (110, 255, 150), `heal=True`.
  - `C.WEAPONS["fieldpistol"]`: name "Field Pistol", the Trusty Pistol with dmg 11.7 (90% of its damage per second).
  - CHARACTERS `david`: `weapons=["healgun", "fieldpistol"]` (replaces `weapon`), `special="medstation"`,
    `title="The Medic"`, desc `Co-op healer. Heal Gun: long-range shots that home in on teammates. Special: Med
    Station heals everyone near it.`; stats unchanged; cost 60.
  - `Player.__init__`: `self.weapons = [Weapon(w, starter=True) for w in char.get("weapons", [char["weapon"]])]`.
    Any other code reading `char["weapon"]` (lobby cards, netsync `set_char`, autoplay) reads the first of `weapons`.
  - Firing a weapon with `heal=True` makes `Bullet(..., owner="heal", kind="heal", proc=0, src=player)` with the
    heal amount in `dmg` as a fraction (0.03); item effects that add pierce/bounce/burn/chill/explode/homing/extra
    projectiles don't apply to it.
  - `Run` bullet update, `owner == "heal"`: steer toward the nearest teammate (not `src`, alive or downed, not in a
    picker, hp < max or downed) within 700 px and a 120° cone ahead (turn rate ~8 rad/s); on contact (player radius +
    size) heal `dmg × target.max_hp` through `Player.heal` (so Famine/Halo apply), or, if downed, add 0.15 s to
    `revive_t`; then the shot dies. Ignores enemies and enemy bullets.
  - `netsync.KIND_CODE["heal"] = 7`; the client draws kind `heal` as a green shot with a small white cross.

- [ ] **Step 1: Write the failing test** `medic(app)` (two-player run as in `picker_safe`, A = david, B = mika):
  - A starts with weapons `["healgun", "fieldpistol"]`, both infinite ammo;
  - B at 50% HP 400 px in front of A; fire 10 heal shots → B's HP rises by about 10 × 3% max HP (± 1 shot); the
    enemy in the path keeps full HP; A's HP unchanged when A is hurt;
  - B 300 px off to the side (within the cone) is still reached (homing);
  - with `qbarrels`-like `proj` +1 and `pierce` items given to A, heal shots still deal 0 damage;
  - B downed: 5 heal shots add 0.75 s of revive progress;
  - B in a picker: not healed; solo David: heal shots fade at range, no error;
  - Field Pistol DPS (dmg / delay) is 88–92% of the Trusty Pistol's.
- [ ] **Step 2: Run** `python tools/contenttest.py` — `medic` FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python tools/contenttest.py` — all OK.
- [ ] **Step 5: Commit** `David the Medic: Heal Gun and Field Pistol`.

### Task 2: Med Station and faster revives

**Files:**
- Modify: `game/entities.py` (`MedStation`), `game/player.py` (`use_special`), `game/run.py` (revive loop),
  `game/netsync.py` (allies), `game/content.py` (`SPECIALS`)
- Test: `tools/contenttest.py` (`medic` section, more checks)

**Interfaces:**
- Produces:
  - `C.SPECIALS["medstation"] = dict(name="Med Station", cd=14.0)`; the Turret special stays for anything else that
    uses it (Turret item at `player.py:649`).
  - `MedStation(pos, life=8.0, radius=170, heal_frac=0.02, every=0.5, src)` in `entities.py`, `decoy = False`:
    every 0.5 s heals each living player inside the radius (including David) 2% of their max HP through
    `Player.heal`; draws a green ring and a cross; `alive` False when `life` runs out.
  - Allies in the snapshot become `[type, x, y, life, sprite]` with type 0 turret, 1 decoy, 2 med station (update both
    `common_snapshot` and the client's rebuild).
  - Revive loop: each helper counts 1, a helper whose `char["id"] == "david"` counts 2 (so David alone revives in
    1.25 s; the existing +50% per extra helper stays on top).

- [ ] **Step 1: Extend `medic`:** using the special drops one `MedStation`; a player at 50% inside gets
  +2% max HP every 0.5 s for 8 s (16 pulses), one outside gets nothing; the station is gone after 8 s; David alone
  revives a downed teammate in 1.25 s (± 1 frame), Mika in 2.5 s.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `python tools/contenttest.py` — all OK.
- [ ] **Step 5: Commit** `David the Medic: Med Station, revives twice as fast`.

### Task 3: Bot, co-op check, balance, text

**Files:**
- Modify: `tools/autoplay.py` (`Bot`), `game/content.py` (tuned numbers), `game/lang/zh.json`, `game/changelog.py`,
  `game/lobby.py` (character card text if it hard-codes the weapon)

**Interfaces:**
- Produces: the bot playing David uses the Heal Gun when a teammate within 700 px is below 70% HP or downed (aims at
  them), the Field Pistol otherwise, and drops the Med Station when it or a teammate nearby is below 50%.

- [ ] **Step 1:** Bot behaviour; `python tools/autoplay.py coop --players 3 --char david --minutes 4` (all players
  David) and with the default characters: `ALL OK`, no client crash, heal shots seen on a client
  (bullet kind `heal` in a snapshot).
- [ ] **Step 2:** `python tools/danger.py` (add `--players N` / `--char ID` options if it has none) for a 2- and
  3-player team with one David vs without: damage taken per
  floor with David is lower, but by no more than ~25% on any floor; adjust heal %, station heal and revive progress
  to land there. Record the numbers in the commit message.
- [ ] **Step 3:** `python tools/i18n_extract.py`, translate the new keys; changelog: add David's notes to the `0.17`
  entry (create it if the quests plan hasn't yet).
- [ ] **Step 4: Run everything:** contenttest, ui_smoke (en + zh; David's card shows "The Medic"), autoplay solo
  `--char david`, coop 3 players — all OK.
- [ ] **Step 5: Commit** `David the Medic: bot, tuning, Chinese text, v0.17 notes`.
