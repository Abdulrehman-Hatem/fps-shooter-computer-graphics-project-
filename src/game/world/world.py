"""Level geometry and target state, independent of rendering and GLFW."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import glm

from src.game.world.level_layout import (
    DEFAULT_VISUAL_STYLE,
    LevelLayout,
    VisualStyle,
)


@dataclass(frozen=True)
class LevelPropSpawn:
    prop_id: str
    position: glm.vec3
    yaw_degrees: float
    scale: float


class World:
    """Holds the currently selected level's collision and render data."""

    # Blockbench color index -> linear-ish RGB for the black/white/red palette.
    MATERIAL_PALETTE = {
        0: (0.30, 0.29, 0.27),  # concrete
        1: (0.40, 0.40, 0.40),  # metal default
        2: (0.55, 0.06, 0.05),  # hazard red
        3: (0.48, 0.47, 0.44),  # floor tile
        4: (0.20, 0.21, 0.23),  # ceiling
        5: (0.45, 0.16, 0.14),  # flesh
        6: (0.72, 0.70, 0.63),  # bone/trim
        7: (0.95, 0.28, 0.16),  # emissive
    }

    def __init__(self) -> None:
        self.floor_y = 0.0
        self.kill_y = -20.0
        self.boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]] = []
        self.slopes: list[tuple[glm.vec3, glm.vec3, float, glm.vec3]] = []
        self.melee_enemy_spawns: list[glm.vec3] = []
        self.ranged_enemy_spawns: list[glm.vec3] = []
        self.exploder_enemy_spawns: list[glm.vec3] = []
        self.level_prop_spawns: list[LevelPropSpawn] = []
        self.prop_collision_boxes: list[
            tuple[glm.vec3, glm.vec3, glm.vec3]
        ] = []
        self.ammo_box_spawns: list[glm.vec3] = []
        self.health_pickup_spawns: list[glm.vec3] = []
        self.level_exit_position: glm.vec3 | None = None
        self.target_positions: list[glm.vec3] = []
        self.named_target_positions: list[glm.vec3] = []
        self.target_position: glm.vec3 | None = None
        self.target_scale: glm.vec3 | None = None
        self.target_hit_count = 0
        self.target_colors: list[glm.vec3] = []
        self.target_color: glm.vec3 | None = None
        self.spawn_position: glm.vec3 | None = None
        # Generated-floor state. File loaders reset these so a generated
        # floor can never leak into a campaign level (or vice versa).
        self.box_materials: list[int] = []
        self.box_texture_slots: list[str] = []
        self.visual_style: VisualStyle = DEFAULT_VISUAL_STYLE
        self.theme_name: str | None = None
        self.generation_attempt: int = 0

    def _reset_generated_state(self) -> None:
        """Restore default generated-floor state before a file load."""
        self.box_materials = []
        self.box_texture_slots = []
        self.visual_style = DEFAULT_VISUAL_STYLE
        self.theme_name = None
        self.generation_attempt = 0

    @staticmethod
    def _normalize_marker_name(name: str) -> str:
        """Normalize Blockbench marker names for comparison."""
        return " ".join(
            name.strip().lower().replace("_", " ").replace("-", " ").split()
        )

    @staticmethod
    def is_playable_level(filepath: str | Path) -> bool:
        """Return True when a Blockbench file has a spawn point and an exit.

        Work-in-progress maps are kept on disk but are not advertised in the
        level selector until they are finishable.
        """
        path = Path(filepath)
        if path.suffix.lower() != ".bbmodel":
            return False
        try:
            with path.open("r", encoding="utf-8") as level_file:
                data = json.load(level_file)
        except (OSError, json.JSONDecodeError):
            return False

        names = {
            World._normalize_marker_name(element.get("name", ""))
            for element in data.get("elements", ())
        }
        return (
            ("spawn point" in names or "spawnpoint" in names)
            and "level exit" in names
        )

    def load_level(self, filepath: str | Path) -> None:
        path = Path(filepath)
        self._reset_generated_state()
        if path.suffix.lower() == ".bbmodel":
            self.load_blockbench(path)
            self.floor_y = 0.0
            self.slopes = []
            return
        elif path.suffix.lower() == ".json":
            with path.open("r", encoding="utf-8") as level_file:
                data = json.load(level_file)
            if data.get("format") != "6shooter-level-v1":
                raise ValueError(f"Unsupported level JSON format: {path}")
            named_boxes = [
                (
                    box.get("name", ""),
                    glm.vec3(*box["position"]),
                    glm.vec3(*box["scale"]),
                    glm.vec3(*box["color"]),
                )
                for box in data["boxes"]
            ]
            floor_y = data.get("floor_y", 0.0)
            slopes = [
                (
                    glm.vec3(*slope["position"]),
                    glm.vec3(*slope["scale"]),
                    glm.radians(slope["angle_degrees"]),
                    glm.vec3(*slope["color"]),
                )
                for slope in data.get("slopes", [])
            ]
            spawn_position = (
                glm.vec3(*data["spawn_position"])
                if "spawn_position" in data
                else None
            )
            target = data.get("target")
        else:
            raise ValueError(f"Unsupported level file extension: {path.suffix}")

        self._apply_named_boxes(named_boxes, spawn_position, target)
        self.floor_y = floor_y
        self.slopes = slopes
        self._update_bounds()

    def load_blockbench(self, filepath: str | Path) -> None:
        self._reset_generated_state()
        with Path(filepath).open("r", encoding="utf-8") as level_file:
            data = json.load(level_file)

        named_boxes = self._parse_blockbench_elements_with_names(
            data["elements"],
            unit_scale=1.0,
        )
        prop_spawns = self._parse_blockbench_props(
            data["elements"],
            unit_scale=1.0,
        )
        self._apply_named_boxes(named_boxes)
        self.level_prop_spawns = prop_spawns

    def from_layout(self, layout: LevelLayout) -> None:
        """Load an in-memory generated floor onto the existing fields.

        Box colours are derived from ``MATERIAL_PALETTE`` so legacy
        consumers (collision, raycasts) keep working unchanged. Legacy-only
        campaign state (targets, slopes, prop collision) is cleared; prop
        collision boxes are rebuilt by the app from ``level_prop_spawns``.
        """
        boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]] = []
        box_materials: list[int] = []
        box_texture_slots: list[str] = []
        for spec in layout.boxes:
            material = spec.material
            if not isinstance(material, int) or isinstance(material, bool):
                material = 1
            material = max(0, min(7, material))
            color = World.MATERIAL_PALETTE.get(
                material, World.MATERIAL_PALETTE[1]
            )
            boxes.append((
                glm.vec3(spec.position),
                glm.vec3(spec.scale),
                glm.vec3(*color),
            ))
            box_materials.append(material)
            box_texture_slots.append(spec.texture_slot)

        self.boxes = boxes
        self.box_materials = box_materials
        self.box_texture_slots = box_texture_slots
        self.spawn_position = glm.vec3(layout.spawn_position)
        self.level_exit_position = glm.vec3(layout.exit_position)
        self.melee_enemy_spawns = [
            glm.vec3(position) for position in layout.melee_spawns
        ]
        self.ranged_enemy_spawns = [
            glm.vec3(position) for position in layout.ranged_spawns
        ]
        self.exploder_enemy_spawns = [
            glm.vec3(position) for position in layout.exploder_spawns
        ]
        self.ammo_box_spawns = [
            glm.vec3(position) for position in layout.ammo_spawns
        ]
        self.health_pickup_spawns = [
            glm.vec3(position) for position in layout.health_spawns
        ]
        self.level_prop_spawns = [
            LevelPropSpawn(
                prop_id=prop.prop_id,
                position=glm.vec3(prop.position),
                yaw_degrees=prop.yaw_degrees,
                scale=prop.scale,
            )
            for prop in layout.props
        ]
        self.floor_y = layout.floor_y
        self.kill_y = layout.kill_y
        self.visual_style = layout.theme.style
        self.theme_name = layout.theme.name
        self.generation_attempt = layout.generation_attempt
        # Legacy campaign-only state must not leak into a generated floor.
        self.target_positions = []
        self.named_target_positions = []
        self.target_position = None
        self.target_scale = None
        self.target_hit_count = 0
        self.target_colors = []
        self.target_color = None
        self.slopes = []
        self.prop_collision_boxes = []

    @staticmethod
    def _parse_blockbench_props(
        elements: list[dict],
        unit_scale: float,
    ) -> list[LevelPropSpawn]:
        prop_spawns = []
        for element in elements:
            normalized_name = World._normalize_marker_name(
                element.get("name", "")
            )
            if normalized_name != "level prop":
                continue

            try:
                prop = element["prop"]
                prop_id = prop["id"]
                if not isinstance(prop_id, str):
                    raise TypeError("prop.id must be a string")
                prop_id = prop_id.strip()
                yaw_degrees = float(prop.get("yaw_degrees", 0.0))
                scale = float(prop.get("scale", 1.0))
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(
                    "Invalid level_prop marker: expected prop.id, "
                    "prop.yaw_degrees, and prop.scale"
                ) from error

            if not prop_id:
                raise ValueError(
                    "Invalid level_prop marker: prop.id must not be empty"
                )
            if not math.isfinite(yaw_degrees) or not math.isfinite(scale):
                raise ValueError(
                    "Invalid level_prop marker: yaw and scale must be finite"
                )
            if scale <= 0.0:
                raise ValueError(
                    "Invalid level_prop marker: prop.scale must be positive"
                )

            _, position, _, _ = (
                World._parse_blockbench_elements_with_names(
                    [element],
                    unit_scale,
                )[0]
            )
            prop_spawns.append(LevelPropSpawn(
                prop_id=prop_id,
                position=position,
                yaw_degrees=yaw_degrees,
                scale=scale,
            ))
        return prop_spawns

    def _apply_named_boxes(
        self,
        named_boxes: list[tuple[str, glm.vec3, glm.vec3, glm.vec3]],
        fallback_spawn_position: glm.vec3 | None = None,
        legacy_target: dict | None = None,
    ) -> None:
        boxes = []
        spawn_positions = []
        melee_enemy_spawns = []
        ranged_enemy_spawns = []
        exploder_enemy_spawns = []
        ammo_box_spawns = []
        health_pickup_spawns = []
        level_exit_position = None
        named_targets = []
        red = glm.vec3(1.0, 0.0, 0.0)

        for name, position, scale, color in named_boxes:
            normalized_name = World._normalize_marker_name(name)
            feet_position = glm.vec3(
                position.x,
                position.y - scale.y * 0.5,
                position.z,
            )
            if normalized_name in ("spawn point", "spawnpoint"):
                spawn_positions.append(feet_position)
            elif normalized_name == "melee enemy":
                melee_enemy_spawns.append(feet_position)
            elif normalized_name == "ranged enemy":
                ranged_enemy_spawns.append(feet_position)
            elif normalized_name == "exploder enemy":
                exploder_enemy_spawns.append(feet_position)
            elif normalized_name == "ammo box":
                ammo_box_spawns.append(feet_position)
            elif normalized_name == "health pickup":
                health_pickup_spawns.append(feet_position)
            elif normalized_name == "level exit":
                if level_exit_position is not None:
                    raise ValueError("A level can contain only one level exit")
                level_exit_position = feet_position
            elif normalized_name == "level prop":
                continue
            elif normalized_name == "target":
                named_targets.append((position, scale))
                boxes.append((position, scale, red))
            else:
                boxes.append((position, scale, color))

        if len(spawn_positions) > 1:
            raise ValueError("A level can contain only one spawn point")

        legacy_target_position = None
        legacy_target_scale = None
        legacy_target_colors = []
        if legacy_target is not None:
            legacy_target_position = glm.vec3(*legacy_target["position"])
            legacy_target_scale = glm.vec3(*legacy_target["scale"])
            legacy_target_colors = [
                glm.vec3(*color) for color in legacy_target["colors"]
            ]
            if not any(
                glm.length(position - legacy_target_position) < 0.001
                for position, _ in named_targets
            ):
                boxes.append((
                    legacy_target_position,
                    legacy_target_scale,
                    glm.vec3(legacy_target_colors[0]),
                ))

        named_target_positions = [
            glm.vec3(position) for position, _ in named_targets
        ]
        target_positions = list(named_target_positions)
        if (
            legacy_target_position is not None
            and not any(
                glm.length(position - legacy_target_position) < 0.001
                for position in target_positions
            )
        ):
            target_positions.append(legacy_target_position)

        if named_targets:
            target_position, target_scale = named_targets[0]
            target_color = red
        elif legacy_target_position is not None:
            target_position = legacy_target_position
            target_scale = legacy_target_scale
            target_color = glm.vec3(legacy_target_colors[0])
        else:
            target_position = None
            target_scale = None
            target_color = None

        self.boxes = boxes
        self.spawn_position = (
            spawn_positions[0]
            if spawn_positions
            else fallback_spawn_position
        )
        self.melee_enemy_spawns = melee_enemy_spawns
        self.ranged_enemy_spawns = ranged_enemy_spawns
        self.exploder_enemy_spawns = exploder_enemy_spawns
        self.level_prop_spawns = []
        self.prop_collision_boxes = []
        self.ammo_box_spawns = ammo_box_spawns
        self.health_pickup_spawns = health_pickup_spawns
        self.level_exit_position = level_exit_position
        self.named_target_positions = named_target_positions
        self.target_positions = target_positions
        self.target_position = target_position
        self.target_scale = target_scale
        self.target_colors = (
            legacy_target_colors
            if legacy_target_colors
            else ([glm.vec3(red)] if named_targets else [])
        )
        self.target_color = target_color
        self.target_hit_count = 0
        self._update_bounds()

    def _update_bounds(self) -> None:
        """Compute the death plane below the lowest level geometry."""
        lowest_y = self.floor_y
        for position, scale, _ in self.boxes:
            lowest_y = min(lowest_y, position.y - scale.y * 0.5)
        for position, scale, _angle, _ in self.slopes:
            lowest_y = min(lowest_y, position.y - scale.y * 0.5)
        self.kill_y = lowest_y - 20.0

    @staticmethod
    def _parse_blockbench_elements(
        elements: list[dict],
        unit_scale: float,
    ) -> list[tuple[glm.vec3, glm.vec3, glm.vec3]]:
        return [
            (position, scale, color)
            for _, position, scale, color
            in World._parse_blockbench_elements_with_names(elements, unit_scale)
        ]

    @staticmethod
    def _parse_blockbench_elements_with_names(
        elements: list[dict],
        unit_scale: float,
    ) -> list[tuple[str, glm.vec3, glm.vec3, glm.vec3]]:
        named_boxes = []
        for element in elements:
            if "from" in element and "to" in element:
                coordinates = [element["from"], element["to"]]
                origin = (0.0, 0.0, 0.0)
            else:
                coordinates = list(element["vertices"].values())
                origin = element.get("origin", (0.0, 0.0, 0.0))

            minimum = [
                min(vertex[axis] + origin[axis] for vertex in coordinates)
                for axis in range(3)
            ]
            maximum = [
                max(vertex[axis] + origin[axis] for vertex in coordinates)
                for axis in range(3)
            ]
            position = glm.vec3(*(
                (minimum[axis] + maximum[axis]) * 0.5 * unit_scale
                for axis in range(3)
            ))
            scale = glm.vec3(*(
                (maximum[axis] - minimum[axis]) * unit_scale
                for axis in range(3)
            ))
            color_index = element.get("color", 1)
            if not isinstance(color_index, int):
                color_index = 1
            color = World.MATERIAL_PALETTE.get(color_index, (0.4, 0.4, 0.4))
            named_boxes.append((
                element.get("name", ""),
                position,
                scale,
                glm.vec3(*color),
            ))
        return named_boxes

    def is_target_box(self, position: glm.vec3) -> bool:
        return any(
            glm.length(target_position - position) < 0.001
            for target_position in self.target_positions
        )

    def hit_target(self, position: glm.vec3 | None = None) -> glm.vec3:
        if not self.target_positions or not self.target_colors:
            raise RuntimeError("The active level does not have a target.")

        hit_position = (
            glm.vec3(position)
            if position is not None
            else glm.vec3(self.target_position)
        )
        self.target_hit_count += 1
        if any(
            glm.length(target_position - hit_position) < 0.001
            for target_position in self.named_target_positions
        ):
            self.target_color = glm.vec3(1.0, 0.0, 0.0)
            return self.target_color

        self.target_color = self.target_colors[
            self.target_hit_count % len(self.target_colors)
        ]
        for index, (position, scale, _) in enumerate(self.boxes):
            if glm.length(position - hit_position) < 0.001:
                self.boxes[index] = (
                    position,
                    scale,
                    self.target_color,
                )
                break
        return self.target_color
