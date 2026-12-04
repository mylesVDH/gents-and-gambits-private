"""Write every generated song to assets/music/<name>.wav (16-bit mono, 22050 Hz) and assets/music/songs.json (which
recipe each file was made from). The game plays these instead of making the songs on first launch; a song whose
recipe changed since (its spec in game/audio.py TRACKS, or MUSIC_VERSION / STYLED_REV) is made by the game until
this is run again (tools/maptest.py checks every file is current).

    python tools/export_music.py            only the missing and stale songs
    python tools/export_music.py --all      every song
    python tools/export_music.py floor1_b   just these
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
from game.audio import TRACKS, SONG_DIR, SONG_MANIFEST, song_key, render_track, write_song_wav  # noqa: E402


def main(args):
    os.makedirs(SONG_DIR, exist_ok=True)
    try:
        with open(SONG_MANIFEST, encoding="utf-8") as f:
            keys = json.load(f)
    except (OSError, ValueError):
        keys = {}
    names = [a for a in args if not a.startswith("--")] or list(TRACKS)
    for n in names:
        if n not in TRACKS:
            raise SystemExit(f"no song {n!r}")
    keys = {n: k for n, k in keys.items() if n in TRACKS}  # songs that no longer exist leave the manifest
    for n in names:
        path = os.path.join(SONG_DIR, n + ".wav")
        if "--all" not in args and not [a for a in args if not a.startswith("--")] \
                and keys.get(n) == song_key(n) and os.path.exists(path):
            continue
        t = time.perf_counter()
        write_song_wav(path + ".part", render_track(n))
        os.replace(path + ".part", path)
        keys[n] = song_key(n)
        print(f"{n:16} {os.path.getsize(path) / 1e6:5.1f} MB  {time.perf_counter() - t:4.1f} s")
    for f in os.listdir(SONG_DIR):  # a song that was removed: its file goes too
        if f.endswith(".wav") and f[:-4] not in TRACKS:
            os.remove(os.path.join(SONG_DIR, f))
            print("removed", f)
    with open(SONG_MANIFEST, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(sorted(keys.items())), f, indent=1)
        f.write("\n")
    total = sum(os.path.getsize(os.path.join(SONG_DIR, n + ".wav")) for n in keys)
    print(f"{len(keys)} songs, {total / 1e6:.0f} MB in {SONG_DIR}")


if __name__ == "__main__":
    main(sys.argv[1:])
