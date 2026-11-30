# Ability Upgrades Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 50 in-run ability cards (4 per special, 5 Heal Gun, 5 blade) that show up in level-ups and change how each
character's special, the Heal Gun and the blade play.

**Architecture:** A new `game/abilities.py` holds the card table and the pool/roll/value helpers. The level picker
gains a third card type `"ability"` (offers stay `(id, rank)` pairs) and `Player.abil` (dict id→rank) travels in the
co-op snapshot. Each card's effect lives where its ability already lives (`Player.use_special`, `Player.swing`,
`Player.make_heal_shot`, `Run.resolve_heal_shot`, `MedStation`), reading `abilities.val(p, id)`.

**Tech Stack:** Python 3.12, pygame-ce 2.5; tests in `tools/contenttest.py` (sections), `tools/ui_smoke.py`,
`tools/autoplay.py`, `tools/balance.py`, `tools/danger.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-ability-upgrades-design.md` (the card table with every value is there;
this plan does not repeat it).

## Global Constraints

- Work in the worktree `C:\Users\myles\rogue\.superpowers\wt\abilities` on branch `ability-upgrades` (cut from
  `coop-voice-final`). Commit there, locally, after every task; never push.
- Offer: the second item card of a normal level-up is an ability card with chance 0.35; pity after 3 level-ups without
  one; never on the first (3-blessing) level-up; pool empty → item card as today.
- Pool: cards of `p.special` + Heal Gun cards while the player holds `healgun` + blade cards while they hold `blade`;
  held-below-Lv-3 cards weigh 1.5×; `coop` cards left out in solo; solo Heal Gun "Rapid Doses" only once
  "Antidote Rounds" is held; never a card at Lv 3.
- Ranks Lv 1 → Lv 3; values per rank exactly as the spec's table.
- Special-card damage scales with `Player.special_mult()`; Antidote Rounds / Crescent Wave with `damage_mult()`
  (blade also × `melee_mult()`); Pop! bullets = 20 × special_mult × its %.
- Special cooldown cut from cards capped at 35% total.
- Co-op: host-authoritative, plain JSON; never pickle network data.
- `game/content.py` is LF; `game/lang/zh.json` sorted, one key per line, CRLF, written with
  `json.dumps(d, ensure_ascii=False, indent=0, sort_keys=True)` + CRLF; keys with numbers use `{0}` placeholders
  (game/i18n.py normalises numbers before lookup) — verify with `I.load('zh'); I.tr(text)`.
- Every new English string has Chinese; run `python tools/i18n_extract.py` (the "without Chinese" count must not grow).

## Review Focus

1. **Co-op client picks an ability card:** the rank lands on that client's player, the client's own card/inventory
   shows it (snapshot carries `abil`). Test in Task 1.
2. **Several banked level-ups (after a boss):** each picker rolls its own ability chance; pity counts per player; a card
   that reached Lv 3 in an earlier picker is not offered again in a later one. Test in Task 1.
3. **Old picker state without `"ability"` in `types` / `p.abil` missing on an old player object:** picking still works,
   `val()` returns 0. Test in Task 1.
4. **Cooldown cap:** cooldown card at Lv 3 plus anything else never cuts a special's cooldown by more than 35%.
   Test in Task 2.
5. **Effects that spawn more effects (Echo Ring, Aftershock, Barrage, Cluster, Pop!, Afterimage, Echo Blink, Crescent
   Wave)** never chain into each other or roll on-hit effects into a runaway (the game already stops item procs from
   re-proccing: follow that rule). Tests in Tasks 2–4 (one special use at Lv 3 spawns a bounded count).

---

### Task 1: Ability cards in level-ups (data, offer, pick, sync, card UI, bot)

**Files:**
- Create: `game/abilities.py`
- Modify: `game/run.py` (`open_level_choice`, `choose_boon` level branch, new `choose_level_ability`),
  `game/player.py` (`self.abil = {}`, `self.abil_dry = 0` in init), `game/netsync.py` (`"abil"` in the player
  snapshot, read back like `boons`), `game/ui.py` (`draw_level_choice` draws an ability card; `draw_pause` lists held
  ability cards with rank), `game/hints.py` (one hint the first time an ability card shows), `tools/autoplay.py`
  (`Bot.pick` takes an ability card when offered unless it is the blessing turn), `game/lang/zh.json`
- Test: `tools/contenttest.py` (new section `abilities`), `tools/ui_smoke.py` (a shot of a level-up with an ability
  card)

**Interfaces:**
- Produces (`game/abilities.py`):
  - `ABILITIES: dict[str, dict]` — all 50 cards: `id → dict(owner=<special id> | "healgun" | "blade", name=str,
    desc=str with "{v}", vals=(lv1, lv2, lv3), coop=bool, needs=<card id> | None)`; ids prefixed per owner
    (`fan_`, `slam_`, `oc_`, `orb_`, `bub_`, `med_`, `beam_`, `sun_`, `gren_`, `blink_`, `heal_`, `blade_`). Effects are
    built in Tasks 2–4; Task 1 defines every entry and its text.
  - `OWNER_NAMES: dict[str, str]` — owner → shown ability name ("FAN THE HAMMER", ..., "HEAL GUN", "CYCLOPS BLADE").
  - `rank(p, aid) -> int` (0 if missing; works on a player without `abil`).
  - `val(p, aid) -> float` (value at the current rank; 0 at rank 0).
  - `pool(p, solo: bool) -> list[str]`, `roll(run, p) -> str | None`.
  - `cd_cut(p) -> float` — total special cooldown cut from cards, capped at 0.35 (Task 2 fills the per-card parts;
    Task 1 returns 0 when no cooldown card is held).
- Produces (`game/run.py`): `Run.choose_level_ability(p, aid)` — consumes one banked level exactly like
  `choose_level_item` (same invulnerability) and raises `p.abil[aid]` by 1 (max 3).
- Picker dict: `types` may contain `"ability"`; its offer is `(aid, next_rank)`.

- [ ] **Step 1: Write the failing test** `abilities(app)` in contenttest:
  - 2000 rolled normal level pickers for a fresh `mika` with `abil_dry` reset each time: ability card share in
    [0.30, 0.40]; with `abil_dry = 3` the picker always holds one;
  - the first level picker never holds one; a picker with one has `types == ["item", "ability", "boon"]` and the card
    is a `slam_` card;
  - `david` solo never gets `coop` cards and never `heal_rapid` before `heal_antidote` is held; in a 2-player run he
    can get them; `maikel` gets `blink_` and `blade_` cards; `ham` gets only `fan_` cards;
  - a card at Lv 3 is never offered; all owner's cards at Lv 3 → the second card is an item;
  - picking the ability card raises `p.abil[aid]` by 1, consumes one banked level, and the next picker (banked) rolls
    afresh;
  - co-op (2 players): player 2 picking an ability card changes only player 2's `abil`; after a netsync round trip the
    client view's `abil` equals the host's;
  - an old picker (`types` without `"ability"`) and a player object without `abil` → no exception, `val()` is 0;
  - every `ABILITIES` entry has 3 vals, a name and desc with English → Chinese present (`I.tr` differs from English).
- [ ] **Step 2: Run** `python tools/contenttest.py` — `abilities` FAIL.
- [ ] **Step 3: Implement** the files above. Card look: same rect as an item card, teal (`(60, 210, 200)`) frame,
  "ABILITY · <OWNER_NAMES>" header, card name, three rank pips (filled up to the offered rank), desc with `{v}` at the
  offered rank.
- [ ] **Step 4: Run** contenttest ALL OK; `python tools/ui_smoke.py` OK (new shot); `python tools/autoplay.py solo
  --minutes 3` and `coop --players 3 --minutes 3` ALL OK; `python tools/i18n_extract.py` (count not grown).
- [ ] **Step 5: Commit** `Ability cards: they show up in level-ups (no effects yet)`.

### Task 2: Effects — Fan the Hammer, Desk Slam, Overclock, Orbital Strike, Bubble Shield

**Files:** Modify `game/player.py` (`use_special` branches, overclock end, bubble eat/end, cooldown via
`abilities.cd_cut`), `game/abilities.py` (`cd_cut` parts), `game/run.py` only if a delayed effect needs
`run.schedule`. Test: `tools/contenttest.py` section `abilities_a`.

**Interfaces:** Consumes Task 1's `val`, `rank`, `cd_cut`. Produces `Player.special_cd_for(sp) -> float`
(= `SPECIALS[sp]["cd"] * (1 - abilities.cd_cut(p))`), used by `use_special` and Tasks 3–4.

- [ ] **Step 1: Write the failing test** — for each of the 20 cards, rank 0 vs rank 3 on the owner character in a fresh
  fight (`CT.fresh_fight`), one special use, then measure:
  - fan: bullets spawned 18 → 36 (More Barrels); fan bullet dmg ×1.6 and pierce +2 (Hot Lead); a second ring exists
    after 0.25 s at 100% (Echo Ring); cooldown ×0.70 (Quickdraw);
  - slam: hit radius ×1.6 (an enemy at 1.5× radius is hit only at Lv 3); stun ≥ 2.1 s; a second hit lands 0.5 s later
    at 80%; damage taken ×0.65 for 3 s after a slam;
  - overclock: lasts 8.5 s; cooldown ×0.70; move speed ×1.35 while active; on end, enemies within the ring take 100 ×
    special_mult;
  - orbital: blast radius ×1.5; delay 0.35 s and cooldown ×0.78; 3 extra strikes at 60%; a fire hazard for 3 s at 35/s;
  - bubble: lasts 6 s; on end it fires one bullet per eaten bullet at 120% of 20 × special_mult; coin drop chance 15%
    per eaten bullet (seeded); cooldown ×0.70;
  - cap: with every cooldown source maxed, `special_cd_for` ≥ 0.65 × base;
  - bounded: one Lv-3 Echo Ring / Aftershock / Barrage use spawns exactly the expected count and no further rings or
    strikes after 2 s.
- [ ] **Step 2: Run** contenttest — `abilities_a` FAIL.
- [ ] **Step 3: Implement** the 20 effects (reuse existing fx: rings, `run.schedule`, `Hazard`, `run.explode`).
- [ ] **Step 4: Run** contenttest ALL OK; `autoplay solo --char ham --minutes 2`, `--char mika`, `--char joshua`,
  `--char yuhan`, `--char kaas` ALL OK.
- [ ] **Step 5: Commit** `Ability cards: Fan, Slam, Overclock, Orbital, Bubble`.

### Task 3: Effects — Med Station, Piercing Beam, Sunbathe, Grenade, Blink Strike (with Marked)

**Files:** Modify `game/player.py` (`use_special` branches, Echo Blink window), `game/entities.py` (`MedStation`
radius/heal/life from the owner's cards; Defibrillator revive path for downed players in the ring), `game/run.py`
(`damage_enemy` reads the Marked debuff `e.marked_t` / `e.marked_mult`), `game/enemies.py` (the two fields default
to 0 / 1). Test: section `abilities_b`.

**Interfaces:** Consumes Tasks 1–2 (`val`, `special_cd_for`). Produces `Enemy.marked_t: float`, `Enemy.marked_mult:
float` (refreshed, not stacked; read by every player damage source).

- [ ] **Step 1: Write the failing test** — rank 0 vs 3:
  - med: station radius ×1.6, heal per pulse ×2.5, life 17 s; in a 2-player run a downed teammate inside the ring
    reaches revive on their own at 75% of normal speed (Defibrillator), outside it does not move;
  - beam: width ×2.2; damage ×1.75; two side beams at ±15° at 80%; a hit enemy takes ×1.20 damage from another
    player's bullet for 4 s and not after 4.1 s, bosses included;
  - sun: heal 30% of max HP (teammate in range 17%); burn radius ×1.75 and burn dps ×2.2; cooldown ×0.70; shield +35;
  - grenade: 4 bomblets at 35% (60 px); blast radius ×1.5, damage ×1.45; a chill field for 2.5 s; cooldown ×0.70;
  - blink: distance ×1.75; damage ×1.75 and width +45; a second cut 0.4 s later at 80%; a second blink within 1.5 s
    costs no cooldown at 100% and a third does not.
- [ ] **Step 2: Run** — `abilities_b` FAIL.
- [ ] **Step 3: Implement** the 20 effects.
- [ ] **Step 4: Run** contenttest ALL OK; `autoplay solo --char david|ali|thierry|angela|maikel --minutes 2` ALL OK;
  `autoplay coop --players 3 --minutes 3` ALL OK.
- [ ] **Step 5: Commit** `Ability cards: Med Station, Beam, Sunbathe, Grenade, Blink`.

### Task 4: Effects — Heal Gun and Cyclops Blade; index tab; balance; notes

**Files:** Modify `game/player.py` (`make_heal_shot` rate/heal, `swing` reach/arc/speed/riposte/Crescent Wave),
`game/run.py` (`resolve_heal_shot`: Overdose barrier, Field Medic, Antidote hits enemies), `game/entities.py`
(`Bullet.heal_target` allows full-HP teammates with Overdose; antidote shots collide with enemies),
`game/lobby.py` (index: an ABILITIES tab next to QUESTS, listing cards by character with Lv 1/2/3 values),
`game/changelog.py` (0.17 lines), `game/lang/zh.json`. Test: section `abilities_c`.

- [ ] **Step 1: Write the failing test** — rank 0 vs 3:
  - heal: heal per shot ×1.9 (Triage); fire delay ×1/1.45 (Rapid Doses); a full-HP teammate hit gains 10 barrier
    (Overdose); David heals 50% of what he gives (Field Medic); with Antidote a shot hitting an enemy deals 20 ×
    damage_mult and chills, and without it passes through;
  - blade: reach ×1.36; arc +45°; swing delay ×1/1.3; a batted bullet's damage ×2.2 (vs 0.6 × base) and speed ×1.2;
    every 3rd swing spawns one piercing wave that travels 300 px at 100% of the swing, and swings 1–2 do not;
  - the index ABILITIES tab draws without error for every character (ui_smoke shot).
- [ ] **Step 2: Run** — `abilities_c` FAIL.
- [ ] **Step 3: Implement**, then balance pass: run `python tools/balance.py
  --chars ham,mika,david,maikel --seed 1 --minutes 40 --probe 4` before (this task's base) and after; no character's
  dps1 at F3 may rise more than 25% from ability cards alone — trim values (keep the spec's shape) if it does, and
  write the numbers you changed in the commit message.
- [ ] **Step 4: Changelog** 0.17 lines (English + Chinese): "Ability cards: level-ups can offer an upgrade for your
  special, your Heal Gun or your blade (4 per special, 5 each for the Heal Gun and blade), each up to Lv 3", "The index
  has an ABILITIES tab". Run `python tools/i18n_extract.py`.
- [ ] **Step 5: Run everything:** contenttest, ui_smoke, wallstest, `autoplay solo --minutes 4`, `autoplay coop
  --players 3 --minutes 4`, `autoplay bosses` — all OK.
- [ ] **Step 6: Commit** `Ability cards: Heal Gun and blade, index tab, balance, notes`.
