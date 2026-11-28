"""Build dist/GentsAndGambits.exe: one file with the game and all its assets (PyInstaller).

    python tools/build_exe.py            build
    python tools/build_exe.py --test     build, then start the exe for a few seconds to see that it runs

The exe keeps its save and music cache in %APPDATA%/GentsAndGambits (it takes over a save.json lying next to it on
its first launch). assets/raw (source pictures) and assets/cache (music made on first launch) are left out.
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "GentsAndGambits"
# (source folder, folder inside the exe); game/lang goes to assets/lang: a game/ data folder would hide the code
DATA = [("assets/sprites", "assets/sprites"), ("assets/sounds", "assets/sounds"), ("assets/music", "assets/music"),
        ("game/lang", "assets/lang")]


def make_icon(path):
    """The app icon: a gold G& on the game's violet black (drawn, no photos)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    pygame.init()
    s = pygame.Surface((256, 256), pygame.SRCALPHA)
    pygame.draw.rect(s, (14, 10, 20), s.get_rect(), border_radius=44)
    pygame.draw.rect(s, (255, 212, 90), s.get_rect().inflate(-14, -14), 8, border_radius=38)
    font_path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "bahnschrift.ttf")
    f = pygame.font.Font(font_path if os.path.exists(font_path) else None, 150)
    f.set_bold(True)
    img = f.render("G&", True, (255, 212, 90))
    s.blit(img, img.get_rect(center=(128, 134)))
    png = path[:-4] + ".png"
    pygame.image.save(s, png)
    try:  # PIL writes .ico; PyInstaller can also convert a .png itself if Pillow is around
        from PIL import Image
        Image.open(png).save(path, sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])
        return path
    except ImportError:
        return png


def build():
    os.chdir(ROOT)
    work = os.path.join(ROOT, "build")
    os.makedirs(work, exist_ok=True)
    icon = make_icon(os.path.join(work, "icon.ico"))
    sep = ";" if os.name == "nt" else ":"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", NAME, "--icon", icon, "--distpath", os.path.join(ROOT, "dist"), "--workpath", work,
           "--specpath", work]
    for src, dst in DATA:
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
    if "--test" in sys.argv:
        sys.exit(0 if selftest(exe) else 1)
