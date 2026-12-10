"""Deterministic, pure-Python procedural floor generation — corridor-first linear layout."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
import random

import glm

from src.game.world.level_layout import (
    BoxSpec,
    CorridorSpec,
    LevelLayout,
    PropSpec,
    RoomSpec,
    Theme,
)
from src.game.generation.themes import (
    FLOOR_THEMES,
    ENCOUNTER_WEIGHTS_BY_FLOOR,
    CORRIDOR_LENGTH_BY_FLOOR,
)
from src.game.generation.prop_catalog import (
    BARRIER_PROP_IDS,
    LIGHT_PROP_IDS,
    prop_footprint,
    prop_radius,
)
from src.game.generation.validator import validate_layout


_WALL_THICKNESS = 0.5
_FLOOR_THICKNESS = 1.0
_MASK_64 = 0xFFFFFFFFFFFFFFFF

# Corridor-first constants
CORRIDOR_WIDTH = 7.0  # Combat-ready width (>= 6m validated)
CORRIDOR_HEIGHT = 4.5

# Five axis-aligned spine templates. Every template starts at (0, 0) so the
# player always spawns in the same place, has exactly six rooms / five
# corridors, never branches, and never revisits a grid node. The shape is
# chosen deterministically per floor so different seeds do not all share the
# same U-shaped route.
SPINE_TEMPLATES: list[list[tuple[int, int]]] = [
    [(0, 0), (1, 0), (2, 0), (2, 1), (1, 1), (0, 1)],  # east / north / west
    [(0, 0), (0, 1), (1, 1), (1, 2), (2, 2), (3, 2)],  # stair-step north-east
    [(0, 0), (1, 0), (1, 1), (2, 1), (2, 2), (2, 3)],  # zigzag
    [(0, 0), (-1, 0), (-2, 0), (-2, 1), (-1, 1), (0, 1)],  # mirrored U
    [(0, 0), (1, 0), (2, 0), (2, -1), (1, -1), (1, -2)],  # hook south
]

# Encounter type definitions (replaces archetypes)
ENCOUNTER_SPECS: dict[str, dict] = {
    "spawn_airlock": {
        "size": (6.0, 6.0, 4.0),
        "enemy_weights": {},
        "guaranteed_pickups": [],
    },
    "exit_airlock": {
        "size": (6.0, 6.0, 4.0),
        "enemy_weights": {},
        "guaranteed_pickups": [],
    },
    "arena": {
        "size": (16.0, 16.0, 6.0),
        "enemy_weights": {"melee": 0.5, "ranged": 0.3, "exploder": 0.2},
        "guaranteed_pickups": ["health", "ammo"],
    },
    "cover_hall": {
        "size": (14.0, 10.0, 5.0),
        "enemy_weights": {"melee": 0.3, "ranged": 0.5, "exploder": 0.2},
        "guaranteed_pickups": ["ammo"],
    },
    "vertical_gauntlet": {
        "size": (12.0, 12.0, 8.0),
        "enemy_weights": {"melee": 0.4, "ranged": 0.3, "exploder": 0.3},
        "guaranteed_pickups": ["health"],
    },
    "hazard_crossing": {
        "size": (14.0, 14.0, 5.0),
        "enemy_weights": {"melee": 0.2, "ranged": 0.6, "exploder": 0.2},
        "guaranteed_pickups": ["health", "ammo"],
    },
    "flank_arena": {
        "size": (14.0, 14.0, 6.0),
        "enemy_weights": {"melee": 0.4, "ranged": 0.2, "exploder": 0.4},
        "guaranteed_pickups": ["ammo"],
    },
    "ammo_cache": {
        "size": (10.0, 10.0, 4.0),
        "enemy_weights": {"melee": 0.6, "ranged": 0.2, "exploder": 0.2},
        "guaranteed_pickups": ["ammo", "ammo"],
    },
}

# Visual barrier props per theme for one-way entries
BARRIER_PROPS_BY_THEME: dict[str, str] = {
    "cinder-foundry": "barbed_iron_barricade",
    "drowned-works": "corroded_pipe_cluster",
    "ivory-ossuary": "chained_stone_coffin",
    "plasma-vault": "volatile_plasma_canister",
    "blood-cathedral": "sacrificial_blood_altar",
    "abyssal-core": "skull_cairn_totem",
}

# Cover props per theme
COVER_PROPS_BY_THEME: dict[str, tuple[str, ...]] = {
    "cinder-foundry": ("rusted_ammo_crate", "barbed_iron_barricade", "corroded_pipe_cluster"),
    "drowned-works": ("corroded_pipe_cluster", "volatile_plasma_canister", "chained_stone_coffin"),
    "ivory-ossuary": ("skull_cairn_totem", "chained_stone_coffin", "sacrificial_blood_altar"),
    "plasma-vault": ("volatile_plasma_canister", "rusted_ammo_crate", "corroded_pipe_cluster"),
    "blood-cathedral": ("sacrificial_blood_altar", "skull_cairn_totem", "chained_stone_coffin"),
    "abyssal-core": ("volatile_plasma_canister", "skull_cairn_totem", "rusted_ammo_crate"),
}

# Light props per theme
LIGHT_PROPS_BY_THEME: dict[str, tuple[str, ...]] = {
    "cinder-foundry": ("portable_tripod_worklight", "industrial_flood_bar", "caged_ceiling_pendant"),
    "drowned-works": ("industrial_flood_bar", "caged_ceiling_pendant", "portable_tripod_worklight"),
    "ivory-ossuary": ("wall_torch_sconce", "sacrificial_floor_brazier", "caged_ceiling_pendant"),
    "plasma-vault": ("industrial_flood_bar", "portable_tripod_worklight", "caged_ceiling_pendant"),
    "blood-cathedral": ("sacrificial_floor_brazier", "wall_torch_sconce", "caged_ceiling_pendant"),
    "abyssal-core": ("sacrificial_floor_brazier", "industrial_flood_bar", "wall_torch_sconce"),
}


@dataclass
class _Room:
    room_id: int
    grid: tuple[int, int]
    center_x: float
    center_z: float
    width: float
    depth: float
    height: float
    encounter_type: str
    tags: tuple[str, ...] = ()
    doors: dict[str, float] = field(default_factory=dict)
    entry_corridor_id: int | None = None
    exit_corridor_id: int | None = None
    one_way_entry: bool = False

    @property
    def center(self) -> glm.vec3:
        return glm.vec3(self.center_x, 0.0, self.center_z)

    def as_spec(self) -> RoomSpec:
        return RoomSpec(
            room_id=self.room_id,
            center=self.center,
            size=glm.vec3(self.width, self.height, self.depth),
            archetype=self.encounter_type,
            tags=self.tags,
            encounter_type=self.encounter_type,
            entry_corridor_id=self.entry_corridor_id,
            exit_corridor_id=self.exit_corridor_id,
            one_way_entry=self.one_way_entry,
        )


@dataclass
class _Corridor:
    corridor_id: int
    start: glm.vec3
    end: glm.vec3
    width: float
    height: float
    cover_props: list[PropSpec] = field(default_factory=list)
    light_props: list[PropSpec] = field(default_factory=list)
    patrol_spawns: list[glm.vec3] = field(default_factory=list)


def _attempt_seed(
    seed: int,
    floor_index: int,
    floor_count: int,
    attempt: int,
    theme: Theme,
) -> int:
    theme_salt = sum(
        (index + 1) * ord(character)
        for index, character in enumerate(theme.theme_id)
    )
    return (
        (seed & _MASK_64)
        ^ ((floor_index * 0x9E3779B97F4A7C15) & _MASK_64)
        ^ ((floor_count * 0xD1B54A32D192ED03) & _MASK_64)
        ^ ((attempt * 0x94D049BB133111EB) & _MASK_64)
        ^ ((theme_salt * 0xBF58476D1CE4E5B9) & _MASK_64)
    )


def _add_box(
    boxes: list[BoxSpec],
    position: tuple[float, float, float],
    scale: tuple[float, float, float],
    material: int,
    texture_slot: str = "wall",
) -> None:
    boxes.append(
        BoxSpec(
            glm.vec3(*position),
            glm.vec3(*scale),
            material,
            texture_slot,
        )
    )


def _add_standard_floor(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    for sign_x in (-1.0, 1.0):
        for sign_z in (-1.0, 1.0):
            _add_box(
                boxes,
                (
                    room.center_x + sign_x * room.width * 0.25,
                    -_FLOOR_THICKNESS * 0.5,
                    room.center_z + sign_z * room.depth * 0.25,
                ),
                (
                    room.width * 0.5,
                    _FLOOR_THICKNESS,
                    room.depth * 0.5,
                ),
                rng.choice(theme.floor_materials),
                "floor",
            )


def _add_wall(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
    side: str,
) -> None:
    """Build one wall, splitting it around an optional three-metre-high door."""
    is_horizontal = side in ("north", "south")
    door_width = room.doors.get(side)
    if is_horizontal:
        span_min = room.center_x - room.width * 0.5
        span_max = room.center_x + room.width * 0.5
        opening_center = room.center_x
        fixed = room.center_z + (
            room.depth * 0.5 if side == "north" else -room.depth * 0.5
        )
    else:
        span_min = room.center_z - room.depth * 0.5
        span_max = room.center_z + room.depth * 0.5
        opening_center = room.center_z
        fixed = room.center_x + (
            room.width * 0.5 if side == "east" else -room.width * 0.5
        )

    def add_segment(
        start: float,
        end: float,
        bottom: float,
        top: float,
        mat: int,
        texture_slot: str = "wall",
    ) -> None:
        length = end - start
        if length <= 0.01 or top - bottom <= 0.01:
            return
        variable_center = (start + end) * 0.5
        if is_horizontal:
            position = (variable_center, (bottom + top) * 0.5, fixed)
            scale = (length, top - bottom, _WALL_THICKNESS)
        else:
            position = (fixed, (bottom + top) * 0.5, variable_center)
            scale = (_WALL_THICKNESS, top - bottom, length)
        _add_box(boxes, position, scale, mat, texture_slot)

    wall_material = rng.choice(theme.wall_materials)
    if door_width is None:
        add_segment(span_min, span_max, 0.0, room.height, wall_material)
        return
    opening_min = opening_center - door_width * 0.5
    opening_max = opening_center + door_width * 0.5
    add_segment(span_min, opening_min, 0.0, room.height, wall_material)
    add_segment(opening_max, span_max, 0.0, room.height, wall_material)
    add_segment(
        opening_min,
        opening_max,
        3.0,
        room.height,
        rng.choice(theme.accent_materials),
        "door",
    )


def _add_catwalk_ring(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    """Add a one-metre-high ring with half-metre inner and outer steps."""
    material = rng.choice(theme.accent_materials)
    step_material = rng.choice(theme.floor_materials)
    north_south_span = room.depth - 6.0
    for sign in (-1.0, 1.0):
        _add_box(
            boxes,
            (
                room.center_x,
                0.5,
                room.center_z + sign * (room.depth * 0.5 - 2.0),
            ),
            (room.width, 1.0, 2.0),
            material,
            "trim",
        )
        _add_box(
            boxes,
            (
                room.center_x,
                0.25,
                room.center_z + sign * (room.depth * 0.5 - 0.5),
            ),
            (room.width, 0.5, 1.0),
            step_material,
            "floor",
        )
        _add_box(
            boxes,
            (
                room.center_x,
                0.25,
                room.center_z + sign * (room.depth * 0.5 - 3.5),
            ),
            (room.width, 0.5, 1.0),
            step_material,
            "floor",
        )
        _add_box(
            boxes,
            (
                room.center_x + sign * (room.width * 0.5 - 2.0),
                0.5,
                room.center_z,
            ),
            (2.0, 1.0, north_south_span),
            material,
            "trim",
        )
        _add_box(
            boxes,
            (
                room.center_x + sign * (room.width * 0.5 - 0.5),
                0.25,
                room.center_z,
            ),
            (1.0, 0.5, room.depth - 2.0),
            step_material,
            "floor",
        )
        _add_box(
            boxes,
            (
                room.center_x + sign * (room.width * 0.5 - 3.5),
                0.25,
                room.center_z,
            ),
            (1.0, 0.5, north_south_span),
            step_material,
            "floor",
        )


def _add_pit_bridge(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    # Bridge width must accommodate corridor width (7m) for navigation
    bridge_width = 7.0
    quadrant_width = (room.width - bridge_width) * 0.5
    quadrant_depth = (room.depth - bridge_width) * 0.5
    floor_mat = rng.choice(theme.floor_materials)
    accent_mat = rng.choice(theme.accent_materials)
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            _add_box(
                boxes,
                (
                    room.center_x + sx * (bridge_width * 0.5 + quadrant_width * 0.5),
                    -1.5,
                    room.center_z + sz * (bridge_width * 0.5 + quadrant_depth * 0.5),
                ),
                (quadrant_width, 1.0, quadrant_depth),
                floor_mat,
                "floor",
            )
    _add_box(
        boxes,
        (room.center_x, -0.5, room.center_z),
        (room.width, 1.0, bridge_width),
        accent_mat,
        "trim",
    )
    for sz in (-1.0, 1.0):
        _add_box(
            boxes,
            (
                room.center_x,
                -0.5,
                room.center_z + sz * (bridge_width * 0.5 + quadrant_depth * 0.5),
            ),
            (bridge_width, 1.0, quadrant_depth),
            accent_mat,
            "trim",
        )


def _add_split_level(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    """Raise the north half to one metre, with half-steps at both edges."""
    platform_depth = room.depth * 0.5 - 2.0
    accent = rng.choice(theme.accent_materials)
    step_mat = rng.choice(theme.floor_materials)
    _add_box(
        boxes,
        (
            room.center_x,
            0.5,
            room.center_z + 1.0 + platform_depth * 0.5,
        ),
        (room.width, 1.0, platform_depth),
        accent,
        "trim",
    )
    _add_box(
        boxes,
        (room.center_x, 0.25, room.center_z + 0.5),
        (room.width, 0.5, 1.0),
        step_mat,
        "floor",
    )
    _add_box(
        boxes,
        (
            room.center_x,
            0.25,
            room.center_z + room.depth * 0.5 - 0.5,
        ),
        (room.width, 0.5, 1.0),
        step_mat,
        "floor",
    )


def _add_archetype_geometry(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    accent = rng.choice(theme.accent_materials)
    if room.encounter_type == "arena":
        for sign_x in (-1.0, 1.0):
            for sign_z in (-1.0, 1.0):
                _add_box(
                    boxes,
                    (
                        room.center_x + sign_x * (room.width * 0.5 - 2.5),
                        2.0,
                        room.center_z + sign_z * (room.depth * 0.5 - 2.5),
                    ),
                    (1.2, 4.0, 1.2),
                    accent,
                    "pillar",
                )
    elif room.encounter_type == "cover_hall":
        # Crates placed further from center to avoid doorway zones (7m wide centered)
        # Doorway at center ± 3.5. Crate half-width 0.75. Keep crate center ≤ center ± 4.25.
        # Use offset 5.0 from center (room half-width 7, so 2m from wall)
        crate_offset_x = room.width * 0.5 - 5.0
        crate_offset_z = room.depth * 0.5 - 5.0
        crate_size = 1.5
        crate_height = 1.2
        for sign_x in (-1.0, 1.0):
            for sign_z in (-1.0, 1.0):
                _add_box(
                    boxes,
                    (
                        room.center_x + sign_x * crate_offset_x,
                        crate_height * 0.5,
                        room.center_z + sign_z * crate_offset_z,
                    ),
                    (crate_size, crate_height, crate_size),
                    accent,
                    "trim",
                )
    elif room.encounter_type == "vertical_gauntlet":
        _add_catwalk_ring(room, boxes, rng, theme)
    elif room.encounter_type == "hazard_crossing":
        _add_pit_bridge(room, boxes, rng, theme)
    elif room.encounter_type == "flank_arena":
        _add_split_level(room, boxes, rng, theme)
    elif room.encounter_type == "ammo_cache":
        for sign_x in (-1.0, 1.0):
            for sign_z in (-1.0, 1.0):
                for crate_index in range(2):
                    size = rng.choice((1.2, 1.5, 1.8))
                    height = rng.choice((0.8, 1.2, 1.6))
                    _add_box(
                        boxes,
                        (
                            room.center_x + sign_x * (room.width * 0.5 - 2.5) + crate_index * 1.2 * sign_x,
                            height * 0.5,
                            room.center_z + sign_z * (room.depth * 0.5 - 2.5),
                        ),
                        (size, height, size),
                        accent,
                        "trim",
                    )


def _build_room_geometry(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    if room.encounter_type in ("hazard_crossing",):  # pit_and_bridge renamed to hazard_crossing
        _add_pit_bridge(room, boxes, rng, theme)
    else:
        _add_standard_floor(room, boxes, rng, theme)
    _add_box(
        boxes,
        (room.center_x, room.height + 0.25, room.center_z),
        (room.width, 0.5, room.depth),
        rng.choice(theme.ceiling_materials),
        "ceiling",
    )
    for side in ("north", "south", "east", "west"):
        _add_wall(room, boxes, rng, theme, side)
    _add_archetype_geometry(room, boxes, rng, theme)


def _build_corridor(
    first: _Room,
    second: _Room,
    width: float,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
    reserved: list[glm.vec3] | None = None,
    corridor_length: float = 0.0,
    corridor_height: float | None = None,
) -> tuple[list[PropSpec], list[PropSpec], list[glm.vec3]]:
    """Build corridor geometry and return (cover props, light props, patrols).

    Side walls run the full edge-to-edge length of the corridor and sit just
    outside the door opening. Trimming them back (the previous behaviour) left
    a two-metre hole at every room mouth that the player could walk through.
    """
    height = corridor_height if corridor_height is not None else min(
        CORRIDOR_HEIGHT, first.height, second.height
    )
    wall_offset = width * 0.5 + _WALL_THICKNESS * 0.5
    wall_material = rng.choice(theme.wall_materials)
    floor_material = rng.choice(theme.floor_materials)
    ceiling_material = rng.choice(theme.ceiling_materials)
    accent_material = rng.choice(theme.accent_materials)

    # Determine corridor direction and length
    if first.grid[1] == second.grid[1]:
        left, right = sorted((first, second), key=lambda room: room.center_x)
        start_x = left.center_x + left.width * 0.5
        end_x = right.center_x - right.width * 0.5
        length = end_x - start_x
        center_z = left.center_z
        is_horizontal = True
    else:
        near, far = sorted((first, second), key=lambda room: room.center_z)
        start_z = near.center_z + near.depth * 0.5
        end_z = far.center_z - far.depth * 0.5
        length = end_z - start_z
        center_x = near.center_x
        is_horizontal = False

    if length < 0.01:
        return [], [], []

    # Use precomputed corridor_length if provided (should match length)
    actual_length = corridor_length if corridor_length > 0 else length

    # Adaptive segment length: target ~8-10 boxes per corridor (2-3 segments)
    # For longer corridors, use larger segments to keep box count in budget
    if actual_length <= 20:
        SEGMENT_LENGTH = 4.0
    elif actual_length <= 40:
        SEGMENT_LENGTH = 6.0
    else:
        SEGMENT_LENGTH = 8.0
    num_segments = max(1, int(math.ceil(actual_length / SEGMENT_LENGTH)))
    # Cap at 3 segments per corridor to control box count
    num_segments = min(num_segments, 3)
    seg_length = actual_length / num_segments

    cover_props: list[PropSpec] = []
    light_props: list[PropSpec] = []
    patrol_spawns: list[glm.vec3] = []

    if reserved is None:
        reserved = []

    def _reserved_add(pos: glm.vec3) -> None:
        reserved.append(pos)

    def _check_clear(pos: glm.vec3, min_sep: float = 1.5) -> bool:
        return all(math.dist(tuple(pos), tuple(r)) >= min_sep for r in reserved)

    if is_horizontal:
        for seg in range(num_segments):
            seg_start = start_x + seg_length * seg
            seg_end = start_x + seg_length * (seg + 1)
            seg_center_x = (seg_start + seg_end) * 0.5

            # Floor segment
            _add_box(boxes, (seg_center_x, -0.5, center_z), (seg_length, 1.0, width), floor_material, "floor")
            # Ceiling segment
            _add_box(boxes, (seg_center_x, height + 0.25, center_z), (seg_length, 0.5, width), ceiling_material, "ceiling")
            # Wall segments cover the full corridor; the inner face is flush
            # with the door jamb so there is no corner gap.
            wall_seg_length = seg_end - seg_start
            wall_seg_center = (seg_start + seg_end) * 0.5
            for sign in (-1.0, 1.0):
                _add_box(boxes, (wall_seg_center, height * 0.5, center_z + sign * wall_offset),
                         (wall_seg_length, height, _WALL_THICKNESS), wall_material, "wall")

            # Support pillars at segment boundaries (not at the very ends)
            if seg < num_segments - 1:
                pillar_x = seg_end
                # Protrude 0.07m proud of the 0.5m corridor wall to prevent coplanar Z-fighting
                _add_box(boxes, (pillar_x, height * 0.5, center_z + wall_offset),
                         (0.5, height - 0.02, 0.64), accent_material, "pillar")
                _add_box(boxes, (pillar_x, height * 0.5, center_z - wall_offset),
                         (0.5, height - 0.02, 0.64), accent_material, "pillar")

        # Add cover props (2-3 per corridor), keeping each footprint inside
        # the corridor instead of letting it clip through a wall.
        cover_count = rng.randint(2, 3)
        cover_prop_ids = COVER_PROPS_BY_THEME.get(theme.theme_id, ("rusted_ammo_crate",))
        for _ in range(cover_count):
            t = rng.uniform(0.2, 0.8)
            x = start_x + actual_length * t
            prop_id = rng.choice(cover_prop_ids)
            yaw = float(rng.randrange(4) * 90)
            half_x, half_z = prop_footprint(prop_id, yaw, 1.0)
            max_offset = max(0.0, width * 0.5 - half_z - 0.35)
            offset_z = rng.choice([-1.0, 1.0]) * max_offset
            pos = glm.vec3(x, 0.0, center_z + offset_z)
            separation = max(1.5, prop_radius(prop_id, yaw, 1.0) + 0.5)
            if (
                x - start_x > half_x + 0.5
                and end_x - x > half_x + 0.5
                and _check_clear(pos, separation)
            ):
                cover_props.append(PropSpec(prop_id, pos, yaw, 1.0))
                _reserved_add(pos)

        # Add light prop (guaranteed at least 1 per corridor if length > 8)
        if actual_length > 8.0:
            light_prop_ids = LIGHT_PROPS_BY_THEME.get(theme.theme_id, ("portable_tripod_worklight",))
            t = rng.uniform(0.3, 0.7)
            x = start_x + actual_length * t
            # Place light BELOW ceiling (height - 0.5), not inside it
            pos = glm.vec3(x, height - 0.5, center_z)
            if _check_clear(pos, 2.0):
                yaw = float(rng.choice((0, 90, 180, 270)))
                light_props.append(PropSpec(rng.choice(light_prop_ids), pos, yaw, 1.0))
                _reserved_add(pos)

        # Add patrol spawns (guaranteed at least 1 if corridor is long enough)
        if width >= 7.0 and actual_length > 10.0:
            patrol_count = rng.randint(1, 2)
            for _ in range(patrol_count):
                t = rng.uniform(0.25, 0.75)
                x = start_x + actual_length * t
                offset_z = rng.uniform(-width * 0.25, width * 0.25)
                pos = glm.vec3(x, 0.0, center_z + offset_z)
                if _check_clear(pos, 2.0):
                    patrol_spawns.append(pos)
                    _reserved_add(pos)

    else:
        for seg in range(num_segments):
            seg_start = start_z + seg_length * seg
            seg_end = start_z + seg_length * (seg + 1)
            seg_center_z = (seg_start + seg_end) * 0.5

            # Floor segment
            _add_box(boxes, (center_x, -0.5, seg_center_z), (width, 1.0, seg_length), floor_material, "floor")
            # Ceiling segment
            _add_box(boxes, (center_x, height + 0.25, seg_center_z), (width, 0.5, seg_length), ceiling_material, "ceiling")
            # Wall segments cover the full corridor; the inner face is flush
            # with the door jamb so there is no corner gap.
            wall_seg_length = seg_end - seg_start
            wall_seg_center = (seg_start + seg_end) * 0.5
            for sign in (-1.0, 1.0):
                _add_box(boxes, (center_x + sign * wall_offset, height * 0.5, wall_seg_center),
                         (_WALL_THICKNESS, height, wall_seg_length), wall_material, "wall")

            # Support pillars at segment boundaries
            if seg < num_segments - 1:
                pillar_z = seg_end
                # Protrude 0.07m proud of the 0.5m corridor wall to prevent coplanar Z-fighting
                _add_box(boxes, (center_x + wall_offset, height * 0.5, pillar_z),
                         (0.64, height - 0.02, 0.5), accent_material, "pillar")
                _add_box(boxes, (center_x - wall_offset, height * 0.5, pillar_z),
                         (0.64, height - 0.02, 0.5), accent_material, "pillar")

        # Add cover props (2-3 per corridor), keeping each footprint inside
        # the corridor instead of letting it clip through a wall.
        cover_count = rng.randint(2, 3)
        cover_prop_ids = COVER_PROPS_BY_THEME.get(theme.theme_id, ("rusted_ammo_crate",))
        for _ in range(cover_count):
            t = rng.uniform(0.2, 0.8)
            z = start_z + actual_length * t
            prop_id = rng.choice(cover_prop_ids)
            yaw = float(rng.randrange(4) * 90)
            half_x, half_z = prop_footprint(prop_id, yaw, 1.0)
            max_offset = max(0.0, width * 0.5 - half_x - 0.35)
            offset_x = rng.choice([-1.0, 1.0]) * max_offset
            pos = glm.vec3(center_x + offset_x, 0.0, z)
            separation = max(1.5, prop_radius(prop_id, yaw, 1.0) + 0.5)
            if (
                z - start_z > half_z + 0.5
                and end_z - z > half_z + 0.5
                and _check_clear(pos, separation)
            ):
                cover_props.append(PropSpec(prop_id, pos, yaw, 1.0))
                _reserved_add(pos)

        # Add light prop (guaranteed if length > 8)
        if actual_length > 8.0:
            light_prop_ids = LIGHT_PROPS_BY_THEME.get(theme.theme_id, ("portable_tripod_worklight",))
            t = rng.uniform(0.3, 0.7)
            z = start_z + actual_length * t
            pos = glm.vec3(center_x, height - 0.5, z)
            if _check_clear(pos, 2.0):
                yaw = float(rng.choice((0, 90, 180, 270)))
                light_props.append(PropSpec(rng.choice(light_prop_ids), pos, yaw, 1.0))
                _reserved_add(pos)

        # Add patrol spawns (guaranteed at least 1 if corridor is long enough)
        if width >= 7.0 and actual_length > 10.0:
            patrol_count = rng.randint(1, 2)
            for _ in range(patrol_count):
                t = rng.uniform(0.25, 0.75)
                z = start_z + actual_length * t
                offset_x = rng.uniform(-width * 0.25, width * 0.25)
                pos = glm.vec3(center_x + offset_x, 0.0, z)
                if _check_clear(pos, 2.0):
                    patrol_spawns.append(pos)
                    _reserved_add(pos)

    return cover_props, light_props, patrol_spawns


def _position_is_clear(boxes: list[BoxSpec], position: glm.vec3) -> bool:
    """Fast marker query used while placing entities on the base floor."""
    supported = False
    for box in boxes:
        half_x = box.scale.x * 0.5
        half_y = box.scale.y * 0.5
        half_z = box.scale.z * 0.5
        min_x = box.position.x - half_x
        max_x = box.position.x + half_x
        min_z = box.position.z - half_z
        max_z = box.position.z + half_z
        bottom = box.position.y - half_y
        top = box.position.y + half_y
        inside = (
            min_x - 1.0e-5 <= position.x <= max_x + 1.0e-5
            and min_z - 1.0e-5 <= position.z <= max_z + 1.0e-5
        )
        if inside and abs(top - position.y) <= 0.06:
            supported = True
        if top <= position.y + 0.06 or bottom >= position.y + 1.8:
            continue
        closest_x = max(min_x, min(position.x, max_x))
        closest_z = max(min_z, min(position.z, max_z))
        if (
            (position.x - closest_x) ** 2 + (position.z - closest_z) ** 2
            < 0.50 ** 2 - 1.0e-5
        ):
            return False
    return supported


def _far_from_markers(
    position: glm.vec3,
    markers: list[glm.vec3],
    minimum: float = 1.5,
) -> bool:
    return all(
        math.dist(tuple(position), tuple(marker)) >= minimum
        for marker in markers
    )


def _room_candidate_grid(room: _Room, inset: float = 1.5) -> list[glm.vec3]:
    """Generate candidate positions on a 2m grid inset from walls."""
    candidates = []
    min_x = room.center_x - room.width * 0.5 + inset
    max_x = room.center_x + room.width * 0.5 - inset
    min_z = room.center_z - room.depth * 0.5 + inset
    max_z = room.center_z + room.depth * 0.5 - inset
    x = min_x
    while x <= max_x + 0.01:
        z = min_z
        while z <= max_z + 0.01:
            candidates.append(glm.vec3(x, 0.0, z))
            z += 2.0
        x += 2.0
    return candidates


def _distance_to_door_mouths(room: _Room, position: glm.vec3) -> float:
    """Shortest XZ distance from a position to the centre of a room doorway."""
    distance = math.inf
    for side in room.doors:
        if side == "north":
            door = (room.center_x, room.center_z + room.depth * 0.5)
        elif side == "south":
            door = (room.center_x, room.center_z - room.depth * 0.5)
        elif side == "east":
            door = (room.center_x + room.width * 0.5, room.center_z)
        else:
            door = (room.center_x - room.width * 0.5, room.center_z)
        distance = min(
            distance,
            math.hypot(position.x - door[0], position.z - door[1]),
        )
    return distance


def _candidate_fits_room(
    room: _Room,
    position: glm.vec3,
    half_x: float,
    half_z: float,
    *,
    avoid_doors: bool,
) -> bool:
    if abs(position.x - room.center_x) + half_x > room.width * 0.5 - 0.30:
        return False
    if abs(position.z - room.center_z) + half_z > room.depth * 0.5 - 0.30:
        return False
    if avoid_doors and _distance_to_door_mouths(room, position) < max(half_x, half_z) + 1.0:
        return False
    return True


def _find_floor_marker(
    rooms: list[_Room],
    boxes: list[BoxSpec],
    reserved: list[glm.vec3],
    rng: random.Random,
    *,
    minimum_separation: float = 1.5,
    inset: float = 1.5,
    prop_id: str | None = None,
    yaw: float = 0.0,
    scale: float = 1.0,
    avoid_doors: bool = False,
) -> glm.vec3 | None:
    """Find a clear floor position across all rooms, trying smaller inset if needed."""
    half_x = half_z = 0.0
    if prop_id is not None:
        half_x, half_z = prop_footprint(prop_id, yaw, scale)
    for try_inset in [inset, 1.0, 0.5]:
        all_candidates: list[tuple[_Room, glm.vec3]] = []
        for room in rooms:
            candidates = _room_candidate_grid(room, try_inset)
            rng.shuffle(candidates)
            for pos in candidates:
                all_candidates.append((room, pos))
        rng.shuffle(all_candidates)
        for room, position in all_candidates:
            if not _candidate_fits_room(
                room,
                position,
                half_x,
                half_z,
                avoid_doors=avoid_doors,
            ):
                continue
            if not _position_is_clear(boxes, position):
                continue
            if not _far_from_markers(position, reserved, minimum_separation):
                continue
            return position
    return None


def _ceiling_position(
    room: _Room,
    reserved: list[glm.vec3],
    rng: random.Random,
) -> glm.vec3:
    offsets = [(0.0, 0.0), (3.0, 0.0), (-3.0, 0.0), (0.0, 3.0), (0.0, -3.0)]
    rng.shuffle(offsets)
    for offset_x, offset_z in offsets:
        position = glm.vec3(
            room.center_x + offset_x,
            room.height,
            room.center_z + offset_z,
        )
        if _far_from_markers(position, reserved, 0.5):
            return position
    return glm.vec3(room.center_x, room.height, room.center_z + 4.0)


def _wall_light_position(
    room: _Room,
    reserved: list[glm.vec3],
    rng: random.Random,
) -> tuple[glm.vec3, float]:
    sides = ["north", "south", "east", "west"]
    rng.shuffle(sides)
    for side in sides:
        offset = rng.choice((-3.0, 3.0))
        if side in ("north", "south"):
            sign = 1.0 if side == "north" else -1.0
            position = glm.vec3(
                room.center_x + offset,
                2.0,
                room.center_z + sign * (room.depth * 0.5 - 0.30),
            )
            yaw = 0.0 if side == "north" else 180.0
        else:
            sign = 1.0 if side == "east" else -1.0
            position = glm.vec3(
                room.center_x + sign * (room.width * 0.5 - 0.30),
                2.0,
                room.center_z + offset,
            )
            yaw = 90.0 if side == "east" else 270.0
        if _far_from_markers(position, reserved, 0.5):
            return position, yaw
    return glm.vec3(room.center_x, room.height, room.center_z), 0.0


def _weighted_choice(rng: random.Random, weights: dict[str, float]) -> str:
    """Choose a key from weights dict proportionally."""
    items = [(k, max(0.0, float(v))) for k, v in weights.items() if v > 0]
    if not items:
        return "melee"
    total = sum(w for _, w in items)
    roll = rng.random() * total
    cumulative = 0.0
    for key, weight in items:
        cumulative += weight
        if roll <= cumulative:
            return key
    return items[-1][0]


def _compute_room_mouth(room: _Room, corridor: _Corridor) -> glm.vec3:
    """Compute the mouth of the room where the corridor enters (at floor level y=0)."""
    # Direction from previous room toward this room
    dx = corridor.end.x - corridor.start.x
    dz = corridor.end.z - corridor.start.z
    dist = math.hypot(dx, dz)
    if dist < 0.01:
        return glm.vec3(room.center_x, 0.0, room.center_z)
    ux, uz = dx / dist, dz / dist
    # Half extent along the approach axis
    if abs(ux) > abs(uz):
        half_extent = room.width * 0.5
    else:
        half_extent = room.depth * 0.5
    # Mouth is at room edge along the approach direction
    mouth_x = room.center_x - ux * half_extent
    mouth_z = room.center_z - uz * half_extent
    return glm.vec3(mouth_x, 0.0, mouth_z)


def _build_layout(
    rng: random.Random,
    seed: int,
    floor_index: int,
    floor_count: int,
    theme: Theme,
    generation_attempt: int,
) -> LevelLayout:
    # Pick one of the fixed-spawn spine shapes for this floor/seed.
    path = rng.choice(SPINE_TEMPLATES)
    spawn_node = path[0]
    exit_node = path[-1]

    # 1. Determine corridor lengths for each of the 5 segments from floor's range
    min_len, max_len = CORRIDOR_LENGTH_BY_FLOOR[floor_index]
    corridor_lengths = [rng.uniform(min_len, max_len) for _ in range(5)]

    # 2. First pass: decide encounter types and room dimensions for all 6 nodes
    encounter_weights = ENCOUNTER_WEIGHTS_BY_FLOOR[floor_index]
    room_specs = []  # list of (encounter_type, width, depth, height, tags)
    for i, node in enumerate(path):
        is_spawn = (i == 0)
        is_exit = (i == len(path) - 1)
        if is_spawn:
            encounter_type = "spawn_airlock"
            width, depth, height = 6.0, 6.0, 4.0
        elif is_exit:
            encounter_type = "exit_airlock"
            width, depth, height = 6.0, 6.0, 4.0
        else:
            encounter_type = _weighted_choice(rng, encounter_weights)
            spec = ENCOUNTER_SPECS[encounter_type]
            base_width, base_depth, base_height = spec["size"]
            # Per-seed shape jitter keeps the same encounter role but stops
            # every floor of a theme from sharing one silhouette.
            width = max(
                8.0,
                round(base_width * rng.uniform(0.84, 1.20) * 2.0) * 0.5,
            )
            depth = max(
                8.0,
                round(base_depth * rng.uniform(0.84, 1.20) * 2.0) * 0.5,
            )
            height = max(
                4.0,
                round(base_height * rng.uniform(0.90, 1.15) * 2.0) * 0.5,
            )
        tags = []
        if is_spawn:
            tags.append("spawn")
        if is_exit:
            tags.append("exit")
        room_specs.append((encounter_type, width, depth, height, tuple(tags)))

    # 3. Second pass: place room centers along the path using exact corridor lengths
    rooms: list[_Room] = []
    current_x = 0.0
    current_z = 0.0
    for i, node in enumerate(path):
        encounter_type, width, depth, height, tags = room_specs[i]
        rooms.append(_Room(
            room_id=i,
            grid=node,
            center_x=current_x,
            center_z=current_z,
            width=width,
            depth=depth,
            height=height,
            encounter_type=encounter_type,
            tags=tags,
        ))
        # Advance for next room: current half-size + corridor_length + next half-size
        if i < len(path) - 1:
            next_encounter_type, next_width, next_depth, next_height, _ = room_specs[i + 1]
            delta_x = path[i + 1][0] - path[i][0]
            delta_z = path[i + 1][1] - path[i][1]
            corridor_len = corridor_lengths[i]
            if delta_x == 1:  # East
                current_x += width * 0.5 + corridor_len + next_width * 0.5
            elif delta_x == -1:  # West
                current_x -= width * 0.5 + corridor_len + next_width * 0.5
            elif delta_z == 1:  # North
                current_z += depth * 0.5 + corridor_len + next_depth * 0.5
            else:  # South
                current_z -= depth * 0.5 + corridor_len + next_depth * 0.5

    room_by_node = {room.grid: room for room in rooms}

    # 4. Assign corridor IDs along the path (5 corridors)
    path_edges = [(path[i], path[i+1]) for i in range(len(path)-1)]
    for corridor_idx, (first_node, second_node) in enumerate(path_edges):
        first = room_by_node[first_node]
        second = room_by_node[second_node]
        first.exit_corridor_id = corridor_idx
        second.entry_corridor_id = corridor_idx

    # 5. Set one-way entry for first 3 encounter rooms (indices 1, 2, 3)
    for i in range(1, min(4, len(rooms))):
        if rooms[i].encounter_type not in ("spawn_airlock", "exit_airlock"):
            rooms[i].one_way_entry = True

    # Exit room should not have exit_corridor_id
    exit_room_obj = room_by_node[exit_node]
    exit_room_obj.exit_corridor_id = None

    # 6. Assign corridor widths/heights and doors. Widths vary per seed but
    # stay wide enough for direct-chase enemies and leave a wall pier at each
    # doorway.
    edges = path_edges  # No side branches
    corridor_widths: list[float] = []
    corridor_heights: list[float] = []
    for first_node, second_node in edges:
        first = room_by_node[first_node]
        second = room_by_node[second_node]
        delta_x = second_node[0] - first_node[0]
        delta_z = second_node[1] - first_node[1]
        horizontal = delta_z == 0
        span = (
            min(first.depth, second.depth)
            if horizontal
            else min(first.width, second.width)
        )
        width = max(7.0, min(rng.uniform(7.0, 8.8), span - 1.0))
        height = max(
            4.0,
            min(
                CORRIDOR_HEIGHT + rng.uniform(0.0, 1.5),
                first.height,
                second.height,
            ),
        )
        corridor_widths.append(width)
        corridor_heights.append(height)
        if delta_x == 1:
            first.doors["east"] = width
            second.doors["west"] = width
        elif delta_x == -1:
            first.doors["west"] = width
            second.doors["east"] = width
        elif delta_z == 1:
            first.doors["north"] = width
            second.doors["south"] = width
        else:
            first.doors["south"] = width
            second.doors["north"] = width

    # 7. Build room geometry
    boxes: list[BoxSpec] = []
    for room in rooms:
        _build_room_geometry(room, boxes, rng, theme)

    # 8. Build corridor geometry and populate props
    spawn_room = room_by_node[spawn_node]
    exit_room = room_by_node[exit_node]
    spawn_position = glm.vec3(spawn_room.center)
    exit_position = glm.vec3(exit_room.center)
    _add_box(
        boxes,
        (exit_position.x + 2.0, 1.5, exit_position.z - 2.0),
        (0.5, 3.0, 0.5),
        7,
        "emissive",
    )
    reserved = [spawn_position, exit_position]

    corridors: list[_Corridor] = []
    for corridor_idx, (first_node, second_node) in enumerate(path_edges):
        first = room_by_node[first_node]
        second = room_by_node[second_node]
        start = first.center
        end = second.center
        corridor_len = corridor_lengths[corridor_idx]
        cover_props, light_props, patrol_spawns = _build_corridor(
            first,
            second,
            corridor_widths[corridor_idx],
            boxes,
            rng,
            theme,
            reserved,
            corridor_len,
            corridor_heights[corridor_idx],
        )
        corridors.append(_Corridor(
            corridor_id=corridor_idx,
            start=start,
            end=end,
            width=corridor_widths[corridor_idx],
            height=corridor_heights[corridor_idx],
            cover_props=cover_props,
            light_props=light_props,
            patrol_spawns=patrol_spawns,
        ))

    # 9. Build flanking one-way dressing at the first three room mouths. Two
    # props frame the doorway and leave a central walkable gap, so the entry
    # reads as an obstacle instead of an empty threshold.
    props: list[PropSpec] = []
    for i in range(1, min(4, len(rooms))):
        room = rooms[i]
        if room.encounter_type in ("spawn_airlock", "exit_airlock"):
            continue
        if room.entry_corridor_id is None:
            continue
        entry_corridor = next(
            (c for c in corridors if c.corridor_id == room.entry_corridor_id),
            None,
        )
        if entry_corridor is None:
            continue
        mouth = _compute_room_mouth(room, entry_corridor)
        dx = entry_corridor.end.x - entry_corridor.start.x
        dz = entry_corridor.end.z - entry_corridor.start.z
        distance = math.hypot(dx, dz)
        if distance <= 0.01:
            continue
        ux, uz = dx / distance, dz / distance
        horizontal = abs(ux) > abs(uz)
        barrier_id = BARRIER_PROPS_BY_THEME.get(
            theme.theme_id,
            "barbed_iron_barricade",
        )
        base_half_x, base_half_z = prop_footprint(barrier_id, 0.0, 1.0)
        # Turn the long axis of the prop across the doorway so both flanking
        # pieces actually read as a barrier.
        if horizontal:
            yaw = 0.0 if base_half_z >= base_half_x else 90.0
        else:
            yaw = 0.0 if base_half_x >= base_half_z else 90.0
        across_half = max(base_half_x, base_half_z)
        scale = 1.5 / max(0.01, across_half)
        scale = max(0.9, min(2.0, scale))
        # Keep a ~1.6 m walkable centre gap at every door width, while the
        # pieces still cover the rest of the threshold.
        lateral = across_half * scale + 0.8
        center_x = mouth.x + ux * 0.9
        center_z = mouth.z + uz * 0.9
        for side in (-1.0, 1.0):
            if horizontal:
                position = glm.vec3(center_x, 0.0, center_z + side * lateral)
            else:
                position = glm.vec3(center_x + side * lateral, 0.0, center_z)
            props.append(PropSpec(barrier_id, position, yaw, scale))
            reserved.append(position)

    # 10. Place pickups along the main path, honoring ENCOUNTER_SPECS["guaranteed_pickups"]
    path_rooms = rooms[1:]
    health_priority_rooms = [
        room for room in path_rooms
        if "health" in ENCOUNTER_SPECS.get(room.encounter_type, {}).get("guaranteed_pickups", ())
    ]
    ammo_cache_rooms = [
        room for room in path_rooms
        if room.encounter_type == "ammo_cache"
    ]
    ammo_priority_rooms = ammo_cache_rooms + [
        room for room in path_rooms
        if room.encounter_type != "ammo_cache"
        and "ammo" in ENCOUNTER_SPECS.get(room.encounter_type, {}).get("guaranteed_pickups", ())
    ]

    health_spawns: list[glm.vec3] = []
    health = _find_floor_marker(
        health_priority_rooms or path_rooms,
        boxes,
        reserved,
        rng,
    )
    if health is None and health_priority_rooms:
        health = _find_floor_marker(path_rooms, boxes, reserved, rng)
    if health is not None:
        health_spawns.append(health)
        reserved.append(health)

    ammo_target_count = 2 if ammo_cache_rooms else rng.randint(1, 2)
    ammo_spawns: list[glm.vec3] = []
    for _ in range(ammo_target_count):
        ammo = _find_floor_marker(
            ammo_priority_rooms or path_rooms,
            boxes,
            reserved,
            rng,
        )
        if ammo is None and ammo_priority_rooms:
            ammo = _find_floor_marker(path_rooms, boxes, reserved, rng)
        if ammo is not None:
            ammo_spawns.append(ammo)
            reserved.append(ammo)

    # 11. Place room lights and clutter (total lights 3-6)
        
    # Count corridor lights first to budget room lights
    corridor_light_count = sum(len(c.light_props) for c in corridors)
    if corridor_light_count >= 3:
        room_light_count = rng.randint(0, min(3, 6 - corridor_light_count))
    else:
        room_light_count = rng.randint(3 - corridor_light_count, 6 - corridor_light_count)

    light_rooms = list(rooms)
    rng.shuffle(light_rooms)
    light_offset = rng.randrange(len(theme.light_props))
    for light_index in range(room_light_count):
        room = light_rooms[light_index % len(light_rooms)]
        prop_id = theme.light_props[
            (light_offset + light_index) % len(theme.light_props)
        ]
        if prop_id in ("caged_ceiling_pendant", "industrial_flood_bar"):
            position = _ceiling_position(room, reserved, rng)
            yaw = float(rng.choice((0, 90, 180, 270)))
        elif prop_id == "wall_torch_sconce":
            position, yaw = _wall_light_position(room, reserved, rng)
        else:
            found = _find_floor_marker(
                [room] + light_rooms,
                boxes,
                reserved,
                rng,
                minimum_separation=1.8,
                inset=2.0,
            )
            if found is None:
                continue
            position = found
            yaw = float(rng.randrange(4) * 90)
        props.append(PropSpec(prop_id, position, yaw, 1.0))
        reserved.append(position)

    if theme.clutter_props:
        # A wider decor pool plus denser placement keeps rooms from feeling
        # empty. Footprints are checked so a long prop cannot clip a wall.
        extra_canisters = (
            ("volatile_plasma_canister",)
            if theme.modifier in ("volatile_power", "open_cover", "terminal_depth")
            else ()
        )
        decor_pool = tuple(dict.fromkeys(
            extra_canisters
            + theme.clutter_props
            + (
                "volatile_plasma_canister",
                "rusted_ammo_crate",
                "corroded_pipe_cluster",
                "skull_cairn_totem",
            )
        ))
        for _ in range(rng.randint(5, 8)):
            prop_id = rng.choice(decor_pool)
            yaw = float(rng.randrange(4) * 90)
            position = _find_floor_marker(
                [room for room in rooms if room.encounter_type != "spawn_airlock"],
                boxes,
                reserved,
                rng,
                minimum_separation=max(2.0, prop_radius(prop_id, yaw, 1.0) + 0.5),
                inset=2.0,
                prop_id=prop_id,
                yaw=yaw,
                avoid_doors=True,
            )
            if position is None:
                continue
            props.append(PropSpec(prop_id, position, yaw, 1.0))
            reserved.append(position)

    # One or two large landmarks per floor, only in rooms with enough floor.
    landmark_rooms = [
        room for room in rooms
        if room.encounter_type not in ("spawn_airlock", "exit_airlock")
        and min(room.width, room.depth) >= 14.0
    ]
    if landmark_rooms:
        for _ in range(rng.randint(1, 2)):
            room = rng.choice(landmark_rooms)
            prop_id = rng.choice((
                "broken_catacomb_pillar",
                "abyssal_obelisk_monolith",
            ))
            yaw = float(rng.randrange(4) * 90)
            position = _find_floor_marker(
                [room],
                boxes,
                reserved,
                rng,
                minimum_separation=max(
                    2.5,
                    prop_radius(prop_id, yaw, 1.0) + 1.0,
                ),
                inset=3.0,
                prop_id=prop_id,
                yaw=yaw,
                avoid_doors=True,
            )
            if position is None:
                continue
            props.append(PropSpec(prop_id, position, yaw, 1.0))
            reserved.append(position)

    # 12. Place enemies with per-room quota to ensure minimum count
    target_enemy_count = min(20, 10 + floor_index * 2 + rng.randrange(3))
    target_enemy_count = max(12, target_enemy_count)

    enemy_rooms = [room for room in rooms if room.encounter_type not in ("spawn_airlock", "exit_airlock")]

    # Count patrol spawns first to reserve space in enemy cap
    patrol_count_total = sum(len(c.patrol_spawns) for c in corridors)
    room_enemy_budget = max(12, target_enemy_count - patrol_count_total)
    room_enemy_budget = min(room_enemy_budget, 20 - patrol_count_total)

    base_per_room = room_enemy_budget // len(enemy_rooms)
    remainder = room_enemy_budget % len(enemy_rooms)
    room_quotas = [base_per_room + (1 if i < remainder else 0) for i in range(len(enemy_rooms))]

    melee_spawns: list[glm.vec3] = []
    ranged_spawns: list[glm.vec3] = []
    exploder_spawns: list[glm.vec3] = []

    for room_idx, room in enumerate(enemy_rooms):
        quota = room_quotas[room_idx]
        placed = 0
        attempts = 0
        while placed < quota and attempts < quota * 8:
            position = _find_floor_marker(
                [room],
                boxes,
                reserved,
                rng,
                minimum_separation=1.6,
                inset=1.5,
            )
            if position is None:
                attempts += 1
                continue
            if math.dist(tuple(position), tuple(spawn_position)) < 8.0:
                attempts += 1
                continue
            enemy_type = _weighted_choice(rng, theme.enemy_weights)
            if enemy_type == "ranged":
                ranged_spawns.append(position)
            elif enemy_type == "exploder":
                exploder_spawns.append(position)
            else:
                melee_spawns.append(position)
            reserved.append(position)
            placed += 1

        if placed < quota:
            spill_rooms = [r for r in enemy_rooms if r != room]
            rng.shuffle(spill_rooms)
            for spill_room in spill_rooms:
                while placed < quota:
                    position = _find_floor_marker(
                        [spill_room],
                        boxes,
                        reserved,
                        rng,
                        minimum_separation=1.6,
                        inset=1.0,
                    )
                    if position is None:
                        break
                    if math.dist(tuple(position), tuple(spawn_position)) < 8.0:
                        continue
                    enemy_type = _weighted_choice(rng, theme.enemy_weights)
                    if enemy_type == "ranged":
                        ranged_spawns.append(position)
                    elif enemy_type == "exploder":
                        exploder_spawns.append(position)
                    else:
                        melee_spawns.append(position)
                    reserved.append(position)
                    placed += 1
                if placed >= quota:
                    break

    # Add corridor patrol spawns to enemy lists (with spawn distance check)
    for corridor in corridors:
        for patrol_pos in corridor.patrol_spawns:
            if math.dist(tuple(patrol_pos), tuple(spawn_position)) < 8.0:
                continue
            enemy_type = _weighted_choice(rng, theme.enemy_weights)
            if enemy_type == "ranged":
                ranged_spawns.append(patrol_pos)
            elif enemy_type == "exploder":
                exploder_spawns.append(patrol_pos)
            else:
                melee_spawns.append(patrol_pos)
            reserved.append(patrol_pos)

    # 13. Add corridor props to main props list
    for corridor in corridors:
        props.extend(corridor.cover_props)
        props.extend(corridor.light_props)

    # 14. Compute route_length as sum of corridor lengths (edge-to-edge gaps)
    route_length = sum(corridor_lengths)

    # 15. Build final CorridorSpec list for output
    corridor_specs: list[CorridorSpec] = []
    for corridor in corridors:
        corridor_specs.append(CorridorSpec(
            corridor_id=corridor.corridor_id,
            start=corridor.start,
            end=corridor.end,
            width=corridor.width,
            height=corridor.height,
            cover_props=tuple(corridor.cover_props),
            light_props=tuple(corridor.light_props),
            patrol_spawns=tuple(corridor.patrol_spawns),
        ))

    return LevelLayout(
        seed=seed,
        floor_index=floor_index,
        floor_count=floor_count,
        theme=theme,
        boxes=boxes,
        spawn_position=spawn_position,
        exit_position=exit_position,
        melee_spawns=melee_spawns,
        ranged_spawns=ranged_spawns,
        exploder_spawns=exploder_spawns,
        ammo_spawns=ammo_spawns,
        health_spawns=health_spawns,
        props=props,
        rooms=[room.as_spec() for room in rooms],
        corridors=corridor_specs,
        floor_y=0.0,
        kill_y=-20.0,
        route_length=route_length,
        generation_attempt=generation_attempt,
    )


def generate_floor(
    seed: int,
    floor_index: int,
    floor_count: int = 5,
    theme: Theme | None = None,
    *,
    max_attempts: int = 12,
) -> LevelLayout:
    """Generate and validate one floor, rerolling deterministically on failure."""
    if floor_count < 1:
        raise ValueError("floor_count must be positive")
    if not 1 <= floor_index <= floor_count:
        raise ValueError("floor_index must be within the run")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")

    # Use explicit theme if provided, otherwise use fixed theme sequence
    selected_theme = theme if theme is not None else theme_for_floor(seed, floor_index, floor_count)
    last_errors: list[str] = ["no generation attempt was made"]

    for attempt in range(max_attempts):
        rng = random.Random(_attempt_seed(
            seed,
            floor_index,
            floor_count,
            attempt,
            selected_theme,
        ))
        layout = _build_layout(
            rng,
            seed,
            floor_index,
            floor_count,
            selected_theme,
            attempt,
        )
        errors = validate_layout(layout)
        if not errors:
            return layout
        last_errors = errors

    raise RuntimeError(
        f"Failed to generate floor {floor_index} for seed {seed} after "
        f"{max_attempts} attempts; last validation errors: "
        + "; ".join(last_errors)
    )


# Need to import theme_for_floor from themes
from src.game.generation.themes import theme_for_floor