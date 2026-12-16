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


# ---------------------------------------------------------------- fixes (round 1)

DESK_POSE_LIVE = {"breath": 0.2, "arm_l": 0.4, "arm_r": 0.6}
DESK_POSE_DEAD = {"lean": 0.35, "head_drop": 0.55, "tilt": -3, "head": -6}
DESK_AT = (960, 860, 1.9)          # scenes 2 and 13 share this exactly


def f_desk_live(c):
    R.draw_desk(c, t=2.0)
    P.draw_crew_back_seated(c, *DESK_AT, DESK_POSE_LIVE)
    R.draw_calendar(c, 1560, 120, 150, crossed=11)


def f_desk_dead(c):
    R.draw_desk(c, t=2.0, dead=True)
    P.draw_crew_back_seated(c, *DESK_AT, DESK_POSE_DEAD, look=P.Look(desat=1.0), skeleton=True)
    R.draw_calendar(c, 1560, 120, 150, crossed=11, desat_amt=1.0)
    rng = np.random.default_rng(3)
    for _ in range(140):
        x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(1, 3)
        c.drawCircle(x, y, r, fill(PALE, rng.uniform(0.05, 0.22)))


def zoomed(fn, cx, cy, k):
    def z(c):
        c.save()
        c.translate(W / 2, H / 2)
        c.scale(k, k)
        c.translate(-cx, -cy)
        fn(c)
        c.restore()
    return z


CLOCK_CLOSE = (960, 560, 1100)


def _clock_bg(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(CHAR1))


def f_clock_clean(c):
    _clock_bg(c)
    R.draw_clock(c, *CLOCK_CLOSE)


def f_clock_reach(c):
    _clock_bg(c)
    R.draw_clock(c, *CLOCK_CLOSE)
    bx, by = R.clock_button(*CLOCK_CLOSE)
    P.draw_hand(c, bx + 260, by - 150, -135, 1.4)


def f_clock_press(c):
    _clock_bg(c)
    R.draw_clock(c, *CLOCK_CLOSE, lit=1.0, press=1.0)
    bx, by = R.clock_button(*CLOCK_CLOSE, press=1.0)
    P.draw_hand(c, bx + 4, by + 2, -150, 1.4, press=1.0)


def f_clock_12(c):
    _clock_bg(c)
    R.draw_clock(c, *CLOCK_CLOSE, red=RED_DULL, glow=0.6)


def f_alert(c):
    R.draw_alert_closeup(c, W, H, flash=1.0)


def f_alert_wide(c):
    R.draw_desk(c, t=2.0, alert=1.0, alert_flash=1.0)
    P.draw_crew_back_seated(c, *DESK_AT, {"breath": 0.0, "lean": -0.15, "arm_l": 0.1, "arm_r": 0.1})


def f_scale(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H, alpha=0.7)
    S.draw_sun(c, 1780, 120, 40)
    S.draw_earth(c, 1320, 560, 330, rot=20)
    S.draw_asteroid(c, 470, 520, 290, rot=20)


def f_scene8(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H)
    S.draw_sun(c, 1700, 170, 60)
    S.draw_moon(c, 260, 190, 34)
    S.draw_earth(c, 1180, 1280, 760, rot=40)
    S.draw_asteroid(c, 180, 760, 600, rot=10)
    px = S.draw_station_arm(c, -100, 2020, 640, 1.0, panel_light=1.0)
    rig = P.make_suit_side()
    rig.draw(c, {}, P.Look(), facing=1, x=px - 70, y=640 - 30, scale=0.5)


def f_scene14(c):
    c.drawRect(skia.Rect(0, 0, W, H), fill(SPACE))
    S.stars(c, W, H)
    S.draw_rubble_ring(c, 1180, 640, 620)
    S.draw_station(c, 560, 420, 0.9, rot=-8)


FIX_PANELS = [
    ("2  Living astronaut at the desk", f_desk_live),
    ("13  Skeleton: same chair, same size, same framing", f_desk_dead),
    ("13  (detail of the same frame, 2.4x)", zoomed(f_desk_dead, 960, 640, 2.4)),
    ("1  Clock: clean 06:00 first", f_clock_clean),
    ("1  Hand reaches in from above right, digits clear", f_clock_reach),
    ("1  Finger presses the alarm button", f_clock_press),
    ("12  Same close-up: ringing, dull red, no hand", f_clock_12),
    ("3  Wide: he stops, pushes back", f_alert_wide),
    ("3  Insert: full-screen alert, readable", f_alert),
    ("Asteroid to scale with Earth", f_scale),
    ("8  Asteroid slides in (same wide as 6)", f_scene8),
    ("14  Station drifting, rubble ring, no asteroid", f_scene14),
]


def main(out=None, panels=None, title_txt="06:00  -  style sheet"):
    cols, tw, th, pad, lab = 3, 960, 540, 24, 44
    panels = panels or PANELS
    rows = math.ceil(len(panels) / cols)
    SW = cols * tw + (cols + 1) * pad
    SH = rows * (th + lab) + (rows + 1) * pad + 90
    sheet = skia.Surface(SW, SH)
    c = sheet.getCanvas()
    c.clear(skia.Color4f(0.09, 0.09, 0.1, 1))
    title = R._font(46)
    c.drawString(title_txt, pad, 64, title, fill(PALE))
    font = R._font(24)
    for i, (label, fn) in enumerate(panels):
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
    if len(sys.argv) > 1 and sys.argv[1] == "fixes":
        main(os.path.join(ROOT, "renders", "style_sheet_fixes.png"), FIX_PANELS, "06:00  -  style sheet, fixes")
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else None)
