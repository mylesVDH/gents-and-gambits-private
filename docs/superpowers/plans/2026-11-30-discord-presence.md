# Discord Rich Presence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Discord shows "Playing Gents & Gambits" with a live menu / lobby / run / boss status.

**Architecture:** A dependency-free IPC client (`game/discord_rpc.py`) owns the Discord pipe in a daemon thread;
the game thread only hands it plain dicts. `status_for(app)` turns the current scene into an activity dict and
`App.step` calls it once a second.

**Tech Stack:** Python 3.12 stdlib (threading, struct, json, socket), pygame-ce 2.5.

**Spec:** `docs/superpowers/specs/2026-11-30-discord-presence-design.md`

## Global Constraints
- Application ID `1577029047857455144`; large image key `logo`; large text `Gents & Gambits`.
- No new dependency (requirements.txt and tools/build_exe.py stay unchanged).
- Network data is plain JSON dicts; never pickle.
- Never block or raise into the game thread; Discord missing = silent, reconnect every 15 s.
- SET_ACTIVITY at most once every 5 s.
- Setting key `discord`, default `True`. Player-facing strings get Chinese entries in game/lang/zh.json (sorted, one
  key per line).
- Commit locally only; never push.

## Review Focus
1. Discord closed when the game starts, opened later → status appears within ~15 s (test: connect fails then succeeds).
2. Discord quits mid-run (pipe breaks on write/read) → no exception in the game thread, reconnects (test: fake
   connection raising on write).
3. Settings switched Off → status is cleared (SET_ACTIVITY with no activity) and nothing more is sent (test).
4. A scene without a world / players (menus, crash screen, result screen) → `status_for` returns a menu status, never
   raises (test over MainMenu, LobbyScene, GameScene, ResultScene).
5. Discord hangs on a read → only the worker thread waits; `Presence.set` returns immediately (test: set() is
   non-blocking while the fake connection blocks).

---

### Task 1: IPC client

**Files:**
- Create: `game/discord_rpc.py`
- Test: `tools/contenttest.py` (new `discord(app)` check, added to `main()`)

**Interfaces:**
- Produces: `CLIENT_ID = "1577029047857455144"`;
  `class Presence(client_id=CLIENT_ID, connect=None)` with `.set(activity: dict | None) -> None`,
  `.enabled: bool` (property; setter clears when turned off), `.close() -> None`, `.connected: bool`, `.sent: int`.
  `connect` is a zero-arg callable returning an object with `write(bytes)`, `read(n) -> bytes`, `close()`
  (default: `open_pipe()`, which tries `\\.\pipe\discord-ipc-0..9` on Windows, the unix socket elsewhere, and raises
  `OSError` when none works). Frames: `struct.pack("<II", op, len) + json bytes`; handshake op 0
  `{"v": 1, "client_id": ...}`; activity op 1 `{"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid(), "activity": ...},
  "nonce": str(uuid4())}`. Class constants `RETRY = 15.0`, `MIN_GAP = 5.0` (tests shrink them).

- [ ] **Step 1: Write the failing checks** in `discord(app)`: with a fake `connect` that raises `OSError` first, then
  returns a fake pipe answering every frame with op 1 `{"evt": "READY"}` / `{"cmd": "SET_ACTIVITY"}`:
  `set()` returns in < 0.01 s; after the retry the fake saw a handshake with `client_id == CLIENT_ID` and an activity
  frame whose `details` equals what was set; `enabled = False` sends an activity frame with no `activity`; a fake
  whose `write` raises `BrokenPipeError` leaves `connected` False and the next fake gets used; a fake whose `read`
  blocks forever does not block `set()`. `close()` returns.
- [ ] **Step 2:** `python tools/contenttest.py` → FAIL (`No module named game.discord_rpc`).
- [ ] **Step 3:** Implement `game/discord_rpc.py` (daemon thread waits on a `threading.Event` with timeout; every
  exception inside the thread closes the connection and schedules a retry).
- [ ] **Step 4:** `python tools/contenttest.py` → ALL OK.
- [ ] **Step 5:** Commit `game/discord_rpc.py tools/contenttest.py`.

### Task 2: Status from the game, setting and switch

**Files:**
- Modify: `game/discord_rpc.py` (add `status_for`), `game/app.py` (create / tick / apply / close),
  `game/meta.py` (`DEFAULT_SETTINGS["discord"] = True`), `game/lobby.py` (Settings > Game toggle at
  `pygame.Rect(r.centerx + 20, r.y + 342, w, 40)`, label `"Discord status"`), `game/lang/zh.json`,
  `game/changelog.py` (v0.17 line).
- Test: `tools/contenttest.py` (`discord` check extended)

**Interfaces:**
- Consumes: `Presence` from Task 1.
- Produces: `status_for(app) -> dict | None` (activity dict: `details`, `state`, `assets`, optional `timestamps`,
  `party`); `App.presence` (always a `Presence`; its thread only starts on the first `set`).

Status lines (English source; translated with `i18n.tr` when the game is in Chinese):
| Scene | details | state |
|---|---|---|
| any menu | `In the main menu` | — |
| LobbyScene, solo | `Choosing a character` | `Solo` |
| LobbyScene, host/client | `In the lobby` | `Co-op {n}/8` |
| run | `{character name} · F{floor}-{sub}` (+ ` · Loop {k}` when looping) | `Solo` / `Co-op {n}/8` |
| boss room not cleared, or the final fight | `Boss fight · F{floor}-{sub}` | same |
| ResultScene | `Run over` | — |
Run activities carry `timestamps.start = int(time.time() - world.time)`, fixed per world object.

- [ ] **Step 1: Write the failing checks**: `status_for` on a fresh app (MainMenu) gives `details == "In the main
  menu"`; on a solo `GameScene` from `new_run` gives `details` starting with the character's name and containing
  `"F1-1"`, `state == "Solo"`, a `start` timestamp; the same run with the room's kind set to `"boss"` and not cleared
  gives `details.startswith("Boss fight")`; a ResultScene gives `"Run over"`; `meta.settings["discord"]` defaults
  True.
- [ ] **Step 2:** `python tools/contenttest.py` → FAIL.
- [ ] **Step 3:** Implement `status_for`, the App hook (`App.step` calls `self.presence_tick(dt)` which every 1 s
  does `presence.set(status_for(self))` inside `try/except Exception`), `apply_settings` sets
  `presence.enabled`, `run()` calls `presence.close()` on quit; the meta default; the Settings toggle; the v0.17
  changelog line "Discord shows what you're doing in the game (menu, lobby, character, floor, boss fights, co-op).
  Turn it off in Settings > Game"; Chinese entries via `python tools/i18n_extract.py`.
- [ ] **Step 4:** `python tools/contenttest.py` and `python tools/ui_smoke.py` → ALL OK.
- [ ] **Step 5:** Commit.

### Task 3: Exe and real Discord check
- [ ] `python tools/build_exe.py --test` → `selftest: exit 0`.
- [ ] With Discord open, run `python main.py`: status shows in Discord in menu, lobby, run (screenshot not needed;
  the worker's `sent` counter and Discord's READY reply logged to stdout under `GG_DISCORD_DEBUG=1`).
- [ ] Commit any fixes.
