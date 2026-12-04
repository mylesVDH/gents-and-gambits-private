"""Persistent data: essence, mirror upgrades, unlocks, settings, enemy index, achievements, lifetime stats."""
import json
import os
from .settings import SAVE_PATH, FROZEN
from . import content as C

DEFAULT_SETTINGS = dict(
    name="Player",
    recent_hosts=[],
    master=0.8, music=0.55, sfx=0.8, voice=1.0,
    voice_mode="ptt",        # "open" | "ptt" | "off"
    ptt_key="v",
    mic_device="",           # "" = system default
    mic_gain=1.0,
    vad_threshold=0.06,      # 0..1 of the mic meter
    voice_quality="normal",  # low | normal | high
    noise_gate=True,
    mute_all_voice=False,
    screen_shake=True,
    damage_numbers=True,
    glow_effects=True,       # particle halos, light flashes and smoke (off: lighter on slow PCs)
    lang="en",              # en | zh
    auto_update=True,       # the exe checks GitHub on launch and installs a newer release by itself
    fullscreen=False,
    custom_cursor=True,     # in play: the drawn crosshair instead of the system mouse cursor
    show_hitboxes=False,    # draw enemies' bodies and enemy bullets' hit circles
    show_player_hitbox=False,  # draw your own hit circle (where a bullet hits you)
    discord=True,           # Discord shows what you are doing in the game (game/discord_rpc.py)
    keys={},                # rebound controls: {action: [key names]} (game/controls.py has the defaults)
    hints=True,             # first-time tips
    bullet_style="normal",  # normal | contrast: enemy bullets drawn bright with a dark rim (colour-blind friendly)
    host_mode="server",      # HOST CO-OP: server (join code) | lan (same Wi-Fi) | router (open port, legacy)
    last_host="",            # the address last joined ("" until you join one)
    port=47474,
)

LIFE_KEYS = dict(kills=0, elites=0, runs=0, wins=0, loops=0, deaths=0, revives=0, coop_runs=0, max_items=0,
                 max_gold=0, floors_max=0, jackpots=0, heroic=0, untouchable=0, detention_wins=0, damage=0,
                 mirror_ranks=0, cheat_menu=0, max_coop_size=1, boss_kills={})


def _adopt_old_save(path):
    """The exe keeps its save in %APPDATA%; on the first launch it takes over a save.json lying next to it."""
    import shutil
    import sys
    if not FROZEN or os.path.exists(path):
        return
    old = os.path.join(os.path.dirname(sys.executable), "save.json")
    if os.path.exists(old):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copyfile(old, path)
        except OSError:
            pass


class Meta:
    def __init__(self, path=SAVE_PATH):
        self.path = path
        _adopt_old_save(path)
        self.essence = 0
        self.upgrades = {}
        self.unlocked = [c["id"] for c in C.CHARACTERS if c["cost"] == 0]
        self.runs = 0
        self.wins = 0
        self.best_floor = 0
        self.best_kills = 0
        self.last_char = self.unlocked[0]
        self.difficulty = 1
        self.settings = dict(DEFAULT_SETTINGS)
        self.bestiary = {}      # key -> {"seen": 1, "kills": n}
        self.achievements = {}  # id -> unix time unlocked
        self.life = json.loads(json.dumps(LIFE_KEYS))
        self.last_run = None    # summary of the most recent run, shown on the main menu
        self.hints_seen = []    # first-time tips already shown
        self.daily = None       # today's best daily run: {"day", "floor", "sub", "victory", "time"}
        self.load()

    FIELDS = ("essence", "upgrades", "unlocked", "runs", "wins", "best_floor", "best_kills", "last_char",
              "difficulty", "settings", "bestiary", "achievements", "life", "last_run", "hints_seen", "daily")

    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        for k in self.FIELDS:
            if k not in d:
                continue
            if k == "settings":
                self.settings.update({kk: v for kk, v in d[k].items() if kk in DEFAULT_SETTINGS})
            elif k == "life":
                self.life.update(d[k])
            else:
                setattr(self, k, d[k])

    def save(self):
        d = {k: getattr(self, k) for k in self.FIELDS}
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    # ---------------------------------------------------------------- mirror
    def upgrade_cost(self, uid):
        up = next(u for u in C.META_UPGRADES if u["id"] == uid)
        rank = self.upgrades.get(uid, 0)
        if rank >= len(up["costs"]):
            return None
        return up["costs"][rank]

    def buy_upgrade(self, uid):
        up = next((u for u in C.META_UPGRADES if u["id"] == uid), None)
        if up is not None and up.get("req") and self.upgrades.get(up["req"], 0) < 1:
            return False  # tree: needs rank 1 of the branch's first upgrade
        cost = self.upgrade_cost(uid)
        if cost is None or self.essence < cost:
            return False
        self.essence -= cost
        self.upgrades[uid] = self.upgrades.get(uid, 0) + 1
        self.life["mirror_ranks"] = sum(self.upgrades.values())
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

    # ---------------------------------------------------------------- index
    def see(self, key):
        e = self.bestiary.setdefault(key, {"seen": 1, "kills": 0})
        e["seen"] = 1

    def killed(self, key):
        e = self.bestiary.setdefault(key, {"seen": 1, "kills": 0})
        e["kills"] = e.get("kills", 0) + 1

    # ----------------------------------------------------------------- runs
    def bank(self, essence, victory, floor_reached, kills):
        self.runs += 1
        from . import content as C
        gained = essence + (C.ESSENCE_WIN if victory else 0)
        self.essence += gained
        if victory:
            self.wins += 1
        self.best_floor = max(self.best_floor, floor_reached)
        self.best_kills = max(self.best_kills, kills)
        self.save()
        return gained
