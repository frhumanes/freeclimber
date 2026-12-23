"""GLFont wrapper — replaces pygext's OpenGL font with pygame.font."""

import pygame
from .resources import _Bitmap


class GLFont:
    """Font wrapper compatible with pygext's GLFont API.

    Usage::

        font = GLFont(("/path/to/font.ttf", 24), (255, 255, 255))
        surface = font.render("Hello")
    """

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
        self._bold = max(1, round(size * 0.04))
        self._border = max(1, round(size * 0.07))
        self.color = color[:3]
        self.alpha = color[3] if len(color) > 3 else 255
        try:
            self._font = pygame.font.Font(path, int(size))
        except Exception:
            self._font = pygame.font.Font(None, int(size))

    def render(self, text):
        """Render *text* and return a _Bitmap."""
        if self.outline is None:
            surf = self._font.render(str(text), True, self.color)
        else:
            surf = self._render_outlined(str(text))
        if self.alpha < 255:
            surf.set_alpha(self.alpha)
        return _Bitmap(surf, hotspot=None)

    def _render_outlined(self, text):
        margin = self._bold + self._border
        face = self._font.render(text, True, self.color)
        edge = self._font.render(text, True, self.outline)
        surf = pygame.Surface((face.get_width() + 2 * margin,
                               face.get_height() + 2 * margin),
                              pygame.SRCALPHA, 32)
        for layer, radius in ((edge, margin), (face, self._bold)):
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if dx * dx + dy * dy <= radius * radius + 1:
                        surf.blit(layer, (margin + dx, margin + dy))
        return surf
