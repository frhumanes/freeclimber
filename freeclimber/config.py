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

import os
import sys
import traceback
from time import time
import pygame
pygame.mixer.pre_init(44100, -16, 2, 3702)

VERSION = '0.10.0'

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


def _detect_aspect(w, h):
    """Return the closest aspect ratio string for the given resolution."""
    ratio = w / h
    aspects = {
        "4:3":  4 / 3,
        "16:9": 16 / 9,
    }
    best = min(aspects, key=lambda k: abs(aspects[k] - ratio))
    return best


def _detect_detail(w, h, aspect):
    """Pick the best detail level that fits within the detected resolution."""
    for detail in ("high", "medium", "low"):
        rw, rh = RESOLUTIONS[aspect][detail]
        if rw <= w and rh <= h:
            return detail
    return "low"


def _ask(prompt, default, validator=None):
    """Ask a question on the console. Enter accepts default."""
    try:
        raw = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raw = ""
    if not raw:
        return default
    if validator:
        result = validator(raw)
        if result is not None:
            return result
        print("  Valor no valido, usando default: %s" % default)
        return default
    return raw


def _configure():
    """Ask the user for settings via console, with sensible defaults."""
    global ASPECT, DETAIL, FULLSCREEN, FULLSCREEN_MODE, VOLUME, DIFFICULTY, DIF, LEVELS

    def valid_bool(v):
        if v.lower() in ("s", "si", "y", "yes", "1", "true"):
            return True
        if v.lower() in ("n", "no", "0", "false"):
            return False
        return None

    # Autodetect resolution
    pygame.display.init()
    info = pygame.display.Info()
    det_w, det_h = info.current_w, info.current_h
    pygame.display.quit()

    det_aspect = _detect_aspect(det_w, det_h)

    print("\n=== FreeClimber - Configuracion ===")
    print("  Pantalla detectada: %dx%d (%s)" % (det_w, det_h, det_aspect))

    # Fullscreen first — determines resolution strategy
    FULLSCREEN = _ask("  Pantalla completa? [s/N]: ", False, valid_bool)

    FULLSCREEN_MODE = "fill"
    if FULLSCREEN:
        # In fullscreen, auto-select best resolution for 4:3
        ASPECT = "4:3"
        DETAIL = _detect_detail(det_w, det_h, ASPECT)
        print("  Resolucion base: %dx%d (4:3 %s)" % (*RESOLUTIONS[ASPECT][DETAIL], DETAIL))

        def valid_fsmode(v):
            if v in ("1", "fill", "rellenar"):
                return "fill"
            if v in ("2", "bars", "barras"):
                return "bars"
            return None
        print("  Modo fullscreen:")
        print("    1) fill   - ajustar ancho al monitor (mas area visible)")
        print("    2) bars   - mantener resolucion con franjas negras")
        FULLSCREEN_MODE = _ask("  Modo [1/fill]: ", "fill", valid_fsmode)
    else:
        # Windowed — let user pick resolution
        ASPECT = "4:3"
        DETAIL = _detect_detail(det_w, det_h, ASPECT)
        res = RESOLUTIONS[ASPECT][DETAIL]
        ans = _ask("  Resolucion %dx%d? [S/n]: " % res, "s")
        if ans.lower().startswith("n"):
            aspects = list(RESOLUTIONS.keys())
            print("  Relaciones de aspecto: %s" % ", ".join(aspects))
            def valid_aspect(v):
                return v if v in aspects else None
            ASPECT = _ask("  Aspecto [%s]: " % ASPECT, ASPECT, valid_aspect)
            details = list(RESOLUTIONS[ASPECT].keys())
            print("  Detalles disponibles: %s" % ", ".join(details))
            def valid_detail(v):
                return v if v in details else None
            DETAIL = _ask("  Detalle [%s]: " % DETAIL, DETAIL, valid_detail)

    # Volume
    def valid_volume(v):
        try:
            n = int(v)
            if 0 <= n <= 100:
                return n
        except ValueError:
            pass
        return None
    VOLUME = _ask("  Volumen 0-100 [50]: ", 50, valid_volume)

    # Difficulty
    diff_map = {"easy": 1, "normal": 2, "hard": 3}
    def valid_diff(v):
        return v if v in diff_map else None
    DIFFICULTY = _ask("  Dificultad (easy/normal/hard) [normal]: ", "normal", valid_diff)
    DIF = diff_map[DIFFICULTY]

    # Levels
    def valid_levels(v):
        try:
            n = int(v)
            if 1 <= n <= 100:
                return n
        except ValueError:
            pass
        return None
    LEVELS = _ask("  Niveles 1-100 [25]: ", 25, valid_levels)

    res = RESOLUTIONS[ASPECT][DETAIL]
    mode_str = "fullscreen %s" % FULLSCREEN_MODE if FULLSCREEN else "windowed"
    print("  Configuracion lista: %dx%d %s\n" % (res[0], res[1], mode_str))


# --- Run configuration on import ---
_configure()


def define_difficulty():
    global DIF
    if DIFFICULTY == 'hard':
        DIF = 3
    elif DIFFICULTY == 'normal':
        DIF = 2
    else:
        DIF = 1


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
        w, h = RESOLUTIONS[ASPECT][DETAIL]
        _game_resolution = [w, h]
    return _game_resolution

def set_game_resolution(w, h):
    """Update the shared resolution in place (used by fullscreen fill mode)."""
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


def play_audio(file, f=1.0, d=None):
    if d is not None and d >= 0:
        f = f * (0.8 - d / (max(get_game_resolution()) * 2 // 3))
    if VOLUME and f > 0:
        try:
            fx = pygame.mixer.Sound(os.path.join(LINUX_GAME_PATH, MUSIC_PATH, file))
            fx.set_volume(VOLUME * 0.01 * f)
            fx.play()
        except Exception:
            formatExceptionInfo()
