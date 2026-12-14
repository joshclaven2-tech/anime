"""
The animated shots of CARRY.

Each shot is a function  shotNN(ctx)  that draws one frame onto ctx.c (a skia canvas the size of
the output frame). ctx carries:
    lt   seconds into the shot (can be slightly negative / past the end during crossfades)
    t    seconds into the film
    dur  shot length
    cam  backgrounds.Cam for this frame (from shots.json camera + shake)
    shot the shot's dict from shots.json (bob settings, pendant settings ...)

Stage = a 1920x1080 design frame. Characters: soldier ~410 units tall at scale 1, y-down,
origin on the ground under the hips (see core.py).

Timings inside a shot are written as keyframes (seconds into the shot): edit them here to
retime a moment. Poses are dicts of joint angles / IK targets in the character's own space.
"""

import math

import skia

from .backgrounds import (DAWN, FOG, INTERIOR, Cam, courtyard_ground, courtyard_walls, dawn_sky, far_shapes,
                          fog_bands, fog_sky, keep_far, layer, quarters_room, water_ripples)
from .walk import walk_cycle, walk_warp, hood_glide
from .characters import make_boy, make_hooded, make_soldier
from .core import (INK, INK_FAR, Style, Track, blurred, circle, clamp, ease, fill, hexc, lerp, linear_gradient,
                   mix, poly, radial_gradient, ramp, rrect, stroke, union)
from .props import (CORD, box_closeup_tag_point, draw_boat, draw_box_closeup, draw_box_room, draw_box_side, draw_oar,
                    draw_pendant, draw_tag)

SOL = make_soldier(True)
BGS = make_soldier(False)
BOY = make_boy()
HOOD = make_hooded()
HS = SOL.hip_height      # 196
HB = BOY.hip_height      # 108

# ---- styles -----------------------------------------------------------------
ST_DAWN = Style(INK, INK_FAR, rim=mix(INK, DAWN["horizon"], 0.28))
ST_DAWN_BG = Style(DAWN["figures"], mix(DAWN["figures"], DAWN["mid"], 0.25), rim=mix(DAWN["figures"], DAWN["horizon"], 0.3),
                   rim_w=2)
ST_ROOM = Style(INK, INK_FAR, rim=mix(INK, DAWN["horizon"], 0.3))


def st_fog(haze=0.0):
    return Style(hexc("#141619"), hexc("#262a2f"), haze_rgb=FOG["fog"], haze=haze, rim=hexc("#555a60"))


# ==========================================================================
# pose helpers
# ==========================================================================

def blend(a, b, w):
    """Blend two pose dicts (w=0 -> a, 1 -> b). Channels missing in one side are held."""
    if w <= 0:
        return dict(a)
    if w >= 1:
        return dict(b)
    out = {}
    for k in set(a) | set(b):
        va, vb = a.get(k, b.get(k)), b.get(k, a.get(k))
        if va is None or vb is None or isinstance(va, (str, bool, list, set)):
            out[k] = vb if w >= 0.5 else va
        else:
            out[k] = lerp(va, vb, w)
    return out


def stand_s(**kw):
    p = {"root": (0, -HS, 0), "torso": 0, "head": 0, "ik_leg_n": (6, -12), "ik_leg_f": (-6, -12),
         "foot_n_world": 0, "foot_f_world": 0}
    p.update(kw)
    return p


def stand_b(**kw):
    p = {"root": (0, -HB, 0), "torso": 0, "head": 0, "ik_leg_n": (4, -6), "ik_leg_f": (-4, -6),
         "foot_n_world": 0, "foot_f_world": 0}
    p.update(kw)
    return p


# the soldier's walk: slow, heavy, about 1.15 s per full cycle (two steps)
SOLDIER_STEP = 96.0                                  # step length (character units)
SOLDIER_CYCLE = 1.15                                 # seconds per full cycle
SOLDIER_SPEED = 2 * SOLDIER_STEP / SOLDIER_CYCLE     # = 167 units / s


def walk_pose(dist, stride, H, ank, lift=14, arm=13, lean=3, bob=3.0, base=None, w=1.0):
    """Walk cycle driven by distance travelled (char units), so planted feet don't slide."""
    phase = dist / (2.0 * stride)
    ph = phase % 1.0

    def foot(u):
        if u < 0.5:
            s = u / 0.5
            return (stride / 2 - stride * s, -ank), 0.0
        s = (u - 0.5) / 0.5
        e = ease(s, "sine")
        return (-stride / 2 + stride * e, -ank - lift * math.sin(math.pi * s)), -8 * math.sin(math.pi * s)

    (fn, an), (ff, af) = foot(ph), foot((ph + 0.5) % 1.0)
    p = {"root": (0, -(H - 6) + bob * math.cos(4 * math.pi * ph), 0), "torso": lean,
         "ik_leg_n": fn, "ik_leg_f": ff, "foot_n_world": an, "foot_f_world": af,
         "arm_n_u": arm * math.cos(2 * math.pi * ph) - 2, "arm_n_l": -12 - 5 * (1 + math.cos(2 * math.pi * ph)),
         "arm_f_u": -arm * math.cos(2 * math.pi * ph) + 4, "arm_f_l": -12 - 5 * (1 - math.cos(2 * math.pi * ph)),
         "head": -lean * 0.6}
    if base is not None and w < 1:
        return blend(base, p, w)
    return p


def trapezoid(t, t0, t1, d, acc=0.7):
    """Distance travelled along a move from t0..t1 with eased start/stop. Returns (dist, speed 0..1)."""
    T = max(1e-6, t1 - t0)
    acc = min(acc, T / 2)
    v = d / (T - acc)
    e = t - t0
    if e <= 0:
        return 0.0, 0.0
    if e < acc:
        return 0.5 * v / acc * e * e, e / acc
    if e < T - acc:
        return v * (e - acc / 2), 1.0
    if e < T:
        r = T - e
        return d - 0.5 * v / acc * r * r, r / acc
    return d, 0.0


def glint_at(t, base=0.55):
    return clamp(base + 0.25 * math.sin(t * 1.3) + 0.15 * math.sin(t * 3.1 + 1.0), 0, 1)


def to_char(pt, x, y, scale, facing=1):
    """Stage point -> a character's own space (inverse of Rig.point)."""
    return ((pt[0] - x) / (scale * facing), (pt[1] - y) / scale)


# drill / salute poses for the courtyard soldiers (spear held in the far hand)
DRILL_GUARD = stand_s(ik_arm_n=(60, -250), arm_f_u=-14, arm_f_l=-70, spear_world=22)
DRILL_THRUST = stand_s(root=(16, -HS + 16, 0), torso=10, ik_leg_n=(72, -12), ik_leg_f=(-64, -12),
                       ik_arm_n=(150, -300), arm_f_u=-44, arm_f_l=-48, spear_world=66)
ATTENTION = stand_s(ik_arm_n=(10, -168), arm_f_u=-6, arm_f_l=-20, spear_world=2)
SALUTE = stand_s(ik_arm_n=(46, -318), hand_n_world=-160, arm_f_u=-6, arm_f_l=-20, spear_world=2, head=12, torso=3)
DRILL = Track([(0.0, DRILL_GUARD), (1.0, DRILL_THRUST), (1.5, DRILL_THRUST), (2.9, DRILL_GUARD), (3.4, DRILL_GUARD)])


def drill(tc):
    return DRILL.at(tc % 3.4)


def rnd(i, salt=0):
    """Repeatable random number 0..1 for man number i."""
    v = math.sin(i * 91.345 + salt * 47.853 + 3.1) * 43758.5453
    return v - math.floor(v)


def drill_man(tc, i):
    """One man's drill: each is a little early or late (0.05-0.2 s) and holds his spear and arms
    slightly differently, so the squad reads as real men, not copies."""
    off = 0.05 + 0.15 * rnd(i, 1)
    if rnd(i, 2) < 0.5:
        off = -off
    p = DRILL.at((tc + off) % 3.4)
    p["spear_world"] = p.get("spear_world", 0) + (rnd(i, 3) - 0.5) * 9
    ax, ay = p["ik_arm_n"]
    p["ik_arm_n"] = (ax + (rnd(i, 4) - 0.5) * 14, ay + (rnd(i, 5) - 0.5) * 12)
    p["arm_f_u"] = p.get("arm_f_u", 0) + (rnd(i, 6) - 0.5) * 8
    p["torso"] = p.get("torso", 0) + (rnd(i, 7) - 0.5) * 3
    p["head"] = p.get("head", 0) + (rnd(i, 8) - 0.5) * 5
    return p


def soldier_chest_pendant(c, world, x, y, scale, facing, t, glint_scale=1.0):
    """His own pendant resting on his breastplate (shots 01-03)."""
    px, py = SOL.point(world, "torso", (16, -128), facing, x, y, scale)
    draw_pendant(c, px, py, -14 * facing, scale=scale * 0.9, glint=glint_at(t) * glint_scale, cord_len=58)


# ==========================================================================
# 01  courtyard at dawn, soldiers drilling; he enters
# ==========================================================================

def courtyard_bg(c, cam, gate_x=None):
    layer(c, cam, 0.15, dawn_sky)
    layer(c, cam, 0.35, keep_far)
    layer(c, cam, 0.6, courtyard_walls, 600.0, DAWN, gate_x)
    layer(c, cam, 1.0, courtyard_ground)


def shot01(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    courtyard_bg(c, cam)
    c.save()
    cam.apply(c)
    for row, (y, sc, n, x0) in enumerate([(790, 0.46, 9, 170), (845, 0.54, 8, 250)]):
        for i in range(n):
            x = x0 + i * 170
            BGS.draw(c, drill_man(lt, row * 20 + i), ST_DAWN_BG, x=x, y=y, scale=sc)
    # he enters from the left and walks slowly across the foreground
    L = SOLDIER_STEP
    d, spd = trapezoid(lt, 0.6, 9.0, SOLDIER_SPEED * 7.5, acc=0.9)
    d = walk_warp(d, L)
    x = -170 + d * 0.95
    pose = walk_cycle(d, L, HS, base=stand_s(), w=spd)
    w = SOL.draw(c, pose, ST_DAWN, x=x, y=1005, scale=0.95)
    soldier_chest_pendant(c, w, x, 1005, 0.95, 1, ctx.t)
    c.restore()


# ==========================================================================
# 02  he walks past; the men stop and salute as he passes
# ==========================================================================

def shot02(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    courtyard_bg(c, cam)
    c.save()
    cam.apply(c)
    sc_h = 1.05
    L = SOLDIER_STEP
    D = SOLDIER_SPEED * 9.2
    d, spd = trapezoid(lt, -1.0, 9.0, D, acc=0.8)
    d = walk_warp(d, L)
    hx = 40 + d * sc_h
    for i in range(7):
        sx = 420 + i * 235
        trig = None
        # when he gets near, each man stops drilling, comes to attention, then salutes
        # (we find the moment by looking at where he will be)
        for k in range(0, 160):
            tt = -1.0 + k * 0.06
            if 40 + trapezoid(tt, -1.0, 9.0, D, acc=0.8)[0] * sc_h > sx - 360:
                trig = tt
                break
        trig = 99 if trig is None else trig
        p = drill_man(lt, 100 + i)
        trig += 0.25 * rnd(i, 9)                     # each man reacts a beat differently
        p = blend(p, ATTENTION, ramp(lt, trig, trig + 0.7))
        p = blend(p, dict(SALUTE, head=SALUTE["head"] + (rnd(i, 10) - 0.5) * 4), ramp(lt, trig + 0.8, trig + 1.6))
        BGS.draw(c, p, ST_DAWN_BG, x=sx, y=900, scale=0.8, facing=-1)
    pose = walk_cycle(d, L, HS, base=stand_s(), w=max(spd, 0.0))
    w = SOL.draw(c, pose, ST_DAWN, x=hx, y=1012, scale=sc_h)
    soldier_chest_pendant(c, w, hx, 1012, sc_h, 1, ctx.t)
    c.restore()


# ==========================================================================
# 03  quarters: he lifts the pendant from his neck and looks at it
# ==========================================================================

def room_furniture(c, box_lid=1.0, table_x=1010, cot=True):
    col = hexc("#0f1013")
    if cot:
        c.drawPath(union(rrect(110, 878, 660, 912, 6), rrect(120, 900, 136, 1000, 3), rrect(636, 900, 652, 1000, 3),
                         rrect(110, 850, 220, 884, 10)), fill(col))
    tx = table_x
    c.drawPath(union(rrect(tx, 756, tx + 300, 776, 3), rrect(tx + 16, 770, tx + 34, 1000, 3),
                     rrect(tx + 266, 770, tx + 284, 1000, 3)), fill(col))
    draw_box_room(c, tx + 160, 758, 104, lid_open=box_lid)
    return tx + 160, 756


def shot03(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    layer(c, cam, 0.5, quarters_room)
    c.save()
    cam.apply(c)
    room_furniture(c, box_lid=1.0)
    x, y, sc = 860, 1000, 1.15
    tr = Track([
        (0.0, {"ik_arm_n": (20, -160), "ik_arm_f": (-6, -162), "head": 4}),
        (0.9, {"ik_arm_n": (20, -160), "ik_arm_f": (-6, -162), "head": 6}),
        (2.0, {"ik_arm_n": (36, -318), "ik_arm_f": (26, -322), "head": 8}),
        (2.4, {"ik_arm_n": (38, -324), "ik_arm_f": (28, -328), "head": 2}),
        (3.4, {"ik_arm_n": (44, -452), "ik_arm_f": (34, -456), "head": -4}),
        (4.5, {"ik_arm_n": (74, -262), "ik_arm_f": (60, -258), "head": 16}),
        (5.5, {"ik_arm_n": (74, -264), "ik_arm_f": (60, -260), "head": 18}),
    ])
    pose = stand_s(**tr.at(lt))
    pose["hand_n_world"] = -60
    breath = 0.6 * math.sin(lt * 1.6)
    pose["torso"] = breath
    w = SOL.draw(c, pose, ST_ROOM, x=x, y=y, scale=sc)
    if lt < 2.2:
        soldier_chest_pendant(c, w, x, y, sc, 1, ctx.t, glint_scale=1.0)
    else:
        # now it hangs from his fingers
        hn = SOL.point(w, "hand_n", (4, 16), 1, x, y, sc)
        hf = SOL.point(w, "hand_f", (4, 16), 1, x, y, sc)
        a = ramp(lt, 2.2, 3.4)
        px, py = lerp(((hn[0] + hf[0]) / 2, (hn[1] + hf[1]) / 2), hn, ramp(lt, 3.4, 4.5))
        swing = 6 * math.sin(lt * 2.6) * ramp(lt, 3.6, 4.5) * math.exp(-(lt - 4.5) * 0.8 if lt > 4.5 else 0)
        draw_pendant(c, px, py, swing, scale=sc * 0.9, glint=glint_at(ctx.t, 0.7), cord_len=lerp(58, 44, a))
    c.restore()


# ==========================================================================
# 04  close-up: the pendant lowered into the velvet-lined box
# 05  the lid closes; the glint goes out
# ==========================================================================

BOX_CX, BOX_CY, BOX_SIZE = 960, 470, 760


def closeup_bg(c, cam):
    c.save()
    cam.apply(c, 0.4)
    c.drawRect(skia.Rect(-800, -800, 2800, 2000), fill(INTERIOR["wall"]))
    c.drawCircle(1500, 200, 1100, radial_gradient((1500, 200), 1100, [(0, DAWN["horizon"], 0.20), (1, DAWN["horizon"], 0)]))
    c.restore()
    c.save()
    cam.apply(c)
    c.drawRect(skia.Rect(-800, 640, 2800, 2000),
               linear_gradient((0, 640), (0, 1080), [(0, hexc("#2a221b"), 1), (1, hexc("#100d0b"), 1)]))
    c.drawRect(skia.Rect(-800, 640, 2800, 700), linear_gradient((0, 640), (0, 700),
                                                                 [(0, DAWN["horizon"], 0.12), (1, DAWN["horizon"], 0)]))
    c.restore()


def gauntlet(c, fx, fy, scale, rgb, angle=8):
    """A gauntleted hand reaching down from above, fingertips at (fx, fy)."""
    c.save()
    c.translate(fx, fy)
    c.rotate(angle)
    c.scale(scale, scale)
    p = union(rrect(-30, -900, 34, -60, 26),          # forearm / vambrace
              poly([(-36, -150), (40, -150), (46, -90), (-40, -90)], smooth=0.3),   # cuff
              rrect(-30, -100, 30, -18, 20),           # back of hand
              rrect(-6, -30, 14, 6, 9),                # pinching fingers
              poly([(-30, -70), (-44, -40), (-20, -14), (-8, -30)], smooth=0.3))    # thumb
    c.drawPath(p, fill(rgb))
    c.restore()


def shot04(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    closeup_bg(c, cam)
    c.save()
    cam.apply(c)
    land = ramp(lt, 2.9, 3.4)                       # tag settles on the velvet
    draw_box_closeup(c, BOX_CX, BOX_CY, BOX_SIZE, lid_closed=0.0, glint=glint_at(ctx.t, 0.75), light=0.7,
                     pendant=True, pendant_alpha=land)
    tx, ty = box_closeup_tag_point(BOX_CX, BOX_CY, BOX_SIZE)
    cord = 150
    # hand lowers the pendant, lets go, withdraws
    fy = lerp(-260, ty - cord - 10, ramp(lt, 0.0, 2.9, "sine"))
    fy = lerp(fy, -420, ramp(lt, 3.6, 5.4, "sine"))
    fx = tx + 10 + 12 * math.sin(lt * 0.9)
    if land < 1:
        sw = 9 * math.sin(lt * 2.4) * (1 - ramp(lt, 1.8, 2.9))
        a = 1 - land
        c.saveLayerAlpha(None, int(255 * a))
        ts = 2.4 * BOX_SIZE / 220.0
        draw_pendant(c, fx, fy + 4, sw, scale=ts, glint=glint_at(ctx.t, 0.75), cord_len=cord / ts)
        c.restore()
    gauntlet(c, fx - 4, fy, 1.6, INK)
    c.restore()


def shot05(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    closeup_bg(c, cam)
    c.save()
    cam.apply(c)
    shut = ramp(lt, 0.3, 2.0, "sine")
    draw_box_closeup(c, BOX_CX, BOX_CY, BOX_SIZE, lid_closed=shut, glint=glint_at(ctx.t, 0.75), light=0.7)
    c.restore()


# ==========================================================================
# 06  summons: three hooded figures in the doorway; he turns and goes to them
# ==========================================================================

DOOR_X = 400


def doorway_room(c, cam, light=1.0):
    def room(c):
        quarters_room(c, window_x=1500)
        dx0, dx1, dy0 = DOOR_X - 150, DOOR_X + 150, 400
        door = union(rrect(dx0, dy0 + 80, dx1, 1000, 0), poly([(dx0, dy0 + 80), (DOOR_X, dy0 - 10), (dx1, dy0 + 80)]))
        c.drawPath(door, linear_gradient((0, dy0), (0, 1000), [(0, hexc("#c9ccca"), 1), (1, hexc("#e9e8e2"), 1)]))
        c.drawPath(poly([(dx0, 1000), (dx1, 1000), (dx1 + 420, 1100), (dx0 - 120, 1100)]), fill(hexc("#d9d8d0"), 0.10 * light))
        c.drawCircle(DOOR_X, 760, 520, radial_gradient((DOOR_X, 760), 520, [(0, hexc("#e8e6de"), 0.16 * light),
                                                                           (1, hexc("#e8e6de"), 0)]))
    layer(c, cam, 1.0, room)


def hooded_idle(t, k=0.0, **kw):
    p = {"cloak_sway": 0.25 * math.sin(t * 0.7 + k), "hood": 1.5 * math.sin(t * 0.5 + k),
         "body": 0.6 * math.sin(t * 0.6 + k)}
    p.update(kw)
    return p


def shot06(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    doorway_room(c, cam)
    c.save()
    cam.apply(c)
    room_furniture(c, box_lid=0.0, table_x=1420, cot=False)
    door_st = Style(hexc("#121316"), hexc("#25282c"), rim=hexc("#8e918f"), rim_w=3)
    back_st = Style(hexc("#3a3c3f"), haze_rgb=hexc("#c9ccca"), haze=0.15)
    # the two behind, then the leader
    HOOD.draw(c, hooded_idle(lt, 1.0), back_st, x=DOOR_X - 72, y=986, scale=0.86)
    HOOD.draw(c, hooded_idle(lt, 2.0), back_st, x=DOOR_X + 78, y=988, scale=0.88)
    beck = ramp(lt, 3.6, 4.4) * (1 - ramp(lt, 4.9, 5.8))
    lead = hooded_idle(lt, 0.0, arm_n_u=lerp(-2, -58, beck), arm_n_l=lerp(-34, -30, beck))
    HOOD.draw(c, lead, door_st, x=DOOR_X, y=1004, scale=0.96)
    # him: looking down at the shut box, glances back, turns, walks to them
    x0, y0, sc = 1300, 1004, 1.2
    flip_h = lerp(1, -1, ramp(lt, 1.3, 1.9))
    turn = ramp(lt, 2.3, 3.2)
    facing = math.cos(math.pi * turn)
    if turn > 0.5:
        flip_h = 1
    d, spd = trapezoid(lt, 4.6, 8.0, 420 / sc, acc=0.9)
    d = walk_warp(d, 84.0)
    base = stand_s(head=lerp(14, 0, ramp(lt, 1.2, 1.9)), arm_n_u=-6, arm_n_l=-16)
    pose = walk_cycle(d, 84.0, HS, base=base, w=spd)
    pose["flip_head"] = flip_h
    SOL.draw(c, pose, ST_ROOM, x=x0 - d * sc, y=y0, scale=sc, facing=facing if abs(facing) > 1e-3 else 1)
    c.restore()


# ==========================================================================
# 07  led away across the courtyard; the men stand and watch
# ==========================================================================

def hood_walk(dist, k=0.0):
    ph = dist * 0.03
    return {"cloak_sway": 0.5 + 0.2 * math.sin(ph + k), "walk": 1.0, "hem_phase": ph + k,
            "body": 1.5 + 0.6 * math.sin(ph * 2 + k), "root": (0, 2 * math.sin(ph * 2 + k), 0)}


def shot07(ctx):
    c, lt, cam = ctx.c, ctx.lt, ctx.cam
    courtyard_bg(c, cam, gate_x=330)
    c.save()
    cam.apply(c)
    v = 120.0
    for i in range(8):
        sx = 260 + i * 200
        BGS.draw(c, dict(ATTENTION, head=4 + 3 * math.sin(i)), ST_DAWN_BG, x=sx, y=850, scale=0.6, facing=-1)
    sc = 0.9
    dist = (lt + 2.0) * v
    for i, x0 in enumerate((1250, 1430, 1610)):
        HOOD.draw(c, hood_glide(dist / sc, 92.0, i * 0.37), ST_DAWN, x=x0 - dist, y=1000, scale=sc, facing=-1)
    dw = walk_warp(dist / sc, 80.0) * sc
    pose = walk_cycle(dw / sc, 80.0, HS, arm=9, lean=5)
    pose["head"] = 7          # head down, being led away
    SOL.draw(c, pose, ST_DAWN, x=1930 - dw, y=1004, scale=sc, facing=-1)
    c.restore()


# ==========================================================================
# registry
# ==========================================================================

class Ctx:
    def __init__(self, c, lt, t, dur, cam, shot, W, H):
        self.c, self.lt, self.t, self.dur, self.cam, self.shot, self.W, self.H = c, lt, t, dur, cam, shot, W, H



# ==========================================================================
# THE BOAT  (shots 08-22)
# Everything aboard is drawn in boat-local units; the boat group is then placed on stage
# at (bx, by) with scale S and rocked as one piece.
# ==========================================================================

CS = 0.92                    # character scale inside the boat
SOLDIER_AT = (-40.0, 6.0)    # soldier's floor point (boat-local)
ROWER_AT = (-350.0, -40.0)   # rower standing on the stern deck
BOY_BOW = (300.0, -2.0)      # boy sitting at the bow
HORIZON = 560.0

# The boat sequence uses only three shot sizes, so the people never change size between cuts.
# (boat scale; the shot camera stays at zoom 1.0 in these shots)
WIDE, MEDIUM, CLOSE = 0.62, 1.9, 3.0
MED_Y = 990.0          # boat waterline on screen in medium shots

SIT = {"root": (0, -54, 0), "torso": 6, "head": 2, "ik_leg_n": (86, -12), "ik_leg_f": (74, -12),
       "foot_n_world": 0, "foot_f_world": 0, "sword": 48, "ik_arm_n": (64, -118), "ik_arm_f": (54, -120),
       "hand_n_world": -40}
KNEEL = {"root": (14, -104, 0), "torso": 6, "head": 0, "ik_leg_n": (80, -12), "foot_n_world": 0,
         "ik_leg_f": (-80, -18), "foot_f_world": 176, "sword": 18, "ik_arm_n": (72, -128), "ik_arm_f": (40, -110),
         "hand_n_world": -30}
BOY_SIT = {"root": (0, -44, 0), "torso": -6, "head": 10, "ik_leg_n": (44, -6), "ik_leg_f": (38, -6),
           "foot_n_world": 0, "foot_f_world": 0, "ik_arm_n": (40, -70), "ik_arm_f": (34, -72)}

# --- piggyback geometry, all in the SOLDIER'S TORSO space (x forward/right, y up = negative) ---
# The boy rides BEHIND him (screen left): hips against his lower back, upper body tipped back a
# little so a sliver of fog shows between them, head beside (behind) the soldier's head.
BOY_ON_BACK = (-52.0, -30.0)                  # boy's hip point
BOY_LEAN = -16.0                              # boy's tilt relative to the soldier's torso (- = back)
BOY_HANDS = ((14.0, -126.0), (6.0, -130.0))   # near / far hand: over the shoulders, on the collarbone
BOY_FEET = ((46.0, 8.0), (40.0, 12.0))         # legs wrapped forward around his waist

def rock_at(ctx, scale=1.0, extra=0.0):
    b = ctx.shot.get("bob", True)
    o = {"rot_deg": 0.8, "y_px": 4.0, "period": 4.2}
    if isinstance(b, dict):
        o.update(b)
    if not b:
        return 0.0, 0.0
    w = 2 * math.pi * ctx.t / o["period"]
    return (o["rot_deg"] * math.sin(w + 0.9) * scale + extra, o["y_px"] * math.sin(w) * scale)


def rower_pose(t, k=0.0):
    w = 2 * math.pi * t / 4.4 + k
    return {"ik_arm_n": (56 + 24 * math.sin(w), -236 + 6 * math.cos(w)),
            "ik_arm_f": (44 + 24 * math.sin(w), -248 + 6 * math.cos(w)),
            "cloak_sway": 0.4 * math.sin(w), "body": 1.2 * math.sin(w), "hood": 2.0 + 1.0 * math.sin(w * 0.5)}, w


def draw_rower(c, t, st):
    pose, w = rower_pose(t)
    x, y = ROWER_AT
    wr = HOOD.draw(c, pose, st, x=x, y=y, scale=CS)
    hx, hy = HOOD.point(wr, "hand_n", (0, 6), 1, x, y, CS)
    bx_, by_ = -640 - 34 * math.sin(w), 70.0
    # handle sticks out a little past the hands
    dx, dy = hx - bx_, hy - by_
    L = math.hypot(dx, dy)
    draw_oar(c, hx + dx / L * 26, hy + dy / L * 26, bx_, by_, 1.0, st.near)


def sol_xy(origin=SOLDIER_AT):
    return origin[0], origin[1]


def boy_on_back(ws, sx, sy, facing=1, lean=BOY_LEAN, offset=BOY_ON_BACK, **kw):
    """Place the boy on the soldier's back. Returns (boy origin x, y, boy pose base)."""
    ox, oy = SOL.point(ws, "torso", offset, facing, sx, sy, CS)
    a = ws["torso"].a + lean
    pose = {"root": (0, 0, a), "torso": 0}
    pose.update(kw)
    return ox, oy, pose


def piggyback(c, ps, st, t, sx=None, sy=None, boy_kw=None, boy_hands=BOY_HANDS, boy_feet=BOY_FEET,
              carry=True, **_):
    """Soldier (pose ps, char space) with the boy riding on his back. 3-pass solve:
    soldier body -> boy placed on his back (hands over the shoulders, legs round the waist)
    -> soldier's hands hooked under the boy's knees.
    Returns (soldier world, boy world, boy origin, boy pose)."""
    sx, sy = (sx, sy) if sx is not None else SOLDIER_AT
    ps = dict(ps)
    ws = SOL.solve(ps)
    bkw = dict(boy_kw or {})
    ox, oy, bp = boy_on_back(ws, sx, sy, **{k: v for k, v in bkw.items() if k in ("lean", "offset")})
    for k, v in bkw.items():
        if k not in ("lean", "offset"):
            bp[k] = v
    for side, hp in zip(("n", "f"), boy_hands):
        if "ik_arm_" + side not in bp:
            bp["ik_arm_" + side] = to_char(SOL.point(ws, "torso", hp, 1, sx, sy, CS), ox, oy, CS)
    for side, fp in zip(("n", "f"), boy_feet):
        if "ik_leg_" + side not in bp:
            bp["ik_leg_" + side] = to_char(SOL.point(ws, "torso", fp, 1, sx, sy, CS), ox, oy, CS)
    bp.setdefault("foot_n_world", ws["torso"].a - 10)
    bp.setdefault("foot_f_world", ws["torso"].a - 10)
    bp.setdefault("hand_n_world", ws["torso"].a + 160)
    bp.setdefault("hand_f_world", ws["torso"].a + 160)
    wb = BOY.solve(bp)
    if carry:
        # his hands hook under the boy's knees
        for side in ("n", "f"):
            key = "ik_arm_" + side
            if key not in ps or ps.get("carry_" + side, True) is True:
                kp = BOY.point(wb, "leg_" + side + "_l", (0, 8), 1, ox, oy, CS)
                ps[key] = to_char((kp[0] - 4, kp[1] + 12), sx, sy, CS)
                ps["hand_" + side + "_world"] = -60
        ws = SOL.solve(ps)
    s_arm = {"arm_n_u", "arm_n_l", "hand_n"}
    b_near = {"arm_n_u", "arm_n_l", "hand_n", "leg_n_u", "leg_n_l", "foot_n"}
    BOY.draw(c, bp, st, x=ox, y=oy, scale=CS, world=wb, hide=b_near)
    SOL.draw(c, ps, st, x=sx, y=sy, scale=CS, world=ws, hide=s_arm)
    BOY.draw(c, bp, st, x=ox, y=oy, scale=CS, world=wb, only=b_near)
    SOL.draw(c, ps, st, x=sx, y=sy, scale=CS, world=ws, only=s_arm)
    return ws, wb, (ox, oy), bp

def boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=True, rock_scale=1.0, rock_extra=0.0,
               fg_fog=0.35, far=True, fog_front=None):
    """Fog world + boat group. actors(c, st) draws the people in boat-local coords."""
    c, cam, t = ctx.c, ctx.cam, ctx.t
    layer(c, cam, 0.12, fog_sky, HORIZON)
    if far:
        layer(c, cam, 0.25, far_shapes, HORIZON)
    layer(c, cam, 0.45, fog_bands, t, HORIZON - 120, HORIZON + 30, FOG, 0.55, 1, 6.0)
    rock, heave = rock_at(ctx, rock_scale, rock_extra)
    st = st_fog(haze)
    c.save()
    cam.apply(c)
    water_ripples(c, t, HORIZON)

    def group(c):
        c.save()
        c.translate(bx, by + heave)
        c.rotate(rock)
        c.scale(S, S)
        actors(c, st)
        draw_boat(c, 0, 0, 1.0, st.near)
        c.restore()

    if reflection:
        rp = skia.Paint(Alphaf=0.2)
        rp.setImageFilter(skia.ImageFilters.Blur(4 * ctx.W / 1920, 2 * ctx.W / 1920))
        c.saveLayer(None, rp)
        c.translate(0, 2 * (by + 10 * S))
        c.scale(1, -1)
        group(c)
        c.restore()
    group(c)
    if fog_front:
        fog_front(c)
    fog_bands(c, t * 1.4, by + 30 * S, by + 400, FOG, fg_fog, 7, 9.0)
    c.restore()


def sit_breath(t, base=SIT, **kw):
    p = dict(base)
    p["torso"] = base["torso"] + 0.8 * math.sin(t * 1.5)
    p.update(kw)
    return p


def boy_sitting(t, **kw):
    p = dict(BOY_SIT)
    p["head"] = BOY_SIT["head"] + 1.5 * math.sin(t * 0.9)
    p.update(kw)
    return p


# --- 08 wide: the boat in fog --------------------------------------------------

def shot08(ctx):
    lt = ctx.lt

    def actors(c, st):
        draw_rower(c, ctx.t, st)
        SOL.draw(c, sit_breath(ctx.t), st, x=SOLDIER_AT[0], y=SOLDIER_AT[1], scale=CS)
        BOY.draw(c, boy_sitting(ctx.t), st, x=BOY_BOW[0], y=BOY_BOW[1], scale=CS, facing=-1)

    boat_scene(ctx, lerp(720, 1020, lt / 10.0), 770, WIDE, actors, haze=0.14)


# --- 09 over his shoulder: slow reveal of the boy at the far end ----------------

def shot09(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 380, MED_Y

    def actors(c, st):
        BOY.draw(c, boy_sitting(ctx.t, head=lerp(16, -4, ramp(lt, 3.4, 4.6))), st_fog(0.28),
                 x=BOY_BOW[0], y=BOY_BOW[1], scale=CS, facing=-1)
        SOL.draw(c, sit_breath(ctx.t), st, x=SOLDIER_AT[0], y=SOLDIER_AT[1], scale=CS)

    def veil(c):
        # a fog bank in front of the bow that thins away
        a = lerp(0.95, 0.15, ramp(lt, 0.0, 3.8))
        x0 = bx + S * 300
        c.drawOval(skia.Rect(x0 - 520, by - 560, x0 + 520, by + 40), blurred(FOG["fog"], 110, a))

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.5, fg_fog=0.25, fog_front=veil)


# --- 10 he glances back at the rower, who gives nothing ------------------------

def shot10(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 1330, MED_Y

    def actors(c, st):
        draw_rower(c, ctx.t, st)
        flip = lerp(1, -1, ramp(lt, 0.9, 1.4)) if lt < 2.8 else lerp(-1, 1, ramp(lt, 2.9, 3.4))
        SOL.draw(c, sit_breath(ctx.t, flip_head=flip, head=lerp(2, -6, ramp(lt, 0.9, 1.4) * (1 - ramp(lt, 2.9, 3.4)))),
                 st, x=SOLDIER_AT[0], y=SOLDIER_AT[1], scale=CS)

    boat_scene(ctx, bx, by, S, actors, haze=0.02, reflection=False, rock_scale=0.6, fg_fog=0.2)


# --- 11 silence: the boy watches him; he looks away ----------------------------

def shot11(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 700, MED_Y

    def actors(c, st):
        flip = lerp(1, -1, ramp(lt, 1.3, 1.9))
        SOL.draw(c, sit_breath(ctx.t, flip_head=flip, head=lerp(2, 10, ramp(lt, 1.3, 2.2))), st,
                 x=SOLDIER_AT[0], y=SOLDIER_AT[1], scale=CS)
        BOY.draw(c, boy_sitting(ctx.t, head=lerp(-4, -10, ramp(lt, 0, 1.2)) + 8 * ramp(lt, 2.8, 3.6)),
                 st_fog(0.04), x=BOY_BOW[0], y=BOY_BOW[1], scale=CS, facing=-1)

    boat_scene(ctx, bx, by, S, actors, haze=0.02, reflection=False, rock_scale=0.6, fg_fog=0.2)


# --- 12 the ask: he shuffles over, tugs the sleeve, points at his back ----------

def shot12(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 700, MED_Y

    def actors(c, st):
        sp = sit_breath(ctx.t, flip_head=-1 if lt < 2.7 else 1,
                        head=lerp(10, 18, ramp(lt, 2.7, 3.4)))
        sx, sy = SOLDIER_AT
        ws = SOL.solve(sp)
        SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws)
        # boy: up from sitting, a few small steps toward him
        d, spd = trapezoid(lt, 0.9, 2.6, 170 / CS, acc=0.5)
        bxo = BOY_BOW[0] - d * CS
        byo = lerp(BOY_BOW[1], SOLDIER_AT[1] - 4, ramp(lt, 0.6, 1.6))
        crouch = stand_b(root=(0, -HB + 18, 0), torso=-8, ik_arm_n=(22, -96), ik_arm_f=(14, -98), head=-4)
        p = blend(BOY_SIT, crouch, ramp(lt, 0.0, 0.9))
        if lt > 0.9:
            p = walk_cycle(d, 26, HB - 12, rig="boy", lift=7, bob=2.0, sink=1.0, arm=6, lean=-6,
                           skirt=0, sword=0, base=crouch, w=spd)
            p.update({"ik_arm_n": (22, -96), "ik_arm_f": (14, -98)})
        # tug the sleeve (his near forearm), twice
        sleeve = SOL.point(ws, "arm_n_l", (0, 40), 1, sx, sy, CS)
        tug = 7 * max(0.0, math.sin((lt - 2.7) * 2 * math.pi / 0.45)) * ramp(lt, 2.6, 2.8) * (1 - ramp(lt, 3.6, 3.7))
        target_tug = to_char((sleeve[0] + tug, sleeve[1]), bxo, byo, CS, -1)
        # then point at his back (over his shoulder)
        back = SOL.point(ws, "torso", (-34, -196), 1, sx, sy, CS)
        target_point = to_char(back, bxo, byo, CS, -1)
        hn = p["ik_arm_n"]
        hn = lerp(hn, target_tug, ramp(lt, 2.2, 2.7))
        hn = lerp(hn, target_point, ramp(lt, 3.7, 4.3))
        p["ik_arm_n"] = hn
        p["head"] = lerp(p.get("head", 0), -14, ramp(lt, 2.4, 3.0))
        BOY.draw(c, p, st_fog(0.03), x=bxo, y=byo, scale=CS, facing=-1)

    boat_scene(ctx, bx, by, S, actors, haze=0.02, reflection=False, rock_scale=0.6, fg_fog=0.2)


# --- 13 he kneels -----------------------------------------------------------------

KNEEL_TRACK = Track([
    (0.0, SIT),
    (0.9, dict(SIT, torso=24, root=(10, -58, 0), head=10)),
    (2.1, {"root": (22, -118, 0), "torso": 22, "ik_leg_n": (86, -12), "ik_leg_f": (-30, -14),
           "foot_f_world": 90, "ik_arm_n": (84, -120), "ik_arm_f": (60, -130), "head": 8}),
    (3.1, dict(KNEEL, head=6)),
    (4.2, dict(KNEEL, head=4)),
])


def shot13(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 900, MED_Y

    def actors(c, st):
        bp = stand_b(head=-10 + 6 * ramp(lt, 1.5, 3.0), ik_arm_n=(6, -96), ik_arm_f=(-2, -98))
        BOY.draw(c, bp, st_fog(0.03), x=170, y=SOLDIER_AT[1] - 4, scale=CS, facing=-1)
        SOL.draw(c, KNEEL_TRACK.at(lt), st, x=SOLDIER_AT[0], y=SOLDIER_AT[1], scale=CS)

    boat_scene(ctx, bx, by, S, actors, haze=0.02, reflection=False, rock_scale=0.5, fg_fog=0.18)


# --- 14 the helmet comes off -------------------------------------------------------

def shot14(ctx):
    lt = ctx.lt
    S = CLOSE
    bx, by = 860, 1100

    def actors(c, st):
        sx, sy = SOLDIER_AT
        slump = ramp(lt, 4.7, 6.0)
        base = dict(KNEEL, torso=6 + 7 * slump + 0.7 * math.sin(lt * 1.4), root=(14, -104 + 5 * slump, 0),
                    head=lerp(0, 9, slump))
        base["head"] += lerp(0, 10, ramp(lt, 2.0, 2.6)) * (1 - ramp(lt, 2.8, 3.6))   # bows as it comes free
        ws0 = SOL.solve(base)
        hx_, hy_ = ws0["head"].x, ws0["head"].y
        ha = ws0["head"].a
        on = (hx_, hy_, ha)
        lifted = (hx_ + 16, hy_ - 62, ha - 10)
        carried = (104, -176, 4)
        rest = (132, -36, 0)
        a1, a2, a3 = ramp(lt, 2.0, 3.6), ramp(lt, 3.6, 4.5), ramp(lt, 4.5, 5.1)
        hp = lerp(lerp(lerp(on, lifted, a1), carried, a2), rest, a3)
        free = lt >= 2.0
        pose = dict(base)
        pose["helmet"] = "off" if free else "on"
        grip = ramp(lt, 1.0, 2.0) * (1 - ramp(lt, 5.1, 5.7))
        cx_, cy_ = SOL.point(ws0, "head", (0, -40)) if not free else (hp[0], hp[1] - 40)
        if lt < 2.0:
            cx_, cy_ = hx_ + 0, hy_ - 40
        pose["ik_arm_n"] = lerp(KNEEL["ik_arm_n"], (cx_ + 26, cy_ + 6), grip)
        pose["ik_arm_f"] = lerp(KNEEL["ik_arm_f"], (cx_ - 22, cy_ + 2), grip)
        pose["hand_n_world"] = lerp(-30, -150, grip)
        pose["hand_f_world"] = lerp(0, 150, grip)
        ws = SOL.solve(pose)
        bpose = stand_b(head=-12 + 3 * math.sin(lt * 0.8), ik_arm_n=(6, -96), ik_arm_f=(-2, -98), torso=-3)
        BOY.draw(c, bpose, st_fog(0.05), x=200, y=sy - 4, scale=CS, facing=-1)
        arm = {"arm_n_u", "arm_n_l", "hand_n"}
        SOL.draw(c, pose, st, x=sx, y=sy, scale=CS, world=ws, hide=arm)
        if free:
            c.save()
            c.translate(sx + hp[0] * CS, sy + hp[1] * CS)
            c.rotate(hp[2])
            c.scale(CS, CS)
            st.for_depth("mid").draw(c, SOL.helm)
            c.restore()
        SOL.draw(c, pose, st, x=sx, y=sy, scale=CS, world=ws, only=arm)

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.3, fg_fog=0.15, far=False)


# --- 15 first try: he slips, the boat rocks ----------------------------------------

BOY_BEHIND = (-205.0, 2.0)     # boy's floor point when standing behind the kneeling soldier


def shot15(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 1000, MED_Y
    slip_t = 2.5
    extra = 0.0
    if lt > slip_t:
        u = lt - slip_t
        extra = 2.2 * math.exp(-u / 0.9) * math.sin(2 * math.pi * u / 1.3)

    def actors(c, st):
        sx, sy = SOLDIER_AT
        sp = dict(KNEEL, torso=6 + 4 * ramp(lt, 1.6, 2.0) * (1 - ramp(lt, 2.5, 3.0)))
        sp["flip_head"] = lerp(1, -1, ramp(lt, 3.0, 3.5))
        sp["head"] = lerp(0, 8, ramp(lt, 3.0, 3.5))
        ws = SOL.solve(sp)
        # boy: steps in, reaches for his shoulders, hops, hangs a moment, slides off and sits down hard
        shoulder = to_char(SOL.point(ws, "torso", (-8, -112), 1, sx, sy, CS), BOY_BEHIND[0], BOY_BEHIND[1], CS)
        d, spd = trapezoid(lt, 0.0, 1.0, 40 / CS, acc=0.4)
        ox = BOY_BEHIND[0] + d * CS
        base = stand_b(ik_arm_n=(10, -96), ik_arm_f=(2, -98))
        p = walk_cycle(d, 22, HB, rig="boy", lift=6, bob=2.0, sink=1.5, arm=8, lean=2,
                       skirt=0, sword=0, base=base, w=spd)
        reach = ramp(lt, 0.6, 1.2)
        p["ik_arm_n"] = lerp(p.get("ik_arm_n", base["ik_arm_n"]), (shoulder[0] - d, shoulder[1]), reach)
        p["ik_arm_f"] = lerp(p.get("ik_arm_f", base["ik_arm_f"]), (shoulder[0] - d - 6, shoulder[1] - 4), reach)
        crouch = ramp(lt, 1.2, 1.6) * (1 - ramp(lt, 1.6, 1.8))
        hop = ramp(lt, 1.6, 1.95, "out") * (1 - ramp(lt, 2.1, 2.55, "in"))
        p["root"] = (p["root"][0] + 14 * hop, p["root"][1] + 16 * crouch - 70 * hop, 0)
        p["ik_leg_n"] = lerp(p["ik_leg_n"], (18, -40), hop)
        p["ik_leg_f"] = lerp(p["ik_leg_f"], (8, -30), hop)
        p["torso"] = 10 * hop
        # bump: sits down on the floor
        fall = ramp(lt, 2.5, 2.75, "in")
        sit = {"root": (-10, -34, 0), "torso": -14, "ik_leg_n": (34, -6), "ik_leg_f": (28, -6),
               "ik_arm_n": (-26, -20), "ik_arm_f": (-30, -18), "head": 6, "foot_n_world": 0, "foot_f_world": 0}
        p = blend(p, sit, fall)
        up = ramp(lt, 4.0, 5.0)
        p = blend(p, dict(sit, root=(-6, -58, 0), torso=6, ik_arm_n=(20, -40), head=-6), up)
        BOY.draw(c, p, st_fog(0.02), x=ox, y=BOY_BEHIND[1], scale=CS)
        SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws)

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.5, rock_extra=extra,
               fg_fog=0.18)


# --- 16 he places the boy's arms: "hold here" ---------------------------------------

def shot16(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 1000, MED_Y

    def actors(c, st):
        sx, sy = SOLDIER_AT
        sp = dict(KNEEL, torso=6 + 0.6 * math.sin(lt * 1.5))
        sp["head"] = 4
        reach = ramp(lt, 0.5, 1.4)          # his hands go up, over his shoulders, behind
        draw = ramp(lt, 1.7, 2.9)           # bring the boy's arms forward over the shoulders
        tap = 6 * max(0.0, math.sin((lt - 3.0) * 2 * math.pi / 0.5)) * ramp(lt, 2.95, 3.05) * (1 - ramp(lt, 3.9, 4.0))
        behind_n, behind_f = (-14, -256), (-20, -262)
        front_n, front_f = (54, -206), (46, -210)
        sp["ik_arm_n"] = lerp(lerp(KNEEL["ik_arm_n"], behind_n, reach), front_n, draw)
        sp["ik_arm_f"] = lerp(lerp(KNEEL["ik_arm_f"], behind_f, reach), front_f, draw)
        sp["ik_arm_n"] = (sp["ik_arm_n"][0], sp["ik_arm_n"][1] - tap)
        sp["hand_n_world"] = lerp(-30, -110, reach)
        sp["hand_f_world"] = lerp(0, -110, reach)
        ws = SOL.solve(sp)
        # boy: steps close behind him, lifts his arms, leans in as they are drawn over
        ox = lerp(BOY_BEHIND[0] + 20, BOY_BEHIND[0] + 70, ramp(lt, 1.4, 2.9))
        oy = BOY_BEHIND[1]
        hn = to_char(SOL.point(ws, "hand_n", (0, 4), 1, sx, sy, CS), ox, oy, CS)
        hf = to_char(SOL.point(ws, "hand_f", (0, 4), 1, sx, sy, CS), ox, oy, CS)
        bp = stand_b(head=lerp(-8, 6, draw), torso=lerp(0, 22, draw), root=(0, -HB + lerp(0, -6, draw), 0))
        grab = ramp(lt, 1.0, 1.6)
        bp["ik_arm_n"] = lerp((10, -96), hn, grab)
        bp["ik_arm_f"] = lerp((2, -98), hf, grab)
        wb = BOY.solve(bp)
        arm_b = {"arm_n_u", "arm_n_l", "hand_n"}
        arm_s = {"arm_n_u", "arm_n_l", "hand_n"}
        BOY.draw(c, bp, st_fog(0.02), x=ox, y=oy, scale=CS, world=wb, hide=arm_b)
        SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws, hide=arm_s)
        if draw > 0.5:
            BOY.draw(c, bp, st_fog(0.02), x=ox, y=oy, scale=CS, world=wb, only=arm_b)
            SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws, only=arm_s)
        else:
            SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws, only=arm_s)
            BOY.draw(c, bp, st_fog(0.02), x=ox, y=oy, scale=CS, world=wb, only=arm_b)

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.4, fg_fog=0.15, far=False)


# --- 17 he taps his sides: "legs here" ------------------------------------------------

def held_arms_pose(lt):
    """Boy leaning on his back, arms over his shoulders (end of shot 16)."""
    return dict(KNEEL, torso=6 + 0.6 * math.sin(lt * 1.5), head=4)


def shot17(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 1000, MED_Y

    def actors(c, st):
        sx, sy = SOLDIER_AT
        sp = held_arms_pose(lt)
        # his hands come off the boy's, go to his own sides and pat twice
        go = ramp(lt, 0.4, 1.1)
        side_n, side_f = (6, -118), (-2, -122)
        pat = 9 * max(0.0, math.sin((lt - 1.3) * 2 * math.pi / 0.55)) * ramp(lt, 1.25, 1.35) * (1 - ramp(lt, 2.35, 2.45))
        sp["ik_arm_n"] = lerp((54, -206), (side_n[0] + pat, side_n[1]), go)
        sp["ik_arm_f"] = lerp((46, -210), (side_f[0] + pat * 0.8, side_f[1]), go)
        sp["hand_n_world"] = lerp(-110, 20, go)
        sp["head"] = lerp(4, -10, ramp(lt, 2.4, 3.0))        # half-turns his head toward the boy
        sp["flip_head"] = lerp(1, -1, ramp(lt, 2.4, 3.0)) if lt < 3.6 else lerp(-1, 1, ramp(lt, 3.6, 4.0))
        ws = SOL.solve(sp)
        ox, oy = BOY_BEHIND[0] + 70, BOY_BEHIND[1]
        nod = 9 * max(0.0, math.sin((lt - 2.6) * 2 * math.pi / 0.5)) * ramp(lt, 2.55, 2.65) * (1 - ramp(lt, 3.55, 3.65))
        bp = stand_b(head=6 + nod, torso=22, root=(0, -HB - 6, 0))
        # arms stay resting over his shoulders
        bp["ik_arm_n"] = to_char(SOL.point(ws, "torso", (40, -110), 1, sx, sy, CS), ox, oy, CS)
        bp["ik_arm_f"] = to_char(SOL.point(ws, "torso", (34, -114), 1, sx, sy, CS), ox, oy, CS)
        knee = ramp(lt, 3.2, 3.9)
        bp["ik_leg_n"] = lerp((4, -6), (26, -30), knee)
        wb = BOY.solve(bp)
        arm = {"arm_n_u", "arm_n_l", "hand_n"}
        BOY.draw(c, bp, st_fog(0.02), x=ox, y=oy, scale=CS, world=wb, hide=arm)
        SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws, hide=arm)
        BOY.draw(c, bp, st_fog(0.02), x=ox, y=oy, scale=CS, world=wb, only=arm)
        SOL.draw(c, sp, st, x=sx, y=sy, scale=CS, world=ws, only=arm)

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.4, fg_fog=0.15, far=False)


# --- 18 second try: he clings too tight; the soldier gently loosens his grip -----------

def shot18(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 1000, MED_Y
    settle = ramp(lt, 2.4, 3.6)

    def actors(c, st):
        wob = (1 - settle) * 3.2 * math.sin(2 * math.pi * lt / 1.5)
        sp = dict(KNEEL, torso=10 - 4 * settle + wob, head=lerp(12, 2, settle), root=(14, -104, wob * 0.5))
        # the boy's arms: locked round his throat, then eased down onto the collarbone
        tight = ((26.0, -150.0), (20.0, -154.0))
        hands = (lerp(tight[0], BOY_HANDS[0], settle), lerp(tight[1], BOY_HANDS[1], settle))
        # his near hand comes up to the boy's forearm and guides it down, then back under the knee
        guide = ramp(lt, 1.4, 2.3) * (1 - ramp(lt, 3.5, 4.0))
        sp["carry_n"] = guide < 0.02
        if guide >= 0.02:
            under = (-10, -100)
            sp["ik_arm_n"] = lerp(under, (lerp(52, 40, settle), lerp(-212, -196, settle)), guide)
            sp["hand_n_world"] = lerp(-60, -170, guide)
        piggyback(c, sp, st, lt, boy_kw={"head": lerp(18, 6, settle), "lean": lerp(-6, BOY_LEAN, settle),
                                         "offset": (BOY_ON_BACK[0] + 6 * (1 - settle), BOY_ON_BACK[1] - 8 * (1 - settle))},
                  boy_hands=hands)

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.5, fg_fog=0.15, far=False)


# --- 19 third try: he's up. The soldier stands, slowly. ----------------------------------

STAND_CARRY = {"root": (34, -190, 0), "torso": 12, "head": -2, "ik_leg_n": (80, -12), "ik_leg_f": (16, -12),
               "foot_n_world": 0, "foot_f_world": 0, "sword": 10}

RISE = Track([
    (0.0, dict(KNEEL, torso=8)),
    (1.0, dict(KNEEL, torso=8)),
    (2.0, dict(KNEEL, torso=24, root=(22, -102, 0), ik_leg_f=(-76, -30), foot_f_world=70, head=-8)),
    (3.4, {"root": (30, -160, 0), "torso": 20, "ik_leg_n": (80, -12), "ik_leg_f": (-52, -12),
           "foot_f_world": 0, "head": -6, "sword": 14}),
    (4.4, dict(STAND_CARRY, root=(34, -184, 0), torso=15, ik_leg_f=(16, -12))),
    (4.0, {"ik_leg_f": (-20, -30)}),
    (5.1, dict(STAND_CARRY, root=(34, -192, 0), torso=12)),
    (6.2, dict(STAND_CARRY, torso=11)),
], )


def shot19(ctx):
    lt = ctx.lt
    S = MEDIUM
    bx, by = 1000, MED_Y

    def actors(c, st):
        sp = RISE.at(lt)
        sp["torso"] += 0.5 * math.sin(lt * 1.5)
        jostle = 4 * math.sin(lt * 3.0) * ramp(lt, 2.0, 2.4) * (1 - ramp(lt, 4.6, 5.4))
        piggyback(c, sp, st, lt, boy_kw={"head": 6 + jostle})

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.5, fg_fog=0.15, far=False)


# --- 20 the line: the boy's chin on his shoulder -----------------------------------------

def stand_carry_pose(t):
    p = dict(STAND_CARRY)
    p["torso"] = STAND_CARRY["torso"] - 1 + 0.6 * math.sin(t * 1.4)
    return p


def close_on_heads(sp, cx=960.0, cy=470.0):
    """Boat placement (bx, by) for the CLOSE piggyback framing: centre between the two heads."""
    ws = SOL.solve(sp)
    hx, hy = SOL.point(ws, "torso", (-30, -150))
    return cx - CLOSE * (SOLDIER_AT[0] + hx * CS), cy - CLOSE * (SOLDIER_AT[1] + hy * CS)


def shot20(ctx):
    lt = ctx.lt
    sp = stand_carry_pose(lt)
    sp["helmet"] = "off"
    sp["head"] = -4 + lerp(0, -5, ramp(lt, 7.4, 8.8))       # leans his head a little toward the boy
    S = CLOSE
    bx, by = close_on_heads(dict(sp, torso=STAND_CARRY["torso"], head=-4))
    speak = ramp(lt, 2.0, 2.3) * (1 - ramp(lt, 6.6, 7.0))

    def actors(c, st):
        nestle = lerp(2, 8, ramp(lt, 0.6, 2.0))
        talk = 1.6 * math.sin(lt * 7.0) * math.sin(lt * 2.3) * speak
        piggyback(c, sp, st, lt, boy_kw={"head": nestle + talk})

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.15, fg_fog=0.1, far=False)


# --- 21 the pendant slips out and swings against his back. He never sees it. ------------

PENDANT_PIVOT = (16, -68)     # boy's collar (boy torso space)
PENDANT_REST = -12.0          # rests tipped against the soldier's back (- = toward the soldier)


def pendant_angle(pd, lt):
    from_angle = pd.get("start_angle", -30)
    rel = pd.get("release_at", 0.6)
    tau = lt - rel
    out = ramp(lt, 0.25, 0.6)
    if tau < 0:
        return PENDANT_REST + from_angle * out, tau
    dec = pd.get("decay", 1.9)
    ang = from_angle * math.exp(-tau / dec) * math.cos(2 * math.pi * tau / pd.get("period", 1.25))
    ang += pd.get("settle_sway_deg", 2.2) * math.sin(2 * math.pi * tau / pd.get("settle_period", 3.2)) \
        * (1 - math.exp(-tau / dec))
    # it can't swing into his back: squash the swing on the soldier's side
    if ang < 0:
        ang *= 0.35
    return PENDANT_REST + ang, tau


def shot21(ctx):
    lt = ctx.lt
    pd = ctx.shot.get("pendant", {})
    sp0 = stand_carry_pose(0.0)
    sp0["helmet"] = "off"
    sp0["head"] = -4
    S = CLOSE
    bx, by = close_on_heads(dict(sp0, torso=STAND_CARRY["torso"]))

    def actors(c, st):
        sp = stand_carry_pose(lt)
        sp["helmet"] = "off"
        sp["head"] = -4
        ws, wb, (ox, oy), bp = piggyback(c, sp, st, lt, boy_kw={"head": 6})
        out = ramp(lt, 0.25, 0.6)
        if out <= 0:
            return
        px, py = BOY.point(wb, "torso", PENDANT_PIVOT, 1, ox, oy, CS)
        ang, tau = pendant_angle(pd, lt)
        speed = abs(math.sin(2 * math.pi * max(tau, 0) / pd.get("period", 1.25)))
        g = clamp(0.45 + 0.45 * speed * math.exp(-max(tau, 0) / 3.0) + 0.15 * math.sin(lt * 1.7), 0, 1)
        k = pd.get("scale", 1.25)
        draw_pendant(c, px, py, ang, scale=CS * k, glint=g * out, cord_len=lerp(6, 26, out))

    boat_scene(ctx, bx, by, S, actors, haze=0.0, reflection=False, rock_scale=0.15, fg_fog=0.1, far=False)


# --- 22 into the mist -----------------------------------------------------------------------

def shot22(ctx):
    lt = ctx.lt
    u = lt / 12.0
    S = lerp(WIDE, 0.34, ease(u, "sine"))           # starts at the wide size, then recedes
    bx = lerp(900, 1240, u)
    by = lerp(770, 690, ease(u, "sine"))

    def actors(c, st):
        draw_rower(c, ctx.t, st)
        sp = stand_carry_pose(ctx.t)
        sp["helmet"] = "off"
        ws, wb, (ox, oy), bp = piggyback(c, sp, st, lt, boy_kw={"head": 6})
        px, py = BOY.point(wb, "torso", PENDANT_PIVOT, 1, ox, oy, CS)
        draw_pendant(c, px, py, PENDANT_REST + 2.0 * math.sin(lt * 2.0), scale=CS * 1.25,
                     glint=0.7 * (1 - ramp(lt, 7.0, 10.5)), cord_len=26)

    boat_scene(ctx, bx, by, S, actors, haze=lerp(0.12, 0.7, ramp(lt, 2.0, 11.0)), reflection=True,
               rock_scale=0.8, fg_fog=0.3)
