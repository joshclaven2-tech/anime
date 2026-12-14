# Carry: silhouette animation pipeline

*Carry* is drawn entirely in code: near-black silhouette characters on 2D rigs,
cold dawn barracks, pale fog on the water, and one coloured thing, the pendant.
No images are used. `shots.json` holds the timing, cameras, fog, transitions and
audio. `anim/scenes.py` holds what each character does in each shot.

## Requirements

- Python 3.9+ with `numpy`, `Pillow` and `skia-python` (`pip install numpy pillow skia-python`)
- `ffmpeg` on your PATH
- On Linux, skia also needs `apt install libegl1 libgl1`

## Render

```bash
python render.py preview                 # 1280x720 with shot/timecode overlay -> renders/carry_preview.mp4
python render.py final                   # 1920x1080                           -> renders/carry_final.mp4
python render.py preview --shots 15-20   # just some shots (also: --shots 14 or 03,05)
python render.py still 18:2.5            # one PNG: shot 18 at 2.5s
python render.py contact --shots 15-20 --per 6   # grid of frames per shot -> renders/contact_15-20.png
python render.py sheet                   # character sheet + style frames
```

Useful flags: `--no-fog`, `--no-grain`, `--no-audio` (faster), `--no-burn-in`,
`--workers N`, `--out file.mp4`.

The output is H.264 (`-preset veryfast`), 24fps, with AAC audio. On 4 cores the
preview takes about 2 minutes and the final about 6. Missing audio files play
as silence and never stop a render.

## What lives where

```
shots.json          shot list: durations, cameras, fog, transitions, audio cues
anim/scenes.py      one function per shot (shot01 ... shot22): the acting
anim/characters.py  the rigs: soldier, boy, hooded figures; drill/kneel poses
anim/props.py       pendant, box, boat, oar
anim/backgrounds.py skies, courtyard, room, fog, water, colour palettes
anim/core.py        drawing helpers, the rig system, keyframe tracks
render.py           timeline, fog/grain/vignette, transitions, audio mix, ffmpeg
audio/              voice/, music/, sfx/ (all optional)
renders/            output (git-ignored)
```

## Changing timings

**Shot length:** change the shot's `"duration"` in `shots.json`. Everything
after it moves along, voice lines and sound effects included. Shot actions are
timed in seconds from the start of the shot, so if you shorten a shot, its
last moments get cut off. If you lengthen one, the final pose holds.

**When something happens inside a shot:** open `anim/scenes.py` and find
`def shotNN`. Timing appears in two forms:

- `ramp(lt, 2.4, 3.6)` means "goes from 0 to 1 between 2.4s and 3.6s into the
  shot". Change the two numbers to move or stretch that action. A wider gap is
  slower and heavier.
- `Track([(0.0, pose), (1.0, pose), ...])` is a list of keyframes, each a time
  in seconds and a pose. Change the times to retime. For example, `RISE` is the
  soldier standing up in shot 19.

**Camera:** each shot's `"camera"` in `shots.json` has `from`/`to` with
`zoom` (1.0 = whole stage, 1.3 = 30% closer) and `x`/`y` (centre of view as
fractions of the frame, 0.5/0.5 = middle).

## Changing poses

A pose is a set of joint angles in degrees: `torso`, `head`, `arm_n_u`
(near upper arm), `arm_f_l` (far forearm), and so on. It can also set targets
that limbs reach for, such as `ik_arm_n: (x, y)` or `ik_leg_f: (x, y)`.
Targets are in pixels from the character's feet: x forward, y negative = up.
The soldier is about 400px tall and the boy about 210px.

Useful named poses near the top of the boat section of `anim/scenes.py`:
`KNEEL`, `SIT`, `STAND_CARRY`, `SALUTE`, `ATTENTION`, `DRILL_GUARD` and
`DRILL_THRUST`. Shared positions:

- `BOY_ON_BACK` is where the boy rides on the soldier's back.
- `BOY_CHIN` is the close-up version, with the boy's chin on the shoulder.
- `SOLDIER_AT`, `ROWER_AT` and `BOY_BOW` are where people stand in the boat.

The piggyback is set by a few numbers near the top of the boat section of
`anim/scenes.py`:

- `BOY_ON_BACK` is where the boy's hips sit on the soldier's back.
- `BOY_LEAN` is how far the boy tips back, which opens the gap between them.
- `BOY_HANDS` is where his hands rest over the shoulders.
- `BOY_FEET` is where his legs wrap round the waist.
- `PENDANT_REST` is the pendant's resting tilt against the soldier's back.

**Walking:** every walk comes from `anim/walk.py`. It builds each step from the
classic key poses (contact, down, passing, up). Each planted foot is pinned to
the ground where it landed, so nothing slides. The soldier's pace is set at the
top of `anim/scenes.py`:

- `SOLDIER_STEP` is the step length.
- `SOLDIER_CYCLE` is the seconds per two steps (1.15 now).

`walk_cycle(...)` takes these settings:

- `bob`: how much the body rises and falls.
- `sink`: how low the hips ride.
- `arm`: arm swing in degrees.
- `lean`: forward lean.
- `skirt` and `sword`: secondary swing.
- `variation`: how different each step is (0 makes it loop perfectly).

`walk_warp` adds the small pause of weight on each landing; its `pause` value
sets how strong that is. The hooded figures use `hood_glide`. To see a walk on
its own, render a single shot with `python render.py preview --shots 02`.

**Drilling soldiers:** `drill_man` in `anim/scenes.py` gives each man his own
timing offset (0.05–0.2 s, early or late) and slightly different spear, arm
and head angles.

**Shot sizes in the boat:** `WIDE`, `MEDIUM` and `CLOSE` (also near the top of
the boat section) set the three framings. Every boat shot uses one of them, so
changing one number resizes all the shots of that size together.

**Outlines:** characters are drawn as one flat colour. The old thin outlines
can be brought back by setting `FLAT = False` in `anim/core.py`.

After a change, check a single frame with `python render.py still 18:2.5` or a
whole shot with `python render.py contact --shots 18 --per 6` before
rendering video.

## Subtitles

Until the voice recordings exist, the boy's line is burned into the picture as
a subtitle, in both preview and final. To turn it off, set `"enabled": false`
under `"subtitles"` in `shots.json`, or use the `--no-subtitles` flag for one
render. Font, size, colour, shadow, height (`y`, as a fraction of the frame
height) and fade time are set there too. When to show it and for how long
come from the voice entry: `"subtitle": {"duration": 5.0}` on `boy_line.wav`
in `audio.voices`.

## Pendant (shot 21)

The pendant's swing is set in `shots.json` under shot 21's `"pendant"`:
`start_angle` (degrees), `release_at` (seconds), `period` (seconds per swing),
`decay` (larger = swings longer), `settle_sway_deg`/`settle_period` (the gentle
leftover sway) and `scale`.

## shots.json reference

### Per shot

| key | meaning |
|---|---|
| `id` | shot number as text (`"08"`), used by `--shots`, `still` and audio cues |
| `scene` | which function in `anim/scenes.py` draws this shot |
| `duration` | seconds |
| `motion` | a human-readable label, shown in the preview overlay |
| `camera` | `{"from": {"zoom", "x", "y"}, "to": {...}, "ease": "sine"}`. `zoom` 1.0 = whole stage, 1.2 = 20% closer. `x`/`y` = centre of view, 0..1 (0,0 = top-left). Omit `to` for a static frame. The move spans the whole time the shot is on screen, crossfades included. Ease: `sine` (gentlest), `quad`, `cubic`, `linear` |
| `transition_in` | `{"type": ..., "duration": s}`. Types: `cut`, `crossfade`, `fade_from_black`, `fade_through_white`, `fade_through_black` |
| `fog` | `"light"`, `"heavy"`, or `{"preset": "heavy", "density": 0.7, ...}` to override any preset value. Add `"ramp": {"start", "end", "density", "haze"}` to thicken it over time |
| `bob` | boat rocking in the boat shots: `true`, or e.g. `{"rot_deg": 0.8, "y_px": 4, "period": 4.2}` |
| `shake` | `{"at": 2.5, "duration": 1.1, "amp_px": 9, "rot_deg": 0.35, "freq": 6}`, a decaying shake |
| `whiteout` | `{"start": 8, "end": 12}`, fades the shot to white (seconds into the shot) |
| `fade_out` | `{"to": "black" or "white", "start", "end"}` |
| `background` + `title` | a generated title card (see shot 23): text, font, `size_px`, `tracking`, color, `fade_in`/`fade_out` windows |
| `pendant` | pendant swing settings (shot 21) |
| `sfx` | `[{"file": "sfx/door.wav", "at": 0.0, "gain_db": -6, "length", "loop", "fade_in", "fade_out"}]` |
| `vignette` | set `false` to turn the vignette off for this shot |
| `notes` | description, for you |

Pixel amounts (`y_px`, `amp_px`, ...) are always in 1080p pixels and scale
automatically in preview.

### Global settings

- `modes.preview` / `modes.final`: resolution, CRF, burn-in, resampling.
- `look`: `white` (the colour used for whiteouts, the fade through white and the title card), `grain` (0 = off), `vignette` (0 = off), default `ease`.
- `fog_presets` (`light`, `heavy`, `close`): `density` (max opacity), `haze` (how even it is: 1 = a flat veil), `color`, `speed`, `bottom_bias` (denser low, near the water). You can also add a top-level `fog_layers` list to change the noise layers' scale and speed.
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

For each frame, `render.py` picks the shot and calls its function in
`anim/scenes.py`. That function poses the rigs (joint angles plus reach targets
solved with 2-bone IK) and draws backgrounds, characters and props with skia
onto a 1920x1080 stage. The shot camera (with parallax per depth layer) frames
it. Then come fog, vignette, transitions and grain. Frames are piped to ffmpeg
in parallel segments, joined, and muxed with the audio mix.
