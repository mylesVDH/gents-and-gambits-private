"""Co-op across separate processes (like real computers): a host and clients.

    python tools/netsplit.py host  <port> <boss> <players> <seconds>
    python tools/netsplit.py client <port> <seconds>

Each process prints a line when it ends; a client that crashes prints the traceback and "CLIENT CRASH".
"""
import os
import sys
import time
import traceback

os.environ.setdefault("GG_NO_UPNP", "1")
os.environ.setdefault("GG_RAISE", "1")  # errors must fail tests
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_argv = sys.argv[:]
sys.argv = ["autoplay.py", "solo"]
import autoplay as A  # noqa: E402
from game import content as C  # noqa: E402
from game.session import Session  # noqa: E402
from game.lobby import LobbyScene  # noqa: E402
from game.scenes import GameScene, ClientGameScene, ResultScene  # noqa: E402

sys.argv = _argv
role = sys.argv[1]


def host(port, boss, players, seconds):
    app = A.fresh_app("nshost")
    app.meta.settings["port"] = port
    hs = Session.hosting(app, port)
    lobby = LobbyScene(app, hs)
    app.set_scene(lobby)
    t0 = time.time()
    while len(hs.players) < players and time.time() - t0 < 60:
        app.step(1 / 60, [])
        time.sleep(1 / 120)
    while not all(p["ready"] for p in hs.players.values()) and time.time() - t0 < 70:
        app.step(1 / 60, [])
        time.sleep(1 / 120)
    lobby.cheat["god"] = True
    lobby.start(boss=boss)
    for _ in range(10):
        app.step(1 / 60, [])
    app.scene.autopilot = A.Bot()
    run = app.scene.run
    t1 = time.time()
    while time.time() - t1 < seconds and not isinstance(app.scene, ResultScene):
        app.step(1 / 60, [])
        time.sleep(1 / 200)  # real time passes, like on a real computer
    from game.settings import ROOM_OUTER
    print(f"HOST done: boss={boss} t={run.time:.0f}s bosses={run.stats['bosses']} players={len(hs.players)} "
          f"room {tuple(ROOM_OUTER.size)}")
    time.sleep(2)
    hs.close()


def client(port, seconds):
    app = A.fresh_app("nsclient" + str(os.getpid()))
    app.meta.settings["name"] = f"Bot{os.getpid() % 100}"
    app.meta.unlocked = [c["id"] for c in C.CHARACTERS]
    cs = Session.joining(app, "127.0.0.1", port)
    t0 = time.time()
    while cs.me is None and time.time() - t0 < 30:
        for _ in cs.poll():
            pass
        time.sleep(1 / 60)
    app.set_scene(LobbyScene(app, cs))
    cs.set_ready(True)
    t1 = time.time()
    max_room = (0, 0)
    from game.settings import ROOM_OUTER
    try:
        space_t = 0.0
        while time.time() - t1 < seconds + 60:
            ev = []  # in a final fight the real SPACE key, once a second (dash sends "strike" there: it crashed clients)
            if isinstance(app.scene, ClientGameScene) and app.scene.cw.final_view is not None and time.time() > space_t:
                space_t = time.time() + 1.0
                ev = [A.pygame.event.Event(A.pygame.KEYDOWN, key=A.pygame.K_SPACE, mod=0, unicode=" ", scancode=44)]
            app.step(1 / 60, ev)
            if isinstance(app.scene, ClientGameScene):
                max_room = max(max_room, tuple(ROOM_OUTER.size))
            if isinstance(app.scene, ClientGameScene) and app.scene.autopilot is None:
                app.scene.autopilot = A.Bot()
            if cs.client.state in ("failed", "closed") and time.time() - t1 > 5:
                break
            time.sleep(1 / 200)
    except Exception:
        traceback.print_exc()
        print("CLIENT CRASH")
        return
    from game.settings import ROOM_OUTER
    print(f"CLIENT ok: scene={type(app.scene).__name__} "
          f"max room seen {max_room}")


if role == "host":
    host(int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), float(sys.argv[5]))
else:
    client(int(sys.argv[2]), float(sys.argv[3]))
