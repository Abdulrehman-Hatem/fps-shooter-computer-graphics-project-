# 6SHOOTER — Build Plan and Progress Tracker

> **Context recovery:** Read this file first after a context reset. Check the current task and the progress log, then run `python -m unittest discover -s tests`. Do not re-litigate locked decisions unless the user explicitly changes them.

- **Branch:** `opencode`
- **Started:** 2026-11-30
- **Deadline:** 5–10 days, 2–3 focused hours/day (~15–25 hours)
- **Priority:** One excellent playable level. Level 2 is a reuse map and last.
- **Stack:** Raw OpenGL, Python, GLFW, PyGLM, Pillow. Add `miniaudio` only.
- **Simulation:** Fixed 120 Hz, uncapped rendering.
- **Performance target:** 100+ FPS, uncapped, 1080p.

---

## Locked decisions

### Scope
- [x] One polished level is P0.
- [x] Level 2 is a reuse map and P2.
- [x] Final target: 2 levels, 3 enemy types, 1 weapon.
- [x] Targeted refactor only: P0 fixes + combat/weapon extraction.
- [x] No full engine rewrite.
- [x] Project directory is the deliverable; `.exe` is a stretch goal.

### Movement
- [x] Base speed 11 m/s, 35% air control, momentum preserved.
- [x] 2 dash charges, 1.2 s recharge, 0.20 s burst at 22 m/s.
- [x] Camera-relative 8-way dash, works in air, no i-frames.
- [x] Hold-to-slide, 1.2 s max, 30% steering, preserves entry momentum, can shoot.
- [x] Slide lowers hitbox to 0.85 m and camera; standing requires headroom.
- [x] Slide-jump and dash-jump preserve speed.
- [x] 0.1 s coyote time, 0.1 s jump buffer.
- [x] 0.5 m automatic step-up.
- [x] Falling below the kill plane kills the player.

### Weapon and combat
- [x] One fixed six-chamber revolver. No modules in this build.
- [x] Hitscan, semi-auto, 0.25 s between shots.
- [x] Any hit on a living enemy refunds that chamber, including killing blows.
- [x] Misses and wall hits consume the round.
- [x] Empty = click, no fire. No manual reload, no regeneration.
- [x] Ammo boxes are one-time, placed in Blockbench, refill all six.
- [x] Out of ammo with no box available = run over.
- [x] Damage: 25 body / 100 headshot.
- [x] Player: 100 HP, 0.5 s i-frames, no kill healing.
- [x] Health pickups: one-time, placed in Blockbench, restore 25 HP.
- [x] Melee enemy: 60 HP, 25 damage.
- [x] Ranged enemy: 80 HP, 30 damage.
- [x] Exploder: 50 HP, 50 damage, 2.5 m blast radius, damages enemies too.
- [x] Enemy telegraphs: 0.5–0.8 s.
- [x] Ranged: keeps 8–12 m, 0.6 s telegraph, 14 m/s projectile, 2.5 s cooldown.
- [x] Exploder: 1.2× melee speed, contact detonation, shooting kills it harmlessly.
- [x] Enemies hand-placed along the critical path. No waves, no pathfinding.
- [x] AI: simple FSM + wall sliding.
- [x] Reaching the exit finishes the level; combat is optional.

### Visuals, UI, audio
- [x] Native resolution. No low-res pass.
- [x] 64–128 px textures, nearest-neighbor.
- [x] Per-block colors, material palette by Blockbench color index, fog, lighting.
- [x] Palette: black / white / blood-red industrial.
- [x] Cylindrical billboards, one sprite per enemy, static sprite + hit flash/scale feedback.
- [x] Post FX: vignette + damage flash + subtle speed lines.
- [x] Camera: FOV 75 base → 95 dash/slide, moderate roll/bob/shake.
- [x] HUD: bullets top-center, timer top-right, health + dash bottom-left, crosshair + hitmarker.
- [x] UI: main → level select → play → results → next/menu. Pause, settings, death screen.
- [x] Both levels unlocked from the start.
- [x] Settings: sensitivity, FOV, master/music/SFX volume, fullscreen, vsync.
- [x] Save data: JSON files inside the project folder.
- [x] Audio: miniaudio, SFX + one looping music track, royalty-free/generated placeholders.
- [x] Tutorial: one compact controls card + contextual hints.

### Explicitly not building
- [x] Weapon modules.
- [x] Wall-run/grapple.
- [x] Low-res render pass.
- [x] Manual reload.
- [x] Kill healing.
- [x] Pathfinding.
- [x] 8-direction sprites.
- [x] 3D enemy models.
- [x] Boss.
- [x] Multiplayer.
- [x] Full second level before the core is done.

### Defaults for unanswered items
- [x] Exploder art: reuse melee sprite, tinted red/orange, slightly larger.
- [x] Working title: 6SHOOTER.
- [x] Music: one royalty-free industrial/breakcore loop.
- [x] Level 2: duplicate Level 1 geometry with a different enemy/ammo layout.
- [x] Texture palette: indices below; all-index-1 geometry falls back to face-based materials.

---

## Build order

`P0` = must ship. `P1` = ship if on schedule. `P2` = stretch.

### Wave 1 — Foundation

- [x] **1.1 Baseline + test gate** — 0.25h
  - Run `python -m unittest discover -s tests`.
  - Record baseline: **69 tests passing**.
  - Do not change code in this task.

- [x] **1.2 Collision: step-up, slide volume, kill plane** — 1.5h
  - 0.5 m step-up works while grounded.
  - 0.85 m slide hitbox fits under 1.2 m gaps.
  - Standing up only when headroom exists.
  - Falling below `world.kill_y` kills the player.
  - No overlap/tunneling.
  - New tests.

- [x] **1.3 Combat extraction + duplicate cleanup** — 1h
  - New `src/game/combat.py` owns shot resolution and damage.
  - New `src/game/raycast.py` owns `ray_aabb_distance`.
  - Delete `src/game/weapons.py`.
  - One `Revolver` definition in `weapon.py`.
  - `App._fire_revolver` delegates.
  - Tests pass.

- [x] **1.4 Render safety** — 0.5h
  - Far plane 500.
  - Level no longer clips.
  - Billboards render without black boxes.
  - Shader uniforms cached.
  - No per-frame `glGetUniformLocation`.
  - Manual visual check still recommended on first run.

### Wave 2 — Feel

- [x] **2.1 Movement retune** — 2h
  - 11 m/s ground, 35% air control.
  - 2 dash charges, 1.2 s recharge, 0.20 s / 22 m/s dash.
  - 1.2 s hold-slide with 30% steering.
  - 0.1 s coyote time and jump buffer.
  - Slide/dash jumps preserve speed.
  - Tests.

- [x] **2.2 Health, death, restart** — 0.5h
  - 100 HP, 0.5 s i-frames.
  - Damage from melee, ranged, exploder.
  - Death screen.
  - Full restart resets player, enemies, pickups in under 1 s.
  - Tests.

- [x] **3.1 Six-chamber ammo model** — 0.5h
  - 6 chambers, 0.25 s semi-auto.
  - Hit on living enemy refunds.
  - Miss/wall consumes.
  - Empty click, no fire.
  - Ammo box full refill.
  - No manual reload.
  - Tests.

- [x] **3.2 Shot feedback + viewmodel** — 1.5h
  - Tracer, muzzle flash, hitmarker, 30 ms hitstop, light shake.
  - Idle/fire/empty viewmodel frames.
  - Recoil/sway.
  - Headshot feedback.

- [x] **4.1 Enemy base + melee** — 1h
  - Melee 60 HP, 25 damage.
  - 0.5 s telegraph, 1.0 s cooldown.
  - Chase/wall slide.
  - Hit flash/death.
  - Tests.

### Wave 3 — Enemies and level data

- [x] **4.2 Ranged enemy** — 1h
  - 80 HP, 30 damage.
  - 0.6 s telegraph, 14 m/s projectile, 2.5 s cooldown.
  - Keeps 8–12 m, LOS.
  - Projectile collides with walls and player.
  - Tests.

- [x] **4.3 Exploder enemy** — 0.75h
  - 50 HP, 1.2× melee speed.
  - Contact detonation: 50 damage, 2.5 m radius.
  - Damages other enemies.
  - Shooting it kills it harmlessly.
  - Charge tint.
  - Tests.

- [ ] **4.4 Enemy polish** — 0.25h
  - [x] Hit flash.
  - [ ] Death scale/fade.
  - [ ] Separation.
  - [x] Alpha sorting.
  - Partial: hit flash + depth-mask sorting are in; death fade and separation remain.

- [x] **5.1 Blockbench marker/material loader** — 1.5h
  - Parse `exploder_enemy`, `ammo_box`, `health_pickup`, `level_exit`.
  - Material index mapping.
  - Markers invisible/non-colliding.
  - Bounds and kill plane.
  - Tests.

### Wave 4 — Content and UI

- [ ] **5.2 Level 1 gameplay pass** — 1.5h
  - Spawn.
  - 15–25 enemies.
  - 6–10 ammo boxes.
  - 2–4 health pickups.
  - Exit.
  - Showcase route: dash → slide under attack → headshot → hit-reclaim → exploder blast.
  - 5–7 min casual / 1–2 min skilled.
  - No softlock.

- [x] **6.1 Pixel font + HUD** — 1h
  - Health + dash bottom-left.
  - Six bullets top-center.
  - Timer top-right.
  - Crosshair + hitmarker.
  - Readable at 1080p.

- [ ] **6.2 Menus, flow, settings, save** — 2h
  - Main / level select / pause / settings / death / results.
  - Both levels unlocked.
  - Mouse capture fixed.
  - Click-resume does not fire.
  - JSON persists.

### Wave 5 — Presentation

- [ ] **6.3 Audio** — 1h
  - miniaudio.
  - Shoot/hit/headshot/empty/explosion/pickup/death SFX.
  - One music loop.
  - Volume settings.
  - Silent fallback if unavailable.

- [ ] **6.4 Visual polish** — 1.5h
  - Per-block colors/material textures.
  - Fog, lighting.
  - Vignette, damage flash, speed lines.
  - Native resolution.
  - 100+ FPS.

- [ ] **6.5 Results + timer** — 0.5h
  - Time, kills, accuracy, best time.
  - Next/menu.
  - Best time saved.

### Wave 6 — Ship

- [ ] **7.1 Docs + tests** — 0.5h
  - README controls, weapon rules, level contract.
  - All tests pass.
  - No stale sprint/reload claims.

- [ ] **7.2 Playtest + tune** — 2h
  - 3 runs.
  - No softlock.
  - Movement/combat checklist.
  - Ammo/health counts tuned.

### Stretch

- [ ] **5.3 Level 2 reuse map** — 1.5h
  - `level2.bbmodel` loads and is selectable.
  - Distinct enemy/ammo layout.
  - Same systems.
  - Cut if behind.

- [ ] **7.3 Packaging** — 0.5h
  - PyInstaller `.exe`.
  - Runs from a clean folder with assets.
  - Cut if behind.

---

## Blockbench contract

### Marker element names
Markers are single cubes, any size. They are invisible and non-colliding.

- `spawnpoint`
- `melee_enemy`
- `ranged_enemy`
- `exploder_enemy`
- `ammo_box`
- `health_pickup`
- `level_exit`

Position is taken from the marker's bottom-center.

### Geometry rules
- 1 unit = 1 meter, Y-up.
- Collision geometry must be axis-aligned boxes.
- Rotated meshes are decorative only.
- Floors, walls, stairs, and platforms must be unrotated.
- Keep the level within ±500 units.
- Kill plane = lowest geometry minus 20 units.

### Material palette

| Index | Material |
|---:|---|
| 0 | concrete |
| 1 | metal (default) |
| 2 | hazard red |
| 3 | floor tile |
| 4 | ceiling |
| 5 | flesh |
| 6 | bone/trim |
| 7 | emissive |
| 8–15 | reserved |

If geometry stays index 1, the renderer falls back to face-based materials: top = floor, bottom = ceiling, sides = metal wall.

### Level 1 cleanup
- Remove or convert `target` boxes to decorative geometry.
- Targets must not refill ammo.
- Add exploder, ammo, health, and exit markers during 5.2.

---

## Acceptance checklist

- [ ] Launch reaches main menu; level select opens; Level 1 starts.
- [ ] WASD, mouse, jump, 2-charge dash, slide, slide-jump, dash-jump work.
- [ ] Slide lowers hitbox and passes under a low gap.
- [ ] Semi-auto 0.25 s; misses drain chambers; hits refill.
- [ ] Empty gun clicks; ammo box refills all six.
- [ ] Melee, ranged, exploder all damage the player; telegraphs readable.
- [ ] Body 25 / headshot 100; enemy HP matches locked values.
- [ ] Exploder contact blast damages player and enemies; shooting kills harmlessly.
- [ ] Health pickups restore 25; no kill healing; death restarts under 1 s.
- [ ] Exit shows time, kills, accuracy, best time.
- [ ] Escape pauses, releases cursor; Resume does not fire.
- [ ] Settings persist in `save/settings.json`; times in `save/times.json`.
- [ ] Fog, lighting, materials, vignette, damage flash, speed lines at 100+ FPS.
- [ ] `python -m unittest discover -s tests` passes.
- [ ] Optional: Level 2 selectable and playable.

---

## Cut order if behind

1. Level 2.
2. Executable.
3. Results screen (keep timer).
4. Full settings menu (keep sensitivity and volume).
5. Extra viewmodel frames (keep idle + fire).
6. Music (keep SFX).

**Never cut:** movement feel, ammo reclaim loop, enemy damage/telegraphs, Level 1, death/restart, HUD, far-plane fix.

---

## Implementation changelog

File-level record of work completed on branch `opencode`.

### Wave 1 — Foundation
| File | Change |
|---|---|
| `PLAN.md` | Created master plan, locked decisions, task IDs, acceptance checklist, changelog. |
| `src/game/collision.py` | Step height 0.35 → 0.50 m; grounded step-up helper; headroom rejection; no overlap/tunnel. |
| `src/game/world.py` | `kill_y` = lowest geometry − 20; bounds recomputed on load; marker lists expanded. |
| `src/game/player.py` | `is_dead`, death at kill plane, stopped updates when dead, 0.5 s i-frames, `heal()`. |
| `src/game/shader.py` | Cached uniform locations; added `set_vec4`. |
| `src/game/app.py` | Far plane 100 → 500; billboard depth mask + back-to-front sort. |
| `src/game/combat.py` | New shot-resolution layer: 25 body / 100 headshot, one-chamber refund on living-enemy hits. |
| `src/game/raycast.py` | New home for `ray_aabb_distance`. |
| `src/game/weapons.py` | Deleted duplicate `Revolver`. |
| `tests/` | Collision step-up/headroom, kill plane, and combat tests added. |

### Waves 2–3 — Feel, weapon, feedback
| File | Change |
|---|---|
| `src/game/player.py` | Locked 11 m/s, 35% air control, dash 2 × 1.2 s / 0.20 s / 22 m/s, 1.2 s slide with steering, 0.1 s coyote/buffer, slide-jump speed, grounded-only slide. |
| `src/game/weapon.py` | Six chambers, 0.25 s semi-auto, `refill()`, empty click, no manual reload. |
| `src/game/app.py` | Removed F reload and target ammo refill; death overlay + full `R` restart; pause freezes simulation; hitmarker, 30 ms hitstop, camera shake; exploder/pickup wiring; stats/timer; exit detection. |
| `src/game/hud.py` | Death screen, results screen, health + dash pips bottom-left, timer top-right, cached HUD text, tinted rectangles. |
| `src/game/sprite_renderer.py` | Solid colour texture, runtime text textures, tint support. |
| `src/game/camera.py` | Additive `shake_offset`. |
| `assets/shaders/sprite.frag`, `enemy.frag` | `uTint` support. |

### Waves 3–5 — Enemies and level data
| File | Change |
|---|---|
| `src/game/enemy.py` | Melee FSM (60 HP / 25 dmg, 0.5 s windup, 1.0 s cooldown); ranged (80 HP / 30 dmg, 0.6 s telegraph, 14 m/s, 2.5 s cooldown, 8–12 m leash); exploder (50 HP, 3.6 m/s, 2.5 m blast vs player + enemies, harmless when shot); hit flash; tinted billboards. |
| `src/game/pickup.py` | One-time ammo box (full refill) and health pickup (+25, capped, not wasted at full). |
| `src/game/world.py` | Parses `exploder_enemy`, `ammo_box`, `health_pickup`, `level_exit`; markers invisible/non-colliding; material palette 0–7. |
| `assets/levels/level1.bbmodel` | Added 5 exploder, 8 ammo, 3 health markers and one exit; now 15 melee + 1 ranged + 5 exploder = 21 enemies. |
| `tests/test_app.py`, `test_pickup.py` | Restart and pickup coverage. |

### Verification
- `python -m unittest discover -s tests` → **107 tests, OK**.
- Headless launch/init check → 15 melee, 1 ranged, 5 exploders, 11 pickups, exit at `(-202, 0, 4)`; one frame drawn and swapped.
- Manual playtest and visual pass still required.

---

## Progress log

| Date | Task | Status | Notes |
|---|---|---|---|
| 2026-11-30 | Branch `opencode` | Done | Created from `main`. |
| 2026-11-30 | Plan file | Done | `PLAN.md` created. |
| 2026-11-30 | 1.1 Baseline | Done | 69 tests passing. |
| 2026-11-30 | 1.2 Collision | Done | 0.5 m step-up, headroom rejection, kill plane; focused tests pass. |
| 2026-11-30 | 1.3 Combat extraction | Done | `combat.py`, `raycast.py`, duplicate `weapons.py` removed; 7 combat tests added. |
| 2026-11-30 | 1.4 Render safety | Done | Far plane 500, shader uniform cache, billboard depth mask + sorting. Manual visual check pending. |
| 2026-11-30 | Wave 1 | Done | 79 tests passing. Next: Wave 2 (2.1, 2.2, 3.1, 3.2, 4.1). |
| 2026-12-01 | 2.1 Movement | Done | Locked constants, 35% air control, slide steering/jump, dash timing; tests added. |
| 2026-12-01 | 2.2 Death/restart | Done | 0.5 s i-frames, death overlay, full R restart, pause freezes sim, no target refill. |
| 2026-12-01 | 3.1 Ammo | Done | 6 chambers, 0.25 s, `refill()`, empty click, no manual reload key. |
| 2026-12-01 | 3.2 Shot feedback | Done | Hitmarker (red headshot), 30 ms hitstop, camera shake, muzzle frame, recoil. |
| 2026-12-01 | 4.1 Melee | Done | 60 HP / 25 dmg, 0.5 s windup, 1.0 s cooldown, real player damage. |
| 2026-12-01 | 4.2 Ranged | Done | 80 HP / 30 dmg, 0.6 s telegraph, 14 m/s, 2.5 s cooldown, 8–12 m leash. |
| 2026-12-01 | 4.3 Exploder | Done | 50 HP, 3.6 m/s, 2.5 m blast (player + enemies), harmless when shot. |
| 2026-12-01 | 5.1 Markers | Done | Exploder/ammo/health/exit parsing, material palette, invisible markers. |
| 2026-12-01 | 5.2 Level data | In progress | Added 5 exploders, 8 ammo, 3 health, exit to level1; playtest pending. |
| 2026-12-01 | 4.4 Hit flash | Partial | Tint flash on hit + billboard depth sorting; death fade/separation open. |
| 2026-12-01 | 6.1 HUD | Done | Health + 2 dash pips bottom-left, timer top-right, bullets top-center, crosshair/hitmarker. |
| 2026-12-01 | Test gate | Passing | 107 tests; headless App init + one draw + swap verified. |
