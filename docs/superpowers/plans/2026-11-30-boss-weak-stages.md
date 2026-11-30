# Boss Weak Stages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every boss takes 60% damage except in its own weak stage (full damage, 3× damage cap), and every regular
boss attack throws about 30% more.

**Architecture:** `Boss.weak_t` (seconds left) and `Boss.weak_word` live on the boss; one attack per boss ends by
calling `Boss.go_weak(run, secs, word)`. `Run.boss_damage_cap` reads `weak_t` for the guard multiplier and the cap.
`Boss.n()` multiplies by `BOSS_VOLUME`. The weak state travels in the enemy snapshot so clients draw it.

**Tech Stack:** Python 3.12, pygame-ce 2.5; `tools/contenttest.py`, `tools/autoplay.py bosses`, `tools/ui_smoke.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-boss-weak-stages-design.md` (the table of weak stages is there).

## Global Constraints

- Worktree `C:\Users\myles\rogue\.superpowers\wt\bossweak`, branch `boss-weak` (cut from `coop-voice-final`); commit
  locally after each task; never push; never use `git stash` (the stash stack is shared with other sessions).
- Guarded ×0.6 damage (was 0.35; tuned in Task 2); weak ×1.0 and cap ×3 (`BOSS_RATE`, Ali's `FINAL_RATE`); lengths from the spec table.
- No new attack and no contact damage while weak; trigger attack at least every 3rd attack.
- `BOSS_VOLUME = 1.3` for the 12 regular bosses only (not Ali's final, not The Celestial).
- Co-op host-authoritative, plain JSON; never pickle network data. content.py LF; zh.json sorted, one key per line,
  CRLF, number keys `{0}`; every new word has Chinese (`I.load('zh'); I.tr(...)` to verify).

## Review Focus

1. **Boss killed or phase change during a weak stage:** no crash, the weak state ends cleanly, phase-change effects
   still run. Test in Task 1.
2. **Co-op client:** sees the weak word, outline and HP-bar edge from the snapshot. Test in Task 1 (netsync round trip).
3. **Damage sources that bypass `boss_damage_cap`** (burn ticks, explosions, beams, ally turrets, thorns): all of them
   are guarded too. Test in Task 1 (a burn tick and an explosion on a guarded boss deal 60%).
4. **Attack test cheat** (`run.options["boss_attack"]`) forcing a trigger attack repeatedly: weak stage each time, no
   stacking beyond its length. Test in Task 1.
5. **Marcel's Bulldoze ending in the open:** no weak stage that time, and Bulldoze ends at a wall most of the time.
   Test in Task 2 (50 seeded Bulldozes: ≥70% end at a wall).

---

### Task 1: The weak state (guard, cap, look, sync, frequency)

**Files:** Modify `game/enemies.py` (`Boss`: `weak_t`, `weak_word`, `go_weak(run, secs, word)`, update/think skip
attacks and contact while weak, attack choice weighted so `self.weak_trigger` comes at least every 3rd attack, draw
gold outline + stars + word), `game/run.py` (`boss_damage_cap` and every other boss-damage path: ×0.6 guarded, cap ×3
weak), `game/netsync.py` (enemy snapshot carries `weak_t`, `weak_word`), `game/ui.py` (boss HP bar: gold edge + "WEAK"
tag / small shield icon), `game/content.py` (`BOSSES[...]["weak"] = dict(trigger=<attack id>, secs=…, word=…)` per
the spec table), `game/lang/zh.json`. Test: contenttest section `boss_weak`.

**Interfaces:** Produces `Boss.go_weak(run, secs: float, word: str) -> None`, `Boss.weak_t: float`,
`Boss.weak_trigger: str | None` (from content), `GUARD_MULT = 0.6`, `WEAK_CAP_MULT = 3.0` in run.py.

- [ ] **Step 1: Write the failing test** `boss_weak(app)`: for every regular boss (and `ali_final`): a guarded hit of
  100 deals 60 (before the cap); after `go_weak(run, 4, "DAZED!")` a hit of 100 deals 100 and the per-second cap is 3×;
  `weak_t` counts down and the boss starts no attack until it ends; a burn tick and `run.explode` on a guarded boss
  deal 60%; killing the boss while weak and a phase change while weak raise nothing; after a netsync round trip a
  client's boss view has the same `weak_t`/`weak_word`; over 30 seeded attack picks the trigger attack never waits more
  than 2 others; every boss in `BOSSES` has a `weak` entry with its trigger in its `attacks`.
- [ ] **Step 2: Run** `python tools/contenttest.py` — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** contenttest ALL OK; `python tools/ui_smoke.py` OK (shot of a weak boss).
- [ ] **Step 5: Commit** `Bosses: guarded except in a weak stage`.

### Task 2: Each boss's trigger, attack volume, tuning, notes

**Files:** Modify `game/boss_moves.py` (each trigger attack ends with `self.go_weak(run, secs, word)`; Bulldoze runs
until a wall; hard-coded counts → `self.n(...)`), `game/enemies.py` (`BOSS_VOLUME = 1.3` in `Boss.n()` for regular
bosses), `game/finalboss.py` (Ali's final: weak once per phase after his heaviest attack, 3 s), `game/changelog.py`,
`game/lang/zh.json`. Test: contenttest `boss_weak_triggers`.

- [ ] **Step 1: Write the failing test:** each boss's trigger attack, run to its end in a fresh boss room, leaves the
  boss weak for its table length; Bulldoze: ≥35 of 50 seeded runs end at a wall and then weak, in the open not weak;
  `n(10)` on a regular boss in phase 1 is 13, on Ali's final 10; Ali's final goes weak once per phase.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement**, then `python tools/autoplay.py bosses` before (this task's base) and after; every boss is
  beaten and its time is 0.8–1.6× the before time; if not, tune `GUARD_MULT` / lengths (record what you changed in the
  commit message with both time tables).
- [ ] **Step 4: Changelog** 0.17 lines (English + Chinese): "Bosses have a weak stage: one of their own attacks leaves
  them open (Marcel dazed against the wall, Mario dizzy, the Dealer busted...). Then they take full damage; the rest of
  the time they take much less" and "Boss attacks throw about 30% more". `python tools/i18n_extract.py`.
- [ ] **Step 5: Run everything:** contenttest, ui_smoke, wallstest, `autoplay solo --minutes 4`, `autoplay coop
  --players 3 --minutes 4`, `autoplay bosses` — all OK.
- [ ] **Step 6: Commit** `Bosses: weak stages for every boss, 30% more per attack`.
