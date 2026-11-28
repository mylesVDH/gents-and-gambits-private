"""Co-op splitting up between rooms: host + 2 clients over real sockets (one process).

1. A client walks into a calm room alone: it moves there, the others stay, its own screen shows that room.
2. Someone walks into a room with enemies while the group is split: refused ("Everyone has to be here").
3. Everyone together at that door: they all go in and the fight starts.
"""
import os
import random
import sys
import traceback

os.environ.setdefault("GG_NO_UPNP", "1")
os.environ.setdefault("GG_RAISE", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
from game import content as C  # noqa: E402
from game.session import Session  # noqa: E402
from game.lobby import LobbyScene  # noqa: E402
from game.scenes import GameScene, ClientGameScene  # noqa: E402
from game.settings import ROOM  # noqa: E402
from game.util import V  # noqa: E402

DOOR_POS = {"N": lambda: V(ROOM.centerx, ROOM.top + 4), "S": lambda: V(ROOM.centerx, ROOM.bottom - 4),
            "W": lambda: V(ROOM.left + 4, ROOM.centery), "E": lambda: V(ROOM.right - 4, ROOM.centery)}


def main():
    random.seed(3)
    port = random.randint(49100, 49900)
    host_app = A.fresh_app("sp_host")
    hs = Session.hosting(host_app, port)
    lobby = LobbyScene(host_app, hs)
    host_app.set_scene(lobby)
    clients = []
    for i in range(2):
        a = A.fresh_app(f"sp_c{i}")
        a.meta.settings["name"] = f"Bot{i + 1}"
        a.meta.unlocked = [c["id"] for c in C.CHARACTERS]
        clients.append((a, Session.joining(a, "127.0.0.1", port)))
    for _ in range(600):
        host_app.step(1 / 60, [])
        for a, cs in clients:
            for _ in cs.poll():
                pass
            if cs.me is not None and not isinstance(a.scene, LobbyScene):
                a.set_scene(LobbyScene(a, cs))
            if isinstance(a.scene, LobbyScene):
                a.step(1 / 60, [])
        if len(hs.players) == 3 and all(cs.me for _, cs in clients):
            break
    for a, cs in clients:
        cs.set_ready(True)
    A.step_all([host_app] + [a for a, _ in clients], 30)
    lobby.cheat["god"] = True
    lobby.start()
    A.step_all([host_app] + [a for a, _ in clients], 20)
    run = host_app.scene.run
    apps = [host_app] + [a for a, _ in clients]
    start = run.room
    # make one neighbour calm (as if cleared) and keep another one hostile
    dirs = list(start.doors)
    calm_d, hostile_d = dirs[0], dirs[1] if len(dirs) > 1 else None
    calm = run.rooms[tuple(start.doors[calm_d])]
    calm.cleared, calm.kind = True, "treasure"
    start.locked.clear()
    p1 = run.players[1]  # client 1's player on the host
    p1.pos = DOOR_POS[calm_d]()
    A.step_all(apps, 6)
    ok1 = run.room_of(p1) is calm and run.room is start and run.room_of(run.players[0]) is start
    cw = clients[0][0].scene.cw
    A.step_all(apps, 20)
    ok1c = (cw.room.gx, cw.room.gy) == (calm.gx, calm.gy)
    print(f"1. walk alone into a calm room: host-side {'OK' if ok1 else 'FAIL'}, client sees its room "
          f"{'OK' if ok1c else 'FAIL'} (split={run._split})")
    # 1b. the host follows into the calm room alone; client 2 stays behind and still sees the start room
    p0, p2 = run.players[0], run.players[2]
    p0.pos = DOOR_POS[calm_d]()
    A.step_all(apps, 6)
    cw2 = clients[1][0].scene.cw
    A.step_all(apps, 20)
    ok1b = (run.room is calm and run.room_of(p0) is calm and run.room_of(p1) is calm and run.room_of(p2) is start
            and (cw2.room.gx, cw2.room.gy) == (start.gx, start.gy) and len(run.visible_players()) == 2)
    print(f"1b. the host walks off alone: {'OK' if ok1b else 'FAIL'} (host room {run.room.gx},{run.room.gy}, "
          f"client 2 sees {cw2.room.gx},{cw2.room.gy}, visible to host {len(run.visible_players())})")
    with run.in_room(calm):  # and back to the start room
        p0.pos = DOOR_POS[{"N": "S", "S": "N", "W": "E", "E": "W"}[calm_d]]()
    A.step_all(apps, 6)
    ok1 = ok1 and ok1b and run.room is start
    ok2 = ok3 = True
    if hostile_d:
        hostile = run.rooms[tuple(start.doors[hostile_d])]
        hostile.cleared, hostile.kind = False, "combat"
        start.locked.discard(hostile_d)
        p0 = run.players[0]
        p0.pos = DOOR_POS[hostile_d]()
        A.step_all(apps, 6)
        ok2 = run.room is start and any("Everyone has to be here" in t[0] for t in p0.toasts)
        print(f"2. into a fight while split: {'refused OK' if ok2 else 'FAIL (went in)'}")
        # client 1 comes back; everyone stands at the hostile door
        with run.in_room(calm):
            p1.pos = DOOR_POS[{"N": "S", "S": "N", "W": "E", "E": "W"}[calm_d]]()
        A.step_all(apps, 6)
        back = run.room_of(p1) is start and not run._split
        for p in run.players:
            p.pos = DOOR_POS[hostile_d]()
        A.step_all(apps, 6)
        ok3 = back and run.room is hostile and all(run.room_of(p) is hostile for p in run.players)
        A.step_all(apps, 120)
        print(f"3. back together, all in at once: {'OK' if ok3 else 'FAIL'} (enemies now {len(run.enemies)})")
    for a, cs in clients:
        cs.close()
    hs.close()
    good = ok1 and ok1c and ok2 and ok3
    print("ALL OK" if good else "FAILURES")
    return good


if __name__ == "__main__":
    try:
        sys.exit(0 if main() else 1)
    except Exception:
        traceback.print_exc()
        print("CRASH")
        sys.exit(1)
