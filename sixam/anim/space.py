"""Space: stars, Sun, Moon, Earth (whole and breaking), asteroid, the station exterior."""
import math
import random

import numpy as np
import skia

from .core import blurred, circle, ellipse, fill, hexc, lerp, mix, poly, radial_gradient, rrect, union, clamp
from .palette import (ATMOS, CHAR1, CHAR2, FIRE, FIRE_HOT, GREEN_OK, GREY1, GREY2, GREY3, GREY4, GREY5, ICE, LAND,
                      LAND_DRY, MOON, MOON_DARK, OCEAN, OCEAN_DEEP, PALE, RED, ROCK, ROCK_DARK, ROCK_LIGHT, SUIT,
                      SUIT_SHADE, SUN, SUN_GLOW)


# --------------------------------------------------------------------------
# stars
# --------------------------------------------------------------------------

_STARS = None


def stars(c, w, h, cam_dx=0.0, cam_dy=0.0, alpha=1.0, seed=7, n=260):
    """Sparse, still stars. cam_dx/dy shift them a little for parallax."""
    global _STARS
    if _STARS is None:
        rng = random.Random(seed)
        _STARS = [(rng.random(), rng.random(), rng.random() ** 3, rng.random()) for _ in range(n)]
    for u, v, b, r in _STARS:
        x = (u * (w + 400) - 200 + cam_dx) % (w + 400) - 200
        y = (v * (h + 400) - 200 + cam_dy) % (h + 400) - 200
        c.drawCircle(x, y, 0.6 + 1.1 * r * (w / 1920), fill(PALE, (0.18 + 0.6 * b) * alpha))


# --------------------------------------------------------------------------
# Sun, Moon
# --------------------------------------------------------------------------

def draw_sun(c, x, y, r, a=1.0):
    c.drawCircle(x, y, r * 4, radial_gradient((x, y), r * 4, [(0, SUN_GLOW, 0.28 * a), (0.35, SUN_GLOW, 0.08 * a),
                                                             (1, SUN_GLOW, 0)]))
    c.drawCircle(x, y, r, fill(SUN, a))


def draw_moon(c, x, y, r, a=1.0):
    c.drawCircle(x, y, r, fill(MOON, a))
    for (dx, dy, rr) in [(-0.3, -0.2, 0.22), (0.28, 0.15, 0.17), (-0.05, 0.38, 0.12), (0.35, -0.35, 0.1),
                         (-0.45, 0.25, 0.09)]:
        c.drawCircle(x + dx * r, y + dy * r, rr * r, fill(MOON_DARK, a))


# --------------------------------------------------------------------------
# Earth: a procedural flat-colour globe, rendered by sphere projection of a texture
# --------------------------------------------------------------------------

_TEX = None


def _value_noise(shape, cells, rng):
    h, w = shape
    g = rng.random((cells[0] + 1, cells[1] + 1))
    g[:, -1] = g[:, 0]                              # wrap in longitude
    ys = np.linspace(0, cells[0], h, endpoint=False)
    xs = np.linspace(0, cells[1], w, endpoint=False)
    y0 = np.floor(ys).astype(int)
    x0 = np.floor(xs).astype(int)
    fy = ys - y0
    fx = xs - x0
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]
    b = g[y0][:, x0 + 1]
    cc = g[y0 + 1][:, x0]
    d = g[y0 + 1][:, x0 + 1]
    top = a + (b - a) * fx[None, :]
    bot = cc + (d - cc) * fx[None, :]
    return top + (bot - top) * fy[:, None]


def earth_texture(w=1024, h=512, seed=11):
    """Equirectangular texture: ocean / land / ice, flat colours (a touch of variation)."""
    global _TEX
    if _TEX is not None:
        return _TEX
    rng = np.random.default_rng(seed)
    n = np.zeros((h, w))
    amp = 1.0
    for cells in ((3, 6), (6, 12), (12, 24), (24, 48)):
        n += amp * _value_noise((h, w), cells, rng)
        amp *= 0.5
    n /= 1.875
    lat = np.linspace(90, -90, h)[:, None] * np.ones((1, w))
    land = n > 0.56
    dry = n > 0.66
    ice = (np.abs(lat) > 72 - 6 * _value_noise((h, w), (4, 10), rng)) | ((np.abs(lat) > 62) & land)
    tex = np.zeros((h, w, 3), np.float32)
    tex[:] = np.array(OCEAN, np.float32)
    deep = n < 0.40
    tex[deep] = np.array(mix(OCEAN, OCEAN_DEEP, 0.5), np.float32)
    tex[land] = np.array(LAND, np.float32)
    tex[dry] = np.array(LAND_DRY, np.float32)
    tex[ice] = np.array(ICE, np.float32)
    _TEX = tex
    return _TEX


_EARTH_CACHE = {}


_GEO_CACHE = {}


def _earth_geometry(R, tilt_deg, light):
    """Per-pixel sphere geometry for a globe of pixel radius R (cached: only the spin changes per
    frame). Returns latitude rows, base longitude, shading, limb and alpha arrays."""
    key = (R, tilt_deg, light)
    g = _GEO_CACHE.get(key)
    if g is not None:
        return g
    D = 2 * R
    yy, xx = np.mgrid[0:D, 0:D].astype(np.float32)
    x = (xx + 0.5 - R) / R
    y = (yy + 0.5 - R) / R
    rr = x * x + y * y
    inside = rr <= 1.0
    z = np.sqrt(np.clip(1 - rr, 0, 1))
    t = math.radians(tilt_deg)
    y2 = y * math.cos(t) - z * math.sin(t)
    z2 = y * math.sin(t) + z * math.cos(t)
    lat = np.degrees(np.arcsin(np.clip(-y2, -1, 1)))
    lon0 = np.degrees(np.arctan2(x, z2)).astype(np.float32)
    lx, ly = light
    lz = math.sqrt(max(0.0, 1 - lx * lx - ly * ly))
    lam = np.clip(x * lx + y * ly + z * lz, -1, 1)
    shade = (0.55 + 0.45 * np.clip(lam * 1.4 + 0.25, 0, 1)).astype(np.float32)
    limb = (np.clip((rr - 0.86) / 0.14, 0, 1) ** 2).astype(np.float32)
    alpha = (np.clip((1.0 - np.sqrt(rr)) * R, 0, 1) * inside).astype(np.float32)
    g = (lat, lon0, shade, limb, alpha)
    if len(_GEO_CACHE) > 8:
        _GEO_CACHE.clear()
    _GEO_CACHE[key] = g
    return g


def earth_image(r_px, rot_deg, tilt_deg=18.0, light=(-0.55, -0.35), ss=2):
    """Render the globe as an RGBA skia image of size 2r x 2r. rot = longitude offset.
    Large globes skip supersampling (their edge is anti-aliased by the alpha ramp anyway)."""
    key = (int(r_px), round(rot_deg, 3), tilt_deg)
    if key in _EARTH_CACHE:
        return _EARTH_CACHE[key]
    if r_px > 300:
        ss = 1
    tex = earth_texture()
    th, tw = tex.shape[:2]
    R = int(r_px) * ss
    D = 2 * R
    lat, lon0, shade, limb, alpha = _earth_geometry(R, tilt_deg, light)
    ty = np.clip(((90 - lat) / 180.0 * th).astype(int), 0, th - 1)
    tx = (((lon0 + rot_deg) % 360.0) / 360.0 * tw).astype(int) % tw
    col = tex[ty, tx] * shade[..., None]
    atm = np.array(ATMOS, np.float32)
    col = col * (1 - 0.35 * limb[..., None]) + atm * (0.35 * limb[..., None])
    rgba = np.concatenate([col * alpha[..., None], alpha[..., None]], axis=2)
    img8 = (np.clip(rgba, 0, 1) * 255).astype(np.uint8)
    if ss > 1:
        img8 = img8.reshape(D // ss, ss, D // ss, ss, 4).mean(axis=(1, 3)).astype(np.uint8)
    img = skia.Image.fromarray(np.ascontiguousarray(img8), colorType=skia.kRGBA_8888_ColorType,
                               alphaType=skia.kPremul_AlphaType)
    if len(_EARTH_CACHE) > 64:
        _EARTH_CACHE.clear()
    _EARTH_CACHE[key] = img
    return img


def draw_earth(c, cx, cy, r, rot=0.0, glow=1.0, a=1.0, tilt=18.0):
    """Whole Earth with a faint blue halo."""
    if glow > 0:
        c.drawCircle(cx, cy, r * 1.18, radial_gradient((cx, cy), r * 1.18, [(0.80, ATMOS, 0.0), (0.85, ATMOS, 0.16 * glow * a),
                                                                            (1.0, ATMOS, 0.0)]))
    img = earth_image(max(8, r), rot, tilt)
    p = skia.Paint(AntiAlias=True, Alphaf=a)
    c.drawImageRect(img, skia.Rect(cx - r, cy - r, cx + r, cy + r), skia.SamplingOptions(skia.FilterMode.kLinear), p)


# ---- breaking apart ------------------------------------------------------------------

def _clip_poly(pts, a, b, cval):
    """Keep the side of the line a*x + b*y <= cval (Sutherland-Hodgman, one plane)."""
    out = []
    n = len(pts)
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        dp = a * p[0] + b * p[1] - cval
        dq = a * q[0] + b * q[1] - cval
        if dp <= 0:
            out.append(p)
        if (dp <= 0) != (dq <= 0):
            t = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def earth_fragments(n=34, seed=5, impact=(-0.92, 0.12)):
    """Voronoi cells of the unit disc, denser near the impact point. Returns list of
    (polygon in unit coords, centroid, distance from impact)."""
    rng = random.Random(seed)
    seeds = []
    while len(seeds) < n:
        x, y = rng.uniform(-1, 1), rng.uniform(-1, 1)
        if x * x + y * y > 1:
            continue
        d = math.hypot(x - impact[0], y - impact[1])
        if rng.random() < 1.2 - d * 0.45:
            seeds.append((x, y))
    disc = [(math.cos(2 * math.pi * i / 72), math.sin(2 * math.pi * i / 72)) for i in range(72)]
    cells = []
    for i, (sx, sy) in enumerate(seeds):
        cell = disc
        for j, (tx, ty) in enumerate(seeds):
            if i == j:
                continue
            a, b = tx - sx, ty - sy
            cval = (tx * tx + ty * ty - sx * sx - sy * sy) / 2
            cell = _clip_poly(cell, a, b, cval)
            if not cell:
                break
        if len(cell) >= 3:
            cx = sum(p[0] for p in cell) / len(cell)
            cy = sum(p[1] for p in cell) / len(cell)
            cells.append((cell, (cx, cy), math.hypot(cx - impact[0], cy - impact[1])))
    return cells


_FRAGS = {}


def draw_earth_breaking(c, cx, cy, r, rot, t, impact=(-0.92, 0.12), fire=1.0, seed=5, spread=1.0):
    """Earth cracking apart. t = seconds since impact (0 = touch). Pieces near the impact break
    first and drift outward, slowly rotating; cracks glow red, then cool to dark. Through the gaps
    the molten inside glows, then cools. spread scales how far the pieces drift."""
    key = (seed, impact)
    if key not in _FRAGS:
        _FRAGS[key] = earth_fragments(seed=seed, impact=impact)
    frags = _FRAGS[key]
    img = earth_image(max(8, r), rot)
    ix, iy = impact
    samp = skia.SamplingOptions(skia.FilterMode.kLinear)
    # glow behind the cracks
    crack_a = clamp(t / 0.6) * (1 - clamp((t - 9.0) / 6.0)) * fire
    if crack_a > 0:
        c.drawCircle(cx + ix * r, cy + iy * r, r * (0.4 + 0.25 * min(t, 4)),
                     radial_gradient((cx + ix * r, cy + iy * r), r * (0.4 + 0.25 * min(t, 4)),
                                     [(0, FIRE_HOT, 0.85 * crack_a), (0.4, FIRE, 0.55 * crack_a), (1, RED, 0.0)]))
    # the molten inside, seen through the gaps: hot, then cooling to a dark ember
    core = clamp(t / 0.8) * (1 - 0.85 * clamp((t - 3.0) / 12.0)) * fire
    if core > 0:
        cr = r * 0.9
        c.drawCircle(cx, cy, cr, radial_gradient((cx, cy), cr, [(0, FIRE_HOT, 0.9 * core), (0.45, FIRE, 0.8 * core),
                                                                 (0.85, RED, 0.6 * core), (1, RED, 0.0)]))
    # pieces the shock hasn't reached yet are drawn as one (no hairline seams between them)
    whole = None
    for k, (cell, (gx, gy), d) in enumerate(frags):
        if t <= 0.2 + d * 1.6:
            pth = poly([(cx + p[0] * r, cy + p[1] * r) for p in cell])
            whole = pth if whole is None else skia.Op(whole, pth, skia.PathOp.kUnion_PathOp) or whole
    if whole is not None:
        c.save()
        c.clipPath(whole, doAntiAlias=True)
        c.drawImageRect(img, skia.Rect(cx - r, cy - r, cx + r, cy + r), samp, skia.Paint(AntiAlias=True))
        c.restore()
    for k, (cell, (gx, gy), d) in enumerate(frags):
        start = 0.2 + d * 1.6                          # the shock travels across the planet
        if t <= start:
            continue
        u = max(0.0, t - start)
        # drift: away from the impact (and the planet centre), slowly accelerating then coasting
        dx, dy = gx - ix * 0.6, gy - iy * 0.6
        L = math.hypot(dx, dy) or 1.0
        dx, dy = dx / L, dy / L
        spd = 0.018 + 0.03 * (1.2 - min(d, 1.2)) + 0.012 * ((k * 37) % 7) / 7
        dist = spread * spd * (u * u * 0.5 if u < 2 else 2 + (u - 2) * 2)
        ang = ((k * 53) % 11 - 5) * 1.6 * (u * 0.4 if u < 2 else 0.8 + (u - 2) * 0.25)
        ox, oy = dx * dist * r, dy * dist * r
        path = poly([(cx + p[0] * r, cy + p[1] * r) for p in cell])
        c.save()
        c.translate(ox, oy)
        c.translate(cx + gx * r, cy + gy * r)
        c.rotate(ang)
        c.translate(-(cx + gx * r), -(cy + gy * r))
        # a dark crust edge shows once pieces separate
        if u > 0:
            c.drawPath(path, fill(hexc("#2a201c"), clamp(u / 1.2)))
        c.save()
        sh = skia.Path(path)
        c.clipPath(sh, doAntiAlias=True)
        c.drawImageRect(img, skia.Rect(cx - r, cy - r, cx + r, cy + r), samp, skia.Paint(AntiAlias=True))
        # burning near the impact, cooling with time
        heat = fire * clamp(1.2 - d) * clamp(u / 0.5) * (1 - clamp((u - 4) / 6))
        if heat > 0:
            c.drawPaint(fill(FIRE, 0.55 * heat))
        c.restore()
        # the crack edge glows while hot
        if u > 0 and crack_a > 0:
            p2 = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=max(1.0, r * 0.012),
                            Color=skia.Color4f(FIRE[0], FIRE[1], FIRE[2], 0.8 * crack_a * clamp(u / 0.3)))
            c.drawPath(path, p2)
        c.restore()


def draw_rubble_ring(c, cx, cy, r, t=0.0, a=1.0, seed=9, n=900, tilt=0.30):
    """Where Earth was: a faint but readable ring of rubble and dust, slowly turning.
    A soft dust band, many grains, a few larger tumbling chunks; the near half slightly brighter."""
    rng = random.Random(seed)
    # dust band (two soft ellipse strokes)
    for wid, al in ((r * 0.30, 0.10), (r * 0.12, 0.13)):
        pnt = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=wid,
                         MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, wid * 0.35))
        pnt.setColor4f(skia.Color4f(*GREY4, al * a))
        c.drawOval(skia.Rect(cx - r, cy - r * tilt, cx + r, cy + r * tilt), pnt)
    for i in range(n):
        ang = rng.random() * 2 * math.pi + t * 0.012 * (0.5 + rng.random())
        spread = rng.gauss(0, 0.07)
        rad = r * (1 + spread)
        x = cx + math.cos(ang) * rad
        y = cy + math.sin(ang) * rad * tilt + rng.gauss(0, r * 0.012)
        near = 0.75 + 0.35 * max(0.0, math.sin(ang))
        sz = (0.7 + 2.4 * rng.random() ** 4) * max(0.6, r / 420.0)
        col = GREY5 if rng.random() < 0.3 else (GREY4 if rng.random() < 0.6 else GREY3)
        c.drawCircle(x, y, sz, fill(col, a * near * (0.35 + 0.55 * rng.random())))
    # a few larger chunks: irregular, tumbling
    for i in range(26):
        ang = rng.random() * 2 * math.pi + t * 0.01
        rad = r * (1 + rng.gauss(0, 0.05))
        x = cx + math.cos(ang) * rad
        y = cy + math.sin(ang) * rad * tilt
        sz = r * (0.008 + 0.016 * rng.random())
        pts = [(x + math.cos(k * 1.26 + i) * sz * (0.7 + 0.5 * rng.random()),
                y + math.sin(k * 1.26 + i) * sz * (0.7 + 0.5 * rng.random())) for k in range(5)]
        c.drawPath(poly(pts, smooth=0.2), fill(GREY4, a * 0.85))


# --------------------------------------------------------------------------
# asteroid
# --------------------------------------------------------------------------

_ROCK = None


def asteroid_path(seed=3):
    global _ROCK
    if _ROCK is not None:
        return _ROCK
    rng = random.Random(seed)
    pts = []
    n = 26
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = 1.0 + 0.16 * math.sin(3 * a + 1.0) + 0.1 * math.sin(5 * a + 2.3) + 0.08 * (rng.random() - 0.5)
        pts.append((math.cos(a) * rr * 1.15, math.sin(a) * rr * 0.92))
    _ROCK = (poly(pts, smooth=0.25), pts)
    return _ROCK


def draw_asteroid(c, cx, cy, r, rot=0.0, a=1.0):
    path, pts = asteroid_path()
    c.save()
    c.translate(cx, cy)
    c.rotate(rot)
    c.scale(r, r)
    c.drawPath(path, fill(ROCK, a))
    # a lighter lit side and dark craters
    c.save()
    c.clipPath(path, doAntiAlias=True)
    c.drawOval(skia.Rect(-0.3, -1.4, 1.9, 0.6), fill(ROCK_LIGHT, 0.55 * a))
    rng = random.Random(4)
    for _ in range(34):
        x, y = rng.uniform(-0.95, 0.95), rng.uniform(-0.75, 0.75)
        s = rng.uniform(0.025, 0.2) * (0.5 + rng.random() ** 2)
        c.drawOval(skia.Rect(x - s, y - s * 0.8, x + s, y + s * 0.8), fill(ROCK_DARK, a))
        c.drawOval(skia.Rect(x - s * 0.8, y - s * 0.9, x + s * 0.7, y + s * 0.35), fill(ROCK_LIGHT, 0.35 * a))
    # the night side: a soft shadow over the lower left gives it bulk
    c.drawOval(skia.Rect(-2.2, -0.6, 0.5, 1.9), blurred((0, 0, 0), 0.25, 0.55 * a))
    c.restore()
    c.restore()


# --------------------------------------------------------------------------
# the station exterior
# --------------------------------------------------------------------------

def draw_truss(c, x0, x1, y, h=46.0, a=1.0, rgb=None):
    """A long lattice beam from x0 to x1, centred on y."""
    col = rgb or GREY3
    p = fill(col, a)
    c.drawRect(skia.Rect(x0, y - h / 2, x1, y - h / 2 + 6), p)
    c.drawRect(skia.Rect(x0, y + h / 2 - 6, x1, y + h / 2), p)
    step = h * 1.1
    x = x0
    i = 0
    st = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3.0,
                    Color=skia.Color4f(col[0], col[1], col[2], a))
    while x < x1:
        nx = min(x + step, x1)
        c.drawLine(x, y - h / 2 + 3, nx, y + h / 2 - 3, st) if i % 2 == 0 else c.drawLine(x, y + h / 2 - 3, nx, y - h / 2 + 3, st)
        c.drawRect(skia.Rect(x - 1.5, y - h / 2, x + 1.5, y + h / 2), fill(col, a))
        x = nx
        i += 1


def draw_solar_wing(c, x, y, w, h, up=True, a=1.0):
    """A solar array on a short mast: panel with a cell grid (cool dark grey, faint sheen)."""
    sgn = -1 if up else 1
    c.drawRect(skia.Rect(x - 3, min(y, y + sgn * 30), x + 3, max(y, y + sgn * 30)), fill(GREY3, a))
    top = y + sgn * 30
    r = skia.Rect(x - w / 2, top - h if up else top, x + w / 2, top if up else top + h)
    c.drawRect(r, fill(hexc("#1f2630"), a))
    c.drawRect(r, skia.Paint(Shader=skia.GradientShader.MakeLinear(
        [skia.Point(r.left(), r.top()), skia.Point(r.right(), r.bottom())],
        [skia.Color4f(0.6, 0.66, 0.75, 0.16 * a).toColor(), skia.Color4f(0.6, 0.66, 0.75, 0.0).toColor()]), AntiAlias=True))
    gp = fill(hexc("#3a4350"), 0.9 * a)
    cols = max(2, int(w / 22))
    rows = max(3, int(h / 22))
    for i in range(1, cols):
        xx = r.left() + w * i / cols
        c.drawRect(skia.Rect(xx - 0.8, r.top(), xx + 0.8, r.bottom()), gp)
    for j in range(1, rows):
        yy = r.top() + h * j / rows
        c.drawRect(skia.Rect(r.left(), yy - 0.8, r.right(), yy + 0.8), gp)


def draw_station_arm(c, x0, x1, y, scale=1.0, a=1.0, panel_light=None):
    """The long beam with solar wings above and below (as in the storyboard), plus the
    maintenance panel. panel_light: None or 0..1 (0 = red fault, 1 = green repaired)."""
    h = 46 * scale
    draw_truss(c, x0, x1, y, h, a)
    n = int((x1 - x0) / (120 * scale))
    for i in range(n):
        x = x0 + (i + 0.6) * (x1 - x0) / n
        draw_solar_wing(c, x, y - h / 2, 70 * scale, 150 * scale, True, a)
        draw_solar_wing(c, x, y + h / 2, 70 * scale, 150 * scale, False, a)
    if panel_light is not None:
        px = x0 + (x1 - x0) * 0.42
        draw_maintenance_panel(c, px, y, scale, panel_light, a)
    return x0 + (x1 - x0) * 0.42


def draw_maintenance_panel(c, x, y, s, light, a=1.0):
    c.drawPath(rrect(x - 30 * s, y - 34 * s, x + 30 * s, y + 34 * s, 5 * s), fill(GREY4, a))
    c.drawPath(rrect(x - 22 * s, y - 24 * s, x + 22 * s, y + 18 * s, 3 * s), fill(GREY2, a))
    col = mix(RED, GREEN_OK, clamp(light))
    c.drawCircle(x, y + 26 * s, 12 * s, radial_gradient((x, y + 26 * s), 12 * s, [(0, col, 0.5 * a), (1, col, 0)]))
    c.drawCircle(x, y + 26 * s, 4.5 * s, fill(col, a))


def draw_station(c, x, y, s, a=1.0, rot=0.0):
    """The whole station, small, for the final drift: modules + the beam + wings."""
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(s, s)
    draw_station_arm(c, -420, 420, 0, 0.8, a)
    for (mx, mw, mh) in [(-90, 150, 78), (60, 130, 70), (190, 90, 56)]:
        c.drawPath(rrect(mx - mw / 2, 40, mx + mw / 2, 40 + mh, mh / 2.2), fill(GREY4, a))
        c.drawPath(rrect(mx - mw / 2 + 8, 46, mx + mw / 2 - 8, 52, 3), fill(GREY5, 0.4 * a))
    c.drawPath(rrect(-20, 18, 20, 44, 6), fill(GREY3, a))
    c.restore()
