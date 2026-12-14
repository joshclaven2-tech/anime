"""Character / prop sheet: python render.py sheet  -> renders/character_sheet.png"""

import os

import skia

from .core import INK, INK_FAR, Style, fill, hexc, linear_gradient, new_surface, rrect, stroke
from .characters import make_boy, make_hooded, make_soldier, soldier_poses
from .props import draw_boat, draw_box_closeup, draw_box_side, draw_oar, draw_pendant, gunwale_y

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def label(c, x, y, text, size=22, rgb=hexc("#4a4640")):
    tf = skia.Typeface.MakeFromFile(FONT) if os.path.exists(FONT) else skia.Typeface.MakeDefault()
    font = skia.Font(tf, size)
    w = font.measureText(text)
    c.drawString(text, x - w / 2, y, font, fill(rgb))


def render_sheet(path, W=2400, H=1350):
    surf = new_surface(W, H)
    c = surf.getCanvas()
    c.drawRect(skia.Rect(0, 0, W, H), linear_gradient((0, 0), (0, H), [(0, hexc("#ece8e0"), 1), (1, hexc("#d4cec3"), 1)]))
    st = Style(INK, INK_FAR, rim=hexc("#3b3f47"))
    ground = 600
    c.drawLine(60, ground, W - 60, ground, stroke(hexc("#b9b2a6"), 2))

    soldier = make_soldier(hero=True)
    bg = make_soldier(hero=False)
    boy = make_boy()
    hood = make_hooded()
    sp = soldier_poses(soldier)
    bgp = soldier_poses(bg)

    # --- row 1: characters -------------------------------------------------
    soldier.draw(c, sp["stand"], st, x=220, y=ground)
    label(c, 220, ground + 50, "Soldier")

    soldier.draw(c, dict(sp["stand"], helmet="off"), st, x=500, y=ground)
    c.save(); c.translate(610, ground - 2); c.rotate(-8); c.drawPath(soldier.helm, st.paint); c.restore()
    label(c, 540, ground + 50, "Helmet off (separate piece)")

    soldier.draw(c, sp["kneel"], st, x=860, y=ground)
    label(c, 860, ground + 50, "Kneel (IK legs)")

    boy.draw(c, {}, st, x=1080, y=ground)
    label(c, 1080, ground + 50, "Boy")

    hood.draw(c, {"cloak_sway": 0.0}, st, x=1290, y=ground)
    hood.draw(c, {"cloak_sway": 1.0, "walk": 1.0, "hem_phase": 1.2, "arm_n_u": -10}, st, x=1470, y=ground, facing=-1)
    label(c, 1380, ground + 50, "Hooded figures (still / walking)")

    bg.draw(c, bgp["attention"], st, x=1700, y=ground)
    bg.draw(c, bgp["salute"], st, x=1880, y=ground)
    bg.draw(c, bgp["drill_thrust"], st, x=2120, y=ground)
    label(c, 1900, ground + 50, "Courtyard soldiers: attention / salute / drill")

    # --- row 2: boat with everyone in it, props ----------------------------
    g2 = 1150
    sea = linear_gradient((0, g2 - 40), (0, H), [(0, hexc("#c9c6bf"), 1), (1, hexc("#b8b4ac"), 1)])
    c.drawRect(skia.Rect(60, g2 - 30, 1100, g2 + 120), sea)
    bx, by, bs = 580, g2 - 10, 0.95
    # rower standing on the stern, soldier sitting mid-ships, boy at the bow
    rower_x = bx - 330 * bs
    w = hood.draw(c, {"ik_arm_n": (60, -250), "ik_arm_f": (50, -262), "cloak_sway": 0.3},
                  st, x=rower_x, y=by - 30 * bs, scale=bs * 0.92)
    h1 = hood.point(w, "hand_n", (0, 8), x=rower_x, y=by - 30 * bs, scale=bs * 0.92)
    draw_oar(c, h1[0] + 6, h1[1] - 4, bx - 560 * bs, by + 60 * bs, bs, INK)
    seat = gunwale_y(-40) * bs + by
    H = soldier.hip_height
    soldier.draw(c, {"root": (0, -16, 0), "torso": 4, "ik_leg_n": (78, 26), "ik_leg_f": (66, 26),
                     "arm_n_u": -30, "arm_n_l": -50, "arm_f_u": -20, "arm_f_l": -50},
                 st, x=bx - 40 * bs, y=seat, scale=bs * 0.92)
    boy.draw(c, {"root": (0, -8, 0), "ik_leg_n": (44, 30), "ik_leg_f": (38, 30), "arm_n_u": 20,
                 "arm_n_l": -40, "head": 6},
             st, x=bx + 300 * bs, y=gunwale_y(300) * bs + by, scale=bs * 0.92, facing=-1)
    draw_boat(c, bx, by, bs, INK)
    label(c, 580, g2 + 100, "Narrow boat: rower at the stern with one oar, soldier mid-ships, boy at the bow")

    draw_box_side(c, 1200, g2 - 160, 0.9, INK, lid_open=0.0)
    draw_box_side(c, 1200, g2 - 20, 0.9, INK, lid_open=1.0)
    label(c, 1200, g2 + 100, "Box (side)")

    draw_box_closeup(c, 1430, g2 - 200, 200, lid_closed=0.0, glint=1.0, light=0.6)
    draw_box_closeup(c, 1660, g2 - 200, 200, lid_closed=0.8, glint=1.0, light=0.6)
    draw_box_closeup(c, 1545, g2 - 10, 200, lid_closed=1.0, glint=1.0, light=0.6)
    label(c, 1545, g2 + 100, "Box close-up: open / closing / shut")

    c.drawRect(skia.Rect(1820, g2 - 330, 2340, g2 + 60), fill(hexc("#2a2c30")))
    draw_pendant(c, 1960, g2 - 300, 0, scale=6.0, glint=1.0, cord_len=30)
    draw_pendant(c, 2230, g2 - 300, 18, scale=3.0, glint=0.4, cord_len=40)
    label(c, 2080, g2 + 100, "Pendant (glint full / faint) - the only colour")

    label(c, W / 2, 60, "CARRY - character & prop sheet (silhouette rigs)", size=34, rgb=hexc("#2b2925"))
    img = surf.makeImageSnapshot()
    img.save(path, skia.kPNG)
    return path


def render_style_frames(path, W=1920, H=1080):
    """Two mood frames side by side (each half size): dawn courtyard / boat in fog."""
    from .backgrounds import (DAWN, FOG, Cam, courtyard_ground, courtyard_walls, dawn_sky, far_shapes, fog_bands,
                              fog_sky, keep_far, layer, water_ripples)
    from .core import mix
    surf = new_surface(W, H // 2)
    c = surf.getCanvas()
    soldier = make_soldier(True)
    bg = make_soldier(False)
    boy = make_boy()
    hood = make_hooded()
    sp, bgp = soldier_poses(soldier), soldier_poses(bg)

    # ---- A: courtyard at dawn
    c.save()
    c.clipRect(skia.Rect(0, 0, W / 2, H / 2))
    cam = Cam(W=W / 2, H=H / 2)
    layer(c, cam, 0.2, dawn_sky)
    layer(c, cam, 0.4, keep_far)
    layer(c, cam, 0.7, courtyard_walls)
    layer(c, cam, 1.0, courtyard_ground)
    c.save()
    cam.apply(c)
    far_st = Style(DAWN["figures"], rim=mix(DAWN["figures"], DAWN["horizon"], 0.3), rim_w=2)
    for row, (y, sc) in enumerate([(800, 0.5), (850, 0.58)]):
        for i in range(7):
            x = 260 + i * 150 + row * 70
            pose = bgp["drill_thrust"] if (i + row) % 2 == 0 else bgp["drill_guard"]
            bg.draw(c, pose, far_st, x=x, y=y, scale=sc)
    near_st = Style(INK, INK_FAR, rim=mix(INK, DAWN["horizon"], 0.25))
    bg.draw(c, bgp["salute"], Style(hexc("#121318"), INK_FAR, rim=mix(INK, DAWN["horizon"], 0.2)), x=1350, y=960, scale=0.85, facing=-1)
    soldier.draw(c, {"ik_leg_n": (40, -12), "ik_leg_f": (-46, -6), "foot_f_world": 8, "arm_n_u": 16, "arm_f_u": -14,
                     "root": (0, -soldier.hip_height + 4, 0)}, near_st, x=1600, y=1010, scale=1.0)
    c.restore()
    c.restore()

    # ---- B: the boat in fog
    c.save()
    c.translate(W / 2, 0)
    c.clipRect(skia.Rect(0, 0, W / 2, H / 2))
    cam = Cam(W=W / 2, H=H / 2)
    hz = 560
    layer(c, cam, 0.2, fog_sky, hz)
    layer(c, cam, 0.3, far_shapes, hz)
    layer(c, cam, 0.5, fog_bands, 0, hz - 60, hz + 40, FOG, 0.6)
    c.save()
    cam.apply(c)
    water_ripples(c, 0, hz)
    boat_st = Style(hexc("#15171a"), hexc("#272a2f"), haze_rgb=FOG["fog"], haze=0.08,
                    rim=hexc("#4b5056"))
    bx, by, bs = 980, 760, 0.9

    def group(c):
        w = hood.draw(c, {"ik_arm_n": (70, -250), "ik_arm_f": (58, -262), "cloak_sway": 0.3},
                      boat_st, x=bx - 330 * bs, y=by - 30 * bs, scale=bs * 0.92)
        h1 = hood.point(w, "hand_n", (0, 8), x=bx - 330 * bs, y=by - 30 * bs, scale=bs * 0.92)
        draw_oar(c, h1[0] + 6, h1[1] - 4, bx - 560 * bs, by + 60 * bs, bs, boat_st.near)
        soldier.draw(c, {"root": (0, -16, 0), "torso": 4, "ik_leg_n": (78, 26), "ik_leg_f": (66, 26), "sword": 50,
                         "arm_n_u": -30, "arm_n_l": -50, "arm_f_u": -20, "arm_f_l": -50},
                     boat_st, x=bx - 40 * bs, y=gunwale_y(-40) * bs + by, scale=bs * 0.92)
        boy.draw(c, {"root": (0, -8, 0), "ik_leg_n": (44, 30), "ik_leg_f": (38, 30), "arm_n_u": 20,
                     "arm_n_l": -40, "head": 6},
                 boat_st, x=bx + 300 * bs, y=gunwale_y(300) * bs + by, scale=bs * 0.92, facing=-1)
        draw_boat(c, bx, by, bs, boat_st.near)

    # reflection
    rp = skia.Paint(Alphaf=0.22)
    rp.setImageFilter(skia.ImageFilters.Blur(4, 2))
    c.saveLayer(None, rp)
    c.translate(0, 2 * (by + 8 * bs))
    c.scale(1, -1)
    group(c)
    c.restore()
    group(c)
    fog_bands(c, 0, hz + 120, 1100, FOG, 0.35, seed=7)
    c.restore()
    c.restore()
    surf.makeImageSnapshot().save(path, skia.kPNG)
    return path
