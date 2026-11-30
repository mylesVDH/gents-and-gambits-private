"""Build dist/GentsAndGambits.exe: one file with the game and all its assets (PyInstaller).

    python tools/build_exe.py            build the PUBLIC exe (what goes on the GitHub page)
    python tools/build_exe.py --full     build with everything, for playing privately (never publish this one)
    python tools/build_exe.py --test     ... then start the exe for a few seconds to see that it runs

The public exe leaves out what is not ours to publish (third-party files, fine for private play only): NULLSCAPE's Void creature and Celestial
art (assets/sprites/Void, assets/sprites/Celestial) and sounds (assets/sounds), and the two copyrighted songs
(assets/music). The game draws and synthesizes stand-ins for them (game/standins.py) and composes its own music.

The exe keeps its save and music cache in %APPDATA%/GentsAndGambits (it takes over a save.json lying next to it on
its first launch). assets/raw (source pictures) and assets/cache (music made on first launch) are left out.
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "GentsAndGambits"
# (source, folder inside the exe); game/lang goes to assets/lang: a game/ data folder would hide the code
PRIVATE = ("assets/sprites/Void", "assets/sprites/Celestial", "assets/sounds", "assets/music")


def write_edition(public):
    """build/edition.json, bundled as assets/edition.json: tells the exe which edition it is and where it updates."""
    sys.path.insert(0, ROOT)
    from game.updater import PUBLIC_REPO, PRIVATE_REPO
    path = os.path.join(ROOT, "build", "edition.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    info = {"edition": "public" if public else "full", "repo": PUBLIC_REPO if public else PRIVATE_REPO}
    key = os.environ.get("GG_UPDATE_TOKEN", "").strip()
    if not public:
        if key:  # read-only access to the private repo: the full exe updates on any PC, no GitHub login needed
            info["key"] = key
            print("full edition: update key included (the updater works on every PC)")
        else:
            print("WARNING: no GG_UPDATE_TOKEN: this full exe can only update on PCs signed in to GitHub with access "
                  "to the private repo")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f)
    return path


def data(public=True):
    out = [("game/lang", "assets/lang"), ("assets/icon.png", "assets"), (write_edition(public), "assets")]
    sprites = os.path.join(ROOT, "assets", "sprites")
    for name in sorted(os.listdir(sprites)):
        rel = f"assets/sprites/{name}"
        if os.path.isdir(os.path.join(sprites, name)) and not (public and rel in PRIVATE):
            out.append((rel, rel))
    if not public:
        out += [("assets/sounds", "assets/sounds"), ("assets/music", "assets/music")]
    return out


def make_icon(path):
    """The exe's icon, from assets/icon.png (the G & G cover), in every size Windows asks for."""
    from PIL import Image
    Image.open(os.path.join(ROOT, "assets", "icon.png")).convert("RGBA").save(
        path, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)])
    return path


def build(public=True):
    os.chdir(ROOT)
    work = os.path.join(ROOT, "build")
    os.makedirs(work, exist_ok=True)
    icon = make_icon(os.path.join(work, "icon.ico"))
    sep = ";" if os.name == "nt" else ":"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", NAME, "--icon", icon, "--distpath", os.path.join(ROOT, "dist"), "--workpath", work,
           "--specpath", work]
    for src, dst in data(public):
        cmd += ["--add-data", f"{os.path.join(ROOT, src)}{sep}{dst}"]
    cmd += ["--collect-submodules", "game", os.path.join(ROOT, "main.py")]
    print("building...", flush=True)
    subprocess.run(cmd, check=True)
    exe = os.path.join(ROOT, "dist", NAME + ".exe")
    print(f"built {'PUBLIC' if public else 'FULL (private)'} {exe} ({os.path.getsize(exe) / 1e6:.1f} MB)")
    return exe


def check_public(exe):
    """The public exe must not contain any of the left-out files: list what is inside and look."""
    r = subprocess.run([sys.executable, "-m", "PyInstaller.utils.cliutils.archive_viewer", "-l", "-r", exe],
                       capture_output=True, text=True)
    listing = r.stdout.replace("\\", "/").replace("\\", "/")
    bad = [p for p in PRIVATE if p.replace("assets/", "") in listing.replace("assets/", "") and p in listing]
    bad += [w for w in ("ali_boss_fight", "celestial_boss.mp3", "Celestial_Intro", "VoidboundGuardian.png",
                        "CutterLoop.png") if w in listing]
    if r.returncode != 0 or not listing.strip():
        print("could not list the exe:", r.stderr.strip()[:300])
        return False
    print("public check:", "CLEAN" if not bad else f"FOUND {bad}")
    return not bad


def selftest(exe, seconds=12):
    """Start the exe (it quits by itself) and check it left its note."""
    data = os.path.join(ROOT, "build", "selftest-data")  # its own save folder: never touches the real one
    shutil.rmtree(data, ignore_errors=True)
    note = os.path.join(data, "selftest.txt")
    env = dict(os.environ, GG_SELFTEST=str(seconds), GG_DATA_DIR=data)
    t0 = time.time()
    p = subprocess.run([exe], env=env, timeout=seconds + 90)
    ok = os.path.exists(note)
    text = open(note, encoding="utf-8").read().strip() if ok else "no note"
    print(f"selftest: exit {p.returncode}, {time.time() - t0:.0f}s, {text}")
    return ok and p.returncode == 0


if __name__ == "__main__":
    exe = build(public="--full" not in sys.argv)
    ok = True
    if "--full" not in sys.argv:
        ok = check_public(exe)
    if "--test" in sys.argv:
        ok = selftest(exe) and ok
    sys.exit(0 if ok else 1)
