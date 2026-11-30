# Gents & Gambits

A top-down twin-stick roguelite in Python/pygame-ce, built from the ALLES sprite pack, with up to **8-player
online co-op**, voice chat and a final boss ported from *Five Nights at SWD4*.
Gameplay borrows heavily from **The Binding of Isaac**, **Enter the Gungeon**, **Hades** and **Risk of Rain 2**.

## Just want to play?

Download **GentsAndGambits.exe** from the
[releases page](https://github.com/mylesVDH/gents-and-gambits-private/releases/latest) and double-click it: no Python
needed. It updates itself when the computer has a GitHub login (the GitHub CLI `gh`); otherwise get new versions
from the same page. (Everything below is for running the source code.)

## Run it from the source

```
pip install -r requirements.txt
python main.py
```

(or double-click `play.bat`: it installs pygame-ce the first time, and without Python it explains where to get the
exe instead). The first launch spends a few seconds composing the music in the background; it is
cached in `assets/cache/` afterwards.

## Controls

| Key | Action |
|---|---|
| WASD / arrows | Move |
| Mouse | Aim, hold left button to shoot |
| Space / Left Shift | Dash (i-frames, charges) |
| Right mouse | Character special |
| Q | Active item |
| E | Interact (pedestals, chests, shrines, shop, portal) |
| F | Blank (wipes enemy bullets) |
| R | Reload |
| 1-4 / mouse wheel | Switch gun |
| Tab (hold) | Map |
| **Enter** | **Chat** (type, Enter to send, Esc to cancel) |
| **V** (default) | **Push-to-talk** (rebind in Settings > Voice chat) |
| Esc | Menu (stats, items, boons, leave) |

Every key and mouse button can be changed in **Settings > Controls**. A **controller** works too: left stick
moves, right stick aims (push it all the way to shoot), RT shoots, A dashes, LB special, X interact,
Y active item, B blank, RB reload, D-pad switches guns; on menus the left stick moves the cursor and A clicks.


## Co-op (1-8 players)

- **Host:** Main menu > HOST CO-OP. Your LAN IP and port (default **47474**) are shown in the lobby.
- **Join:** Main menu > JOIN CO-OP, type the host's IP (`192.168.x.x` or `ip:port`).
- Same Wi-Fi/LAN works out of the box. Over the internet the host forwards **TCP 47474**, or everyone joins the
  same **Tailscale / ZeroTier / Radmin VPN** network and uses that IP.
- **Join codes:** with the relay deployed (`relay/README.md`), the host's lobby shows a 5-letter code and friends join
  by typing it, from any network: phone hotspots, school Wi-Fi, no port forwarding.
- The host runs the game; clients send inputs and receive ~20 snapshots/s (about 15-20 KB/s per player) with
  local movement prediction. Only JSON and raw voice bytes cross the wire (nothing is unpickled or executed).
- Everyone has their own character, items, boons, keys, blanks and **Mirror upgrades**; gold is shared (every coin
  pays everyone). Treasure rooms / boss rewards give **one pick per player**, every player can take each blessing.
- At 0 HP you go **down**: stand next to a downed teammate to **revive** them (40% HP). Doors stay shut until
  everyone is up. All players down = run over. Downed players auto-revive on the next floor.
- Enemies, waves and bosses scale with the number of players.
- Lobby: 8 player slots with ping, ready-up, host kick, per-player voice mute, character + Mirror tabs, chat.

### Voice chat (Settings > Voice chat)

Push-to-talk / open mic (voice activated) / off, microphone picker, rebindable PTT key, open-mic sensitivity
with a live level meter, mic gain, quality (8/12/16 kHz), noise gate, voice volume, "mute everyone" and a
mic test (hear yourself). Voice is relayed through the host. If the meter stays at zero, check Windows
**Settings > Privacy & security > Microphone > "Let desktop apps access your microphone"** and the mic's own
mute button.

## Content

- 9 playable characters, 22 guns, 57 passive items, 16 actives, 18 item synergies, 36 boons from 6 "gods"
- **Modes:** Normal and **Daily** (the same dungeon for everyone today)
- **Levels:** kills and bosses give XP (shared in co-op); every level-up you pick one of 3 items once the room is
  clear, and each level takes more XP. That's the main way to get items: shops and floor-end bosses are the extras,
  while chests, treasure and challenge rooms, the blood altar and the slots give XP and coins
- **5 floors x 3 subfloors:** The Classroom, David's Domain, Streur Storm, **The Void** (NULLSCAPE-inspired;
  floor art done, its enemies/boss are placeholders for now), The Golden Vault. Every subfloor ends in a boss, so
  you beat **3 bosses per floor** (F1-1 -> F1-2 -> F1-3 -> F2-1 ...). Difficulty rises with depth, not with time.
- ~40 enemy types, 7 elite affixes, 12 bosses (incl. **Mika Maid**, **David van Meow**, the standalone **Maikel-Blaas**
  and the secret Blackjack Dealer); boss arenas are 30% bigger than the floor's rooms
- **Final boss: ALI SHALILEH - ENRAGED**, the owner of ALLES, waiting at the heart of the Golden Vault after
  F5-3. He talks, then **enrages**: the Vault transforms into his arena (pulsing red, grid, cracks, embers, his face
  looming in the floor; worse every phase) and his boss tune kicks in. 5 phases of attacks (ties, doors, rulers,
  crush walls, eyes, tiles, bolts, crumble, FALL., FUTILE., pizza cutter, blasters, zone...).
- **THE CELESTIAL** - boss of The Void (F4-3), modelled on NULLSCAPE's Celestial using its own sprites, GIF
  animations and sounds: cocoon intro + monologue, shields by lobby size, 4 phases by HP (1 / 1.2 / 1.6 / 2) each
  with the community-documented attack rotation, target switching every two attacks, per-player [CS] attacks and
  lighter variants for non-targets, phase-2 roar + skybox, reality-break pylons on Void subs 1-2, and the Blossom
  reward. Full write-up: docs/celestial_bossfight.md. (Her dialogue is original, written in her voice.)
- **Every enemy and boss is unique:** each of the 39 enemies has its own behaviour (lunger, drive-by, homework
  papers, coal lobs, pinball toilet, boomerang rings, slasher, cannonballs, royal decree, burrowing sack,
  searchlight lighthouse, ...) and every boss has its own attacks and way of approaching (Marcel bulldozes,
  David van Ginkel circles, Ali Shalileh kites, Golden Arnoud hovers, the Dealer blinks between tables, Mika Maid
  glides around tidying, David van Meow prowls and pounces on the red dot...).
- **Enemy index** (everything you've encountered, with kill counts) and **36 achievements**
- Hades-style meta progression: essence, the Mirror of Alles, character unlocks
- HUD top-right shows your depth (e.g. **F2-3**) with a pip for every subfloor of the run
- First-time tips for new players, a high-contrast option for enemy bullets (Settings > Game)
- Every run is logged to `runlog.jsonl` next to the save (what hurt you, what killed you, time per room);
  `python tools/runstats.py [logs...]` sums one or more logs up for balancing



## Project layout

```
main.py               entry point
game/content.py       data: characters, guns, items, boons, enemies, bosses, floors, upgrades
game/run.py           host-authoritative simulation (floors, rooms, combat, procs, co-op, revives)
game/world.py         rendering shared by host and clients
game/netsync.py       snapshot encoding (host) + ClientWorld mirror with prediction (client)
game/net.py           TCP framing, Host (listen server) and Client
game/session.py       lobby roster, chat, voice relay, message routing
game/voice.py         mic capture, PTT/VAD, mu-law encoding, jitter-buffered playback
game/audio.py         synthesized SFX (variants, stereo panning) + procedural music
game/finalboss.py     ALI SHALILEH - ENRAGED
game/voidart.py       The Void floor art (NULLSCAPE-inspired)
game/lobby.py         main menu, join, lobby + cheat menu, settings, enemy index, achievements screens
game/scenes.py        game scenes (host/solo, client) and results
game/achievements.py  achievement list + tracker
docs/research/        research notes (The Celestial, NULLSCAPE)
tools/autoplay.py     bot harness: solo / co-op over real sockets / boss gauntlet / floor tester
tools/ui_smoke.py     headless check of every menu and overlay
tools/contenttest.py  every active, synergy and new item / upgrade / elite does what its card says
tools/relaytest.py    join codes end to end: a relay (here or --url deployed), a host, friends joining by code
tools/updatertest.py  which build the auto-updater installs (full edition first; a full exe never goes public)
relay/                the join-code relay (one stdlib file) + Fly.io / Render deploy files, see relay/README.md
tools/balance.py      a bot plays a whole run; each floor's build is tested on dummies (power vs enemy scaling)
```

Tests (headless):

```
python tools/autoplay.py solo --minutes 3
python tools/autoplay.py coop --players 4 --minutes 4
python tools/autoplay.py bosses --players 1
python tools/autoplay.py coop --players 2 --god --boss ali_final --minutes 14
python tools/ui_smoke.py
```
