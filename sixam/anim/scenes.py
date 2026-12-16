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


def pool_light(c, key, radius=900, core=0.30, mid=0.62, edge=0.93, fill_rgb=None, fill_at=None, fill_a=0.0):
    """Light a close-up of the (off-white) suit so it sits in the dark: shadow deepening from one soft
    pool of light at `key` to near black at the edges, plus an optional coloured fill (screen) from
    `fill_at` (red alarm light, blue earthlight)."""
    c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), skia.Paint(Shader=skia.GradientShader.MakeRadial(
        skia.Point(*key), radius, [skia.Color4f(0, 0, 0.01, core).toColor(), skia.Color4f(0, 0, 0.01, mid).toColor(),
                                   skia.Color4f(0, 0, 0.01, edge).toColor()], [0.0, 0.5, 1.0])))
    if fill_rgb is not None and fill_a > 0:
        c.drawRect(skia.Rect(-2000, -2000, 4000, 4000), skia.Paint(BlendMode=skia.BlendMode.kScreen,
                   Shader=skia.GradientShader.MakeRadial(skia.Point(*fill_at), 760, [
                       skia.Color4f(*fill_rgb, fill_a).toColor(), skia.Color4f(*fill_rgb, 0.0).toColor()])))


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


DESK_POSE_DEAD = {"lean": 0.35, "head_drop": 0.55, "tilt": -3, "head": -6}


def dust_motes(c, t, n=150, seed=3, a=1.0):
    """Dust hanging in the dead air, drifting very slowly (no gravity: it never settles)."""
    import random
    rng = random.Random(seed)
    for i in range(n):
        x0, y0 = rng.uniform(-60, 1980), rng.uniform(-60, 1140)
        r = rng.uniform(1.0, 3.2)
        vx, vy = rng.uniform(-4, 4), rng.uniform(-3, 3)
        ph = rng.uniform(0, 6.28)
        x = x0 + vx * t + 6 * math.sin(t * 0.21 + ph)
        y = y0 + vy * t + 5 * math.sin(t * 0.17 + ph * 1.3)
        tw = 0.6 + 0.4 * math.sin(t * 0.5 + ph)
        c.drawCircle(x, y, r, fill(PALE, a * rng.uniform(0.05, 0.22) * tw))


def desk_dead(c, lt, P):
    """Scene 13: the same desk, the same chair, the same framing as scene 2. Dead screens, dust,
    the skeleton. Only the dust and the camera move."""
    R.draw_desk(c, t=2.0, dead=True)
    R.draw_calendar(c, 1560, 120, 150, crossed=P.get("day", 27), desat_amt=1.0)
    P_.draw_crew_back_seated(c, *DESK_AT, DESK_POSE_DEAD, look=P_.Look(desat=1.0), skeleton=True)
    # a fine grey film of dust over the desk edge and the shoulders
    c.drawPath(rrect(520, 696, 1400, 704, 4), fill(PALE, 0.10))
    dust_motes(c, lt + P.get("t0", 0.0))


@scene("pocket_bone")
def sc_pocket_bone(c, lt, P):
    """Scene 13 close-up: the bony hand resting on the shirt pocket, the folded drawing's corner
    showing above it. Nothing moves but the dust and the camera."""
    size, cx, cy = 600, 960, 700
    P_.draw_pocket_closeup(c, cx, cy, size, "bone", look=P_.Look(desat=1.0), drawing_img=R.drawing(R.KID),
                           corner=P.get("corner", 0.6))
    pool_light(c, (cx - 40, cy - 260), radius=900, core=0.22, mid=0.55, edge=0.9)
    dust_motes(c, lt + 40, n=60, seed=8, a=0.8)


@scene("black")
def sc_black(c, lt, P):
    black(c)


@scene("drift")
def sc_drift(c, lt, P):
    """Scene 14: the station, small, drifting and slowly turning; where Earth was, a ring of rubble.
    It drifts out of frame and leaves empty space. drift = [start, out] seconds."""
    space_bg(c, star_a=0.9)
    S.draw_sun(c, 1700, 150, 40, a=0.8)
    S.draw_moon(c, 300, 200, 26)
    S.draw_rubble_ring(c, 1180, 650, 620, t=lt + 30)
    d0, d1 = P.get("drift", [0.0, 15.0])
    u = clamp((lt - d0) / (d1 - d0))
    # it was already drifting before we cut in: constant slow velocity with a very gentle ease-in
    x = 560 + 1700 * (u ** 1.35)
    y = 430 + 260 * u
    S.draw_station(c, x, y, 0.9, rot=-8 + 14 * u)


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
    if P.get("dead"):
        desk_dead(c, lt, P)
        return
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
    pool_light(c, (cx - 120, cy - 120), radius=820, edge=0.88)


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
    pool_light(c, (cx - 40, cy - 40), radius=860, edge=0.9, fill_rgb=RED, fill_at=(cx, 0), fill_a=0.16 * pulse)


# ======================================================================================
# ACT 2 : outside
# ======================================================================================
# The exterior wide (scenes 6 and 8) is one fixed composition: Earth huge at the lower right,
# the Sun upper right, the Moon upper left, the long beam across the frame.

EARTH_WIDE = (1180, 1280, 760)
SUN_AT = (1700, 170, 60)
MOON_AT = (260, 190, 34)
BEAM_Y = 640
BEAM_X = (-140, 2060)
PANEL_X = BEAM_X[0] + (BEAM_X[1] - BEAM_X[0]) * 0.42
ASTRO_S = 0.5                     # the astronaut's scale in the wide
TETHER_FROM = (-160, BEAM_Y - 70)   # the airlock is off frame to the left
SUIT_RIG = None
IMPACT = (-0.80, -0.50)             # where the asteroid strikes, in Earth's unit disc (upper left)
IMPACT_WIDE = IMPACT_MED = IMPACT


def suit_rig():
    global SUIT_RIG
    if SUIT_RIG is None:
        SUIT_RIG = P_.make_suit_side()
    return SUIT_RIG


def earth_rot(T):
    """Earth turns slowly and continuously through the whole act (T = act time)."""
    return 40 + 0.35 * T


def space_bg(c, star_a=1.0, cam=(0, 0)):
    c.drawRect(skia.Rect(-4000, -4000, 8000, 8000), fill(SPACE))
    S.stars(c, W, H, cam_dx=cam[0], cam_dy=cam[1], alpha=star_a)


def wide_sky(c, T, earth=True):
    space_bg(c)
    S.draw_sun(c, *SUN_AT)
    S.draw_moon(c, *MOON_AT)
    if earth is True:
        S.draw_earth(c, *EARTH_WIDE, rot=earth_rot(T))
    elif earth is not None and earth is not False:
        S.draw_earth_breaking(c, *EARTH_WIDE, earth_rot(T), earth, impact=IMPACT_WIDE)


def draw_tether(c, a, b, slack, t):
    """A thin safety line from a to b, hanging in a soft curve that sways slowly."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    sag = slack * L * (0.16 + 0.03 * wander(t, 41, 0.5))
    path = skia.Path()
    path.moveTo(*a)
    path.cubicTo(a[0] + (mx - a[0]) * 0.6, a[1] + sag * 0.9 + 6 * wander(t, 42, 0.4),
                 b[0] - (b[0] - mx) * 0.6, b[1] + sag * 0.7, b[0], b[1])
    pnt = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.2,
                     Color=skia.Color4f(0.78, 0.80, 0.83, 0.85))
    c.drawPath(path, pnt)


def climb_hand(t, X, phase, T2, ahead, lift=26.0, move=0.38):
    """Hand-over-hand along the rail. X(t) = the body's stage x. Each hand holds a fixed point on
    the rail, then lets go and swings forward on an arc to the next grip. Returns (stage x, dy)."""
    u = t / T2 + phase
    k = math.floor(u)
    fr = u - k
    grip = lambda kk: X((kk - phase) * T2) + ahead
    if fr < 1 - move:
        return grip(k), 0.0
    e = ease((fr - (1 - move)) / move, "sine")
    return lerp(grip(k), grip(k + 1), e), -lift * math.sin(math.pi * e)


def astro_wide(c, t, X, Y, body, hands, look=0.0, rigid=0.0, chest=0.0, T=0.0):
    """The suited astronaut in profile on the beam (facing right), small in the wide.
    body = (lean deg, pelvis height); hands = ((x, y) far, (x, y) near) stage targets or None;
    chest 0..1 brings the near hand to the chest pocket; rigid 0..1 = frozen with shock."""
    rig = suit_rig()
    s = ASTRO_S
    lean, hy = body
    # floating: a slow bob and a lazy rotation; legs trail and drift
    lean += 2.0 * wander(t, 51, 0.35) * (1 - 0.8 * rigid) - 10 * rigid
    leg = 10 * wander(t, 52, 0.3) * (1 - 0.85 * rigid)
    pose = {"root": (0.0, hy + 3 * wander(t, 53, 0.4) * (1 - rigid), lean),
            "leg_f_u": 18 + leg - 14 * rigid, "leg_f_l": -26 + 0.6 * leg + 20 * rigid,
            "leg_n_u": 6 - leg - 6 * rigid, "leg_n_l": -18 - 0.5 * leg + 16 * rigid,
            "foot_f_world": lean + 10, "foot_n_world": lean + 6,
            "head": look + 1.5 * wander(t, 54, 0.5) * (1 - rigid),
            "drawing_in_pocket": False}
    world0 = rig.solve(pose)
    for (h, limb) in zip(hands, ("arm_f", "arm_n")):
        if h is None:
            continue
        pose["ik_" + limb] = ((h[0] - X) / s, (h[1] - Y) / s)
    if chest > 0:
        # the pocket, in character space (torso-local point -> world)
        px, py = world0["torso"].apply(22, -84)
        hx, hy2 = pose.get("ik_arm_n", (px + 40, py + 60))
        e = ease(chest, "sine")
        pose["ik_arm_n"] = (lerp(hx, px + 4, e), lerp(hy2, py + 6, e) - 14 * math.sin(math.pi * e))
    pose["hand_n_world"] = lean - 30
    pose["hand_f_world"] = lean - 20
    rig.draw(c, pose, P_.Look(), facing=1, x=X, y=Y, scale=s)
    return rig.solve(pose)


def wide_astro_state(lt, P):
    """Where the astronaut is in the wide: gliding along the beam (scene 6) or holding at the panel."""
    x0, x1 = P.get("from_x", PANEL_X - 64), P.get("to_x", PANEL_X - 64)
    g0, g1 = P.get("glide", [0.0, 0.01])
    X = lambda t: lerp(x0, x1, ease(clamp((t - g0) / max(1e-3, g1 - g0)), "inout"))
    return X


@scene("ext_wide")
def sc_ext_wide(c, lt, P):
    """Scene 6 / 8 wide. Params:
    from_x, to_x, glide [t0, t1]   he moves hand over hand along the beam
    panel 0..1 (or panel_fix [t0, t1] red -> green)
    asteroid [t_enter, t_contact]   it slides in from the left (scene 8)
    rigid_at  he freezes;  chest 0..1  near hand on the pocket;  T0 = act time at the shot start"""
    T = lt + P.get("T0", 0.0)
    bt = P.get("break_t0")
    wide_sky(c, T, earth=True if bt is None else lt + bt)
    a = P.get("asteroid")
    if a:
        ta, tc = a
        u = (lt - ta) / (tc - ta)
        # constant speed: it's a rock in space (it enters from off frame, so no visible start)
        ex, ey, er = EARTH_WIDE
        cx = lerp(-1400, 330, u)
        cy = lerp(170, 720, u)
        if u > -0.2:
            S.draw_asteroid(c, cx, cy, 600, rot=10 + 14 * u)
    pf = P.get("panel_fix")
    light = P.get("panel", 0.0)
    if pf:
        light = ramp(lt, pf[0], pf[1], "sine")
    S.draw_station_arm(c, BEAM_X[0], BEAM_X[1], BEAM_Y, 1.0, panel_light=light)
    if light < 0.5:
        # the fault light blinks
        blink = 0.5 + 0.5 * math.cos(2 * math.pi * lt * 1.1)
        c.drawCircle(PANEL_X, BEAM_Y + 26, 16, R.radial_gradient((PANEL_X, BEAM_Y + 26), 16,
                     [(0, RED, 0.45 * blink * (1 - light * 2)), (1, RED, 0)]))
    X = wide_astro_state(lt, P)
    x = X(lt)
    ra = P.get("rigid_at", 99)
    rigid = ramp(lt, ra, ra + 0.35, "out") + settle(lt, ra + 0.35, 0.06, 0.3, 5)
    tremor = 1.2 * math.sin(lt * 37) * ramp(lt, ra + 0.3, ra + 0.8)
    rail = BEAM_Y - 23
    wk = P.get("work")
    if wk:
        # near hand at the panel: small careful working motions, a press, then back to the rail
        w0, w1 = wk
        on = ramp(lt, w0 - 1.2, w0, "sine") * (1 - ramp(lt, w1, w1 + 1.4, "sine"))
        pf0 = (pf or [99, 99])[0]
        push = ramp(lt, pf0 - 0.45, pf0 - 0.15, "out") * (1 - ramp(lt, pf0 - 0.1, pf0 + 0.35, "sine"))
        wx = PANEL_X - 4 + 7 * wander(lt, 61, 1.3) + 10 * push
        wy = BEAM_Y - 12 + 6 * wander(lt, 62, 1.1) + 22 * push
        rest = (x + 92, rail)
        near = (lerp(rest[0], wx, on), lerp(rest[1], wy, on) - 18 * math.sin(math.pi * clamp(on)) * (1 - on))
        hands = ((x + 66, rail), near)
    elif P.get("climb", False):
        T2 = P.get("stroke", 2.2)
        hf = climb_hand(lt, X, 0.0, T2, 64)
        hn = climb_hand(lt, X, 0.5, T2, 64)
        hands = ((hf[0], rail + hf[1]), (hn[0], rail + hn[1]))
    else:
            hands = ((x + 66, rail), (x + 92, rail))
    ch = P.get("chest", 0.0)
    if "chest_at" in P:
        ch = ramp(lt, P["chest_at"], P["chest_at"] + 1.6, "inout")
    look = P.get("look", 0.0) + lerp(0, -6, rigid)
    y = BEAM_Y + tremor * 0.5
    draw_tether(c, TETHER_FROM, (x - 4, y - 92), 0.9 - 0.4 * rigid, T)
    astro_wide(c, lt, x, y, (P.get("lean", 58.0), P.get("hip", -70.0)), hands, look=look, rigid=rigid, chest=ch, T=T)



@scene("look_earth")
def sc_look_earth(c, lt, P):
    """Scene 7: from behind, a tiny figure on the end of the beam, Earth filling the frame below.
    chest_at: his right hand comes up to the chest pocket (hidden behind his body)."""
    T = lt + P.get("T0", 0.0)
    space_bg(c)
    S.draw_sun(c, 1690, 150, 44)
    S.draw_moon(c, 250, 200, 26)
    S.draw_earth(c, 1010, 1640, 1080, rot=earth_rot(T) - 20, tilt=-6)
    s = 0.27
    by = 5 * wander(lt, 71, 0.25)
    x, y = 640 + 3 * wander(lt, 72, 0.2), 1000 + by
    # the end of the beam in the foreground, lower left, a wing above it (in the Sun's shadow)
    S.draw_solar_wing(c, 120, 937, 60, 130, True)
    S.draw_solar_wing(c, 330, 937, 60, 130, True)
    S.draw_truss(c, -300, 600, 952, h=30, rgb=GREY2)
    draw_tether(c, (-40, 946), (x - 4, y - 150 * s), 0.5, T)
    ch0 = P.get("chest_at", 99)
    up = ramp(lt, ch0, ch0 + 1.8, "sine")
    arm_r = (lerp(8.0, 22.0, up) + settle(lt, ch0 + 1.8, 2.5, 0.7, 3), lerp(10.0, -128.0, up))
    look = -3 + 2 * wander(lt, 73, 0.3) + 3 * ramp(lt, ch0 + 0.4, ch0 + 2.4)
    P_.draw_suit_back(c, x, y, s, {"helmet": True, "breath": 2.5 * breath(lt, 3.8), "sway": 2 * wander(lt, 74, 0.2),
                                   "arm_l": (24.0 + 2 * wander(lt, 75, 0.3), 14.0), "arm_r": arm_r, "head": look},
                      look=P_.Look(dim=0.38))


@scene("pocket_earth")
def sc_pocket_earth(c, lt, P):
    """Scene 7 close-up: his glove resting on the chest pocket, the suit lit softly by the Earth below."""
    size, cx, cy = 700, 960, 560
    by = 3 * breath(lt, 3.8)
    press = 0.25 + 0.15 * ramp(lt, 1.0, 3.5, "sine") + 0.05 * breath(lt, 3.8)
    P_.draw_pocket_closeup(c, cx, cy + by, size, "glove", press=press, hand_dx=4 * wander(lt, 81, 0.3),
                           hand_dy=-10 + 3 * wander(lt, 82, 0.3))
    from .palette import ATMOS
    # out here there is no room light: deep shadow all round, one soft pool of earthlight on the glove
    pool_light(c, (cx + 40, cy + 140), fill_rgb=ATMOS, fill_at=(cx + 160, cy + 520), fill_a=0.16)


def _asteroid_into(c, ecx, ecy, er, ar, tc, lt, normal, speed, rot0=10.0):
    """The asteroid at constant speed toward the Earth; after contact it sinks in (clipped to
    outside the planet) and is gone in under a second."""
    nx, ny = normal
    L = math.hypot(nx, ny)
    nx, ny = nx / L, ny / L
    cx0, cy0 = ecx + nx * (er + ar * 0.92), ecy + ny * (er + ar * 0.92)
    dt = lt - tc
    if dt < 0:
        cx, cy = cx0 + nx * speed * -dt, cy0 + ny * speed * -dt
    else:
        # ploughing in: it slows as it buries itself
        d = speed * 0.45 * (1 - math.exp(-dt * 2.2))
        cx, cy = cx0 - nx * d, cy0 - ny * d
    a = 1 - ramp(dt, 0.25, 1.0, "sine")
    if a <= 0:
        return
    c.save()
    if dt > 0:
        disc = skia.Path()
        disc.addCircle(ecx, ecy, er * 0.985)
        c.clipPath(disc, skia.ClipOp.kDifference, True)
    S.draw_asteroid(c, cx, cy, ar, rot=rot0 + 4 * (lt - tc), a=a)
    c.restore()


def _flash(c, x, y, r, dt):
    """The silent impact: a hot white-orange bloom that swells and cools to red."""
    if dt < 0:
        return
    from .palette import FIRE, FIRE_HOT
    k = ramp(dt, 0.0, 0.35, "out") * (1 - ramp(dt, 1.0, 5.0, "sine"))
    rr = r * (0.5 + 0.9 * ease(clamp(dt / 2.5), "out"))
    c.drawCircle(x, y, rr, R.radial_gradient((x, y), rr, [(0, FIRE_HOT, 0.95 * k), (0.3, FIRE, 0.6 * k),
                                                           (0.7, RED, 0.22 * k), (1, RED, 0)]))


@scene("impact")
def sc_impact(c, lt, P):
    """Scene 9: the silent impact, closer on the Earth. contact = local time of first touch."""
    T = lt + P.get("T0", 0.0)
    tc = P.get("contact", 1.0)
    space_bg(c)
    S.draw_moon(c, 300, 180, 30)
    ecx, ecy, er = 1120, 560, 380
    rot = earth_rot(T)
    dt = lt - tc
    ix, iy = IMPACT_MED
    if dt < 0:
        S.draw_earth(c, ecx, ecy, er, rot=rot)
    else:
        S.draw_earth_breaking(c, ecx, ecy, er, rot, dt, impact=IMPACT_MED)
    _asteroid_into(c, ecx, ecy, er, er * 0.79, tc, lt, IMPACT_MED, P.get("speed", 900))
    _flash(c, ecx + ix * er, ecy + iy * er, er * 0.9, dt)


def visor_reflection(t_break, T):
    def refl(c, rect):
        l, t, r, b = rect
        c.drawRect(skia.Rect(l, t, r, b), fill(SPACE))
        S.stars(c, 200, 200, alpha=0.5, n=40, cam_dx=-100, cam_dy=-100)
        c.save()
        c.scale(-1, 1)                                   # a mirror
        ex, ey, er = 18, 4, 50
        if t_break < 0:
            S.draw_earth(c, ex, ey, er, rot=earth_rot(T))
        else:
            S.draw_earth_breaking(c, ex, ey, er, earth_rot(T), t_break, impact=IMPACT_MED)
            _flash(c, ex + IMPACT_MED[0] * er, ey + IMPACT_MED[1] * er, er * 0.9, t_break)
        c.restore()
        # the curve of the visor bends the reflection: darken the rim
        c.drawPath(P_.difference(P_.ellipse(0, -6, 110, 120), P_.ellipse(0, -6, 80, 90)), fill(BLACK, 0.45))
    return refl


@scene("visor")
def sc_visor(c, lt, P):
    """Scene 10: the helmet front on; Earth breaking apart in the black visor; his glove pressing
    harder on the pocket. break_t0 = seconds since impact at the start of the shot."""
    T = lt + P.get("T0", 0.0)
    tb = lt + P.get("break_t0", 0.0)
    space_bg(c, star_a=0.7)
    br = breath(lt, P.get("breath_period", 1.5))
    p0, p1 = P.get("press", [1.0, 7.0])
    press = lerp(0.3, 1.0, ramp(lt, p0, p1, "sine")) + 0.06 * math.sin(lt * 23) * ramp(lt, p0, p1)
    dx = 6 * wander(lt, 91, 0.25)
    dy = 4 * br + 5 * wander(lt, 92, 0.25)
    P_.draw_helmet_front(c, 960 + dx, 380 + dy, 420, reflection=visor_reflection(tb, T), press=press,
                         breath=3 * br)
    from .palette import FIRE
    R.dim_light(c, key=(960, 520), radius=760, dark=0.40, hi=0.10, tint=FIRE,
                tint_a=0.06 * (1 - ramp(tb, 4, 14)))
