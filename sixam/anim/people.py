"""The astronaut. Always faceless: from behind, in silhouette, or through a black visor.
Flat shapes, no outlines.

- draw_crew_back_seated : at the desk, from behind (scenes 2, 3)   (+ skeleton=True: scene 13)
- draw_crew_in_bunk     : asleep in the bunk, from behind (scene 1)
- make_suit_side()      : 2D rig in the suit, side view (scenes 5, 6, 8)
- draw_suit_back        : in the suit, from behind (scenes 4, 7)
- draw_helmet_front     : helmet close-up, Earth reflected in the visor (scene 10)
- draw_pocket_closeup   : glove / bony hand resting on the chest pocket (scenes 7, 13)
- draw_hand             : a bare hand + sleeve reaching into frame (scene 1 alarm)
"""
import math

import skia

from .core import (Rig, capsule, circle, clamp, difference, ellipse, fill, hexc, lerp, linear_gradient, mix, poly,
                   radial_gradient, rrect, transformed, union)
from .palette import (BONE, BONE_SHADE, CLOTH, CLOTH_FADED, CLOTH_FAR, GREY1, GREY2, GREY3, HAIR, PATCH, SKIN, SUIT,
                      SUIT_DARK, SUIT_SHADE, VISOR, VISOR_SHEEN, desat)


class Look:
    """Colour context for a character: haze toward a colour (distance), desaturation (ending)."""

    def __init__(self, haze_rgb=None, haze=0.0, desat=0.0, dim=0.0):
        self.haze_rgb, self.haze, self.desat, self.dim = haze_rgb, haze, desat, dim
        self.depth = "mid"

    def for_depth(self, depth):
        lk = Look(self.haze_rgb, self.haze, self.desat, self.dim)
        lk.depth = depth
        return lk

    def col(self, rgb):
        if self.depth == "far":
            rgb = mix(rgb, (0, 0, 0), 0.16)
        if self.dim:
            rgb = mix(rgb, (0, 0, 0), self.dim)
        if self.desat:
            rgb = desat(rgb, self.desat)
        if self.haze and self.haze_rgb is not None:
            rgb = mix(rgb, self.haze_rgb, self.haze)
        return rgb

    def paint(self, rgb, a=1.0):
        return fill(self.col(rgb), a)


# --------------------------------------------------------------------------
# hair
# --------------------------------------------------------------------------

def curly_hair(cx, cy, rx, ry, seed=1, back=True, n=15):
    """Dark curly hair: an ellipse cap plus a ring of small curls on its edge."""
    p = ellipse(cx, cy, rx, ry)
    for i in range(n):
        a = math.pi * (1.05 + 0.9 * i / (n - 1)) if not back else 2 * math.pi * i / n
        jitter = 0.78 + 0.3 * abs(math.sin(i * 12.989 + seed * 7.13))
        r = 0.36 * min(rx, ry) * jitter
        px = cx + math.cos(a) * rx * 0.92
        py = cy + math.sin(a) * ry * 0.92
        p = union(p, circle(px, py, r))
    return p


# --------------------------------------------------------------------------
# at the desk, from behind
# --------------------------------------------------------------------------

def draw_crew_back_seated(c, x, y, s, p=None, look=None, skeleton=False):
    """At the desk, from behind. (x, y) = middle of the chair seat. p:
    breath (-1..1), lean (forward slump; negative = leaning back), tilt (deg, whole upper body),
    head (deg), head_drop (0..1, negative lifts), turn (-1..1: head turns left/right, seen from behind),
    arm_l / arm_r (0..1 elbow lift while typing),
    hand_l / hand_r ((x, y) in seat-local units): bring that forearm + hand up to this point,
    hold_r (fn(c, x, y)): draws an object held in the right hand (behind the fingers),
    body_dy (local units, negative = rising out of the chair)."""
    if skeleton:
        return draw_skeleton_back_seated(c, x, y, s, p, look)
    p = p or {}
    lk = look or Look()
    br = p.get("breath", 0.0)
    lean = p.get("lean", 0.0)
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    # chair base + post
    c.drawPath(union(rrect(-8, 0, 8, 70, 3), rrect(-60, 66, 60, 76, 4)), lk.paint(GREY1))
    c.save()
    c.translate(0, p.get("body_dy", 0.0))
    c.rotate(p.get("tilt", 0.0))
    sh = -102 + 18 * lean + 1.5 * br            # shoulder height: slumps lower when leaning forward
    w_sh = 50 + 1.0 * br
    cloth = CLOTH
    elbows = {}
    for side, key in ((-1, "arm_l"), (1, "arm_r")):
        e = p.get(key, 0.0)
        hk = "hand_l" if side < 0 else "hand_r"
        if p.get(hk) is not None:
            # arm raised: the elbow swings out and up toward the hand
            hx, hy = p[hk]
            ex = side * (62 + 4 * abs(hx - side * 60) / 60.0)
            ey = (sh + 50 + hy) / 2 + 22
        else:
            ex, ey = side * (58 + 6 * e), sh + 62 - 8 * e
        elbows[side] = (ex, ey)
        L = math.hypot(ex - side * (w_sh - 4), ey - sh - 8)
        ang = math.degrees(math.atan2(-(ex - side * (w_sh - 4)), ey - sh - 8))
        c.drawPath(transformed(capsule(L, 26, 20), side * (w_sh - 4), sh + 8, ang), lk.paint(cloth))
    torso = poly([(-34, 0), (34, 0), (40, -30), (w_sh + 2, sh + 20), (w_sh - 6, sh), (16, sh - 8),
                  (-16, sh - 8), (-w_sh + 6, sh), (-w_sh - 2, sh + 20), (-40, -30)], smooth=0.35)
    c.drawPath(torso, lk.paint(cloth))
    c.drawPath(rrect(-1.5, sh + 6, 1.5, -6, 1), lk.paint(mix(cloth, (0, 0, 0), 0.18)))
    # raised forearms + hands (in front of the body, behind the head)
    for side in (-1, 1):
        hk = "hand_l" if side < 0 else "hand_r"
        if p.get(hk) is None:
            continue
        hx, hy = p[hk]
        ex, ey = elbows[side]
        L = math.hypot(hx - ex, hy - ey)
        ang = math.degrees(math.atan2(-(hx - ex), hy - ey))
        c.drawPath(union(circle(ex, ey, 11), transformed(capsule(max(1.0, L - 8), 20, 16), ex, ey, ang)), lk.paint(cloth))
        if side > 0 and p.get("hold_r"):
            p["hold_r"](c, hx, hy)
        c.drawPath(union(ellipse(hx, hy, 11, 13), ellipse(hx - side * 7, hy - 8, 5, 9)), lk.paint(SKIN))
    # head
    hd = p.get("head", 0.0)
    drop = p.get("head_drop", 0.0)
    turn = p.get("turn", 0.0)
    c.save()
    c.translate(0, sh - 4 + 30 * drop)
    c.rotate(hd)
    c.drawPath(rrect(-10, -24, 10, 8, 6), lk.paint(SKIN))                                  # neck
    # ears: turning the head shows more of one ear and hides the other
    er, el = 5 * (1 - 0.8 * max(0.0, -turn)), 5 * (1 + 0.6 * max(0.0, turn))
    c.drawPath(union(ellipse(-23 + 9 * turn, -44, el, 8), ellipse(23 + 9 * turn, -44, er, 8)), lk.paint(SKIN))
    if abs(turn) > 0.2:
        # a sliver of cheek and jaw shows past the hair on the side he turns toward
        sd = -1 if turn < 0 else 1
        c.drawPath(ellipse(sd * 18 + 6 * turn, -34, 7 * abs(turn), 13), lk.paint(SKIN))
    c.drawPath(curly_hair(9 * turn, -52, 25 - 2 * abs(turn), 28, seed=3), lk.paint(HAIR))
    c.restore()
    c.restore()
    # chair back pad (in front of us)
    c.drawPath(rrect(-46, -40, 46, -6, 10), lk.paint(GREY2))
    c.drawPath(rrect(-50, -8, 50, 6, 4), lk.paint(GREY1))
    c.restore()


def _bone_line(pts, w, rgb, lk, a=1.0):
    """A rounded bone stroke through points (ribs, collarbones)."""
    path = poly(pts, close=False, smooth=0.5)
    pnt = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                     StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)
    pnt.setColor4f(skia.Color4f(*lk.col(rgb), a))
    return path, pnt


def draw_skeleton_back_seated(c, x, y, s, p=None, look=None):
    """Scene 13: the skeleton in the same chair, same place and size as draw_crew_back_seated.
    Skull, neck vertebrae, spine, ribs and shoulder blades show through a thin faded shirt;
    the left arm hangs bare beside the chair (the right hand rests on the pocket, out of view).
    p: lean (forward slump 0..1), head_drop (0..1), tilt (deg), head (deg), sway (small drift)."""
    p = p or {}
    lk = look or Look()
    lean = p.get("lean", 0.35)
    drop = p.get("head_drop", 0.55)
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.drawPath(union(rrect(-8, 0, 8, 70, 3), rrect(-60, 66, 60, 76, 4)), lk.paint(GREY1))
    c.save()
    c.rotate(p.get("tilt", -3.0) + p.get("sway", 0.0))
    sh = -102 + 18 * lean                     # same shoulder line as the living man
    w_sh = 48
    bone, shade = BONE, BONE_SHADE
    cloth = CLOTH_FADED
    dark = (0.07, 0.07, 0.08)

    # --- right arm (screen right), bent forward to the pocket: mostly hidden behind the body
    c.drawPath(transformed(capsule(66, 9, 8), w_sh - 4, sh + 8, -6), lk.paint(shade))
    c.drawPath(circle(w_sh + 2, sh + 72, 9), lk.paint(shade))

    # --- the bones of the back (drawn first, the thin shirt goes over them)
    # scapulae
    for side in (-1, 1):
        c.drawPath(poly([(side * 12, sh + 10), (side * 44, sh + 6), (side * 40, sh + 16), (side * 20, sh + 56)], smooth=0.25),
                   lk.paint(bone))
        c.drawPath(poly([(side * 16, sh + 16), (side * 42, sh + 12), (side * 40, sh + 18), (side * 18, sh + 22)], smooth=0.2),
                   lk.paint(shade))                                                   # scapular spine
    # ribs: curved pairs from the spine out and down
    for i in range(10):
        ry = sh + 14 + i * 8.6
        hw = 24 + 17 * math.sin(math.pi * (i + 1.5) / 12)
        for side in (-1, 1):
            path, pnt = _bone_line([(side * 5, ry), (side * hw * 0.7, ry - 2), (side * hw, ry + 7), (side * (hw - 4), ry + 16)],
                                   4.2, bone, lk)
            c.drawPath(path, pnt)
    # spine: vertebrae from the pelvis up to the skull, with a slight forward curve as he slumps
    n = 17
    for i in range(n):
        u = i / (n - 1)
        vy = lerp(-8, sh - 22, u)
        vx = math.sin(u * math.pi) * 2 * lean
        wv = lerp(9, 6, u)
        c.drawPath(rrect(vx - wv, vy - 3.6, vx + wv, vy + 3.6, 3), lk.paint(bone))
        c.drawPath(rrect(vx - 2, vy - 4.6, vx + 2, vy + 4.6, 1.5), lk.paint(shade))
    # pelvis rim above the chair pad
    c.drawPath(union(ellipse(-24, -20, 22, 12), ellipse(24, -20, 22, 12)), lk.paint(bone))

    # --- the thin faded shirt over it: see-through, hanging loose, torn
    shirt = poly([(-36, 2), (36, 2), (38, -26), (w_sh + 2, sh + 20), (w_sh - 4, sh + 2), (14, sh - 6),
                  (-14, sh - 6), (-w_sh + 4, sh + 2), (-w_sh - 2, sh + 20), (-38, -26)], smooth=0.35)
    tear = union(poly([(10, sh + 40), (30, sh + 34), (34, sh + 66), (16, sh + 74), (8, sh + 56)], smooth=0.3),
                 poly([(-30, -46), (-14, -52), (-10, -34), (-26, -30)], smooth=0.3))
    collar = ellipse(0, sh - 4, 14, 9)
    shirt = difference(difference(shirt, tear), collar)
    c.drawPath(shirt, lk.paint(cloth, 0.62))
    # folds where it sags between the shoulder blades and at the waist
    c.drawPath(poly([(-8, sh + 60), (8, sh + 60), (4, -30), (-4, -30)], smooth=0.4), lk.paint(dark, 0.10))
    # short sleeves, collapsed on the shoulders
    for side in (-1, 1):
        c.drawPath(poly([(side * (w_sh - 12), sh + 2), (side * (w_sh + 4), sh + 6), (side * (w_sh + 10), sh + 38),
                         (side * (w_sh - 8), sh + 40)], smooth=0.3), lk.paint(cloth, 0.85))
    # collarbone tips + shoulder knobs
    for side in (-1, 1):
        c.drawPath(circle(side * (w_sh - 2), sh + 4, 7), lk.paint(bone))

    # --- left arm (screen left) hanging bare beside the chair, the hand dangling
    ex, ey = -(w_sh + 8), sh + 60
    c.drawPath(transformed(capsule(math.hypot(ex + w_sh - 2, ey - sh - 34), 9, 7), -(w_sh - 2), sh + 34,
                           math.degrees(math.atan2(-(ex + w_sh - 2), ey - sh - 34))), lk.paint(bone))
    c.drawPath(circle(ex, ey, 9), lk.paint(bone))                                   # elbow
    wx, wy = ex - 2, ey + 50
    c.drawPath(transformed(capsule(50, 6, 5), ex + 3, ey, 2), lk.paint(bone))      # radius
    c.drawPath(transformed(capsule(50, 5, 5), ex - 4, ey + 2, -2), lk.paint(shade))  # ulna
    c.drawPath(union(ellipse(wx, wy + 4, 10, 8), ellipse(wx + 4, wy + 12, 7, 6)), lk.paint(bone))   # wrist
    for i, (dx, ln) in enumerate([(-9, 1.0), (-3, 1.12), (3, 1.08), (9, 0.92)]):
        px, py = wx + dx * 0.8, wy + 14
        a = 6 - i * 4
        for j, sl in enumerate([15 * ln, 10 * ln, 7 * ln, 5 * ln]):
            c.drawPath(transformed(capsule(sl, 3.2 - j * 0.4, 2.8 - j * 0.4), px, py, a),
                       lk.paint(bone if j % 2 == 0 else mix(bone, shade, 0.4)))
            r = math.radians(a)
            px, py = px - math.sin(r) * (sl + 2), py + math.cos(r) * (sl + 2)
            a += 8
    c.drawPath(transformed(capsule(15, 3.2, 2.8), wx + 9, wy + 9, -30), lk.paint(bone))      # thumb

    # --- skull, seen from behind, dropped forward
    c.save()
    c.translate(0, sh - 18 + 26 * drop)
    c.rotate(p.get("head", -6.0))
    cy = -34 + 10 * drop
    # zygomatic arches + jaw angles stick out a little below the cranium: reads as a skull, not a head
    for side in (-1, 1):
        # jaw angles just showing under the skull, and the mastoid bumps
        c.drawPath(poly([(side * 13, cy + 10), (side * 19, cy + 10), (side * 17, cy + 22), (side * 12, cy + 20)], smooth=0.3),
                   lk.paint(shade))
        c.drawPath(ellipse(side * 14, cy + 10, 5, 6), lk.paint(bone))
    cranium = union(ellipse(0, cy - 10, 25, 27 - 7 * drop), ellipse(0, cy + 6, 19, 11))
    c.drawPath(cranium, lk.paint(bone))
    # occipital bump + the sutures as thin dark lines
    c.drawPath(ellipse(0, cy + 6, 9, 5), lk.paint(shade, 0.8))
    path, pnt = _bone_line([(-17, cy - 2), (-8, cy - 10), (0, cy - 15), (8, cy - 10), (17, cy - 2)], 1.2, dark, lk, 0.22)
    c.drawPath(path, pnt)
    # a hollow at each temple and the base of the skull, so it doesn't read as a bald head
    c.drawPath(ellipse(0, cy + 14, 7, 4), lk.paint(dark, 0.55))
    c.restore()
    c.restore()
    # the same low chair-back pad in front
    c.drawPath(rrect(-46, -40, 46, -6, 10), lk.paint(GREY2))
    c.drawPath(rrect(-50, -8, 50, 6, 4), lk.paint(GREY1))
    c.restore()


# --------------------------------------------------------------------------
# in the bunk, from behind
# --------------------------------------------------------------------------

def draw_crew_in_bunk(c, x, y, s, p=None, look=None):
    """(x, y) = middle of the mattress top. Sleeping bag, head at the left, back to us.
    p: breath, reach (0..1 arm reaching up-left for the clock), stir (0..1)."""
    p = p or {}
    lk = look or Look()
    br = p.get("breath", 0.0)
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    stir = p.get("stir", 0.0)
    bag = poly([(-150, 0), (190, 0), (205, -22), (190, -44 - 2 * br), (40, -58 - 3 * br - 4 * stir),
                (-90, -54 - 3 * br), (-150, -40)], smooth=0.45)
    c.drawPath(bag, lk.paint(GREY2))
    # straps holding the bag down (zero g)
    for sx in (-40, 70):
        c.drawPath(rrect(sx, -60, sx + 12, 0, 2), lk.paint(GREY1))
    # head on the pillow, back of the head to us
    c.drawPath(ellipse(-160, -24, 38, 22), lk.paint(GREY3))                    # pillow
    c.drawPath(curly_hair(-158, -52 - 3 * stir, 26, 24, seed=5), lk.paint(HAIR))
    # arm reaching out of the bag toward the clock
    r = p.get("reach", 0.0)
    if r > 0.01:
        sx, sy = -110, -54
        tx, ty = lerp((-110, -60), p.get("reach_to", (-60, -230)), r)
        L = math.hypot(tx - sx, ty - sy)
        a = math.degrees(math.atan2(-(tx - sx), ty - sy))
        c.drawPath(transformed(capsule(L, 20, 16), sx, sy, a), lk.paint(CLOTH))
        c.drawPath(transformed(union(ellipse(0, 12, 11, 14), ellipse(-6, 22, 5, 9)), tx, ty, a), lk.paint(SKIN))
    c.restore()


# --------------------------------------------------------------------------
# suit, side view rig (faces right)
# --------------------------------------------------------------------------

def make_suit_side():
    r = Rig("suit")
    THIGH, SHIN, UPPER, FORE = 84, 80, 64, 58
    r.bone("pelvis", None)
    r.bone("torso", "pelvis", (0, -4))
    r.bone("head", "torso", (4, -126))
    r.bone("arm_f_u", "torso", (-6, -108), UPPER)
    r.bone("arm_f_l", "arm_f_u", (0, UPPER), FORE)
    r.bone("hand_f", "arm_f_l", (0, FORE))
    r.bone("arm_n_u", "torso", (2, -108), UPPER)
    r.bone("arm_n_l", "arm_n_u", (0, UPPER), FORE)
    r.bone("hand_n", "arm_n_l", (0, FORE))
    r.bone("leg_f_u", "pelvis", (-6, 6), THIGH)
    r.bone("leg_f_l", "leg_f_u", (0, THIGH), SHIN)
    r.bone("foot_f", "leg_f_l", (0, SHIN))
    r.bone("leg_n_u", "pelvis", (6, 6), THIGH)
    r.bone("leg_n_l", "leg_n_u", (0, THIGH), SHIN)
    r.bone("foot_n", "leg_n_l", (0, SHIN))
    r.chain("leg_f", "leg_f_u", "leg_f_l", "foot_f", bend=-1)
    r.chain("leg_n", "leg_n_u", "leg_n_l", "foot_n", bend=-1)
    r.chain("arm_f", "arm_f_u", "arm_f_l", "hand_f", bend=1)
    r.chain("arm_n", "arm_n_u", "arm_n_l", "hand_n", bend=1)
    r.hip_height = THIGH + SHIN + 16
    r.rest_pose = {"root": (0.0, -r.hip_height, 0.0), "torso": 0.0, "head": 0.0,
                   "arm_f_u": 10.0, "arm_f_l": -20.0, "arm_n_u": -2.0, "arm_n_l": -24.0,
                   "leg_f_u": 4.0, "leg_n_u": -4.0, "foot_f_world": 0.0, "foot_n_world": 0.0}

    torso = poly([(-30, 4), (30, 4), (38, -40), (40, -96), (28, -128), (-24, -130), (-36, -104), (-36, -40)], smooth=0.35)
    waist = rrect(-33, -8, 33, 6, 5)
    pack = union(rrect(-74, -136, -26, -22, 10), rrect(-70, -150, -36, -130, 6))
    pocket = rrect(10, -98, 34, -72, 4)
    patch = rrect(14, -95, 22, -87, 1.5)
    chest_box = rrect(18, -64, 40, -46, 4)                # small control box on the chest
    helmet = circle(6, -34, 42)
    neck_ring = rrect(-26, -10, 30, 4, 5)
    upper = capsule(UPPER, 31, 27)
    fore = capsule(FORE, 27, 25)
    elbow = circle(0, 0, 16)
    glove = union(rrect(-14, -4, 14, 30, 10), ellipse(10, 10, 7, 9))
    cuff = rrect(-15, -6, 15, 3, 3)
    thigh = capsule(THIGH, 38, 32)
    shin = capsule(SHIN, 32, 30)
    knee = circle(0, 0, 18)
    boot = poly([(-20, -10), (18, -10), (26, 0), (44, 6), (46, 18), (-22, 18)], smooth=0.3)

    def L(shape, rgb, nm="shape"):
        def fn(c, pose, lk, w):
            c.drawPath(shape, lk.paint(rgb))
        fn.__name__ = nm
        return fn

    def torso_fn(c, pose, lk, w):
        c.drawPath(pack, lk.paint(SUIT_SHADE))
        c.drawPath(rrect(-70, -110, -30, -104, 2), lk.paint(SUIT_DARK))
        c.drawPath(rrect(-70, -64, -30, -58, 2), lk.paint(SUIT_DARK))
        c.drawPath(torso, lk.paint(SUIT))
        c.drawPath(waist, lk.paint(SUIT_SHADE))
        c.drawPath(chest_box, lk.paint(SUIT_SHADE))
        c.drawPath(pocket, lk.paint(SUIT_SHADE))
        if pose.get("drawing_in_pocket"):
            c.drawPath(poly([(14, -98), (24, -98), (25, -104), (15, -103)]), lk.paint(hexc("#d9dde2")))
        c.drawPath(patch, lk.paint(PATCH))
    torso_fn.__name__ = "torso"

    def head_fn(c, pose, lk, w):
        c.drawPath(neck_ring, lk.paint(SUIT_SHADE))
        if pose.get("helmet", True):
            c.drawPath(helmet, lk.paint(SUIT))
            c.save()
            c.clipPath(helmet, doAntiAlias=True)
            c.drawPath(ellipse(24, -36, 30, 27), lk.paint(VISOR))
            # the mirror sheen: a thin pale crescent on the visor
            c.drawPath(difference(ellipse(26, -40, 24, 21), ellipse(22, -36, 24, 21)), lk.paint(VISOR_SHEEN, 0.9))
            c.restore()
        else:
            c.drawPath(rrect(-8, -22, 10, 2, 5), lk.paint(SKIN))
            c.drawPath(ellipse(6, -44, 22, 25), lk.paint(SKIN))
            c.drawPath(curly_hair(0, -52, 24, 22, seed=2), lk.paint(HAIR))
    head_fn.__name__ = "head"

    def glove_fn(c, pose, lk, w):
        c.drawPath(cuff, lk.paint(SUIT_DARK))
        c.drawPath(glove, lk.paint(SUIT_SHADE))
    glove_fn.__name__ = "glove"

    r.layer("arm_f_u", L(upper, SUIT), "far")
    r.layer("arm_f_l", L(union(fore, elbow), SUIT), "far")
    r.layer("hand_f", glove_fn, "far")
    r.layer("leg_f_u", L(thigh, SUIT), "far")
    r.layer("leg_f_l", L(union(shin, knee), SUIT), "far")
    r.layer("foot_f", L(boot, SUIT_SHADE), "far")
    r.layer("torso", torso_fn)
    r.layer("leg_n_u", L(thigh, SUIT))
    r.layer("leg_n_l", L(union(shin, knee), SUIT))
    r.layer("foot_n", L(boot, SUIT_SHADE))
    r.layer("head", head_fn)
    r.layer("arm_n_u", L(upper, SUIT), "near")
    r.layer("arm_n_l", L(union(fore, elbow), SUIT), "near")
    r.layer("hand_n", glove_fn, "near")
    return r


# --------------------------------------------------------------------------
# suit, from behind
# --------------------------------------------------------------------------

def draw_suit_back(c, x, y, s, p=None, look=None):
    """(x, y) = between the boots. p: breath, helmet (bool), arm_l / arm_r = (shoulder deg, elbow deg)
    (0 = hanging, positive raises the arm outward/up), head (deg), sway (deg)."""
    p = p or {}
    lk = look or Look()
    br = p.get("breath", 0.0)
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.rotate(p.get("sway", 0.0))
    # legs
    for side in (-1, 1):
        c.drawPath(transformed(capsule(150, 40, 34), side * 26, -176, -side * 3), lk.paint(SUIT))
        c.drawPath(rrect(side * 26 - 26, -26, side * 26 + 26, 0, 9), lk.paint(SUIT_SHADE))
    # arms (shoulder at y -300)
    for side, key in ((-1, "arm_l"), (1, "arm_r")):
        sa, ea = p.get(key, (6.0, 10.0))
        sx, sy = side * 66, -300 + br
        a_up = side * sa
        c.save()
        c.translate(sx, sy)
        c.rotate(a_up)
        c.drawPath(capsule(76, 34, 30), lk.paint(SUIT))
        c.translate(0, 76)
        c.rotate(side * ea)
        c.drawPath(union(capsule(66, 30, 28), circle(0, 0, 18)), lk.paint(SUIT))
        c.translate(0, 66)
        c.drawPath(rrect(-17, -6, 17, 3, 3), lk.paint(SUIT_DARK))
        c.drawPath(rrect(-16, -2, 16, 34, 11), lk.paint(SUIT_SHADE))
        c.restore()
    # body + life-support pack
    c.drawPath(poly([(-58, -170), (58, -170), (70, -250), (72, -300 + br), (40, -330 + br), (-40, -330 + br),
                     (-72, -300 + br), (-70, -250)], smooth=0.3), lk.paint(SUIT))
    c.drawPath(rrect(-60, -182, 60, -164, 6), lk.paint(SUIT_SHADE))
    c.drawPath(rrect(-50, -322 + br, 50, -186, 14), lk.paint(SUIT_SHADE))
    for yy in (-292, -250, -214):
        c.drawPath(rrect(-42, yy + br, 42, yy + 5 + br, 2), lk.paint(SUIT_DARK))
    # helmet from behind (or the bare head)
    hd = p.get("head", 0.0)
    c.save()
    c.translate(0, -330 + br)
    c.rotate(hd)
    lift = p.get("helmet_lift", 0.0)
    if p.get("helmet", True) and lift > 0.5:
        # bare head under a helmet being lowered on
        c.drawPath(rrect(-40, -14, 40, 6, 6), lk.paint(SUIT_SHADE))
        c.drawPath(rrect(-11, -30, 11, -4, 6), lk.paint(SKIN))
        c.drawPath(union(ellipse(-25, -58, 5, 9), ellipse(25, -58, 5, 9)), lk.paint(SKIN))
        c.drawPath(curly_hair(0, -66, 26, 30, seed=4), lk.paint(HAIR))
        c.drawPath(ellipse(0, -58 - lift, 50, 54), lk.paint(SUIT))
        c.drawPath(ellipse(0, -100 - lift, 30, 8), lk.paint(SUIT_SHADE, 0.6))
    elif p.get("helmet", True):
        c.drawPath(rrect(-40, -14, 40, 6, 6), lk.paint(SUIT_SHADE))
        c.drawPath(ellipse(0, -58, 50, 54), lk.paint(SUIT))
        c.drawPath(ellipse(0, -100, 30, 8), lk.paint(SUIT_SHADE, 0.6))
    else:
        c.drawPath(rrect(-40, -14, 40, 6, 6), lk.paint(SUIT_SHADE))
        c.drawPath(rrect(-11, -30, 11, -4, 6), lk.paint(SKIN))
        c.drawPath(union(ellipse(-25, -58, 5, 9), ellipse(25, -58, 5, 9)), lk.paint(SKIN))
        c.drawPath(curly_hair(0, -66, 26, 30, seed=4), lk.paint(HAIR))
    c.restore()
    c.restore()


# --------------------------------------------------------------------------
# helmet close-up, front on: the visor as a black mirror
# --------------------------------------------------------------------------

def draw_helmet_front(c, cx, cy, size, reflection=None, press=0.0, look=None, breath=0.0, show_chest=True):
    """Helmet + chest, front on. size = helmet width. reflection(c, visor_rect) draws what the
    visor reflects (clipped). press = 0..1 how hard the glove presses on the chest pocket."""
    lk = look or Look()
    k = size / 200.0
    c.save()
    c.translate(cx, cy)
    c.scale(k, k)
    if show_chest:
        # shoulders + chest with the pocket
        c.drawPath(poly([(-260, 420), (-230, 230), (-150, 160), (150, 160), (230, 230), (260, 420)], smooth=0.3),
                   lk.paint(SUIT))
        c.drawPath(rrect(-120, 160 + breath, 120, 190 + breath, 12), lk.paint(SUIT_SHADE))
        # pocket on his left chest (screen right) with the orange patch
        c.drawPath(rrect(40, 236, 120, 320, 8), lk.paint(SUIT_SHADE))
        c.drawPath(rrect(52, 248, 74, 270, 2), lk.paint(PATCH))
        # the glove resting on it
        gy = 270 + 8 * press
        c.drawPath(transformed(capsule(200, 52, 48), 170, 420, 150), lk.paint(SUIT))
        c.drawPath(union(rrect(52, gy - 36, 132, gy + 34, 26), ellipse(44, gy + 6, 16, 26)), lk.paint(SUIT_SHADE))
        c.drawPath(rrect(110, gy + 30, 150, gy + 50, 6), lk.paint(SUIT_DARK))
    # neck ring + helmet shell
    c.drawPath(rrect(-120, 120, 120, 170, 20), lk.paint(SUIT_SHADE))
    shell = union(ellipse(0, 0, 112, 132), rrect(-104, 20, 104, 140, 40))
    c.drawPath(shell, lk.paint(SUIT))
    visor = union(ellipse(0, -6, 86, 96), rrect(-84, -10, 84, 96, 40))
    c.drawPath(visor, lk.paint(VISOR))
    c.save()
    c.clipPath(visor, doAntiAlias=True)
    if reflection:
        c.save()
        reflection(c, (-86, -102, 86, 96))
        c.restore()
    # glassy sheen: a soft bright arc top-left and a darker rim
    c.drawPath(difference(ellipse(-18, -40, 80, 74), ellipse(-6, -30, 80, 74)), fill(hexc("#9aa6b6"), 0.22))
    c.drawPath(ellipse(-44, -58, 14, 8), fill(hexc("#c7d0dc"), 0.25))
    c.restore()
    c.restore()


# --------------------------------------------------------------------------
# the pocket close-up
# --------------------------------------------------------------------------

def draw_pocket_closeup(c, cx, cy, size, mode="glove", press=0.0, look=None, drawing_img=None, corner=0.0,
                        breath=0.0, hand=True, hand_dx=0.0, hand_dy=0.0):
    """Close-up of the chest pocket, front on, with a hand lying across it (fingers to the left).
    mode 'glove' (suit, scenes 4/7/10) or 'bone' (skeleton in faded clothes, scene 13).
    corner = 0..1 how much of the folded drawing shows above the pocket flap."""
    lk = look or Look()
    k = size / 400.0
    c.save()
    c.translate(cx, cy + breath * 3)
    c.scale(k, k)
    if mode == "glove":
        base = SUIT
        c.drawRect(skia.Rect(-700, -500, 700, 500), lk.paint(base))
        c.drawPath(rrect(-700, -420, 700, -380, 10), lk.paint(SUIT_SHADE))         # a seam across the chest
        pocket_rgb = SUIT_SHADE
    else:
        base = CLOTH_FADED
        c.drawRect(skia.Rect(-700, -500, 700, 500), lk.paint(base))
        c.drawPath(rrect(-420, -500, -396, 500, 4), lk.paint(mix(base, (0, 0, 0), 0.18)))   # shirt placket
        c.drawPath(poly([(-380, 300), (-60, 250), (260, 330), (-60, 266)], smooth=0.4), lk.paint(mix(base, (0, 0, 0), 0.15)))
        pocket_rgb = mix(base, (0, 0, 0), 0.10)
    # the folded drawing, standing up out of the pocket behind the flap
    if corner > 0.01:
        c.save()
        c.translate(-40, -136 - 120 * corner)
        c.rotate(-7)
        paper = skia.Rect(-120, -60, 120, 200)
        c.drawRect(paper, lk.paint(hexc("#e9e6df")))
        if drawing_img is not None:
            # one quarter of the drawing shows on the outside of the fold
            c.save()
            c.clipRect(skia.Rect(-120, -60, 0, 60), doAntiAlias=True)
            pnt = skia.Paint(AntiAlias=True)
            if lk.desat:
                pnt.setColorFilter(skia.ColorFilters.Matrix(desat_matrix(lk.desat)))
            c.drawImageRect(drawing_img, skia.Rect(-120, -60, 120, 84), skia.SamplingOptions(skia.FilterMode.kLinear), pnt)
            c.restore()
        c.drawRect(skia.Rect(-1.5, -60, 1.5, 200), lk.paint((0, 0, 0), 0.12))   # the fold
        c.drawRect(skia.Rect(-120, 58, 120, 62), lk.paint((0, 0, 0), 0.12))
        c.restore()
    # pocket + flap
    c.drawPath(rrect(-200, -180, 200, 230, 16), lk.paint(pocket_rgb))
    c.drawPath(rrect(-208, -196, 208, -130, 12), lk.paint(mix(pocket_rgb, (0, 0, 0), 0.08)))
    if mode == "glove":
        c.drawPath(rrect(-170, -110, -100, -40, 4), lk.paint(PATCH))
    # the hand, lying across the pocket, arm coming in from the right
    if not hand:
        c.restore()
        return
    c.save()
    c.translate(40 + hand_dx, 70 + 16 * press + hand_dy)
    c.rotate(-14)
    if mode == "glove":
        c.drawPath(rrect(170, -150, 900, 150, 120), lk.paint(mix(SUIT, (0, 0, 0), 0.03)))      # sleeve
        c.drawPath(rrect(130, -140, 200, 140, 24), lk.paint(SUIT_DARK))                       # cuff ring
        glove = union(rrect(-110, -110, 160, 110, 70),
                      *[rrect(-250 + 10 * abs(i - 1.5), -100 + i * 52, -60, -58 + i * 52, 21) for i in range(4)],
                      transformed(capsule(130, 46, 38), 40, -90, 140))                        # thumb
        c.drawPath(transformed(glove, 8, 14), lk.paint((0, 0, 0), 0.10))                      # soft contact shadow
        c.drawPath(glove, lk.paint(mix(SUIT, (1, 1, 1), 0.25)))
        for i in range(3):
            c.drawPath(rrect(-210 + 10 * abs(i - 1), -56 + i * 52, -110, -52 + i * 52, 2), lk.paint(SUIT_SHADE))
    else:
        draw_bony_hand(c, 0, 0, 1.0, lk)
    c.restore()
    c.restore()


def desat_matrix(a):
    r, g, b = 0.3, 0.59, 0.11
    m = []
    for row in range(3):
        for col in range(3):
            iden = 1.0 if row == col else 0.0
            m.append(lerp(iden, (r, g, b)[col], a))
        m += [0.0, 0.0]
    m += [0, 0, 0, 1, 0]
    return m


def draw_bony_hand(c, x, y, s, lk):
    """A skeletal hand lying flat, fingers to the left, sleeve coming in from the right (close-up scale)."""
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    cloth = mix(CLOTH_FADED, (0, 0, 0), 0.08)
    c.drawPath(rrect(190, -150, 900, 150, 110), lk.paint(cloth))                  # loose faded sleeve
    c.drawPath(rrect(190, -150, 250, 150, 30), lk.paint(mix(cloth, (0, 0, 0), 0.2)))
    # radius + ulna
    c.drawPath(transformed(capsule(200, 26, 22), 260, -26, 90), lk.paint(BONE_SHADE))
    c.drawPath(transformed(capsule(200, 22, 20), 260, 30, 90), lk.paint(BONE_SHADE))
    # wrist (carpals)
    for (ex, ey, rx, ry) in [(50, -30, 26, 22), (54, 18, 24, 22), (18, -6, 22, 26), (20, 40, 18, 16), (16, -48, 18, 16)]:
        c.drawPath(ellipse(ex, ey, rx, ry), lk.paint(BONE))
    # four fingers: metacarpal + three phalanges, gaps between the bones, a slight curl
    for i in range(4):
        y0 = -60 + i * 40
        x0 = 0
        segs = [(80, 13), (44, 11), (30, 10), (22, 9)]
        ang = 90 + (i - 1.5) * 5
        px, py = x0, y0
        for j, (ln, wd) in enumerate(segs):
            c.drawPath(transformed(capsule(ln, wd, wd * 0.85), px, py, ang),
                       lk.paint(BONE if j % 2 == 0 else mix(BONE, BONE_SHADE, 0.35)))
            r = math.radians(ang)
            px, py = px - math.sin(r) * (ln + 6), py + math.cos(r) * (ln + 6)
            ang -= 6
    # thumb, up and left
    c.drawPath(transformed(capsule(80, 14, 12), 10, -60, 140), lk.paint(BONE))
    c.drawPath(transformed(capsule(56, 12, 10), -45, -117, 125), lk.paint(mix(BONE, BONE_SHADE, 0.35)))
    c.restore()


# --------------------------------------------------------------------------
# a bare hand reaching into frame
# --------------------------------------------------------------------------

def draw_hand(c, x, y, angle, s, look=None, press=0.0, sleeve=None, pinch=0.0):
    """Sleeve + hand, fingertip at (x, y), arm coming from direction `angle` (deg, 0 = from below).
    sleeve: sleeve colour (station clothes by default, SUIT when suited). pinch 0..1 closes thumb to finger."""
    lk = look or Look()
    sleeve = sleeve or CLOTH
    c.save()
    c.translate(x, y)
    c.rotate(angle)
    c.scale(s, s)
    big = sleeve == SUIT
    c.drawPath(rrect(-58 if big else -46, 120, 58 if big else 46, 700, 40), lk.paint(sleeve))
    c.drawPath(rrect(-62 if big else -50, 110, 62 if big else 50, 150, 18), lk.paint(SUIT_DARK if big else CLOTH_FAR))
    c.drawPath(union(rrect(-40, 30 - 6 * press, 40, 124, 32), rrect(-14, -2 - 6 * press, 12, 70, 12),
                     ellipse(-40 + 22 * pinch, 70 - 40 * pinch, 14, 30)), lk.paint(SKIN))
    c.drawPath(union(rrect(10, 26 - 4 * press, 30, 70, 10), rrect(-36, 26, -18, 70, 9)), lk.paint(mix(SKIN, (0, 0, 0), 0.12)))
    c.restore()
