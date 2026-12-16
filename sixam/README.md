# 06:00

A short animated film with no dialogue, about 4 minutes long, drawn entirely in code (Python and skia).
It renders at 1920x1080 and 24 fps, H.264 with AAC audio.

The only astronaut on a station wakes at 06:00, works and eats, and goes outside to repair a panel
with his child's drawing folded in his chest pocket. From there he watches Earth destroyed in silence.
Then the alarm rings again in an empty station.

## Render

```bash
pip install skia-python numpy pillow      # ffmpeg must be installed too
python render.py preview                  # 1280x720, with shot ids burned in (a few minutes)
python render.py final                    # 1920x1080 -> renders/
python render.py preview --shots 06a-10a  # only some shots
python render.py contact --shots 01-05c   # a contact sheet of stills
python render.py still 07b 3.0            # one frame
```

Renders go to `renders/`, which is not committed.

## Changing timings

Every timing is in **shots.json**. You can retime the film without touching any code.

- **`duration`** is the length of a shot in seconds. Shots follow one another, so changing one
  shifts everything after it, sounds included, because sounds are tied to shots.
- **`camera`** holds `[time, zoom, centre_x, centre_y]` keys in 1920x1080 stage pixels.
  - The camera eases smoothly between keys.
  - With one key or none, it still drifts slightly.
- **`params`** are the in-shot beats, in seconds from the start of the shot. Some examples:
  - `press_at`: the hand presses the alarm button.
  - `glance`: he looks at the picture wall.
  - `chest_at`: his hand goes to the pocket.
  - `asteroid: [enter, contact]`: when the asteroid enters and when it touches Earth.
  - `contact`: the first touch in the impact shot.
  - `press: [start, end]`: the glove presses harder on the pocket.

  Each scene function in `anim/scenes.py` lists its params in its docstring.
- **`blur`** turns on motion blur by averaging sub-frames: `{"samples", "shutter", "from", "to"}`.
  Use it for fast things only.
- **`desat`** (0..1) drains the colour from a shot. The ending uses it.
- **`fade_in` / `fade_out`** are in seconds, from and to black.

Sounds are in the `sounds` list. Each one is tied to a shot:

- `at` / `until` (or `until_shot`) set when it plays.
- `loop`, `gain_db`, `fade_in` and `fade_out` work as their names say.
- `muffle: 700` makes a sound come "from the next room".
- `speed: 1.6` plays it faster, used for the panicked breathing.

## Audio

Put your files in `audio/`. Anything missing is simply silent.

| file | used for |
|---|---|
| `audio/sfx/alarm.wav` | the alarm. If it's missing, a digital beep is generated. |
| `audio/breathing.wav` | inside the helmet, from the helmet going on to the cut to black (faster after the asteroid) |
| `audio/music/score.wav` | the score, from the opening |
| `audio/sfx/hum.wav` | station room tone (interior scenes) |
| `audio/sfx/typing.wav`, `alert.wav`, `paper.wav`, `airlock.wav` | small interior effects |

The impact has no sound, and the drift at the end is silent, by design.

## Pictures

The three images on the wall are in `drawings/`: the family drawing, the "We love you Dad" sign
and the wedding photo. They are used as they are, only trimmed.

The sign and the photo were cut out of the low-resolution storyboard. To swap in better originals,
put them in `drawings/originals/` and run `python prep_drawings.py`.

## Code

- **`anim/core.py`**: shapes, the colour palette helpers, and the motion tools.
  - `Track`: spline keyframes, with smooth starts and stops.
  - `ease`, `ramp`, `settle` (overshoot and settle), `wander` (idle motion).
- **`anim/people.py`**: the astronaut and the skeleton.
  - Seated from behind, in the suit from behind, and the side rig.
  - The helmet front-on, the pocket close-ups and the hands.
- **`anim/props.py`**: the wall, clock, bunk, desk, screens, calendar, airlock and close-up lighting.
- **`anim/space.py`**: the stars, Sun, Moon, Earth (and Earth breaking apart), the asteroid,
  the station and the rubble ring.
- **`anim/scenes.py`**: one function per kind of shot, in film order.
- **`render.py`**: the camera, motion blur, grain, the parallel render, the audio mix and contact sheets.
