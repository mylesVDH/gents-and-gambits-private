"""Team quests: the quest pool, the quest-only upgrades and the run's quest log.

Main quests are free and have no handicap (the team holds 2 at a time). A Greater quest puts a handicap on the run
while it is active and pays a quest-only upgrade (1 at a time).
"""

# track: what the quest counts. target: its base number (0 when it is a yes/no objective). {0} in desc = the target.
MAIN = {
    "elites": dict(name="Elite Hunter", desc="Kill {0} elites", fail="", track="elites", target=12),
    "exterminator": dict(name="Exterminator", desc="Kill {0} enemies", fail="", track="kills", target=250),
    "treasure": dict(name="Treasure Hunter", desc="Open {0} chests", fail="", track="chests", target=4),
    "untouchable": dict(name="Untouchable", desc="Beat the next boss with nobody hit during the fight",
                        fail="Fails if anyone is hit in the boss fight", track="boss_clean", target=0),
    "nobody": dict(name="Nobody Left Behind", desc="Finish the next floor with nobody going down",
                   fail="Fails if anyone goes down", track="no_down", target=0),
    "window": dict(name="Window Shopper", desc="Finish the next floor without buying anything",
                   fail="Fails if anyone buys in a shop", track="no_buy", target=0),
    "sweep": dict(name="Clean Sweep", desc="Clear every room of the next floor before its last boss dies",
                  fail="Fails if the last boss dies with a room uncleared", track="sweep", target=0),
    "speedrun": dict(name="Speedrunner", desc="Reach each boss room within {0} seconds of the subfloor starting",
                     fail="Fails when the time runs out", track="speed", target=150),
    "saving": dict(name="Saving Up", desc="Have {0} gold between you at once", fail="", track="gold", target=400),
}

GREATER = {
    "bloodmoon": dict(name="Blood Moon", desc="Finish the next floor with nobody going down",
                      fail="Fails if anyone goes down, or at the next board", track="no_down", target=0,
                      handicap="Enemies deal +25% damage", mod={"enemy_dmg": 1.25}),
    "elitenight": dict(name="Elite Night", desc="Kill {0} elites", fail="Fails at the next board",
                       track="elites", target=20, handicap="Elites spawn 3x as often", mod={"elite": 3.0}),
    "famine": dict(name="Famine", desc="Beat the next floor's last boss", fail="Fails at the next board",
                   track="survive", target=0, handicap="All healing is halved", mod={"heal": 0.5}),
    "glass": dict(name="Glass Bones", desc="Beat the next floor's last boss", fail="Fails at the next board",
                  track="survive", target=0, handicap="Everyone's max HP -30%", mod={"max_hp": 0.7}),
    "rush": dict(name="Rush Hour", desc="Clear every room of the next floor", fail="Fails at the next board",
                 track="sweep", target=0, handicap="Enemies move and shoot 20% faster", mod={"enemy_speed": 1.2}),
    "ironbosses": dict(name="Iron Bosses", desc="Beat the next 3 bosses with nobody going down",
                       fail="Fails if anyone goes down, or at the next board", track="no_down", target=0,
                       handicap="Bosses have +40% HP (not The Celestial or Ali)", mod={"boss_hp": 1.4}),
}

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
