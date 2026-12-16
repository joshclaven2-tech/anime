"""
Props: pendant (the only coloured thing in the film), wooden box (side silhouette + 3/4 close-up),
narrow boat, oar.
"""

import math

import skia

from .core import (INK, blurred, circle, fill, hexc, mix, poly, radial_gradient, rrect, stroke, transformed,
                   union, linear_gradient)

# ==========================================================================
# PENDANT
# ==========================================================================

STONE_LIGHT = hexc("#7a6446")
STONE_DARK = hexc("#3f3121")
GOLD = hexc("#e2b25c")
GOLD_HOT = hexc("#fff0c4")
CORD = hexc("#1b140f")

TAG_W, TAG_H = 15.0, 24.0      # in soldier units (a small tag)


def _tag_path():
    return rrect(-TAG_W / 2, 0, TAG_W / 2, TAG_H, 2.6)


def _runes():
    """Simple carved marks on the tag (tag-local)."""
    p = skia.Path()
    p.moveTo(-3.5, 5); p.lineTo(0, 9); p.lineTo(3.5, 5)
    p.moveTo(0, 9); p.lineTo(0, 15)
    p.moveTo(-4, 17.5); p.lineTo(4, 17.5)
    p.moveTo(-3, 20); p.lineTo(3, 22.5)
    return p


def draw_tag(c, glint=1.0, scale=1.0, angle=0.0, x=0.0, y=0.0, glow=True, light_dir=-35.0):
    """Stone tag hanging from (x, y) (its top centre), rotated by angle."""
    c.save()
    c.translate(x, y)
    c.rotate(angle)
    c.scale(scale, scale)
    tag = _tag_path()
    # body: warm stone, lit from the upper side
    paint = linear_gradient((-TAG_W / 2, 0), (TAG_W / 2, TAG_H),
                            [(0.0, STONE_LIGHT, 1.0), (1.0, STONE_DARK, 1.0)])
    c.drawPath(tag, paint)
    c.drawPath(tag, stroke(mix(STONE_DARK, INK, 0.5), 1.0))
    # carved runes catch a little gold
    c.drawPath(_runes(), stroke(mix(STONE_DARK, GOLD, 0.35 + 0.45 * glint), 1.1))
    # edge highlight
    edge = skia.Path()
    edge.moveTo(-TAG_W / 2 + 1.5, TAG_H - 3); edge.lineTo(-TAG_W / 2 + 1.5, 3); edge.lineTo(-TAG_W / 2 + 4, 1.5)
    c.drawPath(edge, stroke(mix(STONE_LIGHT, GOLD, 0.6), 1.0, a=0.35 + 0.5 * glint))
    # cord loop
    c.drawPath(circle(0, -1.5, 2.6), stroke(CORD, 1.4))
    c.restore()
    if glow and glint > 0.01:
        draw_glint(c, x, y, angle, scale, glint)


def draw_glint(c, x, y, angle, scale, glint):
    """Soft warm glow + a small 4-point sparkle on the tag's upper corner."""
    r = math.radians(angle)
    gx = x + (-TAG_W * 0.25) * math.cos(r) * scale - (TAG_H * 0.3) * math.sin(r) * scale
    gy = y + (-TAG_W * 0.25) * math.sin(r) * scale + (TAG_H * 0.3) * math.cos(r) * scale
    R = 26 * scale
    c.drawCircle(gx, gy, R, radial_gradient((gx, gy), R, [(0.0, GOLD, 0.42 * glint), (0.45, GOLD, 0.12 * glint),
                                                          (1.0, GOLD, 0.0)]))
    s = 4.5 * scale * (0.6 + 0.4 * glint)
    star = poly([(gx, gy - s), (gx + s * 0.16, gy - s * 0.16), (gx + s, gy), (gx + s * 0.16, gy + s * 0.16),
                 (gx, gy + s), (gx - s * 0.16, gy + s * 0.16), (gx - s, gy), (gx - s * 0.16, gy - s * 0.16)])
    c.drawPath(star, fill(GOLD_HOT, 0.7 * glint))


def draw_pendant(c, px, py, angle, scale=1.0, glint=1.0, cord_len=46.0, cord_rgb=None):
    """Pendant hanging from pivot (px,py): cord then tag, swinging by angle (deg, + = clockwise)."""
    r = math.radians(angle)
    ex = px - math.sin(r) * cord_len * scale
    ey = py + math.cos(r) * cord_len * scale
    cord = skia.Path()
    cord.moveTo(px, py)
    # slight sag toward the vertical: quad through a mid point pulled down
    mx, my = (px + ex) / 2, (py + ey) / 2 + 2 * scale
    cord.quadTo(mx, my, ex, ey)
    c.drawPath(cord, stroke(cord_rgb or CORD, 1.6 * scale))
    draw_tag(c, glint, scale, angle, ex, ey)
    return ex, ey


# ==========================================================================
# BOX
# ==========================================================================

WOOD = hexc("#16110d")
WOOD_EDGE = hexc("#3b2c1f")
VELVET = hexc("#181b22")          # almost black, a breath of blue


def draw_box_side(c, x, y, scale, style_rgb, lid_open=0.0):
    """Silhouette box seen from the side, resting on (x, y). lid_open 0=closed .. 1=open (~105 deg)."""
    c.save()
    c.translate(x, y)
    c.scale(scale, scale)
    p = fill(style_rgb)
    c.drawPath(rrect(-55, -46, 55, 0, 3), p)
    c.drawPath(rrect(-58, -4, 58, 2, 1), p)
    c.save()
    c.translate(-55, -46)
    c.rotate(-105 * lid_open)
    c.drawPath(rrect(0, -11, 110, 0, 3), p)
    c.restore()
    c.restore()


def project(pt, cam):
    """Tiny perspective projection for the box close-up. pt=(x,y,z) with y up, z away from camera."""
    x, y, z = pt
    tilt = math.radians(cam.get("tilt", 32))
    yr = y * math.cos(tilt) + z * math.sin(tilt)      # screen-up: farther points sit higher
    zr = z * math.cos(tilt) - y * math.sin(tilt)      # depth from the camera
    f = cam.get("f", 1400.0)
    d = cam.get("dist", 900.0)
    k = f / (d + zr)
    return cam["cx"] + x * k, cam["cy"] - yr * k


def draw_box_closeup(c, cx, cy, size, lid_closed=0.0, glint=1.0, light=0.0, pendant=True, pendant_alpha=1.0,
                     tilt=58.0):
    """3/4 view of the box with the pendant on velvet. lid_closed: 0 open .. 1 shut.

    (cx, cy) = centre of the box's top-front edge; size = box width in pixels (roughly).
    light = 0..1 window light catching the wood edges.
    """
    W, D, H, T = 110.0, 72.0, 78.0, 8.0     # half width, half depth, height, wall thickness
    cam = {"cx": cx, "cy": cy, "tilt": tilt, "f": 900.0 * size / (2 * W), "dist": 900.0}
    k = size / (2 * W)
    P = lambda x, y, z: project((x, y - H, z), cam)

    def face(pts, paint):
        c.drawPath(poly([P(*q) for q in pts]), paint)

    edge_rgb = mix(WOOD_EDGE, hexc("#a77b4f"), light * 0.5)
    edge = stroke(edge_rgb, max(1.0, 1.4 * k), a=0.85)
    floor_y = H * 0.55
    opening_pts = [(-W + T, H, -D + T), (W - T, H, -D + T), (W - T, H, D - T), (-W + T, H, D - T)]
    opening = poly([P(*q) for q in opening_pts])

    # lid hinged along the back top edge (y=H, z=D); ang 0 = shut, 105 deg = open
    ang = math.radians(105.0 * (1 - lid_closed))

    def lid_pt(x, u, v):
        return (x, H + u * math.sin(ang) + v * math.cos(ang), D - u * math.cos(ang) + v * math.sin(ang))

    L = 2 * D
    lid_top = [lid_pt(-W, 0, T), lid_pt(W, 0, T), lid_pt(W, L, T), lid_pt(-W, L, T)]
    lid_under = [lid_pt(-W, 0, 0), lid_pt(W, 0, 0), lid_pt(W, L, 0), lid_pt(-W, L, 0)]
    lid_front = [lid_pt(-W, L, 0), lid_pt(W, L, 0), lid_pt(W, L, T), lid_pt(-W, L, T)]
    lid_side = [lid_pt(W, 0, 0), lid_pt(W, L, 0), lid_pt(W, L, T), lid_pt(W, 0, T)]

    def draw_lid():
        face(lid_side, fill(mix(WOOD, INK, 0.45)))
        if ang > math.radians(90):
            face(lid_under, fill(mix(VELVET, INK, 0.1)))      # lined underside faces us when open
            c.drawPath(poly([P(*q) for q in lid_under]), edge)
        else:
            face(lid_front, fill(mix(WOOD, INK, 0.25)))
            face(lid_top, fill(WOOD))
            c.drawPath(poly([P(*q) for q in lid_top]), edge)

    lid_over_opening = ang < math.radians(90)
    if not lid_over_opening:
        draw_lid()
    # outer walls: front + right side
    face([(W, 0, -D), (W, 0, D), (W, H, D), (W, H, -D)], fill(mix(WOOD, INK, 0.45)))
    face([(-W, 0, -D), (W, 0, -D), (W, H, -D), (-W, H, -D)], fill(WOOD))
    # top rim
    rim = skia.Op(poly([P(-W, H, -D), P(W, H, -D), P(W, H, D), P(-W, H, D)]), opening, skia.PathOp.kDifference_PathOp)
    c.drawPath(rim, fill(mix(WOOD, edge_rgb, 0.35)))
    # interior, seen only through the opening
    c.save()
    c.clipPath(opening, doAntiAlias=True)
    face([(-W + T, floor_y, D - T), (W - T, floor_y, D - T), (W - T, H, D - T), (-W + T, H, D - T)],
         fill(mix(VELVET, INK, 0.45)))                       # back wall
    face([(-W + T, floor_y, -D + T), (-W + T, floor_y, D - T), (-W + T, H, D - T), (-W + T, H, -D + T)],
         fill(mix(VELVET, INK, 0.25)))                       # left wall
    face([(W - T, floor_y, -D + T), (W - T, floor_y, D - T), (W - T, H, D - T), (W - T, H, -D + T)],
         fill(mix(VELVET, INK, 0.35)))                       # right wall
    face([(-W + T, floor_y, -D + T), (W - T, floor_y, -D + T), (W - T, floor_y, D - T),
          (-W + T, floor_y, D - T)], fill(VELVET))           # velvet floor
    gap = 1.0 - lid_closed
    if pendant and pendant_alpha > 0:
        if pendant_alpha < 1:
            c.saveLayerAlpha(None, int(255 * pendant_alpha))
        cord = skia.Path()
        pts = [(-62, 20), (-50, 42), (-5, 50), (40, 38), (52, 8), (36, -18), (6, -26)]
        q = [P(x, floor_y + 1, z) for x, z in pts]
        cord.moveTo(*q[0])
        for i in range(1, len(q) - 1, 2):
            cord.quadTo(q[i][0], q[i][1], q[i + 1][0], q[i + 1][1])
        c.drawPath(cord, stroke(CORD, 2.4 * k))
        tx, ty = P(-4, floor_y + 1, -22)
        draw_tag(c, glint * gap ** 0.7, 2.4 * k, angle=-75, x=tx, y=ty)
        if pendant_alpha < 1:
            c.restore()
    # shadow creeping in as the lid closes
    if lid_closed > 0:
        c.drawPath(opening, fill(INK, 0.85 * lid_closed ** 1.5))
    c.restore()
    if lid_over_opening:
        draw_lid()
    c.drawPath(poly([P(-W, H, -D), P(W, H, -D), P(W, 0, -D)], close=False), edge)


def draw_box_room(c, x, y, width, lid_open=0.0, light=0.15):
    """The same box as the close-up, small, standing on a table in the room shots.
    (x, y) = middle of the box's bottom-front edge on the table top. Seen from a lower angle
    than the close-up; the lid is hinged at the BACK and rises behind the box when open,
    opening toward the soldier and the camera."""
    W, D, H = 110.0, 72.0, 78.0
    tilt = 20.0
    cam = {"cx": 0.0, "cy": 0.0, "tilt": tilt, "f": 900.0 * width / (2 * W), "dist": 900.0}
    bx, by = project((0.0, -H, -D), cam)           # bottom-front edge, relative to (cx, cy)
    draw_box_closeup(c, x - bx, y - by, width, lid_closed=1.0 - lid_open, glint=0.0, light=light,
                     pendant=False, tilt=tilt)


def box_closeup_tag_point(cx, cy, size):
    """Where the pendant tag rests inside draw_box_closeup (screen coords)."""
    W, D, H = 110.0, 72.0, 78.0
    cam = {"cx": cx, "cy": cy, "tilt": 58, "f": 900.0 * size / (2 * W), "dist": 900.0}
    return project((-4, H * 0.55 + 1 - H, -22), cam)


# ==========================================================================
# BOAT + OAR
# ==========================================================================

def boat_path(length=880.0):
    L = length / 2
    p = skia.Path()
    p.moveTo(-L, -70)                                        # stern post top
    p.quadTo(-L * 0.55, -30, 0, -26)                         # sheer line dips mid-ships
    p.quadTo(L * 0.6, -28, L * 0.97, -78)                    # rising to the bow
    p.lineTo(L + 6, -92)                                     # stem post
    p.lineTo(L + 10, -86)
    p.quadTo(L * 0.92, -10, L * 0.55, 14)                    # bow underwater curve
    p.quadTo(0, 34, -L * 0.6, 14)                            # keel
    p.quadTo(-L * 0.96, -6, -L - 6, -64)                     # stern
    p.close()
    return p


def gunwale_y(x, length=880.0):
    """Approx sheer height (y, negative = up) at hull x, for seating characters."""
    L = length / 2
    u = x / L
    return -26 - 46 * (u ** 2) if u < 0 else -26 - 52 * (u ** 2.2)


def draw_boat(c, x, y, scale, rgb, rock=0.0, length=880.0):
    c.save()
    c.translate(x, y)
    c.rotate(rock)
    c.scale(scale, scale)
    c.drawPath(boat_path(length), fill(rgb))
    c.restore()


def draw_oar(c, hx, hy, bx, by, scale, rgb, blade=True):
    """Oar from the handle (hx,hy) to the blade tip (bx,by), stage coords."""
    c.drawLine(hx, hy, bx, by, stroke(rgb, 7 * scale))
    if blade:
        ang = math.degrees(math.atan2(by - hy, bx - hx))
        c.save()
        c.translate(bx, by)
        c.rotate(ang)
        c.drawPath(rrect(-70 * scale, -9 * scale, 4 * scale, 9 * scale, 8 * scale), fill(rgb))
        c.restore()
