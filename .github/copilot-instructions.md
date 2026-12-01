# Copilot instructions

## Run and test

Run commands from the repository root. The project virtual environment is `.venv`.

```powershell
# Start the game
.\.venv\Scripts\python.exe main.py

# Run all tests
.\.venv\Scripts\python.exe -m unittest discover -s tests

# Run one test file, or one test method within that file
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_collision.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_collision.py -k test_floor_is_ground
```

Dependencies are pinned in `requirements.txt`. There is no separate build or lint command configured in the repository.

## Architecture

- `main.py` is a thin entry point for `src.game.app.App`. `App` owns the GLFW/OpenGL lifecycle, scene flow, input callbacks, frame loop, and coordination of gameplay and drawing.
- Gameplay responsibilities are split across `src/game`: `Player` and `Camera` handle movement and view state; `Collision` handles movement resolution and world queries; `Weapon` and `combat` handle firing and shot outcomes; `Enemy` and `Pickup` hold entity behavior; `HUD`, `Audio`, and `World` provide presentation, sound, and level state.
- `World` parses level data and stores geometry, spawn points, targets, pickups, and exits; keep it independent of GLFW and rendering. `App` loads the selected level from `assets/levels`, configured by `src/game/level_config.py`.
- Levels can be Blockbench `.bbmodel` files or `6shooter-level-v1` JSON. Named boxes act as markers (for example `spawn point`, `melee enemy`, `ammo box`, `health pickup`, and `level exit`) rather than geometry; `target` markers remain practice targets. Preserve the supported JSON spawn and legacy target fallbacks when changing level loading.
- `tests/` uses Python's standard `unittest` framework. Tests commonly load assets relative to the test file and use temporary paths for save-data checks.

## Project constraints and conventions

- The project plan prioritizes one polished playable level; Level 2 is a reuse/stretch task. Avoid a full engine rewrite and keep changes within the existing module boundaries.
- Preserve the core movement/combat design in `PLAN.md`: momentum-preserving movement abilities, a fixed six-chamber hitscan revolver, ammo refunds for hits on living enemies, and no manual reload or kill healing.
- Keep `main.py` limited to startup. Put window, input, and rendering coordination in `App`; keep reusable gameplay calculations and level parsing in their existing focused modules.
- Keep level selection in `src/game/level_config.py` (`ACTIVE_LEVEL`). Only the selected level is loaded at startup; level assets belong under `assets/levels`.
- The Blockbench contract in `PLAN.md` is Y-up with one unit per meter; collision geometry is axis-aligned, while rotated meshes are decorative. Marker positions use the marker's bottom-center. Markers must remain reachable from the level spawn; `tests/test_level1.py` checks reachability and placement.
- Marker names are normalized so underscores, hyphens, and repeated whitespace are accepted; `World` converts marker positions to entity feet positions. Preserve these semantics when adding or renaming marker types.
- Persist settings and completion records as JSON under `save/`, using project-root paths. Tests for persistence should use temporary paths rather than changing the user's save files.
