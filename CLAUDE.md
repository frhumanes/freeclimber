# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Freeclimber is a 2D climbing game originally written in Python 2 + pygext (2008, Junta de Andalucia), now ported to Python 3.9+ and pygame-ce with a custom engine. GPLv3. Documentation, UI text, debug messages and many identifiers are in Spanish (`escenario`, `subir`, `bajar`, `manos`...).

## Commands

```bash
pip install -e .                 # install (a .venv/ is expected at the repo root)
python -m freeclimber            # run (or the `freeclimber` entry point)
python -m freeclimber --debug    # run with debug() traces, including swallowed exceptions

# All tests (plain script, no pytest; forces SDL dummy drivers itself)
python -m freeclimber.tests.test_engine

# Single test
python -c "import freeclimber.tests.test_engine as t; t.test_collision()"

# Headless import of game modules (stdin at EOF accepts every config default)
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -c "import freeclimber.game" </dev/null
```

New tests must also be added to the `__main__` block of `test_engine.py`, or they won't run. Tests only cover `engine/`, not game logic. No linter is configured.

In game, F1 toggles the collision circle overlay.

The version is duplicated in `pyproject.toml` and `config.py` (`VERSION`); bump both.

## Architecture

```
config (console prompts, on import) -> Intro -> Menu <-> Game
                                                Menu -> quit
```

After 40 s idle, `Menu` launches `Game` with `demo_mode = True` (AI in `Climber.auto_move`) and returns after 180 s.

### Configuration happens at import time

Importing `config.py` runs `_configure()`, which prompts on stdin. Every game module does `from .config import *`, so importing any of them triggers the prompts; `engine/` does not depend on config and must stay that way.

`get_game_resolution()` returns a shared **mutable list**, bound as `SELECTED_RESOLUTION` in each module. Fullscreen "fill" mode changes the width after window creation by mutating it in place (`set_game_resolution`). Never copy or rebind it, and don't derive module/class-level constants from it in modules imported before `screen.init()`. `menu.py` imports `game.py` lazily, so `game`, `building`, `actors` and `weather` load after the final resolution is known.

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

### Legacy code

`menu_old.py` is the original Python 2/pygext menu. It is unused and cannot be imported; `menu.py` replaces it.

### Stage art

`data/images/stages/default/` (all of it except `dummy.png`, `lshort.png` and `rshort.png`) and the UI art (`menu/freeclimber.png`, `menu/main-bg.jpg`, `menu/shadow.png`, and in `common/`: `super`, `status`, `winner`, `gameover`, `0`-`3`; in `climber/`: `mini_b_*`, `mini_shadow` and only the outer ring of `female/miniclimber*.png`) are generated by `python3 tools/generate_stage_art.py [outdir]` (needs pycairo, numpy and Pillow, not required by the game). Edit the script, not the PNGs. Style reference is the hand-painted climber: thin dark outline, flat two-tone shading, light from the upper right.

Keep canvas sizes: several entities compute their scale from the class-level `image` before swapping `shape` in `init()`. In the 256x224 building cell the climber's hands grab at y=138 (sill) and y=26 (lintel, mid-step), and `glass.png` slides 112 px, so its artwork must stay within y 26..137 or it shows in the window above.

On-screen text uses `UI_FONT` and the `UI_*` colors from `config.py`, passed to `GLFont(spec, color, outline)`. `winner.png` must stay white: the game tints it with the player's color.
