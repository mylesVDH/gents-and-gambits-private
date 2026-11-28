# THE CELESTIAL - how the boss fight is built

Code: `game/celestial.py` (engine, boss, pylons), hazard primitives shared with Ali in `game/finalboss.py`.
Assets: `assets/sprites/Celestial/` (GIFs converted to frame strips by `tools/prepare_celestial.py`),
`assets/sounds/celestial/` (the 64 .ogg files). Research: `docs/research/the_celestial.md`.
Cheat menu: type 2018 in the lobby, Boss test -> **THE CELESTIAL (Void)** -> FIGHT.

## Where she appears

The Void (floor 4) has 3 subfloors. She is The Void's only real boss: **Sub 3 is always The Celestial**, and the
"boss" room of subs 1-2 is a **pylon survival room**.

**Pylon rooms (Void subs 1-2):** a big black/pink pylon stands in the middle of the boss room.
- Stand inside its pink ring to charge it: about 30 s, faster with more players in the ring. It drains slowly
  if everyone leaves.
- Hard waves keep coming the whole time (bigger budgets than normal rooms, ramping up, the room topped up to
  4 + 2 per player enemies).
- The HUD shows THE PYLON's charge where a boss bar would be.
- Fully charged: it turns pink with a beam into the sky, reality breaks and wipes the remaining enemies and
  everyone gets +4 essence.
- **She appears**: The Celestial fades in over the pylon (Idle animation, teleport sound) and speaks through her
  dialogue box (typed ALL CAPS, `Dialogue_Start` / `Celestial_Talk_*` / `Dialogue_End`), then fades away.
  Two encounters, one per pylon, following the beats of her NULLSCAPE pylon encounters (woken and annoyed,
  contempt, the endless void, "you are nothing", the threat). The lines are original, not the game's script.
- Then the normal boss rewards appear: an item each, an upgrade orb, hearts and the portal.

## Fight flow

1. **Cocoon intro.**
   - The room becomes her space arena: a darkened skybox with a translucent neon-pink tile floor.
   - She hangs as the animated **Cocoon** while the **Intro Star** sprite spins up behind her.
   - Her intro music plays (`Celestial_Intro.ogg`) and she gives her monologue.
   - The dialogue box types out ALL-CAPS lines with `Dialogue_Start` / `Celestial_Talk_*` / `Dialogue_End`. Press E to skip.
2. **Awakening.**
   - She plays **EyesOpening** then **BreakFree**, with `Celestial_screams_really_loudly`, a flash and screen shake.
   - The fight music starts (`Celestial_Cutscene_Music.ogg`) and she becomes damageable.
3. **Shields.** Like NULLSCAPE, she hands out shields by lobby size: 1-2 players get 2, 3-5 get 1, 6-8 get 0.
   - Each shield absorbs one whole hit and shows as a pink pip next to your HP.
4. **Targeting.** She targets one player and switches every 2 attacks, or immediately if the target goes down.
   - **[CS]** attacks (FALL, CRUMBLE, void implosions) hit **every** player with their own copy.
   - Non-targets otherwise get the lighter "parenthesised" variant from the guide.
5. **Phases by HP.** NULLSCAPE drives phases by gift progress; this game has no gifts, so HP drives them.

   | Phase | HP | On entering it |
   |---|---|---|
   | 1 | 100-85 % | (start) |
   | 1.2 | 85-55 % | Cue: scream + FinalSwing; ~1.8 s with no attacks (safe to greed). |
   | 1.6 | 55-30 % | Same cue as 1.2. |
   | 2 | 30-0 % | `Roar_Phase2`, the full phase-2 skybox, "ENOUGH.", hits hurt more, reality-break beams seal the arena. |

   Each phase runs its fixed rotation in order, then repeats.
6. **Movement.** She floats near the top and teleports every few attacks (`Celestial_TP` + a random chirp). She does no contact damage.
7. **Defeat.** She falls back into the cocoon pose, screams, and gives her parting lines.
   - The normal boss-room rewards appear: one **Blossom** per player, a blessing, hearts and the portal.
   - **Blossom** ("TO MAKE THINGS EVEN."): +1 dash, plus longer, floatier dashes with extra i-frames.
   - Beating her unlocks the **Blossom.** achievement and adds her to the enemy index.

## Rotations (from the community guide's pinned comment)

| Phase | Order (repeats) |
|---|---|
| 1 | FALL, void implosions, CUTTER, CRUMBLE, void implosions, FALL, CUTTER, CRUMBLE |
| 1.2 | FUTILE (3 mini cutters), void imp, FALL, CRUMBLE, void imp, CUTTER, BITTER (2x crumble), void imp, CEASE |
| 1.6 | DEATH IN BLOOM, void imp, FUTILE (fall), CEASE, CUTTER + crumble, void imp, BITTER (2x crumble), IN VAIN (memory slicers), void imp, FUTILE (mini cutters), CEASE, CUTTER + crumble, BITTER (fall), void imp |
| 2 | NO ESCAPE (D&F), void imp, SUPER CUTTER, CEASE, BITTER (fall), DAGGERS + BEAMS + SUPER CUTTER + CRUMBLE, void imp, NO ESCAPE (4x crumble), CEASE, SUPER CUTTER, BITTER 3 STARS, NO ESCAPE (D&F), CEASE, DEATH IN BLOOM + crumble, NO ESCAPE (D&F), void imp, SUPER CUTTER, CEASE, BITTER (fall), void imp + daggers, 360 DEATH IN BLOOM, CEASE, BITTER 3 STARS, DEATH IN BLOOM + crumble |

(parentheses = what the players she is NOT targeting get). The attack name flashes above her in pink,
except for the cutters, which have no name card or voice line.

**Target marker:** two translucent copies of her star-flower spin in opposite directions under the targeted player.

## Attacks

| Attack | What happens in this game | Animation / sounds |
|---|---|---|
| **FALL.** [CS] | A wide red beam from her at each player aims ahead of your movement, tracks you during a short wind-up (0.68 s), locks 0.22 s before firing, then fires. x3, then a finale of 4 beams at once (fanned, with gaps you can stand in). | Swing / SwingFlipped, then FinalSwing; `Fall_Variation_1/2`, `Fall_Final` |
| **Void implosion** (BOOM) [CS] | 5 pink spheres appear in a ring around every player, then burst into 8 spikes each. | `Boom_Charge`, `Boom_Explode_1-3` |
| **CRUMBLE.** [CS] | About 20 pink circles of mixed sizes appear **all over the arena** (one always on you). Each slides in its own random direction at its own random speed, bouncing off the walls, so one can come from a far corner straight at you. They stop a moment before the beams slam down onto wherever they ended up. They do not chase. | `Crumble_Charge`, `Crumble_Fire` |
| CUTTER (pizza cutter, no name card) | 3 lines through her body **spin very fast, slow down to a stop, then hit**; then it flips direction and repeats. 4x. | CutterStart, CutterLoop, CutterEnd; `Cutter_Charge(_Var)`, `Cutter_Impact`, `Cutter_Final` |
| **CUTTER + crumble** | The cutter, plus a crumble on every player at the same time. | as above |
| **Mini cutters** | Non-targets during FUTILE get 3 smaller 2-line cutters centred on **her**, with the same fast-spin, slow-down, hit rhythm. | `Cutter_*` |
| **FUTILE.** | She sinks into a vertical pink rift. x4, one at a time: a black ink-splat **tear** opens in one of the arena's **walls** (jagged spikes, white/pink rim, red glow). One big orb bursts out of it: a black spiked core inside a translucent pink sphere, with red glare rays and thin red streaks behind it. It tries to **intercept** the target, aiming where you will be and steering after you. When it stops steering it **erupts into 5 black shards** with glowing pink edges (short warning). Visuals are taken from the guide video (6:50 and 7:30). | `Futile_Start`, `Futile_Crack`, `Futile_Fire` / `Futile_Variation_1-3` |
| **BITTER.** | Around the target: a + of 4 lines, then a * of 5, then a snowflake of 6. Each rotates while charging, then fires. | `Bitter_Charge`, `Bitter_Shoot` |
| **BITTER. (3 stars)** - P2 | Three 3-line asterisks drop on you one after another while you move, keep rotating, and **all erupt together**. | `Memory_Slash_Fire`, `Memory_Slash_Impact` |
| **CEASE.** | Lines are thrown **across the path you are moving along** (at 140/280/420 px ahead), plus random lines nearby. A big circle sits under you and a beam aims at it; everything fires at once. Keep moving forward and the circle can't catch you. | `Cease_Beam` (per indicator), `Cease_Charge`, `Cease_Impact` |
| **DEATH IN BLOOM.** | She teleports to the middle of the arena, charges for as long as its charge sound (5 s), then a massive two-sided beam through her **chases** the target at a slow turn speed for as long as its firing sound (13 s). Outrun it. | `Death_in_Bloom_Charge`, `Death_in_Bloom_Firing` |
| **DEATH IN BLOOM + crumble** - P2 | As above, with crumbles on everyone. | |
| **360 DEATH IN BLOOM** - P2 | The beam sweeps a full circle. At the same time come daggers & fall on the target, crumbles on everyone and a short FUTILE; a CEASE follows when it ends. | |
| **IN VAIN.** (memory slicers) | x4: a FALL plus a cutter **centred on the target** that spins fast, slows and "hits" **without dealing damage**. Its slashes stay in the arena as faint lines. Then every stored cutter is fired off one after another, and all 12 slashes land at the same moment. | `Cutter_Charge(_Var)`, `Cutter_Impact`; `Memory_Slash_Fire` per cutter fired, `Memory_Slash_Impact` once when they hit |
| **SILENCE. daggers** (D&F) | 4 daggers orbit the target, stop and aim (thin aim line), then fire at you; a FALL follows. | `Silence_Daggers_Spawn/Aim/Fire`, `Silence_Slash` |
| **NO ESCAPE.** - P2 | Replaces FUTILE. It is the FUTILE combo plus crumbles on everyone; non-targets get daggers & fall, or 4 quick crumbles in a row. | |
| SUPER CUTTER (triple pizza cutter, no name card) - P2 | 3 giant swords rise (one on her, two beside her) and stab the floor. Each radiates 4 rotating beams plus crumble circles, then everything erupts. | `Sword_Summons` (3 variants), `Swordprep`, `Sword_Impact`, `Cutter_Impact` |
| **DAGGERS + BEAMS + SUPER CUTTER + CRUMBLE** - P2 | The hardest combo, as in the guide: daggers on the target, two tracking FALL beams, the super cutter and crumbles all at once. | all of the above |
| **Void implosion + daggers** - P2 | Implosions on everyone + daggers on the target. | |

Other sounds:
- A player going down during the fight plays `Celestial_Kill_Sound`.
- The fight opens with her foley.
- Phase cues use `Scream_Variation_2` and phase 2 uses `Roar_Phase2`.

## Differences from NULLSCAPE (on purpose)

- Phase progression uses her HP instead of gift collection (this game has no gifts).
- Top-down instead of 3D: "beams from the sky" become ground zones/lines; height dodges become dashes (i-frames).
- Pylons are optional flavour on Void subs 1-2, not a 5-set ritual that unlocks the fight.
- Dialogue lines are original, in her style, not the game's script.
- Not used yet: `Celestial_Radius1` (her ambient hum) and `Kill_Variation_2`.
