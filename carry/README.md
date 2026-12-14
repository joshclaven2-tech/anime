# Carry: motion-comic pipeline

Turns the stills in `images/` into the finished film: slow eased camera moves,
drifting fog, boat bob, shake, the swinging pendant, transitions, title, grain,
and music, voice and SFX mixed with ducking. Everything is driven by
`shots.json`, so you shouldn't need to edit `render.py`.

## Requirements

- Python 3.9+ with `numpy` and `Pillow` (`pip install numpy pillow`)
- `ffmpeg` on your PATH (`brew install ffmpeg` / `apt install ffmpeg` / ffmpeg.org)

## Render

```bash
python render.py status                  # which assets exist, timeline, placeholder list
python render.py preview                 # 1280x720, burn-in overlay  -> renders/carry_preview.mp4
python render.py final                   # 1920x1080                  -> renders/carry_final.mp4
python render.py preview --shots 08-12   # just some shots (also: --shots 14 or 03,05)
python render.py still 21:2.0            # one full-res PNG, shot 21 at 2.0s (for lining things up)
```

Useful flags: `--no-fog`, `--no-bob`, `--no-grain`, `--no-pendant`,
`--no-audio`, `--no-burn-in`, `--workers N`, `--out file.mp4`,
`--still-mode preview`.

The output is H.264 (`-preset veryfast`, CRF 18 final / 26 preview), yuv420p bt709, 24fps, with 48kHz AAC
audio. On 4 cores the preview takes about 1.5 min and the final about 5 min.

The preview burn-in shows the shot id and name, time within the shot, timecode,
`[PLACEHOLDER]` when the image is missing, and a yellow subtitle where each
voice line plays. A missing voice line still shows its subtitle, so you can
check the timing.

`renders/asset_report.txt` is rewritten on every run and lists what's still a
placeholder.

## Folders

```
images/   stills, named as in shots.json (01_courtyard_wide.png ...)
layers/   pendant_cutout.png (transparent PNG)
audio/voice  summons.wav, boy_line.wav
audio/music  score.wav
audio/sfx    water.wav, oars.wav, door.wav, armour.wav (all optional)
fonts/    EBGaramond.ttf (title font, SIL Open Font License)
renders/  output (git-ignored)
```

**Missing assets never stop a render.** A missing image becomes a dark grey card
with the shot number, name and description, plus a faint grid so you can see
the camera move. A missing pendant layer gets a drawn stand-in, and missing
audio plays as silence. The extension doesn't matter: if `shots.json` says
`.png` but you drop in a `.jpg` with the same name, it's used.

## Swapping images

Put the file in `images/` with the name from `shots.json`, or change the
`"file"` entry to match your file name, then re-render. Stills can be any size.
They're scaled to fill the frame width (a ~1932px square still becomes
1920x1920), and the extra height is room for tilts. There's no letterboxing.

## Changing timings

Each shot's `"duration"` is in seconds. Shots are laid end to end, so changing
one duration moves everything after it, including voice lines and SFX, because
those are timed relative to their shot. Crossfades are centred on the cut
(half before, half after), so they don't change the total length.

## shots.json reference

### Per shot

| key | meaning |
|---|---|
| `id` | shot number as text (`"08"`), used by `--shots`, `still` and audio cues |
| `file` / `files` | image file; shot 14 uses `files: [a, b]` plus `image_crossfade` |
| `duration` | seconds |
| `motion` | a human-readable label, shown on placeholder cards |
| `camera` | `{"from": {"zoom", "x", "y"}, "to": {...}, "ease": "sine"}`. `zoom` 1.0 = image fills the width, 1.2 = 20% closer. `x`/`y` = centre of view in the image, 0..1 (0,0 = top-left). Omit `to` for a static frame. The move spans the whole time the shot is on screen, crossfades included. Ease: `sine` (gentlest), `quad`, `cubic`, `linear` |
| `transition_in` | `{"type": ..., "duration": s}`. Types: `cut`, `crossfade`, `fade_from_black`, `fade_through_white`, `fade_through_black` |
| `fog` | `"light"`, `"heavy"`, or `{"preset": "heavy", "density": 0.7, ...}` to override any preset value. Add `"ramp": {"start", "end", "density", "haze"}` to thicken it over time |
| `bob` | `true` for the default boat bob, or an object to override it, e.g. `{"y_px": 8, "period": 5}` |
| `sway` | same fields as bob, e.g. `{"x_px": 14, "rot_deg": 0.8, "period": 2.6}` |
| `shake` | `{"at": 2.5, "duration": 1.1, "amp_px": 9, "rot_deg": 0.35, "freq": 6}`, a decaying shake |
| `image_crossfade` | `{"start": 1.8, "duration": 2.0}`, dissolves `files[0]` into `files[1]` inside the shot |
| `whiteout` | `{"start": 8, "end": 12}`, fades the shot to white (seconds into the shot) |
| `fade_out` | `{"to": "black" or "white", "start", "end"}` |
| `background` + `title` | a generated title card (see shot 23): text, font, `size_px`, `tracking`, color, `fade_in`/`fade_out` windows |
| `pendant` | see below |
| `sfx` | `[{"file": "sfx/door.wav", "at": 0.0, "gain_db": -6, "length", "loop", "fade_in", "fade_out"}]` |
| `vignette` | set `false` to turn the vignette off for this shot |
| `notes` | description, shown on placeholder cards |

Pixel amounts (`y_px`, `amp_px`, ...) are always in 1080p pixels and scale
automatically in preview. When bob, sway or shake are on, the shot is zoomed in
a hair (about 1–2%) so the moving frame never reveals an edge.

### Pendant (shot 21)

```jsonc
"pendant": {
  "file": "pendant_cutout.png",
  "pivot": [0.52, 0.40],     // top of the cord, in image coords (0..1) - where it hangs from
  "anchor": [0.5, 0.0],      // the point inside the PNG that sits on the pivot (top-centre)
  "height": 0.30,            // cutout height as a fraction of the image height
  "start_angle": 34,         // degrees; held here until release
  "release_at": 0.5,         // seconds into the shot
  "period": 1.25,            // seconds per swing
  "decay": 1.9,              // larger = more swings before settling
  "settle_sway_deg": 2.2,    // the gentle leftover sway
  "settle_period": 3.2
}
```

Line it up with stills, without rendering video:
`python render.py still 21:0.2` (held at the start angle) and
`python render.py still 21:4.5` (nearly settled). Adjust `pivot` and `height`
until the cord meets the boy's neck. If the swing goes the wrong way first,
flip the sign of `start_angle`. The pendant is composited into the image before
the camera, so it follows the bob and the camera move.

### Global settings

- `modes.preview` / `modes.final`: resolution, CRF, burn-in, resampling.
- `look`: `white` (the colour used for whiteouts, the fade through white and the title card), `grain` (0 = off), `vignette` (0 = off), default `ease`.
- `fog_presets`: `density` (max opacity), `haze` (how even it is: 1 = a flat veil), `color`, `speed`, `bottom_bias` (denser low, near the water). You can also add a top-level `fog_layers` list to change the noise layers' scale and speed.
- `bob_default`: `y_px`, `x_px`, `rot_deg` (keep under 1), `period` (seconds).

### Audio

```json
"audio": {
  "music":  { "file": "music/score.wav", "gain_db": 0, "fade_in": 8.0, "fade_out": 5.0, "loop": false },
  "duck":   { "db": -8, "attack": 0.5, "release": 0.9 },
  "voices": [ { "file": "voice/summons.wav", "shot": "06", "at": 1.0, "gain_db": 0, "text": "..." } ],
  "beds":   [ { "file": "sfx/water.wav", "from_shot": "08", "to_shot": "22", "gain_db": -16, "loop": true, "fade_in": 2.5, "fade_out": 5 } ]
}
```

- The score fades in over the first 8s (shot 01) and fades out over the last 5s, ending at black. If there's no score, there's no music.
- The music dips by `duck.db` under each voice line. It starts ramping down `attack` seconds before the line and comes back up over `release` seconds after it.
- `beds` are long loops spanning several shots (water under the whole boat sequence). Per-shot one-offs go in the shot's `sfx`.
- Any format ffmpeg reads works (wav/mp3/flac/m4a). If the mix clips, it's normalised down automatically.

## How it works (short)

`render.py` builds a timeline from `shots.json` and renders each frame in
Python:

1. affine-sample the still (subpixel, so slow moves are smooth) with zoom, pan, bob, sway, shake and rotation
2. composite the fog: three tileable noise layers drifting at different speeds for parallax
3. apply the vignette, then the transitions and fades
4. add grain

Frames are piped to ffmpeg in parallel segments, which are then joined losslessly
and muxed with the mix that numpy builds.
