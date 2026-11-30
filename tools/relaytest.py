"""Join codes end to end: starts relay/relay.py on this PC, then a host and two friends who join by code play a short
co-op game through it (the same bot test as `autoplay.py coop`, only connected through the relay).

    python tools/relaytest.py [--players 3] [--minutes 2] [--url wss://your-relay]   (--url: test a deployed relay)
"""
import argparse
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", type=int, default=3)
    ap.add_argument("--minutes", type=float, default=2)
    ap.add_argument("--url", default=None, help="a deployed relay (wss://...) instead of one started here")
    a = ap.parse_args()
    relay = None
    if not a.url:
        port = free_port()
        relay = subprocess.Popen([sys.executable, os.path.join(ROOT, "relay", "relay.py"), "--port", str(port)],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        if relay is not None:
            t0 = time.time()
            while time.time() - t0 < 10:
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                    break
                except OSError:
                    time.sleep(0.1)
        os.environ["GG_RELAY"] = a.url or f"ws://127.0.0.1:{port}"
        os.environ["GG_JOIN_BY_CODE"] = "1"
        os.environ.setdefault("GG_NO_UPNP", "1")
        sys.argv = ["autoplay.py", "coop"]
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import autoplay as A
        ok = A.coop(a.players, a.minutes, True, None, label="relay")
        # a wrong code is refused with a readable reason
        from game.net import Client
        c = Client("ZZZZZ", 0, {"name": "x"}, code="ZZZZZ")
        t0 = time.time()
        while c.state == "connecting" and time.time() - t0 < 10:
            time.sleep(0.05)
        bad_code = c.state == "failed" and "code" in c.error
        print(f"  wrong code refused: {'OK' if bad_code else 'FAIL'} ({c.error})")
        ok = ok and bad_code
    finally:
        if relay is not None:
            relay.terminate()
    print("ALL OK" if ok else "FAILURES")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
