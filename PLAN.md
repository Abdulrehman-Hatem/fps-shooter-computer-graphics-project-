# 6Shooter — Project Status and Roadmap

This is the working plan for the current game, not a plan to replace its
Python/OpenGL architecture. The current-state section records verified
systems; unchecked roadmap items are future work. The concepts at the end are
speculative and are not part of the near-term release scope.

## 1. Current game

### Project snapshot

- Python with GLFW, OpenGL 3.3 core, PyGLM, NumPy, Pillow, and miniaudio.
- `main.py` starts `src.game.app.App`. `App` owns the window, scene flow,
  input, fixed-step simulation, audio, and render coordination.
- `World` loads Blockbench `.bbmodel` levels and the legacy
  `6shooter-level-v1` JSON format. Production entity placements and prop
  locations are authored with Blockbench markers.
- The level selector currently finds `level*.bbmodel` files. Only
  `assets/levels/level1.bbmodel` is a playable production level. It contains
  91 geometry boxes, 29 melee markers, 8 ranged markers, 10 exploder markers,
  8 ammo markers, 3 health markers, and five 3D light-prop markers.
- The game has main-menu, level-select, settings, pause, death, and results
  flows. Settings and best completion times are stored under the ignored
  `save/` directory.
- The latest recorded test run passed 180 unit tests. Tests cover gameplay
  logic and level data; they do not replace hands-on visual/audio playtesting.

### Implemented gameplay

- Momentum-based first-person movement, jump buffering/coyote time, two
  rechargeable dashes, hold-to-slide, collision/step-up handling, and a fixed
  120 Hz simulation. Camera roll is currently disabled; head bob is subtle.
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

## 2. Outdated code and cleanup candidates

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

## 3. Improvements to the current game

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
  controls.
- [ ] **Run a fresh interactive playtest after the level/audio pass.** Check
  navigation, combat readability, enemy telegraphs, ammo economy, pickup
  visibility, pause/restart, death, and exit completion. Fix issues found
  before adding a second level.

### P1 — Improve replayability and polish

- [ ] Add one more Blockbench level with a distinct theme and encounter
  rhythm. Confirm it appears in the existing level selector and has spawn,
  pickup, enemy, and exit markers validated by tests.
- [ ] Add clearer combat feedback: readable enemy attack tells, satisfying
  body/headshot feedback, and better differentiation between melee, ranged,
  and exploder threats.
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

## 4. Speculative signature features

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
