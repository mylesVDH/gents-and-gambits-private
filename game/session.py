"""A play session (solo / host / client): roster, chat, voice relay and network message routing."""
import os
import re
import struct
import pygame
from .net import Host, Client, PROTOCOL, MAX_PLAYERS, T_JSON, T_VOICE
from .updater import VERSION
from .widgets import Chat
from . import content as C

CHAR_IDS = {c["id"] for c in C.CHARACTERS}
UPGRADE_IDS = {u["id"]: len(u["costs"]) for u in C.META_UPGRADES}


def clean_name(s):
    s = re.sub(r"[^\w \-\.!?']", "", str(s or ""))[:16].strip()
    return s or "Player"


def clean_upgrades(u):
    out = {}
    if isinstance(u, dict):
        for k, v in u.items():
            if k in UPGRADE_IDS and isinstance(v, int):
                out[k] = max(0, min(UPGRADE_IDS[k], v))
    return out


class Session:
    def __init__(self, app, mode, host=None, client=None):
        self.app = app
        self.mode = mode  # solo | host | client
        self.host = host
        self.client = client
        self.chat = Chat(app)
        self.local_pid = 0
        self.players = {}  # pid -> dict(pid, name, char, ready, upgrades)
        self.difficulty = app.meta.difficulty
        self.run_mode = "normal"  # normal | daily (the host picks; clients see it)
        self.options = {}
        self.in_game = False
        self.inputs = {}
        self.error = ""
        self.backlog = []
        m = app.meta
        me = dict(pid=0, name=clean_name(m.settings.get("name")), char=m.last_char, ready=True,
                  upgrades=dict(m.upgrades))
        if mode != "client":
            self.players[0] = me
        self.voice = app.voice
        self.voice.pid = 0
        self.voice.speakers.clear()
        if mode in ("host", "client"):
            self.voice.start()
        else:
            self.voice.stop()

    # ------------------------------------------------------------ factory
    @classmethod
    def solo(cls, app):
        return cls(app, "solo")

    @classmethod
    def hosting(cls, app, port, mode="server"):
        """mode: how friends reach the host (HOST CO-OP picker). server: a 5-letter code through the join-code
        relay; lan: same Wi-Fi only; router: open the port on the router (legacy). The lobby shows the code."""
        host = Host(port)  # may raise OSError (port busy)
        s = cls(app, "host", host=host)
        s.host_mode = mode
        s.ports = s.relay = None
        if mode == "router" and not os.environ.get("GG_NO_UPNP"):  # open the port on the router (game/upnp.py)
            from .upnp import PortOpener
            s.ports = PortOpener(port)
        from .wsrelay import relay_url, RelayHost
        if mode == "server" and relay_url():  # works from any network, phone hotspots too
            s.relay = host.relay = RelayHost()
        return s

    @classmethod
    def joining(cls, app, address, port):
        m = app.meta
        hello = dict(name=clean_name(m.settings.get("name")), char=m.last_char, upgrades=dict(m.upgrades), ver=VERSION)
        from .wsrelay import is_code
        code = address.strip().upper() if is_code(address) else None
        return cls(app, "client", client=Client(address, port, hello, code=code))

    @property
    def online(self):
        return self.mode in ("host", "client")

    @property
    def me(self):
        return self.players.get(self.local_pid)

    def roster(self):
        return [dict(pid=p["pid"], name=p["name"], char=p["char"], upgrades=p["upgrades"])
                for _, p in sorted(self.players.items())]

    def lobby_state(self):
        return {"t": "lobby", "players": [dict(pid=p["pid"], name=p["name"], char=p["char"], ready=p["ready"])
                                          for _, p in sorted(self.players.items())],
                "difficulty": self.difficulty, "run_mode": self.run_mode}

    def pings(self):
        if self.mode == "host":
            return dict(self.host.pings)
        if self.mode == "client" and self.client:
            return {}
        return {}

    # ------------------------------------------------------------- actions
    def send_upgrades(self):
        """A client bought an upgrade: the host plays it with the new ranks."""
        if self.me:
            self.me["upgrades"] = dict(self.app.meta.upgrades)
        if self.mode == "client":
            self.client.send({"t": "lobby_set", "upgrades": dict(self.app.meta.upgrades)})

    def set_char(self, cid):
        if self.me:
            self.me["char"] = cid
        if self.mode == "client":
            self.client.send({"t": "lobby_set", "char": cid, "upgrades": dict(self.app.meta.upgrades)})
        elif self.mode == "host":
            self.host.broadcast(self.lobby_state())

    def set_ready(self, ready):
        if self.me:
            self.me["ready"] = ready
        if self.mode == "client":
            self.client.send({"t": "lobby_set", "ready": bool(ready), "upgrades": dict(self.app.meta.upgrades)})
        elif self.mode == "host":
            self.host.broadcast(self.lobby_state())

    def set_difficulty(self, d):
        self.difficulty = d
        if self.mode == "host":
            self.host.broadcast(self.lobby_state())

    def set_run_mode(self, mode):
        self.run_mode = mode
        if self.mode == "host":
            self.host.broadcast(self.lobby_state())

    def say(self, text):
        text = str(text)[:120]
        name = self.me["name"] if self.me else "?"
        if self.mode == "client":
            self.client.send({"t": "chat", "text": text})
        else:
            self.chat.add(name, text, self.color(self.local_pid))
            if self.mode == "host":
                self.host.broadcast({"t": "chat", "name": name, "text": text, "pid": self.local_pid})

    def color(self, pid):
        from .player import PLAYER_COLORS
        return PLAYER_COLORS[pid % len(PLAYER_COLORS)]

    def kick(self, pid):
        if self.mode == "host" and pid in self.players and pid != 0:
            self.host.kick(pid)
            name = self.players.pop(pid)["name"]
            self.chat.system(f"{name} was kicked.")
            self.host.broadcast({"t": "chat", "name": "", "text": f"{name} was kicked.", "pid": -1})
            self.host.broadcast(self.lobby_state())

    def take_input(self, pid):
        inp = self.inputs.get(pid)
        if inp is None:
            return None
        out = dict(inp)
        inp["pressed"] = set()
        return out

    def close(self):
        if getattr(self, "ports", None) is not None:
            self.ports.close()
        if getattr(self, "relay", None) is not None:  # the join code stops working
            self.relay.close()
        if self.host:
            self.host.close()
        if self.client:
            self.client.close()
        self.voice.stop()
        self.voice.speakers.clear()
        self.app.sound.record = None

    # ---------------------------------------------------------------- poll
    def poll(self):
        """Handle common traffic. Returns game-level events for the active scene: list of (kind, pid, msg)."""
        out, self.backlog = self.backlog, []
        if self.mode == "host":
            for ev in self.host.poll():
                kind = ev[0]
                if kind == "hello":
                    self._on_hello(ev[1], ev[2])
                elif kind == "leave":
                    p = self.players.pop(ev[1], None)
                    self.inputs.pop(ev[1], None)
                    if p:
                        self.chat.system(f"{p['name']} left.")
                        self.app.sound.play("leave")
                        self.host.broadcast({"t": "chat", "name": "", "text": f"{p['name']} left.", "pid": -1})
                        self.host.broadcast(self.lobby_state())
                    out.append(("leave", ev[1], None))
                elif kind == "voice":
                    pid, pkt = ev[1], ev[2]
                    if len(pkt) > 4 and len(pkt) < 2000:
                        pkt = struct.pack(">B", pid) + pkt[1:]
                        self.host.broadcast_voice(pkt, exclude=pid)
                        self.voice.receive(pkt)
                elif kind == "msg":
                    pid, m = ev[1], ev[2]
                    t = m.get("t")
                    if t == "lobby_set" and pid in self.players:
                        if m.get("char") in CHAR_IDS:
                            self.players[pid]["char"] = m["char"]
                        if "ready" in m:
                            self.players[pid]["ready"] = bool(m["ready"])
                        if "upgrades" in m:  # what the client owns now (bought after joining / between runs)
                            self.players[pid]["upgrades"] = clean_upgrades(m.get("upgrades"))
                        self.host.broadcast(self.lobby_state())
                    elif t == "chat" and pid in self.players:
                        text = str(m.get("text", ""))[:120].strip()
                        if text:
                            name = self.players[pid]["name"]
                            self.chat.add(name, text, self.color(pid))
                            self.host.broadcast({"t": "chat", "name": name, "text": text, "pid": pid})
                    elif t == "input":
                        self._on_input(pid, m)
                    else:
                        out.append(("msg", pid, m))
        elif self.mode == "client":
            for kind, m in self.client.poll():
                if kind == T_VOICE:
                    self.voice.receive(m)
                    continue
                t = m.get("t")
                if t == "welcome" and m.get("ver") != VERSION:  # an older host that doesn't check versions
                    self.error = (f"Version mismatch: the host has {('v' + m['ver']) if m.get('ver') else 'an older version'}"
                                  f", you have v{VERSION}. Both need the same version.")
                    out.append(("closed", None, None))
                    continue
                if t == "welcome":
                    self.local_pid = int(m.get("pid", 1))
                    self.voice.pid = self.local_pid
                    self._apply_lobby(m.get("lobby", {}))
                    self.chat.system("Connected! Pick a character and press READY.")
                    self.app.sound.play("join")
                elif t == "lobby":
                    self._apply_lobby(m)
                elif t == "chat":
                    pid = m.get("pid", -1)
                    if pid == -1:
                        self.chat.system(str(m.get("text", ""))[:200])
                    else:
                        self.chat.add(clean_name(m.get("name")), str(m.get("text", ""))[:120], self.color(pid))
                elif t == "reject":
                    self.error = str(m.get("reason", "Rejected by host"))[:300]
                    out.append(("closed", None, None))
                elif t == "bye":
                    self.error = "The host closed the game."
                    out.append(("closed", None, None))
                else:
                    out.append(("msg", 0, m))
            if self.client.state in ("failed", "closed") and not any(o[0] == "closed" for o in out):
                self.error = self.error or self.client.error or "Disconnected"
                out.append(("closed", None, None))
        return out

    def _on_hello(self, conn, m):
        # same game version only: mismatched versions read each other's data wrong (glitches, crashes)
        if m.get("proto") != PROTOCOL or m.get("ver") != VERSION:
            theirs = m.get("ver") or "an older version"
            self.host.reject(conn, f"Version mismatch: the host has v{VERSION}, you have "
                                   f"{'v' + theirs if m.get('ver') else theirs}. Update the game "
                                   f"(Settings > Game > Updates) so you both have the same version.")
            return
        if self.in_game:
            self.host.reject(conn, "Game already in progress - wait for the lobby")
            return
        if len(self.players) >= MAX_PLAYERS:
            self.host.reject(conn, "Lobby is full (8/8)")
            return
        pid = self.host.accept_client(conn)
        if pid is None:
            return
        name = clean_name(m.get("name"))
        taken = {p["name"] for p in self.players.values()}
        base, n = name, 2
        while name in taken:
            name = f"{base[:13]}{n}"
            n += 1
        char = m.get("char") if m.get("char") in CHAR_IDS else C.CHARACTERS[0]["id"]
        self.players[pid] = dict(pid=pid, name=name, char=char, ready=False, upgrades=clean_upgrades(m.get("upgrades")))
        conn.send({"t": "welcome", "pid": pid, "lobby": self.lobby_state(), "ver": VERSION})
        for line in self.chat.lines[-12:]:
            conn.send({"t": "chat", "name": line[0], "text": line[1], "pid": -1 if not line[0] else 0})
        self.chat.system(f"{name} joined.")
        self.app.sound.play("join")
        self.host.broadcast({"t": "chat", "name": "", "text": f"{name} joined.", "pid": -1}, exclude=pid)
        self.host.broadcast(self.lobby_state())

    def _apply_lobby(self, m):
        if not m:
            return
        players = {}
        for p in m.get("players", []):
            pid = int(p.get("pid", 0))
            old = self.players.get(pid, {})
            players[pid] = dict(pid=pid, name=clean_name(p.get("name")), char=p.get("char"),
                                ready=bool(p.get("ready")), upgrades=old.get("upgrades", {}))
        if self.local_pid in players:
            players[self.local_pid]["upgrades"] = dict(self.app.meta.upgrades)
        self.players = players
        self.difficulty = int(m.get("difficulty", self.difficulty))
        rm = m.get("run_mode", "normal")
        self.run_mode = rm if rm in ("normal", "daily") else "normal"

    def _on_input(self, pid, m):
        try:
            mv = m.get("mv", [0, 0])
            aim = m.get("aim", [640, 360])
            inp = self.inputs.setdefault(pid, dict(move=(0, 0), aim=(640, 360), fire=False, pressed=set()))
            inp["move"] = (max(-1.0, min(1.0, float(mv[0]))), max(-1.0, min(1.0, float(mv[1]))))
            inp["aim"] = (float(aim[0]), float(aim[1]))
            inp["fire"] = bool(m.get("fire"))
            allowed = {"dash", "special", "active", "interact", "reload", "blank", "next", "prev", "w1", "w2", "w3",
                       "w4", "strike"}
            inp["pressed"] |= {p for p in m.get("pr", []) if p in allowed}
            inp["focus"] = bool(m.get("fo"))
            if "sx" in m and m["sx"] is not None:
                inp["sx"] = max(-1.0, min(2.0, float(m["sx"])))
            if "boon" in m:
                inp["boon"] = int(m["boon"])
            run = getattr(getattr(self.app, "scene", None), "run", None)  # the host's game (none in the lobby)
            p = run.player_by_id(pid) if run is not None else None
            if p is not None:  # which teammate they spectate while down: their snapshot is cut round that one
                p.spec_i = max(0, min(99, int(m.get("sp", 0))))
        except (TypeError, ValueError, IndexError):
            pass

    # --------------------------------------------------------------- voice
    def ptt_held(self):
        s = self.app.meta.settings
        if self.chat.typing:
            return False
        try:
            code = pygame.key.key_code(s.get("ptt_key", "v"))
            return bool(pygame.key.get_pressed()[code])
        except (ValueError, IndexError, pygame.error):
            return False

    def voice_tick(self, dt):
        if not self.online:
            return
        pkts = self.voice.update(dt, self.ptt_held())
        for pkt in pkts:
            if self.mode == "host":
                self.host.broadcast_voice(pkt)
            elif self.client:
                self.client.send_voice(pkt)
        self.voice.play()
