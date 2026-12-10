"""Headless structural and navigation checks for generated layouts."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math

import glm

from src.game.world.level_layout import BoxSpec, CorridorSpec, LevelLayout, PropSpec, RoomSpec
from src.game.generation.prop_catalog import (
    BARRIER_PROP_IDS,
    LIGHT_PROP_IDS,
    prop_footprint,
)


PLAYER_RADIUS = 0.35
PLAYER_HEIGHT = 1.8
STEP_HEIGHT = 0.5
MAX_STEP_DOWN = 1.0
NAV_CELL_SIZE = 1.0
_EPSILON = 1.0e-5


@dataclass(frozen=True)
class _IndexedBox:
    min_x: float
    max_x: float
    min_z: float
    max_z: float
    bottom: float
    top: float


class _BoxIndex:
    """A small XZ spatial hash shared by clearance and support queries."""

    def __init__(self, boxes: list[BoxSpec], bin_size: float = 4.0) -> None:
        self.bin_size = bin_size
        self.bins: dict[tuple[int, int], list[_IndexedBox]] = {}
        self.boxes: list[_IndexedBox] = []
        for box in boxes:
            half_x = float(box.scale.x) * 0.5
            half_y = float(box.scale.y) * 0.5
            half_z = float(box.scale.z) * 0.5
            indexed = _IndexedBox(
                min_x=float(box.position.x) - half_x,
                max_x=float(box.position.x) + half_x,
                min_z=float(box.position.z) - half_z,
                max_z=float(box.position.z) + half_z,
                bottom=float(box.position.y) - half_y,
                top=float(box.position.y) + half_y,
            )
            self.boxes.append(indexed)
            min_bin_x = math.floor(
                (indexed.min_x - PLAYER_RADIUS) / bin_size
            )
            max_bin_x = math.floor(
                (indexed.max_x + PLAYER_RADIUS) / bin_size
            )
            min_bin_z = math.floor(
                (indexed.min_z - PLAYER_RADIUS) / bin_size
            )
            max_bin_z = math.floor(
                (indexed.max_z + PLAYER_RADIUS) / bin_size
            )
            for bin_x in range(min_bin_x, max_bin_x + 1):
                for bin_z in range(min_bin_z, max_bin_z + 1):
                    self.bins.setdefault((bin_x, bin_z), []).append(indexed)

    def near(self, x: float, z: float) -> list[_IndexedBox]:
        key = (
            math.floor(x / self.bin_size),
            math.floor(z / self.bin_size),
        )
        return self.bins.get(key, [])

    def support_tops(self, x: float, z: float) -> list[float]:
        """Return solid top surfaces directly beneath an XZ position."""
        return sorted({
            round(box.top, 3)
            for box in self.near(x, z)
            if (
                box.min_x - _EPSILON <= x <= box.max_x + _EPSILON
                and box.min_z - _EPSILON <= z <= box.max_z + _EPSILON
            )
        })


def _horizontal_overlap(box: _IndexedBox, x: float, z: float) -> bool:
    closest_x = max(box.min_x, min(x, box.max_x))
    closest_z = max(box.min_z, min(z, box.max_z))
    return (
        (x - closest_x) ** 2 + (z - closest_z) ** 2
        < PLAYER_RADIUS ** 2 - _EPSILON
    )


def _marker_is_clear(index: _BoxIndex, position) -> bool:
    """Check a standing capsule, excluding the surface supporting its feet."""
    feet_y = float(position.y)
    for box in index.near(float(position.x), float(position.z)):
        if box.top <= feet_y + 0.06:
            continue
        if box.bottom >= feet_y + PLAYER_HEIGHT - _EPSILON:
            continue
        if _horizontal_overlap(
            box,
            float(position.x),
            float(position.z),
        ):
            return False
    return True


def _walk_clear(index: _BoxIndex, x: float, z: float, feet_y: float) -> bool:
    """Check navigation clearance, allowing boxes usable as half-metre steps."""
    for box in index.near(x, z):
        if box.top <= feet_y + STEP_HEIGHT + _EPSILON:
            continue
        if box.bottom >= feet_y + PLAYER_HEIGHT - _EPSILON:
            continue
        if _horizontal_overlap(box, x, z):
            return False
    return True


def _gameplay_markers(layout: LevelLayout) -> list[tuple[str, object]]:
    markers: list[tuple[str, object]] = []
    if layout.spawn_position is not None:
        markers.append(("spawn", layout.spawn_position))
    if layout.exit_position is not None:
        markers.append(("exit", layout.exit_position))
    for label, positions in (
        ("melee enemy", layout.melee_spawns),
        ("ranged enemy", layout.ranged_spawns),
        ("exploder enemy", layout.exploder_spawns),
        ("ammo pickup", layout.ammo_spawns),
        ("health pickup", layout.health_spawns),
    ):
        markers.extend((label, position) for position in positions)
    return markers


def _validate_reachability(
    layout: LevelLayout,
    index: _BoxIndex,
    errors: list[str],
) -> None:
    """BFS over a one-metre grid, retaining the height of each nav state."""
    if layout.spawn_position is None or not index.boxes:
        return

    min_x = math.floor(min(box.min_x for box in index.boxes))
    max_x = math.ceil(max(box.max_x for box in index.boxes))
    min_z = math.floor(min(box.min_z for box in index.boxes))
    max_z = math.ceil(max(box.max_z for box in index.boxes))
    count_x = int(math.ceil((max_x - min_x) / NAV_CELL_SIZE)) + 1
    count_z = int(math.ceil((max_z - min_z) / NAV_CELL_SIZE)) + 1
    if count_x <= 0 or count_z <= 0 or count_x * count_z > 250_000:
        errors.append("navigation bounds are invalid or excessively large")
        return

    def cell_for(position) -> tuple[int, int]:
        return (
            round((float(position.x) - min_x) / NAV_CELL_SIZE),
            round((float(position.z) - min_z) / NAV_CELL_SIZE),
        )

    def in_bounds(cell: tuple[int, int]) -> bool:
        return 0 <= cell[0] < count_x and 0 <= cell[1] < count_z

    def center(cell: tuple[int, int]) -> tuple[float, float]:
        return (
            min_x + cell[0] * NAV_CELL_SIZE,
            min_z + cell[1] * NAV_CELL_SIZE,
        )

    support_cache: dict[tuple[int, int], tuple[float, ...]] = {}
    clear_cache: dict[tuple[int, int, float], bool] = {}

    def supports(cell: tuple[int, int]) -> tuple[float, ...]:
        if cell not in support_cache:
            x, z = center(cell)
            support_cache[cell] = tuple(index.support_tops(x, z))
        return support_cache[cell]

    def state_clear(cell: tuple[int, int], height: float) -> bool:
        key = (cell[0], cell[1], height)
        if key not in clear_cache:
            x, z = center(cell)
            clear_cache[key] = _walk_clear(index, x, z, height)
        return clear_cache[key]

    start_cell = cell_for(layout.spawn_position)
    if not in_bounds(start_cell):
        errors.append("spawn lies outside the navigation bounds")
        return
    spawn_y = float(layout.spawn_position.y)
    start_heights = [
        height for height in supports(start_cell)
        if abs(height - spawn_y) <= 0.06
        and state_clear(start_cell, height)
    ]
    if not start_heights:
        errors.append("spawn has no clear navigation cell")
        return

    start_states = [
        (start_cell[0], start_cell[1], height)
        for height in start_heights
    ]
    queue = deque(start_states)
    seen = set(start_states)
    reachable_cells = {start_cell}
    reachable_heights: dict[tuple[int, int], set[float]] = {
        start_cell: set(start_heights),
    }
    neighbours = ((1, 0), (-1, 0), (0, 1), (0, -1))

    while queue:
        cell_x, cell_z, height = queue.popleft()
        for delta_x, delta_z in neighbours:
            neighbour = (cell_x + delta_x, cell_z + delta_z)
            if not in_bounds(neighbour):
                continue
            for next_height in supports(neighbour):
                if next_height > height + STEP_HEIGHT + _EPSILON:
                    continue
                if next_height < height - MAX_STEP_DOWN - _EPSILON:
                    continue
                if not state_clear(neighbour, next_height):
                    continue
                state = (neighbour[0], neighbour[1], next_height)
                if state in seen:
                    continue
                seen.add(state)
                queue.append(state)
                reachable_cells.add(neighbour)
                reachable_heights.setdefault(neighbour, set()).add(next_height)

    targets = [("exit", layout.exit_position)]
    targets.extend(("ammo pickup", position) for position in layout.ammo_spawns)
    targets.extend(
        ("health pickup", position) for position in layout.health_spawns
    )
    targets.extend(("melee enemy", position) for position in layout.melee_spawns)
    targets.extend(
        ("ranged enemy", position) for position in layout.ranged_spawns
    )
    targets.extend(
        ("exploder enemy", position) for position in layout.exploder_spawns
    )
    for label, position in targets:
        if position is None:
            continue
        cell = cell_for(position)
        heights = reachable_heights.get(cell, set())
        if not any(
            abs(height - float(position.y)) <= 0.06 for height in heights
        ):
            errors.append(
                f"{label} at {_position_text(position)} is unreachable from spawn"
            )


def _position_text(position) -> str:
    return (
        f"({float(position.x):.2f}, {float(position.y):.2f}, "
        f"{float(position.z):.2f})"
    )


def _validate_spine_continuity(layout: LevelLayout, errors: list[str]) -> None:
    """Validate main spine corridors form a continuous chain from spawn to exit."""
    spine_corridors = [c for c in layout.corridors if c.corridor_id < 100]
    spine_corridors.sort(key=lambda c: c.corridor_id)

    if len(spine_corridors) != 5:
        errors.append(f"expected 5 main spine corridors, got {len(spine_corridors)}")
        return

    for i in range(len(spine_corridors) - 1):
        curr = spine_corridors[i]
        next_corridor = spine_corridors[i + 1]
        dx = float(curr.end.x) - float(next_corridor.start.x)
        dz = float(curr.end.z) - float(next_corridor.start.z)
        distance = math.sqrt(dx * dx + dz * dz)
        if distance > 0.1:
            errors.append(
                f"spine corridor {curr.corridor_id} end does not match "
                f"corridor {next_corridor.corridor_id} start "
                f"(gap: {distance:.3f} m)"
            )

    # Verify first corridor connects to spawn room (rooms[0])
    if layout.rooms:
        spawn_room = layout.rooms[0]
        first_corridor = spine_corridors[0]
        dx = float(spawn_room.center.x) - float(first_corridor.start.x)
        dz = float(spawn_room.center.z) - float(first_corridor.start.z)
        distance = math.sqrt(dx * dx + dz * dz)
        if distance > 2.0:  # Allow some tolerance for room center to corridor start
            errors.append(
                f"first spine corridor start is far from spawn room center "
                f"(distance: {distance:.2f} m)"
            )

    # Verify last corridor connects to exit room (rooms[-1])
    if layout.rooms:
        exit_room = layout.rooms[-1]
        last_corridor = spine_corridors[-1]
        dx = float(exit_room.center.x) - float(last_corridor.end.x)
        dz = float(exit_room.center.z) - float(last_corridor.end.z)
        distance = math.sqrt(dx * dx + dz * dz)
        if distance > 2.0:
            errors.append(
                f"last spine corridor end is far from exit room center "
                f"(distance: {distance:.2f} m)"
            )


def _compute_room_mouth(room: RoomSpec, corridor: CorridorSpec) -> glm.vec3:
    """Compute the mouth of the room where the corridor enters (at floor level y=0)."""
    dx = float(corridor.end.x) - float(corridor.start.x)
    dz = float(corridor.end.z) - float(corridor.start.z)
    dist = math.hypot(dx, dz)
    if dist < 0.01:
        return glm.vec3(float(room.center.x), 0.0, float(room.center.z))
    ux, uz = dx / dist, dz / dist
    if abs(ux) > abs(uz):
        half_extent = float(room.size.x) * 0.5
    else:
        half_extent = float(room.size.z) * 0.5
    mouth_x = float(room.center.x) - ux * half_extent
    mouth_z = float(room.center.z) - uz * half_extent
    return glm.vec3(mouth_x, 0.0, mouth_z)


def _validate_one_way_entries(layout: LevelLayout, errors: list[str]) -> None:
    """Validate first 3 encounter rooms have one_way_entry and barrier props at room mouths."""
    if len(layout.rooms) < 4:
        errors.append("not enough rooms to validate one-way entries")
        return

    # rooms[0] is spawn, rooms[1], rooms[2], rooms[3] are first 3 encounter rooms
    for i in range(1, 4):
        if i >= len(layout.rooms):
            break
        room = layout.rooms[i]
        if not room.one_way_entry:
            errors.append(
                f"room {room.room_id} (encounter room {i}) missing one_way_entry=True"
            )
            continue

        # Check for barrier prop at room entry
        entry_corridor = None
        for corridor in layout.corridors:
            if corridor.corridor_id == room.entry_corridor_id:
                entry_corridor = corridor
                break

        if entry_corridor is None:
            errors.append(
                f"room {room.room_id} has one_way_entry but no entry_corridor_id set"
            )
            continue

        # Compute the room mouth where corridor enters
        mouth = _compute_room_mouth(room, entry_corridor)

        # Check for the two flanking barrier props at the room mouth (within
        # 4.2 m of the computed mouth, at floor height).
        barrier_count = 0
        for prop in layout.props:
            if prop.prop_id in BARRIER_PROP_IDS:
                dx = float(prop.position.x) - float(mouth.x)
                dz = float(prop.position.z) - float(mouth.z)
                dy = float(prop.position.y)
                distance = math.sqrt(dx * dx + dz * dz)
                if distance <= 4.2 and abs(dy) <= 0.1:
                    barrier_count += 1

        if barrier_count < 2:
            errors.append(
                f"room {room.room_id} has one_way_entry but only "
                f"{barrier_count} barrier prop(s) found at room mouth "
                f"(corridor {room.entry_corridor_id})"
            )


def _validate_side_branches(layout: LevelLayout, errors: list[str]) -> None:
    """Validate side branch corridors and rooms."""
    side_corridors = [c for c in layout.corridors if c.corridor_id >= 1000]

    # No side branches before floor 3 (floor_index is 1-based)
    if layout.floor_index < 3 and side_corridors:
        errors.append(
            f"floor {layout.floor_index} has {len(side_corridors)} side branch(es) "
            f"but side branches only allowed from floor 3 onwards"
        )

    if len(side_corridors) > 2:
        errors.append(
            f"floor {layout.floor_index} has {len(side_corridors)} side branches, "
            f"maximum is 2"
        )

    side_rooms = [r for r in layout.rooms if r.encounter_type == "side_branch"]
    if len(side_rooms) != len(side_corridors):
        errors.append(
            f"side branch count mismatch: {len(side_corridors)} corridors "
            f"but {len(side_rooms)} side_branch rooms"
        )

    # Each side branch should be a dead end: 1 corridor + 1 room
    for room in side_rooms:
        if room.entry_corridor_id is None:
            errors.append(f"side branch room {room.room_id} has no entry_corridor_id")
        if room.exit_corridor_id is not None:
            errors.append(
                f"side branch room {room.room_id} has exit_corridor_id "
                f"(should be dead end)"
            )

    # Verify each side corridor connects to exactly one side room
    for corridor in side_corridors:
        connected_rooms = [
            r for r in side_rooms
            if r.entry_corridor_id == corridor.corridor_id
        ]
        if len(connected_rooms) != 1:
            errors.append(
                f"side corridor {corridor.corridor_id} connects to "
                f"{len(connected_rooms)} side branch rooms (expected 1)"
            )


def _validate_corridor_widths(layout: LevelLayout, errors: list[str]) -> None:
    """Validate all corridors meet minimum width requirement."""
    for corridor in layout.corridors:
        if corridor.width < 6.0 - _EPSILON:
            errors.append(
                f"corridor {corridor.corridor_id} width {corridor.width:.2f} "
                f"is below minimum 6.0 m"
            )


def _validate_linear_reachability(layout: LevelLayout, errors: list[str]) -> None:
    """Validate rooms are reachable in linear order from spawn to exit."""
    if not layout.rooms:
        errors.append("no rooms to validate linear reachability")
        return

    # Build adjacency from corridors
    corridor_by_id = {c.corridor_id: c for c in layout.corridors}
    room_by_id = {r.room_id: r for r in layout.rooms}

    # Expected order: rooms[0] (spawn) -> rooms[1] -> ... -> rooms[-1] (exit)
    for i in range(len(layout.rooms) - 1):
        current_room = layout.rooms[i]
        next_room = layout.rooms[i + 1]

        # Current room should have exit_corridor_id matching next room's entry_corridor_id
        if current_room.exit_corridor_id is None:
            errors.append(
                f"room {current_room.room_id} (index {i}) has no exit_corridor_id"
            )
            continue

        if next_room.entry_corridor_id is None:
            errors.append(
                f"room {next_room.room_id} (index {i+1}) has no entry_corridor_id"
            )
            continue

        if current_room.exit_corridor_id != next_room.entry_corridor_id:
            errors.append(
                f"room {current_room.room_id} exit_corridor_id "
                f"({current_room.exit_corridor_id}) does not match "
                f"room {next_room.room_id} entry_corridor_id "
                f"({next_room.entry_corridor_id})"
            )

        # Verify the corridor exists and connects the rooms
        corridor = corridor_by_id.get(current_room.exit_corridor_id)
        if corridor is None:
            errors.append(
                f"corridor {current_room.exit_corridor_id} connecting "
                f"rooms {current_room.room_id} and {next_room.room_id} not found"
            )

    # Verify no cycles before exit: each room (except exit) should have exactly
    # one exit corridor, and exit room should have none
    for i, room in enumerate(layout.rooms):
        if i == len(layout.rooms) - 1:
            # Exit room
            if room.exit_corridor_id is not None:
                errors.append(
                    f"exit room {room.room_id} should not have exit_corridor_id"
                )
        else:
            # All other rooms
            if room.exit_corridor_id is None:
                errors.append(
                    f"room {room.room_id} (index {i}) missing exit_corridor_id"
                )

    # Verify spawn room has no entry corridor
    spawn_room = layout.rooms[0]
    if spawn_room.entry_corridor_id is not None:
        errors.append(
            f"spawn room {spawn_room.room_id} should not have entry_corridor_id"
        )


def _box_contains_point(
    box: _IndexedBox,
    x: float,
    y: float,
    z: float,
) -> bool:
    return (
        box.min_x - _EPSILON <= x <= box.max_x + _EPSILON
        and box.min_z - _EPSILON <= z <= box.max_z + _EPSILON
        and box.bottom - _EPSILON <= y <= box.top + _EPSILON
    )


def _validate_corridor_sealing(
    layout: LevelLayout,
    index: _BoxIndex,
    errors: list[str],
) -> None:
    """Ensure corridor walls/floor/ceiling have no walk-out seams."""
    for corridor in layout.corridors:
        dx = float(corridor.end.x) - float(corridor.start.x)
        dz = float(corridor.end.z) - float(corridor.start.z)
        center_distance = math.hypot(dx, dz)
        if center_distance <= 0.01:
            errors.append(f"corridor {corridor.corridor_id} has zero length")
            continue
        ux, uz = dx / center_distance, dz / center_distance
        px, pz = -uz, ux
        horizontal = abs(ux) > abs(uz)

        # CorridorSpec.start/end are room centres; geometry runs edge-to-edge.
        first_room = (
            layout.rooms[corridor.corridor_id]
            if corridor.corridor_id < len(layout.rooms)
            else None
        )
        second_room = (
            layout.rooms[corridor.corridor_id + 1]
            if corridor.corridor_id + 1 < len(layout.rooms)
            else None
        )
        first_half = (
            float(first_room.size.x if horizontal else first_room.size.z) * 0.5
            if first_room is not None
            else 0.0
        )
        second_half = (
            float(second_room.size.x if horizontal else second_room.size.z) * 0.5
            if second_room is not None
            else 0.0
        )
        start_x = float(corridor.start.x) + ux * first_half
        start_z = float(corridor.start.z) + uz * first_half
        end_x = float(corridor.end.x) - ux * second_half
        end_z = float(corridor.end.z) - uz * second_half
        length = math.hypot(end_x - start_x, end_z - start_z)
        if length <= 0.01:
            errors.append(f"corridor {corridor.corridor_id} has no span")
            continue
        offset = float(corridor.width) * 0.5 + 0.25

        for side in (-1.0, 1.0):
            sample_count = max(2, int(length / 0.75))
            for sample in range(sample_count + 1):
                t = min(length - 0.05, max(0.05, length * sample / sample_count))
                x = start_x + ux * t + px * side * offset
                z = start_z + uz * t + pz * side * offset
                if not any(
                    _box_contains_point(box, x, 1.2, z)
                    for box in index.near(x, z)
                ):
                    errors.append(
                        f"corridor {corridor.corridor_id} side {side:+.0f} "
                        f"has a wall gap at {t:.2f} m"
                    )
                    break

        for sample in (0.5, length * 0.5, length - 0.5):
            if sample <= 0.0:
                continue
            x = start_x + ux * sample
            z = start_z + uz * sample
            if not any(
                _box_contains_point(box, x, -0.5, z)
                for box in index.near(x, z)
            ):
                errors.append(
                    f"corridor {corridor.corridor_id} has a floor gap "
                    f"at {sample:.2f} m"
                )
                break
        for sample in (0.5, length * 0.5, length - 0.5):
            if sample <= 0.0:
                continue
            x = start_x + ux * sample
            z = start_z + uz * sample
            if not any(
                _box_contains_point(
                    box, x, float(corridor.height) + 0.1, z
                )
                for box in index.near(x, z)
            ):
                errors.append(
                    f"corridor {corridor.corridor_id} has a ceiling gap "
                    f"at {sample:.2f} m"
                )
                break


def _validate_prop_placement(layout: LevelLayout, errors: list[str]) -> None:
    """Ensure floor props fit their room/corridor and do not block doorways."""
    rooms = layout.rooms
    corridors = layout.corridors
    for prop in layout.props:
        if prop.prop_id in LIGHT_PROP_IDS:
            continue
        y = float(prop.position.y)
        if y > 0.1:
            continue
        half_x, half_z = prop_footprint(
            prop.prop_id,
            float(prop.yaw_degrees),
            float(prop.scale),
        )
        x = float(prop.position.x)
        z = float(prop.position.z)

        room = next(
            (
                candidate for candidate in rooms
                if abs(x - float(candidate.center.x))
                <= float(candidate.size.x) * 0.5
                and abs(z - float(candidate.center.z))
                <= float(candidate.size.z) * 0.5
            ),
            None,
        )
        if room is not None:
            if (
                abs(x - float(room.center.x)) + half_x
                > float(room.size.x) * 0.5 - 0.05
                or abs(z - float(room.center.z)) + half_z
                > float(room.size.z) * 0.5 - 0.05
            ):
                errors.append(
                    f"prop {prop.prop_id} at ({x:.2f}, {z:.2f}) clips a "
                    f"room wall"
                )
            if prop.prop_id not in BARRIER_PROP_IDS:
                door_distance = math.inf
                for candidate in corridors:
                    start_matches = math.hypot(
                        float(candidate.start.x) - float(room.center.x),
                        float(candidate.start.z) - float(room.center.z),
                    ) <= 0.1
                    end_matches = math.hypot(
                        float(candidate.end.x) - float(room.center.x),
                        float(candidate.end.z) - float(room.center.z),
                    ) <= 0.1
                    if not (start_matches or end_matches):
                        continue
                    cdx = float(candidate.end.x) - float(candidate.start.x)
                    cdz = float(candidate.end.z) - float(candidate.start.z)
                    clength = math.hypot(cdx, cdz)
                    if clength <= 0.01:
                        continue
                    cux, cuz = cdx / clength, cdz / clength
                    half_extent = (
                        float(room.size.x) * 0.5
                        if abs(cux) > abs(cuz)
                        else float(room.size.z) * 0.5
                    )
                    sign = 1.0 if start_matches else -1.0
                    door = (
                        float(room.center.x) + sign * cux * half_extent,
                        float(room.center.z) + sign * cuz * half_extent,
                    )
                    door_distance = min(
                        door_distance,
                        math.hypot(x - door[0], z - door[1]),
                    )
                if door_distance < max(half_x, half_z) + 0.75:
                    errors.append(
                        f"prop {prop.prop_id} at ({x:.2f}, {z:.2f}) is too "
                        f"close to a doorway"
                    )
            continue

        corridor = None
        best_lateral = math.inf
        for candidate in corridors:
            cdx = float(candidate.end.x) - float(candidate.start.x)
            cdz = float(candidate.end.z) - float(candidate.start.z)
            center_distance = math.hypot(cdx, cdz)
            if center_distance <= 0.01:
                continue
            cux, cuz = cdx / center_distance, cdz / center_distance
            horizontal = abs(cux) > abs(cuz)
            first_room = (
                rooms[candidate.corridor_id]
                if candidate.corridor_id < len(rooms)
                else None
            )
            second_room = (
                rooms[candidate.corridor_id + 1]
                if candidate.corridor_id + 1 < len(rooms)
                else None
            )
            first_half = (
                float(first_room.size.x if horizontal else first_room.size.z) * 0.5
                if first_room is not None
                else 0.0
            )
            second_half = (
                float(second_room.size.x if horizontal else second_room.size.z) * 0.5
                if second_room is not None
                else 0.0
            )
            edge_start_x = float(candidate.start.x) + cux * first_half
            edge_start_z = float(candidate.start.z) + cuz * first_half
            edge_end_x = float(candidate.end.x) - cux * second_half
            edge_end_z = float(candidate.end.z) - cuz * second_half
            clength = math.hypot(edge_end_x - edge_start_x, edge_end_z - edge_start_z)
            if clength <= 0.01:
                continue
            along = (x - edge_start_x) * cux + (z - edge_start_z) * cuz
            lateral = (x - edge_start_x) * (-cuz) + (z - edge_start_z) * cux
            if -_EPSILON <= along <= clength + _EPSILON:
                if abs(lateral) < best_lateral:
                    best_lateral = abs(lateral)
                    corridor = (candidate, along, lateral, clength, cux, cuz)
        if corridor is None:
            errors.append(
                f"floor prop {prop.prop_id} at ({x:.2f}, {z:.2f}) is not "
                f"inside a room or corridor"
            )
            continue

        _, along, lateral, clength, cux, cuz = corridor
        longitudinal_half = half_x if abs(cux) > abs(cuz) else half_z
        lateral_half = half_z if abs(cux) > abs(cuz) else half_x
        if (
            along - longitudinal_half < 0.05
            or along + longitudinal_half > clength - 0.05
            or abs(lateral) + lateral_half
            > float(corridor[0].width) * 0.5 - 0.05
        ):
            errors.append(
                f"prop {prop.prop_id} at ({x:.2f}, {z:.2f}) clips a "
                f"corridor wall"
            )


def validate_layout(layout: LevelLayout) -> list[str]:
    """Return every detected layout error; an empty list means playable."""
    errors: list[str] = []
    if layout.spawn_position is None:
        errors.append("spawn is missing")
    if layout.exit_position is None:
        errors.append("exit is missing")
    if not 150 <= len(layout.boxes) <= 400:
        errors.append(f"box count {len(layout.boxes)} is outside 150-400")
    if not 4 <= len(layout.rooms) <= 6:
        errors.append(f"room count {len(layout.rooms)} is outside 4-6")
    if not math.isfinite(layout.route_length) or not (
        25.0 <= layout.route_length <= 320.0
    ):
        errors.append(
            f"route length {layout.route_length:.2f} is outside 25-320 m"
        )

    for box_index, box in enumerate(layout.boxes):
        values = (*box.position, *box.scale)
        if not all(math.isfinite(float(value)) for value in values):
            errors.append(f"box {box_index} has non-finite coordinates")
        if min(float(box.scale.x), float(box.scale.y), float(box.scale.z)) <= 0:
            errors.append(f"box {box_index} has a non-positive scale")
        if box.material not in range(8):
            errors.append(f"box {box_index} has invalid material {box.material}")

    index = _BoxIndex(layout.boxes)
    _validate_corridor_sealing(layout, index, errors)
    _validate_prop_placement(layout, errors)
    markers = _gameplay_markers(layout)
    for label, position in markers:
        coordinates = tuple(float(value) for value in position)
        if not all(math.isfinite(value) for value in coordinates):
            errors.append(f"{label} has non-finite coordinates")
            continue
        support = index.support_tops(float(position.x), float(position.z))
        if not any(abs(top - float(position.y)) <= 0.06 for top in support):
            errors.append(f"{label} at {_position_text(position)} is not on a floor")
        if not _marker_is_clear(index, position):
            errors.append(
                f"{label} at {_position_text(position)} lacks standing clearance"
            )

    if layout.spawn_position is not None:
        spawn = layout.spawn_position
        for label, positions in (
            ("melee", layout.melee_spawns),
            ("ranged", layout.ranged_spawns),
            ("exploder", layout.exploder_spawns),
        ):
            for position in positions:
                distance = math.sqrt(sum(
                    (float(position[axis]) - float(spawn[axis])) ** 2
                    for axis in range(3)
                ))
                if distance < 8.0 - _EPSILON:
                    errors.append(
                        f"{label} enemy at {_position_text(position)} is only "
                        f"{distance:.2f} m from spawn"
                    )

    if not layout.health_spawns:
        errors.append("at least one health pickup is required")
    if not 1 <= len(layout.ammo_spawns) <= 2:
        errors.append("one or two ammo pickups are required")
    enemy_count = (
        len(layout.melee_spawns)
        + len(layout.ranged_spawns)
        + len(layout.exploder_spawns)
    )
    if enemy_count < 12:
        errors.append(f"only {enemy_count} enemies; at least 12 are required")
    if enemy_count > 24:
        errors.append(f"{enemy_count} enemies exceeds the 24 cap")
    light_count = sum(
        prop.prop_id in LIGHT_PROP_IDS for prop in layout.props
    )
    if not 3 <= light_count <= 6:
        errors.append(f"light prop count {light_count} is outside 3-6")

    all_markers = list(markers)
    all_markers.extend(("prop", prop.position) for prop in layout.props)
    positions_seen: dict[tuple[float, float, float], str] = {}
    for label, position in all_markers:
        key = tuple(round(float(value), 3) for value in position)
        if key in positions_seen:
            errors.append(
                f"duplicate marker position {_position_text(position)}: "
                f"{positions_seen[key]} and {label}"
            )
        else:
            positions_seen[key] = label

    # New corridor-first validations
    _validate_spine_continuity(layout, errors)
    _validate_one_way_entries(layout, errors)
    _validate_side_branches(layout, errors)
    _validate_corridor_widths(layout, errors)
    _validate_linear_reachability(layout, errors)

    _validate_reachability(layout, index, errors)
    return errors