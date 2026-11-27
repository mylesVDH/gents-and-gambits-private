"""Persistent meta progression (Hades-style mirror + unlocks)."""
import json
import os
from .settings import SAVE_PATH
from . import content as C


class Meta:
    def __init__(self, path=SAVE_PATH):
        self.path = path
        self.essence = 0
        self.upgrades = {}
        self.unlocked = [c["id"] for c in C.CHARACTERS if c["cost"] == 0]
        self.runs = 0
        self.wins = 0
        self.best_floor = 0
        self.best_kills = 0
        self.last_char = self.unlocked[0]
        self.difficulty = 1
        self.load()

    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        for k in ("essence", "upgrades", "unlocked", "runs", "wins", "best_floor", "best_kills", "last_char",
                  "difficulty"):
            if k in d:
                setattr(self, k, d[k])

    def save(self):
        d = {k: getattr(self, k) for k in ("essence", "upgrades", "unlocked", "runs", "wins", "best_floor",
                                           "best_kills", "last_char", "difficulty")}
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=2)
        except OSError:
            pass

    def upgrade_cost(self, uid):
        up = next(u for u in C.META_UPGRADES if u["id"] == uid)
        rank = self.upgrades.get(uid, 0)
        if rank >= len(up["costs"]):
            return None
        return up["costs"][rank]

    def buy_upgrade(self, uid):
        cost = self.upgrade_cost(uid)
        if cost is None or self.essence < cost:
            return False
        self.essence -= cost
        self.upgrades[uid] = self.upgrades.get(uid, 0) + 1
        self.save()
        return True

    def unlock(self, cid):
        ch = next(c for c in C.CHARACTERS if c["id"] == cid)
        if cid in self.unlocked or self.essence < ch["cost"]:
            return False
        self.essence -= ch["cost"]
        self.unlocked.append(cid)
        self.save()
        return True

    def bank_run(self, run, victory):
        self.runs += 1
        gained = run.player.essence + (50 if victory else 0)
        self.essence += gained
        if victory:
            self.wins += 1
        self.best_floor = max(self.best_floor, run.floor_idx + 1 + run.loop * len(C.FLOORS))
        self.best_kills = max(self.best_kills, run.stats["kills"])
        self.save()
        return gained
