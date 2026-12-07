# 6Shooter — Project Status and Roadmap

This is the single working plan for the current game, not a plan to replace its
Python/OpenGL architecture. It consolidates the original build plan, the
Blockbench authoring contract, the current status, and the roadmap. The
current-state section records verified systems; unchecked roadmap items are
future work. The concepts at the end are speculative and are not part of the
near-term release scope.

## 0. Working agreement

- Work only on branch `opencode`; never modify `main`.
- Keep Level 1 polished and playable as the campaign tutorial while `RUN`
  becomes the primary mode. Level 2 stays a reuse map and P2.
- Spawns, pickups, exits, and light props come from Blockbench markers, never
  hard-coded coordinates.
- Use the generated/placeholder audio set until the user supplies authored
  sounds; keep the sound names stable or update every call site together.
- Keep `main.py` a thin entry point. Put window/input/render coordination in
  `App`; keep collision, combat, level parsing, and rendering in their focused
  modules.
- Keep `World` free of GLFW/OpenGL imports.
- Run `python -m unittest discover -s tests` before committing.
- Keep this file, `README.md`, and `levelmaker.md` aligned with the code.

## 1. Locked design decisions

These are the original locked decisions, with later intentional revisions
recorded so they are not mistaken for drift.

### Scope and workflow
- One polished level is P0; Level 2 is a reuse map and P2.
- Final target: two levels, three enemy types, one weapon.
- No full engine rewrite and no weapon modules.
- Project directory is the deliverable; a packaged `.exe` is a stretch goal.
- Both shipped levels are unlocked from the start.

### Movement
- Base speed 11 m/s, 35% air control, momentum preserved.
- Two dash charges, 1.2 s recharge, 0.20 s burst at 22 m/s, camera-relative
  8-way dash, works in air, no i-frames.
- Hold-to-slide, 1.2 s maximum, 30% steering, preserves entry momentum, can
  shoot. Slide lowers the hitbox to 0.85 m and the camera; standing requires
  headroom. Slide-jump and dash-jump preserve speed.
- 0.1 s coyote time, 0.1 s jump buffer, 0.5 m automatic step-up, kill plane.

### Weapon and combat
- One fixed six-chamber hitscan revolver, semi-auto, 0.25 s between shots.
- Any hit on a living enemy refunds that chamber, including killing blows.
  Misses and wall hits consume the round. Empty clicks; no manual reload.
- Ammo boxes refill all six chambers once; health pickups restore 25 HP once.
- Player: 100 HP, 0.5 s i-frames, no kill healing.
- Damage: 25 body / 100 headshot; headshots kill all current enemy types.
- Enemy telegraphs are 0.5–0.8 s. Ranged enemies keep 8–12 m, fire
  14 m/s projectiles, and use a 2.5 s cooldown.
- Enemies are hand-placed along the critical path; no waves, no pathfinding.
  Reaching the exit finishes the level; combat is optional.

### Presentation and UI
- Native resolution; 64–128 px nearest-neighbor textures; per-block colors,
  material palette by Blockbench color index, fog, and lighting.
- Palette: black / white / blood-red industrial.
- HUD: bullets top-center, timer top-right, health and dash pips bottom-left,
  crosshair and hitmarker. Post FX: vignette, damage flash, speed lines.
- Camera FOV 75 base, up to 95 while dashing/sliding; moderate roll, bob, shake.
- Keyboard-driven menus: main → level select → play → results → next/menu,
  plus pause, settings, and death screens.
- Settings: sensitivity, FOV, master/music/SFX volume, fullscreen, vsync.
- Save data: JSON under the gitignored `save/` directory.

### Explicitly not building
- Weapon modules, wall-run/grapple, low-res render pass, manual reload,
  kill healing.

### Intentional revisions from the original locked plan
- Enemies are articulated 3D models, not cylindrical billboards.
- Enemy HP is melee 75 / ranged 100 / exploder 50 (originally 60 / 80 / 50).
- Ranged projectile damage is 18 (originally 30).
- Exploder deals 55 damage in a 4.2 m player blast radius (originally 50 and
  2.5 m). Its anti-enemy blast is larger and stronger by design.
- Level 1 now has 47 enemies, with 24 in the later half (originally 15–25).
- `R` inspects the 3D revolver; `T` restarts.
- Post Void-style `RUN` mode is now the primary mode: five deterministic
  generated floors per run with themes, three attempts, and run records. Level
  1 remains the handcrafted `CAMPAIGN` tutorial rather than the sole release
  target.


## 2. Current game

### Project snapshot

- Python with GLFW, OpenGL 3.3 core, PyGLM, NumPy, Pillow, and miniaudio.
- `main.py` starts `src.game.app.App`. `App` owns the window, scene flow,
  input, fixed-step simulation, audio, and render coordination.
- `World` loads Blockbench `.bbmodel` levels and the legacy
  `6shooter-level-v1` JSON format. Production entity placements and prop
  locations are authored with Blockbench markers.
- The level selector finds `level*.bbmodel` files that contain both a spawn
  point and a level exit. Only `assets/levels/level1.bbmodel` is finishable;
  the work-in-progress `level1.1.bbmodel` stays on disk but is hidden until it
  has an exit. Level 1 contains 91 geometry boxes, 29 melee markers, 8 ranged
  markers, 10 exploder markers, 8 ammo markers, 3 health markers, and five 3D
  light-prop markers.
- `RUN` is the primary menu entry: a deterministic five-floor generated chain
  built from a fixed corridor spine and six encounter rooms, with per-floor
  themes, carried health/ammo, three attempts, same-floor retry snapshots, a
  floor/run HUD, title cards, and results saved to `save/runs.json`. `CAMPAIGN`
  keeps Level 1 selectable and unchanged. Generated floors live in memory only;
  they never enter `assets/levels` or the level selector.
- The game has main-menu, level-select, settings, pause, death, and results
  flows. Settings, campaign best times, and run history are stored under the
  ignored `save/` directory.
- The latest recorded test run passed 290 unit tests. Tests cover gameplay
  logic, level data, generation, run rules/records, audio, visual-feedback
  math, and PSX asset parsing/slot wiring; they do not replace hands-on
  visual/audio playtesting.

### Implemented gameplay

- Momentum-based first-person movement, jump buffering/coyote time, two
  rechargeable dashes, hold-to-slide, collision/step-up handling, and a fixed
  120 Hz simulation. Base camera lean is disabled; impacts add a short
  trauma-based shake with a small roll, and head bob is subtle.
- One six-chamber hitscan revolver with a 0.25 s fire interval. A missed shot
  or world impact consumes a chamber; hitting a living enemy refunds it.
  Headshots kill any enemy. There is no manual reload.
- Marker-driven health and ammo pickups, player death/restart, and level-exit
  completion. Combat is not required to reach the exit.
- Three articulated 3D enemy types: melee, ranged, and exploding. Enemies
  activate within 12 m or on clear line of sight. Ranged enemies fire
  projectiles; exploders deal area damage.
- Current enemy balance: melee 75 HP, ranged 100 HP, exploder 50 HP; body
  damage is 25 and headshots are lethal. Player health is 100; pickups restore
  25. An exploder deals 55 damage in a 4.2 m blast radius.

### Implemented presentation and support

- Blockbench geometry is rendered with shared world-aligned albedo, normal,
  and roughness materials. Assigned Blockbench face textures/UVs take
  precedence.
- Generated floors use the imported PSX texture sets: each fixed theme maps to
  `floor1`…`floor5`, and boxes select `wall`/`floor`/`ceiling`/`trim`/`pillar`/
  `door` albedos. The three enemy types use the imported OBJ meshes and baked
  Blockbench clips, with the procedural bodies as a fallback; health and ammo
  pickups use imported meshes with the procedural cubes as a fallback.
- Moody blue fog with restored ambient fill, five animated emissive 3D light
  props, and up to eight combined lights from nearby props, exploders, and
  bullet tracers. Soft radial enemy ground shadows are projected, not
  shadow-map cast.
- HUD, tutorial card, speed lines, vignette, damage flash, and procedural
  low-poly enemy animation/particle effects.
- WAV playback through miniaudio, volume settings, looping music, and
  gameplay sound hooks are connected. Current audio files are generated
  placeholders; replacing them with authored audio is planned.

### Authoring constraints

- Blockbench coordinates are Y-up, with one unit per meter. Marker cubes are
  hidden and non-collidable; their bottom-center defines the spawn/entity
  position. Marker names are case-insensitive and normalize spaces,
  underscores, and hyphens.
- Supported markers: `spawnpoint`, `melee_enemy`, `ranged_enemy`,
  `exploder_enemy`, `ammo_box`, `health_pickup`, `level_exit`, `level_prop`,
  and the legacy `target`. A prop marker uses `prop.id`, optional
  `prop.yaw_degrees`, and positive `prop.scale`; supported emissive prop IDs
  are listed in the README. Its bounds center is the model origin. Solid
  props contribute separate collision boxes; marker geometry itself is not
  rendered or collidable.
- Collision geometry is axis-aligned; rotated elements are decorative.
  Keep level parsing independent from GLFW and OpenGL.
- Preserve test fixtures and ignored user data unless their consumers have
  been deliberately migrated. See the cleanup candidates below.

## 3. Outdated code and cleanup candidates

These are candidates for an intentional cleanup pass, not instructions to
delete files blindly. Several are still imported by tests or provide a live
runtime dependency.

- [ ] **Retire the old sprite-driven enemy implementations safely.**
  `src/game/enemy.py` still contains the original `Enemy`, `MeleeEnemy`,
  `RangedEnemy`, and `ExploderEnemy` logic. The game app now uses the 3D
  classes in `melee_enemy_model.py`; its only direct import from `enemy.py` is
  `RangedProjectile`. Existing tests still exercise the old classes. First
  decide whether to migrate those tests to the 3D enemies or preserve a
  documented compatibility layer; keep the projectile runtime dependency.
- [ ] **Audit enemy sprite assets after that migration.**
  `enemymelee.png` and `enemyranged.png` are referenced by the old enemy
  implementations. `rangedenemy.png` has no reference in the Python,
  Markdown, or JSON search. Verify the images before removing or archiving
  them.
- [ ] **Keep the HUD sprite renderer.**
  `sprite_renderer.py` and `sprite.vert`/`sprite.frag` are still used by
  `hud.py` for the weapon, ammunition, menus, and text; they are not obsolete
  just because enemy billboards were replaced.
- [ ] **Separate test maps from playable levels.**
  `original_test_area.json`, `test.bbmodel`, and
  `copilot/velocity_run.json` are referenced by tests. The level selector
  does not expose them as production levels. Consider moving them under
  `tests/fixtures/` and updating the tests. `BLOCKBENCH_SPAWNS` is a legacy
  fallback for `test.bbmodel`; remove it only if the fixture no longer needs
  it.
- [ ] **Replace placeholder audio deliberately.**
  `tools/generate_placeholders.py` is used by audio tests and creates the
  current synthetic WAV set. Once authored sounds are integrated, keep the
  generator clearly test-only or remove it after replacing its test use.
- [ ] Keep `.venv/`, `__pycache__/`, and `save/` as local/ignored data; do not
  treat generated bytecode, dependencies, settings, or records as game
  source to clean out of a user's working directory.

## 4. Improvements to the current game

### P0 — Make the existing level and feedback feel finished

- [x] **Give Level 1 a stronger visual identity.** Add a deliberate set of
  silhouettes, landmarks, material/color changes, and lighting focal points.
  Level 1 now uses five user-provided 3D emissive light props, placed outside
  the main route; the old authored light markers and fixture meshes are gone.
- [ ] **Finish encounter staging in an interactive pass.** Ten additional
  enemy markers bring the total to 47, with 24 in the later half; the late
  arena walls have been moved inward by two metres. All markers and the exit
  remain reachable. Still tune sightlines, pickup timing, and optional flank
  routes through gameplay.
- [ ] **Replace the generated audio with the user's authored sound set when
  it is ready.** Keep the sound names or update the `Audio` call sites
  together; check loop seams, loudness, layering, and the existing volume
  controls. Enemy hooks are already wired for `{kind}_idle`,
  `{kind}_aggro`, `{kind}_attack`, `{kind}_damaged`, plus `ranged_bullet`
  and `explosion`. They stay gated behind `ENEMY_AUDIO_ENABLED` while the
  audio is edited.
- [ ] **Run a fresh interactive playtest after the level/audio pass.** Check
  navigation, combat readability, enemy telegraphs, ammo economy, pickup
  visibility, pause/restart, death, and exit completion. Fix issues found
  before adding a second level.

### P1 — Improve replayability and polish

- [ ] Add one more Blockbench level with a distinct theme and encounter
  rhythm. Confirm it appears in the existing level selector and has spawn,
  pickup, enemy, and exit markers validated by tests.
- [x] **Add clearer combat feedback: readable enemy attack tells,
  satisfying body/headshot feedback, and better differentiation between
  melee, ranged, and exploder threats.** Implemented hit markers, blood
  decals, trauma-based shake, hit flash, and death animation; still verify
  readability in the interactive pass.
- [ ] Review accessibility and settings after playtesting: key rebinding is
  missing; verify the existing audio/FOV/sensitivity controls are easy to
  find, and consider contrast/readability options.
- [ ] Add a repeatable OpenGL smoke check for a frame containing all enemy
  types, explosions, tracers, lights, and shadows. Recheck fullscreen and
  performance after visual changes; the previous FPS result predates the
  current lighting pass.

### P2 — Ship and maintain

- [ ] Audit the legacy implementations and test fixtures listed above, then
  remove only code/assets with no remaining production or test consumer.
- [ ] Package the game from a clean environment and verify that shaders,
  levels, textures, audio, and save paths resolve outside the repository
  working directory.
- [ ] Keep the README, plan, and Blockbench marker contract aligned whenever
  gameplay or asset workflows change.

### Validation

Run from the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_player.py
```

Dependencies are pinned in `requirements.txt`. There is no separate build or
lint command configured.

## 5. Changelog

### Wave 1 — Foundation
| File | Change |
| --- | --- |
| `src/game/collision.py` | Step height 0.35 → 0.50 m; grounded step-up helper; headroom rejection; no overlap/tunnel. |
| `src/game/world.py` | `kill_y` = lowest geometry − 20; bounds recomputed on load; marker lists expanded. |
| `src/game/player.py` | `is_dead`, death at kill plane, stopped updates when dead, 0.5 s i-frames, `heal()`. |
| `src/game/shader.py` | Cached uniform locations; added `set_vec4`. |
| `src/game/app.py` | Far plane 100 → 500; billboard depth mask and back-to-front sort. |
| `src/game/combat.py` | New shot-resolution layer: 25 body / 100 headshot, one-chamber refund on living-enemy hits. |
| `src/game/raycast.py` | New home for `ray_aabb_distance`. |
| `src/game/weapons.py` | Deleted duplicate `Revolver`. |

### Waves 2–3 — Feel, weapon, feedback
| File | Change |
| --- | --- |
| `src/game/player.py` | Locked 11 m/s, 35% air control, two dashes, 1.2 s slide with steering, coyote/buffer, slide-jump speed. |
| `src/game/weapon.py` | Six chambers, 0.25 s semi-auto, `refill()`, empty click, no manual reload. |
| `src/game/app.py` | Removed reload/target refill; death overlay and full restart; pause freezes simulation; hitmarker, hitstop, shake; stats/timer; exit detection. |
| `src/game/hud.py` | Death/results screens, health and dash pips, timer, cached text, tinted rectangles. |
| `src/game/sprite_renderer.py` | Solid colour texture, runtime text textures, tint support. |
| `src/game/camera.py` | Additive `shake_offset`. |

### Waves 3–5 — Enemies and level data
| File | Change |
| --- | --- |
| `src/game/enemy.py` | Legacy melee/ranged/exploder FSM, hit flash, tinted billboards. |
| `src/game/pickup.py` | One-time ammo box and health pickup. |
| `src/game/world.py` | Parses exploder, ammo, health, exit, and prop markers; palette 0–7. |
| `assets/levels/level1.bbmodel` | Markers repositioned onto the walkable route; exit at `(-201, 0, 4)`. |

### Wave 4 — Content and UI
| File | Change |
| --- | --- |
| `src/game/settings.py` | JSON settings layer with defaults, clamping, corrupt-file fallback. |
| `src/game/level_config.py` | `PROJECT_ROOT` for save paths. |
| `src/game/app.py` | Scene flow, dynamic levels, settings menu, click-resume guard, `M` menu, exit detection, window title. |
| `src/game/hud.py` | `draw_menu()`, cached dynamic text, death/results prompts with `M MAIN MENU`. |
| `tests/test_level1.py` | Reachability, marker counts, buried-marker checks. |
| `tests/test_settings.py` | Defaults, round-trip, clamping, fallback. |
| `.gitignore` | Ignore `save/`. |

### Post-Wave 4 — Presentation, audio, records
| Area | Change |
| --- | --- |
| `src/game/audio.py` | miniaudio mixer, silent fallback, looping music, volume API, WAV caching. |
| `src/game/records.py` | `save/times.json` best-time persistence. |
| `src/game/world_renderer.py` | Textured PBR-ish world materials, face textures/UVs, fog, lighting. |
| `src/game/lighting.py` | Up to eight combined point lights from props, exploders, and tracers. |
| `src/game/melee_enemy_model.py` | Articulated 3D enemies, animation, hit flash, separation, explosion particles. |
| `src/game/revolver_viewmodel_3d.py` | 3D revolver viewmodel with idle/fire/dry-fire/inspect animations. |
| `src/game/level_props_3d.py` | Fifteen prop specs, five light props on Level 1, colliders. |
| `src/game/visual_feedback.py` | Hit markers, blood decals, trauma-based shake. |
| `assets/audio/` | Placeholder WAVs plus user-supplied enemy takes under `enemies/`. |
| `tests/` | Audio, records, world rendering, and visual-feedback coverage. |

### Current session — review fixes
| Area | Change |
| --- | --- |
| Level selection | Only `.bbmodel` files with a spawn point and exit are listed; `level1.1` is hidden as WIP. |
| Controls | `T` restarts from play, pause, death, and results; README corrected. |
| Visual feedback | Instanced decal attributes use divisors; blending/depth-mask state managed; duplicate `update()` removed; `reset()` added; shake applied before the view matrix; shake-on-every-shot removed. |
| Enemy audio | Hooks for idle/aggro/attack/damaged, ranged bullet, and detonation only; `ENEMY_AUDIO_ENABLED` remains off while sounds are authored. |
| Audio assets | Restored authored `explosion.wav`; placeholder generator no longer overwrites existing files. |
| Tools | One-off scripts moved under `tools/`; enemy-sound mapping updated to current hook names. |
| Tests | 189 tests passing, including new visual-feedback and level-selection checks. |

## 6. Progress log

| Date | Task | Status | Notes |
| --- | --- | --- | --- |
| 2026-11-30 | Branch `opencode` | Done | Created from `main`. |
| 2026-11-30 | Baseline | Done | 69 tests passing. |
| 2026-11-30 | Wave 1 | Done | Collision, kill plane, combat extraction, render safety; 79 tests. |
| 2026-12-01 | Movement and death | Done | Locked constants, i-frames, death overlay, pause freezing. |
| 2026-12-01 | Weapon and feedback | Done | Six chambers, refund, empty click, hitmarker, hitstop, shake. |
| 2026-12-01 | Enemy pass | Done | Melee/ranged/exploder FSMs and telegraphs. |
| 2026-12-01 | Markers and level data | Done | Exploder/ammo/health/exit parsing; reachable Level 1 route. |
| 2026-12-01 | Menus and settings | Done | Scene flow, settings JSON, click guard, `M` menu. |
| 2026-12-01 | Wave 4 gate | Passing | 121 tests; spawn/exit/all markers reachable; headless flow verified. |
| 2026-12-02 | Wave 5 | Done | Audio, records, textures, lighting, 3D enemies, 3D revolver; 180 tests. |
| 2026-12-02 | Review | Done | Status report and issue list produced. |
| 2026-12-02 | Review fixes | Done | Level filtering, `T` restart, feedback fixes, audio hooks, docs; 189 tests. |
| 2026-12-03 | Procedural runs Phases 1–3 | Done | Themes, deterministic floor generator, generated rendering, `RUN` chain, retries, run HUD/results, `save/runs.json`; 244 tests. |
| 2026-12-03 | Phase 3.5 linear rewrite | Done | Fixed 5-segment corridor spine + 6 rooms, ramping routes (≈72–286 m), 15–23 enemies/floor, mouth barriers, populated corridors, 210-seed validation; checkpoint `7e1d7f0`, 251 tests. |
| 2026-12-03 | Playtest fixes | Done | Five spine templates + room/corridor jitter; sealed corridor walls/floor/ceiling; footprint-aware props (5–8 clutter + landmarks); flanking barrier pairs with a 1.6 m gap; prop-placement/sealing validator checks; nearest-10 full AI + enemy render LOD; enemy cap 20; 210-seed validation, 263 tests. |
| 2026-12-07 | PSX asset integration | Done | 30 per-floor world textures, 3 enemy meshes + rigs/clips, 2 pickup meshes; per-theme `texture_set` and per-box `texture_slot`; synthetic world materials (ID 100+); asset enemy rendering with procedural fallback and `π` yaw offset; `PsxModelRenderer` for pickups; headless GL smoke test; commit `0762978`, 290 tests. |
| 2026-12-02 | Playtest and tuning | Open | Needs an interactive pass on navigation, combat readability, ammo economy, audio, and FPS. |
| 2026-12-02 | Level 2 reuse map | Open | P2 after Level 1 is signed off. |
| 2026-12-02 | Packaging | Open | P2 clean-environment check. |

## 7. Speculative signature features

These are high-ambition ideas to prototype only after the current level,
combat, and audio are polished. They are design pitches, not claims that no
other game has used similar mechanics.

1. **The Six-Round Echo:** every shot leaves a brief, visible path in the
   arena. A later shot can chain through one stored path, letting players set
   up ricochets and multi-enemy hits; the six-chamber weapon becomes a spatial
   combo instrument.
2. **A Living Blockbench Arena:** tagged structures react to combat. Exploder
   blasts can fold a wall, expose a shortcut, or turn a piece of cover into a
   hazard, with the transformation authored as level data rather than
   hard-coded room behavior.
3. **The Enemy That Learns Your Route:** a rare hunter records the player's
   recent movement and attacks a delayed shadow of that route. Repeating the
   same dodge becomes dangerous, while deliberately changing direction baits
   the hunter into a trap.
4. **Kills as a Soundtrack:** combat actions add or remove musical layers;
   clean headshots, dashes, and explosive chains build a distinct score that
   communicates the run's rhythm as well as rewarding it.
