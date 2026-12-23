"""Options screen: edits the shared settings and saves them on exit."""

import os
from pygame.locals import *
from .engine import *
from .config import *

SELECTED_RESOLUTION = get_game_resolution()

_COLOR_SELECTED = UI_GOLD
_COLOR_IDLE = (225, 220, 240)


def apply_screen_mode():
    """Create or change the window according to the settings."""
    size = screen.init(settings.resolution,
                       fullscreen=settings.screen != "window",
                       fullscreen_mode=settings.screen,
                       title="FreeClimber")
    set_game_resolution(*size)


class PadNavigation:
    """Turns gamepad stick movements into single ``navigate(dx, dy)`` steps."""

    _pad_centered = True

    def handle_joyaxismotion(self, ev):
        if ev.axis > 1:
            return
        if abs(ev.value) < 0.4:
            self._pad_centered = True
        elif abs(ev.value) > 0.7 and self._pad_centered:
            self._pad_centered = False
            step = 1 if ev.value > 0 else -1
            self.navigate(*((step, 0) if ev.axis == 0 else (0, step)))

    def navigate(self, dx, dy):
        pass


def _cycle(values, current, step):
    values = list(values)
    return values[(values.index(current) + step) % len(values)]


class Options(PadNavigation, Scene):

    _DIFFICULTY_NAMES = {"easy": "Fácil", "normal": "Normal",
                         "hard": "Difícil"}
    _SCREEN_NAMES = {"window": "Ventana", "fill": "Completa",
                     "bars": "Completa con franjas"}

    def init(self, previous_scene=None):
        self.previous_scene = previous_scene
        self._row = 0
        self._rows = (
            ("Volumen", self._volume_text, self._change_volume),
            ("Dificultad", self._difficulty_text, self._change_difficulty),
            ("Plantas", self._levels_text, self._change_levels),
            ("Pantalla", self._screen_text, self._change_screen),
            ("Tamaño", self._size_text, self._change_size),
            ("VOLVER", None, None),
        )

    def enter(self):
        self._initial_screen = (settings.screen, settings.resolution)
        self.new_layer("bg")
        self.new_stabile("ui")
        W, H = SELECTED_RESOLUTION

        bg = Entity(os.path.join(LINUX_GAME_PATH, "images", "menu",
                                 "main-bg.jpg"))
        bg.set(centerx=W // 2, centery=H // 2,
               scale=max(W / bg.width, H / bg.height)).place("bg")

        self._size = H // 23
        title = TextEntity(GLFont((UI_FONT, H // 11), UI_WHITE, UI_INK),
                           "OPCIONES")
        title.set(centerx=W // 2, centery=int(H * 0.13)).place("ui")

        panel = Entity(os.path.join(LINUX_GAME_PATH, "images", "common",
                                    "status.png"))
        panel.set(scale=H * 0.62 / panel.height)
        panel.set(centerx=W // 2, centery=int(H * 0.52)).place("ui")
        self._left = panel.left + panel.width * 0.13
        self._right = panel.right - panel.width * 0.13

        self._labels = []
        self._values = []
        for i, (label, _, _) in enumerate(self._rows):
            y = panel.top + panel.height * (0.2 + 0.12 * i)
            name = TextEntity(self._font(i), label).set(centery=y)
            value = TextEntity(self._font(i), "").set(centery=y)
            self._labels.append(name.place("ui"))
            self._values.append(value.place("ui"))
        hint = TextEntity(
            GLFont((UI_FONT, H // 28), _COLOR_IDLE, UI_INK),
            "Flechas: elegir y cambiar   Esc: volver")
        hint.set(centerx=W // 2, centery=int(H * 0.92)).place("ui")
        self._refresh()

    def leave(self):
        settings.save()

    def _font(self, i):
        color = _COLOR_SELECTED if i == self._row else _COLOR_IDLE
        return GLFont((UI_FONT, self._size), color, UI_INK)

    def _refresh(self):
        for i, (label, text, _) in enumerate(self._rows):
            name, value = self._labels[i], self._values[i]
            name._font = value._font = self._font(i)
            name.set_text(label)
            if text is None:
                name.centerx = SELECTED_RESOLUTION[0] // 2
                continue
            name.left = self._left
            value.set_text(("< %s >" if i == self._row else "%s") % text())
            value.right = self._right

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------

    def _volume_text(self):
        return "%d %%" % settings.volume if settings.volume else "Silencio"

    def _change_volume(self, step):
        settings.volume = max(0, min(100, settings.volume + 10 * step))
        try:
            pygame.mixer.music.set_volume(settings.volume * 0.01)
        except Exception:
            formatExceptionInfo()

    def _difficulty_text(self):
        return self._DIFFICULTY_NAMES[settings.difficulty]

    def _change_difficulty(self, step):
        settings.difficulty = _cycle(settings.DIFFICULTIES,
                                     settings.difficulty, step)

    def _levels_text(self):
        return "%d" % settings.levels

    def _change_levels(self, step):
        settings.levels = max(settings.MIN_LEVELS,
                              min(settings.MAX_LEVELS,
                                  settings.levels + 5 * step))

    def _screen_text(self):
        return self._SCREEN_NAMES[settings.screen]

    def _change_screen(self, step):
        settings.screen = _cycle(settings.SCREENS, settings.screen, step)

    def _size_text(self):
        return "%d x %d" % settings.resolution

    def _change_size(self, step):
        settings.size = _cycle(settings.sizes(), settings.resolution, step)

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    def navigate(self, dx, dy):
        if dy:
            self._row = (self._row + dy) % len(self._rows)
        elif dx and self._rows[self._row][2]:
            self._rows[self._row][2](dx)
        self._refresh()
        play_audio('cliki.ogg', 0.5)

    def _back(self):
        play_audio('ok.ogg', 0.75)
        if (settings.screen, settings.resolution) != self._initial_screen:
            apply_screen_mode()
        director.set_scene(self.previous_scene)

    def _accept(self):
        if self._rows[self._row][2]:
            self.navigate(1, 0)
        else:
            self._back()

    def handle_keydown(self, ev):
        if ev.key in (K_UP, K_w):
            self.navigate(0, -1)
        elif ev.key in (K_DOWN, K_s):
            self.navigate(0, 1)
        elif ev.key in (K_LEFT, K_a):
            self.navigate(-1, 0)
        elif ev.key in (K_RIGHT, K_d):
            self.navigate(1, 0)
        elif ev.key in (K_RETURN, K_SPACE):
            self._accept()
        elif ev.key == K_ESCAPE:
            self._back()

    def handle_joybuttondown(self, ev):
        if ev.button in (0, 1):
            self._accept()
        elif ev.button == 8:
            self._back()
