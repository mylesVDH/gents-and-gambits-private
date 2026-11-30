"""Peer-hosted networking (one player hosts, up to 7 others join by IP).

Wire format: [u32 length][u8 type][payload]
  type 0: zlib-compressed UTF-8 JSON object   (game/lobby messages)
  type 1: raw voice frame                     (relayed through the host)
Only JSON and raw bytes ever cross the wire -- nothing is unpickled or executed.
"""
import json
import socket
import struct
import threading
import time
import zlib

PROTOCOL = "alles-1"
DEFAULT_PORT = 47474
MAX_PLAYERS = 8
MAX_MSG = 4 * 1024 * 1024
T_JSON, T_VOICE = 0, 1


def pack_json(obj):
    data = zlib.compress(json.dumps(obj, separators=(",", ":")).encode("utf-8"), 3)
    return struct.pack(">IB", len(data) + 1, T_JSON) + data


def pack_voice(data):
    return struct.pack(">IB", len(data) + 1, T_VOICE) + data


def local_ips():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:  # finds the LAN address of the default route; UDP connect sends no packets
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.254.254.254", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    ips.discard("127.0.0.1")
    return sorted(ips) or ["127.0.0.1"]


class Conn:
    """One framed, non-blocking TCP connection."""

    def __init__(self, sock, addr=None):
        self.sock = sock
        self.addr = addr
        self.sock.setblocking(False)
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self.rbuf = bytearray()
        self.wbuf = bytearray()
        self.closed = False
        self.bytes_out = 0
        self.bytes_in = 0

    def send(self, obj):
        self.send_raw(pack_json(obj))

    def send_voice(self, data):
        if len(self.wbuf) < 256 * 1024:  # drop voice instead of building lag
            self.send_raw(pack_voice(data))

    def send_raw(self, frame):
        if self.closed:
            return
        self.wbuf += frame
        self.flush()

    def flush(self):
        while self.wbuf and not self.closed:
            try:
                n = self.sock.send(self.wbuf[:65536])
            except (BlockingIOError, InterruptedError):
                return
            except OSError:
                self.close()
                return
            if n <= 0:
                return
            self.bytes_out += n
            del self.wbuf[:n]
        if len(self.wbuf) > 16 * MAX_MSG:
            self.close()

    def poll(self):
        """Returns a list of (type, payload) where payload is a dict (json) or bytes (voice)."""
        out = []
        if self.closed:
            return out
        while True:
            try:
                chunk = self.sock.recv(262144)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                self.close()
                break
            if not chunk:
                self.close()
                break
            self.bytes_in += len(chunk)
            self.rbuf += chunk
        while len(self.rbuf) >= 5:
            (length,) = struct.unpack(">I", self.rbuf[:4])
            if length <= 0 or length > MAX_MSG:
                self.close()
                break
            if len(self.rbuf) < 4 + length:
                break
            kind = self.rbuf[4]
            payload = bytes(self.rbuf[5:4 + length])
            del self.rbuf[:4 + length]
            if kind == T_JSON:
                try:
                    dec = zlib.decompressobj()
                    raw = dec.decompress(payload, 8 * MAX_MSG)  # bounded: no zip bombs
                    if dec.unconsumed_tail:
                        continue
                    obj = json.loads(raw.decode("utf-8"))
                except (zlib.error, ValueError, UnicodeDecodeError):
                    continue
                if isinstance(obj, dict):
                    out.append((T_JSON, obj))
            elif kind == T_VOICE:
                out.append((T_VOICE, payload))
        self.flush()
        return out

    def close(self):
        if not self.closed:
            self.closed = True
            try:
                self.sock.close()
            except OSError:
                pass


class Host:
    """Listen server. Player id 0 is the host itself; clients get 1..7."""

    def __init__(self, port=DEFAULT_PORT):
        self.port = port
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("0.0.0.0", port))
        self.listener.listen(8)
        self.listener.setblocking(False)
        self.clients = {}   # pid -> Conn (handshaken)
        self.pending = []   # Conns waiting for hello
        self.accepting = True
        self.ping_t = 0.0
        self.pings = {}     # pid -> ms
        self.relay = None   # wsrelay.RelayHost: friends who join by code arrive through it

    def free_id(self):
        for i in range(1, MAX_PLAYERS):
            if i not in self.clients:
                return i
        return None

    def poll(self):
        """Returns list of events: ("hello", conn, msg) | ("msg", pid, msg) | ("voice", pid, bytes) | ("leave", pid)."""
        events = []
        while True:
            try:
                sock, addr = self.listener.accept()
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
            c = Conn(sock, addr)
            c.joined_at = time.time()
            self.pending.append(c)
        if self.relay is not None:  # friends who joined by code (an ordinary socket, bridged to the relay)
            for sock in self.relay.take():
                c = Conn(sock, ("relay", 0))
                c.joined_at = time.time()
                self.pending.append(c)
        for c in list(self.pending):
            for kind, m in c.poll():
                if kind == T_JSON and m.get("t") == "hello":
                    self.pending.remove(c)
                    events.append(("hello", c, m))
                    break
            if c in self.pending and (c.closed or time.time() - c.joined_at > 10):
                c.close()
                self.pending.remove(c)
        for pid, c in list(self.clients.items()):
            for kind, m in c.poll():
                if kind == T_JSON:
                    if m.get("t") == "pong":
                        self.pings[pid] = int((time.time() - m.get("ts", time.time())) * 1000)
                    else:
                        events.append(("msg", pid, m))
                else:
                    events.append(("voice", pid, m))
            if c.closed:
                del self.clients[pid]
                self.pings.pop(pid, None)
                events.append(("leave", pid))
        now = time.time()
        if now - self.ping_t > 1.0:
            self.ping_t = now
            self.broadcast({"t": "ping", "ts": now})
        return events

    def accept_client(self, conn):
        pid = self.free_id()
        if pid is None or not self.accepting:
            conn.send({"t": "reject", "reason": "Lobby is full" if pid is None else "Game already in progress"})
            conn.flush()
            conn.close()
            return None
        self.clients[pid] = conn
        return pid

    def reject(self, conn, reason):
        conn.send({"t": "reject", "reason": reason})
        conn.flush()
        conn.close()

    def broadcast(self, obj, exclude=None):
        frame = pack_json(obj)
        for pid, c in self.clients.items():
            if pid != exclude:
                c.send_raw(frame)

    def send(self, pid, obj):
        c = self.clients.get(pid)
        if c:
            c.send(obj)

    def broadcast_voice(self, data, exclude=None):
        for pid, c in self.clients.items():
            if pid != exclude:
                c.send_voice(data)

    def kick(self, pid, reason="Kicked by host"):
        c = self.clients.pop(pid, None)
        if c:
            c.send({"t": "reject", "reason": reason})
            c.flush()
            c.close()

    def close(self):
        for c in list(self.clients.values()) + self.pending:
            try:
                c.send({"t": "bye"})
                c.flush()
            except OSError:
                pass
            c.close()
        self.clients.clear()
        try:
            self.listener.close()
        except OSError:
            pass


class Client:
    """Connects in a background thread so the UI never freezes."""

    def __init__(self, host, port, hello, code=None):
        self.host, self.port = host, port
        self.code = code  # join through the relay with this code instead of connecting to host:port
        self.hello = hello
        self.state = "connecting"   # connecting | connected | failed | closed
        self.error = ""
        self.conn = None
        self.pid = None
        self.ping = 0
        threading.Thread(target=self._connect, daemon=True).start()

    def _connect(self):
        try:
            if self.code:
                from .wsrelay import join_socket
                s = join_socket(self.code)
            else:
                s = socket.create_connection((self.host, self.port), timeout=6)
        except OSError as e:
            self.error = f"Could not connect: {e.strerror or e}"
            self.state = "failed"
            return
        self.conn = Conn(s, (self.host, self.port))
        self.conn.send(dict(self.hello, t="hello", proto=PROTOCOL))
        self.state = "connected"

    def poll(self):
        if self.state != "connected":
            return []
        out = []
        for kind, m in self.conn.poll():
            if kind == T_JSON and m.get("t") == "ping":
                self.conn.send({"t": "pong", "ts": m.get("ts")})
                continue
            out.append((kind, m))
        if self.conn.closed:
            self.state = "closed"
            if not self.error:
                self.error = "Connection to host lost"
        return out

    def send(self, obj):
        if self.state == "connected":
            self.conn.send(obj)

    def send_voice(self, data):
        if self.state == "connected":
            self.conn.send_voice(data)

    def close(self):
        if self.conn:
            try:
                self.conn.send({"t": "bye"})
                self.conn.flush()
            except OSError:
                pass
            self.conn.close()
        self.state = "closed"
