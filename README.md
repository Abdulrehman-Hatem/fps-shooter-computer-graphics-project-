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
- `R`: Reset player to the test area spawn
- `Left Shift` / `Right Shift`: Sprint

Close the window to exit.

## Movement test courses

- **Parkour steps:** Three ascending platforms on the left test step height and
  short ledge traversal.
- **Sloped ramps:** Three surfaces on the negative-Z side test 12, 20, and 28
  degree climbs.
- **Increasing-gap course:** Platforms to the right have gaps of 0.75, 1.25,
  1.75, 2.25, and 2.75 meters. Reset with `R` after a missed jump.
- **Turning and strafing obstacles:** The central block cluster provides
  collision checks without blocking the open part of the arena.
- **Sprint mode:** Hold either Shift key to compare normal and fast movement
  before finalizing jump distance and player speed.

## Project structure

```text
6shooter0.0.1/
|-- main.py                 Application entry point
|-- requirements.txt        Python dependencies for the project
|-- assets/
|   `-- shaders/            GLSL vertex and fragment shaders
|-- src/
|   `-- game/
|       |-- app.py          GLFW setup, main loop, window/input callbacks
|       |-- camera.py       View direction and view matrix calculations
|       |-- player.py       Player position, movement, jumping, gravity, mouse look
|       |-- world.py        Test-area geometry and world collision data
|       |-- collision.py    Swept collision, collision normals, sliding, ground, and ceilings
|       |-- primitives.py   Reusable OpenGL mesh definitions
|       |-- sprite_renderer.py Screen-space textured quad rendering for HUD elements
|       |-- hud.py          Gun sprites and six-round ammunition display
|       `-- shader.py       Shader loading, compilation, and uniform helpers
|-- tests/
|   |-- test_collision.py  Focused player and world collision checks
|   |-- test_weapons.py    Focused weapon and raycast checks
|   `-- test_hud.py        HUD ammo and sprite selection checks
`-- .venv/                  Project-only Python environment
```

### File responsibilities

- `main.py` is intentionally small. It creates and runs the application; startup code does not belong here.
- `app.py` owns the window, OpenGL context, frame loop, resize handling, and drawing coordination. It translates GLFW input into calls on game objects.
- `camera.py` calculates the first-person view and look direction. It contains no movement or input behavior.
- `player.py` owns player-specific state and behavior: WASD movement, mouse turning, gravity, jumping, collision queries, camera positioning, and future player systems such as health or weapons.
- `world.py` owns environment geometry and collision queries. It should remain independent of the window and rendering classes.
- `collision.py` owns player/world overlap tests, swept substep movement,
  X-then-Z wall resolution, step-height rules, crossed-surface landing, ceiling checks, and ground-height queries.
- `primitives.py` creates reusable GPU meshes. More complex models and billboard meshes can be added here or in dedicated renderer files later.
- `sprite_renderer.py` loads PNG textures and draws textured 2D quads in window pixel coordinates with alpha blending.
- `hud.py` positions the revolver at the lower-right and bullet sprites at the top-center, draining rounds from alternating ends and briefly showing the firing frame.
- `shader.py` centralizes shader compilation and uniforms so gameplay code does not handle shader plumbing.
- `assets/shaders/` stores GLSL source files, including the sprite renderer's vertex and fragment shaders. `assets/textures/` holds HUD images; `assets/fonts/` can hold future font assets.

## Future organization

The structure is intentionally extensible. The following modules should be added only when their systems are implemented:

- `entities/enemy.py` for enemy state and behavior
- `entities/enemy_manager.py` for spawning, updating, and removing multiple enemies
- `rendering/billboard.py` for enemy and prop billboard textures
- `rendering/texture.py` for texture loading and GPU resource management
- `weapons/` for shooting, ammunition, weapon state, and weapon effects
- `hud/` for additional HUD layout and state such as health, menus, and other interface elements
- `audio/` for sound effects and music
- `levels/` for level and environment data separate from render code

Keeping platform/window setup in `app.py`, player behavior in `player.py`, environment data in `world.py`, and rendering resources in dedicated modules will prevent the main loop from becoming a large mixed-responsibility file.
