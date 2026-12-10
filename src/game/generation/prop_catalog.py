"""Pure metadata about the 15 procedural props used by generated floors.

The meshes and collision AABBs live in :mod:`src.game.world.level_props_3d`, which
imports OpenGL.  The generator and validator only need the footprint of each
prop, so this module keeps that data dependency-free and importable in tests
without a GL context.

Half extents are the largest local X/Z extents of the authored AABBs at scale
1.0.  Rotated props use :func:`prop_footprint` to swap the axes.
"""

from __future__ import annotations

import math


LIGHT_PROP_IDS = frozenset((
    "caged_ceiling_pendant",
    "industrial_flood_bar",
    "wall_torch_sconce",
    "sacrificial_floor_brazier",
    "portable_tripod_worklight",
))

BARRIER_PROP_IDS = frozenset((
    "barbed_iron_barricade",
    "corroded_pipe_cluster",
    "chained_stone_coffin",
    "volatile_plasma_canister",
    "sacrificial_blood_altar",
    "skull_cairn_totem",
))

# prop_id -> (half_extent_x, half_extent_z) at scale 1.0, yaw 0.
PROP_HALF_EXTENTS: dict[str, tuple[float, float]] = {
    "caged_ceiling_pendant": (0.24, 0.24),
    "industrial_flood_bar": (0.78, 0.22),
    "wall_torch_sconce": (0.15, 0.50),
    "sacrificial_floor_brazier": (0.42, 0.42),
    "portable_tripod_worklight": (0.38, 0.38),
    "volatile_plasma_canister": (0.24, 0.24),
    "skull_cairn_totem": (0.34, 0.34),
    "rusted_ammo_crate": (0.46, 0.46),
    "chained_stone_coffin": (0.48, 1.03),
    "corroded_pipe_cluster": (0.50, 0.24),
    "barbed_iron_barricade": (1.05, 0.36),
    "sacrificial_blood_altar": (1.20, 0.75),
    "broken_catacomb_pillar": (0.62, 0.62),
    "abyssal_obelisk_monolith": (0.75, 0.75),
    "iron_archway_gate": (1.85, 0.45),
}


def prop_footprint(
    prop_id: str,
    yaw_degrees: float = 0.0,
    scale: float = 1.0,
) -> tuple[float, float]:
    """Return the world-space half extents (x, z) of a prop's footprint."""
    half_x, half_z = PROP_HALF_EXTENTS.get(prop_id, (0.5, 0.5))
    quarter_turn = int(round(float(yaw_degrees) / 90.0)) % 4
    if quarter_turn % 2:
        half_x, half_z = half_z, half_x
    return abs(half_x * float(scale)), abs(half_z * float(scale))


def prop_radius(
    prop_id: str,
    yaw_degrees: float = 0.0,
    scale: float = 1.0,
) -> float:
    """Conservative circular radius for centre-to-centre placement checks."""
    half_x, half_z = prop_footprint(prop_id, yaw_degrees, scale)
    return math.hypot(half_x, half_z)
