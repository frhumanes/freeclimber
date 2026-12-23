"""GLFont wrapper — replaces pygext's OpenGL font with pygame.font."""

import math
import pygame
from .resources import _Bitmap


class GLFont:
    """Font wrapper compatible with pygext's GLFont API.

    Usage::

        font = GLFont(("/path/to/font.ttf", 24), (255, 255, 255))
        surface = font.render("Hello")
    """

    _OVERSAMPLE = 3
    _glyphs = {}

    def __init__(self, font_spec, color, outline=None):
        """
        Parameters
        ----------
        font_spec : tuple
            ``(font_path, font_size)``
        color : tuple
            ``(r, g, b)`` or ``(r, g, b, a)``
        outline : tuple, optional
            ``(r, g, b)``.  Draws thickened letters with a border of this
            color, both proportional to the font size.
        """
        path, size = font_spec
        self.outline = outline
        # Outlined text is drawn enlarged and reduced afterwards: strokes
        # need fractions of a pixel or they close the holes of A, 4, e...
        self._scale = 1 if outline is None else self._OVERSAMPLE
        self._bold = size * self._scale * 0.018
        self._border = size * self._scale * 0.06
        self._margin = math.ceil(size * 0.078) + 1
        self._key = (path, int(size))
        self.color = color[:3]
        self.alpha = color[3] if len(color) > 3 else 255
        try:
            self._font = pygame.font.Font(path, int(size) * self._scale)
        except Exception:
            self._font = pygame.font.Font(None, int(size) * self._scale)

    def render(self, text):
        """Render *text* and return a _Bitmap."""
        if self.outline is None:
            surf = self._font.render(str(text), True, self.color)
        else:
            surf = self._render_outlined(str(text))
        if self.alpha < 255:
            surf.set_alpha(self.alpha)
        return _Bitmap(surf, hotspot=None)

    def _positions(self, text):
        """X of each letter: the font's own kerning plus even tracking.

        The tracking makes room for the thickened strokes, so borders of
        neighbour letters meet without covering each other.
        """
        tracking = 2 * self._bold + self._border * 0.35
        x = 0.0
        positions = []
        for i, char in enumerate(text):
            positions.append(round(x))
            following = text[i + 1:i + 2]
            x += (self._font.size(char + following)[0]
                  - self._font.size(following)[0] + tracking)
        return positions, max(1, round(x - tracking)) if text else 1

    def _glyph(self, char, color, radius):
        """One thickened letter at final size, cached for all fonts."""
        key = (*self._key, char, tuple(color[:3]), radius)
        if key in self._glyphs:
            return self._glyphs[key]
        # The same canvas for border and face keeps both aligned
        margin = self._margin * self._scale
        face = self._font.render(char, True, color)
        size = [math.ceil((n + 2 * margin) / self._scale) * self._scale
                for n in face.get_size()]
        surf = pygame.Surface(size, pygame.SRCALPHA, 32)
        # Transparent pixels keep the letter color: no halo when reduced
        surf.fill((*color[:3], 0))
        offsets = {(0, 0)}
        for ring in (radius, radius / 2):
            offsets |= {(round(ring * math.cos(k * math.pi / 12)),
                         round(ring * math.sin(k * math.pi / 12)))
                        for k in range(24)}
        for dx, dy in offsets:
            surf.blit(face, (margin + dx, margin + dy))
        surf = pygame.transform.smoothscale(
            surf, (size[0] // self._scale, size[1] // self._scale))
        self._glyphs[key] = surf
        return surf

    def _render_outlined(self, text):
        positions, width = self._positions(text)
        surf = pygame.Surface(
            (math.ceil(width / self._scale) + 2 * self._margin,
             math.ceil(self._font.get_height() / self._scale)
             + 2 * self._margin), pygame.SRCALPHA, 32)
        for color, radius in ((self.outline, self._bold + self._border),
                              (self.color, self._bold)):
            for char, x in zip(text, positions):
                surf.blit(self._glyph(char, color, radius),
                          (round(x / self._scale), 0))
        return surf
