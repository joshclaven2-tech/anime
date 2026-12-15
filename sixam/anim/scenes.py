"""The scenes of '06:00'. Each scene is a function scene(c, lt, P) that draws one frame on a
1920x1080 stage at local time lt (seconds into the shot). P = the shot's "params" from shots.json,
so every timing below can be changed there without touching code.
The camera (zoom / pan) is applied by render.py from the shot's "camera" keys before this is called.
"""
import math

import numpy as np
import skia

from . import people as P_
from . import props as R
from . import space as S
from .core import Track, clamp, ease, fill, hexc, lerp, ramp, rrect
from .palette import BLACK, CHAR1, GREY1, GREY2, GREY3, PALE, RED, RED_DULL, SPACE, SUIT, SUIT_SHADE

W, H = 1920, 1080
SCENES = {}


def scene(name):
    def deco(fn):
        SCENES[name] = fn
        return fn
    return deco


def breath(t, period=4.2, phase=0.0):
    return math.sin(2 * math.pi * (t / period + phase))


def black(c):
    c.drawRect(skia.Rect(-4000, -4000, 8000, 8000), fill(BLACK))


def alarm_beat(t, start):
    """1 while a beep-group sounds (first half of each second after `start`), else 0, softened."""
    if t < start:
        return 0.0
    f = (t - start) % 1.0
    return clamp(f / 0.04) * (1 - clamp((f - 0.42) / 0.06))


# ======================================================================================
# 1 / 12 : the clock and the wall
# ======================================================================================

SLEEPER_AT = (1010, 700, 1.25)


def draw_sleeper(c, t, stir=0.0):
    """Asleep in the bunk, head at the right, back to us (mirrored so his arm is on the clock side)."""
    x, y, s = SLEEPER_AT
    c.save()
    c.translate(x, y)
    c.scale(-1, 1)
    P_.draw_crew_in_bunk(c, 0, 0, s, {"breath": breath(t, 5.0), "stir": stir})
    c.restore()


def hand_track(h0, pa, reach=1.4):
    """Fingertip offset from the alarm button + angle + press over time.
    h0: hand starts moving in; pa: the moment the button goes down."""
    off = (420, 230)
    near = (16, -24)
    keys = [
        (h0, {"p": off, "a": -52.0, "press": 0.0}),
        (max(h0 + 0.1, pa - 0.45), {"p": (40, -36), "a": -58.0}, "out"),       # arrives, slows
        (pa - 0.18, {"p": near, "a": -60.0}, "sine"),                         # a tiny lift: anticipation
        (pa, {"p": (0, 3), "press": 1.0}, "in"),                               # down
        (pa + 0.45, {"p": (0, 3), "press": 1.0}),
        (pa + 0.8, {"p": (24, -30), "press": 0.0}, "out"),
        (pa + 0.8 + reach, {"p": off, "a": -50.0}, "in"),
    ]
    return Track(keys)


@scene("wake")
def sc_wake(c, lt, P):
    """Scenes 1 / 12 and the montage 'alarm off' beats. Params:
    black_until  seconds of black at the start (alarm already bleeping)
    hand_in      when the hand starts reaching in (null = no hand: scene 12)
    press_at     when the button goes down (the alarm stops)
    sleeper      draw him asleep in the bunk
    bare         the wall without pictures (scene 12)
    dull         dull red clock (scene 12)
    alarm_start  when the beeping began (for the glow pulse)"""
    if lt < P.get("black_until", 0.0):
        black(c)
        return
    bare = P.get("bare", False)
    R.draw_wall(c, bare=bare)
    R.draw_bunk(c)
    press_at = P.get("press_at")
    ringing = press_at is None or lt < press_at
    beat = alarm_beat(lt, P.get("alarm_start", 0.0)) if ringing else 0.0
    cx, cy, w = R.CLOCK_AT
    hand_in = P.get("hand_in")
    hp = None
    if hand_in is not None and press_at is not None and hand_in <= lt <= press_at + 0.8 + P.get("withdraw", 1.4):
        hp = hand_track(hand_in, press_at, P.get("withdraw", 1.4)).at(lt)
    press = hp["press"] if hp else 0.0
    red = RED_DULL if P.get("dull") else RED
    R.draw_clock(c, cx, cy, w, red=red, glow=(0.55 + 0.45 * beat) * (0.6 if P.get("dull") else 1.0), press=press)
    if P.get("sleeper", False):
        stir = ramp(lt, P.get("stir_at", 99), P.get("stir_at", 99) + 1.2) * (1 - ramp(lt, P.get("stir_at", 99) + 1.6,
                                                                                         P.get("stir_at", 99) + 3.4))
        draw_sleeper(c, lt, stir)
    if hp:
        bx, by = R.clock_button(cx, cy, w, press)
        dx, dy = hp["p"]
        P_.draw_hand(c, bx + dx, by + dy, hp["a"], 0.42, press=press)


# ======================================================================================
# 2 / 3 / 13 : the desk
# ======================================================================================

DESK_AT = (960, 860, 1.9)        # scenes 2, 3 and 13 share this exactly


def typing_pose(t, on=1.0):
    a = 0.35 + on * 0.22 * abs(math.sin(t * 7.3))
    b = 0.35 + on * 0.22 * abs(math.sin(t * 6.1 + 1.3))
    return a, b


@scene("desk")
def sc_desk(c, lt, P):
    """Scenes 2 / 3 at the desk, from behind. Params:
    action   'type' | 'eat' | 'alert' | 'pushback'
    day      days already crossed on the calendar
    alert_at (alert) when the screen turns red
    t0       offset added to the clock driving screens + breathing (keeps the montage varied)"""
    action = P.get("action", "type")
    t = lt + P.get("t0", 0.0)
    alert_at = P.get("alert_at", 0.0 if action in ("pushback",) else None)
    alert = 0.0
    flash = 0.0
    if alert_at is not None and lt >= alert_at:
        alert = 1.0
        flash = 0.5 + 0.5 * math.cos(2 * math.pi * (lt - alert_at) * 1.1)
    R.draw_desk(c, t=t, alert=alert, alert_flash=flash)
    R.draw_calendar(c, 1560, 120, 150, crossed=P.get("day", 11))
    x, y, s = DESK_AT
    pose = {"breath": breath(t)}
    if action == "type":
        pose["arm_l"], pose["arm_r"] = typing_pose(t)
        pose["head"] = 2.0 * math.sin(t * 0.7)
    elif action == "alert":
        # typing, then frozen: the hands stop, the head lifts a little, breathing catches
        stop = clamp((lt - alert_at - 0.25) / 0.3) if alert_at is not None else 0.0
        a, b = typing_pose(t, on=1 - stop)
        pose["arm_l"], pose["arm_r"] = a, b
        pose["lean"] = -0.25 * ramp(lt, alert_at + 0.2, alert_at + 0.9, "out")
        pose["head"] = 0.0
        pose["breath"] = breath(t) * (1 - 0.6 * stop)
    elif action == "pushback":
        # anticipation (a small lean in), then he shoves away from the desk toward us
        a0 = P.get("push_at", 0.8)
        ant = ramp(lt, a0 - 0.45, a0, "out") * (1 - ramp(lt, a0, a0 + 0.25))
        push = ramp(lt, a0, a0 + 1.6, "out")
        settle = math.sin(clamp((lt - a0 - 1.6) / 1.2) * math.pi) * 0.03
        pose["lean"] = 0.25 * ant - 0.35 * push
        pose["arm_l"] = pose["arm_r"] = 0.35 * (1 - push)
        y = y + 230 * push + 6 * settle * 100
        s = s * (1 + 0.38 * push + settle)
        x = x + 40 * push
    elif action == "eat":
        _eat(c, lt, P, pose, x, y, s)
        return
    P_.draw_crew_back_seated(c, x, y, s, pose)


def _eat(c, lt, P, pose, x, y, s):
    """A food pouch drifts in, he catches it, eats (pouch hidden behind his head), lets it float off."""
    d = P.get("dur", 4.0)
    tr = Track([
        (0.0, {"p": (1560, 330), "r": -20.0}),
        (0.38 * d, {"p": (1075, 590), "r": 10.0}, "out"),
        (0.52 * d, {"p": (968, 585), "r": 0.0}),
        (0.80 * d, {"p": (968, 585), "r": 0.0}),
        (1.00 * d, {"p": (1130, 470), "r": 25.0}, "in"),
    ]).at(lt)
    arm = ramp(lt, 0.28 * d, 0.40 * d) * (1 - ramp(lt, 0.80 * d, 0.95 * d))
    pose["arm_r"] = 0.35 + 0.9 * arm
    pose["arm_l"] = 0.35
    pose["head_drop"] = -0.12 * ramp(lt, 0.5 * d, 0.6 * d) * (1 - ramp(lt, 0.76 * d, 0.84 * d))
    behind = 0.47 * d < lt < 0.84 * d
    px, py = tr["p"]
    if behind:
        R.draw_food_pouch(c, px, py, 1.6, tr["r"])
    P_.draw_crew_back_seated(c, x, y, s, pose)
    if not behind:
        R.draw_food_pouch(c, px, py, 1.6, tr["r"])


@scene("alert_insert")
def sc_alert_insert(c, lt, P):
    flash = 0.5 + 0.5 * math.cos(2 * math.pi * (lt + P.get("phase", 0.0)) * 1.1)
    R.draw_alert_closeup(c, W, H, flash=flash)


@scene("calendar")
def sc_calendar(c, lt, P):
    """Close-up: a pen crosses off one more day. Params: day (already crossed), cross_from, cross_to."""
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(CHAR1))
    c.drawCircle(960, 500, 900, R.radial_gradient((960, 500), 900, [(0, GREY1, 0.5), (1, GREY1, 0.0)]))
    x0, y0, w = 620, 140, 680
    day = P.get("day", 12)
    k = ramp(lt, P.get("cross_from", 0.25) * P.get("dur", 3.0), P.get("cross_to", 0.75) * P.get("dur", 3.0), "linear")
    R.draw_calendar(c, x0, y0, w, crossed=day, cross_anim=k)
    # pen tip position along the two strokes
    h = w * 1.05
    cell = w / 7.0
    cx = x0 + (day % 7) * cell
    cy = y0 + h * 0.22 + (day // 7) * cell * 0.9
    if k < 0.5:
        u = clamp(k * 2)
        tip = (cx + 4 + (cell - 8) * u, cy + 4 + (cell * 0.9 - 8) * u)
    else:
        v = clamp(k * 2 - 1)
        tip = (cx + cell - 4 - (cell - 8) * v, cy + 4 + (cell * 0.9 - 8) * v)
    d = P.get("dur", 3.0)
    come = 1 - ramp(lt, 0.0, 0.25 * d, "out")
    go = ramp(lt, 0.8 * d, d, "in")
    ox, oy = 420 * (come + go), 360 * (come + go)
    tx, ty = tip[0] + ox, tip[1] + oy - 6 * (1 - clamp(k * 20))
    # pen: dark body from the tip up to the right, then the hand holding it
    pen = R.poly([(tx, ty), (tx + 10, ty - 18), (tx + 150, ty - 150), (tx + 136, ty - 166), (tx - 4, ty - 26)], smooth=0.1)
    c.drawPath(pen, fill(GREY3))
    c.drawPath(pen, fill(hexc("#1b1d21"), 0.6))
    P_.draw_hand(c, tx + 70, ty - 60, -40, 1.0, pinch=1.0)


# ======================================================================================
# 4 : suiting up, by the picture wall
# ======================================================================================

SUIT_AT = (1250, 950, 1.15)
HELMET_TABLE = (1560, 800, 0.9)


def arm_angles_to(shoulder, target, side):
    """(shoulder deg, elbow deg) for draw_suit_back to point an arm at target."""
    vx, vy = target[0] - shoulder[0], target[1] - shoulder[1]
    th = math.degrees(math.atan2(-vx, vy))      # rotation that sends (0, 1) along (vx, vy)
    return (th * side, 0.0)


def suit_shoulder(x, y, s, side):
    return x + side * 66 * s, y - 300 * s


def float_bob(t):
    return 5 * math.sin(2 * math.pi * t / 6.5), 1.2 * math.sin(2 * math.pi * t / 8.0)


@scene("suit_reach")
def sc_suit_reach(c, lt, P):
    """In the suit (helmet off), floating by the wall; he rises and reaches for the drawing."""
    R.draw_wall(c)
    R.draw_bunk(c)
    R.draw_clock(c, *R.CLOCK_AT)
    R.draw_helmet_on_table(c, *HELMET_TABLE)
    x, y, s = SUIT_AT
    by, sway = float_bob(lt)
    r0, r1 = P.get("rise_from", 2.0), P.get("rise_to", 3.6)
    rise = ramp(lt, r0, r1)
    y = y - 150 * rise + by
    x = x + 30 * rise
    sh = suit_shoulder(x, y, s, 1)
    target = (1352, 240)
    reach = ramp(lt, r0 + 0.3, r1 + 0.2)
    a_rest = (6.0, 10.0)
    a_up = arm_angles_to(sh, target, 1)
    arm_r = (lerp(a_rest[0], a_up[0], reach), lerp(a_rest[1], a_up[1], reach))
    P_.draw_suit_back(c, x, y, s, {"helmet": False, "breath": 3 * breath(lt), "sway": sway, "arm_r": arm_r,
                                   "arm_l": (8.0 + 6 * reach, 14.0), "head": 6 * reach})


@scene("suit_unpin")
def sc_suit_unpin(c, lt, P):
    """Close on the drawing: a hand pinches the pin and pulls it; a second hand catches the sheet."""
    R.draw_wall(c, kid_gone=True)
    name, x, y, h, ang = R.WALL_PICS[2]
    pull = P.get("pull_at", 1.4)
    free = ramp(lt, pull + 0.2, pull + 1.6, "out")
    px, py = x - 8 * free, y + 10 * free
    pa = ang - 5 * free
    sc = 1 + 0.05 * free
    # contact shadow fades as the sheet comes off the wall
    w = h * R.drawing(R.KID).width() / R.drawing(R.KID).height()
    c.drawRect(skia.Rect(px - w / 2 + 4, py - h / 2 + 6, px + w / 2 + 6, py + h / 2 + 8),
               R.blurred((0, 0, 0), 6 + 10 * free, 0.45 * (1 - 0.6 * free)))
    R.draw_folding_paper(c, px, py, h, img=R.drawing(R.KID), angle=pa, scale=sc)
    pin_x, pin_y = x, y - h / 2 + 8
    tr = Track([
        (0.0, {"p": (pin_x + 220, pin_y - 200), "pinch": 0.0}),
        (pull - 0.4, {"p": (pin_x + 6, pin_y + 4), "pinch": 0.0}, "out"),
        (pull - 0.1, {"p": (pin_x + 4, pin_y + 2), "pinch": 1.0}),
        (pull + 0.4, {"p": (pin_x + 26, pin_y - 14), "pinch": 1.0}, "out"),
        (pull + 1.6, {"p": (pin_x + 240, pin_y - 220), "pinch": 1.0}, "in"),
    ]).at(lt)
    tx, ty = tr["p"]
    pinned = lt < pull
    if pinned:
        c.drawCircle(pin_x, pin_y, 5, fill(R.GREY4))
        c.drawCircle(pin_x - 1.5, pin_y - 1.5, 1.8, fill(PALE, 0.7))
    else:
        c.drawCircle(tx - 4, ty - 2, 5, fill(R.GREY4))
    P_.draw_hand(c, tx, ty, -145, 0.32, pinch=tr["pinch"], sleeve=SUIT)
    # the other hand comes up under the sheet to catch it
    k = ramp(lt, pull + 0.1, pull + 0.9, "out")
    P_.draw_hand(c, lerp(x - 160, px - w / 2 + 30, k), lerp(y + 330, py + h / 2 - 6, k), 24, 0.36, sleeve=SUIT)


@scene("suit_fold")
def sc_suit_fold(c, lt, P):
    """He holds the sheet in front of the empty spot on the wall and folds it twice."""
    R.draw_wall(c, kid_gone=True)
    d = P.get("dur", 6.0)
    f1 = ramp(lt, P.get("fold1", [0.8, 2.3])[0], P.get("fold1", [0.8, 2.3])[1])
    f2 = ramp(lt, P.get("fold2", [3.0, 4.5])[0], P.get("fold2", [3.0, 4.5])[1])
    away = ramp(lt, d - 1.0, d, "in")
    cx, cy = 1300, 470 + 260 * away
    h = 250
    by = 3 * math.sin(lt * 1.4)
    cy += by
    img = R.drawing(R.KID)
    w = h * img.width() / img.height()
    hw, hh = w / 2, h / 2
    k1 = math.cos(math.pi * f1)
    k2 = math.cos(math.pi * f2)
    # left hand holds the left edge (top-left once folded)
    lx, ly = cx - hw + 8, lerp(cy, cy - hh / 2, ramp(lt, 2.4, 2.9))
    # right hand follows the folding edge
    if f2 <= 0:
        rx, ry = cx + hw * k1 - 8 * (1 if k1 > 0 else -1), cy
    else:
        rx, ry = cx - hw / 2 + 10, cy + hh * k2 - 6
    behind_r = (f2 <= 0 and k1 < 0) or (f2 > 0 and k2 < 0)
    if behind_r:
        P_.draw_hand(c, rx, ry, -24, 0.4, sleeve=SUIT)
    R.draw_folding_paper(c, cx, cy, h, f1, f2, img)
    if not behind_r:
        P_.draw_hand(c, rx, ry, -24, 0.4, sleeve=SUIT)
    P_.draw_hand(c, lx, ly, 30, 0.4, sleeve=SUIT, pinch=0.6)


@scene("suit_pocket")
def sc_suit_pocket(c, lt, P):
    """Close on the chest pocket: the folded drawing slides in, a hand presses it down, smooths the flap."""
    size, cx, cy = 640, 960, 650
    k = size / 400.0
    sink = ramp(lt, P.get("slide", [0.4, 2.2])[0], P.get("slide", [0.4, 2.2])[1], "out")
    corner = lerp(1.6, 0.22, sink)
    by = 4 * math.sin(lt * 1.3)
    P_.draw_pocket_closeup(c, cx, cy + by, size, "glove", drawing_img=R.drawing(R.KID), corner=corner, hand=False)
    # fingertip on the top edge of the paper
    top_local = (-40 + 30, -170 - 120 * corner - 60)
    tx, ty = cx + top_local[0] * k, cy + by + top_local[1] * k
    away = ramp(lt, P.get("away", 3.0), P.get("away", 3.0) + 1.0, "in")
    smooth = ramp(lt, 2.3, 2.9) * (1 - away)
    if smooth > 0:
        # the hand moves down to smooth the flap shut
        ty = lerp(ty, cy + by - 160 * k, smooth)
    P_.draw_hand(c, tx + 40 * away, ty - 700 * away, 172, 1.05, sleeve=SUIT, press=smooth)


@scene("suit_helmet")
def sc_suit_helmet(c, lt, P):
    """Wide by the wall again (the drawing's spot is empty): he takes the helmet and puts it on."""
    R.draw_wall(c, kid_gone=True)
    R.draw_bunk(c)
    R.draw_clock(c, *R.CLOCK_AT)
    x, y, s = SUIT_AT
    by, sway = float_bob(lt + 3)
    x = x + 40 * ramp(lt, 0.0, 1.2)
    y = y + by
    tx, ty, ts = HELMET_TABLE
    hx0, hy0 = tx, ty - 70 * ts                                   # helmet resting on its table
    head = (x, y - 388 * s)
    g0, up, on = P.get("grab", 1.3), P.get("raise", 2.9), P.get("on", 4.5)
    tr = Track([
        (0.0, {"h": (hx0, hy0)}),
        (g0, {"h": (hx0, hy0)}),
        (up, {"h": (head[0] + 10, head[1] - 175)}, "sine"),
        (up + 0.35, {"h": (head[0], head[1] - 170)}, "out"),
        (on, {"h": (head[0], head[1])}, "sine"),
    ]).at(lt)
    hx, hy = tr["h"]
    shr = suit_shoulder(x, y, s, 1)
    shl = suit_shoulder(x, y, s, -1)
    reach = ramp(lt, 0.3, g0)
    lower = ramp(lt, on + 0.2, on + 1.4)
    rest = (6.0, 10.0)
    a_tab = arm_angles_to(shr, (hx0, hy0 + 20), 1)
    a_r_hold = arm_angles_to(shr, (hx + 52 * s, hy + 10), 1)
    a_l_hold = arm_angles_to(shl, (hx - 52 * s, hy + 10), -1)
    both = ramp(lt, g0 + 0.4, up)
    if lt < g0:
        arm_r = lerp(rest, a_tab, reach)
    else:
        arm_r = a_r_hold
    arm_l = lerp(rest, a_l_hold, both)
    if lt > on:
        arm_r = lerp(a_r_hold, rest, lower)
        arm_l = lerp(a_l_hold, rest, lower)
    on_head = lt >= on
    if not on_head:
        R.draw_helmet_on_table(c, tx, ty, ts) if lt < g0 else _table_only(c, tx, ty, ts)
    else:
        _table_only(c, tx, ty, ts)
    P_.draw_suit_back(c, x, y, s, {"helmet": on_head, "breath": 3 * breath(lt), "sway": sway,
                                   "arm_r": arm_r, "arm_l": arm_l})
    if not on_head and lt >= g0:
        r = 50 * s
        c.drawPath(R.ellipse(hx, hy - 58 * s + 58 * s, r, 54 * s), fill(SUIT))
        c.drawPath(R.ellipse(hx, hy - 42 * s, 30 * s, 8 * s), fill(SUIT_SHADE, 0.6))


def _table_only(c, x, y, s):
    c.drawPath(rrect(x - 110 * s, y, x + 110 * s, y + 16 * s, 4 * s), fill(GREY2))
    c.drawPath(rrect(x - 8 * s, y + 16 * s, x + 8 * s, y + 200 * s, 3 * s), fill(GREY1))
    c.drawPath(rrect(x - 50 * s, y - 22 * s, x + 54 * s, y + 2 * s, 8 * s), fill(SUIT_SHADE))


# ======================================================================================
# 5 : the airlock
# ======================================================================================

@scene("airlock")
def sc_airlock(c, lt, P):
    """Red light, he pats the pocket once, the outer door slides open onto black."""
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(CHAR1))
    for xx in (300, 1620):
        c.drawRect(skia.Rect(xx - 2, -2000, xx + 2, 4000), fill(R.CHAR0))
    o0, o1 = P.get("open", [6.0, 9.0])
    opn = ramp(lt, o0, o1, "sine")
    pulse = 0.55 + 0.45 * math.cos(2 * math.pi * lt * 0.9)
    R.draw_airlock(c, 960, 480, 680, open_amt=opn, light=pulse,
                   beyond=lambda cc: S.stars(cc, 1920, 1080, alpha=0.9))
    # red wash over the room from the warning light
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(RED, 0.05 * pulse))
    by, sway = float_bob(lt)
    drift = ramp(lt, P.get("drift", [8.5, 12.0])[0], P.get("drift", [8.5, 12.0])[1], "in")
    x, y, s = 960, 1400 + by - 90 * drift, 2.0 - 0.16 * drift
    p0 = P.get("pat_at", 3.0)
    up = ramp(lt, p0, p0 + 0.6) * (1 - ramp(lt, p0 + 1.6, p0 + 2.3))
    tap = math.sin(clamp((lt - p0 - 0.7) / 0.45) * math.pi)
    arm_r = (lerp(6.0, 34.0, up), lerp(10.0, 110.0, up) - 14 * tap)
    P_.draw_suit_back(c, x, y, s, {"helmet": True, "breath": 3 * breath(lt, 3.6), "sway": sway, "arm_r": arm_r})
