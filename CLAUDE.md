# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Freeclimber is a 2D climbing game originally written in Python 2 + pygext (2008, Junta de Andalucia), now ported to Python 3.9+ and pygame-ce with a custom engine. GPLv3. Documentation, UI text, debug messages and many identifiers are in Spanish (`escenario`, `subir`, `bajar`, `manos`...).

## Commands

```bash
pip install -e .                 # install (a .venv/ is expected at the repo root)
python -m freeclimber            # run (or the `freeclimber` entry point)
python -m freeclimber --debug    # run with debug() traces, including swallowed exceptions

# Engine tests (plain scripts, no pytest; they force SDL dummy drivers)
python -m freeclimber.tests.test_engine

# Single test
python -c "import freeclimber.tests.test_engine as t; t.test_collision()"

# Settings, menus, records, day cycle, minimap and victory (uses a temporary settings file)
python -m freeclimber.tests.test_settings

# Ignore a saved fullscreen mode
python -m freeclimber --window
```

New tests must also be added to the `__main__` block of their file, or they won't run. No linter is configured.

In game, F1 toggles the collision circle overlay.

The version is duplicated in `pyproject.toml` and `config.py` (`VERSION`); bump both.

## Architecture

```
Intro -> Menu <-> Options
         Menu <-> RecordsScreen
         Menu <-> Game (high score -> EnterInitials -> RecordsScreen)
         Game -> Game (roof reached: next building)
         Menu -> quit
```

After 40 s idle, `Menu` launches `Game` with `demo_mode = True` (AI in `Climber.auto_move`) and returns after 180 s.

### Settings and resolution

`config.py` holds the shared `settings` object (volume, difficulty, screen mode, size, initials), loaded from the per-user `settings.json` (`$XDG_CONFIG_HOME/freeclimber/`, `%APPDATA%` on Windows) and edited by the `Options` scene. Read values through `settings.x` when needed; never copy them to module or class constants, they change at runtime. Use `play_music()` / `fade_music()` instead of `pygame.mixer.music` directly. `engine/` must not depend on config.

`get_game_resolution()` returns a shared **mutable list**, bound as `SELECTED_RESOLUTION` in each module. `apply_screen_mode()` (`options.py`) mutates it in place at startup and when the screen options change, keeping the same window and renderer. Never copy or rebind it, and don't derive module/class-level constants from it; compute sizes in `enter()` / `init()`.

Only 4:3 and 16:9 are supported, although code and `data/images/stages/*/` still contain remnants of other ratios.

### Engine (`freeclimber/engine/`)

Reimplements the subset of the pygext API the game uses, on top of `pygame._sdl2` (Window/Renderer/Texture). Leftovers such as `shape._listid` / `shape.compile()` are compatibility no-ops.

- **Loop** (`director.py`): the `director` singleton draws and ticks actions every frame (uncapped, delta-based). At the fixed rate (`FPS`) it runs collisions, then events, then `realtick()`. `director.set_scene()` is deferred to the end of the frame.
- **Scenes** (`scene.py`) wire things by method name: `handle_<event>` for input, `collision_<group1>_<group2>` for collision callbacks (group1 can't contain `_`), and `state_<name>_realtick` / `state_<name>_tick`, which *replace* `realtick` / `tick` while `set_state(name)` is active. `init()` runs on construction; `enter()` runs on every activation, after layers and collisions are reset.
- **Layers** draw in creation order: `new_layer` (unordered), `new_stabile` (insertion order), `new_static` (cached to a texture; contents must not change).
- **Entities** (`node.py`, `entity.py`): subclasses set `image` / `layer` and override `init()`, not `__init__`. `(x, y)` is the hotspot, which defaults to the sprite **center**. `place()` and `add_collnode()` act on `director.scene` and silently do nothing without an active scene or matching layer, so create entities in `enter()` or later.
- **Actions** (`actions.py`): `entity.do(A + B)` runs in sequence, separate `do()` calls run in parallel. Actions are copied on `do()`, so instances are reusable templates. Only `StopMode` interval actions finish; `RepeatMode` / `PingPongMode` run until aborted, so anything chained after them never starts.

### Game logic

- `Game` (`game.py`) loads incrementally: `state_loading_realtick` performs one step (`self.i`) per realtick so progress can be shown, then clears the state and `realtick()` takes over.
- `Stage` (`building.py`) first builds a grid of numeric tile codes (legend in `Stage.initialize`), then replaces each code with a `Meta*` object. Each `Meta*` is an invisible `Escalable` cell that owns its visible sprites in `self.entities` (`window`, `glass`, `room`, `item`) and decides `isescalable()`.
- The grid is stored top to bottom, while `Climber.level` counts from the ground: the player's cell is `escenario.escenario[-player.level][player.window]`.
- There is no camera: scrolling (`Game.subir` / `Game.bajar`) moves the stage, player, clouds and city together with parallel `MoveDelta` actions.
- **Running actions are game state.** `Climber.ismoving()` is true while any `MoveDelta` or `Delay` is active (input is rejected), and `Climber.invencible()` is true during any `Blink` or `AlphaFade`. Adding a purely cosmetic action of these types to the player changes gameplay.
- Climbing alternates hands through `last_movement` (`up1*` -> `up2*` -> `up3*`); `manos` is the number of hands holding on, and a hit with only one hand, or while moving, makes the player fall.
- Climber animations are discovered by filename glob (`data/images/climber/<sex>/*_<movement>_*.png`), so sprite names matter.

- `Daylight` (`daylight.py`) turns the highest floor reached into the time of day: it crossfades `tile.jpg` / `tile_sunset.jpg` / `tile_night.jpg`, tints the scenery layers by setting `entity.color`, and tells each `MetaWindow` when its light goes on (`light_hour`). The climber and items stay untinted on purpose. City lights live in their own `city_lights` layer and must scroll together with `city`.
- `records.py` holds the top ten (`records.json`, next to the settings) and its two screens. `Game.exit_game()` decides whether a game counts.
- A run chains buildings: each one is a new `Game` scene with `building + 1` and `carry` (score, lifes, floors climbed). `Game` computes the height, `Stage` the facade paint and its own `dif` (use `self.dif` there, not `settings.dif`). Only running out of lives, or leaving, ends a run.
- `MiniMap` (`minimap.py`) is drawn from the actual `Stage` grid.

### Legacy code

`menu_old.py` is the original Python 2/pygext menu. It is unused and cannot be imported; `menu.py` replaces it.

### Stage art

`data/images/stages/default/` (all of it except `dummy.png`, `lshort.png` and `rshort.png`) and the UI art (`menu/freeclimber.png`, `menu/main-bg.jpg`, `menu/shadow.png`, and in `common/`: `super`, `spark`, `status`, `winner`, `gameover`, `0`-`3`; in `climber/`: `mini_b_*`, `mini_shadow` and only the outer ring of `female/miniclimber*.png`) are generated by `python3 tools/generate_stage_art.py [outdir]` (needs pycairo, numpy and Pillow, not required by the game). Edit the script, not the PNGs. Style reference is the hand-painted climber: thin dark outline, flat two-tone shading, light from the upper right.

Keep canvas sizes: several entities compute their scale from the class-level `image` before swapping `shape` in `init()`. In the 256x224 building cell the climber's hands grab at y=138 (sill) and y=26 (lintel, mid-step), and `glass.png` slides 112 px, so its artwork must stay within y 26..137 or it shows in the window above.

On-screen text uses `UI_FONT` and the `UI_*` colors from `config.py`, passed to `GLFont(spec, color, outline)`. `winner.png` must stay white: the game tints it with the player's color.
