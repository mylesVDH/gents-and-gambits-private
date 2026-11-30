# Boss Weak Stages + attack volume — design

## Intent
Bosses die too easily for how the game is balanced. The user wants every boss to have its own **weak stage**: a moment
the boss gets itself into (Marcel van Ginkel's heavy dash slams into a wall and leaves him dazed) where it takes full
damage. Outside that stage bosses take even less damage than now. Fights become "survive, read the boss, punish the
opening" instead of "stack damage and melt it". The user also asked to **buff all boss attacks in volume**: more
bullets/projectiles per attack.

## Decisions (the user's)
- Weak stages come **mostly from the boss** (its own move puts it in trouble), not from player tasks. ("Mostly the
  boss", then "looks good" to the list below.)
- One unique weak stage per boss, from the list below.
- All boss attacks get more volume. (Read as: more bullets/projectiles per attack; not sound volume.)

## Approaches considered
- **Per-boss weak state triggered by one of its own attacks** (picked): unique per boss, readable, needs a hook at
  the end of one attack per boss.
- A shared timer ("every 20 s the boss is tired"): rejected — every fight would feel the same.
- Player-made openings (like the Celestial's beacons) for most bosses: rejected by the user ("mostly the boss").

## How it works
- **Guarded (default):** the boss takes **35%** of the damage it takes today (applied before today's per-second damage
  cap `run.boss_damage_cap`, which stays).
- **Weak:** for 3.5–4 s (per boss below) the boss takes **100%** damage and its per-second cap is **3×** today's
  (`BOSS_RATE` × 3; Ali's final `FINAL_RATE` × 3). Tuned so a boss still needs about 3–4 weak stages to die with a
  strong build.
- While weak the boss does not start new attacks (its current one is over), barely moves, and contact damage is off.
- **Readable:** a big word over the boss when it starts ("DAZED!", or the boss's own word below), spinning stars or the
  boss's own fx, a gold outline on the boss and a gold edge + "WEAK" tag on its HP bar for as long as it lasts; a
  distinct sound. Guarded: the HP bar shows a small shield icon.
- **Frequency:** the triggering attack is picked at least every 3rd attack (the boss's attack choice is weighted so a
  weak stage comes roughly every 15–25 s).
- Co-op: host decides; the weak state and its timer are part of the boss snapshot so clients draw it.
- The cheat "attack test" (`run.options["boss_attack"]`) still works; a forced trigger attack still leads to the weak
  stage.

## The weak stages
| Boss | Trigger | Weak stage | Length |
|---|---|---|---|
| Marcel van Ginkel | Bulldoze (his heavy charge) ends against a wall | "DAZED!" — slumped against the wall, stars | 4 s |
| Mario | Stomp Chain lands | "DIZZY!" — wobbling, stars | 3.5 s |
| David Mario | Ground Pound | "STUCK!" — head stuck in the floor | 4 s |
| David van Ginkel | Spiral Arms ends | "DIZZY!" — spun himself dizzy | 3.5 s |
| Ali Shalileh | Stock Crash ends | "SHOCKED!" — staring at his phone | 4 s |
| Maikel J. Braas | Pop Quiz ends | "GRADING..." — head down at his desk | 4 s |
| Maikel-Blaas | Freeze Field ends | "FROZEN!" — frozen in his own ice | 4 s |
| Arnoud van Breukelen | Memo Storm ends | "BURIED!" — under a pile of paper | 4 s |
| Golden Arnoud | Jackpot ends | "COUNTING..." — counting his winnings | 3.5 s |
| Mika Maid | Mop Sweep ends | "SLIPPED!" — fell on her own wet floor | 3.5 s |
| David van Meow | Zoomies ends | "CAT NAP" — asleep, Zzz | 4 s |
| Blackjack Dealer | Bust ends | "BUST!" — shuffling the deck | 4 s |
| Ali's final | his biggest attack of each phase (All In from phase 5; per phase the builder picks his heaviest) | "OUT OF CHIPS!" | 3 s, once per phase |
| The Celestial | — | unchanged: her beacons already work this way | — |

If Bulldoze misses the wall (Marcel stops in the open) there is no weak stage that time; the builder makes Bulldoze end
at a wall most of the time (it charges toward the player and keeps going until it hits something).

## Attack volume
All regular bosses (the 12 above) throw **about 30% more** per attack: every count in `game/boss_moves.py` (rings,
volleys, waves, spots, minions) goes through `Boss.n()`; `n()` gets a global `BOSS_VOLUME = 1.3`. Hard-coded loop
counts become `self.n(...)`. Speeds, damage and timings stay. Ali's final and The Celestial are left alone (they were
just tuned separately).

## Goals / non-goals
- Goal: no build can melt a boss outside its weak stages; a good player who punishes every opening beats a boss in a
  similar time to today's bot runs (≈40–150 s).
- Non-goal: new boss attacks, new bosses, changes to normal enemies, changes to the Celestial.
- Anti-goal: a weak stage the player cannot see coming or cannot tell is happening; a weak stage so short that ranged
  characters can't use it.

## Constraints
- Host-authoritative co-op, plain JSON, never pickle network data. game/content.py LF; zh.json sorted, one key per
  line, CRLF, number keys as `{0}` placeholders; every new word ("DAZED!" etc.) has Chinese.
- Tests: contenttest section `boss_weak` (each boss: trigger attack → weak for its length; damage ×0.35 guarded, ×1
  weak; cap ×3 while weak; no new attack while weak; trigger attack comes at least every 3rd attack; volume ×1.3 on a
  sample attack); `autoplay bosses` ALL OK with each boss's time reported before/after; ui_smoke shot of a weak boss.

## Left to the builder
- Exact lengths/multipliers within the ranges above after measuring with `autoplay bosses` (target: bot times within
  0.8–1.6× today's); the look of each weak stage's fx (reuse fx rings, text, stars drawn with circles); where the
  weak-state check sits (a `Boss.weak_t` read in `run.boss_damage_cap` / `damage_enemy`).
