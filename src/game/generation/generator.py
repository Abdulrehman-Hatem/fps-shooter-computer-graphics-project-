"""Deterministic, pure-Python procedural floor generation."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
import random

import glm

from src.game.level_layout import (
    BoxSpec,
    LevelLayout,
    PropSpec,
    RoomSpec,
    Theme,
)
from src.game.generation.themes import theme_for_floor
from src.game.generation.validator import validate_layout


_GRID_SIZE = 4
_GRID_PITCH = 20.0
_WALL_THICKNESS = 0.5
_FLOOR_THICKNESS = 1.0
_MASK_64 = 0xFFFFFFFFFFFFFFFF


@dataclass
class _Room:
    room_id: int
    grid: tuple[int, int]
    center_x: float
    center_z: float
    width: float
    depth: float
    height: float
    archetype: str
    tags: tuple[str, ...] = ()
    doors: dict[str, float] = field(default_factory=dict)

    @property
    def center(self) -> glm.vec3:
        return glm.vec3(self.center_x, 0.0, self.center_z)

    def as_spec(self) -> RoomSpec:
        return RoomSpec(
            room_id=self.room_id,
            center=self.center,
            size=glm.vec3(self.width, self.height, self.depth),
            archetype=self.archetype,
            tags=self.tags,
        )


def _attempt_seed(
    seed: int,
    floor_index: int,
    floor_count: int,
    attempt: int,
    theme: Theme,
) -> int:
    """Mix all inputs using fixed integer arithmetic, never salted hashes."""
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


def _adjacent_nodes(node: tuple[int, int]) -> list[tuple[int, int]]:
    x, z = node
    return [
        (x + 1, z),
        (x - 1, z),
        (x, z + 1),
        (x, z - 1),
    ]


def _make_graph(
    rng: random.Random,
) -> tuple[list[tuple[int, int]], list[tuple[tuple[int, int], tuple[int, int]]]]:
    """Grow a connected coarse-grid graph, then add non-tree loop edges."""
    start = (rng.randrange(_GRID_SIZE), rng.randrange(_GRID_SIZE))
    nodes = [start]
    node_set = {start}
    edges: list[tuple[tuple[int, int], tuple[int, int]]] = []
    target_count = rng.randint(10, 14)

    while len(nodes) < target_count:
        frontier: set[tuple[tuple[int, int], tuple[int, int]]] = set()
        for node in nodes:
            for neighbour in _adjacent_nodes(node):
                if not (
                    0 <= neighbour[0] < _GRID_SIZE
                    and 0 <= neighbour[1] < _GRID_SIZE
                ):
                    continue
                if neighbour not in node_set:
                    frontier.add((node, neighbour))
        parent, child = rng.choice(sorted(frontier))
        nodes.append(child)
        node_set.add(child)
        edges.append((parent, child))

    edge_keys = {tuple(sorted(edge)) for edge in edges}
    loop_candidates = []
    for node in sorted(nodes):
        for neighbour in _adjacent_nodes(node):
            if neighbour not in node_set or node >= neighbour:
                continue
            key = tuple(sorted((node, neighbour)))
            if key not in edge_keys:
                loop_candidates.append((node, neighbour))
    loop_count = min(rng.randint(1, 3), len(loop_candidates))
    edges.extend(rng.sample(sorted(loop_candidates), loop_count))
    return nodes, edges


def _farthest_path(
    nodes: list[tuple[int, int]],
    edges: list[tuple[tuple[int, int], tuple[int, int]]],
) -> list[tuple[int, int]]:
    """Find a graph-diameter path with two deterministic BFS passes."""
    adjacency: dict[tuple[int, int], list[tuple[int, int]]] = {
        node: [] for node in nodes
    }
    for first, second in edges:
        adjacency[first].append(second)
        adjacency[second].append(first)
    for neighbours in adjacency.values():
        neighbours.sort()

    def farthest_from(
        start: tuple[int, int],
    ) -> tuple[tuple[int, int], dict[tuple[int, int], tuple[int, int] | None]]:
        parents: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        distance = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbour in adjacency[current]:
                if neighbour in parents:
                    continue
                parents[neighbour] = current
                distance[neighbour] = distance[current] + 1
                queue.append(neighbour)
        farthest = max(
            sorted(nodes),
            key=lambda node: (distance[node], -node[0], -node[1]),
        )
        return farthest, parents

    endpoint, _ = farthest_from(nodes[0])
    other, parents = farthest_from(endpoint)
    path = []
    current: tuple[int, int] | None = other
    while current is not None:
        path.append(current)
        current = parents[current]
    path.reverse()
    return path


def _add_box(
    boxes: list[BoxSpec],
    position: tuple[float, float, float],
    scale: tuple[float, float, float],
    material: int,
) -> None:
    boxes.append(BoxSpec(glm.vec3(*position), glm.vec3(*scale), material))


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
            )


def _add_pit_floor(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    """Leave a cross-shaped bridge over four one-metre-deep pit bays."""
    bridge_width = 3.0
    quadrant_width = (room.width - bridge_width) * 0.5
    quadrant_depth = (room.depth - bridge_width) * 0.5
    for sign_x in (-1.0, 1.0):
        for sign_z in (-1.0, 1.0):
            _add_box(
                boxes,
                (
                    room.center_x + sign_x * (
                        bridge_width * 0.5 + quadrant_width * 0.5
                    ),
                    -1.5,
                    room.center_z + sign_z * (
                        bridge_width * 0.5 + quadrant_depth * 0.5
                    ),
                ),
                (quadrant_width, 1.0, quadrant_depth),
                rng.choice(theme.floor_materials),
            )
    _add_box(
        boxes,
        (room.center_x, -0.5, room.center_z),
        (room.width, 1.0, bridge_width),
        rng.choice(theme.accent_materials),
    )
    for sign_z in (-1.0, 1.0):
        _add_box(
            boxes,
            (
                room.center_x,
                -0.5,
                room.center_z + sign_z * (
                    bridge_width * 0.5 + quadrant_depth * 0.5
                ),
            ),
            (bridge_width, 1.0, quadrant_depth),
            rng.choice(theme.accent_materials),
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
        _add_box(boxes, position, scale, mat)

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
        )


def _add_split_level(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    """Raise the north half to one metre, with half-steps at both edges."""
    platform_depth = room.depth * 0.5 - 2.0
    _add_box(
        boxes,
        (
            room.center_x,
            0.5,
            room.center_z + 1.0 + platform_depth * 0.5,
        ),
        (room.width, 1.0, platform_depth),
        rng.choice(theme.accent_materials),
    )
    step_material = rng.choice(theme.floor_materials)
    _add_box(
        boxes,
        (room.center_x, 0.25, room.center_z + 0.5),
        (room.width, 0.5, 1.0),
        step_material,
    )
    _add_box(
        boxes,
        (
            room.center_x,
            0.25,
            room.center_z + room.depth * 0.5 - 0.5,
        ),
        (room.width, 0.5, 1.0),
        step_material,
    )


def _add_archetype_geometry(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    accent = rng.choice(theme.accent_materials)
    if room.archetype == "pillar_hall":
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
                )
    elif room.archetype == "cross_arena":
        for sign_x in (-1.0, 1.0):
            for sign_z in (-1.0, 1.0):
                _add_box(
                    boxes,
                    (
                        room.center_x + sign_x * (room.width * 0.5 - 3.0),
                        0.6,
                        room.center_z + sign_z * (room.depth * 0.5 - 3.0),
                    ),
                    (2.0, 1.2, 2.0),
                    accent,
                )
        _add_box(
            boxes,
            (room.center_x, 0.025, room.center_z),
            (room.width - 2.0, 0.05, 0.5),
            rng.choice(theme.accent_materials),
        )
        _add_box(
            boxes,
            (room.center_x, 0.025, room.center_z),
            (0.5, 0.05, room.depth - 2.0),
            rng.choice(theme.accent_materials),
        )
    elif room.archetype == "catwalk_ring":
        _add_catwalk_ring(room, boxes, rng, theme)
    elif room.archetype == "split_level":
        _add_split_level(room, boxes, rng, theme)
    elif room.archetype == "crate_yard":
        for sign_x in (-1.0, 1.0):
            for sign_z in (-1.0, 1.0):
                base_x = room.center_x + sign_x * (room.width * 0.5 - 2.5)
                base_z = room.center_z + sign_z * (room.depth * 0.5 - 2.5)
                for crate_index in range(2):
                    size = rng.choice((1.2, 1.5, 1.8))
                    height = rng.choice((0.8, 1.2, 1.6))
                    _add_box(
                        boxes,
                        (
                            base_x + crate_index * 1.2 * sign_x,
                            height * 0.5,
                            base_z,
                        ),
                        (size, height, size),
                        rng.choice(theme.accent_materials),
                    )


def _build_room_geometry(
    room: _Room,
    boxes: list[BoxSpec],
    rng: random.Random,
    theme: Theme,
) -> None:
    if room.archetype == "pit_and_bridge":
        _add_pit_floor(room, boxes, rng, theme)
    else:
        _add_standard_floor(room, boxes, rng, theme)
    _add_box(
        boxes,
        (room.center_x, room.height + 0.25, room.center_z),
        (room.width, 0.5, room.depth),
        rng.choice(theme.ceiling_materials),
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
) -> None:
    height = min(5.0, first.height, second.height)
    wall_material = rng.choice(theme.wall_materials)
    floor_material = rng.choice(theme.floor_materials)
    ceiling_material = rng.choice(theme.ceiling_materials)
    if first.grid[1] == second.grid[1]:
        left, right = sorted((first, second), key=lambda room: room.center_x)
        start = left.center_x + left.width * 0.5
        end = right.center_x - right.width * 0.5
        length = end - start
        center_x = (start + end) * 0.5
        center_z = left.center_z
        _add_box(
            boxes,
            (center_x, -0.5, center_z),
            (length, 1.0, width),
            floor_material,
        )
        _add_box(
            boxes,
            (center_x, height + 0.25, center_z),
            (length, 0.5, width),
            ceiling_material,
        )
        for sign in (-1.0, 1.0):
            _add_box(
                boxes,
                (center_x, height * 0.5, center_z + sign * width * 0.5),
                (length, height, _WALL_THICKNESS),
                wall_material,
            )
    else:
        near, far = sorted((first, second), key=lambda room: room.center_z)
        start = near.center_z + near.depth * 0.5
        end = far.center_z - far.depth * 0.5
        length = end - start
        center_x = near.center_x
        center_z = (start + end) * 0.5
        _add_box(
            boxes,
            (center_x, -0.5, center_z),
            (width, 1.0, length),
            floor_material,
        )
        _add_box(
            boxes,
            (center_x, height + 0.25, center_z),
            (width, 0.5, length),
            ceiling_material,
        )
        for sign in (-1.0, 1.0):
            _add_box(
                boxes,
                (center_x + sign * width * 0.5, height * 0.5, center_z),
                (_WALL_THICKNESS, height, length),
                wall_material,
            )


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
            < 0.35 ** 2 - 1.0e-5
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


def _room_candidates(room: _Room) -> list[glm.vec3]:
    offsets = (
        (0.0, 0.0),
        (2.0, 0.0),
        (-2.0, 0.0),
        (0.0, 2.0),
        (0.0, -2.0),
        (3.0, 0.0),
        (-3.0, 0.0),
        (0.0, 3.0),
        (0.0, -3.0),
        (2.0, 2.0),
        (-2.0, 2.0),
        (2.0, -2.0),
        (-2.0, -2.0),
        (4.0, 0.0),
        (-4.0, 0.0),
        (0.0, 4.0),
        (0.0, -4.0),
    )
    return [
        glm.vec3(room.center_x + offset_x, 0.0, room.center_z + offset_z)
        for offset_x, offset_z in offsets
    ]


def _prop_candidates(room: _Room) -> list[glm.vec3]:
    corner_offsets = (
        (-room.width * 0.5 + 2.0, -room.depth * 0.5 + 2.0),
        (room.width * 0.5 - 2.0, -room.depth * 0.5 + 2.0),
        (-room.width * 0.5 + 2.0, room.depth * 0.5 - 2.0),
        (room.width * 0.5 - 2.0, room.depth * 0.5 - 2.0),
    )
    corners = [
        glm.vec3(room.center_x + offset_x, 0.0, room.center_z + offset_z)
        for offset_x, offset_z in corner_offsets
    ]
    return corners + _room_candidates(room)


def _find_floor_marker(
    rooms: list[_Room],
    boxes: list[BoxSpec],
    reserved: list[glm.vec3],
    rng: random.Random,
    *,
    minimum_separation: float = 1.5,
    prop_positions: bool = False,
) -> glm.vec3 | None:
    shuffled_rooms = list(rooms)
    rng.shuffle(shuffled_rooms)
    for room in shuffled_rooms:
        candidates = (
            _prop_candidates(room) if prop_positions
            else _room_candidates(room)
        )
        rng.shuffle(candidates)
        for position in candidates:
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


def _weighted_enemy_type(rng: random.Random, theme: Theme) -> str:
    roll = rng.random()
    cumulative = 0.0
    for enemy_type in ("melee", "ranged", "exploder"):
        cumulative += max(0.0, float(theme.enemy_weights.get(enemy_type, 0.0)))
        if roll <= cumulative:
            return enemy_type
    return "melee"


def _build_layout(
    rng: random.Random,
    seed: int,
    floor_index: int,
    floor_count: int,
    theme: Theme,
    generation_attempt: int,
) -> LevelLayout:
    nodes, edges = _make_graph(rng)
    path = _farthest_path(nodes, edges)
    spawn_node = path[0]
    exit_node = path[-1]
    sorted_nodes = sorted(nodes)
    node_ids = {node: index for index, node in enumerate(sorted_nodes)}

    rooms: list[_Room] = []
    for node in sorted_nodes:
        is_spawn = node == spawn_node
        is_exit = node == exit_node
        tags = tuple(
            tag for tag, enabled in (("spawn", is_spawn), ("exit", is_exit))
            if enabled
        )
        archetype = "cross_arena" if tags else rng.choice(theme.archetypes)
        width = 14.0 if tags else float(rng.choice((12, 14, 16)))
        depth = 14.0 if tags else float(rng.choice((12, 14, 16)))
        rooms.append(_Room(
            room_id=node_ids[node],
            grid=node,
            center_x=(node[0] - 1.5) * _GRID_PITCH,
            center_z=(node[1] - 1.5) * _GRID_PITCH,
            width=width,
            depth=depth,
            height=float(rng.choice((4.5, 5.0, 5.5))),
            archetype=archetype,
            tags=tags,
        ))
    room_by_node = {room.grid: room for room in rooms}

    corridor_widths: dict[
        tuple[tuple[int, int], tuple[int, int]], float
    ] = {}
    for first_node, second_node in edges:
        width = float(rng.choice((3, 4, 5)))
        corridor_widths[tuple(sorted((first_node, second_node)))] = width
        first = room_by_node[first_node]
        second = room_by_node[second_node]
        delta_x = second_node[0] - first_node[0]
        delta_z = second_node[1] - first_node[1]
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

    boxes: list[BoxSpec] = []
    for room in rooms:
        _build_room_geometry(room, boxes, rng, theme)
    for first_node, second_node in edges:
        key = tuple(sorted((first_node, second_node)))
        _build_corridor(
            room_by_node[first_node],
            room_by_node[second_node],
            corridor_widths[key],
            boxes,
            rng,
            theme,
        )

    spawn_room = room_by_node[spawn_node]
    exit_room = room_by_node[exit_node]
    spawn_position = glm.vec3(spawn_room.center)
    exit_position = glm.vec3(exit_room.center)
    _add_box(
        boxes,
        (exit_position.x + 2.0, 1.5, exit_position.z - 2.0),
        (0.5, 3.0, 0.5),
        7,
    )
    reserved = [spawn_position, exit_position]

    path_rooms = [room_by_node[node] for node in path]
    placement_rooms = path_rooms[1:] or list(rooms)
    health_spawns: list[glm.vec3] = []
    health = _find_floor_marker(placement_rooms, boxes, reserved, rng)
    if health is not None:
        health_spawns.append(health)
        reserved.append(health)

    ammo_spawns: list[glm.vec3] = []
    for _ in range(rng.randint(1, 2)):
        ammo = _find_floor_marker(placement_rooms, boxes, reserved, rng)
        if ammo is not None:
            ammo_spawns.append(ammo)
            reserved.append(ammo)

    props: list[PropSpec] = []
    light_rooms = list(rooms)
    rng.shuffle(light_rooms)
    light_count = rng.randint(3, 6)
    light_offset = rng.randrange(len(theme.light_props))
    for light_index in range(light_count):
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
                prop_positions=True,
            )
            if found is None:
                continue
            position = found
            yaw = float(rng.randrange(4) * 90)
        props.append(PropSpec(prop_id, position, yaw, 1.0))
        reserved.append(position)

    if theme.clutter_props:
        for _ in range(rng.randint(2, 4)):
            position = _find_floor_marker(
                [room for room in rooms if room is not spawn_room],
                boxes,
                reserved,
                rng,
                minimum_separation=2.0,
                prop_positions=True,
            )
            if position is None:
                continue
            props.append(PropSpec(
                rng.choice(theme.clutter_props),
                position,
                float(rng.randrange(4) * 90),
                1.0,
            ))
            reserved.append(position)

    melee_spawns: list[glm.vec3] = []
    ranged_spawns: list[glm.vec3] = []
    exploder_spawns: list[glm.vec3] = []
    enemy_count = min(24, 11 + floor_index * 2 + rng.randrange(3))
    enemy_rooms = [room for room in rooms if room is not spawn_room]
    for _ in range(enemy_count):
        position = _find_floor_marker(
            enemy_rooms,
            boxes,
            reserved,
            rng,
            minimum_separation=1.6,
        )
        if position is None:
            continue
        if math.dist(tuple(position), tuple(spawn_position)) < 8.0:
            continue
        enemy_type = _weighted_enemy_type(rng, theme)
        if enemy_type == "ranged":
            ranged_spawns.append(position)
        elif enemy_type == "exploder":
            exploder_spawns.append(position)
        else:
            melee_spawns.append(position)
        reserved.append(position)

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
        floor_y=0.0,
        kill_y=-20.0,
        route_length=(len(path) - 1) * _GRID_PITCH,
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
    selected_theme = theme or theme_for_floor(seed, floor_index, floor_count)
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
