# AGENTS.md — 6Shooter handoff and operating instructions

Read this file before editing. `PLAN.md` is the product plan; this file is the
operational handoff so any agent (or human) can continue without the original
chat context.

## 1. Status snapshot

- Branch: `opencode`. Never commit to or modify `main`.
- Baseline: commit `0762978`, 290 tests passing (PSX asset integration).
- Current status: **Phases 1–3.5 are implemented, plus the first playtest fix
  pass and the PSX asset integration.** `RUN` is the primary menu entry and
  plays a 5-floor generated chain with themes, carried health/ammo, 3 attempts,
  same-floor retry snapshots, a run HUD, run results, and `save/runs.json`.
  Campaign Level 1 remains selectable and unchanged.
- **Completed: PSX asset integration (2026-12-07).** The 30 per-floor world
  textures live in `assets/textures/world/psx/`; the three enemy meshes and two
  pickup meshes live in `assets/models/psx/` (`.obj` + `.bbmodel` + texture
  only). Generated floors now use a per-theme `VisualStyle.texture_set`
  (`floor1`…`floor5`), and every generated box carries a `texture_slot`
  (`wall`/`floor`/`ceiling`/`trim`/`pillar`/`door`). `WorldRenderer` registers
  30 synthetic material IDs (base 100) with nearest-filtered albedo and reuses
  the flat normal/roughness maps, leaving legacy material IDs 0–7 untouched.
  The enemy renderer loads the OBJ groups through the existing 8-node rig,
  samples the baked Blockbench clips, applies a `π` yaw offset for the +Z
  models, disables the procedural UV-emissive heuristic for imported textures,
  and falls back to the procedural bodies if an asset is missing. Pickups draw
  through the new `PsxModelRenderer` and fall back to the cube assemblies.
  A headless GL smoke test loaded a generated floor, all three enemies, and
  both pickups successfully.
- **Completed: corridor-first linear generation with seed variety
  (Phase 3.5 + playtest fixes).** Five axis-aligned spine templates each start
  at `(0, 0)`, have five corridor segments and six rooms, never branch, and
  never revisit a node. Room sizes/shapes, corridor widths (7.0–8.8 m),
  heights, encounter types, props, materials, and enemy mix vary per seed. The
  first three encounter rooms keep flanking barrier pairs around a 1.6 m
  walkable mouth gap. Verified over 210 seeds: zero validation errors,
  13–20 enemies per floor, 163–199 boxes, 25–37 props, every corridor
  populated, and route length strictly ramps F1→F5 (≈72.5–85.8 m →
  ≈272.9–286.1 m). Target remains 2 min floor 1 → 6-7 min floor 5; this still
  needs the interactive playtest.
- Generated runs are deterministic from `(run_seed, floor_index)`. The
  generator produces the corridor spine + 6 rooms, 150–400 AABB boxes, 3–6
  light props, 5–8 room clutter props plus 1–2 landmarks, guaranteed
  health/ammo, and validates linear reachability, corridor sealing, and prop
  footprints.
- A real music track replaced the placeholder `assets/audio/music.wav`; keep
  it. All other audio work remains gated as described below.
- Phase 4 (set-piece polish, per-theme post-FX/intro polish, seed sharing,
  best-run display) and the interactive Phase 2 playtest/go-no-go remain.
- Campaign: `assets/levels/level1.bbmodel` is the handcrafted tutorial level and
  must keep working. It has 47 enemies (29 melee, 8 ranged, 10 exploders), 11
  pickups, five light props, and an exit.
- 3D enemies, world textures/lighting, 3D revolver, visual feedback, audio
  hooks, and best-time records are implemented. Enemy voice audio is gated by
  `ENEMY_AUDIO_ENABLED = False` while the user authors sounds; detonations
  always play `explosion`.
- Audio is intentionally out of scope until the user says otherwise.

## 2. Commands

Run from the repository root. Use the project virtual environment when it
exists.

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_generation.py
.\.venv\Scripts\python.exe -m unittest tests.test_level1 -v
```

`python -m unittest` can make PowerShell report exit code 1 even when the suite
prints `OK`; trust the final `OK`/`FAILED` line. There is no build or lint step.

## 3. Hard rules

1. Work only on `opencode`.
2. Keep `main.py` a thin entry point; keep `World` independent of GLFW/OpenGL.
3. Do not hard-code campaign markers. Campaign spawns, enemies, pickups, exits,
   and props come from Blockbench markers.
4. Generated floors must never be written into `assets/levels` and must never
   appear in `_available_levels()`. They are generated and loaded in memory.
5. Do not rewrite `Player`, `Collision`, `Weapon`, `combat`, or enemy AI unless
   the task explicitly says so. The procedural work is additive.
6. Blockbench contract: Y-up, 1 unit = 1 metre, axis-aligned collision, marker
   bottom-centre is the entity position. Generated geometry is AABB-only; no
   rotated collision or slopes.
7. Keep the test suite green. Add tests for new pure logic. Do not delete or
   weaken existing tests to make a change pass.
8. After a task, update the status/progress sections here and in `PLAN.md`.
9. Commit small, descriptive changes. Never commit `.venv/`, `save/`,
   `__pycache__/`, or `assets/audio/enemies/` (local voice takes).
10. If a task is too large for one pass, land a working slice and write the
    next exact step in this file and in `PLAN.md`'s progress log.

## 4. Architecture map

| Path | Responsibility |
| --- | --- |
| `main.py` | Starts `src.game.app.App`; nothing else. |
| `src/game/app.py` | GLFW window, scene flow, input, fixed-step simulation, render coordination, level loading, run flow (to add). |
| `src/game/world.py` | Level data contract and Blockbench/JSON parsing. No GL. |
| `src/game/level_layout.py` | Frozen shared dataclasses for generated levels: `VisualStyle`, `Theme`, `RoomSpec`, `BoxSpec`, `PropSpec`, `LevelLayout`. |
| `src/game/world_renderer.py` | Batched textured world geometry. `load_level()` handles `.bbmodel`/JSON; add `load_generated()`. |
| `src/game/collision.py` | Capsule-vs-AABB movement, step-up, slopes, ground/ceiling queries. |
| `src/game/player.py` | Movement, dash/slide/jump, health, camera ownership. |
| `src/game/weapon.py`, `combat.py`, `raycast.py` | Six-chamber revolver and hitscan resolution. |
| `src/game/melee_enemy_model.py` | Active 3D enemy classes and enemy renderer. |
| `src/game/enemy.py` | Legacy billboard enemies plus the live `RangedProjectile`. |
| `src/game/pickup.py` | Marker-driven ammo and health pickups. |
| `src/game/hud.py`, `sprite_renderer.py` | HUD, menus, results, text, sprites, 3D viewmodel integration. |
| `src/game/level_props_3d.py` | 15 prop specs, light data, collision AABBs. |
| `src/game/lighting.py` | Shared point-light uniforms; scene cap is 8 lights. |
| `src/game/visual_feedback.py` | Hit markers, blood decals, trauma shake. |
| `src/game/audio.py` | miniaudio WAV playback with silent fallback. |
| `src/game/records.py`, `settings.py` | `save/times.json` and `save/settings.json`. |
| `src/game/generation/` | Procedural floor generator, prop catalog, themes, validator. |
| `tests/` | `unittest` suite; no GL context for most tests. |
| `tools/` | Development generators/one-off scripts; never run automatically. |

## 5. Locked procedural-run design

- A run is **5 generated floors** (configurable 4–6), each 60–120 seconds.
- Each floor has a distinct **theme** (palette, fog, ambient/light colour, room
  archetypes, enemy mix, optional modifier) and a floor title card.
- Touching the exit loads the next generated floor immediately; no results
  screen between floors.
- **3 attempts per run** (initial + 2 retries). Death or a manual `T` restart
  consumes one attempt.
- A retry regenerates the **same seed and floor** and restores the health/ammo
  snapshot taken when the floor was entered.
- Health and ammo carry between successful floors. Each floor guarantees at
  least one health pickup and one or two ammo boxes.
- No draining time meter in the first version. Track floor time and total run
  time; do not kill the player for time.
- Once attempts reach zero, show run results (floors cleared, total time,
  kills, accuracy, seed) and write run records separately from campaign times.
- `RUN` is the primary menu entry; `CAMPAIGN` keeps Level 1 selectable.
- Generated floors are deterministic from `(run_seed, floor_index)`, so a seed
  can be reproduced and shared.
- Themes and room archetypes are code data, not Blockbench work.

## 6. Frozen interfaces

### 6.1 Layout contract

`src/game/level_layout.py` defines the contract. Do not change field meanings
without updating `World`, the renderer, the generator, and tests together.

```python
from src.game.level_layout import (
    DEFAULT_VISUAL_STYLE,
    BoxSpec,
    LevelLayout,
    PropSpec,
    RoomSpec,
    Theme,
    VisualStyle,
)

layout = generate_floor(seed=1234, floor_index=1, floor_count=5)
world = World()
world.from_layout(layout)
renderer.load_generated(world)
```

`LevelLayout` fields:

- `seed`, `floor_index` (1-based), `floor_count`, `theme`
- `boxes: list[BoxSpec]` — solid render/collision AABBs with palette material
  0–7
- `spawn_position`, `exit_position`
- `melee_spawns`, `ranged_spawns`, `exploder_spawns`
- `ammo_spawns`, `health_spawns`
- `props: list[PropSpec]`
- `rooms: list[RoomSpec]` for debugging/tests
- `floor_y`, `kill_y`, `route_length`, `generation_attempt`

### 6.2 World additions

Add these to `World` without breaking existing loaders:

- `self.box_materials: list[int] = []` — optional parallel material IDs for
  `boxes`. Empty means "derive from box colour" (existing behaviour).
- `self.visual_style: VisualStyle = DEFAULT_VISUAL_STYLE`
- `self.theme_name: str | None = None`
- `self.generation_attempt: int = 0`
- `from_layout(layout: LevelLayout) -> None` — fill the existing spawn lists,
  `level_exit_position`, `level_prop_spawns`, `floor_y`, `kill_y`, `boxes`,
  `box_materials`, and `visual_style`. Derive each box colour from
  `MATERIAL_PALETTE` for legacy consumers.

### 6.3 Renderer additions

- `WorldRenderer.load_generated(world: World) -> None` — reuse `_append_box`
  and the existing batch/upload path. Prefer `world.box_materials[i]` when it
  exists and is valid; otherwise use `_nearest_material_id(box[2])`.
- `WorldRenderer.draw(..., style: VisualStyle | None = None)` — use the passed
  style (or `DEFAULT_VISUAL_STYLE`) for fog colour/density, light direction,
  light colour, and ambient colour. Defaults must match current values.
- `App._draw()` must read `self.world.visual_style` for its world shader, enemy
  shader, and clear colour. Preserve the exact current defaults for Level 1.

### 6.4 Generator interface

Create `src/game/generation/` with:

```python
# src/game/generation/__init__.py
from .generator import generate_floor, theme_for_floor
from .validator import validate_layout

# src/game/generation/themes.py
THEMES: tuple[Theme, ...]
def theme_for_floor(run_seed: int, floor_index: int, floor_count: int) -> Theme: ...

# src/game/generation/generator.py
def generate_floor(
    seed: int,
    floor_index: int,
    floor_count: int = 5,
    theme: Theme | None = None,
    *,
    max_attempts: int = 12,
) -> LevelLayout: ...

# src/game/generation/validator.py
def validate_layout(layout: LevelLayout) -> list[str]: ...
```

`generate_floor` must be deterministic for the same arguments. On validation
failure it rerolls deterministically and records `generation_attempt`; it must
never return a layout with validation errors.

### 6.5 App run API (Phase 3)

Keep the implementation contained in `App` and HUD. Suggested surface:

- `_start_run(seed: int | None = None)`
- `_load_generated_floor(floor_index: int)`
- `_retry_floor()`
- `_complete_run(completed: bool)`
- `run_state` dataclass/dict with `seed`, `floor_index`, `floor_count`,
  `attempts_left`, `elapsed`, `kills`, `shots_fired`, `shots_hit`,
  `floor_entry_health`, `floor_entry_ammo`.

## 7. Phase roadmap

### Phase 1 — Contracts, generator, renderer (parallelisable)

- [x] Add `src/game/level_layout.py` contracts.
- [x] **1A Generator** (`src/game/generation/**`, `tests/test_generation.py`):
  - 6 themes with distinct palette/fog/light/props/enemy weights.
  - Room-graph layout with guaranteed spawn→exit route, loops, and 10–14 rooms.
  - Code-authored room archetypes: pillar hall, cross arena, catwalk ring,
    pit-and-bridge, split level, crate yard.
  - Corridors 3–5 m wide; walls/floors merged into 150–450 boxes.
  - Guaranteed pickups, exit beacon, 3–6 light props, enemy clearance.
  - Validator: reachability with player radius 0.35 and step 0.5, no buried
    markers, no enemy within 8 m of spawn, budgets, route length.
  - Deterministic reroll; no GL imports.
  - Tests: 200+ seeds produce zero validation errors; determinism; theme
    variety; budget and marker checks.
- [x] **1B Runtime** (`World`, `WorldRenderer`, style plumbing, tests):
  - `World.from_layout` and the new `World` fields.
  - `WorldRenderer.load_generated`.
  - `VisualStyle` defaults and app/renderer style plumbing.
  - Tests: layout mapping, material selection, default-style values.

### Phase 2 — One playable generated floor

- [x] Add `RUN` to the main menu (can temporarily start one floor).
- [x] `App._load_generated_floor()` builds `World`, collision, renderer, player,
  enemies, pickups, props.
- [x] Show floor name/number and seed; keep campaign selectable.
- [ ] Playtest: navigation, combat readability, enemy navigation, FPS.
- [ ] **Go/no-go:** if one generated floor is not fun, fix generation before
  tuning the run layer further.

### Phase 3 — Run loop

- [x] 5-floor chain with carry-over health/ammo and immediate transitions.
- [x] 3 attempts, retry-same-floor snapshot restore, death/retry overlay.
- [x] Run HUD: floor counter, run timer, attempts.
- [x] Run results and `save/runs.json` records.
- [x] Tests for start/exit/death/retry/run-end flows using mocks.

### Phase 3.5 — Corridor-first linear generation rewrite (COMPLETED)

- [x] **3.5A Layout contracts** (`level_layout.py`): Add `CorridorSpec`, update `RoomSpec` with `encounter_type`, `entry_corridor_id`, `exit_corridor_id`, `one_way_entry`. Add `corridors` list to `LevelLayout`.
- [x] **3.5B Themes** (`themes.py`): Fixed 5-floor theme sequence (`FLOOR_THEMES`). Encounter weights per floor (`ENCOUNTER_WEIGHTS_BY_FLOOR`). Corridor length ranges per floor (`CORRIDOR_LENGTH_BY_FLOOR`). Spawn/exit room encounter types (`spawn_airlock`, `exit_airlock`).
- [x] **3.5C Generator** (`generator.py`): Complete rewrite. Build main spine (5 corridor segments). Attach rooms as encounter pockets at intervals. First room = spawn_airlock (no enemies). Last room = exit_airlock (no enemies). Rooms 1-3: one_way_entry = True (visual barriers). Side branches disabled to keep room count at 6. Populate corridors with cover, lights, patrol spawns. Populate rooms per encounter_type + theme weights. Merge collinear corridor geometry into long AABBs (target 150-400 boxes).
- [x] **3.5D Validator** (`validator.py`): Spine continuity. First 3 rooms have one_way_entry. No side branches. Corridor width >= 7m (combat-ready). Linear reachability (spawn → room1 → room2 → ... → exit). Box count 150-400.
- [x] **3.5E Runtime updates** (`world.py`, `world_renderer.py`): Minor updates for new fields. `CorridorSpec` props → `LevelPropSpawn` conversion.
- [x] **3.5F Tests** (`test_generation.py`): Fixed theme sequence. Main spine exists (5 segments). First 3 rooms one_way. Corridor width combat-ready. Linear reachability. 210 seeds = 0 validation errors.

### Phase 4 — Identity and polish

- [ ] Set-piece rooms and themed modifiers.
- [ ] Per-theme post-FX tint and floor intro card.
- [ ] Difficulty ramp and pickup economy tuning.
- [ ] Seed sharing/daily seed, best-run display.
- [ ] Final interactive playtest and performance pass.

## 8. Validation checklist for every change

1. `python -m unittest discover -s tests` ends with `OK`.
2. New pure logic has tests; generator tests must not need a GL context.
3. Generator output over at least 200 seeds has zero validator errors.
4. No new hard-coded campaign markers or generated files in `assets/levels`.
5. Level 1 still loads and the campaign menu still works.
6. `PLAN.md` progress log and the status block at the top of this file are
   updated with the commit hash, test count, and next action.
7. Commit only the intended files.

## 9. Handoff protocol

When finishing a work session:

1. Run the full suite.
2. Update section 1 of this file (what is done, what is next, blockers).
3. Add a row to `PLAN.md`'s progress log.
4. Commit with a focused message.
5. If work is incomplete, leave the tree clean and describe the exact next
   command/file in this file. Do not leave half-edited files uncommitted.

When starting a session:

1. Read `AGENTS.md` and the current `PLAN.md` progress log.
2. Run `git status` and the test suite to confirm the recorded baseline.
3. Pick the first unchecked Phase 1 task that is not already in progress.
4. Respect the file ownership boundaries above.

## 10. Known pitfalls

- `WorldRenderer.load_level` validates Blockbench renderable count against
  `world.boxes`. The generated path must bypass that check and use the shared
  box list directly.
- Fog/ambient/light values are currently hardcoded in `app.py` (world shader and
  enemy shader), `world_renderer.draw()`, and the clear colour. Move them to
  `World.visual_style` together so themes apply consistently.
- Enemies have no pathfinding: they chase directly and slide along walls. Do
  not generate mazes, narrow L-bends, or dense prop clutter.
- The scene supports at most 8 combined point lights. Budget 3–6 light props per
  floor; exploders and tracers share the same cap.
- `_available_levels()` is cached at startup. Do not add generated floors to it.
- `_complete_level()` keys campaign records by level stem. Generated runs need a
  separate branch and `save/runs.json`.
- `T` restarts. In campaign it is free; in a run it costs an attempt.
- Crowd performance: only the nearest 10 in-range enemies run full AI; the rest
  use simplified chase, and enemies beyond 18 m skip shadows / beyond 20 m draw
  only core body nodes. Keep these caps if enemy counts rise.
- `player.py` resets `camera.roll` during update; visual-feedback shake is
  applied at the start of `_draw`, before the view matrix is built.
- `tools/fix_enemy.py` is a historical one-off. Do not run generators
  automatically, and do not overwrite authored audio.
- The user is tired of Blockbench authoring. New content should come from
  code-defined themes/archetypes, not new editor maps.
- PSX world materials are synthetic IDs starting at 100 (`PSX_MATERIAL_BASE`).
  They only exist for generated floors whose `VisualStyle.texture_set` is set;
  campaign materials stay 0–7. Do not renumber the manifest to absorb them.
- Imported OBJ UVs use the bottom-left origin. `psx_models.load_obj_groups`
  flips V because textures are uploaded top-row-first. If imported art looks
  vertically mirrored, fix the loader, not the individual models.
- Imported enemy models face +Z; `Enemy3DRenderer` adds a `π` yaw offset. The
  procedural fallback bodies face −Z and must not receive the offset.
- The imported enemies keep the existing 8-node rig and `ANIM_DURATIONS`; the
  `.bbmodel` clips are sampled in real time (`loop` modulo length, `once`/`hold`
  clamped). Hitboxes use the imported head/tank bounds while keeping the old
  X/Z half-widths so campaign shot tests still pass.

## 11. First action for a fresh agent

Phases 1–3.5, the first playtest-fix pass, and the PSX asset integration are
merged and the suite is green. The next step is the **Phase 2 interactive
playtest / go-no-go**, which only the user can run:

```powershell
.\.venv\Scripts\python.exe main.py
```

Check: spawn orientation, corridor sightlines, enemy chase in wide corridors,
barrier-pair placement and the 1.6 m mouth gap, prop density/placement, pickup
economy, floor transitions, FPS with large chase packs, and whether 1 floor is
fun before tuning the run layer. Also verify the PSX art: per-floor textures
tile correctly on walls/floors/ceilings/trim/pillars/doors, all three enemy
models face the player and animate, and health/ammo meshes float and collect.
Record findings here and in `PLAN.md`. Do not mark the playtest complete
without the user.

Tuning knobs, in order of leverage:

- `src/game/generation/themes.py`: `CORRIDOR_LENGTH_BY_FLOOR`,
  `ENCOUNTER_WEIGHTS_BY_FLOOR`.
- `src/game/generation/generator.py`: room quotas, corridor prop density,
  enemy budget per floor.
- `src/game/run_state.py`: attempts and HUD label.
- Then Phase 4 (set pieces, post-FX, seed sharing, best-run display).
