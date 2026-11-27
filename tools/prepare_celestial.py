"""Import the Celestial art + sounds (needs Pillow).

    python tools/prepare_celestial.py [sprites_dir] [sounds_dir]

GIFs become horizontal frame strips in assets/sprites/Celestial/<Name>.png (256x256 frames) plus a frames.json
with frame counts and per-frame durations; sounds are copied to assets/sounds/celestial/.
"""
import json
import os
import shutil
import sys
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPR = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/Downloads/sprites")
SND = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/Downloads/sounds")
OUT = os.path.join(ROOT, "assets", "sprites", "Celestial")
OUT_SND = os.path.join(ROOT, "assets", "sounds", "celestial")
FRAME = 256

NAMES = {"Celestial_Cocoon.gif": "Cocoon", "Celestial_CocoonBreakFree.gif": "BreakFree",
         "Celestial_CocoonEyesOpening.gif": "EyesOpening", "Celestial_CutterEnd.gif": "CutterEnd",
         "Celestial_CutterLoop.gif": "CutterLoop", "Celestial_CutterStart.gif": "CutterStart",
         "Celestial_FinalSwing.gif": "FinalSwing", "Celestial_Idle (1).gif": "Idle", "Celestial_Swing.gif": "Swing",
         "Celestial_SwingFlipped.gif": "SwingFlipped"}


def main():
    os.makedirs(OUT, exist_ok=True)
    meta = {}
    for src, name in NAMES.items():
        path = os.path.join(SPR, src)
        if not os.path.exists(path):
            print("missing", src)
            continue
        im = Image.open(path)
        n = im.n_frames
        strip = Image.new("RGBA", (FRAME * n, FRAME), (0, 0, 0, 0))
        durs = []
        for i in range(n):
            im.seek(i)
            fr = im.convert("RGBA").resize((FRAME, FRAME), Image.LANCZOS)
            strip.paste(fr, (i * FRAME, 0))
            durs.append(im.info.get("duration", 50) / 1000)
        strip.save(os.path.join(OUT, name + ".png"))
        meta[name] = dict(frames=n, durs=durs)
        if name == "Idle":
            strip.crop((0, 0, FRAME, FRAME)).save(os.path.join(OUT, "Portrait.png"))
        print(f"{name:12s} {n} frames")
    with open(os.path.join(OUT, "frames.json"), "w") as f:
        json.dump(meta, f)
    star = os.path.join(SPR, "Celestial_Intro_Star.png")
    if os.path.exists(star):
        Image.open(star).convert("RGBA").resize((360, 360), Image.LANCZOS).save(os.path.join(OUT, "Star.png"))
    sky = os.path.join(SPR, "Celestial_Phase2Skybox_Default.png")
    if os.path.exists(sky):
        Image.open(sky).convert("RGB").resize((1280, 720), Image.LANCZOS).save(os.path.join(OUT, "Skybox.png"))
    os.makedirs(OUT_SND, exist_ok=True)
    n = 0
    for f in os.listdir(SND):
        if f.lower().endswith(".ogg") and "(1)" not in f:
            shutil.copy2(os.path.join(SND, f), os.path.join(OUT_SND, f))
            n += 1
    print("sounds copied:", n)


if __name__ == "__main__":
    main()
