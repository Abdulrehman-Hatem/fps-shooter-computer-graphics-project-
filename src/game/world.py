"""Level geometry and target state, independent of rendering and GLFW."""

import json
from pathlib import Path

import glm


class World:
    """Holds the currently selected level's collision and render data."""

    def __init__(self) -> None:
        self.floor_y = 0.0
        self.boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]] = []
        self.slopes: list[tuple[glm.vec3, glm.vec3, float, glm.vec3]] = []
        self.target_position: glm.vec3 | None = None
        self.target_scale: glm.vec3 | None = None
        self.target_hit_count = 0
        self.target_colors: list[glm.vec3] = []
        self.target_color: glm.vec3 | None = None
        self.spawn_position: glm.vec3 | None = None

    def load_level(self, filepath: str | Path) -> None:
        path = Path(filepath)
        if path.suffix.lower() == ".bbmodel":
            blockbench_world = World()
            blockbench_world.load_blockbench(path)
            boxes = blockbench_world.boxes
            floor_y = 0.0
            slopes = []
            target = None
            spawn_position = None
        elif path.suffix.lower() == ".json":
            with path.open("r", encoding="utf-8") as level_file:
                data = json.load(level_file)
            if data.get("format") != "6shooter-level-v1":
                raise ValueError(f"Unsupported level JSON format: {path}")
            boxes = [
                (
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
            target = data.get("target")
            spawn_position = (
                glm.vec3(*data["spawn_position"])
                if "spawn_position" in data
                else None
            )
        else:
            raise ValueError(f"Unsupported level file extension: {path.suffix}")

        if target is None:
            target_position = None
            target_scale = None
            target_colors = []
            target_color = None
            target_hit_count = 0
        else:
            target_position = glm.vec3(*target["position"])
            target_scale = glm.vec3(*target["scale"])
            target_colors = [
                glm.vec3(*color) for color in target["colors"]
            ]
            target_color = glm.vec3(target_colors[0])
            target_hit_count = 0
            boxes.append((target_position, target_scale, target_color))

        self.floor_y = floor_y
        self.boxes = boxes
        self.slopes = slopes
        self.target_position = target_position
        self.target_scale = target_scale
        self.target_colors = target_colors
        self.target_color = target_color
        self.target_hit_count = target_hit_count
        self.spawn_position = spawn_position

    def load_blockbench(self, filepath: str | Path) -> None:
        UNIT_SCALE = 1.0
        with open(filepath, "r", encoding="utf-8") as level_file:
            data = json.load(level_file)

        self.boxes.extend(
            self._parse_blockbench_elements(data["elements"], UNIT_SCALE)
        )

    @staticmethod
    def _parse_blockbench_elements(
        elements: list[dict],
        unit_scale: float,
    ) -> list[tuple[glm.vec3, glm.vec3, glm.vec3]]:
        boxes = []
        for element in elements:
            if "from" in element and "to" in element:
                coordinates = (element["from"], element["to"])
                origin = (0.0, 0.0, 0.0)
            else:
                coordinates = element["vertices"].values()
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
            boxes.append((
                position,
                scale,
                glm.vec3(0.4, 0.4, 0.4),
            ))
        return boxes

    def hit_target(self) -> glm.vec3:
        if self.target_position is None or not self.target_colors:
            raise RuntimeError("The active level does not have a target.")

        self.target_hit_count += 1
        self.target_color = self.target_colors[
            self.target_hit_count % len(self.target_colors)
        ]
        for index, (position, scale, _) in enumerate(self.boxes):
            if glm.length(position - self.target_position) < 0.001:
                self.boxes[index] = (
                    position,
                    scale,
                    self.target_color,
                )
                break
        return self.target_color
