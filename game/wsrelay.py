"""Join codes through the relay (relay/relay.py): friends join a host by a short code from any network.

Both sides only connect OUT to the relay over a web socket. Each game connection is bridged to a local socket pair,
so net.Conn sees an ordinary socket and the game protocol is unchanged. Standard library only (ssl for wss://).
"""
import base64
import hashlib
import os
import queue
import re
import socket
import ssl
import struct
import threading
import time
from urllib.parse import urlparse

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"  # RFC 6455: proxies (Render / Cloudflare) check the accept key with it


def accept_key(key):
    """The Sec-WebSocket-Accept answer for a client's Sec-WebSocket-Key."""
    return base64.b64encode(hashlib.sha1(key.encode() + GUID).digest()).decode()


# The relay this build uses (set after deploying relay/, see relay/README.md). GG_RELAY overrides it (tests, testing a
# new relay); an empty URL turns join codes off and the lobby works exactly as before.
RELAY_URL = "wss://gents-relay.onrender.com"  # Render free plan (render.yaml), Frankfurt
CODE_RX = re.compile(r"^[A-Za-z2-9]{5}$")
WAKE_TIMEOUT = 90.0  # a free relay (Render) sleeps after 15 idle minutes and takes up to a minute to wake: the host waits


def relay_url():
    return os.environ.get("GG_RELAY", RELAY_URL).strip()


def is_code(text):
    """A join code (5 letters/digits, no dots or colons) rather than an address."""
    return bool(CODE_RX.match(text.strip())) and bool(relay_url())


class WS:
    """A minimal blocking web socket client (RFC 6455): binary and text frames, ping/pong, close."""

    def __init__(self, url, timeout=8.0):
        u = urlparse(url)
        secure = u.scheme == "wss"
        port = u.port or (443 if secure else 80)
        raw = socket.create_connection((u.hostname, port), timeout=timeout)
        if secure:
            raw = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        raw.sendall((f"GET {path} HTTP/1.1\r\nHost: {u.hostname}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                     f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = raw.recv(4096)
            if not chunk:
                raise OSError("the relay closed the connection")
            head += chunk
            if len(head) > 16384:
                raise OSError("bad answer from the relay")
        head, self.rest = head.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] or accept_key(key).encode() not in head:
            raise OSError("the relay refused the connection")
        raw.settimeout(None)
        self.sock = raw
        self.lock = threading.Lock()
        self.closed = False

    def _read(self, n):
        out = b""
        if self.rest:
            out, self.rest = self.rest[:n], self.rest[n:]
        while len(out) < n:
            chunk = self.sock.recv(max(4096, n - len(out)))
            if not chunk:
                raise OSError("closed")
            out += chunk
        if len(out) > n:
            self.rest = out[n:] + self.rest
            out = out[:n]
        return out

    def send(self, data, opcode=0x2):
        n = len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        m = (mask * (n // 4 + 1))[:n]
        body = (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big") if n else b""
        with self.lock:
            self.sock.sendall(head + mask + body)

    def text(self, s):
        self.send(s.encode(), 0x1)

    def recv(self):
        """(opcode, bytes) of the next message; raises OSError when the connection is gone."""
        buf, first = b"", None
        while True:
            h = self._read(2)
            op, n, fin = h[0] & 0x0F, h[1] & 0x7F, h[0] & 0x80
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            data = self._read(n) if n else b""
            if op == 0x8:
                raise OSError("closed")
            if op == 0x9:
                self.send(data, 0xA)
                continue
            if op == 0xA:
                continue
            if op:
                first = op
            buf += data
            if fin:
                return first or 0x2, buf

    def close(self):
        if not self.closed:
            self.closed = True
            try:
                self.send(b"", 0x8)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass


def bridge(ws):
    """A local socket that carries this web socket's binary messages both ways (for net.Conn)."""
    game_side, pump_side = socket.socketpair()

    def down():  # relay -> game
        try:
            while True:
                op, data = ws.recv()
                if op == 0x2 and data:
                    pump_side.sendall(data)
        except OSError:
            pass
        _shut(pump_side)
        ws.close()

    def up():  # game -> relay
        try:
            while True:
                data = pump_side.recv(262144)
                if not data:
                    break
                ws.send(data)
        except OSError:
            pass
        ws.close()
        _shut(pump_side)

    threading.Thread(target=down, daemon=True).start()
    threading.Thread(target=up, daemon=True).start()
    return game_side


def _shut(s):
    try:
        s.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        s.close()
    except OSError:
        pass


def _url(path):
    return relay_url().rstrip("/") + path


class RelayHost:
    """The host's line to the relay: gets a join code, then a bridged socket for every friend who uses it."""

    def __init__(self):
        self.code = None
        self.state = "connecting"   # connecting | ready | failed
        self.error = ""
        self.new = queue.Queue()
        self.ws = None
        self.started = time.monotonic()
        threading.Thread(target=self._run, daemon=True).start()

    def waking(self):
        """True while a sleeping relay (free hosting) is still starting up: the lobby says so."""
        return self.state == "connecting" and time.monotonic() - self.started > 3

    def _run(self):
        try:
            self.ws = WS(_url("/host"), timeout=WAKE_TIMEOUT)
            op, msg = self.ws.recv()
            text = msg.decode("utf-8", "replace")
            if not text.startswith("CODE "):
                raise OSError(text.replace("ERR ", "") or "no code from the relay")
            self.code = text.split(" ", 1)[1].strip()
            self.state = "ready"
            while True:
                op, msg = self.ws.recv()
                text = msg.decode("utf-8", "replace")
                if text.startswith("NEW "):
                    threading.Thread(target=self._accept, args=(text.split(" ", 1)[1].strip(),),
                                     daemon=True).start()
        except OSError as e:
            if self.state != "closed":
                self.error = f"Join codes are unavailable ({e})"
                self.state = "failed"

    def _accept(self, fid):
        try:
            ws = WS(_url(f"/accept/{self.code}/{fid}"))
        except OSError:
            return
        self.new.put(bridge(ws))

    def take(self):
        """Sockets of friends who joined by code since the last call."""
        out = []
        while True:
            try:
                out.append(self.new.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        self.state = "closed"
        if self.ws is not None:
            self.ws.close()


def join_socket(code, timeout=20.0):
    """Connect to the host behind this code; returns a bridged socket, raises OSError with a readable reason."""
    ws = WS(_url(f"/join/{code.strip().upper()}"), timeout=WAKE_TIMEOUT)  # the server may be waking up
    ws.sock.settimeout(timeout)
    op, msg = ws.recv()
    text = msg.decode("utf-8", "replace")
    if text != "OK":
        ws.close()
        raise OSError(text.replace("ERR ", "") or "the relay said no")
    ws.sock.settimeout(None)
    return bridge(ws)
