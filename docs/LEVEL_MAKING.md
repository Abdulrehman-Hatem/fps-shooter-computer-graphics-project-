# 6Shooter Level Maker Reference

> **Keep this updated** when level loading, markers, props, or materials change.

---

## Marker Naming (case-insensitive, spaces/underscores/hyphens normalized)

| Marker Name | Purpose | Required |
|-------------|---------|----------|
| `spawnpoint` / `spawn point` | Player spawn position | **Yes** (one per level) |
| `melee_enemy` / `melee enemy` | Spawns melee stalker (Void-Maw) | No |
| `ranged_enemy` / `ranged enemy` | Spawns rail-spitter (Abyssal) | No |
| `exploder_enemy` / `exploder enemy` | Spawns blight-husk (Volatile) | No |
| `ammo_box` / `ammo box` | Refills revolver (6 rounds) | No |
| `health_pickup` / `health pickup` | Restores 25 HP (max 100) | No |
| `level_exit` / `level exit` | Completes level on touch | **Yes** (one per level) |
| `level_prop` / `level prop` | Places 3D prop/light | No |
| `target` | Legacy practice target | No (dev only) |

---

## Level Prop System

Add a `"prop"` object to any `level_prop` marker element:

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

### Available Prop IDs (15 Total)

| ID | Category | Solid? | Light? | Notes |
|----|----------|--------|--------|-------|
| `caged_ceiling_pendant` | Light (ceiling) | ❌ | ✅ | Amber bulb, pendulum sway |
| `industrial_flood_bar` | Light (ceiling) | ❌ | ✅ | Cyan tubes, fluorescent stutter |
| `wall_torch_sconce` | Light (wall) | ❌ | ✅ | Crimson flame, rising embers |
| `sacrificial_floor_brazier` | Light (floor) | ✅ | ✅ | Fire bowl, ember particles, **blocks movement** |
| `portable_tripod_worklight` | Light (floor) | ✅ | ✅ | Halogen flood, **blocks movement** |
| `volatile_plasma_canister` | Hazard (small) | ✅ | ❌ | **Shootable** - explodes into shrapnel on hit! |
| `skull_cairn_totem` | Clutter (small) | ❌ | ❌ | Decorative bone pile |
| `rusted_ammo_crate` | Cover (small) | ✅ | ❌ | Stackable crate |
| `chained_stone_coffin` | Cover (medium) | ✅ | ❌ | Heavy sarcophagus |
| `corroded_pipe_cluster` | Wall detail (medium) | ✅ | ❌ | Pipe manifold with valve |
| `barbed_iron_barricade` | Cover (medium) | ✅ | ❌ | Angled trench shield |
| `sacrificial_blood_altar` | Centerpiece (med-large) | ✅ | ❌ | Runic basin dais |
| `broken_catacomb_pillar` | Architecture (large) | ✅ | ❌ | 3.4m column, full LOS blocker |
| `abyssal_obelisk_monolith` | Landmark (large) | ✅ | ❌ | 4.1m spire, pulsing runes |
| `iron_archway_gate` | Architecture (large) | ✅* | ❌ | 3.8m arch - **center gap walkable!** |

* `iron_archway_gate` has **two side-pillar colliders** only - players/enemies walk through the center.

### Light Props Provide Dynamic Point Lights
The 5 light props automatically emit dynamic point lights (up to 8 total, shared with exploder/tracer lights). Priority: exploder/tracer lights first, then nearest props to player.

---

## Level Geometry Rules

- **Coordinates**: Blockbench is Y-up, 1 unit = 1 meter
- **Marker placement**: Put marker cube's **bottom-center** at intended floor position
- **Collision geometry**: Keep axis-aligned; rotated elements are decorative only
- **Prop bounds**: Marker's bounds center = model origin; position ceiling/wall fixtures accordingly
- **Materials**: Use Blockbench color indices (0-7) mapped to PBR materials in `assets/textures/world/materials.json`
- **Face textures/UVs**: Take precedence over world-aligned UVs when assigned in Blockbench

---

## Export

Save as `.bbmodel` in `assets/levels/` with name like `level2.bbmodel` to appear in level selector.

---

## Test Validation (`tests/test_level1.py`)

Run to validate your level:
- All markers reachable from spawn
- Marker counts match plan
- No markers buried in geometry
- Solid light props don't block route
- Spawn and exit exist

```bash
python -m unittest tests.test_level1 -v
```

---

## Material Palette (Blockbench Color Index → PBR Material)

| Index | Material | Albedo | Normal | Roughness | Tile (m) | Emission |
|-------|----------|--------|--------|-----------|----------|----------|
| 0 | Concrete | concrete_albedo | concrete_normal | concrete_roughness | 1.0 | 0 |
| 1 | Metal (default) | metal_albedo | metal_normal | metal_roughness | 1.0 | 0 |
| 2 | Hazard Red | hazard_albedo | hazard_normal | hazard_roughness | 1.0 | 0 |
| 3 | Floor Tile | floor_tile_albedo | floor_tile_normal | floor_tile_roughness | 1.0 | 0 |
| 4 | Ceiling | ceiling_albedo | ceiling_normal | ceiling_roughness | 1.0 | 0 |
| 5 | Flesh | ember_albedo | ember_normal | ember_roughness | 1.0 | 0 |
| 6 | Bone/Trim | bone_trim_albedo | bone_trim_normal | bone_trim_roughness | 1.0 | 0 |
| 7 | Emissive | ember_albedo | ember_normal | ember_roughness | 1.0 | 1.0 |

Regenerate starter textures:
```bash
python tools/generate_world_textures.py
```

---

## Enemy Stats (for reference when placing)

| Type | Health | Body Damage | Speed | Attack Range | Special |
|------|--------|-------------|-------|--------------|---------|
| Melee | 75 | 25 | 6.5 | 2.1m | Lunge bite |
| Ranged | 100 | 18* | 4.2 | 15m | Telegraph → projectile |
| Exploder | 50 | 55 (AoE) | 8.2 | 2.5m | Detonates, 4.2m radius (player), 7.5m radius (enemies), 3× damage to other enemies |

* Ranged projectiles deal 18 damage, but enemy melee attack is separate.

**Headshots**: 4× damage multiplier (100 dmg) = instant kill on all types.

**Ammo refund**: Hitting a living enemy refunds the chamber; world hits consume ammo.

**Enemy Physics** (new):
- All enemies affected by gravity (fall when spawned in air)
- Enemies collide with world geometry, props, and each other (no overlapping)
- Enemies step up onto ledges ≤ 0.5m when grounded
- Ranged enemies respect prop collision when repositioning
- Exploder projectiles collide with props

**Exploder Chain Reactions**:
- Exploder blast deals **3× damage to other enemies** (165 dmg vs 55 to player)
- **Enemy damage radius: 7.5m** (larger than player's 4.2m) - enemies further away still take heavy damage
- Nearby melee/ranged enemies will die from a close explosion
- Enemies at edge of blast radius take heavy damage

**Performance Optimizations** (automatic):
- **Distance-based AI culling**: Enemies >40m from player run only gravity (no AI, no LOS)
- **Simplified AI at 25m+**: Distant enemies skip LOS checks and separation, just chase directly
- **Frustum culling**: Enemies, props, and pickups outside the view frustum are not rendered
- Works correctly with FOV changes (dash/slide FOV zoom updates frustum automatically)

---

## Audio Assets (replace placeholders in `assets/audio/`)

```
music.wav       shoot.wav       wall_hit.wav
hit.wav         headshot.wav    empty.wav
explosion.wav   pickup.wav      death.wav
```

---

## Commands

| Action | Command |
|--------|---------|
| Run game | `python main.py` |
| Run tests | `python -m unittest discover -s tests -v` |
| Test level 1 only | `python -m unittest tests.test_level1 -v` |
| Regen world textures | `python tools/generate_world_textures.py` |
| Regen placeholder audio | `python tools/generate_placeholders.py` |

---

---

## 3D Revolver Viewmodel (`src/game/revolver_viewmodel_3d.py`)

The game now uses a fully articulated 3D first-person revolver with 5-finger hand instead of 2D sprites.

### Features
- **10-node hierarchy**: Forearm → HandPalm → {Thumb, TriggerFinger, GripFingers, GunFrame} → {CraneYoke→Cylinder, Hammer, MuzzleFlash}
- **6 animations**: idle, fire, dry_fire, inspect_short_1 (Ocelot spin), inspect_short_2 (Coin-toss flip), inspect_long (Cylinder whip + Tornado flourish)
- **Walk/sprint bob & tilt blending** automatic based on player speed
- **Procedural 64x64 texture atlas**: Gunmetal, emissive sights/flash, leather/armor hand, walnut grip & brass cartridges

### Key Bindings (Updated)

| Key | Action |
|-----|--------|
| `R` | **Random inspect animation** (cycles through short_1, short_2, long) — interruptible by shooting! |
| `T` | **Reset level** (was R) |
| `LMB` | Fire — interrupts inspect animations, triggers fire/dry_fire |
| `M` | Main menu (when dead/complete) |
| `N` | Next level (when complete) |

### Integration
- HUD automatically uses 3D viewmodel when `proj_matrix` is passed to `draw()`
- Falls back to 2D sprites if 3D renderer unavailable
- `RevolverViewModel3D.update(dt, player_move_speed)` called each frame
- `trigger_fire(has_ammo)` called on LMB press
- `trigger_inspect("cycle")` called on R key press

---

## Version History

| Date | Change |
|------|--------|
| 2026-12-02 | Initial reference created |
| 2026-12-02 | Added enemy gravity, collision, separation; increased exploder enemy damage; fixed first-click firing; fixed ranged enemy/prop collision |
| 2026-12-02 | Increased exploder enemy damage radius to 7.5m; added distance-based AI culling (40m/25m); added frustum culling for enemies/props/pickups |
| 2026-12-02 | Added 3D Revolver Viewmodel with 6 animations; R=inspect (interruptible), T=reset level; fixed cylinder & hand palm |