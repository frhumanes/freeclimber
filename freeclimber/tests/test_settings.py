"""Tests for settings persistence, day cycle and screen flow (headless)."""

import json
import os
import tempfile

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["SDL_RENDER_DRIVER"] = "software"
# Never touch the real user settings
_tmp = tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = _tmp.name

from freeclimber.config import Settings, settings, get_game_resolution


def _path(name):
    return os.path.join(_tmp.name, name, "settings.json")


def test_roundtrip():
    s = Settings(_path("a"))
    assert (s.volume, s.difficulty, s.levels, s.screen) == (
        50, "normal", 25, "window")
    s.volume, s.difficulty, s.levels = 0, "hard", 40
    s.screen, s.size = "bars", (1280, 720)
    s.save()
    t = Settings(_path("a"))
    assert (t.volume, t.difficulty, t.levels, t.screen, t.size) == (
        0, "hard", 40, "bars", (1280, 720))
    assert t.dif == 3
    assert t.aspect == "16:9"
    print("  [OK] Settings round trip")


def test_bad_files():
    path = _path("b")
    os.makedirs(os.path.dirname(path))
    bad = {"volume": 900, "levels": True, "difficulty": [], "screen": "x",
           "size": [1, 2]}
    for text in ("", "{", "[]", json.dumps(bad)):
        with open(path, "w") as f:
            f.write(text)
        s = Settings(path)
        assert (s.volume, s.difficulty, s.levels, s.screen, s.size) == (
            50, "normal", 25, "window", None), text
    with open(path, "w") as f:
        json.dump(dict(bad, volume=70), f)
    assert Settings(path).volume == 70  # valid values survive bad ones
    print("  [OK] Invalid settings files")


def test_palette():
    from freeclimber.daylight import palette
    assert palette(0)[0] == (255, 255, 255)
    assert palette(-1) == palette(0)
    assert palette(2) == palette(1)
    assert palette(0)[-3:] == (0, 0, 0)
    assert palette(1)[-3:] == (255, 255, 255)
    for i in range(101):
        for v in palette(i / 100):
            for c in (v if isinstance(v, tuple) else (v,)):
                assert 0 <= c <= 255
    print("  [OK] Day palette")


def _enter(scene):
    from freeclimber.engine import director
    director._set_scene_immediate(scene)
    return scene


def test_options_screen():
    from freeclimber.engine import director, screen
    from freeclimber.menu import Menu
    from freeclimber.options import Options, apply_screen_mode
    settings.size = (1024, 768)
    apply_screen_mode()
    menu = _enter(Menu())
    options = _enter(Options(previous_scene=menu))
    options.navigate(1, 0)
    assert settings.volume == 60
    options.navigate(0, 1)
    options.navigate(1, 0)
    assert settings.difficulty == "hard"
    options.navigate(0, 3)
    options.navigate(1, 0)
    assert settings.size == (1280, 1024)
    shared = get_game_resolution()
    options._back()
    assert director._next_scene is menu
    assert shared == [1280, 1024]
    assert screen._window.size == (1280, 1024)
    _enter(menu)
    menu.leave()
    assert Settings(settings.path).volume == 60
    assert Settings(settings.path).size == (1280, 1024)
    print("  [OK] Options screen")


def test_game_day():
    from freeclimber.game import Game
    settings.levels = 12
    game = _enter(Game())
    for _ in range(10):
        game.state_loading_realtick()
    game.timer.cancel()
    windows = [e for row in game.escenario.escenario for e in row
               if hasattr(e, "light_hour")]

    def lit():
        return sum(w.lit for w in windows)
    morning = lit()
    assert morning < len(windows) * 0.3
    counts = [morning]
    for level in (5, 8, 12):
        for _ in range(700):
            game.daylight.follow(level, 12)
        counts.append(lit())
    assert counts == sorted(counts) and counts[-1] > len(windows) * 0.7, counts
    assert game.daylight.progress == 1
    game.daylight.follow(2, 12)
    assert game.daylight.progress == 1      # time never goes back

    game.player.level = 12
    y = game.minimap._marker.y
    for _ in range(100):
        game.minimap.follow(game.player)
    assert game.minimap._marker.y < y
    assert game.minimap._marker.y > game.minimap._map.top
    print("  [OK] Day cycle and minimap in a real game")


def test_victory():
    from freeclimber.engine import director
    from freeclimber.game import Game
    settings.levels = 12
    H = get_game_resolution()[1]
    for start in (0.3, 0.75):               # highest and lowest arrival
        game = _enter(Game())
        for _ in range(10):
            game.state_loading_realtick()
        game.timer.cancel()
        game.secs = []
        player = game.player
        player.abort_actions()
        player.level = 12
        player.y = start * H
        roof = game.escenario.escenario[0][3]
        gap = roof.y - player.y
        game.end_game()
        most = 0
        for _ in range(60 * 14):
            director.reactor.tick(1 / 60)
            most = max(most, len(game.system._particles))
        # On the roof, near the bottom, and moved along with the building
        assert abs(player.y - 0.8 * H) < 6, player.y / H
        climbed = gap - (roof.y - player.y)
        assert abs(climbed + player.altura * 2 // 3) < 6, climbed
        assert most > 200
        assert not [e for e in game.get_layer('actors')
                    if type(e).__name__ == 'StaticOsbtacleEffect'
                    and not e.hidden]
        assert not game.system._particles   # the show ends by itself
    print("  [OK] Victory scene")


if __name__ == "__main__":
    print("Game tests:")
    test_roundtrip()
    test_bad_files()
    test_palette()
    test_options_screen()
    test_game_day()
    test_victory()
    print("\nAll tests passed!")
