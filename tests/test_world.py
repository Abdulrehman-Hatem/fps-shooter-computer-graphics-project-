"""Focused tests for world geometry loading."""

import json
import tempfile
import unittest
from pathlib import Path

import glm

from src.game.collision import Collision
from src.game.level_config import ACTIVE_LEVEL, LEVELS_DIRECTORY
from src.game.world import World


class WorldTests(unittest.TestCase):
    def test_world_starts_without_loaded_geometry(self) -> None:
        world = World()

        self.assertEqual(world.boxes, [])
        self.assertEqual(world.slopes, [])
        self.assertIsNone(world.target_position)
        self.assertIsNone(world.spawn_position)

    def test_load_blockbench_cube_from_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            filepath = Path(temp_dir) / "level.bbmodel"
            filepath.write_text(
                json.dumps({
                    "elements": [
                        {"from": [-1, 2, 4], "to": [3, 6, 8]},
                    ],
                }),
                encoding="utf-8",
            )
            world = World()

            world.load_blockbench(str(filepath))

        position, scale, color = world.boxes[0]
        self.assertEqual(position, glm.vec3(1.0, 4.0, 6.0))
        self.assertEqual(scale, glm.vec3(4.0, 4.0, 4.0))
        self.assertEqual(color, glm.vec3(0.4, 0.4, 0.4))

    def test_load_current_blockbench_level_vertices(self) -> None:
        filepath = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "levels"
            / "test.bbmodel"
        )
        world = World()

        world.load_level(filepath)

        self.assertEqual(len(world.boxes), 42)
        position, scale, _ = world.boxes[0]
        self.assertEqual(position, glm.vec3(2.0, 1.0, 0.0))
        self.assertEqual(scale, glm.vec3(1.0, 2.0, 1.0))
        floor_position, floor_scale, _ = world.boxes[1]
        self.assertEqual(floor_position, glm.vec3(-34.0, -1.0, 9.0))
        self.assertEqual(floor_scale, glm.vec3(113.0, 2.0, 73.0))

    def test_load_original_test_area_from_level_asset(self) -> None:
        filepath = (
            Path(__file__).resolve().parents[1]
            / "assets"
            / "levels"
            / "original_test_area.json"
        )
        world = World()

        world.load_level(filepath)

        self.assertEqual(len(world.boxes), 14)
        self.assertEqual(len(world.slopes), 3)
        self.assertEqual(world.spawn_position, glm.vec3(0.0, 0.0, 8.0))
        self.assertEqual(world.target_position, glm.vec3(0.0, 1.0, 3.0))
        self.assertEqual(world.target_scale, glm.vec3(1.25, 1.25, 0.20))

    def test_loading_a_level_replaces_the_previous_level(self) -> None:
        levels_directory = Path(__file__).resolve().parents[1] / "assets" / "levels"
        world = World()
        world.load_level(levels_directory / "original_test_area.json")

        world.load_level(levels_directory / "test.bbmodel")

        self.assertEqual(len(world.boxes), 42)
        self.assertEqual(world.slopes, [])
        self.assertIsNone(world.target_position)
        self.assertIsNone(world.spawn_position)

    def test_selected_velocity_run_has_a_clear_spawn(self) -> None:
        world = World()
        world.load_level(LEVELS_DIRECTORY / ACTIVE_LEVEL)
        collision = Collision(world)

        self.assertEqual(len(world.slopes), 6)
        self.assertIsNotNone(world.spawn_position)
        spawn_position = glm.vec3(world.spawn_position)
        self.assertAlmostEqual(collision.ground_height(spawn_position), 0.24)
        self.assertTrue(
            collision.has_clear_standing_space(
                spawn_position,
                0.35,
                1.70,
            )
        )


if __name__ == "__main__":
    unittest.main()
