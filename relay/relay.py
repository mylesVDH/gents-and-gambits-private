"""Gents & Gambits relay: lets friends join a host by a short code, through any network (phone hotspots too).

Both sides only connect OUT to this relay, so nobody has to open a port. Everything runs over web sockets, so it can be
hosted almost anywhere (Fly.io, Render, any small server). Python 3.9+, standard library only.

    python relay.py [--port 8080]          (the PORT environment variable wins, as hosting services set it)

Routes (web socket upgrades):
    /host              the host's control line: the relay answers "CODE <code>", later "NEW <id>" per friend joining
    /join/<code>       a friend: answered "OK" once the host has picked up (then raw game bytes), or "ERR <why>"
    /accept/<code>/<id>  the host's data line for one friend: paired with that friend, then raw game bytes
    GET /              "ok" (health checks)
The relay never looks inside the game data: it passes binary frames from one side to the other.
"""
import argparse
import asyncio
import base64
import hashlib
import os
import random
import struct
import time

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"  # RFC 6455: proxies (Render / Cloudflare) check the accept key with it


def accept_key(key):
    """The Sec-WebSocket-Accept answer for a client's Sec-WebSocket-Key."""
    return base64.b64encode(hashlib.sha1(key.encode() + GUID).digest()).decode()


ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
CODE_LEN = 5
MAX_ROOMS = 2000
MAX_FRAME = 8 * 1024 * 1024
JOIN_WAIT = 15.0        # seconds a friend waits for the host to pick up
PING_EVERY = 20.0       # keeps idle connections alive through proxies

rooms = {}              # code -> Room


class Room:
    def __init__(self, code, ws):
        self.code = code
        self.ws = ws
        self.next_id = 1
        self.waiting = {}   # id -> (friend ws, future set when the host's data line arrives)
        self.made = time.time()


# --------------------------------------------------------------------------- minimal web socket server
class WS:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer
        self.closed = False

    async def send(self, opcode, data):
        if self.closed:
            return
        n = len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([n])
        elif n < 65536:
            head += bytes([126]) + struct.pack(">H", n)
        else:
            head += bytes([127]) + struct.pack(">Q", n)
        try:
            self.w.write(head + data)
            await self.w.drain()
        except (ConnectionError, OSError):
            self.closed = True

    async def text(self, s):
        await self.send(0x1, s.encode())

    async def recv(self):
        """The next data message as (opcode, bytes); None when the connection is gone."""
        buf, first_op = b"", None
        while True:
            try:
                h = await self.r.readexactly(2)
                op, n = h[0] & 0x0F, h[1] & 0x7F
                fin, masked = h[0] & 0x80, h[1] & 0x80
                if n == 126:
                    n = struct.unpack(">H", await self.r.readexactly(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", await self.r.readexactly(8))[0]
                if n > MAX_FRAME:
                    return None
                mask = await self.r.readexactly(4) if masked else None
                data = await self.r.readexactly(n)
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                return None
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data)) if n < 4096 else _unmask(data, mask)
            if op == 0x8:  # close
                return None
            if op == 0x9:  # ping
                await self.send(0xA, data)
                continue
            if op == 0xA:  # pong
                continue
            if op != 0x0:
                first_op = op
            buf += data
            if fin:
                return first_op or 0x2, buf

    async def close(self):
        if not self.closed:
            await self.send(0x8, b"")
            self.closed = True
        try:
            self.w.close()
        except Exception:
            pass


def _unmask(data, mask):
    m = (mask * (len(data) // 4 + 1))[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(len(data), "big")


async def handshake(reader, writer):
    """Reads the HTTP request. Returns (path, ws) for a web socket, or None (plain GET answered / bad request)."""
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        writer.close()
        return None
    lines = head.decode("latin-1").split("\r\n")
    parts = lines[0].split(" ")
    path = parts[1] if len(parts) > 1 else "/"
    hdr = {}
    for ln in lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            hdr[k.strip().lower()] = v.strip()
    key = hdr.get("sec-websocket-key")
    if "websocket" not in hdr.get("upgrade", "").lower() or not key:
        body = b"ok"
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\nConnection: close\r\n\r\n"
                     + body)
        try:
            await writer.drain()
        except ConnectionError:
            pass
        writer.close()
        return None
    accept = accept_key(key)
    writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    await writer.drain()
    return path, WS(reader, writer)


async def keepalive(ws):
    while not ws.closed:
        await asyncio.sleep(PING_EVERY)
        await ws.send(0x9, b"")


async def pipe(a, b):
    """Binary frames from a to b until either side goes."""
    while True:
        m = await a.recv()
        if m is None or b.closed:
            break
        await b.send(0x2, m[1])
    await a.close()
    await b.close()


# --------------------------------------------------------------------------- routes
async def on_host(ws):
    if len(rooms) >= MAX_ROOMS:
        await ws.text("ERR the relay is full, try again in a minute")
        return await ws.close()
    code = "".join(random.choice(ALPHABET) for _ in range(CODE_LEN))
    while code in rooms:
        code = "".join(random.choice(ALPHABET) for _ in range(CODE_LEN))
    room = rooms[code] = Room(code, ws)
    await ws.text("CODE " + code)
    try:
        while True:
            m = await ws.recv()  # the host says nothing on this line; it only closes it when the lobby ends
            if m is None:
                break
    finally:
        rooms.pop(code, None)
        for friend, fut in list(room.waiting.values()):
            if not fut.done():
                fut.set_result(None)
        await ws.close()


async def on_join(ws, code):
    room = rooms.get(code.upper())
    if room is None:
        await ws.text("ERR no game with that code (check it, or ask the host for a new one)")
        return await ws.close()
    fid = room.next_id
    room.next_id += 1
    fut = asyncio.get_running_loop().create_future()
    room.waiting[fid] = (ws, fut)
    await room.ws.text(f"NEW {fid}")
    try:
        host_line = await asyncio.wait_for(fut, JOIN_WAIT)
    except asyncio.TimeoutError:
        host_line = None
    room.waiting.pop(fid, None)
    if host_line is None:
        await ws.text("ERR the host didn't pick up")
        return await ws.close()
    await ws.text("OK")
    await asyncio.gather(pipe(ws, host_line), pipe(host_line, ws))


async def on_accept(ws, code, fid):
    room = rooms.get(code.upper())
    entry = room.waiting.get(fid) if room else None
    if entry is None or entry[1].done():
        return await ws.close()
    entry[1].set_result(ws)
    while not ws.closed:  # the friend's coroutine does the piping; keep this connection open until it ends
        await asyncio.sleep(1.0)


async def handle(reader, writer):
    hs = await handshake(reader, writer)
    if hs is None:
        return
    path, ws = hs
    ka = asyncio.ensure_future(keepalive(ws))
    try:
        parts = [p for p in path.split("?")[0].split("/") if p]
        if parts == ["host"]:
            await on_host(ws)
        elif len(parts) == 2 and parts[0] == "join":
            await on_join(ws, parts[1])
        elif len(parts) == 3 and parts[0] == "accept" and parts[2].isdigit():
            await on_accept(ws, parts[1], int(parts[2]))
        else:
            await ws.close()
    finally:
        ka.cancel()
        await ws.close()


async def main(port):
    server = await asyncio.start_server(handle, "0.0.0.0", port, limit=64 * 1024)
    print(f"relay listening on port {port}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()
    asyncio.run(main(int(os.environ.get("PORT", a.port))))
