"""Station interior: wall + the three hand-drawn pictures, clock, bunk, desk + screens,
calendar, food pouch, airlock, helmet table."""
import math
import os

import numpy as np
import skia

from .core import blurred, circle, clamp, ellipse, fill, hexc, lerp, linear_gradient, mix, poly, radial_gradient, rrect, union
from .palette import (CHAR0, CHAR1, CHAR2, GREY1, GREY2, GREY3, GREY4, GREY5, PALE, RED, RED_DULL, RED_GLOW, SUIT,
                      SUIT_SHADE, VISOR, VISOR_SHEEN, desat)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_IMG = {}


def drawing(name):
    """One of the user's hand-drawn pictures (transparent PNG from drawings/), or None."""
    if name not in _IMG:
        p = os.path.join(ROOT, "drawings", name)
        _IMG[name] = skia.Image.open(p) if os.path.isfile(p) else None
    return _IMG[name]


SIGN, PHOTO, KID = "we_love_you_dad_sign.png", "wedding_photo.png", "family_drawing.png"


def draw_picture(c, name, cx, cy, height, angle=0.0, a=1.0, pin=True, look_desat=0.0):
    """Pin one of the drawings to the wall, centred at (cx, cy). Returns its rect (unrotated)."""
    img = drawing(name)
    if img is None:
        w = height * 1.3
        r = skia.Rect(cx - w / 2, cy - height / 2, cx + w / 2, cy + height / 2)
        c.drawRect(r, fill(GREY3, a))
        return r
    w = height * img.width() / img.height()
    r = skia.Rect(-w / 2, -height / 2, w / 2, height / 2)
    c.save()
    c.translate(cx, cy)
    c.rotate(angle)
    # a soft contact shadow so it sits on the wall
    c.drawRect(skia.Rect(r.left() + 4, r.top() + 6, r.right() + 6, r.bottom() + 8), blurred((0, 0, 0), 6, 0.45 * a))
    p = skia.Paint(AntiAlias=True, Alphaf=a)
    if look_desat:
        from .people import desat_matrix
        p.setColorFilter(skia.ColorFilters.Matrix(desat_matrix(look_desat)))
    c.drawImageRect(img, r, skia.SamplingOptions(skia.FilterMode.kLinear), p)
    if pin:
        c.drawCircle(0, r.top() + 8, 5, fill(GREY4, a))
        c.drawCircle(-1.5, r.top() + 6.5, 1.8, fill(PALE, 0.7 * a))
    c.restore()
    return skia.Rect(cx - w / 2, cy - height / 2, cx + w / 2, cy + height / 2)


# where the pictures hang (stage coordinates, the wall shot)
WALL_PICS = [
    (SIGN, 590, 320, 290, -3.0),
    (PHOTO, 960, 300, 250, 1.5),
    (KID, 1345, 320, 200, -2.0),
]
CLOCK_AT = (960, 560, 330)          # centre x, y, width


def draw_wall(c, bare=False, t=0.0, desat_amt=0.0, kid_gone=False, pics_alpha=1.0):
    """The sleeping-quarters wall. bare=True: pictures gone, faint pin marks and paler patches."""
    c.drawRect(skia.Rect(-400, -400, 2400, 1500), fill(CHAR1))
    # panel seams + soft light falloff
    for x in (180, 520, 1400, 1740):
        c.drawRect(skia.Rect(x - 1.5, -400, x + 1.5, 1500), fill(CHAR0))
    for y in (120, 980):
        c.drawRect(skia.Rect(-400, y - 1.5, 2400, y + 1.5), fill(CHAR0))
    c.drawCircle(960, 380, 900, radial_gradient((960, 380), 900, [(0, GREY1, 0.55), (1, GREY1, 0.0)]))
    # handrail + a vent
    c.drawPath(rrect(1500, 640, 1720, 656, 8), fill(GREY2))
    for i in range(6):
        c.drawPath(rrect(250, 180 + i * 18, 400, 188 + i * 18, 4), fill(CHAR0))
    for name, x, y, h, ang in WALL_PICS:
        if bare or (kid_gone and name == KID):
            img = drawing(name)
            w = h * (img.width() / img.height() if img else 1.3)
            # a slightly cleaner patch where it hung + the pin hole
            c.drawPath(rrect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, 3), fill(GREY1, 0.35))
            c.drawCircle(x, y - h / 2 + 8, 2.6, fill(CHAR0))
            c.drawCircle(x + 3, y - h / 2 + 12, 1.4, fill(CHAR0, 0.8))
        else:
            draw_picture(c, name, x, y, h, ang, a=pics_alpha, look_desat=desat_amt)


def draw_bunk(c, x0=560, x1=1360, y=800):
    """A wall bunk: a padded shelf with a lip, straps, a small reading light."""
    c.drawPath(rrect(x0 - 20, y - 6, x1 + 20, y + 150, 16), fill(GREY1))
    c.drawPath(rrect(x0, y - 20, x1, y + 6, 10), fill(GREY2))
    c.drawPath(rrect(x0 - 30, y + 140, x1 + 30, y + 168, 6), fill(CHAR0))
    c.drawPath(rrect(x1 - 90, y - 340, x1 - 50, y - 322, 6), fill(GREY2))


# --------------------------------------------------------------------------
# the clock
# --------------------------------------------------------------------------

SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc",
       "7": "abc", "8": "abcdefg", "9": "abcdfg", " ": ""}


def _digit(c, ch, x, y, w, h, paint, dim_paint=None):
    t = w * 0.2
    segs = {
        "a": (x + t * 0.6, y, x + w - t * 0.6, y + t),
        "d": (x + t * 0.6, y + h - t, x + w - t * 0.6, y + h),
        "g": (x + t * 0.6, y + h / 2 - t / 2, x + w - t * 0.6, y + h / 2 + t / 2),
        "f": (x, y + t * 0.6, x + t, y + h / 2 - t * 0.3),
        "b": (x + w - t, y + t * 0.6, x + w, y + h / 2 - t * 0.3),
        "e": (x, y + h / 2 + t * 0.3, x + t, y + h - t * 0.6),
        "c": (x + w - t, y + h / 2 + t * 0.3, x + w, y + h - t * 0.6),
    }
    for k, (l, tt, r, b) in segs.items():
        on = k in SEG.get(ch, "")
        if on:
            c.drawPath(rrect(l, tt, r, b, t * 0.45), paint)
        elif dim_paint is not None:
            c.drawPath(rrect(l, tt, r, b, t * 0.45), dim_paint)


def clock_button(cx, cy, w, press=0.0):
    """Top-centre of the clock's alarm button (where a fingertip lands)."""
    h = w * 0.42
    return cx + w * 0.36, cy - h / 2 - 8 - w * 0.035 * (1 - 0.6 * press)


def draw_clock(c, cx, cy, w, text="06:00", lit=1.0, colon=True, red=None, body=True, glow=1.0, press=0.0):
    """Bedside digital clock, red 7-segment digits. lit 0..1 (flashing while it rings).
    The alarm button sits on top at the right; press 0..1 pushes it in."""
    h = w * 0.42
    red = red or RED
    if body:
        bx, by = clock_button(cx, cy, w, press)
        c.drawPath(rrect(bx - w * 0.075, by, bx + w * 0.075, cy - h / 2, w * 0.012), fill(GREY3))
        c.drawPath(rrect(bx - w * 0.07, by, bx + w * 0.07, by + w * 0.008, w * 0.004), fill(GREY4))
        c.drawPath(rrect(cx - w / 2 - 8, cy - h / 2 - 8, cx + w / 2 + 8, cy + h / 2 + 14, 16), fill(GREY1))
        c.drawPath(rrect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 10), fill(hexc("#060607")))
        c.drawPath(rrect(cx - w / 2 + 10, cy + h / 2 + 2, cx - w / 2 + 40, cy + h / 2 + 8, 3), fill(GREY2))
    dw, dh = w * 0.15, h * 0.62
    x = cx - w * 0.40
    y = cy - dh / 2
    paint = fill(red, lit)
    dim = fill(red, 0.06)
    if glow > 0 and lit > 0:
        c.drawPath(rrect(cx - w * 0.42, cy - dh * 0.7, cx + w * 0.42, cy + dh * 0.7, 20),
                   blurred(red, w * 0.06, 0.28 * lit * glow))
    for ch in text:
        if ch == ":":
            if colon:
                c.drawCircle(x + dw * 0.25, y + dh * 0.3, dw * 0.09, paint)
                c.drawCircle(x + dw * 0.25, y + dh * 0.7, dw * 0.09, paint)
            x += dw * 0.5
            continue
        _digit(c, ch, x, y, dw, dh, paint, dim)
        x += dw * 1.32


# --------------------------------------------------------------------------
# the desk
# --------------------------------------------------------------------------

def draw_screen(c, x, y, w, h, t=0.0, mode="work", a=1.0, angle=0.0, alert_flash=0.0, dead=False):
    """A monitor. mode: work (cool grey lines), off, alert (red 'ALERT - MAINTENANCE NEEDED')."""
    c.save()
    c.translate(x, y)
    c.rotate(angle)
    c.drawPath(rrect(-w / 2 - 8, -h / 2 - 8, w / 2 + 8, h / 2 + 8, 8), fill(GREY1, a))
    scr = skia.Rect(-w / 2, -h / 2, w / 2, h / 2)
    if dead or mode == "off":
        c.drawRect(scr, fill(hexc("#08090b"), a))
    elif mode == "alert":
        on = 0.55 + 0.45 * alert_flash
        c.drawRect(scr, fill(mix(hexc("#1a0605"), RED, 0.55 * on), a))
        c.drawRect(skia.Rect(-w / 2 + 6, -h / 2 + 6, w / 2 - 6, h / 2 - 6), fill(hexc("#120303"), a))
        draw_alert_text(c, 0, 0, w * 0.86, on * a)
    else:
        c.drawRect(scr, fill(hexc("#151b22"), a))
        rows = 7
        for i in range(rows):
            ln = 0.35 + 0.55 * abs(math.sin(i * 2.7 + x * 0.01 + math.floor(t * 0.7 + i) * 0.9))
            yy = -h / 2 + h * (i + 0.8) / (rows + 1)
            c.drawRect(skia.Rect(-w / 2 + 10, yy, -w / 2 + 10 + (w - 20) * ln, yy + max(2, h * 0.035)), fill(GREY4, 0.55 * a))
        c.drawRect(scr, fill(GREY5, 0.05 * a))
    c.restore()


_FONT = {}


def _font(size):
    if size not in _FONT:
        tf = None
        for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]:
            if os.path.isfile(p):
                tf = skia.Typeface.MakeFromFile(p)
                break
        _FONT[size] = skia.Font(tf or skia.Typeface.MakeDefault(), size)
    return _FONT[size]


def draw_alert_text(c, cx, cy, w, a=1.0):
    big = _font(max(8, int(w * 0.17)))
    small = _font(max(6, int(w * 0.07)))
    for txt, f, dy in (("ALERT", big, -w * 0.02), ("MAINTENANCE NEEDED", small, w * 0.12)):
        tw = f.measureText(txt)
        c.drawString(txt, cx - tw / 2, cy + dy, f, fill(RED, a))


def draw_alert_closeup(c, w=1920, h=1080, flash=1.0, t=0.0):
    """Scene 3 insert: the centre screen filling the frame, 'ALERT - MAINTENANCE NEEDED' readable."""
    on = 0.6 + 0.4 * flash
    c.drawRect(skia.Rect(0, 0, w, h), fill(GREY1))
    scr = skia.Rect(70, 60, w - 70, h - 60)
    c.drawPath(rrect(scr.left(), scr.top(), scr.right(), scr.bottom(), 18), fill(hexc("#120303")))
    c.drawPath(rrect(scr.left(), scr.top(), scr.right(), scr.bottom(), 18), fill(RED, 0.10 * on))
    # a red frame band that pulses
    band = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=26)
    band.setColor4f(skia.Color4f(*RED, 0.85 * on))
    c.drawPath(rrect(scr.left() + 50, scr.top() + 50, scr.right() - 50, scr.bottom() - 50, 10), band)
    # warning triangle
    tx, ty, ts = w / 2, h * 0.30, 120
    tri = poly([(tx, ty - ts), (tx + ts * 1.1, ty + ts * 0.85), (tx - ts * 1.1, ty + ts * 0.85)], smooth=0.08)
    c.drawPath(tri, fill(RED, on))
    c.drawPath(rrect(tx - 11, ty - ts * 0.45, tx + 11, ty + ts * 0.35, 8), fill(hexc("#120303")))
    c.drawCircle(tx, ty + ts * 0.58, 13, fill(hexc("#120303")))
    for txt, f, yy in (("ALERT", _font(190), h * 0.66), ("MAINTENANCE NEEDED", _font(92), h * 0.80)):
        tw = f.measureText(txt)
        c.drawString(txt, w / 2 - tw / 2 + 4, yy + 4, f, blurred(RED, 18, 0.5 * on))
        c.drawString(txt, w / 2 - tw / 2, yy, f, fill(RED, on))
    # scanlines
    for yy in range(int(scr.top()), int(scr.bottom()), 6):
        c.drawRect(skia.Rect(scr.left(), yy, scr.right(), yy + 2), fill((0, 0, 0), 0.18))


def draw_desk(c, t=0.0, alert=0.0, alert_flash=0.0, dead=False, dust=0.0):
    """Wide view of the desk area from behind (stage coords). Screens to the left and right
    (as in the storyboard), one centre screen, panels with small white status lights."""
    c.drawRect(skia.Rect(-400, -400, 2400, 1500), fill(CHAR1))
    # back wall panels + racks
    for x0, x1 in ((80, 520), (1400, 1840)):
        c.drawPath(rrect(x0, 160, x1, 860, 10), fill(CHAR2))
        for i in range(8):
            yy = 200 + i * 80
            c.drawPath(rrect(x0 + 20, yy, x1 - 20, yy + 56, 6), fill(GREY1))
            for j in range(5):
                on = (math.sin(t * (0.6 + j * 0.13) + i * 1.7 + j) > 0.2) and not dead
                c.drawCircle(x0 + 44 + j * 22, yy + 28, 3.2, fill(PALE if on else GREY2, 0.7 if on else 1.0))
    c.drawRect(skia.Rect(-400, 880, 2400, 1500), fill(CHAR0))
    # the desk
    c.drawPath(rrect(520, 700, 1400, 740, 8), fill(GREY2))
    c.drawPath(rrect(560, 740, 1360, 900, 4), fill(GREY1))
    # screens: angled left, centre, angled right
    draw_screen(c, 700, 560, 300, 190, t, "work", angle=-4, dead=dead)
    centre_mode = "alert" if alert > 0.5 else "work"
    draw_screen(c, 960, 520, 340, 210, t + 3.1, centre_mode, alert_flash=alert_flash, dead=dead)
    draw_screen(c, 1220, 560, 300, 190, t + 5.3, "work", angle=4, dead=dead)
    if alert > 0 and not dead:
        # the red light spills onto the room
        c.drawCircle(960, 540, 700, radial_gradient((960, 540), 700, [(0, RED, 0.16 * alert * (0.6 + 0.4 * alert_flash)),
                                                                     (1, RED, 0.0)]))
    # keyboard
    c.drawPath(rrect(820, 690, 1100, 706, 4), fill(GREY3))


def draw_calendar(c, x, y, w, crossed=0, cross_anim=0.0, desat_amt=0.0):
    """A small wall calendar grid; `crossed` days already crossed off, the next being crossed
    with cross_anim 0..1."""
    h = w * 1.05
    c.drawPath(rrect(x, y, x + w, y + h, 6), fill(GREY4))
    c.drawRect(skia.Rect(x, y, x + w, y + h * 0.18), fill(GREY3))
    cell = w / 7.0
    for i in range(35):
        cx = x + (i % 7) * cell
        cy = y + h * 0.22 + (i // 7) * cell * 0.9
        c.drawRect(skia.Rect(cx + 2, cy + 2, cx + cell - 2, cy + cell * 0.9 - 2), fill(GREY5, 0.6))
        k = 1.0 if i < crossed else (cross_anim if i == crossed else 0.0)
        if k > 0:
            p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=max(1.5, cell * 0.12),
                           Color=skia.Color4f(0.12, 0.13, 0.15, 1.0), StrokeCap=skia.Paint.kRound_Cap)
            u = clamp(k * 2)
            c.drawLine(cx + 4, cy + 4, cx + 4 + (cell - 8) * u, cy + 4 + (cell * 0.9 - 8) * u, p)
            if k > 0.5:
                v = clamp(k * 2 - 1)
                c.drawLine(cx + cell - 4, cy + 4, cx + cell - 4 - (cell - 8) * v, cy + 4 + (cell * 0.9 - 8) * v, p)


def draw_food_pouch(c, x, y, s, angle=0.0):
    c.save()
    c.translate(x, y)
    c.rotate(angle)
    c.scale(s, s)
    c.drawPath(poly([(-24, -36), (24, -36), (28, 30), (-28, 30)], smooth=0.3), fill(GREY4))
    c.drawPath(rrect(-8, -50, 8, -34, 3), fill(GREY3))
    c.drawRect(skia.Rect(-20, -10, 20, 10), fill(GREY5, 0.6))
    c.restore()


def draw_airlock(c, cx, cy, h, open_amt=0.0, light=1.0, beyond=None):
    """Airlock outer door, front on: a round-cornered hatch with a porthole; it slides up to open.
    light 0..1: the red warning light above. beyond(c) draws what's outside (black space)."""
    w = h * 0.72
    frame = skia.Rect(cx - w / 2 - 40, cy - h / 2 - 40, cx + w / 2 + 40, cy + h / 2 + 40)
    c.drawPath(rrect(frame.left(), frame.top(), frame.right(), frame.bottom(), 60), fill(GREY2))
    hole = skia.Path()
    hole.addRRect(skia.RRect.MakeRectXY(skia.Rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), 48, 48))
    c.save()
    c.clipPath(hole, doAntiAlias=True)
    c.drawRect(frame, fill(hexc("#000000")))
    if beyond:
        beyond(c)
    dy = -h * 1.02 * open_amt
    c.drawPath(rrect(cx - w / 2, cy - h / 2 + dy, cx + w / 2, cy + h / 2 + dy, 48), fill(GREY3))
    c.drawCircle(cx, cy - h * 0.12 + dy, w * 0.2, fill(GREY1))
    c.drawCircle(cx, cy - h * 0.12 + dy, w * 0.16, fill(hexc("#07080a")))
    for i in range(3):
        c.drawPath(rrect(cx - w * 0.3, cy + h * 0.15 + i * 26 + dy, cx + w * 0.3, cy + h * 0.15 + i * 26 + 8 + dy, 3),
                   fill(GREY2))
    c.restore()
    # warning light above the hatch
    lx, ly = cx, frame.top() - 40
    c.drawPath(rrect(lx - 46, ly - 16, lx + 46, ly + 16, 8), fill(GREY1))
    c.drawPath(rrect(lx - 36, ly - 9, lx + 36, ly + 9, 5), fill(mix(hexc("#2a0a08"), RED, light)))
    if light > 0:
        c.drawCircle(lx, ly, 260, radial_gradient((lx, ly), 260, [(0, RED, 0.25 * light), (1, RED, 0)]))


def draw_helmet_on_table(c, x, y, s):
    """Small table with the helmet sitting on it (side view; visor facing left)."""
    c.drawPath(rrect(x - 110 * s, y, x + 110 * s, y + 16 * s, 4 * s), fill(GREY2))
    c.drawPath(rrect(x - 8 * s, y + 16 * s, x + 8 * s, y + 200 * s, 3 * s), fill(GREY1))
    c.drawPath(rrect(x - 50 * s, y - 22 * s, x + 54 * s, y + 2 * s, 8 * s), fill(SUIT_SHADE))
    c.drawCircle(x, y - 70 * s, 62 * s, fill(SUIT))
    hp = skia.Path()
    hp.addCircle(x, y - 70 * s, 62 * s)
    c.save()
    c.clipPath(hp, doAntiAlias=True)
    c.drawOval(skia.Rect(x - 92 * s, y - 120 * s, x + 6 * s, y - 24 * s), fill(VISOR))
    c.drawOval(skia.Rect(x - 80 * s, y - 112 * s, x - 30 * s, y - 92 * s), fill(VISOR_SHEEN, 0.8))
    c.restore()


PAPER_BACK = hexc("#e9e6df")


def draw_folding_paper(c, cx, cy, h, f1=0.0, f2=0.0, img=None, angle=0.0, a=1.0, scale=1.0):
    """The child's drawing being folded twice. Both folds go behind, so its top-left quarter stays on
    the outside (matching the corner that later peeks out of the pocket).
    f1: right half folds back (0..1), then f2: bottom half folds back (0..1).
    (cx, cy) = centre of the unfolded sheet; h = its height."""
    img = img or drawing(KID)
    w = h * (img.width() / img.height() if img else 1.4)
    hw, hh = w / 2, h / 2
    samp = skia.SamplingOptions(skia.FilterMode.kLinear)
    paint = skia.Paint(AntiAlias=True, Alphaf=a)
    c.save()
    c.translate(cx, cy)
    c.rotate(angle)
    c.scale(scale, scale)

    def front(qx, qy, dst, shade=0.0):
        c.drawRect(dst, fill(PAPER_BACK, a))
        if img is not None:
            src = skia.Rect(qx * img.width() / 2, qy * img.height() / 2,
                            (qx + 1) * img.width() / 2, (qy + 1) * img.height() / 2)
            c.drawImageRect(img, src, dst, samp, paint)
        if shade > 0:
            c.drawRect(dst, fill((0, 0, 0), shade * a))

    def back(dst, shade=0.10):
        c.drawRect(dst, fill(PAPER_BACK, a))
        c.drawRect(dst, fill((0, 0, 0), shade * a))

    def R(x0, y0, x1, y1):
        return skia.Rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    k1 = math.cos(math.pi * clamp(f1))
    k2 = math.cos(math.pi * clamp(f2))
    if f2 <= 0.0:
        if k1 >= 0:
            front(0, 0, R(-hw, -hh, 0, 0))
            front(0, 1, R(-hw, 0, 0, hh))
            if hw * k1 > 0.5:
                front(1, 0, R(0, -hh, hw * k1, 0), 0.2 * (1 - k1))
                front(1, 1, R(0, 0, hw * k1, hh), 0.2 * (1 - k1))
        else:
            back(R(0, -hh, hw * k1, hh), 0.18)
            front(0, 0, R(-hw, -hh, 0, 0))
            front(0, 1, R(-hw, 0, 0, hh))
        if f1 > 0.02:
            c.drawRect(skia.Rect(-1, -hh, 1, hh), fill((0, 0, 0), 0.22 * a))
    else:
        if k2 >= 0:
            front(0, 0, R(-hw, -hh, 0, 0))
            if hh * k2 > 0.5:
                front(0, 1, R(-hw, 0, 0, hh * k2), 0.2 * (1 - k2))
        else:
            back(R(-hw, 0, 0, hh * k2), 0.18)
            front(0, 0, R(-hw, -hh, 0, 0))
        c.drawRect(skia.Rect(-hw, -1, 0, 1), fill((0, 0, 0), 0.22 * a))
        c.drawRect(skia.Rect(-1, -hh, 1, 0 if k2 < 0 else hh * k2), fill((0, 0, 0), 0.22 * a))
    c.restore()
    return w


def dim_light(c, w=1920, h=1080, key=(960, 500), radius=700, dark=0.45, hi=0.10, tint=None, tint_a=0.0):
    """Light a close-up like the dim station: everything sinks into soft shadow (darker toward the
    bottom and edges), with one gentle pool of light at `key`. tint: an extra coloured wash (red alarm)."""
    c.drawRect(skia.Rect(-2000, -2000, w + 2000, h + 2000), fill((0.0, 0.0, 0.02), dark))
    sh = skia.Paint(AntiAlias=True)
    sh.setShader(skia.GradientShader.MakeLinear([skia.Point(0, h * 0.35), skia.Point(0, h * 1.05)],
                                                [skia.Color4f(0, 0, 0, 0), skia.Color4f(0, 0, 0.02, 0.35)]))
    c.drawRect(skia.Rect(-2000, -2000, w + 2000, h + 2000), sh)
    p = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kScreen)
    p.setShader(skia.GradientShader.MakeRadial(skia.Point(*key), radius,
                                               [skia.Color4f(0.85, 0.87, 0.9, hi), skia.Color4f(0.85, 0.87, 0.9, 0)]))
    c.drawRect(skia.Rect(-2000, -2000, w + 2000, h + 2000), p)
    if tint is not None and tint_a > 0:
        q = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kScreen)
        q.setColor4f(skia.Color4f(tint[0], tint[1], tint[2], tint_a))
        c.drawRect(skia.Rect(-2000, -2000, w + 2000, h + 2000), q)


def draw_suit_chest_front(c, breath=0.0, k=0.62):
    """His suited upper body from the front, head out of frame above (a medium shot for the
    hands close-ups). k scales the body: 0.62 shows both shoulders and the upper arms."""
    from .palette import PATCH, SUIT_DARK
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(CHAR1))
    c.drawCircle(960, 300, 1100, radial_gradient((960, 300), 1100, [(0, GREY1, 0.45), (1, GREY1, 0.0)]))
    c.save()
    c.translate(960, -40)
    c.scale(k, k)
    c.translate(-960, 0)
    b = breath
    # upper arms hanging at his sides (behind the torso edge), elbows bent forward
    for side in (-1, 1):
        x0 = 960 + side * 760
        c.drawPath(rrect(x0 - 150, 250 + b, x0 + 150, 1500, 140), fill(SUIT_SHADE))
    c.drawPath(rrect(130, 60 + b, 1790, 2200, 300), fill(SUIT))
    c.drawPath(rrect(700, -80 + b, 1220, 110 + b, 70), fill(SUIT_SHADE))                     # neck ring
    c.drawPath(rrect(820, 300 + b, 1100, 430 + b, 20), fill(SUIT_SHADE))                     # chest unit
    for i in range(3):
        c.drawCircle(880 + i * 80, 365 + b, 16, fill(SUIT_DARK))
    c.drawPath(rrect(360, 1120 + b, 1560, 1190 + b, 20), fill(SUIT_SHADE))                   # waist ring
    # chest pocket on his left (screen right) + the orange patch
    c.drawPath(rrect(1260, 300 + b, 1520, 560 + b, 18), fill(SUIT_SHADE))
    c.drawPath(rrect(1252, 290 + b, 1528, 340 + b, 14), fill(mix(SUIT_SHADE, (0, 0, 0), 0.08)))
    c.drawPath(rrect(1290, 360 + b, 1342, 412 + b, 4), fill(PATCH))
    c.restore()


def chest_point(x, y, k=0.62):
    """A point given in draw_suit_chest_front's unscaled coordinates -> stage coordinates."""
    return 960 + (x - 960) * k, -40 + y * k
