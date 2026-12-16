"""The scenes of '06:00'. Each scene is a function scene(c, lt, P) that draws one frame on a
1920x1080 stage at local time lt (seconds into the shot). P = the shot's "params" from shots.json,
so every timing below can be changed there without touching code.
The camera (zoom / pan, always gently drifting) is applied by render.py before this is called.

Motion rules used throughout (see anim/core.py):
  Track     keyframes joined by smooth splines (no kinks, no linear starts / stops)
  ramp      eased 0..1 transitions (every ease starts and ends at zero speed)
  settle    a small overshoot + settle after a move ends
  wander    slow idle motion so a character is never completely still
  Overlap   in turns and reaches the head leads, the body follows, the arms land last
"""
import math

import skia

from . import people as P_
from . import props as R
from . import space as S
from .core import Track, clamp, ease, fill, hexc, lerp, ramp, rrect, settle, wander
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
    return ease(clamp(f / 0.05)) * (1 - ease(clamp((f - 0.42) / 0.08)))


def window(lt, t0, t1, fade=0.3):
    """1 inside [t0, t1], easing in and out over `fade` seconds at each end."""
    return ramp(lt, t0, t0 + fade) * (1 - ramp(lt, t1 - fade, t1))


# ======================================================================================
# 1 / 12 : the clock and the wall
# ======================================================================================

SLEEPER_AT = (1010, 800, 1.25)
LATE = "14:37"                       # the clock in the suit-up shots: hours after the alarm


def draw_sleeper(c, t, stir=0.0):
    """Asleep in the bunk, head at the right, back to us (mirrored so his arm is on the clock side)."""
    x, y, s = SLEEPER_AT
    c.save()
    c.translate(x, y)
    c.scale(-1, 1)
    P_.draw_crew_in_bunk(c, 0, 0, s, {"breath": breath(t, 5.0), "stir": stir})
    c.restore()


def hand_times(h0, pa, w, withdraw):
    rest = 0.12 + 0.9 * w
    lift = pa + rest + 0.3 + 0.6 * w
    return rest, lift, lift + withdraw


def hand_track(h0, pa, w=0.0, withdraw=1.2):
    """The hand that switches the alarm off: fingertip offset from the button, angle, press.
    It travels on an arc from the lower right (always clear of the digits).
    w = weight 0..1: 0 brisk (quick reach, a tiny lift before pressing, a snappy release),
    1 slow and heavy (drags in low, sinks onto the button, rests there, slides off downward)."""
    A = pa - h0
    rest, lift, end = hand_times(h0, pa, w, withdraw)
    off_in, off_out = (420, 240), (400 - 40 * w, 260 + 90 * w)
    mid = (170 + 30 * w, -50 + 70 * w)
    near = (14 + 6 * w, -26 + 16 * w)
    return Track([
        (h0, {"p": off_in, "a": -48.0, "press": 0.0}),
        (h0 + 0.6 * A, {"p": mid, "a": -55.0 - 8 * w}),
        (pa - 0.14 - 0.25 * w, {"p": near, "a": -60.0 - 10 * w, "press": 0.0}),
        (pa, {"p": (0, 3 + 3 * w), "press": 1.0}, "stop"),
        (pa + rest, {"p": (0, 3 + 4 * w), "press": 1.0}),
        (lift, {"p": (28 + 24 * w, -22 + 46 * w), "press": 0.0}),
        (end, {"p": off_out, "a": -46.0 - 14 * w}),
    ])


@scene("wake")
def sc_wake(c, lt, P):
    """Scenes 1 / 12 and the montage 'alarm off' beats. Params:
    black_until  seconds of black at the start (alarm already bleeping)
    hand_in      when the hand starts reaching in (null = no hand: scene 12)
    press_at     when the button goes down (the alarm stops)
    weight       0 = brisk hand ... 1 = slow, heavy hand (the montage gets heavier each loop)
    withdraw     seconds the hand takes to leave
    sleeper      draw him asleep in the bunk;  stir_at: when he stirs
    bare / dull  scene 12: the wall without pictures, the dull red clock
    alarm_start  when the beeping began (drives the glow pulse)"""
    if lt < P.get("black_until", 0.0):
        black(c)
        return
    R.draw_wall(c, bare=P.get("bare", False))
    R.draw_bunk(c)
    press_at = P.get("press_at")
    ringing = press_at is None or lt < press_at
    beat = alarm_beat(lt, P.get("alarm_start", 0.0)) if ringing else 0.0
    cx, cy, w = R.CLOCK_AT
    hand_in = P.get("hand_in")
    hp = None
    wgt = P.get("weight", 0.0)
    wd = P.get("withdraw", 1.2)
    if hand_in is not None and press_at is not None:
        _, lift, end = hand_times(hand_in, press_at, wgt, wd)
        if hand_in <= lt <= end:
            hp = hand_track(hand_in, press_at, wgt, wd).at(lt)
    press = 0.0
    if hp:
        press = hp["press"]
    if press_at is not None:
        # the button springs back with a little overshoot once released
        _, lift, _ = hand_times(hand_in or 0, press_at, wgt, wd)
        press -= settle(lt, lift - 0.1, 0.25, period=0.3, decay=7.0)
    red = RED_DULL if P.get("dull") else RED
    R.draw_clock(c, cx, cy, w, red=red, glow=(0.55 + 0.45 * beat) * (0.6 if P.get("dull") else 1.0), press=press)
    if P.get("sleeper", False):
        st = P.get("stir_at", 99)
        stir = ramp(lt, st, st + 1.2) * (1 - ramp(lt, st + 1.6, st + 3.4))
        draw_sleeper(c, lt, stir)
    if hp:
        bx, by = R.clock_button(cx, cy, w, max(0.0, hp["press"]))
        dx, dy = hp["p"]
        P_.draw_hand(c, bx + dx, by + dy, hp["a"], 0.42, press=hp["press"])


# ======================================================================================
# 2 / 3 / 13 : the desk
# ======================================================================================

DESK_AT = (960, 860, 1.9)        # scenes 2, 3 and 13 share this exactly


def shoulder_y(lean, br):
    return -102 + 18 * lean + 1.5 * br


def idle_pose(t, P, amount=1.0):
    """Never fully still: breathing, small head moves, a slow sway. P: slump 0..1 (montage loops
    sink lower), prop (head resting on his left hand)."""
    slump = P.get("slump", 0.0)
    pose = {
        "breath": breath(t),
        "head": amount * (3.0 * wander(t, 1, 0.9)) - 3 * slump,
        "tilt": amount * 1.1 * wander(t, 2, 0.5) - 1.5 * slump,
        "turn": amount * 0.12 * wander(t, 4, 0.35),
        "head_drop": amount * 0.04 * wander(t, 3, 0.6) + 0.22 * slump,
        "lean": 0.45 * slump,
    }
    if P.get("prop"):
        # leaning his head on his left hand
        sh = shoulder_y(pose["lean"], pose["breath"])
        drop = pose["head_drop"] + 0.1
        pose["head_drop"] = drop
        pose["head"] = -12 + 1.5 * wander(t, 6, 0.5)
        pose["tilt"] = -3 + 0.6 * wander(t, 7, 0.4)
        pose["hand_l"] = (-22, sh - 4 + 30 * drop - 26)
    return pose


def typing_arms(t, on=1.0):
    a = 0.35 + on * (0.12 * abs(math.sin(t * 7.3)) + 0.06 * math.sin(t * 2.1))
    b = 0.35 + on * (0.12 * abs(math.sin(t * 6.1 + 1.3)) + 0.06 * math.sin(t * 1.7 + 2))
    return a, b


def draw_pouch_local(c, x, y, s, lx, ly, rot):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    R.draw_food_pouch(c, lx, ly, 0.42, rot)
    c.restore()


@scene("desk")
def sc_desk(c, lt, P):
    """Scenes 2 / 3 at the desk, from behind. Params:
    action   'type' | 'eat' | 'alert' | 'pushback'
    day      days already crossed off on the calendar on the wall
    slump    0..1 how much he has sunk (montage loops: 0, 0.5, 1);  prop: head on his hand
    alert_at when the screen turns red;  push_at / glance / rise: see pushback below
    t0       offset for screens, breathing and idle motion (keeps the montage shots different)"""
    action = P.get("action", "type")
    t = lt + P.get("t0", 0.0)
    alert_at = P.get("alert_at", 0.0 if action == "pushback" else None)
    alert, flash = 0.0, 0.0
    if alert_at is not None and lt >= alert_at:
        alert = ease(clamp((lt - alert_at) / 0.15))
        flash = 0.5 + 0.5 * math.cos(2 * math.pi * (lt - alert_at) * 1.1)
    R.draw_desk(c, t=t, alert=alert, alert_flash=flash)
    R.draw_calendar(c, 1560, 120, 150, crossed=P.get("day", 11))
    x, y, s = DESK_AT
    pose = idle_pose(t, P)
    if action == "type":
        a, b = typing_arms(t)
        if not P.get("prop"):
            pose["arm_l"] = a
        pose["arm_r"] = b
    elif action == "alert":
        # typing, then frozen: hands stop, he sits back a little, the idle motion almost stops
        stop = ramp(lt, alert_at + 0.2, alert_at + 0.6)
        a, b = typing_arms(t, on=1 - stop)
        pose = idle_pose(t, P, amount=1 - 0.7 * stop)
        pose["arm_l"], pose["arm_r"] = a, b
        back = ramp(lt, alert_at + 0.25, alert_at + 1.1, "out")
        pose["lean"] = -0.25 * back + settle(lt, alert_at + 1.1, -0.04)
        pose["head_drop"] = pose["head_drop"] - 0.08 * ramp(lt, alert_at + 0.15, alert_at + 0.7, "out")
        pose["breath"] = breath(t) * (1 - 0.6 * stop)
    elif action == "pushback":
        x, y, s, pose = _pushback(lt, t, P, x, y, s)
    elif action == "eat":
        _eat(c, lt, t, P, pose, x, y, s)
        return
    P_.draw_crew_back_seated(c, x, y, s, pose)


def _pushback(lt, t, P, x, y, s):
    """He shoves back from the desk toward us (a small lean-in first), settles, glances toward the
    pictures for a beat (head first, shoulders after), turns back, and rises out of the chair."""
    a0 = P.get("push_at", 0.8)
    g0 = P.get("glance", 3.0)
    r0 = P.get("rise", 5.6)
    tr = Track([
        (0.0, {"lean": 0.0, "dy": 0.0, "sc": 1.0, "dx": 0.0}),
        (a0 - 0.45, {"lean": 0.28}),
        (a0 + 0.3, {"lean": -0.12, "dy": 70.0, "sc": 1.11, "dx": 12.0}),
        (a0 + 1.7, {"lean": -0.35, "dy": 230.0, "sc": 1.38, "dx": 40.0}, "stop"),
        (r0, {"lean": -0.3}),
        (r0 + 1.6, {"lean": -0.05}),
    ]).at(lt)
    # the glance: head leads, the shoulders follow a few frames later, then back
    turn = -0.95 * (ramp(lt, g0, g0 + 0.55, "out") - ramp(lt, g0 + 1.9, g0 + 2.5))
    head = -9 * (ramp(lt, g0 + 0.08, g0 + 0.7, "out") - ramp(lt, g0 + 2.0, g0 + 2.7))
    tilt = -2.5 * (ramp(lt, g0 + 0.2, g0 + 0.95) - ramp(lt, g0 + 2.1, g0 + 2.9))
    turn += settle(lt, g0 + 0.55, -0.06, 0.6)
    # rising out of the chair (zero g: slow, the head leads)
    rise = ramp(lt, r0, r0 + 2.2, "in")
    pose = idle_pose(t, P, amount=0.5)
    pose.update({
        "lean": tr["lean"],
        "arm_l": 0.35 * (1 - ramp(lt, a0, a0 + 1.0)), "arm_r": 0.35 * (1 - ramp(lt, a0, a0 + 1.0)),
        "turn": pose["turn"] + turn, "head": pose["head"] * 0.5 + head, "tilt": pose["tilt"] * 0.5 + tilt,
        "body_dy": -150 * rise, "head_drop": pose["head_drop"] - 0.12 * ramp(lt, r0 - 0.2, r0 + 0.5),
    })
    dy = tr["dy"] + settle(lt, a0 + 1.7, 9, 0.7, 3.0)
    return x + tr["dx"], y + dy, s * tr["sc"], pose


def _eat(c, lt, t, P, pose, x, y, s):
    """The pouch is in his right hand: up to his mouth (hidden behind his head), a few squeezes,
    down again; he lets go and it drifts slowly beside his hand (zero g)."""
    d = P.get("dur", 4.0)
    sh = shoulder_y(pose["lean"], pose["breath"])
    rest = (66, sh + 44)
    mouth = (14, sh - 34 + 30 * pose["head_drop"])
    t_rel = 0.84 * d
    tr = Track([
        (0.0, {"h": rest, "r": 8.0}),
        (0.18 * d, {"h": (70, sh + 20)}),
        (0.34 * d, {"h": (52, sh - 18), "r": -6.0}),
        (0.46 * d, {"h": mouth, "r": -14.0}, "stop"),
        (0.70 * d, {"h": mouth, "r": -14.0}),
        (t_rel, {"h": (72, sh + 18), "r": 4.0}),
        (d, {"h": (64, sh + 46)}),
    ]).at(lt)
    hx, hy = tr["h"]
    if 0.46 * d < lt < 0.70 * d:
        hy += 2.5 * math.sin((lt - 0.46 * d) * 9)                 # squeezing / eating
    pose["hand_r"] = (hx, hy)
    pose["arm_l"] = pose.get("arm_l", 0.35)
    held = lt < t_rel
    if held:
        pose["hold_r"] = lambda cc, px, py: R.draw_food_pouch(cc, px + 2, py - 20, 0.42, tr["r"])
    P_.draw_crew_back_seated(c, x, y, s, pose)
    if not held:
        u = lt - t_rel
        rx, ry = 72 + 2, sh + 18 - 20
        draw_pouch_local(c, x, y, s, rx + 9 * u + 2 * u * u, ry - 5 * u, 4 + 14 * u)


@scene("alert_insert")
def sc_alert_insert(c, lt, P):
    flash = 0.5 + 0.5 * math.cos(2 * math.pi * (lt + P.get("phase", 0.0)) * 1.1)
    R.draw_alert_closeup(c, W, H, flash=flash)


@scene("calendar")
def sc_calendar(c, lt, P):
    """Close-up: the pen crosses off one more day (two strokes, lifting between them).
    Params: day (days already crossed: each montage loop shows more), strokes [start, end] (seconds)."""
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(CHAR1))
    c.drawCircle(960, 500, 900, R.radial_gradient((960, 500), 900, [(0, GREY1, 0.5), (1, GREY1, 0.0)]))
    d = P.get("dur", 3.0)
    x0, y0, w = 620, 140, 680
    day = P.get("day", 12)
    s0, s1 = P.get("strokes", [0.28 * d, 0.78 * d])
    span = s1 - s0
    e1 = ramp(lt, s0, s0 + 0.42 * span)
    e2 = ramp(lt, s0 + 0.58 * span, s1)
    cross = 0.5 * e1 if e2 <= 0 else 0.5 + 0.5 * e2
    R.draw_calendar(c, x0, y0, w, crossed=day, cross_anim=cross)
    h = w * 1.05
    cell = w / 7.0
    cx = x0 + (day % 7) * cell
    cy = y0 + h * 0.22 + (day // 7) * cell * 0.9
    a1, b1 = (cx + 4, cy + 4), (cx + cell - 4, cy + cell * 0.9 - 4)
    a2, b2 = (cx + cell - 4, cy + 4), (cx + 4, cy + cell * 0.9 - 4)
    # the pen tip: in from the lower right on an arc, stroke one, lift and arc over, stroke two, away
    tip = Track([
        (0.0, {"p": (a1[0] + 520, a1[1] + 420), "lift": 1.0}),
        (0.55 * s0, {"p": (a1[0] + 160, a1[1] + 40)}),
        (s0, {"p": a1, "lift": 0.0}, "stop"),
        (s0 + 0.42 * span, {"p": b1, "lift": 0.0}, "stop"),
        (s0 + 0.5 * span, {"p": ((b1[0] + a2[0]) / 2 + 30, (b1[1] + a2[1]) / 2), "lift": 1.0}),
        (s0 + 0.58 * span, {"p": a2, "lift": 0.0}, "stop"),
        (s1, {"p": b2, "lift": 0.0}, "stop"),
        (s1 + 0.4 * (d - s1), {"p": (b2[0] + 140, b2[1] + 60), "lift": 1.0}),
        (d, {"p": (b2[0] + 560, b2[1] + 420)}),
    ]).at(lt)
    tx, ty = tip["p"]
    ty -= 10 * tip["lift"]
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
    """Weightless drift: a slow bob and sway that never quite repeats."""
    return 6 * wander(t, 11, 0.8), 1.4 * wander(t, 12, 0.6)


def wall_with_clock(c, kid_gone=False, text=LATE):
    R.draw_wall(c, kid_gone=kid_gone)
    R.draw_bunk(c)
    R.draw_clock(c, *R.CLOCK_AT, text=text)


@scene("suit_reach")
def sc_suit_reach(c, lt, P):
    """In the suit (helmet off), floating by the wall; he rises and reaches for the drawing.
    Overlap: the head tilts up first, the body rises, the arm follows and lands last with a settle."""
    wall_with_clock(c)
    R.draw_helmet_on_table(c, *HELMET_TABLE)
    x, y, s = SUIT_AT
    by, sway = float_bob(lt)
    r0, r1 = P.get("rise_from", 2.2), P.get("rise_to", 4.0)
    look = ramp(lt, r0 - 0.4, r0 + 0.5, "out")
    rise = ramp(lt, r0, r1)
    reach = ramp(lt, r0 + 0.35, r1 + 0.35, "out")
    y = y - 150 * rise + by
    x = x + 30 * rise
    sh = suit_shoulder(x, y, s, 1)
    target = (1352, 240)
    a_rest = (6.0, 10.0)
    a_up = arm_angles_to(sh, target, 1)
    # the arm swings out and up on an arc (elbow bends mid-reach, straightens at the end)
    arm_r = (lerp(a_rest[0], a_up[0], reach) + settle(lt, r1 + 0.35, 4.0),
             lerp(a_rest[1], a_up[1], reach) + 28 * math.sin(math.pi * reach))
    P_.draw_suit_back(c, x, y, s, {"helmet": False, "breath": 3 * breath(lt), "sway": sway, "arm_r": arm_r,
                                   "arm_l": (8.0 + 8 * rise + 2 * wander(lt, 5), 14.0 + 6 * rise),
                                   "head": 7 * look + 1.5 * wander(lt, 9, 0.7)})


@scene("suit_unpin")
def sc_suit_unpin(c, lt, P):
    """Close on the drawing: a hand pinches the pin and pulls it; a second hand catches the sheet."""
    R.draw_wall(c, kid_gone=True)
    name, x, y, h, ang = R.WALL_PICS[2]
    pull = P.get("pull_at", 1.4)
    free = ramp(lt, pull + 0.15, pull + 1.7, "out")
    px, py = x - 8 * free, y + 10 * free + settle(lt, pull + 1.7, 2.0, 1.0, 2.0)
    pa = ang - 5 * free
    sc = 1 + 0.05 * free
    w = h * R.drawing(R.KID).width() / R.drawing(R.KID).height()
    c.drawRect(skia.Rect(px - w / 2 + 4, py - h / 2 + 6, px + w / 2 + 6, py + h / 2 + 8),
               R.blurred((0, 0, 0), 6 + 10 * free, 0.45 * (1 - 0.6 * free)))
    R.draw_folding_paper(c, px, py, h, img=R.drawing(R.KID), angle=pa, scale=sc)
    pin_x, pin_y = x, y - h / 2 + 8
    tr = Track([
        (0.0, {"p": (pin_x + 220, pin_y - 200), "pinch": 0.0}),
        (0.45 * (pull - 0.4), {"p": (pin_x + 120, pin_y - 120)}),
        (pull - 0.4, {"p": (pin_x + 8, pin_y + 2), "pinch": 0.0}),
        (pull - 0.1, {"p": (pin_x + 4, pin_y + 2), "pinch": 1.0}, "stop"),
        (pull + 0.4, {"p": (pin_x + 26, pin_y - 16), "pinch": 1.0}),
        (pull + 1.0, {"p": (pin_x + 110, pin_y - 120)}),
        (pull + 1.8, {"p": (pin_x + 260, pin_y - 230), "pinch": 1.0}),
    ]).at(lt)
    tx, ty = tr["p"]
    if lt < pull:
        c.drawCircle(pin_x, pin_y, 5, fill(R.GREY4))
        c.drawCircle(pin_x - 1.5, pin_y - 1.5, 1.8, fill(PALE, 0.7))
    else:
        c.drawCircle(tx - 4, ty - 2, 5, fill(R.GREY4))
    P_.draw_hand(c, tx, ty, -145, 0.32, pinch=tr["pinch"], sleeve=SUIT)
    k = ramp(lt, pull + 0.05, pull + 0.95, "out")
    P_.draw_hand(c, lerp(x - 160, px - w / 2 + 30, k), lerp(y + 330, py + h / 2 - 6, k) + settle(lt, pull + 0.95, 3),
                 24, 0.36, sleeve=SUIT)


@scene("suit_fold")
def sc_suit_fold(c, lt, P):
    """Close on his chest (head out of frame): he holds the drawing up and folds it twice, then
    takes it toward the pocket. A normal sheet of paper in proportion to his gloved-up hands."""
    d = P.get("dur", 6.0)
    bt = breath(lt, 4.0)
    R.draw_suit_chest_front(c, breath=3 * bt)
    f1 = ramp(lt, *P.get("fold1", [0.9, 2.3]))
    f2 = ramp(lt, *P.get("fold2", [3.0, 4.4]))
    away = ramp(lt, d - 1.3, d, "in")
    h = 300                                    # ~30 cm wide sheet against a ~50 cm chest
    img = R.drawing(R.KID)
    w = h * img.width() / img.height()
    hw, hh = w / 2, h / 2
    px, py = R.chest_point(1390, 420)          # the pocket
    cx = lerp(920, px, away) + 4 * wander(lt, 1, 0.8)
    cy = lerp(640, py, away) + 4 * wander(lt, 2, 0.8)
    k1 = math.cos(math.pi * f1)
    k2 = math.cos(math.pi * f2)
    hs = 1.7
    lx, ly = cx - hw + 14, lerp(cy + 10, cy - hh / 2 + 10, ramp(lt, 2.4, 2.95))
    if f2 <= 0:
        rx, ry = cx + hw * k1 - 14 * (1 if k1 > 0 else -1), cy + 6
    else:
        rx, ry = cx - hw / 2 + 20, cy + hh * k2 - 10
    behind_r = (f2 <= 0 and k1 < 0) or (f2 > 0 and k2 < 0)
    if behind_r:
        P_.draw_hand(c, rx, ry, -30, hs, sleeve=SUIT)
    R.draw_folding_paper(c, cx, cy, h, f1, f2, img)
    if not behind_r:
        P_.draw_hand(c, rx, ry, -30, hs, sleeve=SUIT)
    P_.draw_hand(c, lx, ly, 34, hs, sleeve=SUIT, pinch=0.6)
    R.dim_light(c, key=(cx - hw / 3, cy - 40), radius=640, dark=0.45, hi=0.16)


@scene("suit_pocket")
def sc_suit_pocket(c, lt, P):
    """Close on the chest pocket: the folded drawing slides in, a finger presses it down,
    the hand smooths the flap shut. Lit like the dim room: the suit in soft shadow, a gentle
    highlight on the pocket and the orange patch."""
    size, cx, cy = 640, 960, 650
    k = size / 400.0
    s0, s1 = P.get("slide", [0.4, 2.2])
    sink = ramp(lt, s0, s1, "out")
    corner = lerp(1.6, 0.0, sink)
    by = 4 * breath(lt, 4.0)
    P_.draw_pocket_closeup(c, cx, cy + by, size, "glove", drawing_img=R.drawing(R.KID), corner=corner, hand=False)
    top_local = (-40 + 30, -136 - 120 * corner - 60)
    tx, ty = cx + top_local[0] * k, cy + by + top_local[1] * k
    aw = P.get("away", 3.0)
    away = ramp(lt, aw, aw + 1.1, "in")
    smooth = ramp(lt, s1 + 0.1, s1 + 0.7) * (1 - away)
    if smooth > 0:
        ty = lerp(ty, cy + by - 150 * k, smooth)
        tx = tx + 30 * math.sin(smooth * math.pi)
    P_.draw_hand(c, tx + 60 * away, ty - 700 * away, 172 - 8 * away, 1.05, sleeve=SUIT, press=smooth)
    R.dim_light(c, key=(cx - 150, cy - 140), radius=420, dark=0.55, hi=0.26)


@scene("suit_helmet")
def sc_suit_helmet(c, lt, P):
    """Wide by the wall again (the drawing's spot is empty): he takes the helmet and puts it on."""
    wall_with_clock(c, kid_gone=True)
    x, y, s = SUIT_AT
    by, sway = float_bob(lt + 3)
    x = x + 40 * ramp(lt, 0.0, 1.4)
    y = y + by
    tx, ty, ts = HELMET_TABLE
    hx0, hy0 = tx, ty - 70 * ts
    head = (x, y - 388 * s)
    g0, up, on = P.get("grab", 1.3), P.get("raise", 2.9), P.get("on", 4.5)
    tr = Track([
        (0.0, {"h": (hx0, hy0)}),
        (g0, {"h": (hx0, hy0)}, "stop"),
        (g0 + 0.6 * (up - g0), {"h": (hx0 - 120, head[1] - 120)}),
        (up, {"h": (head[0] + 10, head[1] - 175)}),
        (up + 0.4, {"h": (head[0] + 2, head[1] - 168)}, "stop"),
        (on, {"h": (head[0], head[1])}, "stop"),
    ]).at(lt)
    hx, hy = tr["h"]
    shr = suit_shoulder(x, y, s, 1)
    shl = suit_shoulder(x, y, s, -1)
    reach = ramp(lt, 0.3, g0, "out")
    rest = (6.0, 10.0)
    a_tab = arm_angles_to(shr, (hx0, hy0 + 20), 1)
    a_r_hold = arm_angles_to(shr, (hx + 52 * s, hy + 10), 1)
    a_l_hold = arm_angles_to(shl, (hx - 52 * s, hy + 10), -1)
    both = ramp(lt, g0 + 0.3, up)
    arm_r = lerp(rest, a_tab, reach) if lt < g0 else a_r_hold
    arm_l = lerp(rest, a_l_hold, both)
    if lt > on:
        # arms come down after the helmet seats: right first, left a few frames later, then settle
        arm_r = lerp(a_r_hold, rest, ramp(lt, on + 0.15, on + 1.3))
        arm_l = lerp(a_l_hold, rest, ramp(lt, on + 0.3, on + 1.5))
        arm_r = (arm_r[0] + settle(lt, on + 1.3, 3.0), arm_r[1])
        arm_l = (arm_l[0] + settle(lt, on + 1.5, 3.0), arm_l[1])
    on_head = lt >= on
    if lt < g0:
        R.draw_helmet_on_table(c, tx, ty, ts)
    else:
        _table_only(c, tx, ty, ts)
    P_.draw_suit_back(c, x, y, s, {"helmet": on_head, "breath": 3 * breath(lt), "sway": sway,
                                   "arm_r": arm_r, "arm_l": arm_l, "head": 2 * wander(lt, 4, 0.7)})
    if not on_head and lt >= g0:
        c.drawPath(R.ellipse(hx, hy, 50 * s, 54 * s), fill(SUIT))
        c.drawPath(R.ellipse(hx, hy - 42 * s, 30 * s, 8 * s), fill(SUIT_SHADE, 0.6))


def _table_only(c, x, y, s):
    c.drawPath(rrect(x - 110 * s, y, x + 110 * s, y + 16 * s, 4 * s), fill(GREY2))
    c.drawPath(rrect(x - 8 * s, y + 16 * s, x + 8 * s, y + 200 * s, 3 * s), fill(GREY1))
    c.drawPath(rrect(x - 50 * s, y - 22 * s, x + 54 * s, y + 2 * s, 8 * s), fill(SUIT_SHADE))


# ======================================================================================
# 5 : the airlock
# ======================================================================================

def airlock_room(c, lt, opn):
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(CHAR1))
    for xx in (300, 1620):
        c.drawRect(skia.Rect(xx - 2, -2000, xx + 2, 4000), fill(R.CHAR0))
    pulse = 0.55 + 0.45 * math.cos(2 * math.pi * lt * 0.9)
    R.draw_airlock(c, 960, 480, 680, open_amt=opn, light=pulse,
                   beyond=lambda cc: S.stars(cc, 1920, 1080, alpha=0.9))
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), fill(RED, 0.05 * pulse))
    return pulse


@scene("airlock")
def sc_airlock(c, lt, P):
    """Wide, from behind, in front of the outer door. Params:
    pat_at   he lifts his hand to the pocket (the close-up shows the pat)
    lower_at the hand comes down again
    open     [start, end] of the door sliding up;  drift [start, end] he floats toward the door"""
    o0, o1 = P.get("open", [99, 100])
    opn = ramp(lt, o0, o1, "sine") + settle(lt, o1, -0.012, 0.8, 3.0)
    airlock_room(c, lt + P.get("t0", 0.0), opn)
    by, sway = float_bob(lt + P.get("t0", 0.0))
    d0, d1 = P.get("drift", [99, 100])
    drift = ramp(lt, d0, d1, "in")
    x, y, s = 960, 1400 + by - 90 * drift, 2.0 - 0.16 * drift
    p0 = P.get("pat_at", 99)
    l0 = P.get("lower_at", 99)
    up = ramp(lt, p0, p0 + 0.7, "out") * (1 - ramp(lt, l0, l0 + 0.9))
    up = max(up, P.get("hand_up", 0.0) * (1 - ramp(lt, l0, l0 + 0.9)))
    arm_r = (lerp(6.0, 34.0, up), lerp(10.0, 110.0, up))
    look = 4 * ramp(lt, o0 - 0.5, o0 + 0.6, "out")
    P_.draw_suit_back(c, x, y, s, {"helmet": True, "breath": 3 * breath(lt, 3.6), "sway": sway, "arm_r": arm_r,
                                   "head": look + 1.5 * wander(lt, 3, 0.6)})


@scene("pat_closeup")
def sc_pat_closeup(c, lt, P):
    """Close on the chest pocket in the red light: his glove comes in, pats the pocket once, rests."""
    size, cx, cy = 700, 960, 600
    pat = P.get("pat", 0.8)
    tr = Track([
        (0.0, {"dx": 420.0, "dy": -160.0}),
        (pat - 0.25, {"dx": 10.0, "dy": -70.0}),
        (pat, {"dx": 0.0, "dy": 0.0}, "stop"),
        (pat + 0.9, {"dx": 0.0, "dy": 0.0}),
        (P.get("dur", 2.6), {"dx": 30.0, "dy": -20.0}),
    ]).at(lt)
    press = ramp(lt, pat - 0.05, pat + 0.05) * (1 - ramp(lt, pat + 0.15, pat + 0.6)) + 0.35 * ramp(lt, pat + 0.3, pat + 0.7)
    by = 3 * breath(lt, 3.6) + settle(lt, pat, 4, 0.4, 6)
    P_.draw_pocket_closeup(c, cx, cy + by, size, "glove", press=press, hand_dx=tr["dx"], hand_dy=tr["dy"])
    pulse = 0.55 + 0.45 * math.cos(2 * math.pi * (lt + P.get("t0", 0.0)) * 0.9)
    R.dim_light(c, key=(cx - 40, cy - 60), radius=560, dark=0.5, hi=0.14, tint=RED, tint_a=0.10 * pulse)
