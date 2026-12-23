"""High scores: the saved table, its screen and the initials entry."""

import os
from pygame.locals import *
from .engine import *
from .config import *
from .options import Options, PadNavigation

SELECTED_RESOLUTION = get_game_resolution()

_COLOR_TEXT = (225, 220, 240)
_LETTERS = "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ0123456789"


class Records:
    """Best finished games, highest score first."""

    SIZE = 10

    def __init__(self, path=None):
        self.path = path or user_file("records.json")
        self.entries = []
        data = read_json(self.path)
        if isinstance(data, list):
            self.entries = [e for e in data if self._valid(e)]
            self._sort()

    @staticmethod
    def _valid(e):
        return (isinstance(e, dict)
                and isinstance(e.get("name"), str) and len(e["name"]) == 3
                and all(type(e.get(k)) is int for k in ("score", "building", "floor"))
                and e.get("difficulty") in settings.DIFFICULTIES)

    def _sort(self):
        # Stable: on a tie the older record stays above
        self.entries.sort(key=lambda e: -e["score"])
        del self.entries[self.SIZE:]

    def qualifies(self, score):
        return score > 0 and (len(self.entries) < self.SIZE
                              or score > self.entries[-1]["score"])

    def add(self, entry):
        """Insert *entry*, save, and return its position (or None)."""
        self.entries.append(entry)
        self._sort()
        write_json(self.path, self.entries)
        for i, e in enumerate(self.entries):
            if e is entry:
                return i
        return None


records = Records()


class _Panel(PadNavigation, Scene):
    """Menu background with a title and a framed panel."""

    title = ""
    panel_height = 0.72

    def enter(self):
        self.new_layer("bg")
        self.new_stabile("ui")
        play_music('menuintro.ogg', -1)
        screen.clear_color = (255, 255, 255, 255)
        W, H = SELECTED_RESOLUTION
        bg = Entity(os.path.join(LINUX_GAME_PATH, "images", "menu",
                                 "main-bg.jpg"))
        bg.set(centerx=W // 2, centery=H // 2,
               scale=max(W / bg.width, H / bg.height)).place("bg")
        self.text(self.title, W // 2, H * 0.09, H // 13, UI_WHITE)
        self.panel = Entity(os.path.join(LINUX_GAME_PATH, "images", "common",
                                         "status.png"))
        self.panel.set(scale=H * self.panel_height / self.panel.height)
        if self.panel.width > W * 0.98:
            self.panel.set(scale=self.panel.scale * W * 0.98
                           / self.panel.width)
        self.panel.set(centerx=W // 2, centery=int(H * 0.52)).place("ui")

    def text(self, string, x, y, size, color, align="centerx"):
        entity = TextEntity(GLFont((UI_FONT, int(size)), color, UI_INK),
                            string)
        return entity.set(**{align: x, "centery": int(y)}).place("ui")


class RecordsScreen(_Panel):

    title = "RÉCORDS"

    def init(self, previous_scene=None, highlight=None):
        self.previous_scene = previous_scene
        self.highlight = highlight

    def enter(self):
        super().enter()
        W, H = SELECTED_RESOLUTION
        panel = self.panel
        size = panel.height / 19
        columns = ((0.13, "right"), (0.16, "left"), (0.39, "right"),
                   (0.57, "right"), (0.73, "right"), (0.90, "right"))

        def row(cells, y, color):
            for cell, (x, align) in zip(cells, columns):
                entity = self.text(cell, panel.left + panel.width * x, y,
                                   size, color, align)
                if color is UI_GOLD and highlighted:
                    entity.do(Blink(0.45, 0.2, repeats=8))
        highlighted = False
        row(("", "", "Puntos", "Edificio", "Plantas", "Nivel"),
            panel.top + panel.height * 0.17, UI_GOLD)
        for i in range(records.SIZE):
            y = panel.top + panel.height * (0.24 + 0.063 * i)
            highlighted = i == self.highlight
            color = UI_GOLD if highlighted else _COLOR_TEXT
            if i < len(records.entries):
                e = records.entries[i]
                cells = ("%d" % (i + 1), e["name"], "%d" % e["score"],
                         "%d" % e["building"], "%d" % e["floor"],
                         Options.DIFFICULTY_NAMES[e["difficulty"]])
            else:
                cells = ("%d" % (i + 1), "---", "-", "-", "-", "-")
            row(cells, y, color)
        self.text("Intro o Esc: volver", W // 2, H * 0.94, H // 28,
                  _COLOR_TEXT)

    def _back(self):
        play_audio('ok.ogg', 0.75)
        director.set_scene(self.previous_scene)

    def handle_keydown(self, ev):
        if ev.key in (K_RETURN, K_SPACE, K_ESCAPE):
            self._back()

    def handle_joybuttondown(self, ev):
        if ev.button in (0, 1, 8):
            self._back()


class EnterInitials(_Panel):
    """Asks for three initials; proposes the last ones used."""

    title = "¡NUEVO RÉCORD!"
    panel_height = 0.5

    def init(self, previous_scene=None, entry=None):
        self.previous_scene = previous_scene
        self.entry = entry
        self._letters = list(settings.initials)
        self._slot = 0

    def enter(self):
        super().enter()
        W, H = SELECTED_RESOLUTION
        self.text("%d puntos" % self.entry["score"], W // 2,
                  self.panel.top + self.panel.height * 0.24, H // 17,
                  UI_GOLD)
        self._size = H // 6
        self._slots = [
            self.text(c, W // 2 + (i - 1) * H * 0.17,
                      self.panel.top + self.panel.height * 0.58,
                      self._size, _COLOR_TEXT)
            for i, c in enumerate(self._letters)]
        self.text("Escribe tus iniciales o usa las flechas", W // 2,
                  H * 0.84, H // 28, _COLOR_TEXT)
        self.text("Intro: guardar", W // 2, H * 0.90, H // 28, _COLOR_TEXT)
        self._refresh()

    def _refresh(self):
        for i, slot in enumerate(self._slots):
            x = slot.centerx
            slot._font = GLFont((UI_FONT, self._size), UI_GOLD
                                if i == self._slot else _COLOR_TEXT, UI_INK)
            slot.set_text(self._letters[i])
            slot.centerx = x

    def navigate(self, dx, dy):
        if dx:
            self._slot = max(0, min(2, self._slot + dx))
        if dy:
            i = _LETTERS.index(self._letters[self._slot]) + dy
            self._letters[self._slot] = _LETTERS[i % len(_LETTERS)]
        self._refresh()
        play_audio('cliki.ogg', 0.5)

    def _type(self, letter):
        self._letters[self._slot] = letter
        self.navigate(1, 0)

    def _save(self):
        if self.entry is None:
            return          # already saved, waiting for the scene change
        name = "".join(self._letters)
        settings.initials = name
        settings.save()
        position = records.add(dict(self.entry, name=name))
        self.entry = None
        play_audio('bien.ogg', 0.75)
        director.set_scene(RecordsScreen(previous_scene=self.previous_scene,
                                         highlight=position))

    def handle_keydown(self, ev):
        letter = ev.unicode.upper()
        if ev.key in (K_RETURN, K_KP_ENTER, K_ESCAPE):
            self._save()            # never lose a record by leaving
        elif ev.key in (K_LEFT, K_BACKSPACE):
            self.navigate(-1, 0)
        elif ev.key == K_RIGHT:
            self.navigate(1, 0)
        elif ev.key == K_UP:
            self.navigate(0, -1)
        elif ev.key == K_DOWN:
            self.navigate(0, 1)
        elif letter and letter in _LETTERS:
            self._type(letter)

    def handle_joybuttondown(self, ev):
        if ev.button in (0, 1):
            if self._slot < 2:
                self.navigate(1, 0)
            else:
                self._save()
        elif ev.button == 8:
            self._save()
