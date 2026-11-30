# Discord Rich Presence — design

## Why
The player wants Discord to show "Playing Gents & Gambits" with a live status, so friends can see what they're doing
(menu, lobby, which character, which floor, boss fight, solo or co-op).

## Goals
- Status for: main menu / other menus, lobby (with party size), run (character, floor-subfloor, solo/co-op size,
  elapsed time since run start), boss fight, run over.
- Big image: the `logo` art asset of Discord application 1577029047857455144 (the user uploads it in the
  Developer Portal; no art is ever uploaded by us).
- Settings > Game: "Discord status" On/Off switch (default On). Off clears the status.
- Status text follows the game language (Chinese when the game is in Chinese).

## Non-goals
- No "Ask to Join" / invite buttons, no URL buttons.
- No per-character icons for now (easy to add later: asset key = character id).

## Anti-goals (a failure even if it works)
- The game crashes, stalls or stutters because of Discord (closed, missing, slow, restarted).
- Any new install step or new dependency for the exe.

## Approaches
1. **Own small IPC client (picked by the user).** Talk to the Discord desktop app over its local pipe
   (`\\.\pipe\discord-ipc-N` on Windows, a unix socket elsewhere) with a background thread. No dependency, no
   bundling, full control over blocking and retries.
2. pypresence library: works, but an extra dependency for PyInstaller and its asyncio loop is awkward in a game loop.

## Design
- `game/discord_rpc.py`
  - `Presence(client_id)`: a daemon thread owns the pipe. The main thread only calls `set(activity | None)` (stores
    the latest wanted status; never touches the pipe). The thread connects (handshake op 0), sends SET_ACTIVITY
    (op 1) when the wanted status changed (at most once every 5 s, Discord's limit), retries connecting every 15 s
    when Discord isn't there, and on any error drops the connection and retries later. `close()` clears and stops.
  - `status_for(app)`: builds the activity from the current scene (plain data only), throttled to once a second
    from `App.step`. All errors swallowed.
- Run timer: a fixed start timestamp per run world (`time.time() - world.time` when first seen).
- Boss: current room kind `boss` and not cleared, or the final fight running.
- Co-op size: players in the run (or in the lobby) out of `net.MAX_PLAYERS` (8), e.g. "Co-op 2/8"; Discord's party
  field carries the same numbers.
- Setting key `discord` (default True) in `DEFAULT_SETTINGS`; `App.apply_settings` turns presence on/off.

## Left to the builder
Exact wording of the status lines; where the switch sits on the Game tab; test shape (a fake pipe server and a
"no Discord" check in contenttest).
