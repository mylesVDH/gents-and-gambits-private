"""Achievements + the tracker that turns gameplay events into lifetime stats and unlocks."""
import time
from . import content as C


def _boss(bid):
    return lambda m: m.life["boss_kills"].get(bid, 0) > 0


def _all_enemies_seen(m):
    keys = [f"enemy:{k}" for k in C.ENEMIES if not k.startswith("_")] + [f"boss:{b}" for b in C.BOSSES]
    return all(k in m.bestiary for k in keys)


# id, name, description, icon sprite, condition(meta) -> bool, progress(meta) -> (cur, goal) or None
ACHIEVEMENTS = [
    ("first_blood", "First Blood", "Kill an enemy", "Pack1/Default", lambda m: m.life["kills"] >= 1,
     lambda m: (m.life["kills"], 1)),
    ("centurion", "Centurion", "Kill 100 enemies", "Pack1/Gangsta", lambda m: m.life["kills"] >= 100,
     lambda m: (m.life["kills"], 100)),
    ("massacre", "Bloodbath", "Kill 1000 enemies", "Pack2/Jason", lambda m: m.life["kills"] >= 1000,
     lambda m: (m.life["kills"], 1000)),
    ("elite_hunter", "Elite Hunter", "Kill 25 elites", "DPack1/Golden David", lambda m: m.life["elites"] >= 25,
     lambda m: (m.life["elites"], 25)),
    ("b_marcel", "Class Dismissed", "Defeat Marcel van Ginkel", "Everyoen/Marcel van Ginkel", _boss("marcel"), None),
    ("b_mario", "Plumbing Problems", "Defeat Mario & David Mario", "Random shit/Mario", _boss("mario"), None),
    ("b_ginkel", "Ginkel Gone", "Defeat David van Ginkel", "DPack1/David van Ginkel", _boss("ginkel"), None),
    ("b_shalileh", "Suit Up", "Defeat Ali Shalileh", "Everyoen/Ali Shalileh", _boss("shalileh"), None),
    ("b_maikel", "Feeling Blue", "Defeat Maikel J. Braas", "Random shit/Maikel-Blaas", _boss("maikel"), None),
    ("b_blaas", "Brain Freeze", "Defeat Maikel-Blaas", "Random shit/Maikel-Blaas", _boss("blaas"), None),
    ("b_arnoud", "Breukelen Point", "Defeat Arnoud van Breukelen", "Everyoen/Arnoud van Breukelen",
     _boss("arnoud"), None),
    ("b_golden", "All That Glitters", "Defeat Golden Arnoud", "Random shit/Golden Arnoud", _boss("golden"), None),
    ("b_celestial", "Blossom.", "Defeat The Celestial", "Celestial/Portrait", _boss("celestial"), None),
    ("b_ali", "Alles Is Yours", "Defeat ALI SHALILEH - ENRAGED", "Final/Ali Enraged", _boss("ali_final"),
     None),
    ("b_dealer", "The House Loses", "Defeat the Blackjack Dealer", "Random shit/Blackjack Dealer", _boss("dealer"),
     None),
    ("b_mikamaid", "Tea Is Served", "Defeat Mika Maid", "Random shit/Mika Maid", _boss("mikamaid"), None),
    ("b_vanmeow", "Nine Lives Down", "Defeat David van Meow", "Random shit/David van Meow", _boss("vanmeow"),
     None),
    ("b_blossom", "Wilted", "Defeat Thierry Blossom", "Random shit/Thierry Blossom", _boss("blossom"), None),
    ("b_kebab", "Last Orders", "Defeat Kebab Glup", "Random shit/Kebab Glup", _boss("kebab"), None),
    ("b_shadow", "Lights On", "Defeat Shadow Ginkel in a Blackout", "Random shit/Shadow Ginkel", _boss("shadow"), None),
    ("graduate", "Checkmate", "Win a run", "Everyoen/Myles van der Ham", lambda m: m.life["wins"] >= 1, None),
    ("loop", "Double Down", "Start a loop after winning", "Pack2/Egg", lambda m: m.life["loops"] >= 1, None),
    ("detention", "High Stakes", "Win a run on Hard or D Mode", "Pack1/Demon",
     lambda m: m.life["detention_wins"] >= 1, None),
    ("hoarder", "Backpack Full", "Hold 20 items in one run", "StreurPack1/Backpack", lambda m: m.life["max_items"] >= 20,
     lambda m: (m.life["max_items"], 20)),
    ("rich", "Golden Boy", "Hold 500 gold at once", "DPack1/Golden David", lambda m: m.life["max_gold"] >= 500,
     lambda m: (m.life["max_gold"], 500)),
    ("jackpot", "Jackpot!", "Win at the slot machine", "StreurPack1/Slots", lambda m: m.life["jackpots"] >= 1, None),
    ("heroic", "Blessed", "Take a Heroic boon", "StreurPack1/Angel Streur", lambda m: m.life["heroic"] >= 1, None),
    ("untouchable", "Untouchable", "Beat a boss without getting hit", "DPack1/Knight",
     lambda m: m.life["untouchable"] >= 1, None),
    ("teamwork", "No Gent Left Behind", "Revive a teammate", "StreurPack1/Angel Streur",
     lambda m: m.life["revives"] >= 1, None),
    ("squad", "The Gang's All Here", "Play co-op with 4+ players", "Everyoen/Joshua Eastell",
     lambda m: m.life["max_coop_size"] >= 4, None),
    ("full_class", "Full House", "Play co-op with 8 players", "Everyoen/Yuhan Peng",
     lambda m: m.life["max_coop_size"] >= 8, None),
    ("void", "Stare Into It", "Reach The Void", "Pack2/I'm watching you", lambda m: m.life["floors_max"] >= 5,
     lambda m: (m.life["floors_max"], 5)),
    ("deep", "Into the Vault", "Reach The Golden Vault", "Random shit/Golden Arnoud", lambda m: m.life["floors_max"] >= 4,
     lambda m: (m.life["floors_max"], 4)),
    ("ballroom", "Shall We Dance", "Reach The Ball Room", "Final/Ali Enraged", lambda m: m.life["floors_max"] >= 6,
     lambda m: (m.life["floors_max"], 6)),
    ("persistent", "Persistent", "Die 10 times", "Pack2/Foggy", lambda m: m.life["deaths"] >= 10,
     lambda m: (m.life["deaths"], 10)),
    ("collector", "Full Roster", "Unlock every character", "Everyoen/Angela Streur",
     lambda m: len(m.unlocked) >= len(C.CHARACTERS), lambda m: (len(m.unlocked), len(C.CHARACTERS))),
    ("mirror", "Self Improvement", "Buy 10 Mirror ranks", "DPack1/David van Essence",
     lambda m: sum(m.upgrades.values()) >= 10, lambda m: (sum(m.upgrades.values()), 10)),
    ("bestiary", "Know Your Enemy", "Encounter every enemy and boss", "Pack2/I'm watching you", _all_enemies_seen,
     lambda m: (len(m.bestiary), len([k for k in C.ENEMIES if not k.startswith("_")]) + len(C.BOSSES))),
    ("cheater", "It's 2018 Again", "Open the cheat menu", "Pack2/Jester", lambda m: m.life["cheat_menu"] >= 1, None),
]
ACH_BY_ID = {a[0]: a for a in ACHIEVEMENTS}


class Tracker:
    """Collects local-player events, updates meta.life / bestiary, unlocks achievements."""

    def __init__(self, meta, sound=None):
        self.meta = meta
        self.sound = sound
        self.popups = []  # [id, time_left]
        self.enabled = True  # disabled for cheated runs (except the cheat achievement)
        self.boss_hits = {}

    def event(self, kind, **d):
        m = self.meta
        life = m.life
        if kind == "seen":
            m.see(d["key"])
        elif kind == "kill":
            m.killed(d["key"])
            if self.enabled:
                life["kills"] += 1
                if d.get("elite"):
                    life["elites"] += 1
        elif kind == "boss_kill" and self.enabled:
            bk = life["boss_kills"]
            bk[d["bid"]] = bk.get(d["bid"], 0) + 1
            if d.get("hits", 1) == 0:
                life["untouchable"] += 1
        elif not self.enabled and kind != "cheat_menu":
            return
        elif kind == "revive":
            life["revives"] += 1
        elif kind == "jackpot":
            life["jackpots"] += 1
        elif kind == "heroic":
            life["heroic"] += 1
        elif kind == "status":
            life["max_items"] = max(life["max_items"], d.get("items", 0))
            life["max_gold"] = max(life["max_gold"], d.get("gold", 0))
            life["floors_max"] = max(life["floors_max"], d.get("floor", 0))
        elif kind == "run_end":
            life["runs"] += 1
            if d.get("victory"):
                life["wins"] += 1
                if d.get("difficulty", 0) >= 2:
                    life["detention_wins"] += 1
            else:
                life["deaths"] += 1
            if d.get("players", 1) > 1:
                life["coop_runs"] += 1
        elif kind == "coop":
            life["max_coop_size"] = max(life["max_coop_size"], d.get("players", 1))
        elif kind == "loop":
            life["loops"] += 1
        elif kind == "cheat_menu":
            life["cheat_menu"] += 1
        self.check()

    def check(self):
        m = self.meta
        new = False
        for aid, name, desc, icon, cond, prog in ACHIEVEMENTS:
            if aid in m.achievements:
                continue
            try:
                ok = cond(m)
            except (KeyError, TypeError):
                ok = False
            if ok:
                m.achievements[aid] = int(time.time())
                self.popups.append([aid, 4.0])
                new = True
                if self.sound:
                    self.sound.play("achievement")
        if new:
            m.save()

    def update(self, dt):
        for p in self.popups:
            p[1] -= dt
        self.popups = [p for p in self.popups if p[1] > 0][:4]
