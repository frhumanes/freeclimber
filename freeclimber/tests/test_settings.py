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
    assert (s.volume, s.difficulty, s.screen) == (50, "normal", "window")
    s.volume, s.difficulty = 0, "hard"
    s.screen, s.size = "bars", (1280, 720)
    s.save()
    t = Settings(_path("a"))
    assert (t.volume, t.difficulty, t.screen, t.size) == (
        0, "hard", "bars", (1280, 720))
    assert t.dif == 3
    assert t.aspect == "16:9"
    print("  [OK] Settings round trip")


def test_bad_files():
    path = _path("b")
    os.makedirs(os.path.dirname(path))
    bad = {"volume": 900, "difficulty": [], "screen": "x",
           "size": [1, 2]}
    for text in ("", "{", "[]", json.dumps(bad)):
        with open(path, "w") as f:
            f.write(text)
        s = Settings(path)
        assert (s.volume, s.difficulty, s.screen, s.size) == (
            50, "normal", "window", None), text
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
    options.navigate(0, 2)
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
    game = Game()
    game.floors = 12
    _enter(game)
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
    H = get_game_resolution()[1]
    for start in (0.3, 0.75):               # highest and lowest arrival
        game = Game()
        game.floors = 12
        _enter(game)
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


def _entry(score, name="AAA"):
    return {"name": name, "score": score, "building": 1, "floor": 3,
            "difficulty": "normal"}


def test_records():
    from freeclimber.records import Records
    path = _path("r")
    r = Records(path)
    assert not r.qualifies(0) and not r.qualifies(-200) and r.qualifies(50)
    for i in range(10):
        r.add(_entry(100 * (i + 1)))
    assert not r.qualifies(100)             # a tie does not enter
    assert r.add(_entry(550, "ÑU1")) == 5
    assert len(r.entries) == 10 and r.entries[-1]["score"] == 200
    assert Records(path).entries == r.entries
    assert r.add(_entry(550, "NEW")) == 6   # below the older one
    with open(path, "w") as f:
        json.dump([_entry(10), {"name": "X"}, 3, _entry(20)], f)
    assert [e["score"] for e in Records(path).entries] == [20, 10]
    print("  [OK] Records table")


def _finish_game(demo, score):
    """Play a game to its end and return the scene that comes next."""
    from freeclimber.engine import director
    from freeclimber.game import Game
    from freeclimber.menu import Menu
    menu = Menu()
    game = Game(previous_scene=menu)
    game.demo_mode = demo
    _enter(game)
    for _ in range(10):
        game.state_loading_realtick()
    game.timer.cancel()
    game.secs = []
    game.player.score = score
    game.player.lifes = 0
    game.end_game()
    game.demo_mode = False                  # as when a key is pressed
    game.exit_game()
    scene, director._next_scene = director._next_scene, None
    return scene, menu


def test_record_flow():
    import pygame
    from types import SimpleNamespace
    from freeclimber.engine import director
    from freeclimber.records import EnterInitials, RecordsScreen, records
    scene, menu = _finish_game(demo=True, score=900)
    assert scene is menu
    scene, menu = _finish_game(demo=False, score=0)
    assert scene is menu
    scene, menu = _finish_game(demo=False, score=900)
    assert isinstance(scene, EnterInitials)
    _enter(scene)

    def key(k, char=""):
        scene.handle_keydown(SimpleNamespace(key=k, unicode=char))
    key(pygame.K_w, "w")
    key(pygame.K_s, "s")
    key(pygame.K_DOWN)
    assert scene._letters == ["W", "S", "B"]
    key(pygame.K_RETURN, "\r")
    key(pygame.K_RETURN, "\r")              # a second press adds nothing
    assert [(e["name"], e["score"]) for e in records.entries] == [("WSB", 900)]
    assert Settings(settings.path).initials == "WSB"
    table = director._next_scene
    director._next_scene = None
    assert isinstance(table, RecordsScreen) and table.highlight == 0
    _enter(table)._back()
    assert director._next_scene is menu
    director._next_scene = None
    print("  [OK] Record flow")


def test_chained_buildings():
    from types import SimpleNamespace
    import pygame
    from freeclimber.engine import director
    from freeclimber.game import Game
    from freeclimber.menu import Menu
    from freeclimber.records import EnterInitials

    def load(game):
        _enter(game)
        game.handle_keydown(esc)            # ignored while loading
        assert director._next_scene is None
        for _ in range(10):
            game.state_loading_realtick()
        game.timer.cancel()
        game.secs = []
        return game

    def run(secs):
        for _ in range(int(secs * 60)):
            director.reactor.tick(1 / 60)
        scene, director._next_scene = director._next_scene, None
        return scene
    esc = SimpleNamespace(key=pygame.K_ESCAPE, unicode="")
    enter = SimpleNamespace(key=pygame.K_RETURN, unicode="")
    menu = Menu()
    game = load(Game(previous_scene=menu))
    assert game.floors == 15
    game.exit_game()                        # abandoned in the first one
    assert run(0) is menu
    difficulty = game.escenario.dif

    player = game.player
    player.score, player.lifes, player.level = 700, 1, 15
    color = player.color_player
    game.end_game()
    assert game.won and player.score == 1700
    second = run(14)                        # goes on by itself
    assert isinstance(second, Game) and second.building == 2
    load(second)
    player = second.player
    assert (player.score, player.lifes, player.color_player) == (
        1700, 1, color)
    assert second.floors == len(second.escenario.escenario) == 20
    assert second.escenario.dif > difficulty
    assert second.daylight.progress == 0
    player.level = 20
    second.end_game()
    second.handle_keydown(enter)
    second.handle_keydown(enter)
    third = run(1)
    assert third.building == 3
    load(third)
    third.exit_game()                       # abandoned later: it counts
    scene = run(0)
    assert isinstance(scene, EnterInitials)
    assert scene.entry["score"] == 1700 + 2000
    assert (scene.entry["building"], scene.entry["floor"]) == (
        3, 14 + 19 + third.minimap.highest - 1)

    third.player.level, third.player.lifes = third.floors, 0
    third.end_game()                        # no lives left on the roof
    assert not third.won
    director.reactor.clear()
    assert Game(building=99).floors == Game.MAX_FLOORS
    print("  [OK] Chained buildings")


if __name__ == "__main__":
    print("Game tests:")
    test_roundtrip()
    test_bad_files()
    test_palette()
    test_options_screen()
    test_game_day()
    test_victory()
    test_records()
    test_record_flow()
    test_chained_buildings()
    print("\nAll tests passed!")
