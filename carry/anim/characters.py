"""
Character rigs: SOLDIER (hero), BOY, HOODED figure, background SOLDIER (drill/salute).

All drawn as near-black silhouettes. Each builder returns a Rig whose rest_pose is a
neutral stand. Poses are dicts of joint angles / IK targets (see core.Rig).
"""

import math

import skia

from .core import (Rig, capsule, circle, difference, ellipse, fill, poly, rrect, stroke, transformed,
                   union)


# ==========================================================================
# shared helm path (also drawn as a free prop when he takes it off)
# ==========================================================================

def helm_path(crest=True, slit=True):
    """Great helm in head-local coords (origin = neck pivot, up = -y, front = +x)."""
    shell = poly([(-25, -6), (-28, -34), (-26, -56), (-16, -70), (0, -75), (15, -71), (25, -60),
                  (29, -46), (31, -36), (28, -22), (27, -6), (8, -2), (-12, -2)], smooth=0.35)
    # a flared rim at the bottom (rests on the gorget)
    rim = poly([(-28, -12), (29, -12), (31, -2), (-30, -2)], smooth=0.3)
    p = union(shell, rim)
    if crest:
        crest_p = poly([(-22, -62), (-18, -76), (-6, -86), (8, -85), (17, -76), (12, -72), (2, -77),
                        (-8, -76), (-16, -68)], smooth=0.35)
        p = union(p, crest_p)
    if slit:
        eye = poly([(12, -45), (34, -47), (34, -43), (12, -41)])
        p = difference(p, eye)
        breath = poly([(22, -27), (34, -27), (34, -25), (22, -25)])
        p = difference(p, breath)
    return p


def kettle_helm_path():
    """Simpler open helmet for background soldiers."""
    bowl = poly([(-22, -38), (-18, -60), (0, -70), (18, -60), (22, -38)], smooth=0.4)
    brim = poly([(-32, -40), (32, -40), (28, -34), (-28, -34)], smooth=0.3)
    return union(bowl, brim)


def bare_head_path(scale=1.0, hair="short"):
    """Plainly human head in profile, short hair. Head-local (origin = neck pivot)."""
    neck = poly([(-9, 2), (10, 2), (9, -24), (-7, -24)])
    skull = ellipse(0, -44, 22, 24)
    face = poly([(4, -60), (18, -56), (22, -47), (24, -40), (28, -34), (23, -31), (23, -26),
                 (20, -20), (14, -15), (4, -16), (-6, -24)], smooth=0.3)
    back = ellipse(-6, -42, 17, 19)
    p = union(neck, skull, face, back)
    if hair == "short":
        tufts = poly([(-24, -40), (-25, -52), (-19, -63), (-8, -70), (4, -70), (15, -65), (20, -58),
                      (14, -60), (6, -64), (-4, -62), (-14, -56), (-20, -46)], smooth=0.25)
        p = union(p, tufts)
    if scale != 1.0:
        p = transformed(p, sx=scale)
    return p


# ==========================================================================
# SOLDIER
# ==========================================================================

def make_soldier(hero=True):
    r = Rig("soldier" if hero else "bg_soldier")
    THIGH, SHIN, UPPER, FORE = 94, 90, 74, 68
    r.bone("pelvis", None)
    r.bone("torso", "pelvis", (0, -4))
    r.bone("head", "torso", (8, -128))
    r.bone("arm_f_u", "torso", (-2, -112), UPPER)
    r.bone("arm_f_l", "arm_f_u", (0, UPPER), FORE)
    r.bone("hand_f", "arm_f_l", (0, FORE))
    r.bone("arm_n_u", "torso", (4, -112), UPPER)
    r.bone("arm_n_l", "arm_n_u", (0, UPPER), FORE)
    r.bone("hand_n", "arm_n_l", (0, FORE))
    r.bone("leg_f_u", "pelvis", (-3, 6), THIGH)
    r.bone("leg_f_l", "leg_f_u", (0, THIGH), SHIN)
    r.bone("foot_f", "leg_f_l", (0, SHIN))
    r.bone("leg_n_u", "pelvis", (3, 6), THIGH)
    r.bone("leg_n_l", "leg_n_u", (0, THIGH), SHIN)
    r.bone("foot_n", "leg_n_l", (0, SHIN))
    r.chain("leg_f", "leg_f_u", "leg_f_l", "foot_f", bend=-1)
    r.chain("leg_n", "leg_n_u", "leg_n_l", "foot_n", bend=-1)
    r.chain("arm_f", "arm_f_u", "arm_f_l", "hand_f", bend=1)
    r.chain("arm_n", "arm_n_u", "arm_n_l", "hand_n", bend=1)
    r.hip_height = THIGH + SHIN + 12
    r.rest_pose = {
        "root": (0.0, -r.hip_height, 0.0),
        "torso": 0.0, "head": 0.0,
        "arm_f_u": 8.0, "arm_f_l": -12.0, "arm_n_u": -4.0, "arm_n_l": -14.0,
        "leg_f_u": 2.0, "leg_n_u": -2.0, "foot_f_world": 0.0, "foot_n_world": 0.0,
    }

    # ---- static paths ----
    torso_p = poly([(-25, 0), (24, 0), (30, -30), (37, -66), (36, -96), (28, -116), (18, -130),
                    (-14, -130), (-27, -112), (-31, -84), (-28, -44)], smooth=0.3)
    gorget = rrect(-14, -142, 20, -122, 6)
    belt = rrect(-28, -10, 27, 4, 3)
    torso_full = union(torso_p, gorget, belt)

    # plate skirt / tassets: overlapping bands with a scalloped hem
    skirt = poly([(-29, -6), (28, -6), (34, 30), (40, 60), (-42, 62), (-35, 30)], smooth=0.15)
    hem = skia.Path()
    for i in range(5):
        x = -42 + i * 16.0
        hem.addOval(skia.Rect(x, 54, x + 18, 68))
    skirt_full = union(skirt, hem)

    pauldron = union(ellipse(-1, -4, 30, 22), ellipse(-1, 12, 26, 12), ellipse(0, 24, 22, 9))
    upper_arm = capsule(UPPER, 26, 21)
    elbow = circle(0, UPPER, 13)
    forearm = union(capsule(FORE, 21, 17),
                    poly([(-13, FORE - 26), (13, FORE - 26), (15, FORE - 4), (-15, FORE - 4)], smooth=0.2))
    hand = union(rrect(-9, -2, 11, 24, 8), ellipse(9, 6, 6, 8))
    thigh = capsule(THIGH, 35, 26)
    shin = union(capsule(SHIN, 26, 18), ellipse(0, 2, 15, 15),
                 poly([(-14, 20), (12, 16), (10, 70), (-11, 72)], smooth=0.2))
    sabaton = poly([(-14, -8), (10, -8), (16, 2), (40, 6), (44, 12), (-16, 12)], smooth=0.3)
    head_bare = bare_head_path()
    helm = helm_path(crest=hero)
    kettle = kettle_helm_path()

    # sword at the near (left) hip: scabbard slanting back, hilt forward
    sword = skia.Path()
    scab = transformed(union(rrect(-5, 0, 6, 112, 5), rrect(-6, 100, 7, 116, 4)), -14, 6, 16)
    hilt = transformed(union(rrect(-3, -28, 3, 0, 2), rrect(-14, -3, 14, 4, 2), circle(0, -30, 5)), -14, 6, 16)
    sword = union(scab, hilt)

    def body_layer(shape):
        def fn(c, pose, st, w):
            st.draw(c, shape)
        fn.__name__ = "shape"
        return fn

    def head_fn(c, pose, st, w):
        if pose.get("helmet", "on") != "on" or not hero:
            st.draw(c, head_bare)
        if pose.get("helmet", "on") == "on":
            st.draw(c, helm if hero else kettle)
    head_fn.__name__ = "head"

    def make_hand_fn(which):
        def hand_fn(c, pose, st, w):
            st.draw(c, hand)
            sp = pose.get("spear_world")
            if sp is not None and not hero and pose.get("spear_hand", "far") == which:
                c.save()
                c.rotate(sp - w.a)
                c.drawPath(SPEAR, st.paint)
                c.restore()
        hand_fn.__name__ = "hand_" + which
        return hand_fn

    def sword_fn(c, pose, st, w):
        if hero:
            c.save()
            c.translate(-14, 6)
            c.rotate(pose.get("sword", 0.0))       # swing the scabbard back when kneeling/sitting
            c.translate(14, -6)
            st.draw(c, sword)
            c.restore()
    sword_fn.__name__ = "sword"

    # draw order (right-facing): far arm, far leg, torso, skirt, sword, near leg, head, near arm
    r.layer("arm_f_u", body_layer(union(upper_arm, pauldron)), "far")
    r.layer("arm_f_l", body_layer(union(forearm, ellipse(0, 0, 12, 12))), "far")
    r.layer("hand_f", make_hand_fn("far"), "far")
    r.layer("leg_f_u", body_layer(thigh), "far")
    r.layer("leg_f_l", body_layer(shin), "far")
    r.layer("foot_f", body_layer(sabaton), "far")
    r.layer("torso", body_layer(torso_full))
    r.layer("leg_n_u", body_layer(thigh))
    r.layer("leg_n_l", body_layer(shin))
    r.layer("foot_n", body_layer(sabaton))
    def skirt_fn(c, pose, st, w):
        a = pose.get("skirt", 0.0)            # secondary swing, hinged at the belt
        if a:
            c.save()
            c.translate(0, -4)
            c.rotate(a)
            c.translate(0, 4)
            st.draw(c, skirt_full)
            c.restore()
        else:
            st.draw(c, skirt_full)
    skirt_fn.__name__ = "skirt"
    r.layer("pelvis", skirt_fn)
    r.layer("pelvis", sword_fn)
    r.layer("head", head_fn)
    r.layer("arm_n_u", body_layer(union(upper_arm, elbow)), "near")
    r.layer("arm_n_l", body_layer(forearm), "near")
    r.layer("hand_n", make_hand_fn("near"), "near")
    r.layer("arm_n_u", body_layer(pauldron), "near")
    r.helm = helm
    return r


SPEAR = union(rrect(-2.5, -300, 2.5, 110, 2), poly([(0, -336), (7, -306), (0, -296), (-7, -306)]))


# ==========================================================================
# BOY  (about 6-7, big head, simple tunic)
# ==========================================================================

def make_boy():
    r = Rig("boy")
    THIGH, SHIN, UPPER, FORE = 52, 50, 38, 36
    r.bone("pelvis", None)
    r.bone("torso", "pelvis", (0, -2))
    r.bone("head", "torso", (4, -70))
    r.bone("arm_f_u", "torso", (-1, -62), UPPER)
    r.bone("arm_f_l", "arm_f_u", (0, UPPER), FORE)
    r.bone("hand_f", "arm_f_l", (0, FORE))
    r.bone("arm_n_u", "torso", (2, -62), UPPER)
    r.bone("arm_n_l", "arm_n_u", (0, UPPER), FORE)
    r.bone("hand_n", "arm_n_l", (0, FORE))
    r.bone("leg_f_u", "pelvis", (-2, 4), THIGH)
    r.bone("leg_f_l", "leg_f_u", (0, THIGH), SHIN)
    r.bone("foot_f", "leg_f_l", (0, SHIN))
    r.bone("leg_n_u", "pelvis", (2, 4), THIGH)
    r.bone("leg_n_l", "leg_n_u", (0, THIGH), SHIN)
    r.bone("foot_n", "leg_n_l", (0, SHIN))
    r.chain("leg_f", "leg_f_u", "leg_f_l", "foot_f", bend=-1)
    r.chain("leg_n", "leg_n_u", "leg_n_l", "foot_n", bend=-1)
    r.chain("arm_f", "arm_f_u", "arm_f_l", "hand_f", bend=1)
    r.chain("arm_n", "arm_n_u", "arm_n_l", "hand_n", bend=1)
    r.hip_height = THIGH + SHIN + 6
    r.rest_pose = {
        "root": (0.0, -r.hip_height, 0.0),
        "arm_f_u": 6.0, "arm_f_l": -8.0, "arm_n_u": -4.0, "arm_n_l": -10.0,
        "leg_f_u": 2.0, "leg_n_u": -2.0, "foot_f_world": 0.0, "foot_n_world": 0.0,
    }

    tunic_top = poly([(-17, 0), (17, 0), (19, -30), (16, -58), (8, -70), (-10, -70), (-18, -56), (-20, -30)],
                     smooth=0.3)
    tunic_skirt = poly([(-18, -6), (17, -6), (22, 18), (25, 40), (-27, 42), (-22, 18)], smooth=0.2)
    belt = rrect(-19, -6, 18, 0, 2)
    neck = rrect(-5, -76, 9, -64, 3)
    head = union(
        ellipse(2, -33, 28, 30),                                     # big round skull
        poly([(16, -40), (31, -34), (28, -26), (27, -18), (22, -11), (12, -8), (2, -10)], smooth=0.35),
        # tousled hair tufts
        poly([(-27, -34), (-30, -46), (-24, -58), (-14, -66), (-2, -68), (12, -66), (22, -60), (27, -52),
              (19, -55), (24, -62), (12, -60), (2, -64), (-6, -60), (-16, -60), (-22, -50)], smooth=0.2),
    )
    sleeve = poly([(-9, -4), (9, -4), (12, 22), (-12, 22)], smooth=0.3)
    upper = union(capsule(UPPER, 13, 11), sleeve)
    fore = capsule(FORE, 11, 9)
    hand = circle(1, 4, 7)
    thigh = capsule(THIGH, 18, 14)
    shin = capsule(SHIN, 14, 11)
    foot = poly([(-8, -5), (6, -5), (20, 2), (21, 6), (-9, 6)], smooth=0.3)

    def L(shape, nm="shape"):
        def fn(c, pose, st, w):
            st.draw(c, shape)
        fn.__name__ = nm
        return fn

    r.layer("arm_f_u", L(upper), "far")
    r.layer("arm_f_l", L(fore), "far")
    r.layer("hand_f", L(hand), "far")
    r.layer("leg_f_u", L(thigh), "far")
    r.layer("leg_f_l", L(shin), "far")
    r.layer("foot_f", L(foot), "far")
    r.layer("leg_n_u", L(thigh))
    r.layer("leg_n_l", L(shin))
    r.layer("foot_n", L(foot))
    r.layer("torso", L(union(tunic_top, neck)))
    r.layer("pelvis", L(union(tunic_skirt, belt)))
    r.layer("head", L(head, "head"))
    r.layer("arm_n_u", L(upper), "near")
    r.layer("arm_n_l", L(fore), "near")
    r.layer("hand_n", L(hand), "near")
    return r


# ==========================================================================
# HOODED figure
# ==========================================================================

def make_hooded():
    r = Rig("hooded")
    UPPER, FORE = 82, 76
    r.bone("body", None)
    r.bone("hood", "body", (4, -318))
    r.bone("arm_f_u", "body", (-4, -300), UPPER)
    r.bone("arm_f_l", "arm_f_u", (0, UPPER), FORE)
    r.bone("hand_f", "arm_f_l", (0, FORE))
    r.bone("arm_n_u", "body", (6, -300), UPPER)
    r.bone("arm_n_l", "arm_n_u", (0, UPPER), FORE)
    r.bone("hand_n", "arm_n_l", (0, FORE))
    r.chain("arm_f", "arm_f_u", "arm_f_l", "hand_f", bend=1)
    r.chain("arm_n", "arm_n_u", "arm_n_l", "hand_n", bend=1)
    r.rest_pose = {"root": (0.0, 0.0, 0.0), "arm_f_u": 6.0, "arm_f_l": -30.0,
                   "arm_n_u": -2.0, "arm_n_l": -34.0}

    hood = poly([(-30, 18), (-38, -14), (-44, -40), (-52, -58), (-40, -62), (-30, -78), (-12, -90),
                 (8, -86), (24, -72), (36, -52), (40, -30), (36, -12), (28, 2), (20, 22)], smooth=0.3)
    sleeve_u = union(capsule(UPPER, 34, 30))
    sleeve_l = union(capsule(FORE - 10, 30, 34),
                     poly([(-17, FORE - 34), (17, FORE - 34), (24, FORE + 6), (-22, FORE + 10)], smooth=0.3))

    def cloak_path(sway, hem_phase, walk):
        """Bell-shaped cloak from shoulders (y=-310) to the ground; the hem ripples when walking."""
        top = -312
        pts_front = [(16, top), (30, -290), (40, -230), (48, -150), (56, -70), (62, -8)]
        pts_back = [(-66, -6), (-56, -80), (-46, -170), (-40, -250), (-32, -296), (-18, top - 4)]
        hem = []
        n = 7
        for i in range(n + 1):
            u = i / n
            x = 62 + (-66 - 62) * u
            y = -2 + 6 * math.sin(hem_phase + u * 5.0) * walk + 3 * math.sin(u * math.pi)
            hem.append((x, y))
        pts = pts_front + hem[1:-1] + pts_back
        # sway: lower part trails the motion slightly
        pts = [(x - sway * (1 - (-y) / 320.0) * 10, y) for x, y in pts]
        return poly(pts, smooth=0.25)

    def body_fn(c, pose, st, w):
        st.draw(c, cloak_path(pose.get("cloak_sway", 0.0), pose.get("hem_phase", 0.0), pose.get("walk", 0.0)))
    body_fn.__name__ = "cloak"

    def L(shape):
        def fn(c, pose, st, w):
            st.draw(c, shape)
        fn.__name__ = "shape"
        return fn

    toe = poly([(-6, -10), (16, -10), (30, -4), (32, 2), (-6, 2)], smooth=0.4)

    def toes_fn(c, pose, st, w):
        # the toe of the leading foot just shows past the hem when walking
        for key, x0 in (("toe_f", 20.0), ("toe_n", 30.0)):
            v = pose.get(key, 0.0)
            if v > 0.01:
                c.save()
                c.translate(x0 + 18 * v, 0)
                st.draw(c, toe)
                c.restore()
    toes_fn.__name__ = "toes"

    r.layer("arm_f_u", L(sleeve_u), "far")
    r.layer("arm_f_l", L(sleeve_l), "far")
    r.layer("body", toes_fn)
    r.layer("body", body_fn)
    r.layer("hood", L(hood))
    r.layer("arm_n_u", L(sleeve_u), "near")
    r.layer("arm_n_l", L(sleeve_l), "near")
    return r


# ==========================================================================
# named poses (building blocks for the animation)
# ==========================================================================

def soldier_poses(r):
    H = r.hip_height
    return {
        "stand": {},
        "attention": {"arm_n_u": 2, "arm_n_l": -4, "arm_f_u": 4, "arm_f_l": -4},
        "salute": {"ik_arm_n": (24, -H - 92), "hand_n_world": -150, "head": -3},
        "drill_thrust": {"root": (14, -H + 18, 0), "torso": 10, "ik_leg_n": (70, 0), "ik_leg_f": (-62, 0),
                         "arm_n_u": -70, "arm_n_l": -20, "arm_f_u": -40, "arm_f_l": -50, "spear_world": 86},
        "drill_guard": {"arm_n_u": -30, "arm_n_l": -70, "arm_f_u": -10, "arm_f_l": -80, "spear_world": 22},
        "kneel": {"root": (-6, -104, 0), "torso": 4, "ik_leg_n": (62, -12), "foot_n_world": 0,
                  "ik_leg_f": (-96, -18), "foot_f_world": 176, "sword": 42, "arm_n_u": -24, "arm_n_l": -46},
    }
