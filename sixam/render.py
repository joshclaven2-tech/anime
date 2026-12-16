#!/usr/bin/env python3
"""Render '06:00'.

  python render.py preview                 whole film, 1280x720, quick
  python render.py final                   whole film, 1920x1080
  python render.py preview --shots 01-05   only some shots (ids from shots.json)
  python render.py contact --shots 01-05   a contact sheet PNG (6 frames per shot)
  python render.py still 04c 2.5           one frame of shot 04c at 2.5 s -> renders/still.png

Everything you might want to change (timings, camera moves, sounds) is in shots.json.
Missing sound files are silence, never an error. If audio/sfx/alarm.wav is missing, a simple
digital beep is generated in its place.
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import time

import numpy as np
import skia
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from anim.core import Track, clamp, ease  # noqa: E402
from anim.scenes import SCENES  # noqa: E402

STAGE_W, STAGE_H = 1920, 1080
SR = 48000


def log(*a):
    print(*a, flush=True)


# --------------------------------------------------------------------------
# timeline
# --------------------------------------------------------------------------

class Shot:
    def __init__(self, d, start):
        self.d = d
        self.id = str(d["id"])
        self.scene = d["scene"]
        self.duration = float(d["duration"])
        self.start = start
        self.end = start + self.duration
        self.params = dict(d.get("params", {}))
        self.params.setdefault("dur", self.duration)
        cam = [list(k) for k in d.get("camera", [])]
        # every shot gets at least a gentle eased drift (a slow push of ~1.5%)
        if not cam:
            cam = [[0, 1.0, 960, 540], [self.duration, 1.018, 960, 540]]
        elif len(cam) == 1:
            k = cam[0]
            cam = [k, [self.duration, k[1] * 1.015, k[2], k[3]]]
        self.cam = None
        self.blur = d.get("blur")         # {"samples": 5, "shutter": 0.5, "from": t0, "to": t1}
        if cam:
            # [time, zoom, centre_x, centre_y, (ease)]  in stage pixels (1920x1080)
            self.cam = Track([(k[0], {"z": k[1], "x": k[2], "y": k[3]}, k[4] if len(k) > 4 else "sine") for k in cam])
        self.desat = float(d.get("desat", 0.0))  # 0..1 drains the colour (the ending)
        self.fade_in = float(d.get("fade_in", 0.0))
        self.fade_out = float(d.get("fade_out", 0.0))


def load_config():
    with open(os.path.join(ROOT, "shots.json")) as f:
        cfg = json.load(f)
    shots, t = [], 0.0
    for d in cfg["shots"]:
        if d.get("skip"):
            continue
        s = Shot(d, t)
        shots.append(s)
        t = s.end
    return cfg, shots, t


def shot_at(shots, t):
    for s in shots:
        if s.start <= t < s.end:
            return s
    return shots[-1]


def select_range(spec, shots):
    if not spec:
        return shots
    ids = [s.id for s in shots]
    chosen = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            ia = next(i for i, x in enumerate(ids) if x.startswith(a))
            ib = max(i for i, x in enumerate(ids) if x.startswith(b))
            chosen += shots[ia:ib + 1]
        else:
            chosen += [s for s in shots if s.id == part or s.id.startswith(part)]
    if not chosen:
        sys.exit(f"--shots {spec}: no matching shots")
    seen, out = set(), []
    for s in chosen:
        if s.id not in seen:
            seen.add(s.id)
            out.append(s)
    return sorted(out, key=lambda s: s.start)


# --------------------------------------------------------------------------
# frames
# --------------------------------------------------------------------------

class Renderer:
    def __init__(self, cfg, shots, mode):
        m = cfg["modes"][mode]
        self.W, self.H = int(m["width"]), int(m["height"])
        self.fps = float(cfg.get("fps", 24))
        self.cfg, self.shots = cfg, shots
        look = cfg.get("look", {})
        self.grain_amt = float(look.get("grain", 0.0))
        self.vig_amt = float(look.get("vignette", 0.0))
        self.burn_in = bool(m.get("burn_in", False))
        rng = np.random.default_rng(1)
        self.grain = [rng.normal(0, 1, (self.H, self.W, 1)).astype(np.float32) for _ in range(6)] if self.grain_amt else []
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        r = np.sqrt(((xx - self.W / 2) / (self.W / 2)) ** 2 + ((yy - self.H / 2) / (self.H / 2)) ** 2) / math.sqrt(2)
        self.vig = (1 - self.vig_amt * np.clip((r - 0.35) / 0.65, 0, 1) ** 1.6)[..., None].astype(np.float32)
        self.surface = skia.Surface.MakeRaster(skia.ImageInfo.Make(self.W, self.H, skia.kRGBA_8888_ColorType,
                                                                   skia.kPremul_AlphaType))
        self.font = None

    def frame(self, t):
        """One finished frame (uint8 RGB). Fast-moving shots are motion-blurred by averaging a few
        sub-frames spread across the shutter interval."""
        s = shot_at(self.shots, t)
        lt = t - s.start
        b = s.blur
        if b and b.get("from", 0.0) <= lt <= b.get("to", 1e9):
            n = int(b.get("samples", 5))
            sh = float(b.get("shutter", 0.5)) / self.fps
            acc = None
            for k in range(n):
                tt = t + ((k + 0.5) / n - 0.5) * sh
                tt = min(max(tt, s.start), s.end - 1e-4)
                f = self.draw(tt, s)
                acc = f if acc is None else acc + f
            f = acc * (1.0 / n)
        else:
            f = self.draw(t, s)
        if s.desat > 0:
            lum = f @ np.array([0.299, 0.587, 0.114], np.float32)
            f = f * (1 - s.desat) + lum[..., None] * s.desat
        if self.vig_amt:
            f *= self.vig
        if self.grain:
            fi = int(round(t * self.fps))
            f += self.grain[(fi * 5 + fi // 7) % len(self.grain)] * self.grain_amt
        out = (np.clip(f, 0, 1) * 255 + 0.5).astype(np.uint8)
        if self.burn_in:
            out = self._burn(out, s, lt, t)
        return out

    def draw(self, t, s):
        """Draw the stage at time t (float RGB, 0..1). Positions are never rounded: skia draws with
        sub-pixel anti-aliasing, so slow moves and camera drifts glide instead of stepping."""
        lt = t - s.start
        c = self.surface.getCanvas()
        c.clear(skia.Color4f(0, 0, 0, 1))
        c.save()
        c.scale(self.W / STAGE_W, self.H / STAGE_H)
        c.save()
        if s.cam:
            k = s.cam.at(lt)
            c.translate(STAGE_W / 2, STAGE_H / 2)
            c.scale(k["z"], k["z"])
            c.translate(-k["x"], -k["y"])
        SCENES[s.scene](c, lt, s.params)
        c.restore()
        fade = 0.0
        if s.fade_in > 0:
            fade = max(fade, 1 - ease(lt / s.fade_in))
        if s.fade_out > 0:
            fade = max(fade, ease((lt - (s.duration - s.fade_out)) / s.fade_out))
        if fade > 0:
            p = skia.Paint(Color=skia.Color4f(0, 0, 0, clamp(fade)))
            c.drawRect(skia.Rect(0, 0, STAGE_W, STAGE_H), p)
        c.restore()
        arr = self.surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[..., :3]
        return arr.astype(np.float32) * (1 / 255.0)

    def _burn(self, out, s, lt, t):
        im = Image.fromarray(out)
        dr = ImageDraw.Draw(im)
        if self.font is None:
            try:
                self.font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
            except OSError:
                self.font = ImageFont.load_default()
        txt = f"{s.id} {s.scene}  {lt:5.2f}s  |  {t:6.2f}s"
        dr.rectangle([8, 8, 16 + 9 * len(txt), 30], fill=(0, 0, 0))
        dr.text((12, 10), txt, font=self.font, fill=(230, 230, 230))
        return np.asarray(im)


# --------------------------------------------------------------------------
# audio
# --------------------------------------------------------------------------

def decode_audio(path):
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                           capture_output=True, check=True)
        x = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).copy()
        return x if len(x) else None
    except Exception as e:  # noqa: BLE001
        log(f"  ! could not read {path} ({e}) - silence instead")
        return None


def gen_alarm(seconds):
    """A plain digital alarm: groups of four short beeps, one group per second."""
    n = int(seconds * SR)
    t = np.arange(n) / SR
    tone = np.sign(np.sin(2 * np.pi * 2730 * t)) * 0.5 + np.sin(2 * np.pi * 2730 * t) * 0.5
    ph = t % 1.0
    env = np.zeros(n, np.float32)
    for k in range(4):
        a = k * 0.11
        on = (ph >= a) & (ph < a + 0.07)
        local = ph - a
        env += on * np.clip(local / 0.004, 0, 1) * np.clip((0.07 - local) / 0.004, 0, 1)
    x = (tone * env * 0.22).astype(np.float32)
    return np.stack([x, x], 1)


def lowpass(x, cutoff):
    """Gentle low-pass (FFT, -12 dB/octave): makes a sound 'from the next room'."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = 1.0 / (1.0 + (f / cutoff) ** 2)
    return np.fft.irfft(np.fft.rfft(x, axis=0) * g[:, None], n=n, axis=0).astype(np.float32)


def fit(x, n, loop):
    if x is None:
        return np.zeros((n, 2), np.float32)
    if len(x) >= n:
        return x[:n].copy()
    if loop:
        return np.tile(x, (int(math.ceil(n / len(x))), 1))[:n].copy()
    out = np.zeros((n, 2), np.float32)
    out[:len(x)] = x
    return out


def fades(x, fi, fo):
    n = len(x)
    a, b = min(n, int(fi * SR)), min(n, int(fo * SR))
    if a > 0:
        x[:a] *= (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, a)))[:, None]
    if b > 0:
        x[n - b:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, b)))[:, None]
    return x


def build_audio(cfg, shots, t0, t1, out_path):
    """Mix every sound event in shots.json "sounds" into one WAV for [t0, t1)."""
    total = shots[-1].end
    bus = np.zeros((int(total * SR) + SR, 2), np.float32)
    by_id = {s.id: s for s in shots}
    adir = os.path.join(ROOT, cfg.get("audio_dir", "audio"))
    cache = {}
    for ev in cfg.get("sounds", []):
        s = by_id.get(str(ev.get("shot")))
        if s is None:
            continue
        start = s.start + float(ev.get("at", 0.0))
        if "until_shot" in ev:
            e = by_id.get(str(ev["until_shot"]))
            end = (e.start + float(ev.get("until", 0.0))) if e else total
        elif "until" in ev:
            end = s.start + float(ev["until"])
        else:
            end = None
        rel = ev["file"]
        path = os.path.join(adir, rel)
        if rel not in cache:
            cache[rel] = decode_audio(path) if os.path.isfile(path) else None
        x = cache[rel]
        if x is None and ev.get("generate") == "alarm":
            x = gen_alarm(max(2.0, (end or start + 10) - start + 1))
        if x is None:
            continue
        sp = float(ev.get("speed", 1.0))
        if sp != 1.0 and len(x) > 1:
            # play faster (and a touch higher): simple resample, e.g. quicker breathing
            src = np.arange(0, len(x) - 1, sp)
            x = np.stack([np.interp(src, np.arange(len(x)), x[:, ch]) for ch in range(2)], 1).astype(np.float32)
        n = int(((end - start) if end else len(x) / SR) * SR)
        y = fit(x, n, ev.get("loop", False))
        if ev.get("muffle"):
            try:
                y = lowpass(y, float(ev["muffle"]))
            except Exception:  # noqa: BLE001
                y *= 0.5
        y *= 10 ** (float(ev.get("gain_db", 0.0)) / 20)
        y = fades(y, float(ev.get("fade_in", 0.0)), float(ev.get("fade_out", 0.0)))
        i0 = int(start * SR)
        n = min(len(y), len(bus) - i0)
        if n > 0:
            bus[i0:i0 + n] += y[:n]
    seg = bus[int(t0 * SR):int(t1 * SR)]
    seg = np.clip(seg, -1, 1)
    pcm = (seg * 32767).astype(np.int16)
    import wave
    with wave.open(out_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------
# video
# --------------------------------------------------------------------------

def ffmpeg_writer(path, W, H, fps, crf, preset):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", preset,
           "-crf", str(crf), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-g", str(int(fps * 2)), path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def worker(args):
    mode, f0, f1, seg, counter = args
    cfg, shots, _ = load_config()
    r = Renderer(cfg, shots, mode)
    m = cfg["modes"][mode]
    p = ffmpeg_writer(seg, r.W, r.H, r.fps, m.get("crf", 20), cfg.get("x264_preset", "veryfast"))
    for f in range(f0, f1):
        p.stdin.write(r.frame(f / r.fps).tobytes())
        with counter.get_lock():
            counter.value += 1
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed")


def render_video(mode, t0, t1, out, workers, audio=True):
    cfg, shots, total = load_config()
    fps = float(cfg.get("fps", 24))
    f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
    n = f1 - f0
    tmp = os.path.join(ROOT, "renders", "_tmp_" + mode)
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    workers = max(1, min(workers, n // 24 or 1))
    b = [f0 + n * i // workers for i in range(workers + 1)]
    counter = mp.Value("i", 0)
    jobs = [(mode, b[i], b[i + 1], os.path.join(tmp, f"seg{i:03d}.mp4"), counter) for i in range(workers)]
    procs = [mp.Process(target=worker, args=(j,)) for j in jobs]
    st = time.time()
    for p in procs:
        p.start()
    last = -10
    while any(p.is_alive() for p in procs):
        time.sleep(1.0)
        done = counter.value
        pct = 100 * done / max(1, n)
        if pct - last >= 10 or done == n:
            el = time.time() - st
            log(f"  frames {done}/{n}  {pct:5.1f}%  elapsed {el:5.0f}s  eta {el / max(done, 1) * (n - done):5.0f}s")
            last = pct
    for p in procs:
        p.join()
        if p.exitcode != 0:
            sys.exit("a render worker failed (see the error above)")
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for j in jobs:
            f.write(f"file '{j[3]}'\n")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst]
    if audio:
        wav = os.path.join(tmp, "mix.wav")
        build_audio(cfg, shots, t0, t1, wav)
        cmd += ["-i", wav, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", cfg.get("audio_bitrate", "192k"),
                "-shortest"]
    cmd += ["-c:v", "copy", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    log(f"  wrote {out}  ({time.time() - st:.0f}s)")


def contact(spec, per, out, tw=480, th=270):
    cfg, shots, _ = load_config()
    chosen = select_range(spec, shots)
    r = Renderer(cfg, shots, "preview")
    r.burn_in = False
    sheet = Image.new("RGB", (tw * per, th * len(chosen)), (20, 20, 20))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    for row, s in enumerate(chosen):
        for k in range(per):
            lt = s.duration * (k + 0.5) / per
            img = Image.fromarray(r.frame(s.start + lt)).resize((tw, th), Image.BILINEAR)
            sheet.paste(img, (k * tw, row * th))
            lab = f"{s.id} {s.scene} {lt:4.1f}s"
            dr.rectangle([k * tw, row * th, k * tw + 8 * len(lab) + 10, row * th + 20], fill=(0, 0, 0))
            dr.text((k * tw + 5, row * th + 2), lab, font=font, fill=(240, 240, 240))
    sheet.save(out)
    log(f"  wrote {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["preview", "final", "contact", "still"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--shots", default=None, help="e.g. 01-05 or 02a,03")
    ap.add_argument("--per", type=int, default=6, help="frames per shot on a contact sheet")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    cfg, shots, total = load_config()
    os.makedirs(os.path.join(ROOT, "renders"), exist_ok=True)
    if a.mode == "contact":
        out = a.out or os.path.join(ROOT, "renders", f"contact_{(a.shots or 'all').replace(',', '_')}.png")
        contact(a.shots, a.per, out)
        return
    if a.mode == "still":
        sid, lt = a.args[0], float(a.args[1])
        s = next(x for x in shots if x.id == sid)
        r = Renderer(cfg, shots, "final")
        out = a.out or os.path.join(ROOT, "renders", "still.png")
        Image.fromarray(r.frame(s.start + lt)).save(out)
        log(f"  wrote {out}")
        return
    chosen = select_range(a.shots, shots)
    t0, t1 = chosen[0].start, chosen[-1].end
    name = cfg.get("output_name", "sixam")
    suffix = f"_{a.shots.replace(',', '_')}" if a.shots else ""
    out = a.out or os.path.join(ROOT, "renders", f"{name}_{a.mode}{suffix}.mp4")
    log(f"{a.mode}: {len(chosen)} shots, {t1 - t0:.1f}s of {total:.1f}s")
    render_video(a.mode, t0, t1, out, a.workers, audio=not a.no_audio)


if __name__ == "__main__":
    main()
