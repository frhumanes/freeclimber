"""Height minimap: outline of the actual building and the climber's spot."""

import pygame
from .engine import *
from .engine.resources import _Bitmap
from .config import *
from .building import Escalable, MetaObstacle, MetaTop, MetaLTop, MetaRTop

SELECTED_RESOLUTION = get_game_resolution()

_PANEL = (51, 64, 124)
_FRAME = (243, 227, 195)
_WALL = (217, 138, 108)
_CLIMBED = (255, 201, 51)
_ROOF = (181, 68, 60)
_OBSTACLE = (74, 32, 48)
_MARKER = (229, 39, 46)


class MiniMap:

    def __init__(self, stage):
        W, H = SELECTED_RESOLUTION
        self.stage = stage
        self.floors, self.columns = stage.dim
        # Work at 2x: the engine scales it down smoothly
        self._cell = max(6, H * 2 // 105)
        self._area_h = H                     # 2x of half the screen height
        self._pad = self._cell * 2
        self._highest = None
        self._size = (self.columns * self._cell + 2 * self._pad,
                      self._area_h + 2 * self._pad)
        self._map = Entity(_Bitmap(self._draw(0)))
        self._map.set(scale=0.5)
        self._map.set(left=W // 100, top=int(H * 0.17)).place("info")

        d = self._cell * 4
        dot = pygame.Surface((d, d), pygame.SRCALPHA, 32)
        for color, r in ((UI_INK, d / 2), (UI_WHITE, d * 0.38),
                         (_MARKER, d * 0.24)):
            pygame.draw.circle(dot, color, (d / 2, d / 2), r)
        self._marker = Entity(_Bitmap(dot))
        self._marker.set(scale=0.5).place("info")
        self._x = self._y = None

    def _row_y(self, floor):
        """Top of a floor (0 = roof) in the 2x drawing."""
        return self._pad + floor * self._area_h / self.floors

    def _draw(self, highest):
        surf = pygame.Surface(self._size, pygame.SRCALPHA, 32)
        rect = surf.get_rect()
        radius = self._cell * 2
        for color, inset in ((UI_INK, 0), (_FRAME, 3), (UI_INK, 7),
                             (_PANEL, 9)):
            pygame.draw.rect(surf, color, rect.inflate(-2 * inset, -2 * inset),
                             border_radius=max(1, radius - inset))
        for f, row in enumerate(self.stage.escenario):
            y0, y1 = round(self._row_y(f)), round(self._row_y(f + 1))
            for c, piece in enumerate(row):
                if not isinstance(piece, Escalable):
                    continue
                if isinstance(piece, (MetaTop, MetaLTop, MetaRTop)):
                    color = _ROOF
                elif isinstance(piece, MetaObstacle):
                    color = _OBSTACLE
                elif self.floors - f <= highest:
                    color = _CLIMBED
                else:
                    color = _WALL
                surf.fill(color, (self._pad + c * self._cell, y0,
                                  self._cell, y1 - y0))
        return surf

    def follow(self, player):
        """Glide to the player's cell; paint the floors already climbed."""
        if self._highest is None or player.level > self._highest:
            self._highest = player.level
            self._map.shape = _Bitmap(self._draw(self._highest))
            self._map._texture_dirty = True
        row = self.floors - player.level + 0.5
        x = self._map.left + (self._pad
                              + (player.window + 0.5) * self._cell) / 2
        y = self._map.top + self._row_y(row) / 2
        if self._x is None:
            self._x, self._y = x, y
        self._x += (x - self._x) * 0.12
        self._y += (y - self._y) * 0.12
        self._marker.set(x=self._x, y=self._y)
