"""
Painted-looking backgrounds, drawn in stage coordinates (1920 x 1080 design frame).

Every layer takes a `cam` = (cx, cy, zoom) and a parallax factor: far layers move less.
Depth is sold by atmospheric perspective: far = lighter + hazier, near = darker.
"""

import math
import random

import skia

from .core import circle, blurred, fill, hexc, linear_gradient, mix, poly, radial_gradient, rrect, union

SW, SH = 1920.0, 1080.0

# ---- palettes -------------------------------------------------------------
DAWN = {
    "sky_top": hexc("#2f3a4c"),
    "sky_mid": hexc("#5d6777"),
    "sky_low": hexc("#a08c7a"),
    "horizon": hexc("#dca569"),
    "sun": hexc("#f3c98a"),
    "far": hexc("#a49388"),      # distant keep, hazy
    "mid": hexc("#615d63"),      # courtyard walls
    "figures": hexc("#2c2d33"),  # drilling soldiers, mid-distance
    "ground_far": hexc("#7a6c60"),
    "ground_near": hexc("#34333a"),
}

FOG = {
    "sky_top": hexc("#cfd3d4"),
    "sky_low": hexc("#e9eaea"),
    "water_far": hexc("#dfe1e1"),
    "water_near": hexc("#b4b9bb"),
    "fog": hexc("#eef0ef"),
}

INTERIOR = {
    "wall": hexc("#24262c"),
    "wall_lit": hexc("#4a4a50"),
    "floor": hexc("#16171a"),
}


class Cam:
    """2D camera over the stage. zoom 1 = the 1920x1080 design frame."""

    def __init__(self, cx=SW / 2, cy=SH / 2, zoom=1.0, rot=0.0, W=1920, H=1080, dx=0.0, dy=0.0):
        self.cx, self.cy, self.zoom, self.rot, self.W, self.H = cx, cy, zoom, rot, W, H
        self.dx, self.dy = dx, dy      # screen-space shake offset (output px)

    def apply(self, c, parallax=1.0):
        """Set the canvas so stage coords draw correctly for a layer at the given parallax."""
        k = self.W / SW
        c.translate(self.W / 2 + self.dx, self.H / 2 + self.dy)
        c.rotate(self.rot)
        c.scale(k * (1 + (self.zoom - 1) * parallax), k * (1 + (self.zoom - 1) * parallax))
        px = SW / 2 + (self.cx - SW / 2) * parallax
        py = SH / 2 + (self.cy - SH / 2) * parallax
        c.translate(-px, -py)


def layer(c, cam, parallax, fn, *a, **kw):
    c.save()
    cam.apply(c, parallax)
    fn(c, *a, **kw)
    c.restore()


# ==========================================================================
# dawn courtyard
# ==========================================================================

def dawn_sky(c, horizon=600.0, sun_x=1350.0, P=DAWN):
    c.drawRect(skia.Rect(-2000, -1500, 4000, horizon + 400),
               linear_gradient((0, -300), (0, horizon + 60),
                               [(0.0, P["sky_top"], 1), (0.45, P["sky_mid"], 1), (0.82, P["sky_low"], 1),
                                (1.0, P["horizon"], 1)]))
    c.drawCircle(sun_x, horizon + 30, 520, radial_gradient((sun_x, horizon + 30), 520,
                                                           [(0, P["sun"], 0.55), (0.35, P["horizon"], 0.22),
                                                            (1, P["horizon"], 0.0)]))
    # long thin dawn clouds
    rnd = random.Random(5)
    for i in range(9):
        y = horizon - 80 - rnd.random() * 380
        x = rnd.random() * 2600 - 400
        w = 260 + rnd.random() * 520
        col = mix(P["sky_mid"], P["horizon"], 0.25 + 0.5 * (y - (horizon - 460)) / 460)
        c.drawOval(skia.Rect(x, y, x + w, y + 10 + rnd.random() * 14), blurred(col, 6, 0.45))


def keep_far(c, horizon=600.0, P=DAWN):
    """Distant castle keep + towers, lighter and hazy."""
    col = P["far"]
    base = horizon + 10
    shapes = [rrect(-300, base - 120, 2400, base + 400, 0)]
    for x, w, h in [(120, 90, 260), (330, 160, 200), (560, 70, 300), (900, 240, 170), (1180, 80, 330),
                    (1500, 130, 240), (1760, 90, 290), (2000, 160, 200)]:
        shapes.append(poly([(x, base), (x, base - h), (x + w, base - h), (x + w, base)]))
        for k in range(int(w // 26)):
            cx = x + 6 + k * 26
            shapes.append(rrect(cx, base - h - 14, cx + 14, base - h + 1, 1))
        shapes.append(poly([(x - 6, base - h), (x + w / 2, base - h - min(90, w * 0.55)), (x + w + 6, base - h)]))
    p = union(*shapes)
    c.drawPath(p, fill(col))
    # haze over it
    c.drawRect(skia.Rect(-400, base - 360, 2400, base + 40),
               linear_gradient((0, base - 360), (0, base + 40),
                               [(0, P["sky_low"], 0.0), (1, P["horizon"], 0.35)]))


def courtyard_walls(c, horizon=600.0, P=DAWN, gate_x=None):
    base = horizon + 150
    col = P["mid"]
    top = base - 260
    shapes = [rrect(-600, top, 2600, base + 20, 0)]
    for k in range(80):
        x = -600 + k * 42
        shapes.append(rrect(x, top - 26, x + 24, top + 2, 1))
    for x in (180, 1500):
        shapes.append(rrect(x, top - 160, x + 150, base + 20, 2))
        for k in range(4):
            shapes.append(rrect(x + 4 + k * 38, top - 186, x + 28 + k * 38, top - 158, 1))
    p = union(*shapes)
    if gate_x is not None:
        arch = union(rrect(gate_x - 70, base - 190, gate_x + 70, base + 30, 0), circle(gate_x, base - 190, 70))
        p = skia.Op(p, arch, skia.PathOp.kDifference_PathOp)
    c.drawPath(p, fill(col))
    # warm light grazing the top edge
    c.drawRect(skia.Rect(-600, top - 30, 2600, top + 40),
               linear_gradient((0, top - 30), (0, top + 40), [(0, P["horizon"], 0.18), (1, P["horizon"], 0.0)]))
    # slit windows
    for x in range(-500, 2600, 230):
        c.drawPath(rrect(x, top + 70, x + 10, top + 120, 4), fill(mix(col, P["horizon"], 0.25)))


def courtyard_ground(c, horizon=600.0, P=DAWN):
    base = horizon + 150
    c.drawRect(skia.Rect(-2000, base, 4000, 2600),
               linear_gradient((0, base), (0, 1150),
                               [(0, P["ground_far"], 1), (0.35, mix(P["ground_far"], P["ground_near"], 0.6), 1),
                                (1, P["ground_near"], 1)]))
    # long dawn light across the flagstones
    c.drawRect(skia.Rect(-2000, base, 4000, base + 90),
               linear_gradient((0, base), (0, base + 90), [(0, P["horizon"], 0.16), (1, P["horizon"], 0.0)]))
    rnd = random.Random(9)
    for i in range(26):
        y = base + 20 + (rnd.random() ** 1.8) * 360
        x = rnd.random() * 2600 - 400
        c.drawLine(x, y, x + 60 + rnd.random() * 140, y, fill(mix(P["ground_far"], P["horizon"], 0.12), 0.25))


# ==========================================================================
# fog / water
# ==========================================================================

def fog_sky(c, horizon=560.0, P=FOG):
    c.drawRect(skia.Rect(-3000, -2000, 5000, horizon),
               linear_gradient((0, -200), (0, horizon), [(0, P["sky_top"], 1), (1, P["sky_low"], 1)]))
    c.drawRect(skia.Rect(-3000, horizon, 5000, 3000),
               linear_gradient((0, horizon), (0, 1200), [(0, P["water_far"], 1), (1, P["water_near"], 1)]))
    # the horizon dissolves into a glowing band
    c.drawRect(skia.Rect(-3000, horizon - 70, 5000, horizon + 70),
               linear_gradient((0, horizon - 70), (0, horizon + 70),
                               [(0, P["fog"], 0), (0.5, P["fog"], 0.9), (1, P["fog"], 0)]))


def far_shapes(c, horizon=560.0, P=FOG, seed=3):
    """Barely-there shapes in the fog: a far bank, a few dead trees, posts."""
    rnd = random.Random(seed)
    col = mix(P["sky_low"], hexc("#9aa0a3"), 0.35)
    bank = skia.Path()
    bank.moveTo(-3000, horizon + 6)
    x = -3000
    while x < 5000:
        x += 140 + rnd.random() * 200
        bank.lineTo(x, horizon - 6 - rnd.random() * 18)
    bank.lineTo(5000, horizon + 6)
    bank.close()
    c.drawPath(bank, blurred(col, 3, 0.55))
    for i in range(7):
        tx = rnd.random() * 3800 - 900
        h = 40 + rnd.random() * 70
        p = skia.Path()
        p.moveTo(tx, horizon)
        p.lineTo(tx + 2, horizon - h)
        p.moveTo(tx + 1, horizon - h * 0.6)
        p.lineTo(tx + 18 * (1 if rnd.random() > .5 else -1), horizon - h * 0.85)
        pt = fill(col, 0.5)
        pt.setStyle(skia.Paint.kStroke_Style)
        pt.setStrokeWidth(3)
        c.drawPath(p, pt)


def fog_bands(c, t, y0, y1, P=FOG, alpha=0.5, seed=1, speed=8.0):
    """Soft horizontal banks of fog drifting slowly (drawn between depth layers)."""
    rnd = random.Random(seed)
    for i in range(10):
        y = y0 + rnd.random() * (y1 - y0)
        w = 500 + rnd.random() * 900
        h = 30 + rnd.random() * 70
        x = (rnd.random() * 3600 - 900 + t * speed * (0.6 + rnd.random())) % 3600 - 900
        c.drawOval(skia.Rect(x, y - h / 2, x + w, y + h / 2), blurred(P["fog"], h * 0.45, alpha * (0.5 + rnd.random() * 0.5)))


def water_ripples(c, t, horizon, P=FOG, seed=2):
    rnd = random.Random(seed)
    for i in range(40):
        d = rnd.random()
        y = horizon + 10 + d ** 1.6 * 500
        x = (rnd.random() * 3000 - 500 + t * 6 * (0.5 + d)) % 3000 - 500
        w = 30 + d * 180
        c.drawLine(x, y, x + w, y, fill(mix(P["water_near"], hexc("#8d9396"), 0.3), 0.18 + d * 0.15))


# ==========================================================================
# interior (quarters)
# ==========================================================================

def quarters_room(c, P=INTERIOR, window_x=1240, dawn=DAWN):
    c.drawRect(skia.Rect(-1000, -1000, 3000, 3000), fill(P["wall"]))
    # window: dawn sky seen through a tall arched opening
    wx, wy, ww, wh = window_x, 260, 220, 360
    win = union(rrect(wx, wy + ww / 2, wx + ww, wy + wh, 0), circle(wx + ww / 2, wy + ww / 2, ww / 2))
    c.save()
    c.clipPath(win, doAntiAlias=True)
    c.drawRect(skia.Rect(wx, wy, wx + ww, wy + wh),
               linear_gradient((0, wy), (0, wy + wh), [(0, dawn["sky_mid"], 1), (0.7, dawn["sky_low"], 1),
                                                       (1, dawn["horizon"], 1)]))
    c.restore()
    # mullion
    c.drawRect(skia.Rect(wx + ww / 2 - 5, wy, wx + ww / 2 + 5, wy + wh), fill(P["wall"]))
    # light pool on the wall + floor
    c.drawCircle(wx + ww / 2, wy + wh * 0.6, 700, radial_gradient((wx + ww / 2, wy + wh * 0.6), 700,
                                                                  [(0, dawn["horizon"], 0.16), (1, dawn["horizon"], 0)]))
    c.drawRect(skia.Rect(-1000, 840, 3000, 3000),
               linear_gradient((0, 840), (0, 1100), [(0, mix(P["floor"], P["wall_lit"], 0.4), 1), (1, P["floor"], 1)]))
    c.drawPath(poly([(wx - 40, 840), (wx + ww + 40, 840), (wx + ww + 260, 1100), (wx - 180, 1100)]),
               fill(dawn["horizon"], 0.07))
