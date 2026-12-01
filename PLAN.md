# 6SHOOTER Project Plan

## Goal

Build a fast, responsive 2.5D OpenGL shooter with one polished, replayable
Blockbench level as the release priority. Keep the existing Python/OpenGL
architecture; do not rewrite it as a general-purpose engine. Level 2 and
packaging are stretch work.

## Current state

- The game uses Python, GLFW, OpenGL, PyGLM, NumPy, Pillow, and miniaudio.
- `main.py` starts `src.game.app.App`. `App` owns the window, input, scenes,
  frame loop, and rendering coordination.
- `src/game/world.py` loads Blockbench `.bbmodel` and `6shooter-level-v1` JSON
  data. The primary playable level is `assets/levels/level1.bbmodel`.
- Gameplay systems are split between `Player`, `Collision`, `Weapon`/`combat`,
  `Enemy`, `Pickup`, `HUD`, and `World`.
- The `unittest` suite passed 170 tests in the latest run; interactive and
  performance checks are recorded below.
- Three gameplay sessions were exercised: two with live keyboard/mouse input
  and one controlled input run covering movement, combat, pause, and restart.
- The 1080p VSync-off benchmark averaged 231.9 FPS over 6.3 seconds on the
  current machine.
- Audio code/assets are connected to the game flow. Best-time storage helpers
  are connected to level completion and the results screen.

## Design and data constraints

- Keep all production enemy, pickup, exit, and spawn placement in level data;
  do not hardcode gameplay entity positions in Python. Legacy spawn fallback
  data is limited to compatibility/test levels.
- Blockbench uses Y-up coordinates and one unit per meter. Collision geometry
  is axis-aligned; rotated elements are decorative. Marker positions use the
  marker cube's bottom-center.
- Supported marker names include `spawnpoint`, `melee_enemy`,
  `ranged_enemy`, `exploder_enemy`, `ammo_box`, `health_pickup`, and
  `level_exit`. Markers are not visible or collidable. Preserve name
  normalization and the JSON format's documented legacy fallbacks.
- Keep level parsing independent of GLFW and rendering. Keep `main.py` as a
  thin entry point and place window/render coordination in `App`.
- Level 1 remains the priority. Its marker reachability and placement checks
  live in `tests/test_level1.py`.

## Locked gameplay targets

- Ground speed 11 m/s; air control 35%; preserve movement momentum.
- Two camera-relative dash charges; 1.2 s recharge, 0.20 s burst at 22 m/s.
- Hold-to-slide for up to 1.2 s with 30% steering; slide hitbox 0.85 m and
  require headroom before standing. Slide-jump and dash-jump preserve speed.
- 0.1 s coyote time and jump buffer; 0.5 m grounded step-up; falling below
  `world.kill_y` kills the player.
- One six-chamber hitscan revolver; 0.25 s between shots. Misses and world hits
  consume ammo; hits on living enemies refund the chamber. Headshots kill any
  enemy. No manual reload or kill healing.
- Damage targets: 25 body / 100 headshot; player 100 HP with 0.5 s
  invulnerability after damage. Health pickups restore 25 HP.
- 3D enemies activate within 12 m or when they gain clear line of sight.
  Melee: 75 HP / 25 damage; ranged: 100 HP / 18 damage; exploder: 50 HP /
  55 damage with a 4.2 m blast radius. These values are defined by
  `src/game/melee_enemy_model.py`.
- Enemies are hand-placed and use simple state machines; no waves or
  pathfinding. Reaching the exit completes the level; combat is optional.

## Roadmap

### P0 — Responsive playable core

- [x] Collision resolution, step-up, slide clearance, and kill-plane handling.
- [x] Core movement abilities, health/death/restart, hitscan combat, ammo
  pickups, and enemy types.
- [x] Improve ground counter-steering so switching directly from left to right
  responds quickly; cover the reversal with a regression test.
- [x] Implement the planned fixed 120 Hz simulation while keeping rendering
  uncapped.
- [x] Implement the locked out-of-ammo failure rule. The run ends only after
  the last chamber is spent and no uncollected ammo box remains; enemy-hit
  refunds are applied before the failure check.
- [x] Load production gameplay placements from Blockbench markers and validate
  Level 1 marker reachability.
- [x] Main menu, one-level selection, pause, settings, death, and basic results
  screen are implemented.
- [x] Keep killed enemies available for their shrink/fade animation and apply
  separation through world collision resolution.

### P1 — Presentation and ship readiness

- [x] Integrate `src/game/audio.py` with `App`: loop music, play shot/hit/empty,
  wall-hit, explosion, pickup, and player-damage sounds, apply volume settings,
  and close the audio device.
- [x] Complete visual effects: add fog, vignette, and damage flash. The
  material palette, basic lighting, and dash/slide speed lines already exist.
- [x] Render Blockbench and JSON level geometry with shared seamless industrial
  albedo, normal, and roughness materials, lit by the world shader. Use
  world-aligned UVs by default and honor optional Blockbench face textures/UVs.
- [x] Complete results and records: save each level's best time, display it,
  and provide next/menu flow when another level is available.
- [x] Replace enemy billboards with shared articulated 3D melee, ranged, and
  exploder models. Add head/body hitscan AABBs, 3-axis wall collision, attack
  triggers, proximity/line-of-sight activation, ranged projectiles, and
  collapsed melee/ranged corpses.
- [x] Add the compact controls card and marker/pickup/exit hints on first
  gameplay entry.
- [x] Update `README.md` with actual controls, weapon rules, asset layout, and
  Blockbench marker workflow.
- [x] Run three interactive playtests covering movement, combat, pause/restart,
  and visual readability. Pickup/exit flow and marker reachability are also
  covered by the Level 1 and app regression tests.
- [x] Measure performance at 1080p with VSync disabled: 231.9 FPS average over
  6.3 seconds, above the 100 FPS target on the current machine.

### P2 — Stretch

- [ ] Add `level2.bbmodel` with a distinct marker layout and make it selectable.
  The current selector finds `level*.bbmodel`; only Level 1 currently matches.
- [ ] Package with PyInstaller and verify the build from a clean folder with
  its assets.

## Validation commands

Run from the repository root using the project virtual environment:

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_player.py
```

There is no separate build or lint command configured.
