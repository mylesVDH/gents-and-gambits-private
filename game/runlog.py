"""The run log: a local record of every run, so balance can be measured instead of guessed.

Each finished run adds one JSON line to runlog.jsonl next to the save (the last 300 runs are kept): who played,
how deep they got, what hurt them (damage by enemy and by boss attack), what downed or killed them, and how long
every room took. Nothing is sent anywhere. tools/runstats.py sums up one or more of these files.
"""
import json
import os
import time

SOURCE = None  # what is acting right now (an enemy, a boss engine, a projectile's label); set by the run's loops
KEEP = 300


def label(src):
    """A readable name for what hurt a player: "Pianist", "MENEER X: DESK TOSS", "ALI SHALILEH: dagger+ray"."""
    if src is None:
        return None
    if isinstance(src, str):
        return src
    lb = getattr(src, "log_label", None)
    if lb is not None:
        return lb()
    name = getattr(src, "name", None)
    if not isinstance(name, str) or not name:  # some room objects have a name() method instead (pedestals)
        name = type(src).__name__
    if getattr(src, "boss", False) and getattr(src, "gen", None) is not None and getattr(src, "last_atk", None):
        from .boss_moves import attack_name
        return f"{name}: {attack_name(src.last_atk).rstrip('.')}"
    return name


def path_for(meta_path):
    """runlog.jsonl beside save.json (a test's own save file gets its own log)."""
    d, base = os.path.split(os.path.abspath(meta_path))
    if base == "save.json":
        return os.path.join(d, "runlog.jsonl")
    return os.path.splitext(os.path.abspath(meta_path))[0] + ".runlog.jsonl"


class RunLog:
    def __init__(self, run):
        self.run = run
        self.reset()

    def reset(self):
        self.rooms = []      # finished rooms: floor, kind, seconds there, seconds to clear, damage taken, hits
        self.cur = None      # the room being played
        self.damage = {}     # source -> [damage taken, hits]
        self.downs = []      # every time a player went down (co-op) or died (solo), and to what
        self.last_hit = {}   # pid -> source of their last hit

    # ---------------------------------------------------------------- events
    def room_enter(self, room):
        self.room_leave()
        run = self.run
        self.cur = dict(f=run.floor_idx, sub=getattr(run, "sub", 0), kind=room.kind, t0=run.time, clear=None,
                        dmg=0.0, hits=0)

    def room_clear(self):
        c = self.cur
        if c is not None and c["clear"] is None:
            c["clear"] = round(self.run.time - c["t0"], 1)

    def room_leave(self):
        c = self.cur
        if c is None:
            return
        c["t"] = round(self.run.time - c.pop("t0"), 1)
        c["dmg"] = round(c["dmg"])
        self.rooms.append(c)
        self.cur = None

    def hurt(self, p, src, amount, soft):
        k = src or "?"
        d = self.damage.setdefault(k, [0.0, 0])
        d[0] += amount
        if not soft:
            d[1] += 1
        if self.cur is not None:
            self.cur["dmg"] += amount
            self.cur["hits"] += 0 if soft else 1
        self.last_hit[p.pid] = k

    def downed(self, p):
        run = self.run
        self.downs.append(dict(pid=p.pid, char=p.char["id"], by=self.last_hit.get(p.pid, "?"), f=run.floor_idx,
                               sub=getattr(run, "sub", 0), room=run.room.kind, t=round(run.time)))

    # ---------------------------------------------------------------- summaries
    def killer(self, pid):
        """What took this player down last (None if they never went down)."""
        for d in reversed(self.downs):
            if d["pid"] == pid:
                return d["by"]
        return None

    def top_damage(self, n=3):
        """[(source, share of all damage taken)], biggest first."""
        total = sum(v[0] for v in self.damage.values()) or 1
        top = sorted(self.damage.items(), key=lambda kv: -kv[1][0])[:n]
        return [(k, round(v[0] / total, 3)) for k, v in top if v[0] > 0]

    def record(self):
        run = self.run
        self.room_leave()
        return dict(
            v=_version(), date=time.strftime("%Y-%m-%d %H:%M"), result=run.over or "quit",
            players=len(run.players), difficulty=run.difficulty, cheats=bool(run.options.get("cheats")),
            mode=getattr(run, "mode", "normal"),
            floor=run.floor_idx, sub=getattr(run, "sub", 0), loop=getattr(run, "loop", 0), time=round(run.time),
            kills=run.stats.get("kills", 0), bosses=run.stats.get("bosses", 0),
            damage={k: [round(v[0]), v[1]] for k, v in sorted(self.damage.items(), key=lambda kv: -kv[1][0])},
            downs=self.downs, rooms=self.rooms,
            builds=[dict(char=p.char["id"], items=dict(p.items), active=getattr(p, "active", None),
                         boons=sorted(p.boons), level=getattr(p, "level", 1)) for p in run.players])

    def write(self, meta_path):
        """Add this run to the log file (keeping the last KEEP runs). A loop starts the log over (reset)."""
        try:
            rec = self.record()
            path = path_for(meta_path)
            lines = []
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    lines = [ln for ln in f.read().splitlines() if ln.strip()]
            lines = lines[-(KEEP - 1):] + [json.dumps(rec, ensure_ascii=False, separators=(",", ":"))]
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            os.replace(path + ".tmp", path)
        except (OSError, TypeError, ValueError):
            pass  # the log never gets in the way of the game


def _version():
    try:
        from .updater import VERSION
        return VERSION
    except Exception:
        return "?"
