"""Style sheet for '06:00': every character, prop and place on one PNG, before animating.

    python -m anim.sheet            -> renders/style_sheet.png
"""
import math
import os
import sys

import numpy as np
import skia
from PIL import Image

from . import people as P
from . import props as R
from . import space as S
from .core import fill, hexc, rrect
from .palette import (BLACK, CHAR1, GREY1, GREY4, PALE, RED_DULL, SPACE)

W, H = 1920, 1080
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def stage(fn):
    surf = skia.Surface(W, H)
    c = surf.getCanvas()
    c.clear(skia.Color4f(*BLACK, 1.0))
    fn(c)
    return surf.makeImageSnapshot()


# ---------------------------------------------------------------- panels

def p_wall(c):
    R.draw_wall(c)
    R.draw_bunk(c)
    R.draw_clock(c, *R.CLOCK_AT)
    P.draw_crew_in_bunk(c, 960, 700, 1.25, {"breath": 0.3})


def p_wall_bare(c):
    R.draw_wall(c, bare=True)
    R.draw_bunk(c)
    R.draw_clock(c, *R.CLOCK_AT, red=RED_DULL, glow=0.5)


def p_clock_close(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(CHAR1))
    R.draw_clock(c, 960, 520, 1100)
    P.draw_hand(c, 1250, 330, -28, 1.4, press=0.5)


def p_desk(c):
    R.draw_desk(c, t=2.0, alert=1.0, alert_flash=1.0)
    P.draw_crew_back_seated(c, 960, 860, 1.9, {"breath": 0.2, "arm_l": 0.4, "arm_r": 0.6})
    R.draw_calendar(c, 1560, 120, 150, crossed=11, cross_anim=0.6)


def p_desk_skeleton(c):
    R.draw_desk(c, t=2.0, dead=True)
    P.draw_crew_back_seated(c, 960, 860, 1.9, {"lean": 0.8, "head_drop": 0.7, "tilt": -4, "head": -10},
                            look=P.Look(desat=1.0), skeleton=True)
    R.draw_calendar(c, 1560, 120, 150, crossed=11, desat_amt=1.0)
    rng = np.random.default_rng(3)
    for _ in range(120):
        x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(1, 3)
        c.drawCircle(x, y, r, fill(PALE, rng.uniform(0.05, 0.25)))


def p_suit(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(CHAR1))
    # out of the suit, from behind (seated) shown elsewhere; here: the suit
    P.draw_suit_back(c, 330, 960, 1.9, {"helmet": False})
    P.draw_suit_back(c, 780, 960, 1.9, {"helmet": True, "arm_r": (24, 40)})
    rig = P.make_suit_side()
    pose = {"drawing_in_pocket": True}
    rig.draw(c, pose, P.Look(), facing=1, x=1260, y=960 - 0, scale=1.9)
    R.draw_helmet_on_table(c, 1680, 760, 1.3)


def p_airlock(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(CHAR1))
    R.draw_airlock(c, 760, 600, 640, open_amt=0.45, light=1.0,
                   beyond=lambda cc: S.stars(cc, W, H, alpha=0.8))
    R.draw_food_pouch(c, 1420, 420, 1.6, angle=14)
    R.draw_calendar(c, 1330, 620, 220, crossed=9, cross_anim=0.5)


def earth_reflection(c, rect):
    l, t, r, b = rect
    c.drawRect(skia.Rect(l, t, r, b), fill(SPACE))
    S.draw_earth_breaking(c, 20, -10, 46, 30, 3.0)


def p_helmet(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H, alpha=0.6)
    P.draw_helmet_front(c, 960, 430, 560, reflection=earth_reflection, press=0.8)


def p_pockets(c):
    c.save()
    c.clipRect(skia.Rect(0, 0, W / 2, H))
    P.draw_pocket_closeup(c, W / 4, H / 2 + 60, 760, "glove", press=0.3, drawing_img=R.drawing(R.KID), corner=0.25)
    c.restore()
    c.save()
    c.clipRect(skia.Rect(W / 2, 0, W, H))
    P.draw_pocket_closeup(c, W * 0.75, H / 2 + 60, 760, "bone", look=P.Look(desat=1.0),
                          drawing_img=R.drawing(R.KID), corner=0.6)
    c.restore()
    c.drawRect(skia.Rect(W / 2 - 3, 0, W / 2 + 3, H), fill(BLACK))


def p_exterior(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H)
    S.draw_sun(c, 1700, 170, 60)
    S.draw_moon(c, 260, 190, 34)
    S.draw_earth(c, 1180, 1280, 760, rot=40)
    px = S.draw_station_arm(c, -100, 2020, 640, 1.0, panel_light=0.0)
    rig = P.make_suit_side()
    rig.draw(c, {"arm_n_u": -70, "arm_n_l": -30}, P.Look(), facing=1, x=px - 70, y=640 - 30, scale=0.5)


def p_earths(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H, alpha=0.7)
    S.draw_earth(c, 330, 540, 260, rot=20)
    S.draw_asteroid(c, 330 + 330, 260, 110, rot=20)
    S.draw_earth_breaking(c, 960, 540, 260, 20, 4.0)
    S.draw_rubble_ring(c, 1590, 540, 260)


def p_station(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H)
    S.draw_rubble_ring(c, 1300, 620, 340, a=0.6)
    S.draw_station(c, 620, 480, 0.9, rot=-8)
    S.draw_asteroid(c, 1650, 200, 160, rot=50)


PANELS = [
    ("1 / 12  Wall, clock, bunk (pictures up)", p_wall),
    ("12  Same wall, bare: pin marks, dull clock", p_wall_bare),
    ("1 / 12  Clock close-up + hand", p_clock_close),
    ("2 / 3  Desk from behind (alert on)", p_desk),
    ("13  Same desk: the skeleton", p_desk_skeleton),
    ("4  Out of the suit / suit back / side rig / helmet table", p_suit),
    ("5  Airlock, food pouch, calendar", p_airlock),
    ("10  Helmet front: Earth breaking in the visor", p_helmet),
    ("7 / 13  Pocket: glove  |  bony hand + drawing corner", p_pockets),
    ("6  Exterior: truss, panel light, Sun, Moon, Earth", p_exterior),
    ("Earth + asteroid  |  impact  |  rubble ring", p_earths),
    ("14  Station drifting, rubble ring", p_station),
]


def main(out=None):
    cols, tw, th, pad, lab = 3, 960, 540, 24, 44
    rows = math.ceil(len(PANELS) / cols)
    SW = cols * tw + (cols + 1) * pad
    SH = rows * (th + lab) + (rows + 1) * pad + 90
    sheet = skia.Surface(SW, SH)
    c = sheet.getCanvas()
    c.clear(skia.Color4f(0.09, 0.09, 0.1, 1))
    title = R._font(46)
    c.drawString("06:00  -  style sheet", pad, 64, title, fill(PALE))
    font = R._font(24)
    for i, (label, fn) in enumerate(PANELS):
        print("panel", label, flush=True)
        img = stage(fn)
        col, row = i % cols, i // cols
        x = pad + col * (tw + pad)
        y = 90 + pad + row * (th + lab + pad)
        c.drawImageRect(img, skia.Rect(x, y, x + tw, y + th), skia.SamplingOptions(skia.FilterMode.kLinear))
        c.drawString(label, x, y + th + 32, font, fill(GREY4))
    out = out or os.path.join(ROOT, "renders", "style_sheet.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.makeImageSnapshot().save(out, skia.kPNG)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
