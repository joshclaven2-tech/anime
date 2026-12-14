"""
Core drawing + rigging helpers for the Carry silhouette animation.

Conventions
-----------
* Coordinates are y-down (skia). Characters face +x (right) by default; flip with facing=-1.
* A character's origin is the ground point under its hips (y=0 is the ground).
* Every bone has a local frame aligned with its parent at rest. Limb shapes extend along +y
  (down) from the pivot; the torso/head extend along -y (up).
* Angles are degrees, clockwise-positive on screen (skia convention). For a right-facing
  character a NEGATIVE limb angle swings the limb forward.
"""

import math

import numpy as np
import skia


# --------------------------------------------------------------------------
# colour + paint
# --------------------------------------------------------------------------

def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def c4(rgb, a=1.0):
    return skia.Color4f(rgb[0], rgb[1], rgb[2], a)


def fill(rgb, a=1.0):
    p = skia.Paint(AntiAlias=True)
    p.setColor4f(c4(rgb, a))
    return p


def stroke(rgb, width, a=1.0, cap=skia.Paint.kRound_Cap):
    p = fill(rgb, a)
    p.setStyle(skia.Paint.kStroke_Style)
    p.setStrokeWidth(width)
    p.setStrokeCap(cap)
    p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def blurred(rgb, sigma, a=1.0):
    p = fill(rgb, a)
    if sigma > 0:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, sigma))
    return p


def linear_gradient(p0, p1, stops):
    """stops: list of (pos 0..1, rgb, alpha)."""
    p = skia.Paint(AntiAlias=True)
    cols = [skia.Color4f(c[0], c[1], c[2], a).toColor() for _, c, a in stops]
    pos = [s for s, _, _ in stops]
    p.setShader(skia.GradientShader.MakeLinear([skia.Point(*p0), skia.Point(*p1)], cols, pos))
    return p


def radial_gradient(center, radius, stops):
    p = skia.Paint(AntiAlias=True)
    cols = [skia.Color4f(c[0], c[1], c[2], a).toColor() for _, c, a in stops]
    pos = [s for s, _, _ in stops]
    p.setShader(skia.GradientShader.MakeRadial(skia.Point(*center), radius, cols, pos))
    return p


def new_surface(w, h):
    info = skia.ImageInfo.Make(int(w), int(h), skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    return skia.Surface.MakeRaster(info)


def surface_to_array(surface):
    """RGBA uint8 HxWx4 (premultiplied; opaque frames are unaffected)."""
    return surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)


# --------------------------------------------------------------------------
# path helpers
# --------------------------------------------------------------------------

def poly(points, close=True, smooth=0.0):
    """Polygon path. smooth>0 rounds corners with quadratic curves (0..0.5 of each edge)."""
    p = skia.Path()
    n = len(points)
    if smooth <= 0 or n < 3:
        p.moveTo(*points[0])
        for q in points[1:]:
            p.lineTo(*q)
    else:
        def lerp(a, b, t):
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        rng = range(n) if close else range(1, n - 1)
        first = True
        if not close:
            p.moveTo(*points[0])
            first = False
        for i in rng:
            a, b, c = points[i - 1], points[i], points[(i + 1) % n]
            s = lerp(b, a, smooth)
            e = lerp(b, c, smooth)
            if first:
                p.moveTo(*s)
                first = False
            else:
                p.lineTo(*s)
            p.quadTo(b[0], b[1], e[0], e[1])
        if not close:
            p.lineTo(*points[-1])
    if close:
        p.close()
    return p


def capsule(length, w0, w1, x0=0.0, extend0=None, extend1=None):
    """Tapered limb from (x0,0) down to (x0,length) with round ends of width w0 / w1."""
    r0, r1 = w0 / 2.0, w1 / 2.0
    p = skia.Path()
    p.addCircle(x0, 0, r0)
    p.addCircle(x0, length, r1)
    body = poly([(x0 - r0, 0), (x0 + r0, 0), (x0 + r1, length), (x0 - r1, length)])
    return union(p, body)


def union(*paths):
    out = paths[0]
    for q in paths[1:]:
        out = skia.Op(out, q, skia.PathOp.kUnion_PathOp)
    return out


def difference(a, b):
    return skia.Op(a, b, skia.PathOp.kDifference_PathOp)


def ellipse(cx, cy, rx, ry):
    p = skia.Path()
    p.addOval(skia.Rect(cx - rx, cy - ry, cx + rx, cy + ry))
    return p


def circle(cx, cy, r):
    p = skia.Path()
    p.addCircle(cx, cy, r)
    return p


def rrect(l, t, r, b, rad):
    p = skia.Path()
    p.addRRect(skia.RRect.MakeRectXY(skia.Rect(l, t, r, b), rad, rad))
    return p


def transformed(path, tx=0.0, ty=0.0, rot=0.0, sx=1.0, sy=None):
    m = skia.Matrix()
    m.setTranslate(tx, ty)
    m.preRotate(rot)
    m.preScale(sx, sx if sy is None else sy)
    out = skia.Path(path)
    out.transform(m)
    return out


# --------------------------------------------------------------------------
# easing + interpolation
# --------------------------------------------------------------------------

def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def ease(p, kind="sine"):
    p = clamp(p)
    if kind == "linear":
        return p
    if kind == "in":        # slow start
        return 1 - math.cos(p * math.pi / 2)
    if kind == "out":       # slow end
        return math.sin(p * math.pi / 2)
    if kind == "cubic":
        return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
    if kind == "hold":
        return 0.0
    return 0.5 - 0.5 * math.cos(math.pi * p)


def lerp(a, b, t):
    if isinstance(a, (tuple, list)):
        return tuple(lerp(x, y, t) for x, y in zip(a, b))
    return a + (b - a) * t


def ramp(t, t0, t1, kind="sine"):
    if t1 <= t0:
        return 1.0 if t >= t0 else 0.0
    return ease((t - t0) / (t1 - t0), kind)


class Track:
    """Keyframed values. keys: list of (time, value_dict[, ease]). Each channel interpolates
    between the nearest keys that define it, so a key only needs the channels that change."""

    def __init__(self, keys):
        self.keys = sorted([(k[0], k[1], k[2] if len(k) > 2 else "sine") for k in keys], key=lambda k: k[0])
        self.channels = {}
        for t, d, e in self.keys:
            for ch, v in d.items():
                self.channels.setdefault(ch, []).append((t, v, e))

    def at(self, t):
        out = {}
        for ch, ks in self.channels.items():
            if t <= ks[0][0]:
                out[ch] = ks[0][1]
                continue
            if t >= ks[-1][0]:
                out[ch] = ks[-1][1]
                continue
            for (t0, v0, _), (t1, v1, e1) in zip(ks, ks[1:]):
                if t0 <= t <= t1:
                    if isinstance(v0, (str, bool)) or v0 is None or v1 is None:
                        out[ch] = v0 if t < t1 else v1
                    else:
                        out[ch] = lerp(v0, v1, ease((t - t0) / max(1e-9, t1 - t0), e1))
                    break
        return out


# --------------------------------------------------------------------------
# rig
# --------------------------------------------------------------------------

class Bone:
    def __init__(self, name, parent, offset=(0.0, 0.0), length=0.0, rest=0.0):
        self.name, self.parent, self.offset, self.length, self.rest = name, parent, offset, length, rest


class Xf:
    """World transform of a bone: position + angle (deg)."""
    __slots__ = ("x", "y", "a")

    def __init__(self, x, y, a):
        self.x, self.y, self.a = x, y, a

    def apply(self, px, py):
        r = math.radians(self.a)
        c, s = math.cos(r), math.sin(r)
        return self.x + px * c - py * s, self.y + px * s + py * c


def dir_angle(vx, vy):
    """World angle that makes a +y-pointing limb point along (vx, vy)."""
    return math.degrees(math.atan2(-vx, vy))


class Rig:
    """A hierarchy of bones + ordered shape layers.

    pose dict channels:
      "root": (x, y, angle)   pelvis/root position in character space
      "<bone>": angle         local angle in degrees
      "ik_<limb>": (x, y)     IK target (character space) for a 2-bone chain, see self.chains
      "<foot>_world": angle   world angle for an end bone (keeps feet flat / hands level)
    """

    def __init__(self, name):
        self.name = name
        self.bones = {}
        self.order = []
        self.layers = []          # (bone, draw_fn(canvas, pose, style), depth 'far'|'near'|'mid')
        self.chains = {}          # limb -> (upper, lower, end, bend_sign)
        self.rest_pose = {}

    def bone(self, name, parent=None, offset=(0, 0), length=0.0, rest=0.0):
        self.bones[name] = Bone(name, parent, offset, length, rest)
        self.order.append(name)
        return self

    def layer(self, bone, fn, depth="mid"):
        self.layers.append((bone, fn, depth))
        return self

    def chain(self, limb, upper, lower, end, bend=1):
        self.chains[limb] = (upper, lower, end, bend)
        return self

    def solve(self, pose):
        """Forward kinematics (+ 2-bone IK where targets are given). Returns {bone: Xf}."""
        p = dict(self.rest_pose)
        p.update(pose)
        rx, ry, ra = p.get("root", (0.0, 0.0, 0.0))
        world = {}
        # map bone -> chain info for IK
        ik_upper = {}
        for limb, (u, l, e, bend) in self.chains.items():
            tgt = p.get("ik_" + limb)
            if tgt is not None:
                ik_upper[u] = (limb, l, e, bend, tgt)
        ik_lower_angles = {}
        for name in self.order:
            b = self.bones[name]
            if b.parent is None:
                world[name] = Xf(rx, ry, ra + b.rest + p.get(name, 0.0))
                continue
            par = world[b.parent]
            px, py = par.apply(*b.offset)
            if name in ik_lower_angles:
                world[name] = Xf(px, py, ik_lower_angles.pop(name))
                continue
            if name in ik_upper:
                limb, lname, ename, bend, (tx, ty) = ik_upper[name]
                L1 = b.length
                L2 = self.bones[lname].length
                dx, dy = tx - px, ty - py
                d = math.hypot(dx, dy)
                d = clamp(d, abs(L1 - L2) + 1e-3, L1 + L2 - 1e-3)
                base = dir_angle(dx, dy)
                cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1.0, 1.0)
                A = math.degrees(math.acos(cosA))
                a_up = base + bend * A
                world[name] = Xf(px, py, a_up)
                kx, ky = world[name].apply(*self.bones[lname].offset)
                ik_lower_angles[lname] = dir_angle(tx - kx, ty - ky)
                continue
            a = par.a + b.rest + p.get(name, 0.0)
            wkey = name + "_world"
            if wkey in p:
                a = p[wkey]
            world[name] = Xf(px, py, a)
        return world

    def draw(self, canvas, pose, style, facing=1, x=0.0, y=0.0, scale=1.0, world=None, only=None, hide=None):
        """Draw the rig. facing may be fractional (a turn: -1..1, squashes through the middle).
        only / hide: sets of bone names to draw / skip (for weaving two characters together).
        pose["flip_<bone>"] (-1..1) mirrors one bone's own shapes, e.g. flip_head for a glance back."""
        world = world or self.solve(pose)
        canvas.save()
        canvas.translate(x, y)
        f = facing
        if abs(f) < 0.3:
            f = 0.3 if f >= 0 else -0.3
        canvas.scale(scale * f, scale)
        hidden = set(pose.get("hide", ())) | set(hide or ())
        for bone, fn, depth in self.layers:
            if bone in hidden or fn.__name__ in hidden:
                continue
            if only is not None and bone not in only:
                continue
            w = world[bone]
            canvas.save()
            canvas.translate(w.x, w.y)
            canvas.rotate(w.a)
            fl = pose.get("flip_" + bone)
            if fl is not None and fl != 1:
                fl = fl if abs(fl) >= 0.3 else (0.3 if fl >= 0 else -0.3)
                canvas.scale(fl, 1)
            fn(canvas, pose, style.for_depth(depth), w)
            canvas.restore()
        canvas.restore()
        return world

    def point(self, world, bone, local=(0, 0), facing=1, x=0.0, y=0.0, scale=1.0):
        """A bone-local point in stage coordinates (for attaching props)."""
        px, py = world[bone].apply(*local)
        return x + px * scale * facing, y + py * scale

    def angle(self, world, bone, facing=1):
        a = world[bone].a
        return a if facing > 0 else -a


FLAT = True     # every character one solid flat colour


class Style:
    """Fill colours for a silhouette. far = limbs on the far side (a touch lighter for depth)."""

    def __init__(self, near, far=None, haze_rgb=None, haze=0.0, rim=None, rim_w=3.0):
        if haze_rgb is not None and haze > 0:
            near = mix(near, haze_rgb, haze)
            far = mix(far or near, haze_rgb, haze)
            if rim is not None:
                rim = mix(rim, haze_rgb, haze)
        self.near = near
        self.far = far or near
        self.rim = rim            # thin lighter contour on near-side limbs, so they read over the body
        self.rim_w = rim_w
        self.depth = "mid"

    def for_depth(self, depth):
        s = Style.__new__(Style)
        s.near, s.far, s.depth, s.rim, s.rim_w = self.near, self.far, depth, self.rim, self.rim_w
        return s

    def draw(self, c, path):
        """Fill a silhouette shape. Characters are one flat colour: no outlines, no lighter far limbs,
        so joints are invisible. (Set FLAT = False to bring back the old rim contours / far tint.)"""
        if not FLAT and self.depth == "near" and self.rim is not None:
            c.drawPath(path, stroke(self.rim, self.rim_w))
        c.drawPath(path, self.paint)

    @property
    def color(self):
        return self.far if (self.depth == "far" and not FLAT) else self.near

    @property
    def paint(self):
        return fill(self.color)


INK = hexc("#0d0e11")        # near-black silhouette
INK_FAR = hexc("#1c1f25")    # far-side limbs
