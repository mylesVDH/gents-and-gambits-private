"""Discord Rich Presence: "Playing Gents & Gambits" with what you are doing (menu, lobby, character, floor, boss).

No library: the Discord desktop app listens on a local pipe (\\\\.\\pipe\\discord-ipc-0 on Windows, a unix socket
elsewhere) that takes small JSON frames. A daemon thread owns that pipe; the game only hands it plain dicts with
Presence.set(), which never blocks. If Discord isn't running, quits or hangs, the game never notices: the thread
drops the connection and tries again every RETRY seconds.

The art (the "logo" image) is uploaded by the game's owner in the Discord Developer Portal, under the application
CLIENT_ID > Rich Presence > Art Assets.
"""
import json
import os
import struct
import sys
import threading
import time
import uuid
import weakref

CLIENT_ID = "1577029047857455144"
LOGO = "logo"
DEBUG = bool(os.environ.get("GG_DISCORD_DEBUG"))
OP_HANDSHAKE, OP_FRAME, OP_CLOSE, OP_PING, OP_PONG = 0, 1, 2, 3, 4


def _log(*a):
    if DEBUG:
        print("[discord]", *a, flush=True)


READ_TIMEOUT = 5.0  # Discord answers at once; one that stays silent this long is hung: drop it and try again later


class _WinPipe:
    """Discord's Windows pipe. Reads wait at most `timeout` seconds (a plain read on a pipe would wait forever if
    Discord hangs): PeekNamedPipe says how much is waiting, and only that much is read."""

    def __init__(self, f, timeout=READ_TIMEOUT):
        import ctypes
        import msvcrt
        from ctypes import wintypes
        self.f, self.timeout, self.ctypes = f, timeout, ctypes
        self.handle = msvcrt.get_osfhandle(f.fileno())
        self.peek = ctypes.WinDLL("kernel32").PeekNamedPipe
        self.peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                              ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        self.peek.restype = wintypes.BOOL

    def write(self, data):
        self.f.write(data)

    def read(self, n):
        avail = self.ctypes.wintypes.DWORD(0)
        deadline = time.monotonic() + self.timeout
        while True:
            if not self.peek(self.handle, None, 0, None, self.ctypes.byref(avail), None):
                return b""  # the pipe broke: Discord quit
            if avail.value:
                return self.f.read(min(n, avail.value))
            if time.monotonic() > deadline:
                raise TimeoutError("Discord did not answer")
            time.sleep(0.01)

    def close(self):
        self.f.close()


def _win_open(path, timeout=READ_TIMEOUT):
    f = open(path, "r+b", buffering=0)
    try:
        return _WinPipe(f, timeout)
    except Exception:
        f.close()
        raise


class _Sock:
    """A unix socket with the same write / read / close as the Windows pipe."""

    def __init__(self, sock):
        self.sock = sock
        sock.settimeout(READ_TIMEOUT)

    def write(self, data):
        self.sock.sendall(data)

    def read(self, n):
        return self.sock.recv(n)

    def close(self):
        self.sock.close()


def open_pipe():
    """Connect to the running Discord app (the first of discord-ipc-0..9 that answers). OSError: no Discord."""
    if sys.platform == "win32":
        for i in range(10):
            try:
                return _win_open(rf"\\.\pipe\discord-ipc-{i}")
            except OSError:
                continue
        raise OSError("Discord is not running")
    import socket
    base = next((os.environ[k] for k in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP") if os.environ.get(k)), "/tmp")
    for sub in ("", "app/com.discordapp.Discord/", "snap.discord/"):  # normal, flatpak, snap installs
        for i in range(10):
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                s.connect(os.path.join(base, sub, f"discord-ipc-{i}"))
                return _Sock(s)
            except OSError:
                s.close()
    raise OSError("Discord is not running")


class Presence:
    RETRY = 15.0   # seconds between tries to reach Discord
    MIN_GAP = 5.0  # Discord takes about one status change per 5 s; newer ones wait (only the latest is sent)
    KEEPALIVE = 60.0  # the same status is sent again this often: a Discord that quit or restarted is found

    def __init__(self, client_id=CLIENT_ID, connect=None):
        self.client_id = client_id
        self._connect = connect or open_pipe
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._want = None
        self._enabled = True
        self._stop = False
        self._thread = None
        self._conn = None
        self._sent_key = None  # json of the last status Discord has (None: nothing shown)
        self.connected = False
        self.sent = 0

    # ------------------------------------------------------------ game thread (never blocks)
    def set(self, activity):
        """The status to show (a dict of plain data), or None for none."""
        with self._lock:
            self._want = activity
        self._start()
        self._wake.set()

    @property
    def enabled(self):
        return self._enabled

    @enabled.setter
    def enabled(self, on):
        with self._lock:
            self._enabled = bool(on)
        self._wake.set()

    def close(self):
        """Stop the thread. Never waits on Discord: a thread stuck on a hung pipe just dies with the game (and
        Discord clears the status when the game's pipe closes)."""
        self._stop = True
        self._wake.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=0.3)

    def _start(self):
        if self._thread is None and not self._stop:
            self._thread = threading.Thread(target=self._run, name="discord-presence", daemon=True)
            self._thread.start()

    # ------------------------------------------------------------ worker thread
    def _run(self):
        next_try = 0.0
        last_send = -1e9
        while not self._stop:
            self._wake.wait(timeout=0.25)
            self._wake.clear()
            if self._stop:
                break
            with self._lock:
                want, enabled = self._want, self._enabled
            try:
                if not enabled:
                    if self._conn is not None:  # turned off: clear the status and let go of Discord
                        self._send_activity(None)
                        self._drop()
                    next_try = 0.0  # switched back on: reconnect at once
                    continue
                key = json.dumps(want, sort_keys=True)
                now = time.monotonic()
                if key == self._sent_key and self._conn is not None and now - last_send < self.KEEPALIVE:
                    continue
                if self._conn is None:
                    if now < next_try:
                        continue
                    next_try = now + self.RETRY
                    self._open()
                if now - last_send < self.MIN_GAP:
                    continue
                self._send_activity(want)
                last_send = time.monotonic()
            except Exception as e:  # Discord closed, restarted or answered nonsense: try again later
                _log("dropped:", e)
                self._drop()
                next_try = time.monotonic() + self.RETRY
        self._drop()

    def _open(self):
        conn = self._connect()
        self._conn = conn
        self._sent_key = None
        self._write(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
        op, msg = self._reply()
        if op != OP_FRAME or msg.get("evt") != "READY":
            raise ConnectionError(f"Discord said no: {msg}")
        self.connected = True
        _log("connected")

    def _send_activity(self, activity):
        args = {"pid": os.getpid()}
        if activity:
            args["activity"] = activity
        nonce = str(uuid.uuid4())
        self._write(OP_FRAME, {"cmd": "SET_ACTIVITY", "args": args, "nonce": nonce})
        op, msg = self._reply(nonce)
        if msg.get("evt") == "ERROR":
            _log("status refused:", msg.get("data"))
        self._sent_key = json.dumps(activity, sort_keys=True) if activity else None
        self.sent += 1
        _log("status:", activity)

    def _write(self, op, msg):
        body = json.dumps(msg).encode("utf-8")
        self._conn.write(struct.pack("<II", op, len(body)) + body)

    def _read_exact(self, n):
        out = b""
        while len(out) < n:
            chunk = self._conn.read(n - len(out))
            if not chunk:
                raise ConnectionError("Discord closed the pipe")
            out += chunk
        return out

    def _read(self):
        op, n = struct.unpack("<II", self._read_exact(8))
        return op, json.loads(self._read_exact(n).decode("utf-8")) if n else {}

    def _reply(self, nonce=None):
        """The next frame that answers us (the one with our nonce): pings get a pong, other events are skipped."""
        while True:
            op, msg = self._read()
            if op == OP_PING:
                self._write(OP_PONG, msg)
            elif op == OP_CLOSE:
                raise ConnectionError(f"Discord closed the pipe: {msg}")
            elif nonce is None or msg.get("nonce") == nonce:
                return op, msg

    def _drop(self):
        conn, self._conn = self._conn, None
        self.connected = False
        self._sent_key = None
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------- what the game is doing

_RUN_START = weakref.WeakKeyDictionary()  # world -> unix time its run started (fixed, so Discord's timer runs on)


def status_for(app):
    """The Discord status for the scene on screen: a dict of plain data, or None."""
    from . import i18n
    from .net import MAX_PLAYERS
    from .updater import VERSION
    from .scenes import PlayScene, ResultScene
    from .lobby import LobbyScene, CrashScene
    tr = i18n.tr
    act = {"assets": {"large_image": LOGO, "large_text": f"Gents & Gambits v{VERSION}"}}
    scene = app.scene
    session = getattr(scene, "session", None)
    mode = getattr(session, "mode", "solo")

    def party(n):
        return tr("Solo") if mode == "solo" else tr(f"Co-op {n}/{MAX_PLAYERS}")

    if isinstance(scene, PlayScene):
        w = scene.world
        me = w.player
        where = tr(f"F{w.floor_idx + 1} · Boss Keys {min(3, getattr(w, 'boss_keys', 0))}/3")
        if w.loop:
            where += " · " + tr(f"Loop {w.loop}")
        room = w.room
        ali = room is not None and room.kind == "final" and not getattr(w, "final_beaten", False) and not getattr(w, "over", None)
        if ali or (room is not None and room.kind == "boss" and not room.cleared):
            act["details"] = tr("Boss fight") + " · " + where
        else:
            act["details"] = (me.char["name"] if me is not None else tr("In a run")) + " · " + where
        act["state"] = party(len(w.players) or len(getattr(session, "players", ())))  # a guest: no snapshot yet
        start = _RUN_START.get(w)
        if start is None:
            start = _RUN_START[w] = int(time.time() - w.time)
        act["timestamps"] = {"start": start}
    elif isinstance(scene, (ResultScene, CrashScene)):
        act["details"] = tr("Run over")
    elif isinstance(scene, LobbyScene) and session is not None:
        if mode == "solo":
            act["details"], act["state"] = tr("Choosing a character"), tr("Solo")
        else:
            act["details"], act["state"] = tr("In the lobby"), party(len(session.players))
    else:
        act["details"] = tr("In the main menu")
    return act
