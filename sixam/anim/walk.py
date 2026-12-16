"""Walk cycle built from the classic key poses: contact, down, passing, up.

Everything is driven by the distance walked (not by time), and each planted foot is
computed in WORLD space from where it landed, so feet never slide. Use walk_warp() on
the distance first: it puts a small hesitation (weight settling) after every landing.

Coordinates are character space: x forward, y down (negative = up), origin on the floor
under the hips. Angles in degrees; positive limb angle swings a limb backward.
"""
import math

from .core import lerp, ease, clamp


# foot geometry per rig: ankle height above the ground, heel and toe ground points
# (in foot-local coordinates, ankle = origin)
FEET = {
    "soldier": {"ank": 12.0, "heel": (-12.0, 12.0), "toe": (40.0, 12.0)},
    "boy": {"ank": 6.0, "heel": (-8.0, 6.0), "toe": (19.0, 6.0)},
}

STANCE = 0.62          # fraction of a full cycle a foot spends on the ground


def _rot(x, y, a):
    r = math.radians(a)
    c, s = math.cos(r), math.sin(r)
    return x * c - y * s, x * s + y * c


def _ankle_from_pivot(pivot_world, pivot_local, angle):
    """Foot rotated by angle about a ground pivot: where does the ankle end up?"""
    dx, dy = _rot(pivot_local[0], pivot_local[1], angle)
    return pivot_world[0] - dx, pivot_world[1] - dy


def _hash(k, salt=0.0):
    v = math.sin(k * 12.9898 + salt * 78.233) * 43758.5453
    return v - math.floor(v)          # 0..1


def _step_noise(u, salt):
    """Smooth per-step random value in -1..1 (changes a little on every step)."""
    k = math.floor(u)
    f = u - k
    f = f * f * (3 - 2 * f)
    return lerp(_hash(k, salt), _hash(k + 1, salt), f) * 2 - 1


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


def walk_warp(d, L, pause=0.16):
    """Distance -> distance with a slight slowdown just after each landing ('weight on the
    landing'). Speed factor is 1 - pause*cos(...): slowest at 12% into each step."""
    w = 2 * math.pi / L
    return d - pause / w * (math.sin(w * d - 0.75) - math.sin(-0.75))


def _height_curve(u):
    """Hip height offset over one step (u 0..1, contact at 0). Keys: contact -> down (low,
    just after landing) -> passing (high) -> back to contact. Returns -1 (lowest) .. 1 (highest)."""
    keys = [(0.0, 0.75), (0.15, -1.0), (0.5, 1.0), (0.8, 0.9), (1.0, 0.75)]
    for (u0, v0), (u1, v1) in zip(keys, keys[1:]):
        if u0 <= u <= u1:
            f = (u - u0) / (u1 - u0)
            return lerp(v0, v1, 0.5 - 0.5 * math.cos(math.pi * f))
    return keys[-1][1]


def _foot(u, u_off, L, F, lift, strike=-18.0, roll=32.0):
    """Ankle target (char space x,y) and foot world angle for one foot. u = steps walked."""
    q = (u - u_off) / 2.0
    m = math.floor(q)
    p = q - m                                       # this foot's own cycle phase, 0 = heel strike
    heel_l, toe_l = F["heel"], F["toe"]
    foot_len = toe_l[0] - heel_l[0]

    def landing(mm):                                # heel position (world x) for landing mm
        return (2 * mm + u_off) * L + 0.5 * L + heel_l[0] * 0.5

    body = u * L                                    # body world x (in warped units)
    if p < STANCE:
        hx = landing(m)
        if p < 0.08:                                # heel strike: toe comes down, foot pivots on heel
            a = lerp(strike, 0.0, ease(p / 0.08, "out"))
            ax, ay = _ankle_from_pivot((hx, 0.0), heel_l, a)
        elif p < STANCE - 0.2:                      # flat, carrying the weight
            a = 0.0
            ax, ay = _ankle_from_pivot((hx, 0.0), heel_l, a)
        else:                                       # heel lifts, foot rolls over the toe
            f = (p - (STANCE - 0.2)) / 0.2
            a = roll * ease(f, "in")
            ax, ay = _ankle_from_pivot((hx + foot_len, 0.0), toe_l, a)
        return (ax - body, ay), a
    # swing: from toe-off to the next heel strike
    s = (p - STANCE) / (1.0 - STANCE)
    hx0, hx1 = landing(m), landing(m + 1)
    a0x, a0y = _ankle_from_pivot((hx0 + foot_len, 0.0), toe_l, roll)
    a1x, a1y = _ankle_from_pivot((hx1, 0.0), heel_l, strike)
    e = 1 - (1 - s) ** 2.2                          # foot travels fast early: it's under the hips at passing
    e = lerp(e, ease(s, "sine"), 0.25)
    ax = lerp(a0x, a1x, e)
    # foot lifts early (knee bends as it passes), then reaches forward and drops onto the heel
    ay = lerp(a0y, a1y, s) - lift * math.sin(math.pi * clamp(s, 0, 1) ** 0.75)
    # toe trails just after toe-off, levels off mid-swing, heel leads into the strike
    a = lerp(roll, 0.0, ease(clamp(s / 0.45, 0, 1), "out"))
    a = lerp(a, strike, ease(clamp((s - 0.55) / 0.45, 0, 1), "in"))
    return (ax - body, ay), a


def walk_cycle(dist, L, H, rig="soldier", lift=None, bob=4.5, sink=3.0, arm=12.0, lean=4.0,
               counter=1.6, skirt=3.0, sword=5.0, variation=1.0, base=None, w=1.0):
    """Pose for a walk at `dist` walked (already warped, see walk_warp), step length L.

    H = the rig's hip height (standing). sink = how much lower than standing the hips ride
    (so knees stay soft); bob = up/down range. Returns a pose dict.
    """
    F = FEET[rig]
    lift = F["ank"] * 1.2 + L * 0.1 if lift is None else lift
    u = dist / L
    step = u - math.floor(u)
    var = variation
    nb = 1.0 + 0.12 * var * _step_noise(u, 1.0)      # a little different on every step
    na = 1.0 + 0.10 * var * _step_noise(u, 2.0)
    nh = 0.8 * var * _step_noise(u * 0.5, 3.0)

    (fnx, fny), an = _foot(u, 0.0, L, F, lift)
    (ffx, ffy), af = _foot(u, 1.0, L, F, lift)
    y = -(H - sink) - bob * nb * _height_curve(step)

    th = 2 * math.pi * (u / 2.0)                    # 0 = near heel strike
    hip_rot = counter * math.sin(th)                # pelvis turns with the near leg...
    p = {
        "root": (0.0, y, hip_rot),
        "torso": lean - hip_rot * 2.0,              # ...shoulders turn against it
        "head": -lean * 0.7 - 0.6 * _height_curve(step) + nh,
        "ik_leg_n": (fnx, fny), "ik_leg_f": (ffx, ffy),
        "foot_n_world": an, "foot_f_world": af,
    }
    # arms swing opposite the legs; the forearm follows a beat later (overlap)
    A = arm * na
    lag = 0.75
    up_n = A * math.cos(th)                          # near leg forward -> near arm back
    up_f = -A * math.cos(th)
    fore_n = A * 1.15 * math.cos(th - lag)
    fore_f = -A * 1.15 * math.cos(th - lag)
    p["arm_n_u"] = up_n - 2 - (lean - hip_rot * 2.0)
    p["arm_f_u"] = up_f + 3 - (lean - hip_rot * 2.0)
    p["arm_n_l"] = (fore_n - up_n) - 14 - 7 * max(0.0, -math.cos(th))
    p["arm_f_l"] = (fore_f - up_f) - 14 - 7 * max(0.0, math.cos(th))
    # secondary: plate skirt and scabbard swing a beat behind the hips, with a little bounce
    p["skirt"] = skirt * math.sin(th - 1.1) + 0.8 * skirt * math.sin(4 * math.pi * step - 1.6)
    p["sword"] = sword * math.sin(th - 1.5) + 0.5 * sword * math.sin(4 * math.pi * step - 2.0) + 4
    if base is not None and w < 1:
        return blend(base, p, w)
    return p


def hood_glide(dist, L=64.0, k=0.0, bob=1.4):
    """Hooded figures: slow, smooth glide. The body barely rises; the hem sways each step and
    the toe of the leading foot just shows at the hem."""
    u = dist / L + k
    step = u - math.floor(u)
    th = 2 * math.pi * (u / 2.0)
    lift = 0.5 - 0.5 * math.cos(2 * math.pi * (step - 0.1))
    return {
        "walk": 1.0,
        "hem_phase": th * 1.0,
        "cloak_sway": 0.45 + 0.18 * math.sin(th - 1.2) + 0.05 * _step_noise(u, 4.0),
        "body": 1.4 + 0.5 * math.sin(2 * th - 0.8),
        "hood": 1.0 + 0.8 * math.sin(2 * th - 1.6),
        "root": (0, -bob * lift, 0),
        "toe_n": max(0.0, math.cos(th)) ** 2,         # how far each toe peeks out (0..1)
        "toe_f": max(0.0, -math.cos(th)) ** 2,
        "arm_n_u": -2 + 2.5 * math.sin(th + 2.6), "arm_f_u": 6 - 2.5 * math.sin(th + 2.6),
    }
