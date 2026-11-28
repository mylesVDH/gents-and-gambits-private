"""Sum up run logs: what kills players, which attacks hurt most, how long rooms take, win rate per character.

    python tools/runstats.py                      # your own log (next to save.json / in %APPDATA%\\GentsAndGambits)
    python tools/runstats.py a.jsonl b.jsonl      # several logs together (friends can send theirs)
    python tools/runstats.py --all                # include runs with cheats on
    python tools/runstats.py --since 0.11         # only runs from this game version on
"""
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def default_logs():
    out = []
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "runlog.jsonl")
    appdata = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "GentsAndGambits", "runlog.jsonl")
    for p in (here, appdata):
        if os.path.exists(p):
            out.append(p)
    return out


def vkey(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


def load(paths, cheats=False, since=None):
    runs = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("cheats") and not cheats:
                    continue
                if since and vkey(r.get("v", "0")) < vkey(since):
                    continue
                runs.append(r)
    return runs


def boss_of(src):
    return src.split(": ")[0] if ": " in src else src


def main(argv):
    cheats = "--all" in argv
    since = None
    if "--since" in argv:
        i = argv.index("--since")
        since = argv[i + 1] if i + 1 < len(argv) else None
        argv = argv[:i] + argv[i + 2:]
    paths = [a for a in argv if not a.startswith("--")] or default_logs()
    if not paths:
        print("No run log found. Play a run first (it is written when a run ends).")
        return 1
    runs = load(paths, cheats, since)
    if not runs:
        print("No runs in", ", ".join(paths))
        return 1
    from game import content as C
    floors = [f["name"] for f in C.FLOORS]
    n = len(runs)
    wins = sum(r["result"] == "victory" for r in runs)
    print(f"{n} runs from {len(paths)} log(s)   wins {wins} ({100 * wins / n:.0f}%)   "
          f"solo {sum(r['players'] == 1 for r in runs)}  co-op {sum(r['players'] > 1 for r in runs)}")

    # how deep runs get
    depth = Counter(r["floor"] for r in runs if r["result"] != "victory")
    print("\nWhere runs end (deaths / quits by floor):")
    for f in sorted(depth):
        name = floors[f] if f < len(floors) else f"floor {f + 1}"
        print(f"  {name:28s} {depth[f]:4d}  {'#' * round(40 * depth[f] / n)}")

    # what takes players down
    downs = Counter()
    for r in runs:
        for d in r.get("downs", []):
            downs[d["by"]] += 1
    tot = sum(downs.values()) or 1
    print(f"\nWhat takes players down ({tot} downs / deaths):")
    for src, k in downs.most_common(15):
        print(f"  {k:4d}  {100 * k / tot:4.0f}%  {src}")

    # damage taken by source, and by boss (all attacks together)
    dmg, hits = Counter(), Counter()
    for r in runs:
        for src, (d, h) in r.get("damage", {}).items():
            dmg[src] += d
            hits[src] += h
    total = sum(dmg.values()) or 1
    print(f"\nDamage taken by source ({total:.0f} in all):")
    for src, d in dmg.most_common(20):
        print(f"  {d:7.0f}  {100 * d / total:4.1f}%  {hits[src]:5d} hits  {d / max(1, hits[src]):5.1f}/hit  {src}")
    bosses = Counter()
    for src, d in dmg.items():
        if ": " in src:
            bosses[boss_of(src)] += d
    if bosses:
        print("\nBosses, all attacks together:")
        for b, d in bosses.most_common(12):
            print(f"  {d:7.0f}  {100 * d / total:4.1f}%  {b}")

    # rooms: how long to clear, how much damage, by floor and kind
    agg = defaultdict(lambda: [0, 0.0, 0.0])  # (floor, kind) -> rooms, seconds to clear, damage
    for r in runs:
        for rm in r.get("rooms", []):
            if rm.get("clear") is None:
                continue
            a = agg[(rm["f"], rm["kind"])]
            a[0] += 1
            a[1] += rm["clear"]
            a[2] += rm["dmg"]
    if agg:
        print("\nRooms (cleared ones): average time to clear and damage taken")
        print(f"  {'floor':24s} {'kind':10s} {'rooms':>5s} {'clear s':>8s} {'damage':>7s}")
        for (f, kind), (k, t, d) in sorted(agg.items()):
            name = floors[f] if f < len(floors) else f"floor {f + 1}"
            print(f"  {name[:24]:24s} {kind[:10]:10s} {k:5d} {t / k:8.1f} {d / k:7.1f}")

    # characters
    per = defaultdict(lambda: [0, 0, 0])  # char -> runs, wins, floors reached
    for r in runs:
        for b in r.get("builds", []):
            p = per[b["char"]]
            p[0] += 1
            p[1] += r["result"] == "victory"
            p[2] += r["floor"] + 1
    print("\nCharacters: runs, wins, average floor reached")
    for ch, (k, w, fl) in sorted(per.items(), key=lambda kv: -kv[1][0]):
        print(f"  {ch:12s} {k:4d}  {w:3d} wins ({100 * w / k:3.0f}%)  floor {fl / k:.1f}")

    # items in winning vs losing runs
    held, won = Counter(), Counter()
    for r in runs:
        for b in r.get("builds", []):
            for iid in b.get("items", {}):
                held[iid] += 1
                won[iid] += r["result"] == "victory"
    if held and wins:
        print("\nItems most often held in winning runs (held, win rate):")
        for iid, k in sorted(held.items(), key=lambda kv: -won[kv[0]] / kv[1])[:12]:
            if k >= 3:
                print(f"  {k:4d}  {100 * won[iid] / k:3.0f}%  {C.ITEMS.get(iid, {}).get('name', iid)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
