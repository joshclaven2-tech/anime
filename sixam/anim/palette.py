"""The film's strict palette. Colour carries the emotion:
- station + space: black, charcoal, cool greys; the suit off-white
- EARTH is the only rich, living colour
- red only for the alert, the clock digits and the impact
- the ending is desaturated: greys and the dull red of the clock
"""
from .core import hexc, mix

# space / station
SPACE = hexc("#050608")
BLACK = hexc("#020203")
CHAR0 = hexc("#101216")      # deepest interior shadow
CHAR1 = hexc("#171a1f")      # charcoal wall
CHAR2 = hexc("#1f2329")
GREY1 = hexc("#2b3037")
GREY2 = hexc("#3a4048")
GREY3 = hexc("#555c66")
GREY4 = hexc("#7a828d")
GREY5 = hexc("#a3aab3")
PALE = hexc("#c8cdd3")

# the astronaut (faceless; muted, cool)
CLOTH = hexc("#3d434c")          # station jumpsuit
CLOTH_FAR = hexc("#30353d")
SKIN = hexc("#8e8b88")           # kept grey-ish: no warm colour in the station
HAIR = hexc("#0b0b0d")           # dark curly hair
SUIT = hexc("#e7e4dd")           # off-white suit
SUIT_SHADE = hexc("#c9c5bd")
SUIT_DARK = hexc("#9d9a93")
VISOR = hexc("#060708")
VISOR_SHEEN = hexc("#3a4250")
PATCH = hexc("#e8862a")          # the small orange patch on the chest pocket

# the ending: faded clothes, bone
CLOTH_FADED = hexc("#5b5f64")
BONE = hexc("#b9b5ab")
BONE_SHADE = hexc("#8f8b82")
DUST = hexc("#9aa0a6")

# Earth: the only living colour
OCEAN = hexc("#2c6ee0")
OCEAN_DEEP = hexc("#1d4fae")
LAND = hexc("#5f9b3c")
LAND_DRY = hexc("#7a9a48")
ICE = hexc("#f3f5f6")
ATMOS = hexc("#8fc0ff")

# sky bodies
SUN = hexc("#f2a245")
SUN_GLOW = hexc("#f6b35e")
MOON = hexc("#8c8f94")
MOON_DARK = hexc("#6b6e73")
ROCK = hexc("#3b3c3f")           # the asteroid
ROCK_DARK = hexc("#28292b")
ROCK_LIGHT = hexc("#4c4d50")

# red: alert, clock, impact only
RED = hexc("#ff3326")
RED_GLOW = hexc("#ff5a3c")
RED_DULL = hexc("#8e2a22")       # the clock in the ending
FIRE = hexc("#ff6a2a")
FIRE_HOT = hexc("#ffc36a")
GREEN_OK = hexc("#47d16a")       # the maintenance light once repaired


def desat(rgb, amount=1.0):
    """Pull a colour toward its own grey (for the ending)."""
    g = 0.3 * rgb[0] + 0.59 * rgb[1] + 0.11 * rgb[2]
    return mix(rgb, (g, g, g), amount)
