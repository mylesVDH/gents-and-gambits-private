"""One-off asset preprocessor (needs Pillow).

Reads assets/raw/<Folder>/<Name>.png and writes game-ready sprites to
assets/sprites/<Folder>/<Name>.png:
  * transparent images are cropped to their content
  * images on a white background get the background flood-filled away
  * photos with a solid background become round "token" portraits
  * everything is downscaled so the longest side is at most 256 px

The game only needs pygame; run this again only if you add new raw art:
    python tools/prepare_assets.py
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "assets", "raw")
OUT = os.path.join(ROOT, "assets", "sprites")
MAX_SIDE = 256

# Manual overrides: "Folder/Name" -> mode ("crop", "white", "token")
OVERRIDES = {
    "Random shit/Golden Arnoud": "white",
}


def corner_pixels(im):
    w, h = im.size
    pts = [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]
    return [im.getpixel(p) for p in pts]


def detect_mode(im):
    cs = corner_pixels(im)
    opaque = [c for c in cs if c[3] > 200]
    # Busts cut off at the bottom edge still have transparent top corners.
    if len(opaque) <= 1 or (cs[0][3] < 50 and cs[1][3] < 50):
        return "crop"
    if all(c[0] > 230 and c[1] > 230 and c[2] > 230 for c in opaque):
        return "white"
    return "token"


def remove_white(im):
    w, h = im.size
    rgb = im.convert("RGB")
    marker = (255, 0, 255)
    for p in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if rgb.getpixel(p) != marker:
            ImageDraw.floodfill(rgb, p, marker, thresh=40)
    px_src = im.load()
    px_m = rgb.load()
    out = im.copy()
    px_o = out.load()
    for y in range(h):
        for x in range(w):
            if px_m[x, y] == marker:
                r, g, b, _ = px_src[x, y]
                px_o[x, y] = (r, g, b, 0)
    # soften the cut edge a bit
    a = out.getchannel("A").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
    out.putalpha(a)
    return out


def make_token(im):
    """Square crop biased to the top (faces) + circular mask + ring."""
    w, h = im.size
    side = min(w, h)
    left = (w - side) // 2
    top = 0 if h > w else 0
    sq = im.crop((left, top, left + side, top + side)).convert("RGBA")
    size = sq.size[0]
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    token = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    token.paste(sq, (0, 0), mask)
    ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rw = max(3, size // 40)
    ImageDraw.Draw(ring).ellipse((rw // 2, rw // 2, size - 1 - rw // 2, size - 1 - rw // 2),
                                 outline=(20, 20, 30, 255), width=rw)
    token.alpha_composite(ring)
    return token


def process(path, key):
    im = Image.open(path).convert("RGBA")
    if max(im.size) > 900:
        im.thumbnail((900, 900), Image.LANCZOS)
    mode = OVERRIDES.get(key) or detect_mode(im)
    if mode == "white":
        im = remove_white(im)
    elif mode == "token":
        im = make_token(im)
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return im, mode


def main():
    count = 0
    for folder in sorted(os.listdir(RAW)):
        src_dir = os.path.join(RAW, folder)
        if not os.path.isdir(src_dir):
            continue
        dst_dir = os.path.join(OUT, folder)
        os.makedirs(dst_dir, exist_ok=True)
        for fn in sorted(os.listdir(src_dir)):
            if not fn.lower().endswith(".png"):
                continue
            key = f"{folder}/{fn[:-4]}"
            im, mode = process(os.path.join(src_dir, fn), key)
            im.save(os.path.join(dst_dir, fn))
            print(f"{mode:6s} {key} -> {im.size}")
            count += 1
    print(f"done: {count} sprites")


if __name__ == "__main__":
    sys.exit(main())
