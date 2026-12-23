#!/usr/bin/env python3
"""Convert a picture to photo.bin for the MY Ham Dash photo screen (experimental).

Usage:
    python3 make_photo.py picture.jpg [--gamma 1.4] [--grayscale] [--out photo.bin]

The output is 2816 bytes: 768 palette bytes (256 colors, R G B each) followed by
2048 palette indices (64 x 32 pixels, row by row). Copy it to the board as photo.bin.
Needs Python 3 and Pillow (pip install pillow).
"""
import argparse
from PIL import Image, ImageOps

W, H = 64, 32


def convert(path, gamma=1.4, grayscale=False):
    im = Image.open(path).convert("RGB")
    # Crop the centre to the 2:1 panel shape, then shrink to 64 x 32.
    w, h = im.size
    target = W / H
    if w / h > target:
        nw = int(h * target)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / target)
        im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im = im.resize((W, H), Image.LANCZOS)
    if grayscale:
        im = ImageOps.grayscale(im).convert("RGB")
    # LED drive curve, as the settings page does: value = (v/255)^gamma * 255.
    lut = [round(255 * ((v / 255.0) ** gamma)) for v in range(256)]
    im = Image.eval(im, lambda v: lut[v])
    # Adaptive 256-colour palette.
    q = im.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:256 * 3]
    pal += [0] * (256 * 3 - len(pal))
    idx = list(q.tobytes())
    if len(idx) != W * H:
        raise SystemExit("unexpected size")
    return bytes(pal) + bytes(idx)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("picture")
    ap.add_argument("--gamma", type=float, default=1.4, help="1 = as photo, higher = darker midtones")
    ap.add_argument("--grayscale", action="store_true")
    ap.add_argument("--out", default="photo.bin")
    a = ap.parse_args()
    data = convert(a.picture, a.gamma, a.grayscale)
    assert len(data) == 768 + 2048
    with open(a.out, "wb") as f:
        f.write(data)
    print("wrote", a.out, len(data), "bytes")


if __name__ == "__main__":
    main()
