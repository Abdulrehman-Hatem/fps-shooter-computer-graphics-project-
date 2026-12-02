# 6Shooter

6Shooter is a fast-paced, low-poly first-person shooter built in Python with
GLFW and raw OpenGL 3.3. The game combines momentum-based movement, a
six-chamber hitscan revolver, three articulated enemy types, and Blockbench
authored levels. Its current focus is one playable level; the next content
pass is aimed at making that level more memorable and replacing the generated
placeholder audio.

## Run and test

Use Python 3.10 or newer. From the repository root, install the pinned
dependencies and start the game:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Run the unit and regression suite with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

The project requires a graphics driver with an OpenGL 3.3 core context. Audio
playback uses miniaudio; if no supported output device is available, the game
can continue without audio.

## Game and controls

The current playable map is **Level 1**. Find the exit to complete the level;
fighting every enemy is optional. The selector discovers `level*.bbmodel` files
that contain both a spawn point and a level exit, so work-in-progress maps stay
on disk without appearing in the menu. Level 1 has 47 enemies (29 melee,
8 ranged, and 10 exploders) and five Blockbench-placed 3D light props. A late
arena boundary was tightened, and every gameplay marker and the exit remains
reachable.

| Action | Control |
| --- | --- |
| Move | `W` / `A` / `S` / `D` |
| Aim | Mouse |
| Fire | Left mouse button |
| Jump | `Space` |
| Dash | Left `Shift` |
| Slide | Left `Ctrl` |
| Pause / release mouse | `Esc` |
| Navigate menus | `W` / `S` or arrow keys |
| Select / go back | `Enter` / `Esc` |
| Restart after death or completion | `T` |
| Return to the main menu after death or completion | `M` |
| Continue to the next available level | `N` |

Movement preserves momentum and includes buffered jumps, coyote time,
rechargeable dashes, and sliding. The base camera lean is disabled; impacts add
a brief shake with a small roll, while vertical head bob is kept subtle.

### Combat

- The revolver holds six shots and fires at most once every 0.25 seconds.
  There is no manual reload.
- Missing or hitting world geometry spends a shot. Hitting a living enemy
  refunds it. A headshot kills any of the three enemy types.
- Melee enemies close in and attack, ranged enemies fire projectiles, and
  exploders detonate in an area and emit a flickering light.
- Enemy body health is 75 for melee, 100 for ranged, and 50 for exploders.
  Body shots deal 25 damage; player health is 100.
- Ammo boxes refill the revolver. Health pickups restore 25 health.

## Making a level in Blockbench

Create level geometry from ordinary cubes, then add marker cubes and rename
them in the Outliner:

| Marker name | Gameplay effect |
| --- | --- |
| `spawnpoint` | Player spawn; required for a production level |
| `melee_enemy` | Spawns a melee enemy |
| `ranged_enemy` | Spawns a ranged enemy |
| `exploder_enemy` | Spawns an exploder |
| `ammo_box` | Adds an ammo refill |
| `health_pickup` | Adds a health pickup |
| `level_exit` | Completes the level when reached |
| `level_prop` | Places a supported 3D environment prop or light |
| `target` | Legacy practice target; normally omit from production maps |

Marker names are case-insensitive; spaces, underscores, and hyphens are
normalized. Markers are hidden and do not collide. Put the marker cube's
bottom-center at the intended floor position. Blockbench coordinates are
Y-up, with one unit per meter. Keep collision geometry axis-aligned; rotated
elements are decorative. A prop marker's bounds center is the model origin,
so position ceiling and wall fixtures according to their model geometry.

Add a `prop` object to a `level_prop` element to place one of the supported
models:

```json
{
  "name": "level_prop",
  "from": [-0.05, 3.95, -0.05],
  "to": [0.05, 4.05, 0.05],
  "prop": {
    "id": "caged_ceiling_pendant",
    "yaw_degrees": 0,
    "scale": 1.0
  }
}
```

Available light models are `caged_ceiling_pendant`,
`industrial_flood_bar`, `wall_torch_sconce`, `sacrificial_floor_brazier`,
and `portable_tripod_worklight`. The first three are non-solid; the brazier
and tripod block movement. Their emissive meshes animate their own flicker,
and nearby props provide point lights after exploder and tracer lights, up to
the shared eight-light limit. The marker itself is hidden and does not collide.

Save/export the project as a `.bbmodel` under `assets/levels`, using a name
such as `level2.bbmodel` for it to appear in the level selector. Gameplay
spawns, enemies, pickups, and the exit should come from markers rather than
hard-coded positions. `level1.bbmodel` is the production map. Files such as
`test.bbmodel` and `original_test_area.json` are fixtures used by tests.

The loader also accepts the existing `6shooter-level-v1` JSON format for
compatibility and tests. Level 1's marker reachability and placement are
covered by `tests/test_level1.py`.

## Visuals and audio assets

World geometry uses a shared material palette with albedo, normal, and
roughness maps. Blockbench face textures and UVs take precedence when
assigned; otherwise, world-aligned UVs are used. Palette entries are defined
in `assets/textures/world/materials.json`. Regenerate the starter texture set
with:

```powershell
.\.venv\Scripts\python.exe tools\generate_world_textures.py
```

The current render uses moody blue fog with restored ambient fill, five local
emissive 3D light props, exploder and tracer lights, enemy ground shadows,
dash/slide speed lines, a vignette, and a damage flash.

Audio is loaded from `assets/audio/<name>.wav`. The current files are
generated placeholders; replace them with authored WAVs while keeping these
names or updating the call sites in `src/game/app.py`:

```text
music.wav       shoot.wav       wall_hit.wav
hit.wav         headshot.wav    empty.wav
explosion.wav   pickup.wav      death.wav
```

Enemy audio hooks are implemented but currently gated by
`ENEMY_AUDIO_ENABLED` in `src/game/app.py` while the sound set is authored.
Expected names are `{melee,ranged,exploder}_{idle,aggro,attack,damaged}.wav`,
plus `ranged_bullet.wav`; `explosion.wav` always plays on detonation.
Source takes live under `assets/audio/enemies/`; `tools/map_enemy_sounds.py`
copies the first variant of each to those names.

The settings menu controls master, music, and sound-effect volume, mouse
sensitivity, field of view, fullscreen, and VSync.

## Project layout

```text
assets/
|-- audio/          WAV music and sound effects
|-- levels/         Level 1 plus test/compatibility maps
|-- shaders/        World, enemy, HUD, shadow, and post-process shaders
`-- textures/       HUD images and world material maps
src/game/
|-- app.py          Window, scenes, input, simulation, and render coordination
|-- player.py       Movement, health, camera state, and weapon ownership
|-- camera.py       First-person view and recoil
|-- collision.py    Player/world collision and ray queries
|-- world.py        Blockbench/JSON loading and marker extraction
|-- world_renderer.py  Textured level geometry and material handling
|-- melee_enemy_model.py  Articulated 3D enemies and shared renderer
|-- enemy.py        Ranged projectiles and legacy enemy implementations
|-- weapon.py / combat.py  Revolver state and hitscan resolution
|-- pickup.py       Marker-driven health and ammo pickups
|-- hud.py / sprite_renderer.py  HUD, menus, text, and sprites
|-- lighting.py     Shared dynamic point-light uniforms
|-- audio.py        WAV playback and mixing
|-- visual_feedback.py  Hit markers, blood decals, and screen shake
|-- settings.py / records.py  Persistent options and best times
tests/              Unit, regression, and level-content checks
tools/              Placeholder-audio and world-texture generators
save/               Ignored local settings and completion records
```

Settings are stored in `save/settings.json`; best completion times are stored
in `save/times.json`. Both files are created as needed and are excluded from
version control.
