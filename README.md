# 6Shooter

A fast-paced 2.5D first-person shooter built with Python, GLFW, and raw
OpenGL. Level geometry and gameplay placements are loaded from Blockbench
`.bbmodel` files.

## Run and test

From the repository root, use the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Controls

**Menus:** `W`/`S` or arrow keys navigate; `Enter` selects; `Esc` goes back.

**Gameplay:** `W`/`A`/`S`/`D` move, mouse aims, left mouse fires, `Space` jumps,
left `Shift` dashes, left `Ctrl` slides, and `Esc` pauses/releases the mouse.
The revolver has six shots and no manual reload. Hits on living enemies refund
the chamber; misses and world hits consume it. A headshot kills any enemy.
Touch ammo and health pickups to collect them.

After death or level completion, `R` restarts and `M` returns to the main menu.
When another level is available, `N` advances to it. Close the game window to
exit.

## Levels and Blockbench

The main menu discovers `assets/levels/level*.bbmodel` files. `level1.bbmodel`
is the current priority level; save another playable level as, for example,
`assets/levels/level2.bbmodel` for it to appear in the selector. `ACTIVE_LEVEL`
in `src/game/level_config.py` is the fallback/startup level.

In Blockbench, make the level geometry from ordinary cubes, then add marker
cubes and rename each marker in the Outliner to one of these names:

| Marker name | Gameplay effect |
| --- | --- |
| `spawnpoint` | Player spawn; required for a production level |
| `melee_enemy` | Spawns a melee enemy |
| `ranged_enemy` | Spawns a ranged enemy |
| `exploder_enemy` | Spawns an exploder enemy |
| `ammo_box` | Adds a one-time ammo refill |
| `health_pickup` | Adds a one-time health pickup |
| `level_exit` | Completes the level when the player reaches it |
| `target` | Optional legacy practice target |

Names are case-insensitive; spaces, underscores, and hyphens are normalized.
Marker cubes are not rendered or collidable. Place their bottom face at the
intended floor height: the marker's bottom-center becomes the spawn/entity
position. A roughly one-unit cube is convenient for placing markers. Use
Blockbench's Y-up coordinates and keep gameplay collision geometry axis
aligned; rotated cubes are decorative.

Save/export the project as `.bbmodel` under `assets/levels`. Geometry cubes
become world collision boxes; named marker cubes only define gameplay
placements. The loader also accepts the existing `6shooter-level-v1` JSON
format and legacy target/spawn data for test levels.

World material colors use the shared texture library: `0` concrete, `1` metal,
`2` hazard, `3` floor tile, `4` ceiling, `5` rust, `6` bone trim, and `7` ember.
Faces tile automatically in world space unless a Blockbench face has an
assigned texture and UVs, which take precedence. JSON levels use the nearest
palette color. Each material has matching `_albedo.png`, `_normal.png`, and
`_roughness.png` files in `assets/textures/world`; edit `materials.json` to
change its mapping or repeat scale. Regenerate the seamless starter set with:

```powershell
.\.venv\Scripts\python.exe tools\generate_world_textures.py
```

## Project layout

```text
assets/
|-- audio/       WAV music and sound effects
|-- levels/      Blockbench levels and legacy JSON test levels
|-- shaders/     OpenGL vertex and fragment shaders
`-- textures/    HUD/enemy PNGs and `world/` material maps
src/game/
|-- app.py       Window, scenes, input, simulation, and rendering
|-- player.py    Movement, camera state, health, and weapon ownership
|-- world.py     Blockbench/JSON loading and marker extraction
|-- collision.py World collision and movement queries
|-- enemy.py     Enemy behavior and billboards
|-- pickup.py    Marker-driven health and ammo pickups
|-- weapon.py    Revolver state; combat.py resolves hits and refunds
|-- hud.py       Menus, gameplay HUD, tutorial, and results
|-- audio.py     Music and sound playback
`-- records.py   Best-time persistence in `save/times.json`
tests/           Unit and regression tests
```

Runtime records are written to `save/times.json`; the folder is created on
first completion.
