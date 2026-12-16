#!/usr/bin/env python3
"""
Carry - motion-comic renderer.

Turns the stills listed in shots.json into a finished MP4:
camera moves, fog, boat bob, shake, pendant layer, transitions, title,
film grain, music + voice + SFX with ducking.

Usage:
    python render.py preview                 # 1280x720, fast, with burn-in
    python render.py final                   # 1920x1080
    python render.py preview --shots 08-12   # only some shots
    python render.py still 21:2.0            # one PNG frame (shot 21, 2.0s in)
    python render.py status                  # asset report + timeline, no render
    python render.py sheet                   # character / prop sheet + style frames (PNG)

Missing images become placeholder cards; missing audio becomes silence.
Nothing in this script should fail just because an asset is missing.
"""

import argparse
import json
import math
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import textwrap
import time
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"]
AUDIO_EXTS = [".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".aif", ".aiff"]
SR = 48000  # audio sample rate


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

def skia_black():
    import skia
    return skia.Color4f(0, 0, 0, 1)


def log(*a):
    print(*a, flush=True)


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def ease(p, kind="sine"):
    p = clamp(p)
    if kind == "linear":
        return p
    if kind == "cubic":
        return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
    if kind == "quad":
        return 2 * p * p if p < 0.5 else 1 - (-2 * p + 2) ** 2 / 2
    return 0.5 - 0.5 * math.cos(math.pi * p)  # sine (default, gentlest)


def ramp(t, start, end, kind="sine"):
    """0 before start, 1 after end, eased in between."""
    if end <= start:
        return 1.0 if t >= start else 0.0
    return ease((t - start) / (end - start), kind)


def find_file(folder, name, exts):
    """Return path to name in folder, trying alternative extensions. None if missing."""
    if not name:
        return None
    path = os.path.join(folder, name)
    if os.path.isfile(path):
        return path
    stem = os.path.splitext(path)[0]
    for e in exts:
        for cand in (stem + e, stem + e.upper()):
            if os.path.isfile(cand):
                return cand
    return None


def find_font(preferred=None, fonts_dir=None, serif=False):
    cands = []
    if preferred:
        cands += [preferred, os.path.join(fonts_dir or "", preferred)]
    if serif:
        cands += ["/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
                  "/Library/Fonts/Georgia.ttf", "C:/Windows/Fonts/georgia.ttf"]
    cands += ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
              "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "C:/Windows/Fonts/arial.ttf"]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def load_font(path, size):
    try:
        if path:
            return ImageFont.truetype(path, int(size))
    except Exception:
        pass
    try:
        return ImageFont.load_default(size=int(size))
    except TypeError:
        return ImageFont.load_default()


def rgb01(c):
    return np.array(c[:3], dtype=np.float32) / 255.0


# --------------------------------------------------------------------------
# config + timeline
# --------------------------------------------------------------------------

class Shot:
    def __init__(self, d, index, cfg):
        self.d = d
        self.index = index
        self.id = str(d.get("id", f"{index + 1:02d}"))
        files = d.get("files") or ([d["file"]] if d.get("file") else [])
        self.files = files
        self.name = d.get("name") or (os.path.splitext(files[0])[0] if files else f"{self.id}_{d.get('motion', 'shot')}")
        self.duration = float(d.get("duration", 4))
        self.notes = d.get("notes", "")
        self.motion = d.get("motion", "")
        tr = d.get("transition_in", "cut")
        if isinstance(tr, str):
            tr = {"type": tr}
        self.tr_type = tr.get("type", "cut")
        default_d = {"cut": 0.0, "crossfade": 1.0, "fade_from_black": 2.0,
                     "fade_through_white": 2.0, "fade_through_black": 2.0}.get(self.tr_type, 1.0)
        self.tr_dur = float(tr.get("duration", default_d)) if self.tr_type != "cut" else 0.0
        self.start = 0.0
        # visible window (extends into neighbours during crossfades)
        self.vis_start = 0.0
        self.vis_end = 0.0
        self.fade_out_white = None  # (start, end) in global time, for fade_through_white out
        self.fade_out_black = None

    @property
    def end(self):
        return self.start + self.duration


def load_config(path):
    with open(path) as f:
        try:
            cfg = json.load(f)
        except json.JSONDecodeError as e:
            sys.exit(f"shots.json is not valid JSON: {e}")
    return cfg


def build_timeline(cfg):
    shots = [Shot(d, i, cfg) for i, d in enumerate(cfg["shots"])]
    t = 0.0
    for s in shots:
        s.start = t
        t += s.duration
    total = t
    for i, s in enumerate(shots):
        s.vis_start, s.vis_end = s.start, s.end
    for i, s in enumerate(shots):
        prev = shots[i - 1] if i > 0 else None
        if s.tr_type == "crossfade" and prev is not None:
            half = min(s.tr_dur / 2, prev.duration / 2, s.duration / 2)
            s.tr_dur = 2 * half
            s.vis_start = s.start - half
            prev.vis_end = prev.end + half
        elif s.tr_type in ("fade_through_white", "fade_through_black") and prev is not None:
            half = min(s.tr_dur / 2, prev.duration / 2, s.duration / 2)
            s.tr_dur = 2 * half
            if s.tr_type == "fade_through_white":
                prev.fade_out_white = (prev.end - half, prev.end)
            else:
                prev.fade_out_black = (prev.end - half, prev.end)
    return shots, total


def shot_by_id(shots, sid):
    for s in shots:
        if s.id == str(sid):
            return s
    return None


# --------------------------------------------------------------------------
# placeholders
# --------------------------------------------------------------------------

PH_SIZE = 1920  # placeholder cards are square like the real stills


def make_placeholder(shot, filename, sans_font):
    img = Image.new("RGB", (PH_SIZE, PH_SIZE), (44, 44, 46))
    dr = ImageDraw.Draw(img)
    # faint grid so camera moves are visible
    for k in range(0, PH_SIZE + 1, 120):
        c = (58, 58, 61) if k % 480 else (72, 72, 76)
        dr.line([(k, 0), (k, PH_SIZE)], fill=c, width=2)
        dr.line([(0, k), (PH_SIZE, k)], fill=c, width=2)
    cx = cy = PH_SIZE // 2
    dr.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], outline=(110, 110, 115), width=3)
    f_big = load_font(sans_font, 120)
    f_mid = load_font(sans_font, 52)
    f_small = load_font(sans_font, 38)
    y = cy - 220
    dr.text((cx, y), f"SHOT {shot.id}", font=f_big, fill=(255, 255, 255), anchor="mm")
    y += 120
    dr.text((cx, y), os.path.splitext(filename)[0] if filename else shot.name, font=f_mid,
            fill=(230, 230, 230), anchor="mm")
    y += 80
    for line in textwrap.wrap(shot.notes or "", 48):
        dr.text((cx, y), line, font=f_mid, fill=(255, 255, 255), anchor="mm")
        y += 66
    y += 20
    meta = f"{shot.duration:g}s  ·  {shot.motion}" if shot.motion else f"{shot.duration:g}s"
    dr.text((cx, y), meta, font=f_small, fill=(170, 170, 175), anchor="mm")
    y += 56
    dr.text((cx, y), f"PLACEHOLDER: images/{filename} missing" if filename else "PLACEHOLDER",
            font=f_small, fill=(200, 140, 120), anchor="mm")
    return img



# --------------------------------------------------------------------------
# effects: fog, motion oscillators, shake, pendant, grain, vignette
# --------------------------------------------------------------------------

DEFAULT_FOG_LAYERS = [
    # scale = feature size as fraction of frame width; speed = 1080p px/s (x, y)
    {"scale": 0.55, "aniso": 3.6, "speed": [6.0, 0.5], "weight": 0.45, "seed": 11},
    {"scale": 0.26, "aniso": 3.2, "speed": [12.0, -0.7], "weight": 0.35, "seed": 23},
    {"scale": 0.11, "aniso": 2.4, "speed": [21.0, 1.0], "weight": 0.20, "seed": 37},
]


def gaussian_noise_texture(h, w, sigma_px, aniso, seed):
    """Tileable smooth noise (zero mean, unit std) made by low-pass filtering white noise in Fourier space."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal((h, w)).astype(np.float32)
    F = np.fft.rfft2(white)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    sx, sy = sigma_px * aniso, sigma_px
    filt = np.exp(-2 * math.pi ** 2 * ((sx * fx) ** 2 + (sy * fy) ** 2))
    out = np.fft.irfft2(F * filt, s=(h, w)).astype(np.float32)
    out -= out.mean()
    out /= out.std() + 1e-8
    return out


class FogField:
    """Layered drifting fog, computed at half resolution and upscaled (fog is soft anyway)."""

    def __init__(self, W, H, layers=None):
        self.W, self.H = W, H
        self.w2, self.h2 = max(16, W // 2), max(16, H // 2)
        self.k2 = self.h2 / 1080.0
        self.layers = []
        for L in (layers or DEFAULT_FOG_LAYERS):
            sigma = L["scale"] * self.w2 / 4.0
            tex = gaussian_noise_texture(self.h2, self.w2, sigma, L.get("aniso", 2.0), L.get("seed", 1))
            self.layers.append((tex, L["speed"], L["weight"]))
        wsum = math.sqrt(sum(l[2] ** 2 for l in self.layers))
        self.norm = 1.0 / (wsum * 1.8)
        yy = np.linspace(-1, 1, self.h2, dtype=np.float32)[:, None]
        self.ygrad = np.broadcast_to(yy, (self.h2, self.w2))

    def sample(self, t, speed_mult=1.0):
        acc = np.zeros((self.h2, self.w2), np.float32)
        for tex, (vx, vy), wgt in self.layers:
            ox = vx * self.k2 * t * speed_mult
            oy = vy * self.k2 * t * speed_mult
            ix, fx = int(math.floor(ox)), ox - math.floor(ox)
            iy = int(round(oy))
            a = np.roll(tex, (iy, ix), axis=(0, 1))
            b = np.roll(a, 1, axis=1)
            acc += wgt * (a * (1 - fx) + b * fx)
        return np.clip(0.5 + acc * self.norm, 0.0, 1.0)

    def alpha(self, t, density, haze, bottom_bias, speed_mult=1.0):
        v = self.sample(t, speed_mult)
        v = v * v * (3 - 2 * v)  # smoothstep: wispier contrast
        a = density * (haze + (1 - haze) * v) * (1 + bottom_bias * self.ygrad)
        np.clip(a, 0, 1, out=a)
        img = Image.fromarray(a, mode="F").resize((self.W, self.H), Image.BILINEAR)
        return np.asarray(img, np.float32)[..., None]


def oscillator(o, t, k):
    """Gentle periodic motion -> (dx, dy, rot_deg). o: {x_px, y_px, rot_deg, period}"""
    P = max(0.1, float(o.get("period", 4.0)))
    w = 2 * math.pi * t / P
    dy = o.get("y_px", 0) * k * math.sin(w)
    # sideways drift runs at half speed when there is also vertical bob (feels like a hull rocking)
    xw = w * 0.5 + 1.3 if o.get("y_px") and o.get("y_px", 0) >= o.get("x_px", 0) else w
    dx = o.get("x_px", 0) * k * math.sin(xw)
    rot = o.get("rot_deg", 0) * math.sin(w + 0.9)
    return dx, dy, rot


def shake_offset(sh, lt, k):
    """Short decaying camera shake -> (dx, dy, rot_deg)."""
    tau = lt - sh.get("at", 0)
    dur = sh.get("duration", 1.0)
    if tau < 0 or tau > dur:
        return 0.0, 0.0, 0.0
    env = math.exp(-4.0 * tau / dur) * min(1.0, tau / 0.04)
    f = sh.get("freq", 6.0)
    A = sh.get("amp_px", 8) * k * env
    w = 2 * math.pi * f * tau
    dx = A * (0.6 * math.sin(w + 0.3) + 0.4 * math.sin(1.73 * w + 1.1))
    dy = A * (0.6 * math.sin(1.21 * w + 2.0) + 0.4 * math.sin(2.31 * w + 0.4))
    rot = sh.get("rot_deg", 0.3) * env * math.sin(0.83 * w + 0.7)
    return dx, dy, rot


def pendant_angle(pd, lt):
    """Damped pendulum: held at start_angle until release, then decaying swings + slight settle sway."""
    th0 = pd.get("start_angle", 30.0)
    rel = pd.get("release_at", 0.5)
    if lt < rel:
        return th0
    tau = lt - rel
    P = pd.get("period", 1.25)
    dec = pd.get("decay", 1.9)
    main = th0 * math.exp(-tau / dec) * math.cos(2 * math.pi * tau / P)
    sway = pd.get("settle_sway_deg", 2.0) * math.sin(2 * math.pi * tau / pd.get("settle_period", 3.2)) \
        * (1 - math.exp(-tau / dec))
    return main + sway


def make_pendant_standin():
    """Drawn stand-in for layers/pendant_cutout.png: leather cord + carved stone tag."""
    img = Image.new("RGBA", (240, 720), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    dr.line([(120, 0), (120, 430)], fill=(112, 76, 46, 255), width=7)
    dr.ellipse([104, 408, 136, 440], outline=(112, 76, 46, 255), width=6)
    dr.rounded_rectangle([66, 432, 174, 680], radius=10, fill=(134, 132, 124, 255), outline=(82, 80, 76, 255), width=4)
    runes = [[(95, 470), (120, 500), (145, 470)], [(120, 500), (120, 560)], [(92, 590), (148, 590)],
             [(100, 615), (140, 650)], [(140, 615), (100, 650)]]
    for r in runes:
        dr.line(r, fill=(70, 68, 64, 255), width=5)
    return img


# --------------------------------------------------------------------------
# renderer (one instance per worker process)
# --------------------------------------------------------------------------

class Renderer:
    def __init__(self, cfg, mode, opts=None):
        self.cfg = cfg
        self.opts = opts or {}
        m = cfg["modes"][mode]
        self.mode = mode
        self.W, self.H = int(m["width"]), int(m["height"])
        self.k = self.H / 1080.0  # px scale relative to 1080p
        self.fps = float(cfg.get("fps", 24))
        self.burn_in = bool(m.get("burn_in", False))
        self.resample = Image.BICUBIC if m.get("resample", "bicubic") == "bicubic" else Image.BILINEAR
        p = cfg.get("paths", {})
        self.dir_images = os.path.join(ROOT, p.get("images", "images"))
        self.dir_layers = os.path.join(ROOT, p.get("layers", "layers"))
        self.dir_fonts = os.path.join(ROOT, p.get("fonts", "fonts"))
        look = cfg.get("look", {})
        self.white = rgb01(look.get("white", [255, 255, 255]))
        self.ease_kind = look.get("ease", "sine")
        self.shots, self.total = build_timeline(cfg)
        self.sans = find_font(None)
        self._img_cache = {}
        self._title_cache = {}
        self.burn_font = load_font(self.sans, max(14, int(22 * self.k)))
        self.sub_font = load_font(find_font(None, serif=False), max(16, int(30 * self.k)))
        self.subs = self.build_subtitles(cfg)
        self._sub_cache = {}
        self.fog_presets = cfg.get("fog_presets", {})
        self.bob_default = cfg.get("bob_default", {"y_px": 5, "x_px": 1.5, "rot_deg": 0.45, "period": 4.2})
        self._fog = None
        self._pendant_cache = {}
        # grain: a few pre-made soft monochrome grain frames
        self.grain_strength = float(look.get("grain", 0.0)) if not self.opts.get("no_grain") else 0.0
        self.grain = []
        if self.grain_strength > 0:
            rng = np.random.default_rng(7)
            gh, gw = max(8, int(self.H / 1.5)), max(8, int(self.W / 1.5))
            for _ in range(8):
                g = rng.standard_normal((gh, gw)).astype(np.float32)
                g = np.asarray(Image.fromarray(g, mode="F").resize((self.W, self.H), Image.BILINEAR))
                self.grain.append((g / (g.std() + 1e-6))[..., None])
        # vignette
        v = float(look.get("vignette", 0.0))
        yy, xx = np.mgrid[-1:1:complex(0, self.H), -1:1:complex(0, self.W)].astype(np.float32)
        r2 = (xx ** 2 + yy ** 2) / 2.0
        self.vignette = (1.0 - v * r2 ** 1.3)[..., None].astype(np.float32) if v > 0 else None

    # ---- assets -------------------------------------------------------
    def shot_image(self, shot, idx=0):
        key = (shot.id, idx)
        if key in self._img_cache:
            return self._img_cache[key]
        fname = shot.files[idx] if idx < len(shot.files) else None
        img = None
        path = find_file(self.dir_images, fname, IMAGE_EXTS)
        if path:
            try:
                img = Image.open(path).convert("RGB")
            except Exception as e:
                log(f"  ! could not read {path}: {e} - using placeholder")
        if img is None:
            img = make_placeholder(shot, fname, self.sans)
        if len(self._img_cache) > 8:
            self._img_cache.clear()
        self._img_cache[key] = img
        return img

    @property
    def fog(self):
        if self._fog is None:
            self._fog = FogField(self.W, self.H, self.cfg.get("fog_layers"))
        return self._fog

    def fog_settings(self, shot):
        f = shot.d.get("fog")
        if not f:
            return None
        if isinstance(f, str):
            f = {"preset": f}
        base = dict(self.fog_presets.get(f.get("preset", ""), {}))
        base.update({k: v for k, v in f.items() if k != "preset"})
        return base

    def apply_fog(self, shot, t, lt, frame):
        fs = self.fog_settings(shot)
        if not fs or self.opts.get("no_fog"):
            return frame
        dens = fs.get("density", 0.3)
        haze = fs.get("haze", 0.3)
        rp = fs.get("ramp")
        if rp:
            p = ramp(lt, rp.get("start", 0), rp.get("end", shot.duration), "sine")
            dens = dens + (rp.get("density", dens) - dens) * p
            haze = haze + (rp.get("haze", 1.0) - haze) * p
        if dens <= 0:
            return frame
        a = self.fog.alpha(t, dens, haze, fs.get("bottom_bias", 0.0), fs.get("speed", 1.0))
        col = rgb01(fs.get("color", [210, 214, 218]))
        return frame * (1 - a) + col * a

    def motion_offsets(self, shot, t, lt):
        """Sum of bob + sway + shake -> (dx, dy, rot), and the max margins they need (mx, my)."""
        dx = dy = rot = 0.0
        amp_x = amp_y = amp_r = 0.0
        oscs = []
        b = shot.d.get("bob")
        if b and not self.opts.get("no_bob"):
            o = dict(self.bob_default)
            if isinstance(b, dict):
                o.update(b)
            oscs.append(o)
        sw = shot.d.get("sway")
        if sw:
            oscs.append(sw)
        for o in oscs:
            x, y, r = oscillator(o, t, self.k)
            dx, dy, rot = dx + x, dy + y, rot + r
            amp_x += abs(o.get("x_px", 0)) * self.k
            amp_y += abs(o.get("y_px", 0)) * self.k
            amp_r += abs(o.get("rot_deg", 0))
        sh = shot.d.get("shake")
        if sh:
            x, y, r = shake_offset(sh, lt, self.k)
            dx, dy, rot = dx + x, dy + y, rot + r
            amp_x += sh.get("amp_px", 8) * self.k
            amp_y += sh.get("amp_px", 8) * self.k
            amp_r += abs(sh.get("rot_deg", 0.3))
        th = math.radians(amp_r)
        mx = amp_x + (self.H / 2) * math.sin(th) + (self.W / 2) * (1 - math.cos(th)) + (2 if amp_r or amp_x else 0)
        my = amp_y + (self.W / 2) * math.sin(th) + (2 if amp_r or amp_y else 0)
        return (dx, dy, rot), (mx, my)

    def pendant_layer(self, pd, src_h):
        key = (pd.get("file"), pd.get("height", 0.3), src_h)
        if key not in self._pendant_cache:
            path = find_file(self.dir_layers, pd.get("file"), IMAGE_EXTS)
            img = None
            if path:
                try:
                    img = Image.open(path).convert("RGBA")
                except Exception as e:
                    log(f"  ! could not read {path}: {e} - using drawn stand-in")
            if img is None:
                img = make_pendant_standin()
            th = max(4, int(pd.get("height", 0.3) * src_h))
            tw = max(2, int(img.width * th / img.height))
            self._pendant_cache[key] = img.resize((tw, th), Image.LANCZOS)
        return self._pendant_cache[key]

    def composite_pendant(self, src, pd, lt):
        iw, ih = src.size
        P = self.pendant_layer(pd, ih)
        pw, ph = P.size
        ax, ay = pd.get("anchor", [0.5, 0.0])
        Ax, Ay = ax * pw, ay * ph
        R = int(math.ceil(max(math.hypot(cx - Ax, cy - Ay) for cx in (0, pw) for cy in (0, ph)))) + 2
        phi = math.radians(pendant_angle(pd, lt))
        c, sn = math.cos(phi), math.sin(phi)
        # patch (x,y) -> layer coords: A + Rot(-phi) * ((x,y) - R)
        data = (c, sn, Ax - R * (c + sn), -sn, c, Ay - R * (c - sn))
        patch = P.transform((2 * R, 2 * R), Image.AFFINE, data, resample=Image.BICUBIC)
        px, py = pd.get("pivot", [0.5, 0.4])
        out = src.copy()
        out.paste(patch, (int(round(px * iw - R)), int(round(py * ih - R))), patch)
        return out

    # ---- camera -------------------------------------------------------
    def camera_at(self, shot, t):
        """Eased camera (zoom, x, y) for global time t."""
        cam = shot.d.get("camera", {})
        a = cam.get("from", {"zoom": 1.0, "x": 0.5, "y": 0.5})
        b = cam.get("to", a)
        span = max(1e-6, shot.vis_end - shot.vis_start)
        p = ease((t - shot.vis_start) / span, cam.get("ease", self.ease_kind))
        lerp = lambda k, dv: a.get(k, dv) + (b.get(k, a.get(k, dv)) - a.get(k, dv)) * p
        return lerp("zoom", 1.0), lerp("x", 0.5), lerp("y", 0.5)

    def render_camera(self, src, zoom, cx, cy, dx=0.0, dy=0.0, rot_deg=0.0, margin=(0.0, 0.0)):
        """Affine-sample src into a WxH frame. dx/dy in output px, rotation about frame centre."""
        W, H = self.W, self.H
        iw, ih = src.size
        s0 = max(W / iw, H / ih)  # cover-fit scale
        # extra zoom so bob/shake/rotation never reveal edges
        mx, my = margin
        s_min = max((W + 2 * mx) / iw, (H + 2 * my) / ih)
        k_extra = max(1.0, s_min / s0)
        s = s0 * zoom * k_extra
        hx = (W / 2 + mx) / s
        hy = (H / 2 + my) / s
        Cx = clamp(cx * iw, hx, iw - hx) if iw > 2 * hx else iw / 2
        Cy = clamp(cy * ih, hy, ih - hy) if ih > 2 * hy else ih / 2
        th = math.radians(rot_deg)
        c, sn = math.cos(th), math.sin(th)
        ox, oy = W / 2 + dx, H / 2 + dy
        a_ = c / s
        b_ = sn / s
        d_ = -sn / s
        e_ = c / s
        c_ = Cx - (ox * c + oy * sn) / s
        f_ = Cy - (-ox * sn + oy * c) / s
        out = src.transform((W, H), Image.AFFINE, (a_, b_, c_, d_, e_, f_), resample=self.resample)
        return np.asarray(out, dtype=np.float32) * (1.0 / 255.0)

    # ---- one shot -----------------------------------------------------
    def render_shot(self, shot, t):
        """Render shot at global time t -> float32 HxWx3 in 0..1."""
        lt = t - shot.start  # local time (may be negative during an incoming crossfade)
        d = shot.d
        W, H = self.W, self.H

        if d.get("scene"):
            frame = self.render_scene(shot, t, lt)
            frame = self.apply_fog(shot, t, lt, frame)
            if self.vignette is not None and d.get("vignette", True):
                frame = frame * self.vignette
        elif d.get("background") and not shot.files:
            bg = d["background"]
            col = self.white if bg == "white" else (np.zeros(3, np.float32) if bg == "black" else rgb01(bg))
            frame = np.empty((H, W, 3), np.float32)
            frame[:] = col
        else:
            src = self.shot_image(shot, 0)
            xf = d.get("image_crossfade")
            if xf and len(shot.files) > 1:
                a = ramp(lt, xf["start"], xf["start"] + xf["duration"], "sine")
                if a > 0:
                    src2 = self.shot_image(shot, 1)
                    if src2.size != src.size:
                        src2 = src2.resize(src.size, Image.LANCZOS)
                    src = src2 if a >= 1 else Image.blend(src, src2, a)
            pd = d.get("pendant")
            if pd and not self.opts.get("no_pendant"):
                src = self.composite_pendant(src, pd, lt)
            zoom, cx, cy = self.camera_at(shot, t)
            (dx, dy, rot), margin = self.motion_offsets(shot, t, lt)
            frame = self.render_camera(src, zoom, cx, cy, dx, dy, rot, margin)
            frame = self.apply_fog(shot, t, lt, frame)
            if self.vignette is not None and d.get("vignette", True):
                frame = frame * self.vignette

        frame = self.apply_shot_fades(shot, t, lt, frame)
        return frame

    def render_scene(self, shot, t, lt):
        """Draw a code-animated shot (anim/scenes.py) -> float32 HxWx3."""
        from anim import scenes
        from anim.backgrounds import Cam
        from anim.core import new_surface, surface_to_array
        if getattr(self, "_surface", None) is None:
            self._surface = new_surface(self.W, self.H)
        zoom, x, y = self.camera_at(shot, t)
        dx = dy = rot = 0.0
        sh = shot.d.get("shake")
        if sh:
            dx, dy, rot = shake_offset(sh, lt, self.k)
        cam = Cam(cx=x * 1920.0, cy=y * 1080.0, zoom=zoom, rot=rot, W=self.W, H=self.H, dx=dx, dy=dy)
        ctx = scenes.Ctx(self._surface.getCanvas(), lt=lt, t=t, dur=shot.duration, cam=cam, shot=shot.d,
                         W=self.W, H=self.H)
        ctx.c.clear(skia_black())
        getattr(scenes, shot.d["scene"])(ctx)
        arr = surface_to_array(self._surface)
        return arr[..., :3].astype(np.float32) * (1.0 / 255.0)

    def apply_shot_fades(self, shot, t, lt, frame):
        d = shot.d
        # title text
        if d.get("title"):
            frame = self.draw_title(d["title"], lt, frame)
        # whiteout (e.g. mist to white)
        wo = d.get("whiteout")
        if wo:
            a = ramp(lt, wo["start"], wo["end"], "sine")
            if a > 0:
                frame = frame * (1 - a) + self.white * a
        # transition in
        if shot.tr_type == "fade_from_black":
            a = ramp(lt, 0, shot.tr_dur, "sine")
            frame = frame * a
        elif shot.tr_type in ("fade_through_white", "fade_through_black"):
            a = ramp(lt, 0, shot.tr_dur / 2, "sine")
            col = self.white if shot.tr_type == "fade_through_white" else np.zeros(3, np.float32)
            if a < 1:
                frame = frame * a + col * (1 - a)
        # transition out (to the next shot)
        if shot.fade_out_white:
            a = ramp(t, *shot.fade_out_white, "sine")
            if a > 0:
                frame = frame * (1 - a) + self.white * a
        if shot.fade_out_black:
            a = ramp(t, *shot.fade_out_black, "sine")
            frame = frame * (1 - a)
        # explicit fade out (e.g. end of film)
        fo = d.get("fade_out")
        if fo:
            a = ramp(lt, fo["start"], fo["end"], "sine")
            if a > 0:
                col = self.white if fo.get("to") == "white" else np.zeros(3, np.float32)
                frame = frame * (1 - a) + col * a
        return frame

    def draw_title(self, td, lt, frame):
        key = id(td)
        if key not in self._title_cache:
            size = td.get("size_px", 140) * self.k
            fpath = find_font(td.get("font"), self.dir_fonts, serif=True)
            font = load_font(fpath, size)
            text = td.get("text", "")
            track = td.get("tracking", 0.0) * size
            widths = [font.getlength(ch) for ch in text]
            total_w = sum(widths) + track * max(0, len(text) - 1)
            layer = Image.new("L", (self.W, self.H), 0)
            dr = ImageDraw.Draw(layer)
            x = (self.W - total_w) / 2
            for ch, w in zip(text, widths):
                dr.text((x, self.H / 2), ch, font=font, fill=255, anchor="lm")
                x += w + track
            mask = np.asarray(layer, np.float32)[..., None] / 255.0
            self._title_cache[key] = (mask, rgb01(td.get("color", [40, 40, 40])))
        mask, col = self._title_cache[key]
        fi = td.get("fade_in", [0, 1])
        fo = td.get("fade_out", [1e9, 1e9])
        a = ramp(lt, fi[0], fi[1], "sine") * (1 - ramp(lt, fo[0], fo[1], "sine"))
        if a <= 0:
            return frame
        m = mask * a
        return frame * (1 - m) + col * m

    # ---- burned-in subtitles (final and preview) -----------------------
    def build_subtitles(self, cfg):
        sc = cfg.get("subtitles", {})
        if not sc.get("enabled", False) or self.opts.get("no_subtitles"):
            return []
        out = []
        for v in cfg.get("audio", {}).get("voices", []):
            sub = v.get("subtitle")
            if not sub:
                continue
            sub = sub if isinstance(sub, dict) else {}
            s = shot_by_id(self.shots, str(v.get("shot", "")).zfill(2))
            start = (s.start if s else 0.0) + float(v.get("at", 0))
            text = sub.get("text", v.get("text", ""))
            out.append({"start": start, "end": start + float(sub.get("duration", 4.0)), "text": text})
        self.sub_style = sc
        return out

    def subtitle_layer(self, text):
        if text in self._sub_cache:
            return self._sub_cache[text]
        sc = self.sub_style
        fpath = find_font(sc.get("font"), self.dir_fonts, serif=True)
        font = load_font(fpath, sc.get("size_px", 46) * self.k)
        lines = textwrap.wrap(text, int(sc.get("wrap_chars", 46)))
        lh = sc.get("size_px", 46) * self.k * 1.3
        y0 = self.H * sc.get("y", 0.83) - lh * (len(lines) - 1) / 2
        layer = Image.new("L", (self.W, self.H), 0)
        dr = ImageDraw.Draw(layer)
        for i, line in enumerate(lines):
            dr.text((self.W / 2, y0 + i * lh), line, font=font, fill=255, anchor="mm")
        from PIL import ImageFilter
        off = max(1, int(round(2 * self.k)))
        shadow = layer.filter(ImageFilter.GaussianBlur(sc.get("shadow_blur_px", 6) * self.k))
        shadow = Image.fromarray(np.roll(np.asarray(shadow), (off, off), (0, 1)))
        m_txt = np.asarray(layer, np.float32)[..., None] / 255.0
        m_sh = np.clip(np.asarray(shadow, np.float32)[..., None] / 255.0 * 1.6, 0, 1) * sc.get("shadow_alpha", 0.75)
        col = rgb01(sc.get("color", "#ffffff"))
        self._sub_cache[text] = (m_txt, m_sh, col)
        return self._sub_cache[text]

    def draw_subtitles(self, frame, t):
        for sb in self.subs:
            if sb["start"] <= t < sb["end"]:
                f = self.sub_style.get("fade", 0.6)
                a = ramp(t, sb["start"], sb["start"] + f, "sine") * (1 - ramp(t, sb["end"] - f, sb["end"], "sine"))
                if a <= 0:
                    continue
                m_txt, m_sh, col = self.subtitle_layer(sb["text"])
                frame = frame * (1 - m_sh * a)
                frame = frame * (1 - m_txt * a) + col * (m_txt * a)
        return frame

    # ---- whole frame --------------------------------------------------
    def active_shots(self, t):
        return [s for s in self.shots if s.vis_start <= t < s.vis_end]

    def frame_at(self, t):
        act = self.active_shots(t)
        if not act:
            act = [self.shots[-1]] if t >= self.total else [self.shots[0]]
        frame = self.render_shot(act[0], t)
        for s in act[1:]:
            # s is the incoming shot of a crossfade
            a = ramp(t, s.vis_start, s.vis_start + s.tr_dur, "sine")
            frame = frame * (1 - a) + self.render_shot(s, t) * a
        frame = self.post(frame, t)
        if self.subs:
            frame = self.draw_subtitles(frame, t)
        out = (np.clip(frame, 0, 1) * 255.0 + 0.5).astype(np.uint8)
        if self.burn_in:
            out = self.draw_burn_in(out, t)
        return out

    def post(self, frame, t):
        if self.grain:
            fidx = int(round(t * self.fps))
            g = self.grain[(fidx * 5 + (fidx // 8)) % len(self.grain)]
            frame = frame + g * self.grain_strength
        return frame

    def current_shot(self, t):
        for s in self.shots:
            if s.start <= t < s.end:
                return s
        return self.shots[-1]

    def draw_burn_in(self, out, t):
        img = Image.fromarray(out)
        dr = ImageDraw.Draw(img)
        s = self.current_shot(t)
        missing = self.missing_images(s)
        tag = "  [PLACEHOLDER]" if missing else ""
        txt = f"{s.id}  {s.name}   {t - s.start:4.1f}/{s.duration:g}s   TC {int(t // 60):02d}:{t % 60:05.2f}{tag}"
        pad = int(8 * self.k)
        bbox = dr.textbbox((pad * 2, pad * 2), txt, font=self.burn_font)
        dr.rectangle([bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad], fill=(0, 0, 0))
        dr.text((pad * 2, pad * 2), txt, font=self.burn_font, fill=(255, 255, 255))
        for cue in self.opts.get("voice_cues", []):
            if cue["start"] <= t < cue["end"]:
                label = cue["label"]
                if any(sb["text"] in label for sb in self.subs):
                    continue        # already shown as a real subtitle
                lines = textwrap.wrap(label, 60)
                y = self.H - int(40 * self.k) - len(lines) * int(36 * self.k)
                for line in lines:
                    bb = dr.textbbox((self.W / 2, y), line, font=self.sub_font, anchor="mt")
                    dr.rectangle([bb[0] - pad, bb[1] - pad // 2, bb[2] + pad, bb[3] + pad // 2], fill=(0, 0, 0))
                    dr.text((self.W / 2, y), line, font=self.sub_font, fill=(255, 235, 150), anchor="mt")
                    y += int(36 * self.k)
        return np.asarray(img)

    def missing_images(self, shot):
        return [f for f in shot.files if not find_file(self.dir_images, f, IMAGE_EXTS)]



# --------------------------------------------------------------------------
# audio
# --------------------------------------------------------------------------

def decode_audio(path):
    """Decode any audio file to float32 stereo @48k via ffmpeg. None on failure."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                           capture_output=True, check=True)
        x = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()
        return x if len(x) else None
    except Exception as e:
        log(f"  ! could not decode {path}: {e} - using silence")
        return None


def db(g):
    return 10 ** (g / 20.0)


def cos_ramp(n, up=True):
    r = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, max(1, n), dtype=np.float32))
    return r if up else r[::-1]


def fit_length(x, n, loop):
    if len(x) >= n:
        return x[:n]
    if loop:
        reps = int(math.ceil(n / len(x)))
        return np.tile(x, (reps, 1))[:n]
    out = np.zeros((n, 2), np.float32)
    out[:len(x)] = x
    return out


def apply_fades(x, fade_in=0.0, fade_out=0.0):
    n = len(x)
    fi, fo = min(n, int(fade_in * SR)), min(n, int(fade_out * SR))
    if fi > 0:
        x[:fi] *= cos_ramp(fi, True)[:, None]
    if fo > 0:
        x[n - fo:] *= cos_ramp(fo, False)[:, None]
    return x


def place(bus, x, start_s):
    i0 = int(round(start_s * SR))
    if i0 >= len(bus) or x is None:
        return
    j0 = max(0, -i0)
    i0 = max(0, i0)
    n = min(len(bus) - i0, len(x) - j0)
    if n > 0:
        bus[i0:i0 + n] += x[j0:j0 + n]


class AudioMix:
    def __init__(self, cfg, shots, total):
        self.cfg, self.shots, self.total = cfg, shots, total
        self.dir_audio = os.path.join(ROOT, cfg.get("paths", {}).get("audio", "audio"))
        self.cues = []  # for preview burn-in: {start, end, label}

    def load(self, rel):
        path = find_file(self.dir_audio, rel, AUDIO_EXTS)
        return decode_audio(path) if path else None

    def build(self):
        a = self.cfg.get("audio", {})
        N = int(math.ceil(self.total * SR))
        music = np.zeros((N, 2), np.float32)
        voice = np.zeros((N, 2), np.float32)
        fx = np.zeros((N, 2), np.float32)

        # voices (+ ducking intervals)
        intervals = []
        for v in a.get("voices", []):
            s = shot_by_id(self.shots, str(v.get("shot", "")).zfill(2))
            start = (s.start if s else 0.0) + float(v.get("at", 0))
            x = self.load(v.get("file"))
            text = v.get("text") or os.path.basename(v.get("file", ""))
            if x is not None:
                x = x * db(v.get("gain_db", 0))
                place(voice, x, start)
                dur = len(x) / SR
                intervals.append((start, start + dur))
                self.cues.append({"start": start, "end": start + dur, "label": f"VO: {text}"})
            else:
                est = max(2.5, len(text.split()) / 2.5)
                self.cues.append({"start": start, "end": start + est,
                                  "label": f"VO (missing {v.get('file')}): {text}"})

        # music + ducking
        m = a.get("music")
        if m:
            x = self.load(m.get("file"))
            if x is not None:
                x = fit_length(x, N, m.get("loop", False)) * db(m.get("gain_db", 0))
                x = apply_fades(x, m.get("fade_in", 8.0), m.get("fade_out", 5.0))
                duck = a.get("duck", {})
                depth = np.zeros(N, np.float32)
                att, rel = duck.get("attack", 0.5), duck.get("release", 0.9)
                for (s0, s1) in intervals:
                    env = np.zeros(N, np.float32)
                    i_a, i_s = int((s0 - att) * SR), int(s0 * SR)
                    i_e, i_r = int(s1 * SR), int((s1 + rel) * SR)
                    seg = lambda i0, i1, up: (max(0, i0), min(N, i1), cos_ramp(i1 - i0, up)[max(0, -i0):][:max(0, min(N, i1) - max(0, i0))])
                    b0, b1, r = seg(i_a, i_s, True)
                    env[b0:b1] = r
                    env[max(0, i_s):min(N, i_e)] = 1.0
                    b0, b1, r = seg(i_e, i_r, False)
                    env[b0:b1] = r
                    np.maximum(depth, env, out=depth)
                gain = np.power(10.0, duck.get("db", -8) * depth / 20.0).astype(np.float32)
                music = x * gain[:, None]

        # beds (long loops across several shots, e.g. water under the boat sequence)
        for b in a.get("beds", []):
            s0 = shot_by_id(self.shots, str(b.get("from_shot", "01")).zfill(2))
            s1 = shot_by_id(self.shots, str(b.get("to_shot", b.get("from_shot", "01"))).zfill(2))
            if not s0 or not s1:
                continue
            x = self.load(b.get("file"))
            if x is None:
                continue
            n = int((s1.end - s0.start) * SR)
            x = fit_length(x, n, b.get("loop", True)) * db(b.get("gain_db", 0))
            place(fx, apply_fades(x, b.get("fade_in", 1.0), b.get("fade_out", 2.0)), s0.start)

        # per-shot sfx
        for s in self.shots:
            for e in s.d.get("sfx", []):
                x = self.load(e.get("file"))
                if x is None:
                    continue
                if e.get("length"):
                    x = fit_length(x, int(e["length"] * SR), e.get("loop", False))
                x = apply_fades(x * db(e.get("gain_db", 0)), e.get("fade_in", 0.0), e.get("fade_out", 0.0))
                place(fx, x, s.start + float(e.get("at", 0)))

        mix = music + voice + fx
        peak = float(np.abs(mix).max()) if N else 0.0
        if peak > 0.98:
            log(f"  audio peak {peak:.2f} - normalising to -0.2 dBFS")
            mix *= 0.977 / peak
        return mix

    @staticmethod
    def write_wav(path, x):
        pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------
# asset report
# --------------------------------------------------------------------------

def asset_report(cfg, shots, total):
    p = cfg.get("paths", {})
    dir_images = os.path.join(ROOT, p.get("images", "images"))
    dir_layers = os.path.join(ROOT, p.get("layers", "layers"))
    dir_audio = os.path.join(ROOT, p.get("audio", "audio"))
    lines = [f"Timeline: {len(shots)} shots, {total:.1f}s ({int(total // 60)}:{total % 60:04.1f})", ""]
    placeholders = []
    for s in shots:
        st = []
        for f in s.files:
            ok = find_file(dir_images, f, IMAGE_EXTS)
            st.append(f"{f}: {'ok' if ok else 'MISSING (placeholder)'}")
            if not ok:
                placeholders.append(f"{s.id}  {f}")
        if not s.files:
            st.append("(generated: " + ("title card" if s.d.get("title") else "solid") + ")")
        pd = s.d.get("pendant")
        if pd:
            ok = find_file(dir_layers, pd.get("file"), IMAGE_EXTS)
            st.append(f"layer {pd.get('file')}: {'ok' if ok else 'MISSING (drawn stand-in)'}")
        lines.append(f"  {s.id}  {s.start:6.1f}s  {s.duration:4.1f}s  {s.tr_type:<18} " + "; ".join(st))
    lines.append("")
    a = cfg.get("audio", {})
    aud = []
    if a.get("music"):
        aud.append(a["music"].get("file"))
    aud += [v.get("file") for v in a.get("voices", [])]
    aud += [b.get("file") for b in a.get("beds", [])]
    for s in shots:
        aud += [x.get("file") for x in s.d.get("sfx", [])]
    seen = set()
    lines.append("Audio:")
    for f in aud:
        if not f or f in seen:
            continue
        seen.add(f)
        ok = find_file(dir_audio, f, AUDIO_EXTS)
        lines.append(f"  {f}: {'ok' if ok else 'missing (silence)'}")
    lines.append("")
    lines.append(f"Placeholder shots ({len(placeholders)}):")
    lines += [f"  {x}" for x in placeholders] or ["  none"]
    return "\n".join(lines), placeholders


# --------------------------------------------------------------------------
# video rendering
# --------------------------------------------------------------------------

def ffmpeg_writer(path, W, H, fps, crf, preset):
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-g", str(int(fps * 2)), path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def worker(args):
    cfg, mode, opts, f0, f1, seg_path, counter = args
    r = Renderer(cfg, mode, opts)
    m = cfg["modes"][mode]
    proc = ffmpeg_writer(seg_path, r.W, r.H, r.fps, m.get("crf", 20), cfg.get("x264_preset", "veryfast"))
    for f in range(f0, f1):
        t = f / r.fps
        proc.stdin.write(r.frame_at(t).tobytes())
        with counter.get_lock():
            counter.value += 1
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed on segment {seg_path}")
    return seg_path


def parse_shot_range(spec, shots):
    ids = [s.id for s in shots]
    sel = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            ia, ib = ids.index(a.zfill(2)), ids.index(b.zfill(2))
            sel.update(ids[ia:ib + 1])
        else:
            sel.add(part.zfill(2))
    chosen = [s for s in shots if s.id in sel]
    if not chosen:
        sys.exit(f"--shots {spec}: no matching shots")
    return chosen[0].start, chosen[-1].end


def render_video(cfg, mode, out_path, t0, t1, workers, opts, audio_path=None):
    fps = float(cfg.get("fps", 24))
    f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
    nframes = f1 - f0
    tmp = os.path.join(os.path.dirname(out_path), "_tmp_" + mode)
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    workers = max(1, min(workers, nframes // 24 or 1))
    bounds = [f0 + nframes * i // workers for i in range(workers + 1)]
    counter = mp.Value("i", 0)
    jobs = [(cfg, mode, opts, bounds[i], bounds[i + 1], os.path.join(tmp, f"seg{i:03d}.mp4"), counter)
            for i in range(workers)]
    procs = [mp.Process(target=worker, args=(j,)) for j in jobs]
    t_start = time.time()
    for p in procs:
        p.start()
    tty = sys.stdout.isatty()
    last_pct = -10
    while any(p.is_alive() for p in procs):
        time.sleep(1.0)
        done = counter.value
        el = time.time() - t_start
        eta = el / max(done, 1) * (nframes - done)
        pct = 100 * done / max(1, nframes)
        msg = f"  frames {done}/{nframes}  {pct:5.1f}%  elapsed {el:5.0f}s  eta {eta:5.0f}s "
        if tty:
            print("\r" + msg, end="", flush=True)
        elif pct - last_pct >= 10:
            print(msg, flush=True)
            last_pct = pct
    if tty:
        print()
    for p in procs:
        p.join()
        if p.exitcode != 0:
            sys.exit("A render worker failed (see error above).")
    listfile = os.path.join(tmp, "list.txt")
    with open(listfile, "w") as f:
        for j in jobs:
            f.write(f"file '{j[5]}'\n")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listfile]
    if audio_path:
        cmd += ["-i", audio_path, "-map", "0:v", "-map", "1:a", "-c:a", "aac",
                "-b:a", cfg.get("audio_bitrate", "192k"), "-shortest"]
    cmd += ["-c:v", "copy", "-movflags", "+faststart", out_path]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    log(f"  video done in {time.time() - t_start:.0f}s")


def make_contact(cfg, shots, spec, per, out, opts, tw=480, th=270):
    """A grid: one row per shot, `per` frames across, each labelled with shot + time."""
    chosen = shots
    if spec:
        t0, t1 = parse_shot_range(spec, shots)
        chosen = [s for s in shots if s.start >= t0 - 1e-6 and s.end <= t1 + 1e-6]
    cfg = json.loads(json.dumps(cfg))
    cfg["modes"]["preview"]["burn_in"] = False
    r = Renderer(cfg, "preview", opts)
    sheet = Image.new("RGB", (tw * per, th * len(chosen)), (20, 20, 20))
    dr = ImageDraw.Draw(sheet)
    font = load_font(find_font(None), 16)
    for row, s in enumerate(chosen):
        for k in range(per):
            lt = s.duration * (k + 0.5) / per
            img = Image.fromarray(r.frame_at(s.start + lt)).resize((tw, th), Image.BILINEAR)
            sheet.paste(img, (k * tw, row * th))
            dr.rectangle([k * tw, row * th, k * tw + 110, row * th + 22], fill=(0, 0, 0))
            dr.text((k * tw + 5, row * th + 3), f"{s.id}  {lt:4.1f}s", font=font, fill=(255, 255, 255))
    sheet.save(out)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Render the Carry motion comic.")
    ap.add_argument("mode", choices=["preview", "final", "still", "status", "sheet", "contact"])
    ap.add_argument("at", nargs="?", help="for 'still': SHOT:SECONDS (e.g. 21:2.0) or global seconds")
    ap.add_argument("--config", default=os.path.join(ROOT, "shots.json"))
    ap.add_argument("--shots", help="render only these shots, e.g. 08-12 or 03,05")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--out", help="output file path")
    ap.add_argument("--still-mode", default="final", choices=["preview", "final"])
    ap.add_argument("--per", type=int, default=4, help="contact: frames per shot")
    ap.add_argument("--no-burn-in", action="store_true", help="preview without shot/timecode/voice overlay")
    ap.add_argument("--no-fog", action="store_true")
    ap.add_argument("--no-bob", action="store_true", help="disable bob (sway/shake still apply)")
    ap.add_argument("--no-grain", action="store_true")
    ap.add_argument("--no-subtitles", action="store_true", help="skip burned-in subtitles")
    ap.add_argument("--no-pendant", action="store_true")
    ap.add_argument("--no-audio", action="store_true", help="render a silent track (faster)")
    args = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found. Install it (e.g. apt install ffmpeg / brew install ffmpeg).")

    cfg = load_config(args.config)
    if args.mode == "sheet":
        from anim.sheet import render_sheet, render_style_frames
        rd = os.path.join(ROOT, cfg.get("paths", {}).get("renders", "renders"))
        os.makedirs(rd, exist_ok=True)
        log("wrote " + render_sheet(os.path.join(rd, "character_sheet.png")))
        log("wrote " + render_style_frames(os.path.join(rd, "style_frames.png")))
        return
    shots, total = build_timeline(cfg)
    report, placeholders = asset_report(cfg, shots, total)
    renders = os.path.join(ROOT, cfg.get("paths", {}).get("renders", "renders"))
    os.makedirs(renders, exist_ok=True)
    with open(os.path.join(renders, "asset_report.txt"), "w") as f:
        f.write(report + "\n")
    log(report)
    log("")
    if args.mode == "status":
        return

    if args.no_burn_in:
        for m in cfg["modes"].values():
            m["burn_in"] = False
    opts = {"no_fog": args.no_fog, "no_bob": args.no_bob, "no_grain": args.no_grain, "no_subtitles": args.no_subtitles,
            "no_pendant": args.no_pendant}
    mixer = AudioMix(cfg, shots, total)
    mix = None if args.mode == "still" else (
        np.zeros((int(math.ceil(total * SR)), 2), np.float32) if args.no_audio else mixer.build())
    opts["voice_cues"] = mixer.cues

    if args.mode == "contact":
        out = args.out or os.path.join(renders, f"contact_{(args.shots or 'all').replace(',', '+')}.png")
        make_contact(cfg, shots, args.shots, args.per, out, opts)
        log(f"wrote {out}")
        return

    if args.mode == "still":
        if not args.at:
            sys.exit("usage: render.py still SHOT:SECONDS")
        if ":" in args.at:
            sid, sec = args.at.split(":")
            s = shot_by_id(shots, sid.zfill(2))
            if not s:
                sys.exit(f"no shot {sid}")
            t = s.start + float(sec)
        else:
            t = float(args.at)
        r = Renderer(cfg, args.still_mode, opts)
        out = args.out or os.path.join(renders, f"still_{args.at.replace(':', '_')}.png")
        Image.fromarray(r.frame_at(t)).save(out)
        log(f"wrote {out}")
        return

    t0, t1 = (0.0, total)
    if args.shots:
        t0, t1 = parse_shot_range(args.shots, shots)
    suffix = f"_{args.shots.replace(',', '+')}" if args.shots else ""
    out = args.out or os.path.join(renders, f"carry_{args.mode}{suffix}.mp4")
    m = cfg["modes"][args.mode]
    log(f"Rendering {args.mode} {m['width']}x{m['height']} @ {cfg.get('fps', 24)}fps, "
        f"{t0:.1f}s-{t1:.1f}s -> {out}")
    audio_path = None
    if mix is not None:
        audio_path = os.path.join(renders, f"_mix_{args.mode}.wav")
        i0, i1 = int(round(t0 * SR)), int(round(t1 * SR))
        AudioMix.write_wav(audio_path, mix[i0:i1])
    render_video(cfg, args.mode, out, t0, t1, args.workers, opts, audio_path)
    if audio_path and os.path.exists(audio_path):
        os.remove(audio_path)
    log(f"wrote {out}")


if __name__ == "__main__":
    mp.set_start_method("fork" if hasattr(os, "fork") else "spawn", force=True)
    main()
