"""4-Room Endless Arcade Mode built on assets/levels/arcade.bbmodel.

Features:
- Parses all 4 rooms, 12 enemy spawners, 12 animated enemy blast doors
  (auto-adding the 12th door in Room 4), 4 animated bi-parting room vault
  doors, 45 ground prop slots, and conditional Room 1 spawn wall.
- 4 Player Tactical Posts (4.8m x 2.0m, 1.08m waist-high front cover) allowing
  left/right + diagonal strafe dodging and ducking behind cover, locking on
  entry and unlocking after Wave 5.
- 1/2/3-piece ground prop clustering that sinks into the floor after each wave,
  deletes, and rises back up with a fresh layout for the next wave.
- Per-room dark moody lighting driven by 3D light props.
- 2D BFS flow-field enemy navigation + fair LOS-seeking ranged AI.
- Hardware-agnostic ArcadeInputState + serial line parser for Arduino Nano gun.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import random

import glm

from src.game.arcade.arcade_nav import ArcadeNavGrid
from src.game.world.level_props_3d import LevelProp3D
from src.game.world.level_layout import BoxSpec, VisualStyle


ARCADE_BBMODEL_PATH = Path("assets/levels/arcade.bbmodel")
ARCADE_DARK_STYLE = VisualStyle(
    name="Arcade Moody",
    fog_color=(0.014, 0.012, 0.018),
    fog_density=0.026,
    ambient_color=(0.025, 0.024, 0.032),
    light_color=(0.14, 0.13, 0.15),
    light_direction=(-0.3, 1.0, 0.4),
)


@dataclass
class ArcadeInputState:
    """Hardware-agnostic input state (mouse/keyboard today, Arduino gun tomorrow)."""

    move_x: float = 0.0
    move_y: float = 0.0
    aim_x: float = 0.5
    aim_y: float = 0.5
    trigger_pressed: bool = False
    duck_held: bool = False
    recenter_pressed: bool = False


def parse_serial_gun_line(line: str) -> ArcadeInputState | None:
    """Parse an Arduino Nano serial line: 'GUN <aim_x> <aim_y> <trig> <duck> [mx] [my]'."""
    parts = line.strip().split()
    if len(parts) < 5 or parts[0].upper() != "GUN":
        return None
    try:
        ax = max(0.0, min(1.0, float(parts[1])))
        ay = max(0.0, min(1.0, float(parts[2])))
        trig = int(parts[3]) != 0
        duck = int(parts[4]) != 0
        mx = float(parts[5]) if len(parts) >= 6 else 0.0
        my = float(parts[6]) if len(parts) >= 7 else 0.0
    except (ValueError, IndexError):
        return None
    return ArcadeInputState(
        move_x=mx,
        move_y=my,
        aim_x=ax,
        aim_y=ay,
        trigger_pressed=trig,
        duck_held=duck,
    )


def screen_reticle_ray(
    aim_x: float,
    aim_y: float,
    projection: glm.mat4,
    view: glm.mat4,
    camera_pos: glm.vec3,
) -> tuple[glm.vec3, glm.vec3]:
    """Unproject normalized screen coords (0..1, top-left origin) into a world ray."""
    ndc_x = max(-1.0, min(1.0, aim_x * 2.0 - 1.0))
    ndc_y = max(-1.0, min(1.0, 1.0 - aim_y * 2.0))
    inv_vp = glm.inverse(projection * view)
    near_clip = inv_vp * glm.vec4(ndc_x, ndc_y, -1.0, 1.0)
    far_clip = inv_vp * glm.vec4(ndc_x, ndc_y, 1.0, 1.0)
    if abs(near_clip.w) > 1e-6:
        near_world = glm.vec3(near_clip.x, near_clip.y, near_clip.z) / near_clip.w
    else:
        near_world = glm.vec3(camera_pos)
    if abs(far_clip.w) > 1e-6:
        far_world = glm.vec3(far_clip.x, far_clip.y, far_clip.z) / far_clip.w
    else:
        far_world = near_world + glm.vec3(0.0, 0.0, 1.0)
    direction = far_world - near_world
    if glm.length(direction) > 1e-6:
        direction = glm.normalize(direction)
    else:
        direction = glm.vec3(0.0, 0.0, 1.0)
    return glm.vec3(camera_pos), direction


@dataclass
class ArcadeEnemyDoor:
    """2.0m x 3.0m x 1.0m animated vertical blast shutter guarding a spawn alcove."""

    room_index: int
    center: glm.vec3
    size: glm.vec3
    spawner_pos: glm.vec3
    open_t: float = 0.0
    target_open: float = 0.0
    open_elapsed: float = 0.0
    spawned_enemies: list = field(default_factory=list)

    @property
    def is_along_z(self) -> bool:
        """True if the doorway opening spans along Z (thin along X)."""
        return float(self.size.z) > float(self.size.x)

    def open_for_wave(self) -> None:
        self.target_open = 1.0
        self.open_elapsed = 0.0

    def update(
        self,
        dt: float,
        arena_bounds: tuple[float, float, float, float] | None = None,
    ) -> None:
        # Hold door open at least 2.5s AND until every alive enemy from this alcove
        # has physically crossed into the room's inner arena!
        if self.target_open > 0.5:
            self.open_elapsed += dt
            if self.open_elapsed >= 2.5:
                still_in_alcove = False
                for enemy in self.spawned_enemies:
                    if getattr(enemy, "is_dead", False) or enemy.health <= 0.0:
                        continue
                    ex, ez = float(enemy.position.x), float(enemy.position.z)
                    if arena_bounds is not None:
                        ax0, ax1, az0, az1 = arena_bounds
                        in_room = (ax0 <= ex <= ax1) and (az0 <= ez <= az1)
                        if not in_room:
                            still_in_alcove = True
                            break
                    else:
                        if math.hypot(ex - float(self.center.x), ez - float(self.center.z)) < 2.2:
                            still_in_alcove = True
                            break
                if not still_in_alcove:
                    self.target_open = 0.0
                    self.spawned_enemies.clear()
        else:
            self.open_elapsed = 0.0

        speed = 4.0 if self.target_open > self.open_t else 3.6
        if self.open_t < self.target_open:
            self.open_t = min(self.target_open, self.open_t + speed * dt)
        elif self.open_t > self.target_open:
            self.open_t = max(self.target_open, self.open_t - speed * dt)

    def collision_box(self) -> tuple[glm.vec3, glm.vec3, glm.vec3] | None:
        if self.open_t >= 0.72:
            return None
        return (glm.vec3(self.center), glm.vec3(self.size), glm.vec3(0.3, 0.28, 0.3))


@dataclass
class ArcadeRoomDoor:
    """4.0m x 2.5m x 2.0m twin bi-parting armored vault bulkhead between rooms."""

    room_index: int
    center: glm.vec3
    size: glm.vec3
    open_t: float = 0.0
    target_open: float = 0.0

    def update(self, dt: float) -> None:
        speed = 1.8 if self.target_open > self.open_t else 3.2
        if self.open_t < self.target_open:
            self.open_t = min(self.target_open, self.open_t + speed * dt)
        elif self.open_t > self.target_open:
            self.open_t = max(self.target_open, self.open_t - speed * dt)

    def collision_box(self) -> tuple[glm.vec3, glm.vec3, glm.vec3] | None:
        if self.open_t >= 0.75:
            return None
        return (glm.vec3(self.center), glm.vec3(self.size), glm.vec3(0.28, 0.26, 0.3))


@dataclass
class ArcadePlayerPost:
    """4.8m wide x 2.0m deep tactical cover post at the entrance of each room."""

    room_index: int
    center: glm.vec3  # Floor center (y = 0)
    width: float = 4.8
    depth: float = 2.0
    cover_height: float = 1.08
    locked: bool = False
    completed: bool = False
    lock_anim: float = 0.0  # 0 = retracted, 1 = raised rear barrier
    side_anim: float = 1.0  # 1 = raised side barriers, 0 = sunk into floor on room clear

    def contains_xz(self, x: float, z: float, margin: float = 0.15) -> bool:
        return (
            abs(x - float(self.center.x)) <= self.width * 0.5 - margin
            and abs(z - float(self.center.z)) <= self.depth * 0.5 - margin
        )

    def clamp_player_xz(self, x: float, z: float) -> tuple[float, float]:
        """Clamp player inside the Post while allowing full left/right & diagonal movement."""
        hw = self.width * 0.5 - 0.42
        hd = self.depth * 0.5 - 0.36
        cx = float(self.center.x)
        cz = float(self.center.z)
        return (
            max(cx - hw, min(cx + hw, x)),
            max(cz - hd, min(cz + hd, z)),
        )

    def update(self, dt: float) -> None:
        target = 1.0 if self.locked else 0.0
        rate = 5.5 * dt
        if self.lock_anim < target:
            self.lock_anim = min(target, self.lock_anim + rate)
        elif self.lock_anim > target:
            self.lock_anim = max(target, self.lock_anim - rate)
        # Side exit barriers smoothly sink into the floor once the room is cleared
        side_target = 0.0 if self.completed else 1.0
        side_rate = 3.2 * dt
        if self.side_anim < side_target:
            self.side_anim = min(side_target, self.side_anim + side_rate)
        elif self.side_anim > side_target:
            self.side_anim = max(side_target, self.side_anim - side_rate)

    def front_cover_box(self) -> tuple[glm.vec3, glm.vec3, glm.vec3]:
        """Solid waist-high front cover wall that blocks low projectiles & enemies."""
        cx = float(self.center.x)
        cz = float(self.center.z) + self.depth * 0.5 - 0.14
        return (
            glm.vec3(cx, self.cover_height * 0.5, cz),
            glm.vec3(self.width - 0.16, self.cover_height, 0.32),
            glm.vec3(0.32, 0.30, 0.32),
        )


@dataclass
class ArcadeRoomData:
    """All geometry markers, lighting, post, doors, and prop slots for one Arcade room."""

    room_index: int
    name: str
    z_min: float
    z_max: float
    x_min: float
    x_max: float
    arena_bounds: tuple[float, float, float, float]
    post: ArcadePlayerPost
    end_door: ArcadeRoomDoor
    enemy_doors: list[ArcadeEnemyDoor] = field(default_factory=list)
    prop_slots: list[glm.vec3] = field(default_factory=list)
    light_specs: list[tuple[str, glm.vec3, float]] = field(default_factory=list)
    ambient_tint: tuple[float, float, float] = (1.0, 0.68, 0.32)
    active_props: list[LevelProp3D] = field(default_factory=list)


# Per-room exact Post positions (Post 1 moved back to Z=-7.0 to match Posts 2-4!)
_ROOM_DEFINITIONS = (
    # (name, z_min, z_max, x_min, x_max, post_x, post_z, light_color, inner_arena_bounds)
    ("ROOM 1: AMBER FOUNDRY", -24.0, 19.5, -16.0, 16.0, 0.0, -7.0, (1.0, 0.65, 0.26), (-7.2, 7.2, -7.5, 17.2)),
    ("ROOM 2: CRIMSON SLAUGHTER", 19.5, 73.5, -24.0, 12.0, -4.0, 35.0, (0.98, 0.22, 0.18), (-15.2, 3.2, 34.5, 71.2)),
    ("ROOM 3: COLD STEEL VAULT", 73.5, 121.5, -18.0, 12.0, -4.0, 89.0, (0.28, 0.82, 0.98), (-13.2, 3.2, 88.5, 119.2)),
    ("ROOM 4: HELLFIRE CORE", 121.5, 174.5, -28.0, 8.0, -11.0, 137.0, (1.0, 0.38, 0.14), (-18.2, -3.8, 136.5, 167.2)),
)


def _elem_bbox(elem: dict) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    ox, oy, oz = elem.get("origin", [0.0, 0.0, 0.0])
    verts = list(elem.get("vertices", {}).values())
    xs = [ox + v[0] for v in verts]
    ys = [oy + v[1] for v in verts]
    zs = [oz + v[2] for v in verts]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def load_arcade_course(
    path: Path = ARCADE_BBMODEL_PATH,
    include_spawn_wall: bool = True,
) -> tuple[list[BoxSpec], list[ArcadeRoomData], glm.vec3]:
    """Parse arcade.bbmodel into structural World boxes + 4 structured ArcadeRoomData."""
    data = json.loads(path.read_text(encoding="utf-8"))
    elems = data.get("elements", [])

    boxes: list[BoxSpec] = []
    raw_end_doors: dict[int, tuple[glm.vec3, glm.vec3]] = {}
    raw_enemy_doors: list[tuple[glm.vec3, glm.vec3]] = []
    raw_spawners: list[glm.vec3] = []
    raw_prop_slots: list[glm.vec3] = []

    for e in elems:
        name = str(e.get("name", "")).strip().lower()
        mn, mx = _elem_bbox(e)
        sx = max(0.05, mx[0] - mn[0])
        sy = max(0.05, mx[1] - mn[1])
        sz = max(0.05, mx[2] - mn[2])
        center = glm.vec3(
            0.5 * (mn[0] + mx[0]),
            0.5 * (mn[1] + mx[1]),
            0.5 * (mn[2] + mx[2]),
        )
        size = glm.vec3(sx, sy, sz)

        def _room_tex_set(z_val: float) -> str:
            if z_val < 19.5:
                return "floor1"
            if z_val < 73.5:
                return "floor2"
            if z_val < 121.5:
                return "floor3"
            if z_val < 170.0:
                return "floor4"
            return "floor1"  # Seamless Room 4 -> Room 5 corridor matches Room 1!

        if name == "floor":
            # Split the master floor into 4 distinct per-room textured slabs + seamless exit hallway
            for r_tex, z0_s, z1_s in (
                ("floor1", -24.0, 19.5),
                ("floor2", 19.5, 73.5),
                ("floor3", 73.5, 121.5),
                ("floor4", 121.5, 170.0),
                ("floor1", 170.0, 188.0),
            ):
                boxes.append(BoxSpec(
                    glm.vec3(-5.0, -0.5, 0.5 * (z0_s + z1_s)),
                    glm.vec3(50.0, 1.0, z1_s - z0_s),
                    1,
                    f"{r_tex}:floor",
                ))
        elif name == "ceiling":
            for r_tex, z0_s, z1_s in (
                ("floor1", -24.0, 19.5),
                ("floor2", 19.5, 73.5),
                ("floor3", 73.5, 121.5),
                ("floor4", 121.5, 170.0),
                ("floor1", 170.0, 188.0),
            ):
                boxes.append(BoxSpec(
                    glm.vec3(-5.0, 4.5, 0.5 * (z0_s + z1_s)),
                    glm.vec3(50.0, 1.0, z1_s - z0_s),
                    2,
                    f"{r_tex}:ceiling",
                ))
        elif name == "spawn wall":
            if include_spawn_wall:
                boxes.append(BoxSpec(center, size, 0, "floor1:wall"))
        elif name == "mesh":
            boxes.append(BoxSpec(center, size, 0, f"{_room_tex_set(float(center.z))}:wall"))
        elif name.startswith("room") and name.endswith("enddoor"):
            digits = "".join(ch for ch in name if ch.isdigit())
            r_idx = max(0, min(3, int(digits) - 1)) if digits else 0
            raw_end_doors[r_idx] = (center, size)
        elif name == "enemy door":
            raw_enemy_doors.append((center, size))
        elif name == "enemy spawner":
            raw_spawners.append(glm.vec3(center.x, 0.0, center.z))
        elif name == "ground prop":
            raw_prop_slots.append(glm.vec3(center.x, 0.0, center.z))

    # Append seamless Room 4 -> Room 5 corridor walls (shifted by dx=-6, dz=+194 from Room 1 entry)
    # so walking through room4enddoor flows invisibly into Room 5 (Room 1 layout) with zero teleport pop!
    boxes.append(BoxSpec(glm.vec3(-9.0, 2.0, 178.0), glm.vec3(2.0, 4.0, 16.0), 0, "floor1:wall"))
    boxes.append(BoxSpec(glm.vec3(-3.0, 2.0, 178.0), glm.vec3(2.0, 4.0, 16.0), 0, "floor1:wall"))

    # Auto-add the missing 12th Enemy Spawner Door in Room 4 (alcove opening at X=-3, Z=167)
    has_r4_right_door = any(
        abs(float(c.x) - (-3.0)) < 1.5 and abs(float(c.z) - 167.0) < 2.0
        for c, _ in raw_enemy_doors
    )
    if not has_r4_right_door:
        raw_enemy_doors.append((glm.vec3(-3.0, 1.5, 167.0), glm.vec3(1.0, 3.0, 2.0)))

    # Build the 4 rooms
    rooms: list[ArcadeRoomData] = []
    for r_idx, (r_name, z0, z1, x0, x1, px, pz, tint, arena_bounds) in enumerate(_ROOM_DEFINITIONS):
        ed_center, ed_size = raw_end_doors.get(
            r_idx, (glm.vec3(px, 1.25, z1 - 0.5), glm.vec3(4.0, 2.5, 2.0))
        )
        post = ArcadePlayerPost(room_index=r_idx, center=glm.vec3(px, 0.0, pz))
        end_door = ArcadeRoomDoor(room_index=r_idx, center=ed_center, size=ed_size)

        # Pair each enemy door in this room with its true nearest spawner across the map
        room_edoors: list[ArcadeEnemyDoor] = []
        for dc, ds in raw_enemy_doors:
            if not (z0 <= float(dc.z) < z1):
                continue
            if raw_spawners:
                nearest_sp = min(
                    raw_spawners,
                    key=lambda s: math.hypot(float(s.x - dc.x), float(s.z - dc.z)),
                )
            else:
                nearest_sp = glm.vec3(dc.x, 0.0, dc.z)
            room_edoors.append(
                ArcadeEnemyDoor(
                    room_index=r_idx,
                    center=dc,
                    size=ds,
                    spawner_pos=nearest_sp,
                )
            )

        room_slots = [p for p in raw_prop_slots if z0 <= float(p.z) < z1]

        # Per-room visible ceiling lamps, wall directional spotlights, sconces & hallway lights
        if r_idx == 0:
            lights = [
                # Entry hallway ceiling lamp
                ("caged_ceiling_pendant", glm.vec3(0.0, 4.0, -15.0), 0.0),
                # Room 1 overhead hanging lamps
                ("caged_ceiling_pendant", glm.vec3(0.0, 4.0, -4.0), 0.0),
                ("caged_ceiling_pendant", glm.vec3(0.0, 4.0, 5.5), 0.0),
                ("caged_ceiling_pendant", glm.vec3(-1.5, 4.0, 14.5), 0.0),
                # Directional wall spotlights mounted flush on left (-8) & right (+8) walls
                ("wall_directional_lamp", glm.vec3(-7.95, 2.85, 1.0), 270.0),
                ("wall_directional_lamp", glm.vec3(7.95, 2.85, 3.0), 90.0),
                ("wall_directional_lamp", glm.vec3(-7.95, 2.85, 14.0), 270.0),
                # Wall torch sconces & corner brazier
                ("wall_torch_sconce", glm.vec3(7.95, 2.25, 15.0), 90.0),
                ("sacrificial_floor_brazier", glm.vec3(6.2, 0.0, 15.5), 0.0),
            ]
        elif r_idx == 1:
            lights = [
                # Connecting hallway ceiling light
                ("industrial_flood_bar", glm.vec3(-4.0, 4.0, 26.5), 0.0),
                # Room 2 ceiling lamps
                ("caged_ceiling_pendant", glm.vec3(-5.0, 4.0, 40.0), 0.0),
                ("caged_ceiling_pendant", glm.vec3(-5.0, 4.0, 53.0), 0.0),
                ("caged_ceiling_pendant", glm.vec3(-5.0, 4.0, 66.0), 0.0),
                # Wall directional lamps & sconces on left (-16) & right (+4) walls
                ("wall_directional_lamp", glm.vec3(-15.95, 2.85, 44.0), 270.0),
                ("wall_directional_lamp", glm.vec3(3.95, 2.85, 41.0), 90.0),
                ("wall_directional_lamp", glm.vec3(-15.95, 2.85, 66.0), 270.0),
                ("wall_torch_sconce", glm.vec3(3.95, 2.25, 57.0), 90.0),
                ("sacrificial_floor_brazier", glm.vec3(1.5, 0.0, 68.5), 0.0),
            ]
        elif r_idx == 2:
            lights = [
                # Connecting hallway ceiling flood bar
                ("industrial_flood_bar", glm.vec3(-4.0, 4.0, 80.5), 0.0),
                # Room 3 ceiling industrial flood bars
                ("industrial_flood_bar", glm.vec3(-5.0, 4.0, 94.0), 0.0),
                ("industrial_flood_bar", glm.vec3(-5.0, 4.0, 106.0), 0.0),
                ("industrial_flood_bar", glm.vec3(-7.0, 4.0, 116.0), 0.0),
                # Wall directional spotlights on left (-14) & right (+4) walls
                ("wall_directional_lamp", glm.vec3(-13.95, 2.85, 96.0), 270.0),
                ("wall_directional_lamp", glm.vec3(3.95, 2.85, 95.0), 90.0),
                ("wall_directional_lamp", glm.vec3(-13.95, 2.85, 112.0), 270.0),
                ("portable_tripod_worklight", glm.vec3(-11.8, 0.0, 104.0), 45.0),
            ]
        else:
            lights = [
                # Connecting hallway ceiling lamp
                ("caged_ceiling_pendant", glm.vec3(-11.0, 4.0, 128.0), 0.0),
                # Room 4 ceiling lamps
                ("caged_ceiling_pendant", glm.vec3(-11.0, 4.0, 143.0), 0.0),
                ("caged_ceiling_pendant", glm.vec3(-11.0, 4.0, 155.0), 0.0),
                ("caged_ceiling_pendant", glm.vec3(-10.0, 4.0, 165.0), 0.0),
                # Wall directional spotlights & sconces on left (-19) & right (-3) walls
                ("wall_directional_lamp", glm.vec3(-18.95, 2.85, 145.0), 270.0),
                ("wall_directional_lamp", glm.vec3(-3.05, 2.85, 146.0), 90.0),
                ("wall_torch_sconce", glm.vec3(-18.95, 2.25, 163.0), 270.0),
                ("sacrificial_floor_brazier", glm.vec3(-16.5, 0.0, 144.0), 0.0),
                ("sacrificial_floor_brazier", glm.vec3(-5.0, 0.0, 154.0), 0.0),
                # Seamless exit hallway lamp matching Room 1 entry lamp at (0, 4, -15)
                ("caged_ceiling_pendant", glm.vec3(-6.0, 4.0, 179.0), 0.0),
            ]

        rooms.append(
            ArcadeRoomData(
                room_index=r_idx,
                name=r_name,
                z_min=z0,
                z_max=z1,
                x_min=x0,
                x_max=x1,
                arena_bounds=arena_bounds,
                post=post,
                end_door=end_door,
                enemy_doors=room_edoors,
                prop_slots=room_slots,
                light_specs=lights,
                ambient_tint=tint,
            )
        )

    spawn_pos = glm.vec3(0.0, 0.0, -18.0)
    return boxes, rooms, spawn_pos


def build_clustered_room_props(
    room: ArcadeRoomData,
    rng: random.Random,
    initial_y: float = 0.0,
) -> list[LevelProp3D]:
    """Generate a varied 1/2/3-piece clustered ground prop layout for a wave."""
    props: list[LevelProp3D] = []
    if not room.prop_slots:
        return props

    # Activate 45%-65% of the room's prop slots so sightlines stay dynamic & clean
    slot_pool = list(room.prop_slots)
    rng.shuffle(slot_pool)
    active_count = max(3, int(round(len(slot_pool) * rng.uniform(0.45, 0.65))))
    chosen = slot_pool[:active_count]

    cluster_types = (
        "cargo_cluster",
        "drum_cluster",
        "ammo_cluster",
        "sandbag",
        "barricade",
        "pillar",
        "canister_pair",
    )

    for slot in chosen:
        cx, cz = float(slot.x), float(slot.z)
        yaw = float(rng.choice((0, 90, 180, 270)))
        ctype = rng.choice(cluster_types)

        if ctype == "cargo_cluster":
            n = rng.choice((1, 2, 2, 3))
            if n == 1:
                props.append(LevelProp3D("industrial_cargo_crate", (cx, initial_y, cz), yaw, 1.0))
            elif n == 2:
                props.append(LevelProp3D("industrial_cargo_crate", (cx - 0.50, initial_y, cz), yaw, 0.94))
                props.append(LevelProp3D("industrial_cargo_crate", (cx + 0.50, initial_y, cz + 0.08), yaw + 12.0, 0.94))
            else:
                props.append(LevelProp3D("industrial_cargo_crate", (cx - 0.50, initial_y, cz), yaw, 0.92))
                props.append(LevelProp3D("industrial_cargo_crate", (cx + 0.50, initial_y, cz + 0.05), yaw, 0.92))
                props.append(LevelProp3D("industrial_cargo_crate", (cx, initial_y + 0.88, cz), yaw + 15.0, 0.84))

        elif ctype == "drum_cluster":
            n = rng.choice((1, 2, 3, 3))
            offsets = [(0.0, 0.0)] if n == 1 else (
                [(-0.36, -0.10), (0.36, 0.14)] if n == 2
                else [(-0.38, -0.22), (0.38, -0.16), (0.0, 0.42)]
            )
            for idx_d, (ox, oz) in enumerate(offsets):
                pid = "volatile_plasma_canister" if (idx_d == 0 and rng.random() < 0.35) else "steel_oil_drum"
                props.append(LevelProp3D(pid, (cx + ox, initial_y, cz + oz), yaw, 1.0))

        elif ctype == "ammo_cluster":
            n = rng.choice((1, 2))
            if n == 1:
                props.append(LevelProp3D("rusted_ammo_crate", (cx, initial_y, cz), yaw, 1.0))
            else:
                props.append(LevelProp3D("rusted_ammo_crate", (cx - 0.52, initial_y, cz), yaw, 0.95))
                props.append(LevelProp3D("rusted_ammo_crate", (cx + 0.52, initial_y, cz + 0.10), yaw + 90.0, 0.95))

        elif ctype == "sandbag":
            props.append(LevelProp3D("sandbag_cover_wall", (cx, initial_y, cz), yaw, 1.0))

        elif ctype == "barricade":
            props.append(LevelProp3D("barbed_iron_barricade", (cx, initial_y, cz), yaw, 1.0))

        elif ctype == "pillar":
            props.append(LevelProp3D("broken_catacomb_pillar", (cx, initial_y, cz), yaw, 0.90))

        else:  # canister_pair
            props.append(LevelProp3D("volatile_plasma_canister", (cx - 0.34, initial_y, cz), yaw, 1.0))
            if rng.random() < 0.65:
                props.append(LevelProp3D("steel_oil_drum", (cx + 0.36, initial_y, cz + 0.12), yaw, 1.0))

    return props


class ArcadeModeController:
    """Drives the 4-room endless Arcade course, posts, doors, prop shifts, and 5-wave loop."""

    WAVES_PER_ROOM = 5
    EYE_HEIGHT_STAND = 1.65
    EYE_HEIGHT_DUCK = 0.86
    COVER_RELOAD_TIME = 0.55
    PROP_SINK_DURATION = 0.65
    PROP_RISE_DURATION = 0.65
    WAVE_COUNTDOWN_DURATION = 2.6

    def __init__(
        self,
        rooms: list[ArcadeRoomData],
        seed: int = 1,
        loop_count: int = 1,
    ) -> None:
        self.rooms = rooms
        self.rng = random.Random(seed)
        self.loop_count = loop_count

        self.current_room_idx = 0
        self.wave_number = 0  # 1..5 while active inside a room
        self.state = "explore"  # explore | countdown | combat | prop_sink | prop_rise | room_clear
        self.state_timer = 0.0

        self.aim_x = 0.5
        self.aim_y = 0.5
        self.duck_blend = 0.0

        self.score = 0
        self.combo = 1
        self.best_combo = 1
        self.kills = 0
        self.headshots = 0
        self.headshot_ammo_progress = 0
        self.headshot_bonus_flash = 0.0
        self.shots_fired = 0
        self.shots_hit = 0

        # ULTRAKILL-style live style rank system
        self.style_points = 0.0
        self.peak_style_points = 0.0
        self.style_feed: list[tuple[str, float, tuple[int, int, int]]] = []
        self._time_since_kill = 99.0
        self._rapid_kill_count = 0

        self.banner_text = "ENTER THE POST"
        self.banner_subtext = self.rooms[0].name
        self.banner_timer = 2.6
        self.reload_flash_timer = 0.0

        # Pre-generate Wave 1 ground props for ALL 4 rooms so Wave 1 is standing when you walk in!
        for room in self.rooms:
            room.active_props = build_clustered_room_props(room, self.rng, initial_y=0.0)
            for prop in room.active_props:
                prop._base_y = float(prop.position.y)

        self.nav_grid: ArcadeNavGrid | None = None

    @property
    def current_room(self) -> ArcadeRoomData:
        return self.rooms[min(self.current_room_idx, len(self.rooms) - 1)]

    @property
    def display_room_number(self) -> int:
        """Endless room number: 1, 2, 3, 4, 5, 6, ..."""
        return (self.loop_count - 1) * len(self.rooms) + self.current_room_idx + 1

    def enemy_speed_scales(self) -> tuple[float, float, float]:
        """Per-room progressive speed scales (melee, exploder, ranged).

        Room 1 starts approachable (0.56 / 0.68 / 0.65), reaches the original
        full speeds at Room 4 (0.95 / 1.055 / 0.905), and keeps climbing smoothly.
        """
        step = max(0, self.display_room_number - 1)
        melee = min(1.45, 0.56 + step * 0.13)
        exploder = min(1.60, 0.68 + step * 0.125)
        ranged = min(1.35, 0.65 + step * 0.085)
        return (melee, exploder, ranged)

    def ranged_bullet_speed(self) -> float:
        """Per-room ranged projectile speed: R1=10, R2=12, R3=14 (default), R4=16, R5=18..."""
        step = max(0, self.display_room_number - 1)
        return min(26.0, 10.0 + step * 2.0)

    def ranged_miss_chance(self) -> float:
        """Per-room ranged enemy miss chance: 30% in Room 1, decreasing 5% per room (min 5%)."""
        step = max(0, self.display_room_number - 1)
        return max(0.05, 0.30 - 0.05 * float(step))

    @property
    def is_locked_in_post(self) -> bool:
        return self.current_room.post.locked

    @property
    def is_ducked(self) -> bool:
        return self.duck_blend >= 0.60

    @property
    def is_finished(self) -> bool:
        return False  # Endless 4-room loop until player dies or quits

    def apply_post_aim_parallax(self, camera) -> None:
        """Face down the room (+Z, yaw=90) with subtle light-gun parallax from (aim_x, aim_y)."""
        yaw_pan = (self.aim_x - 0.5) * 26.0
        pitch_pan = (0.5 - self.aim_y) * 16.0 - self.duck_blend * 8.0
        camera.yaw = 90.0 + yaw_pan
        camera.pitch = max(-35.0, min(35.0, pitch_pan))
        camera.update_vectors()

    def get_active_door_boxes(self) -> list[tuple[glm.vec3, glm.vec3, glm.vec3]]:
        """Return solid AABBs for all currently closed enemy doors, room doors, and Post covers."""
        boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]] = []
        for room in self.rooms:
            eb = room.end_door.collision_box()
            if eb is not None:
                boxes.append(eb)
            for ed in room.enemy_doors:
                db = ed.collision_box()
                if db is not None:
                    boxes.append(db)
            boxes.append(room.post.front_cover_box())
        return boxes

    def get_all_ground_props(self) -> list[LevelProp3D]:
        out: list[LevelProp3D] = []
        for room in self.rooms:
            out.extend(room.active_props)
        return out

    def rebuild_room_nav_grid(
        self,
        world_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]],
        prop_renderer,
    ) -> ArcadeNavGrid:
        """Build fast 2D BFS flow field for the active room toward its Player Post."""
        room = self.current_room
        # Exclude closed enemy doors so paths flow straight through alcove mouths!
        solid = list(world_boxes)
        for prop in room.active_props:
            if getattr(prop, "destroyed", False):
                continue
            for p_min, p_max in prop.get_world_aabbs(prop_renderer):
                pos = (p_min + p_max) * 0.5
                scl = p_max - p_min
                solid.append((pos, scl, glm.vec3(0.5)))

        goal = glm.vec3(
            float(room.post.center.x),
            0.0,
            float(room.post.center.z) + room.post.depth * 0.5 + 1.15,
        )
        min_x = min([room.x_min] + [float(ed.spawner_pos.x) for ed in room.enemy_doors]) - 3.0
        max_x = max([room.x_max] + [float(ed.spawner_pos.x) for ed in room.enemy_doors]) + 3.0
        min_z = min([room.z_min] + [float(ed.spawner_pos.z) for ed in room.enemy_doors]) - 3.0
        max_z = max([room.z_max] + [float(ed.spawner_pos.z) for ed in room.enemy_doors]) + 3.0
        self.nav_grid = ArcadeNavGrid(
            min_x,
            max_x,
            min_z,
            max_z,
            solid,
            goal,
        )
        return self.nav_grid

    STYLE_TIERS = (
        (0.0,    "D",   "DESTRUCTIVE", (130, 182, 232)),
        (100.0,  "C",   "CHAOTIC",     ( 92, 234, 134)),
        (240.0,  "B",   "BRUTAL",      (255, 212,  74)),
        (420.0,  "A",   "ANARCHIC",    (255, 138,  48)),
        (650.0,  "S",   "SUPREME",     (255,  58,  64)),
        (950.0,  "SS",  "SSADISTIC",   (255,  54, 138)),
        (1350.0, "SSS", "6SHOOTER",    (255, 224,  72)),
    )

    def _add_style(self, amount: float, tag: str | None = None, color: tuple[int, int, int] = (255, 220, 120)) -> None:
        self.style_points = max(0.0, min(1700.0, self.style_points + float(amount)))
        if self.style_points > self.peak_style_points:
            self.peak_style_points = self.style_points
        if tag:
            self.style_feed.insert(0, (tag, 2.2, color))
            if len(self.style_feed) > 3:
                self.style_feed = self.style_feed[:3]

    def style_rank_info(self, points: float | None = None) -> tuple[str, str, float, tuple[int, int, int]]:
        """Return (grade, title, progress_0_to_1, rgb_255) for current or given style points."""
        pts = self.style_points if points is None else float(points)
        idx = 0
        for i, (thresh, _, _, _) in enumerate(self.STYLE_TIERS):
            if pts >= thresh:
                idx = i
        thresh, grade, title, col = self.STYLE_TIERS[idx]
        if idx + 1 < len(self.STYLE_TIERS):
            nxt = self.STYLE_TIERS[idx + 1][0]
            prog = max(0.0, min(1.0, (pts - thresh) / max(1.0, nxt - thresh)))
        else:
            prog = max(0.0, min(1.0, (pts - thresh) / 350.0))
        return (grade, title, prog, col)

    def peak_style_grade(self) -> tuple[str, str, tuple[int, int, int]]:
        grade, title, _, col = self.style_rank_info(self.peak_style_points)
        return (grade, title, col)

    def register_shot(
        self,
        hit: bool,
        killed: bool,
        headshot: bool,
        current_ammo: int,
        max_ammo: int,
    ) -> bool:
        """Update score, combo, and ULTRAKILL-style rank meter."""
        self.shots_fired += 1
        if not hit:
            self.combo = 1
            return False

        self.shots_hit += 1
        if headshot:
            self.headshots += 1
            self._add_style(75.0, "+HEADSHOT", (255, 92, 86))

        if killed:
            self.kills += 1
            self.score += (300 if headshot else 150) * self.combo
            self.combo = min(8, self.combo + 1)
            self.best_combo = max(self.best_combo, self.combo)
            if self._time_since_kill <= 2.3:
                self._rapid_kill_count += 1
                if self._rapid_kill_count >= 3:
                    self._add_style(105.0, "+MULTIKILL", (255, 214, 72))
                elif self._rapid_kill_count == 2:
                    self._add_style(75.0, "+DOUBLE KILL", (255, 178, 72))
                else:
                    self._add_style(60.0, "+QUICKDRAW", (110, 238, 255))
            else:
                self._rapid_kill_count = 1
                self._add_style(55.0, None if headshot else "+KILL", (238, 232, 218))
            self._time_since_kill = 0.0
        else:
            self.score += (100 if headshot else 50) * self.combo
            if not headshot:
                self._add_style(18.0)
        return False

    def register_damage(self) -> None:
        self.combo = 1
        self._add_style(-95.0)

    def plan_wave_spawns(self) -> list[tuple[ArcadeEnemyDoor, str, glm.vec3]]:
        """Plan enemy spawns tucked inside the active room's L-shaped alcoves."""
        room = self.current_room
        doors = room.enemy_doors
        if not doors:
            return []
        # Scale smoothly across waves 1..5 and loops 1+
        total_enemies = min(14, 3 + self.wave_number + (self.loop_count - 1) * 2)
        spawns: list[tuple[ArcadeEnemyDoor, str, glm.vec3]] = []
        for i in range(total_enemies):
            door = doors[i % len(doors)]
            jitter = glm.vec3(
                self.rng.uniform(-0.45, 0.45),
                0.0,
                self.rng.uniform(-0.45, 0.45),
            )
            # Place enemies 35% of the way from spawner toward the door inside the alcove
            # so all 3 alcoves pour out together as one cohesive wave (no mini-wave trickle!)
            mid_pos = door.spawner_pos + (glm.vec3(door.center.x, 0.0, door.center.z) - door.spawner_pos) * 0.35 + jitter
            pos = (
                self.nav_grid.nearest_open_world_pos(mid_pos)
                if self.nav_grid is not None
                else mid_pos
            )
            roll = self.rng.random()
            if self.wave_number >= 3 and roll < 0.20:
                kind = "exploder"
            elif roll < 0.58:
                kind = "ranged"
            else:
                kind = "melee"
            spawns.append((door, kind, pos))
        return spawns

    def update(
        self,
        dt: float,
        player_pos: glm.vec3,
        duck_held: bool,
        alive_enemy_count: int,
        current_ammo: int,
    ) -> dict[str, bool]:
        """Advance doors, posts, ducking, prop floor-sink/rise, and wave state."""
        events = {
            "spawn_wave": False,
            "wave_clear": False,
            "rebuild_props": False,
            "rebuild_nav": False,
            "loop_next": False,
            "room_unlocked": False,
        }

        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)
            if self.banner_timer <= 0.0 and self.state in ("explore", "combat"):
                self.banner_text = ""
                self.banner_subtext = ""
        if self.reload_flash_timer > 0.0:
            self.reload_flash_timer = max(0.0, self.reload_flash_timer - dt)
        if self.headshot_bonus_flash > 0.0:
            self.headshot_bonus_flash = max(0.0, self.headshot_bonus_flash - dt)
        self._time_since_kill += dt
        if self.style_feed:
            self.style_feed = [
                (tag, t - dt, col) for (tag, t, col) in self.style_feed if t - dt > 0.0
            ]
        # Decay style smoothly only during active combat so walking between rooms preserves rank
        if self.state == "combat" and self.style_points > 0.0:
            decay_rate = 18.0 + (self.style_points / 1350.0) * 34.0
            self.style_points = max(0.0, self.style_points - decay_rate * dt)

        # Update all doors & posts smoothly
        for room in self.rooms:
            room.post.update(dt)
            room.end_door.update(dt)
            for ed in room.enemy_doors:
                ed.update(dt, room.arena_bounds)

        # Smooth duck / cover animation (strictly for dodging projectiles, NO reload on duck)
        target_duck = 1.0 if (self.is_locked_in_post and duck_held) else 0.0
        self.duck_blend += (target_duck - self.duck_blend) * min(1.0, 12.0 * dt)

        # Check seamless loop wrap when walking past Room 4's exit door
        if float(player_pos.z) >= 174.5 and self.rooms[3].post.completed:
            events["loop_next"] = True
            return events

        # Detect stepping into any uncompleted room's Post!
        if self.state in ("explore", "room_clear"):
            for r_idx, room in enumerate(self.rooms):
                if not room.post.completed and room.post.contains_xz(
                    float(player_pos.x), float(player_pos.z)
                ):
                    self.current_room_idx = r_idx
                    room.post.locked = True
                    # Close the previous room's exit door behind the player!
                    if r_idx > 0:
                        self.rooms[r_idx - 1].end_door.target_open = 0.0
                    self.wave_number = 1
                    self.state = "countdown"
                    self.state_timer = 1.6
                    self.banner_text = f"WAVE 1 / {self.WAVES_PER_ROOM}"
                    self.banner_subtext = room.name
                    self.banner_timer = 1.6
                    events["rebuild_nav"] = True
                    return events
            return events

        # Wave 1..5 Countdown -> Open Enemy Spawner Doors & Spawn!
        if self.state == "countdown":
            self.state_timer -= dt
            secs = max(1, int(math.ceil(self.state_timer)))
            self.banner_text = f"WAVE {self.wave_number} / {self.WAVES_PER_ROOM}"
            self.banner_subtext = f"INCOMING IN {secs}..."
            self.banner_timer = 0.5
            if self.state_timer <= 0.0:
                self.state = "combat"
                self.banner_text = "ACTION!"
                self.banner_subtext = f"WAVE {self.wave_number} / {self.WAVES_PER_ROOM}"
                self.banner_timer = 0.85
                events["spawn_wave"] = True
            return events

        # Active Wave Combat
        if self.state == "combat":
            if alive_enemy_count <= 0:
                self.score += 400 * self.wave_number
                self._add_style(120.0, "+WAVE CLEAR", (112, 245, 162))
                # Close any still-open enemy doors
                for ed in self.current_room.enemy_doors:
                    ed.target_open = 0.0
                    ed.spawned_enemies.clear()

                if self.wave_number >= self.WAVES_PER_ROOM:
                    # Room Cleared! Unlock Post + Open Room Vault Door!
                    self.current_room.post.locked = False
                    self.current_room.post.completed = True
                    self.current_room.end_door.target_open = 1.0
                    self.state = "room_clear"
                    self.banner_text = "ROOM CLEARED!"
                    self.banner_subtext = "PROCEED TO NEXT ROOM"
                    self.banner_timer = 3.0
                    events["room_unlocked"] = True
                else:
                    # Start Prop Floor-Sink Animation before regenerating next wave layout!
                    self.wave_number += 1
                    self.state = "prop_sink"
                    self.state_timer = self.PROP_SINK_DURATION
                    self.banner_text = "WAVE CLEAR!"
                    self.banner_subtext = "SHIFTING ARENA..."
                    self.banner_timer = 1.6
                    events["wave_clear"] = True
            return events

        # Sink current ground props down into the floor, then delete & regenerate!
        if self.state == "prop_sink":
            self.state_timer -= dt
            t = 1.0 - max(0.0, self.state_timer / self.PROP_SINK_DURATION)
            y_offset = -2.2 * (t * t)
            for prop in self.current_room.active_props:
                base_y = getattr(prop, "_base_y", 0.0)
                prop.position.y = base_y + y_offset
            if self.state_timer <= 0.0:
                # Delete old ground props & generate fresh clustered layout underground
                self.current_room.active_props = build_clustered_room_props(
                    self.current_room, self.rng, initial_y=0.0
                )
                for prop in self.current_room.active_props:
                    prop._base_y = float(prop.position.y)
                    prop.position.y = prop._base_y - 2.2
                self.state = "prop_rise"
                self.state_timer = self.PROP_RISE_DURATION
                events["rebuild_props"] = True
            return events

        # Rise newly generated clustered ground props smoothly up out of the floor!
        if self.state == "prop_rise":
            self.state_timer -= dt
            t = 1.0 - max(0.0, self.state_timer / self.PROP_RISE_DURATION)
            smooth = 1.0 - (1.0 - t) ** 2
            y_offset = -2.2 * (1.0 - smooth)
            for prop in self.current_room.active_props:
                base_y = getattr(prop, "_base_y", 0.0)
                prop.position.y = base_y + y_offset
            if self.state_timer <= 0.0:
                for prop in self.current_room.active_props:
                    prop.position.y = getattr(prop, "_base_y", 0.0)
                self.state = "countdown"
                self.state_timer = self.WAVE_COUNTDOWN_DURATION
                events["rebuild_props"] = True
                events["rebuild_nav"] = True
            return events

        return events


def draw_arcade_structures(arcade: ArcadeModeController, shader, cube) -> None:
    """Render all animated Enemy Doors, Room Vault Doors, and Player Posts in 3D."""
    def _box(pos, scale, color, emissive=0.0):
        m = glm.translate(glm.mat4(1.0), glm.vec3(*pos))
        m = glm.scale(m, glm.vec3(*scale))
        shader.set_mat4("uModel", m)
        shader.set_vec3("uObjectColor", *color)
        shader.set_float("uEmissiveStrength", emissive)
        cube.draw()

    for room in arcade.rooms:
        # 1. Enemy Spawner Blast Doors (vertical sliding iron shutter)
        for ed in room.enemy_doors:
            cx, cy, cz = float(ed.center.x), float(ed.center.y), float(ed.center.z)
            along_z = ed.is_along_z
            lift = ed.open_t * 2.25
            shutter_h = max(0.28, 2.66 - lift)
            shutter_y = lift + shutter_h * 0.5
            beacon_col = (1.0, 0.72, 0.16) if ed.open_t > 0.2 else (0.95, 0.18, 0.14)
            if along_z:
                # Jambs along Z (-0.9, +0.9), thin along X
                _box((cx, 1.5, cz - 0.90), (0.94, 3.0, 0.20), (0.18, 0.16, 0.19))
                _box((cx, 1.5, cz + 0.90), (0.94, 3.0, 0.20), (0.18, 0.16, 0.19))
                _box((cx, 2.82, cz), (1.00, 0.36, 2.00), (0.15, 0.14, 0.17))
                _box((cx, 2.82, cz), (1.06, 0.14, 1.18), beacon_col, 1.45)
                _box((cx, shutter_y, cz), (0.30, shutter_h, 1.62), (0.28, 0.26, 0.28))
                if 1.15 + lift < 2.62:
                    _box((cx, 1.15 + lift, cz), (0.38, 0.16, 1.56), (0.76, 0.16, 0.12), 0.25)
            else:
                # Jambs along X (-0.9, +0.9), thin along Z
                _box((cx - 0.90, 1.5, cz), (0.20, 3.0, 0.94), (0.18, 0.16, 0.19))
                _box((cx + 0.90, 1.5, cz), (0.20, 3.0, 0.94), (0.18, 0.16, 0.19))
                _box((cx, 2.82, cz), (2.00, 0.36, 1.00), (0.15, 0.14, 0.17))
                _box((cx, 2.82, cz), (1.18, 0.14, 1.06), beacon_col, 1.45)
                _box((cx, shutter_y, cz), (1.62, shutter_h, 0.30), (0.28, 0.26, 0.28))
                if 1.15 + lift < 2.62:
                    _box((cx, 1.15 + lift, cz), (1.56, 0.16, 0.38), (0.76, 0.16, 0.12), 0.25)

        # 2. Room End Vault Door (4.0m x 2.5m x 2.0m twin bi-parting bulkhead)
        rd = room.end_door
        rx, rz = float(rd.center.x), float(rd.center.z)
        _box((rx - 1.82, 1.25, rz), (0.36, 2.50, 1.96), (0.16, 0.15, 0.18))
        _box((rx + 1.82, 1.25, rz), (0.36, 2.50, 1.96), (0.16, 0.15, 0.18))
        _box((rx, 2.34, rz), (4.00, 0.34, 2.00), (0.14, 0.13, 0.16))
        lamp_col = (0.18, 0.95, 0.45) if rd.open_t > 0.45 else (0.96, 0.16, 0.14)
        _box((rx, 2.34, rz), (1.42, 0.14, 2.08), lamp_col, 1.65)
        slide = rd.open_t * 1.45
        for side in (-1.0, 1.0):
            lx = rx + side * (0.83 + slide)
            lw = max(0.30, 1.62 - slide * 0.22)
            _box((lx, 1.08, rz), (lw, 2.14, 0.46), (0.25, 0.24, 0.27))
            _box((lx, 1.08, rz), (lw * 0.85, 0.24, 0.54), (0.68, 0.16, 0.13), 0.20)
            _box((lx - side * lw * 0.34, 1.08, rz), (0.20, 0.34, 0.62), (0.74, 0.58, 0.28))

        # 3. Player Tactical Post (4.8m x 2.0m firing trench + 1.08m waist-high cover)
        pt = room.post
        px, pz = float(pt.center.x), float(pt.center.z)
        _box((px, 0.04, pz), (4.80, 0.08, 2.00), (0.16, 0.17, 0.19))
        # Front waist-high cover wall (z = pz + 0.86)
        _box((px, 0.46, pz + 0.86), (4.64, 0.84, 0.30), (0.32, 0.30, 0.30))
        _box((px, 0.98, pz + 0.86), (4.76, 0.18, 0.36), (0.22, 0.23, 0.26))
        _box((px, 0.72, pz + 1.02), (4.40, 0.12, 0.04), (0.78, 0.56, 0.18), 0.35)
        # Armored corner stanchions & retractable side exit barriers
        _box((px - 2.30, 0.62, pz + 0.86), (0.28, 1.24, 0.38), (0.18, 0.18, 0.20))
        _box((px + 2.30, 0.62, pz + 0.86), (0.28, 1.24, 0.38), (0.18, 0.18, 0.20))
        if pt.side_anim > 0.02:
            side_h = 0.88 * pt.side_anim
            side_y = 0.08 + side_h * 0.5
            _box((px - 2.34, side_y, pz), (0.18, side_h, 1.76), (0.20, 0.20, 0.22))
            _box((px + 2.34, side_y, pz), (0.18, side_h, 1.76), (0.20, 0.20, 0.22))
        # High-visibility status light strips directly underneath BOTH side exit barriers
        if pt.completed:
            side_light_col = (0.18, 0.96, 0.46)  # Bright green = exits lowered / room cleared
        elif pt.locked:
            side_light_col = (0.96, 0.18, 0.14)  # Crimson = locked in combat
        else:
            side_light_col = (0.16, 0.86, 0.98)  # Cyan = step in to start room
        _box((px - 2.34, 0.09, pz), (0.26, 0.06, 1.78), side_light_col, 1.55)
        _box((px + 2.34, 0.09, pz), (0.26, 0.06, 1.78), side_light_col, 1.55)
        # Rear lock stanchions & animated lock rails
        _box((px - 2.30, 0.56, pz - 0.90), (0.24, 1.12, 0.24), (0.18, 0.17, 0.20))
        _box((px + 2.30, 0.56, pz - 0.90), (0.24, 1.12, 0.24), (0.18, 0.17, 0.20))
        if pt.lock_anim > 0.05:
            bar_y1 = 0.08 + 0.84 * pt.lock_anim
            bar_y2 = 0.08 + 0.38 * pt.lock_anim
            _box((px, bar_y1, pz - 0.90), (4.44, 0.09, 0.09), (0.95, 0.18, 0.14), 1.55)
            _box((px, bar_y2, pz - 0.90), (4.44, 0.09, 0.09), (0.95, 0.18, 0.14), 1.55)
        else:
            _box((px, 0.10, pz - 0.90), (4.44, 0.04, 0.12), side_light_col, 1.15)

    shader.set_float("uEmissiveStrength", 0.0)
