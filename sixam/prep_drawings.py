"""Prepare the hand-drawn pictures: remove the flat grey canvas around each drawing
(flood fill from the edges, so grey INSIDE a drawing stays), trim, and save as
transparent PNGs in drawings/.

    python prep_drawings.py

Inputs (drawings/originals/): family_drawing.png, we_love_you_dad_sign.png, wedding_photo.png
Drop in better scans with the same names and re-run.
"""
import os
from collections import deque

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "drawings", "originals")
DST = os.path.join(ROOT, "drawings")
NAMES = ["family_drawing.png", "we_love_you_dad_sign.png", "wedding_photo.png"]


def remove_background(im, tol=22):
    a = np.asarray(im.convert("RGBA")).astype(np.int32)
    h, w = a.shape[:2]
    rgb = a[..., :3]
    # background colour = most common colour on the border
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    vals, counts = np.unique(border, axis=0, return_counts=True)
    bg = vals[counts.argmax()]
    close = (np.abs(rgb - bg).max(axis=2) <= tol) | (a[..., 3] < 10)
    seen = np.zeros((h, w), bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if close[y, x] and not seen[y, x]:
                seen[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if close[y, x] and not seen[y, x]:
                seen[y, x] = True
                q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < h and 0 <= xx < w and not seen[yy, xx] and close[yy, xx]:
                seen[yy, xx] = True
                q.append((yy, xx))
    out = a.copy()
    out[..., 3] = np.where(seen, 0, out[..., 3])
    # soften the cut edge: pixels next to removed background get partial alpha by their
    # distance from the bg colour (keeps the anti-aliased pen edge)
    d = np.abs(rgb - bg).max(axis=2)
    edge = (~seen) & (np.roll(seen, 1, 0) | np.roll(seen, -1, 0) | np.roll(seen, 1, 1) | np.roll(seen, -1, 1))
    out[..., 3] = np.where(edge, np.clip(d * 4, 0, 255), out[..., 3])
    img = Image.fromarray(out.astype(np.uint8), "RGBA")
    bbox = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    return img.crop(bbox) if bbox else img


def main():
    for n in NAMES:
        p = os.path.join(SRC, n)
        if not os.path.isfile(p):
            print("missing:", n)
            continue
        im = remove_background(Image.open(p))
        im.save(os.path.join(DST, n))
        print("wrote", n, im.size)


if __name__ == "__main__":
    main()
