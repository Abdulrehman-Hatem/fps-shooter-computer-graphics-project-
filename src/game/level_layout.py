"""Shared level-layout contracts for handcrafted and generated levels.

This module is deliberately free of OpenGL and GLFW. Both ``World`` and the
procedural generator use these dataclasses so a generated floor can be loaded
through exactly the same runtime path as a Blockbench level.

Keep this file stable: generation, rendering, and tests all depend on it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import glm


@dataclass(frozen=True)
class VisualStyle:
    """Per-floor presentation values.

    The defaults match the original hardcoded Level 1 look, so existing levels
    remain visually unchanged until a generator supplies a theme.
    """

    name: str = "Default"
    fog_color: tuple[float, float, float] = (0.025, 0.03, 0.05)
    fog_density: float = 0.032
    ambient_color: tuple[float, float, float] = (0.09, 0.10, 0.14)
    light_color: tuple[float, float, float] = (0.64, 0.58, 0.50)
    light_direction: tuple[float, float, float] = (-0.4, 1.0, 0.7)
    clear_color: tuple[float, float, float] = (0.015, 0.018, 0.03)
    # Empty for campaign/default levels. Generated floors use one of the
    # ``floor1`` ... ``floor5`` PSX texture sets registered in
    # ``src/game/psx_textures.py``.
    texture_set: str = ""


DEFAULT_VISUAL_STYLE = VisualStyle()


# Surface slots used by the PSX texture sets. ``BoxSpec.texture_slot`` must be
# one of these values for generated geometry to receive a per-floor texture.
TEXTURE_SLOTS: tuple[str, ...] = (
    "wall",
    "floor",
    "ceiling",
    "trim",
    "pillar",
    "door",
)


@dataclass(frozen=True)
class Theme:
    """A floor's identity: palette, fog, room archetypes, and enemy mix."""

    theme_id: str
    name: str
    style: VisualStyle
    wall_materials: tuple[int, ...]
    floor_materials: tuple[int, ...]
    ceiling_materials: tuple[int, ...]
    accent_materials: tuple[int, ...]
    archetypes: tuple[str, ...]
    enemy_weights: dict[str, float]
    light_props: tuple[str, ...]
    clutter_props: tuple[str, ...] = ()
    modifier: str | None = None
    intro_line: str = ""


@dataclass(frozen=True)
class CorridorSpec:
    """A corridor connecting rooms, with cover, lights, and patrol spawns."""

    corridor_id: int
    start: glm.vec3
    end: glm.vec3
    width: float
    height: float
    cover_props: tuple[PropSpec, ...]
    light_props: tuple[PropSpec, ...]
    patrol_spawns: tuple[glm.vec3, ...]


@dataclass(frozen=True)
class RoomSpec:
    """One generated room, kept for debugging and tests."""

    room_id: int
    center: glm.vec3
    size: glm.vec3
    archetype: str
    tags: tuple[str, ...] = ()
    encounter_type: str = ""
    entry_corridor_id: int | None = None
    exit_corridor_id: int | None = None
    one_way_entry: bool = False


@dataclass(frozen=True)
class BoxSpec:
    """A solid, axis-aligned render/collision box.

    ``material`` is a Blockbench palette index (0-7). ``texture_slot`` selects
    which per-floor PSX surface texture the renderer should use; it falls back
    to the legacy material texture when the floor has no texture set.
    """

    position: glm.vec3
    scale: glm.vec3
    material: int
    texture_slot: str = "wall"


@dataclass(frozen=True)
class PropSpec:
    """A marker-driven 3D prop placement."""

    prop_id: str
    position: glm.vec3
    yaw_degrees: float = 0.0
    scale: float = 1.0


@dataclass
class LevelLayout:
    """Everything required to build a playable floor in memory.

    ``World.from_layout`` maps these fields onto the existing ``World``
    attributes. The generator never writes files under ``assets/levels``.
    """

    seed: int
    floor_index: int
    floor_count: int
    theme: Theme
    boxes: list[BoxSpec]
    spawn_position: glm.vec3
    exit_position: glm.vec3
    melee_spawns: list[glm.vec3] = field(default_factory=list)
    ranged_spawns: list[glm.vec3] = field(default_factory=list)
    exploder_spawns: list[glm.vec3] = field(default_factory=list)
    ammo_spawns: list[glm.vec3] = field(default_factory=list)
    health_spawns: list[glm.vec3] = field(default_factory=list)
    props: list[PropSpec] = field(default_factory=list)
    rooms: list[RoomSpec] = field(default_factory=list)
    corridors: list[CorridorSpec] = field(default_factory=list)
    floor_y: float = 0.0
    kill_y: float = -20.0
    route_length: float = 0.0
    generation_attempt: int = 0