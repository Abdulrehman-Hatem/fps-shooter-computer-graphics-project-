# AGENTS.md — 6Shooter handoff and operating instructions

Read this file before editing. `PLAN.md` is the product plan; this file is the
operational handoff so any agent (or human) can continue without the original
chat context.

## 1. Status snapshot

- Branch: `opencode`. Never commit to or modify `main`.
- Baseline before the procedural pivot: commit `afeb4db`, 189 tests passing.
- Current status: the procedural-run design is agreed, and the shared
  contracts in `src/game/level_layout.py` have been added. **Generated runs are
  not wired into the game yet.**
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
| `src/game/generation/` | To add: procedural floor generator, themes, room archetypes, validator. |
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
- [ ] **1A Generator** (`src/game/generation/**`, `tests/test_generation.py`):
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
- [ ] **1B Runtime** (`World`, `WorldRenderer`, style plumbing, tests):
  - `World.from_layout` and the new `World` fields.
  - `WorldRenderer.load_generated`.
  - `VisualStyle` defaults and app/renderer style plumbing.
  - Tests: layout mapping, material selection, default-style values.

### Phase 2 — One playable generated floor

- [ ] Add `RUN` to the main menu (can temporarily start one floor).
- [ ] `App._load_generated_floor()` builds `World`, collision, renderer, player,
  enemies, pickups, props.
- [ ] Show floor name/number and seed; keep campaign selectable.
- [ ] Playtest: navigation, combat readability, enemy navigation, FPS.
- [ ] **Go/no-go:** if one generated floor is not fun, fix generation before
  building the run layer.

### Phase 3 — Run loop

- [ ] 5-floor chain with carry-over health/ammo and immediate transitions.
- [ ] 3 attempts, retry-same-floor snapshot restore, death/retry overlay.
- [ ] Run HUD: floor counter, run timer, attempts.
- [ ] Run results and `save/runs.json` records.
- [ ] Tests for start/exit/death/retry/run-end flows using mocks.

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
- `player.py` resets `camera.roll` during update; visual-feedback shake is
  applied at the start of `_draw`, before the view matrix is built.
- `tools/fix_enemy.py` is a historical one-off. Do not run generators
  automatically, and do not overwrite authored audio.
- The user is tired of Blockbench authoring. New content should come from
  code-defined themes/archetypes, not new editor maps.

## 11. First action for a fresh agent

If nothing is in progress, start with **Phase 1B** (runtime plumbing) or
**Phase 1A** (generator), whichever is still unchecked. Phase 1A and 1B are
intentionally independent and may run in parallel:

- 1A owns `src/game/generation/**` and `tests/test_generation.py`.
- 1B owns `src/game/world.py`, `src/game/world_renderer.py`, the style plumbing
  in `src/game/app.py`, `tests/test_world.py`, and
  `tests/test_world_renderer.py`.

Do not start Phase 2 until both Phase 1 tasks are merged and the suite is green.
