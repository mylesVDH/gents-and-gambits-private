"""Team quests: the quest pool, the quest-only upgrades and the run's quest log.

Main quests are free and have no handicap (the team holds 2 at a time). A Greater quest puts a handicap on the run
while it is active and pays a quest-only upgrade (1 at a time).
"""

import random

from . import content as C
from .settings import GOLD
from .util import V

# track: what the quest counts. target: its base number (0 when it is a yes/no objective). {0} in desc = the target.
MAIN = {
    "elites": dict(name="Elite Hunter", desc="Kill {0} elites", fail="", track="elites", target=12),
    "exterminator": dict(name="Exterminator", desc="Kill {0} enemies", fail="", track="kills", target=250),
    "treasure": dict(name="Treasure Hunter", desc="Open {0} chests", fail="", track="chests", target=4),
    "untouchable": dict(name="Untouchable", desc="Beat the next boss with nobody hit during the fight",
                        fail="Fails if anyone is hit in the boss fight", track="boss_clean", target=0),
    "nobody": dict(name="Nobody Left Behind", desc="Finish the next floor with nobody going down",
                   fail="Fails if anyone goes down", track="no_down", target=0),
    "sweep": dict(name="Clean Sweep", desc="Clear every room of the next floor before its last boss dies",
                  fail="Fails if the last boss dies with a room uncleared", track="sweep", target=0),
    "speedrun": dict(name="Speedrunner", desc="Reach a new boss room within {0} seconds of the floor starting or the last boss dying",
                     fail="Fails when the time runs out", track="speed", target=150),
}

GREATER = {
    "bloodmoon": dict(name="Blood Moon", desc="Finish the next floor with nobody going down",
                      fail="Fails if anyone goes down", track="no_down", target=0,
                      handicap="Enemies deal +30% damage", mod={"enemy_dmg": 1.3}),
    "elitenight": dict(name="Elite Night", desc="Kill {0} elites", fail="Fails at the next board",
                       track="elites", target=20, handicap="Elites spawn 3x as often", mod={"elite": 3.0}),
    "famine": dict(name="Famine", desc="Beat the next floor's last boss", fail="Cannot fail: ends at the next board",
                   track="survive", target=0, handicap="All healing is halved", mod={"heal": 0.5}),
    "glass": dict(name="Glass Bones", desc="Beat the next floor's last boss", fail="Cannot fail: ends at the next board",
                  track="survive", target=0, handicap="Everyone's max HP -30%", mod={"max_hp": 0.7}),
    "rush": dict(name="Rush Hour", desc="Clear every room of the next floor", fail="Fails if a floor ends with a room uncleared",
                 track="sweep", target=0, handicap="Enemies move and shoot 25% faster", mod={"enemy_speed": 1.25}),
    "ironbosses": dict(name="Iron Bosses", desc="Beat the next {0} bosses with nobody going down",
                       fail="Fails if anyone goes down, or the next board comes first", track="no_down", target=3,
                       handicap="Bosses have +40% HP (not The Celestial or Ali)", mod={"boss_hp": 1.4}),
}

# rewards, paid to every player at a board. Tuned with tools/balance.py and tools/danger.py (--no-quests is the
# baseline): the god-bot finishes every quest, so its build is the upper bound of what quests add. The texts say the
# numbers ("twice the coins", "a quarter of a level of XP"): ui.quest_reward_line and the 0.17 notes in changelog.py.
GOLD_BASE, GOLD_FLOOR = 30, 15  # a main quest: GOLD_BASE + GOLD_FLOOR x the floor index in coins
GREATER_GOLD = 2.0  # a Greater quest pays this many times a main quest's coins
XP_SHARE = {"main": 0.25, "greater": 0.25}  # a share of each player's current level

# quest-only upgrades (rarity "quest", defined in content.ITEMS; never in a normal draw)
QUEST_ITEMS = ["qshirt", "qstandard", "qbarrels", "qunbreak", "qledger", "qmaster", "qtrophy", "qmedal", "qboots",
               "qovertime", "qmap"]


class QuestLog:
    """A run's quests. active: {"id", "kind": "main"|"greater", "p": progress, "n": target, "state":
    "active"|"done"|"failed", "why": fail text}. offers: [[quest id, kind]] on the board."""

    def __init__(self, run):
        self.run = run
        self.active = []
        self.offers = []

    # ------------------------------------------------------------------ helpers
    def _def(self, q):
        return (GREATER if q["kind"] == "greater" else MAIN)[q["id"]]

    def _live(self):
        return [q for q in self.active if q["state"] == "active"]

    def _target(self, d):
        run = self.run
        n = d["target"]
        if d["track"] in ("elites", "kills"):
            n *= run.coop()["count"]
        if n and d["track"] in ("elites", "kills", "chests") and any(p.items.get("qmaster") for p in run.players):
            n *= 0.75
        return max(1, round(n)) if n else 0

    def _recalc(self):
        for p in self.run.players:
            p.recalc()

    def _done(self, q):
        q["state"] = "done"
        self.run.toast("QUEST COMPLETE · claim it at the board", (255, 215, 90))
        if q["kind"] == "greater":
            self._recalc()

    def _fail(self, q, why):
        q["state"], q["why"] = "failed", why
        self.run.toast(f"QUEST FAILED · {why}", (255, 110, 110))
        if q["kind"] == "greater":
            self._recalc()

    # ------------------------------------------------------------------ public
    def take(self, qid):
        """Accept an offered quest if its slot is free (2 main, 1 Greater). True when taken."""
        offer = next((o for o in self.offers if o[0] == qid), None)
        if offer is None:
            return False
        kind = offer[1]
        if len([q for q in self._live() if q["kind"] == kind]) >= (1 if kind == "greater" else 2):
            return False
        d = (GREATER if kind == "greater" else MAIN)[qid]
        self.offers.remove(offer)
        self.active.append(dict(id=qid, kind=kind, p=0, n=self._target(d), state="active", why=""))
        if kind == "greater":
            self._recalc()
        return True

    def mod(self, name):
        """The active Greater quest's handicap on this stat (1.0 when there is none)."""
        m = 1.0
        for q in self.active:
            if q["kind"] == "greater" and q["state"] == "active":
                m *= GREATER[q["id"]]["mod"].get(name, 1.0)
        return m

    def event(self, kind, **d):
        live = self._live()
        if not live:
            return
        run = self.run
        for q in live:
            df = self._def(q)
            tr = df["track"]
            if kind == "kill":
                if tr == "kills" or (tr == "elites" and d.get("elite")):
                    q["p"] += 1
                    if q["p"] >= q["n"]:
                        self._done(q)
            elif kind == "chest" and tr == "chests":
                q["p"] += 1
                if q["p"] >= q["n"]:
                    self._done(q)
            elif kind == "hit" and tr == "boss_clean":
                if run.final is not None or any(e.boss and not e.dead for e in run.enemies):
                    self._fail(q, "someone was hit in the boss fight")
            elif kind == "down" and tr == "no_down":
                self._fail(q, "someone went down")
            elif kind == "boss_kill":
                if tr == "boss_clean":
                    self._done(q)
                elif q["id"] == "ironbosses":
                    q["p"] += 1
                    if q["p"] >= q["n"]:
                        self._done(q)
            elif kind == "floor_end" and tr == "sweep" and not d.get("all_cleared", True):
                self._fail(q, "a room was left uncleared")
            elif kind == "boss_room" and tr == "speed" and d.get("sub_time", 0.0) > df["target"]:
                self._fail(q, "too slow to the boss room")
            elif kind == "tick" and tr == "speed" and not run.boss_room_reached and                     run.time - getattr(run, "boss_clock", 0.0) > df["target"]:
                self._fail(q, "too slow to the boss room")

    def on_loop(self):
        """The run loops: a Greater quest still running is over, so its handicap ends (main quests carry on)."""
        for q in self._live():
            if q["kind"] == "greater":
                self._fail(q, "not finished in time")

    def on_board(self):
        """The next board: what only had to hold until now is done; a Greater still running ran out of time."""
        for q in self._live():
            if q["id"] != "ironbosses" and self._def(q)["track"] in ("no_down", "sweep", "speed", "survive"):
                self._done(q)  # (Iron Bosses is done by its 3rd boss, not by the board)
        for q in self._live():
            if q["kind"] == "greater":
                self._fail(q, "not finished in time")

    # ------------------------------------------------------------------ the board
    def view(self):
        """What a co-op client needs to draw the quest panel and the board: plain lists, no objects."""
        return {"a": [[q["id"], q["kind"], q["p"], q["n"], q["state"], q["why"]] for q in self.active]}

    def picker(self):
        """The board's picker for a player: the offers, and each one's target for this team (clients can't work it
        out)."""
        n = {o[0]: self._target((GREATER if o[1] == "greater" else MAIN)[o[0]]) for o in self.offers}
        return dict(kind="quests", offers=[list(o) for o in self.offers], n=n, opened=self.run.time)

    def takeable(self):
        """The offers whose slot is free (2 main / 1 greater active)."""
        live = self._live()
        return [o for o in self.offers
                if len([q for q in live if q["kind"] == o[1]]) < (1 if o[1] == "greater" else 2)]

    def spawn_board(self, room, pos, claim_only=False):
        """Put a quest board in `room`: the finished/failed handicaps settle (on_board), then 3 main and 1 Greater
        quest that are not already on the log are offered (none on a claim-only board)."""
        from .entities import QuestBoard
        run = self.run
        self.on_board()
        self.offers = []
        if not claim_only:
            seed = run.options.get("seed")
            rng = random.Random(f"{seed}:{run.loop}:{run.floor_idx}:{run.sub}:quests") if seed is not None                 else random
            have = {q["id"] for q in self.active}
            main = [i for i in MAIN if i not in have]
            great = [i for i in GREATER if i not in have]
            nxt = C.FLOORS[(run.floor_idx + 1) % len(C.FLOORS)]
            if nxt.get("style") == "void":  # the Void has no regular bosses: Iron Bosses would be a Greater for free
                great = [i for i in great if i != "ironbosses"]
            self.offers = [[i, "main"] for i in rng.sample(main, min(3, len(main)))] +                           [[i, "greater"] for i in rng.sample(great, min(1, len(great)))]
        room.quest_board = True
        board = QuestBoard(pos, claim_only)
        room.interactables.append(board)
        return board

    def claim(self, players):
        """Pay every finished quest to the team and clear finished/failed ones off the log. Returns how many paid."""
        run = self.run
        paid = 0
        for q in [q for q in self.active if q["state"] == "done"]:
            great = q["kind"] == "greater"
            for p in players:
                gold = ((GOLD_BASE + GOLD_FLOOR * run.floor_idx) * (GREATER_GOLD if great else 1.0)
                        * (1.25 if p.items.get("qmaster") else 1.0))
                p.gold += int(round(gold))
                run.fx.text(p.pos - V(0, 80), f"+${int(round(gold))}", GOLD, 24)
                if great:
                    p.quest_bank += 1
            for p in players:  # Quest Master pays its 25% on the XP too
                if not p.dead:
                    run.give_xp(XP_SHARE[q["kind"]] * C.need_xp(p.level) * (1.25 if p.items.get("qmaster") else 1.0), [p])
            paid += 1
        self.active = [q for q in self.active if q["state"] == "active"]
        if paid:
            run.sound.play("item")
            run.toast("Quest reward!" if paid == 1 else f"{paid} quest rewards!", GOLD)
        return paid
