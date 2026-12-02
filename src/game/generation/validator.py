"""Headless structural and navigation checks for generated layouts."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math

from src.game.level_layout import BoxSpec, LevelLayout


PLAYER_RADIUS = 0.35
PLAYER_HEIGHT = 1.8
STEP_HEIGHT = 0.5
MAX_STEP_DOWN = 1.0
NAV_CELL_SIZE = 1.0
_EPSILON = 1.0e-5
_LIGHT_PROP_IDS = frozenset((
    "caged_ceiling_pendant",
    "industrial_flood_bar",
    "wall_torch_sconce",
    "sacrificial_floor_brazier",
    "portable_tripod_worklight",
))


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


def validate_layout(layout: LevelLayout) -> list[str]:
    """Return every detected layout error; an empty list means playable."""
    errors: list[str] = []
    if layout.spawn_position is None:
        errors.append("spawn is missing")
    if layout.exit_position is None:
        errors.append("exit is missing")
    if not 150 <= len(layout.boxes) <= 450:
        errors.append(f"box count {len(layout.boxes)} is outside 150-450")
    if not 10 <= len(layout.rooms) <= 14:
        errors.append(f"room count {len(layout.rooms)} is outside 10-14")
    if not math.isfinite(layout.route_length) or not (
        25.0 <= layout.route_length <= 160.0
    ):
        errors.append(
            f"route length {layout.route_length:.2f} is outside 25-160 m"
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
    light_count = sum(
        prop.prop_id in _LIGHT_PROP_IDS for prop in layout.props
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

    _validate_reachability(layout, index, errors)
    return errors
