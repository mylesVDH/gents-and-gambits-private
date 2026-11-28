"""Import the Void enemy art + sounds (needs Pillow).

    python tools/prepare_void_enemies.py [downloads_dir]

Reads <downloads>/Baby, ICBM, mart, Guardian and operator. GIFs become horizontal frame strips in
assets/sprites/Void/<Name>.png (160x160 frames) plus frames.json (frame counts + per-frame durations) and a still
<Enemy>.png for menus; sounds are copied to assets/sounds/void/.
"""
import json
import os
import shutil
import sys
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DL = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/Downloads")
OUT = os.path.join(ROOT, "assets", "sprites", "Void")
OUT_SND = os.path.join(ROOT, "assets", "sounds", "void")
FRAME = 160

# source gif -> (strip name, keep every Nth frame)
GIFS = {"Baby/Babyidle.gif": ("BabyIdle", 1), "Baby/Babycharge.gif": ("BabyCharge", 1),
        "Baby/Babytransition.gif": ("BabyTrans", 1), "ICBM/ICBMAnimated.gif": ("ICBMAnim", 1),
        "mart/Mart_beacon-idle.gif": ("MartIdle", 2), "Guardian/Guardian_idleNEW.gif": ("GuardianIdle", 2),
        "Guardian/Guardian_fire-all.gif": ("GuardianFire", 2), "VBB/VoidboundBaby_Idle.gif": ("VBabyIdle", 1),
        "VBB/VBbabyLockOnTarget.gif": ("VBabyLock", 1), "VBB/Vbabytrans.gif": ("VBabyTrans", 1),
        "VBICBM/Voidbound_ICBM_Idle.gif": ("VBICBMIdle", 2), "VBICBM/Vbicbm_fall.gif": ("VBICBMFall", 2),
        "VBG/VoidboundGuardian_Idle.gif": ("VBGuardIdle", 2), "VBG/VoidboundGuardian_Shoot.gif": ("VBGuardShoot", 2)}
STILLS = {"Baby": "BabyIdle", "ICBM": "ICBMAnim", "Mart": "MartIdle", "Guardian": "GuardianIdle",
          "VoidboundBaby": "VBabyIdle", "VoidboundICBM": "VBICBMIdle", "VoidboundGuardian": "VBGuardIdle"}
SOUNDS = ["Baby/Baby_Alarm.ogg", "Baby/Baby_Scream.ogg", "ICBM/ICBM_Indicator.wav",
          "ICBM/ICBM_falling_and_exploding.ogg", "Guardian/Guardian_Indicator.ogg",
          "Guardian/Patch5_Guardian_Shoot.ogg", "Guardian/Patch5_Guardian_BulletCollide.ogg",
          "Guardian/Patch5_Guardian_Move.ogg", "Guardian/Patch5_Guardian_Move_2.ogg", "operator/Operator_Spawn.ogg",
          "operator/Operator_Ticking.ogg", "operator/Operator_Success.ogg", "operator/Operator_Fail.ogg",
          "scrap maw/Scrapmaw_Portal.ogg", "scrap maw/Scrapmaw_Spawn.ogg", "scrap maw/ScrapmawLazerCharging.ogg",
          "scrap maw/ScrapmawLazerFire.ogg", "scrap maw/Scrapmaw_Leave.ogg", "VBB/Shadow_Baby_Alarm.ogg",
          "VBB/Shadow_Baby_Scream.ogg", "VBICBM/Voidbound_ICBM_Explosion.ogg", "VBICBM/Voidbound_ICBM_Indicator.ogg",
          "VBICBM/Voidbound_ICBM_IndicatorFinal.ogg", "VBG/Patch5_VoidboundGuardianMove1.ogg",
          "VBG/Patch5_VoidboundGuardianMove2.ogg", "VBG/Patch5_VoidboundGuardian_Firing1.ogg",
          "VBG/Patch5_VoidboundGuardian_Firing2.ogg", "VBG/Patch5_VoidboundGuardian_Projectile_Impact.ogg",
          "VBG/Patch5_VoidboundGuardian_Warning.ogg", "VBG/VoidboundGuardian_Beam1.ogg"]
# Operator is a HUD face, not a room enemy: its four PNG states are copied as they are
PNGS = ["operator/Operator_Idle.png", "operator/Operator_Waiting.png", "operator/Operator_Danger.png",
        "operator/Operator_Killing.png", "scrap maw/Scrapmaw.png", "VBICBM/Voidbound_ICBM_indicator.png",
        "VBICBM/Voidbound_ICBM_mouth_particle.png"]


def square(fr):
    w, h = fr.size
    s = max(w, h)
    sq = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sq.paste(fr, ((s - w) // 2, (s - h) // 2))
    return sq.resize((FRAME, FRAME), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    meta = {}
    for src, (name, step) in GIFS.items():
        path = os.path.join(DL, src)
        if not os.path.exists(path):
            print("missing", src)
            continue
        im = Image.open(path)
        idx = list(range(0, im.n_frames, step))
        strip = Image.new("RGBA", (FRAME * len(idx), FRAME), (0, 0, 0, 0))
        durs = []
        for k, i in enumerate(idx):
            im.seek(i)
            strip.paste(square(im.convert("RGBA")), (k * FRAME, 0))
            durs.append((im.info.get("duration") or 70) * step / 1000)  # some GIFs store 0 ms
        strip.save(os.path.join(OUT, name + ".png"))
        meta[name] = dict(frames=len(idx), durs=durs)
        print(f"{name:10s} {len(idx)} frames")
    for still, strip in STILLS.items():
        p = os.path.join(OUT, strip + ".png")
        if os.path.exists(p):
            Image.open(p).crop((0, 0, FRAME, FRAME)).save(os.path.join(OUT, still + ".png"))
    for src in PNGS:
        p = os.path.join(DL, src)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(OUT, os.path.basename(src)))
    with open(os.path.join(OUT, "frames.json"), "w") as f:
        json.dump(meta, f)
    os.makedirs(OUT_SND, exist_ok=True)
    for s in SOUNDS:
        p = os.path.join(DL, s)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(OUT_SND, os.path.basename(s)))
            print("sound", os.path.basename(s))


if __name__ == "__main__":
    main()
