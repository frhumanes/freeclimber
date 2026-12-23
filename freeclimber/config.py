#       This program is free software; you can redistribute it and/or modify
#       it under the terms of the GNU General Public License as published by
#       the Free Software Foundation; either version 2 of the License, or
#       (at your option) any later version.
#
#       This program is distributed in the hope that it will be useful,
#       but WITHOUT ANY WARRANTY; without even the implied warranty of
#       MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#       GNU General Public License for more details.
#
#       You should have received a copy of the GNU General Public License
#       along with this program; if not, write to the Free Software
#       Foundation, Inc., 51 Franklin Street, Fifth floor, Boston,
#       MA 02110-1301, USA.

import json
import os
import sys
import traceback
from time import time
import pygame
pygame.mixer.pre_init(44100, -16, 2, 3702)

VERSION = '0.12.0'

import gettext

# Multi-lingual support
_ = gettext.gettext
gettext.textdomain("freeclimber")
gettext.bindtextdomain("freeclimber", "./translations")

# --- Fixed paths ---
_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
LINUX_GAME_PATH = os.path.join(_PACKAGE_DIR, "data")
INTRO_PATH = os.path.join("images", "intro")
MUSIC_PATH = os.path.join("music")

# --- On-screen text style (shared by menu, HUD and messages) ---
UI_FONT = os.path.join(LINUX_GAME_PATH, "fonts", "TUFFY.TTF")
UI_INK = (43, 26, 30)
UI_GOLD = (255, 201, 51)
UI_WHITE = (255, 255, 255)

# --- Resolution tables ---
RESOLUTIONS = {
    "4:3":  {"low": (800, 600),  "medium": (1024, 768), "high": (1280, 1024)},
    "16:9": {"low": (1280, 720), "medium": (1366, 768), "high": (1920, 1080)},
}

# --- Fixed defaults ---
FPS = 60.0
CONTROLLER = 'keyboard'


def _detect_detail(w, h, aspect):
    """Pick the best detail level that fits within the detected resolution."""
    for detail in ("high", "medium", "low"):
        rw, rh = RESOLUTIONS[aspect][detail]
        if rw <= w and rh <= h:
            return detail
    return "low"


def user_file(name):
    """Path of a per-user file (the package folder may be read-only)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = (os.environ.get("XDG_CONFIG_HOME")
                or os.path.expanduser("~/.config"))
    return os.path.join(base, "freeclimber", name)


def read_json(path):
    """Parsed contents of *path*, or None if missing or damaged."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path, data):
    """Replace *path* in one step, so a crash cannot leave it half written."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        formatExceptionInfo()


class Settings:
    """User preferences, kept between sessions.

    Always read them through the shared ``settings`` instance: copying a
    value to a module constant would miss later changes from the menu.
    """

    DIFFICULTIES = ("easy", "normal", "hard")
    SCREENS = ("window", "fill", "bars")

    def __init__(self, path=None):
        self.path = path or user_file("settings.json")
        self.volume = 50
        self.difficulty = "normal"
        self.screen = "window"
        self.initials = "AAA"
        self.size = None            # (w, h); None = best fit for the monitor
        self.load()

    @staticmethod
    def sizes():
        return [size for details in RESOLUTIONS.values()
                for size in details.values()]

    def load(self):
        """Read the file, ignoring missing or invalid values one by one."""
        data = read_json(self.path)
        if not isinstance(data, dict):
            return

        def number(key, lo, hi):
            v = data.get(key)
            if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi:
                setattr(self, key, v)
        number("volume", 0, 100)
        if data.get("difficulty") in self.DIFFICULTIES:
            self.difficulty = data["difficulty"]
        if data.get("screen") in self.SCREENS:
            self.screen = data["screen"]
        initials = data.get("initials")
        if (isinstance(initials, str) and len(initials) == 3
                and initials.isalnum() and initials == initials.upper()):
            self.initials = initials
        size = data.get("size")
        if isinstance(size, list) and tuple(size) in self.sizes():
            self.size = tuple(size)

    def save(self):
        data = {k: getattr(self, k) for k in
                ("volume", "difficulty", "screen", "size", "initials")}
        write_json(self.path, data)

    @property
    def dif(self):
        """Difficulty as a number: 1 (easy) to 3 (hard)."""
        return self.DIFFICULTIES.index(self.difficulty) + 1

    @property
    def resolution(self):
        if self.size is None:
            self.size = _best_size()
        return self.size

    @property
    def aspect(self):
        for aspect, details in RESOLUTIONS.items():
            if self.resolution in details.values():
                return aspect
        return "4:3"


def _best_size():
    """Largest 4:3 size that fits the monitor."""
    pygame.display.init()
    info = pygame.display.Info()
    detail = _detect_detail(info.current_w, info.current_h, "4:3")
    return RESOLUTIONS["4:3"][detail]


settings = Settings()
if "--window" in sys.argv:
    # Way out if a saved fullscreen mode does not work on this monitor
    settings.screen = "window"


def debug(msg):
    if "--debug" in sys.argv:
        if pygame.time.get_ticks():
            now = pygame.time.get_ticks() / 1000.0
        else:
            now = time()
        print("[%.3f] %s" % (now, msg))


_game_resolution = None

def get_game_resolution():
    global _game_resolution
    if _game_resolution is None:
        w, h = settings.resolution
        _game_resolution = [w, h]
    return _game_resolution

def set_game_resolution(w, h):
    """Update the shared resolution in place (screen mode changes)."""
    res = get_game_resolution()
    res[0] = w
    res[1] = h


def formatExceptionInfo(inst=None, maxTBlevel=15):
    cla, exc, trbk = sys.exc_info()
    excName = cla.__name__
    try:
        excArgs = exc.__dict__["args"]
    except KeyError:
        excArgs = inst and inst or "<no args>"
    excTb = traceback.format_tb(trbk, maxTBlevel)
    tb = '\n'
    for l in excTb:
        tb += '     -' + l + '\n'
    debug("<<<Exception>>>\n    Type: %s\n    Error: %s\n    TraceBack: %s\n    " % (excName, excArgs, tb))
    return (excName, excArgs, excTb)


def available_controllers():
    controllers = ['keyboard']
    try:
        pygame.init()
    except Exception:
        pass
    else:
        pygame.joystick.init()
        n = pygame.joystick.get_count()
        for i in range(n):
            j = pygame.joystick.Joystick(i)
            j.init()
            if j.get_numaxes() > 4:
                controllers.append('gamepad' + str(i))
    return controllers


_looping_music = None


def play_music(file, loops=0):
    """Play a music file. A looping file that is already on keeps playing."""
    global _looping_music
    try:
        music = pygame.mixer.music
        music.set_volume(settings.volume * 0.01)
        if loops == -1 and file == _looping_music and music.get_busy():
            return
        music.load(os.path.join(LINUX_GAME_PATH, MUSIC_PATH, file))
        music.play(loops)
        _looping_music = file if loops == -1 else None
    except Exception:
        formatExceptionInfo()


def fade_music(msecs):
    global _looping_music
    _looping_music = None
    try:
        pygame.mixer.music.fadeout(msecs)
    except Exception:
        formatExceptionInfo()


def play_audio(file, f=1.0, d=None):
    if d is not None and d >= 0:
        f = f * (0.8 - d / (max(get_game_resolution()) * 2 // 3))
    if settings.volume and f > 0:
        try:
            fx = pygame.mixer.Sound(os.path.join(LINUX_GAME_PATH, MUSIC_PATH, file))
            fx.set_volume(settings.volume * 0.01 * f)
            fx.play()
        except Exception:
            formatExceptionInfo()
