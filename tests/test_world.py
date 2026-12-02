"""Focused tests for world geometry loading."""

import json
import tempfile
import unittest
from pathlib import Path

import glm

from src.game.collision import Collision
from src.game.level_config import LEVELS_DIRECTORY
from src.game.world import World


class WorldTests(unittest.TestCase):
    def test_world_starts_without_loaded_geometry(self) -> None:
        world = World()

        self.assertEqual(world.boxes, [])
        self.assertEqual(world.slopes, [])
        self.assertEqual(world.level_prop_spawns, [])
        self.assertIsNone(world.target_position)
        self.assertIsNone(world.spawn_position)

    def test_blockbench_level_prop_marker_is_loaded_without_geometry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            filepath = Path(temp_dir) / "prop-level.bbmodel"
            filepath.write_text(
                json.dumps({
                    "elements": [
                        {
                            "name": "level_prop",
                            "from": [1, 2, 3],
                            "to": [3, 4, 5],
                            "prop": {
                                "id": "wall_torch_sconce",
                                "yaw_degrees": -90.0,
                                "scale": 1.25,
                            },
                        },
                        {
                            "name": "wall",
                            "from": [2, 0, 2],
                            "to": [4, 3, 4],
                        },
                    ],
                }),
                encoding="utf-8",
            )
            world = World()

            world.load_blockbench(filepath)

        self.assertEqual(len(world.boxes), 1)
        self.assertEqual(len(world.level_prop_spawns), 1)
        prop = world.level_prop_spawns[0]
        self.assertEqual(prop.prop_id, "wall_torch_sconce")
        self.assertEqual(prop.position, glm.vec3(2.0, 3.0, 4.0))
        self.assertEqual(prop.yaw_degrees, -90.0)
        self.assertEqual(prop.scale, 1.25)

    def test_blockbench_level_prop_requires_a_positive_scale(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            filepath = Path(temp_dir) / "invalid-prop.bbmodel"
            filepath.write_text(
                json.dumps({
                    "elements": [
                        {
                            "name": "level_prop",
                            "from": [0, 3, 0],
                            "to": [1, 4, 1],
                            "prop": {"id": "portable_tripod_worklight", "scale": 0},
                        },
                    ],
                }),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "scale must be positive"):
                World().load_blockbench(filepath)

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

    def test_json_named_boxes_spawn_entities_and_hide_markers(self) -> None:
        level_data = {
            "format": "6shooter-level-v1",
            "spawn_position": [9.0, 0.0, 9.0],
            "boxes": [
                {
                    "name": "spawn point",
                    "position": [1.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "melee_enemy",
                    "position": [3.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "ranged_enemy",
                    "position": [5.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "exploder_enemy",
                    "position": [4.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "ammo_box",
                    "position": [6.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "health_pickup",
                    "position": [8.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "level_exit",
                    "position": [10.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
                {
                    "name": "target",
                    "position": [7.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.0, 1.0, 0.0],
                },
                {
                    "name": "wall",
                    "position": [9.0, 1.0, 2.0],
                    "scale": [1.0, 2.0, 1.0],
                    "color": [0.4, 0.4, 0.4],
                },
            ],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            filepath = Path(temp_dir) / "named-level.json"
            filepath.write_text(json.dumps(level_data), encoding="utf-8")
            world = World()

            world.load_level(filepath)

        self.assertEqual(world.spawn_position, glm.vec3(1.0, 0.0, 2.0))
        self.assertEqual(world.melee_enemy_spawns, [glm.vec3(3.0, 0.0, 2.0)])
        self.assertEqual(world.ranged_enemy_spawns, [glm.vec3(5.0, 0.0, 2.0)])
        self.assertEqual(
            world.exploder_enemy_spawns,
            [glm.vec3(4.0, 0.0, 2.0)],
        )
        self.assertEqual(world.ammo_box_spawns, [glm.vec3(6.0, 0.0, 2.0)])
        self.assertEqual(
            world.health_pickup_spawns,
            [glm.vec3(8.0, 0.0, 2.0)],
        )
        self.assertEqual(world.level_exit_position, glm.vec3(10.0, 0.0, 2.0))
        self.assertEqual(len(world.boxes), 2)
        self.assertEqual(world.boxes[0][2], glm.vec3(1.0, 0.0, 0.0))
        self.assertTrue(world.is_target_box(glm.vec3(7.0, 1.0, 2.0)))
        self.assertEqual(
            world.hit_target(glm.vec3(7.0, 1.0, 2.0)),
            glm.vec3(1.0, 0.0, 0.0),
        )

    def test_blockbench_named_markers_are_processed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            filepath = Path(temp_dir) / "named-level.bbmodel"
            filepath.write_text(
                json.dumps({
                    "elements": [
                        {
                            "name": "spawnpoint",
                            "from": [0, 0, 0],
                            "to": [1, 2, 1],
                        },
                        {
                            "name": "melee_enemy",
                            "from": [2, 0, 0],
                            "to": [3, 2, 1],
                        },
                        {
                            "name": "ranged_enemy",
                            "from": [4, 0, 0],
                            "to": [5, 2, 1],
                        },
                        {
                            "name": "target",
                            "from": [6, 0, 0],
                            "to": [7, 2, 1],
                        },
                        {
                            "name": "wall",
                            "from": [8, 0, 0],
                            "to": [9, 2, 1],
                        },
                    ],
                }),
                encoding="utf-8",
            )
            world = World()

            world.load_level(filepath)

        self.assertEqual(world.spawn_position, glm.vec3(0.5, 0.0, 0.5))
        self.assertEqual(world.melee_enemy_spawns, [glm.vec3(2.5, 0.0, 0.5)])
        self.assertEqual(world.ranged_enemy_spawns, [glm.vec3(4.5, 0.0, 0.5)])
        self.assertEqual(len(world.boxes), 2)
        self.assertEqual(world.boxes[0][2], glm.vec3(1.0, 0.0, 0.0))

    def test_duplicate_spawn_point_markers_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            filepath = Path(temp_dir) / "duplicate-spawns.json"
            filepath.write_text(
                json.dumps({
                    "format": "6shooter-level-v1",
                    "boxes": [
                        {
                            "name": "spawn point",
                            "position": [0.0, 1.0, 0.0],
                            "scale": [1.0, 2.0, 1.0],
                            "color": [0.4, 0.4, 0.4],
                        },
                        {
                            "name": "spawnpoint",
                            "position": [2.0, 1.0, 0.0],
                            "scale": [1.0, 2.0, 1.0],
                            "color": [0.4, 0.4, 0.4],
                        },
                    ],
                }),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "only one spawn point"):
                World().load_level(filepath)

    def test_loading_a_level_replaces_the_previous_level(self) -> None:
        levels_directory = Path(__file__).resolve().parents[1] / "assets" / "levels"
        world = World()
        world.load_level(levels_directory / "original_test_area.json")

        world.load_level(levels_directory / "test.bbmodel")

        self.assertEqual(len(world.boxes), 42)
        self.assertEqual(world.slopes, [])
        self.assertIsNone(world.target_position)
        self.assertIsNone(world.spawn_position)

    def test_velocity_run_has_a_clear_spawn(self) -> None:
        world = World()
        world.load_level(LEVELS_DIRECTORY / "copilot" / "velocity_run.json")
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
