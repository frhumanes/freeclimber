"""Resource loading and caching — replaces pygext resource system."""

import pygame


class _Bitmap:
    """Wrapper around pygame.Surface that mimics pygext's compiled bitmap.

    In the original pygext, bitmaps had an OpenGL display-list id
    (``_listid``) and a ``compile()`` method.  Game code sometimes checks
    ``shape._listid is None`` and calls ``shape.compile()`` — both are
    now harmless no-ops because we use SDL2 textures at draw time.
    """

    def __init__(self, surface, hotspot=None):
        self.surface = surface
        self.width = surface.get_width()
        self.height = surface.get_height()
        # hotspot: fractional anchor (0-1, 0-1) or None for center
        self.hotspot = hotspot
        # Compatibility stub — game code checks this
        self._listid = True
        # Reduced copies: _mips[n] is the surface at 1/2**n size
        self._mips = [surface]

    def mip_level(self, scale):
        """Smallest halved copy that is still >= the size drawn at *scale*."""
        level = 0
        size = min(self.width, self.height)
        while scale <= 0.5 and size >= 4:
            scale *= 2
            size //= 2
            level += 1
        return level

    def get_mip(self, level):
        """Return the surface halved *level* times (built once, cached).

        Drawing a large sprite at a small scale skips source pixels and
        breaks thin outlines; starting from a close-sized copy avoids it.
        """
        while len(self._mips) <= level:
            prev = self._mips[-1]
            if prev.get_bitsize() < 24:
                rgba = pygame.Surface(prev.get_size(), pygame.SRCALPHA, 32)
                rgba.blit(prev, (0, 0))
                prev = rgba
            size = (max(1, prev.get_width() // 2),
                    max(1, prev.get_height() // 2))
            self._mips.append(pygame.transform.smoothscale(prev, size))
        return self._mips[level]

    def compile(self):
        """No-op kept for API compatibility."""
        pass

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height


class ResourceHandler:
    """Loads and caches image surfaces."""

    def __init__(self):
        self._cache = {}

    def get_surface(self, path, hotspot=None):
        key = (path, hotspot if hotspot is not None else "default")
        if key not in self._cache:
            try:
                surf = pygame.image.load(path)
            except Exception:
                return None
            bmp = _Bitmap(surf, hotspot)
            self._cache[key] = bmp
        return self._cache[key]

    def get_bitmap(self, path, hotspot=None):
        """Alias for get_surface — matches pygext API."""
        return self.get_surface(path, hotspot)

    def clear(self):
        self._cache.clear()


resources = ResourceHandler()
