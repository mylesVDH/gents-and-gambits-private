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
| 1-4 | Switch gun |
| Mouse wheel | Zoom the view in / out |
| M | Map & upgrades |
| Tab (hold) | Map & stats |
| X / Left Shift (hold) | Focus: slow, careful steps |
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

- 11 playable characters (the latest: **Glup, The Bombardier**, with an M202-style rocket launcher and the Nuke Ride),
  26 guns, 57 passive items, 16 actives, 18 item synergies, 36 boons from 6 "gods"
- **Modes:** Normal and **Daily** (the same dungeon for everyone today)
- **Levels:** kills and bosses give XP (shared in co-op); every level-up you pick one of 3 items, and each level takes
  more XP. That's the main way to get items: shops and boss items are the extras, while chests, treasure and
  challenge rooms, the blood altar and the slots give XP and coins
- **6 floors, one big map each:** The Classroom, David's Domain, the Streur Syndicate, The Golden Vault, The Void and
  The Ball Room. Walk from room to room through open gaps and halls; every enemy patrols its own room from the start.
  Every floor has 4 boss rooms: press E at the altar to start a fight; each boss drops a **Boss Key** and 3 keys
  open the exit. Fog of war, a minimap and a full map (M).
- **Global events:** some floors have one: Lights Out (only your flashlight), Gold Rush, and timed ones that go off
  partway through (Braas Infection, Elite Surge, Fire Drill) and pay a reward if you survive them
- ~60 enemy types, 7 elite affixes, 14 bosses (incl. Kebab Glup, Thierry Blossom, Mika Maid, David van Meow,
  Maikel-Blaas and the secret Blackjack Dealer)
- **THE CELESTIAL** - boss of The Void, modelled on NULLSCAPE's Celestial using its own sprites, GIF animations and
  sounds (write-up: docs/celestial_bossfight.md; her dialogue is original, written in her voice)
- **Final boss: ALI SHALILEH**, waiting at the end of The Ball Room
- **Every enemy and boss is unique:** each enemy has its own behaviour and every boss its own attacks, way of moving
  and a weak stage
- Enemy index (everything you've encountered, with kill counts) and 39 achievements
- Hades-style meta progression: essence, the Mirror of Alles, character unlocks
- When everyone is down, your character splits in half and the results screen piles every enemy you killed into a
  ball pit; in co-op everyone votes to return to the lobby or play again
- Chinese translation (Settings), first-time tips, a high-contrast option for enemy bullets (Settings > Game)
- Every run is logged to `runlog.jsonl` next to the save (what hurt you, what killed you, time per room);
  `python tools/runstats.py [logs...]` sums one or more logs up for balancing
- Cheat menu (lobby): test any boss, enemy, global event, sound or song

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
game/events.py        global events (Lights Out, Gold Rush, Braas Infection, Elite Surge, Fire Drill, ...)
game/death.py         the death animation; game/ballpit.py the results screen's ball pit
tools/maptest.py      the tile map, floors, bosses, events and results screen, headless
docs/research/        research notes (The Celestial, NULLSCAPE)
tools/autoplay.py     bot harness: solo / co-op over real sockets / boss gauntlet / floor tester
tools/ui_smoke.py     headless check of every menu and overlay
tools/contenttest.py  every active, synergy and new item / upgrade / elite does what its card says
tools/relaytest.py    join codes end to end: a relay (here or --url deployed), a host, friends joining by code
tools/updatertest.py  what the auto-updater finds (the private repo only; a built-in read-only key first)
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
python tools/maptest.py
python tools/contenttest.py
```
