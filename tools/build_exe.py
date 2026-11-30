"""Build dist/GentsAndGambits.exe: one file with the game and every asset (PyInstaller). There is one edition: the full
one, with every file. It is for private play: publish it only on the private repo (tools/release.py).

    python tools/build_exe.py            build the exe
    python tools/build_exe.py --test     ... then start the exe for a few seconds to see that it runs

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


def write_edition():
    """build/edition.json, bundled as assets/edition.json: the edition and where it updates (the private repo)."""
    sys.path.insert(0, ROOT)
    from game.updater import PRIVATE_REPO
    path = os.path.join(ROOT, "build", "edition.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    info = {"edition": "full", "repo": PRIVATE_REPO}
    key = os.environ.get("GG_UPDATE_TOKEN", "").strip()
    if key:  # read-only access to the private repo: the exe updates on any PC, no GitHub login needed
        info["key"] = key
        print("update key included (the updater works on every PC)")
    else:
        print("note: no GG_UPDATE_TOKEN: the exe updates itself on PCs signed in to GitHub with access to the repo")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f)
    return path


def data():
    """(source, folder inside the exe); game/lang goes to assets/lang: a game/ data folder would hide the code."""
    out = [("game/lang", "assets/lang"), ("assets/icon.png", "assets"), (write_edition(), "assets")]
    sprites = os.path.join(ROOT, "assets", "sprites")
    for name in sorted(os.listdir(sprites)):
        rel = f"assets/sprites/{name}"
        if os.path.isdir(os.path.join(sprites, name)):
            out.append((rel, rel))
    out += [("assets/sounds", "assets/sounds"), ("assets/music", "assets/music")]
    return out


def make_icon(path):
    """The exe's icon, from assets/icon.png (the G & G cover), in every size Windows asks for."""
    from PIL import Image
    Image.open(os.path.join(ROOT, "assets", "icon.png")).convert("RGBA").save(
        path, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)])
    return path


def build():
    os.chdir(ROOT)
    work = os.path.join(ROOT, "build")
    os.makedirs(work, exist_ok=True)
    icon = make_icon(os.path.join(work, "icon.ico"))
    sep = ";" if os.name == "nt" else ":"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", NAME, "--icon", icon, "--distpath", os.path.join(ROOT, "dist"), "--workpath", work,
           "--specpath", work]
    for src, dst in data():
        cmd += ["--add-data", f"{os.path.join(ROOT, src)}{sep}{dst}"]
    cmd += ["--collect-submodules", "game", os.path.join(ROOT, "main.py")]
    print("building...", flush=True)
    subprocess.run(cmd, check=True)
    exe = os.path.join(ROOT, "dist", NAME + ".exe")
    print(f"built {exe} ({os.path.getsize(exe) / 1e6:.1f} MB)")
    return exe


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
    exe = build()
    ok = selftest(exe) if "--test" in sys.argv else True
    sys.exit(0 if ok else 1)
