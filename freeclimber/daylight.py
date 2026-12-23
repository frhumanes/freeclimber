"""Day cycle: the higher the climber, the later it gets.

Progress goes from 0 (street, morning) to 1 (roof, night).  The climber and
the items are never tinted, so they stay readable at night.
"""

import os
from .engine import *
from .config import *

SELECTED_RESOLUTION = get_game_resolution()

# progress, facade tint, city tint, cloud tint, dark room tint,
# alpha of: sunset sky, night sky, city lights
_KEYS = (
    (0.00, (255, 255, 255), (255, 255, 255), (255, 255, 255), (150, 148, 165),
     0, 0, 0),
    (0.35, (255, 250, 238), (255, 246, 236), (255, 250, 240), (145, 140, 158),
     0, 0, 0),
    (0.62, (255, 212, 186), (246, 182, 178), (255, 196, 180), (118, 102, 132),
     255, 0, 110),
    (0.88, (142, 144, 206), (92, 98, 165), (112, 118, 182), (70, 72, 118),
     255, 255, 255),
    (1.00, (128, 132, 198), (80, 86, 152), (100, 106, 172), (62, 64, 110),
     255, 255, 255),
)

# Daylight speed when a floor is climbed (progress per realtick)
_MAX_STEP = 0.0015


def _lerp(a, b, t):
    if isinstance(a, tuple):
        return tuple(int(round(_lerp(x, y, t))) for x, y in zip(a, b))
    return a + (b - a) * t


def palette(progress):
    """Interpolated values (without the progress column) for *progress*."""
    progress = max(0.0, min(1.0, progress))
    for lo, hi in zip(_KEYS, _KEYS[1:]):
        if progress <= hi[0]:
            t = (progress - lo[0]) / (hi[0] - lo[0])
            return tuple(_lerp(a, b, t) for a, b in zip(lo[1:], hi[1:]))
    return _KEYS[-1][1:]


class Daylight:
    """Owns the sky and tints the scenery of a game scene."""

    def __init__(self, scene, theme):
        self.scene = scene
        self.progress = 0.0
        self._skies = []
        for name in ("tile", "tile_sunset", "tile_night"):
            path = os.path.join(LINUX_GAME_PATH, "images", "stages", theme,
                                settings.aspect, name + ".jpg")
            if not os.path.isfile(path):
                break
            sky = Entity(path, hotspot=(0, 0))
            # In fill mode the screen can be wider or narrower than the image
            scale = max(SELECTED_RESOLUTION[0] / sky.width,
                        SELECTED_RESOLUTION[1] / sky.height)
            sky.set(x=0, y=0, scale=scale).place("bg")
            self._skies.append(sky)
        for sky in self._skies[1:]:
            sky.hidden = True

    def follow(self, level, levels):
        """Move towards the hour of *level*; time never goes back."""
        target = max(0.0, min(1.0, (level - 2) / max(1, levels - 2)))
        if target > self.progress:
            self.progress = min(target, self.progress + _MAX_STEP)
            self.apply()

    def apply(self):
        (facade, city, clouds, dark_room,
         sunset, night, lights) = palette(self.progress)
        for sky, alpha in zip(self._skies[1:], (sunset, night)):
            sky.alpha = alpha
            sky.hidden = alpha < 1
        layer = self.scene.get_layer
        for names, tint in ((("building", "glass"), facade),
                            (("city",), city),
                            (("weather_b", "weather_f"), clouds)):
            for name in names:
                for e in layer(name):
                    e.color = tint
        for e in layer("city_lights"):
            e.alpha = lights
        stage = self.scene.escenario
        painted = tuple(a * b // 255 for a, b in zip(facade, stage.paint))
        for e in layer("building"):
            if e is not stage.ground:
                e.color = painted
        stage.ground.bin.color = stage.ground.banco.color = facade
        stage.set_daylight(self.progress, dark_room)
