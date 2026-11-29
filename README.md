# 6Shooter FPS Test Area

A small first-person movement playground built with Python, OpenGL, GLFW, and PyGLM.

## Setup

The project virtual environment is in `.venv`.

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

## Controls

- `W`, `A`, `S`, `D`: Move
- Mouse: Look around
- `Space`: Jump
- `Escape`: Release/capture the mouse
- `Q`: Quit
- `R`: Reset player to the selected level's spawn
- `Left Shift` / `Right Shift`: Sprint

Close the window to exit.

## Levels

The selected level is configured in `src/game/level_config.py`:

```python
ACTIVE_LEVEL = "copilot/velocity_run.json"
```

Only that file is loaded at startup. The default **Velocity Run** course is in
`assets/levels/copilot/velocity_run.json`. To switch to the original movement
test area, set `ACTIVE_LEVEL` to `"original_test_area.json"`. Its boxes, ramps,
target, and spawn are stored in `assets/levels/original_test_area.json`.
Velocity Run is arranged around a start gate, a lower slalom and slide gate,
three elevated ramp routes, and a finish platform.

Add Blockbench `.bbmodel` files to `assets/levels` and set `ACTIVE_LEVEL` to the
chosen filename. Add its spawn position to `BLOCKBENCH_SPAWNS` in
`level_config.py`. The custom `6shooter-level-v1` JSON format stores its spawn
in the level file; `original_test_area.json` is an example.

## Project structure

```text
6shooter0.0.1/
|-- main.py                 Application entry point
|-- requirements.txt        Python dependencies for the project
|-- assets/
|   |-- levels/             Blockbench and custom level data
|   |   |-- copilot/        Standalone Velocity Run level
|   |   `-- original_test_area.json
|   `-- shaders/            GLSL vertex and fragment shaders
|-- src/
|   `-- game/
|       |-- app.py          GLFW setup, main loop, window/input callbacks
|       |-- camera.py       View direction and view matrix calculations
|       |-- player.py       Player position, movement, jumping, gravity, mouse look
|       |-- enemy.py        Enemy AABBs, melee behavior, and billboard rendering
|       |-- world.py        Selected-level geometry and target state
|       |-- level_config.py Startup level and Blockbench spawn settings
|       |-- collision.py    Swept collision, collision normals, sliding, ground, and ceilings
|       |-- primitives.py   Reusable OpenGL mesh definitions
|       |-- sprite_renderer.py Screen-space textured quad rendering for HUD elements
|       |-- hud.py          Gun sprites and six-round ammunition display
|       `-- shader.py       Shader loading, compilation, and uniform helpers
|-- tests/
|   |-- test_collision.py  Focused player and world collision checks
|   |-- test_weapons.py    Focused weapon and raycast checks
|   |-- test_enemy.py      Focused enemy behavior and billboard checks
|   |-- test_world.py     Level loading checks
|   `-- test_hud.py        HUD ammo and sprite selection checks
`-- .venv/                  Project-only Python environment
```

### File responsibilities

- `main.py` is intentionally small. It creates and runs the application; startup code does not belong here.
- `app.py` owns the window, OpenGL context, frame loop, resize handling, and drawing coordination. It updates and draws the active level's enemies, applies revolver damage, and removes defeated enemies.
- `camera.py` calculates the first-person view and look direction. It contains no movement or input behavior.
- `player.py` owns player-specific state and behavior: WASD movement, mouse turning, gravity, jumping, collision queries, camera positioning, and future player systems such as health or weapons.
- `enemy.py` defines enemy health and AABB bounds, collision-aware melee movement/attacks, and a textured cylindrical billboard. Melee enemies have 60 health, move at 2.5 units per second, and attack once per second while in range; revolver body shots deal 25 damage and headshots deal 100. Its `draw` method expects a shader with `uModel`, `uView`, `uProjection`, and `uTexture`; set the view and projection matrices before drawing with `assets/shaders/enemy.vert` and `assets/shaders/enemy.frag`.
- `world.py` loads the selected level's geometry and target data. It should remain independent of the window and rendering classes.
- `level_config.py` selects one file from `assets/levels/`, provides spawn positions for Blockbench models, and defines per-level enemy spawn offsets.
- `collision.py` owns player/world overlap tests, swept substep movement,
  X-then-Z wall resolution, step-height rules, crossed-surface landing, ceiling checks, and ground-height queries.
- `primitives.py` creates reusable GPU meshes. More complex models and billboard meshes can be added here or in dedicated renderer files later.
- `sprite_renderer.py` loads PNG textures and draws textured 2D quads in window pixel coordinates with alpha blending.
- `hud.py` positions the revolver at the lower-right and bullet sprites at the top-center, draining rounds from alternating ends and briefly showing the firing frame.
- `shader.py` centralizes shader compilation and uniforms so gameplay code does not handle shader plumbing.
- `assets/shaders/` stores GLSL source files, including the sprite renderer's and enemy billboard's vertex and fragment shaders. `assets/textures/` holds HUD and enemy images; `assets/fonts/` can hold future font assets.

## Future organization

The structure is intentionally extensible. The following modules should be added only when their systems are implemented:

- `entities/enemy_manager.py` for spawning, updating, and removing multiple enemies
- `rendering/billboard.py` for enemy and prop billboard textures
- `rendering/texture.py` for texture loading and GPU resource management
- `weapons/` for shooting, ammunition, weapon state, and weapon effects
- `hud/` for additional HUD layout and state such as health, menus, and other interface elements
- `audio/` for sound effects and music

Keeping platform/window setup in `app.py`, player behavior in `player.py`, level data in `assets/levels/`, and rendering resources in dedicated modules will prevent the main loop from becoming a large mixed-responsibility file.
