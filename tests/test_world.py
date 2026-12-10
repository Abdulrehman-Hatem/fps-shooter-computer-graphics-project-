"""Focused tests for world geometry loading."""

import json
import tempfile
import unittest
from pathlib import Path

import glm

from src.game.world.collision import Collision
from src.game.world.level_config import LEVELS_DIRECTORY
from src.game.world.level_layout import (
    DEFAULT_VISUAL_STYLE,
    BoxSpec,
    LevelLayout,
    PropSpec,
    Theme,
    VisualStyle,
)
from src.game.world.world import World


def _sample_theme() -> Theme:
    return Theme(
        theme_id="test_theme",
        name="Test Theme",
        style=VisualStyle(
            name="Test Style",
            fog_color=(0.10, 0.05, 0.02),
            fog_density=0.05,
            ambient_color=(0.20, 0.10, 0.05),
            light_color=(0.90, 0.40, 0.20),
            light_direction=(-0.2, 1.0, 0.3),
            clear_color=(0.05, 0.02, 0.01),
        ),
        wall_materials=(0, 1),
        floor_materials=(3,),
        ceiling_materials=(4,),
        accent_materials=(2, 7),
        archetypes=("pillar_hall",),
        enemy_weights={"melee": 1.0},
        light_props=("wall_torch_sconce",),
    )


def _sample_layout() -> LevelLayout:
    return LevelLayout(
        seed=1234,
        floor_index=2,
        floor_count=5,
        theme=_sample_theme(),
        boxes=[
            BoxSpec(glm.vec3(0.0, 1.0, 0.0), glm.vec3(10.0, 2.0, 10.0), 3),
            BoxSpec(glm.vec3(5.0, 2.0, 0.0), glm.vec3(1.0, 4.0, 1.0), 99),
            BoxSpec(glm.vec3(-5.0, 2.0, 0.0), glm.vec3(1.0, 4.0, 1.0), -4),
        ],
        spawn_position=glm.vec3(1.0, 0.0, 2.0),
        exit_position=glm.vec3(20.0, 0.0, 20.0),
        melee_spawns=[glm.vec3(8.0, 0.0, 8.0)],
        ranged_spawns=[glm.vec3(10.0, 0.0, 4.0)],
        exploder_spawns=[glm.vec3(12.0, 0.0, 6.0)],
        ammo_spawns=[glm.vec3(6.0, 0.0, 6.0)],
        health_spawns=[glm.vec3(7.0, 0.0, 7.0)],
        props=[
            PropSpec("wall_torch_sconce", glm.vec3(3.0, 1.5, 0.0), 90.0, 1.5),
        ],
        floor_y=0.0,
        kill_y=-18.5,
        route_length=42.0,
        generation_attempt=3,
    )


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


class WorldFromLayoutTests(unittest.TestCase):
    def test_default_visual_style_matches_the_level1_hardcoded_values(
        self,
    ) -> None:
        self.assertEqual(DEFAULT_VISUAL_STYLE.fog_color, (0.025, 0.03, 0.05))
        self.assertEqual(DEFAULT_VISUAL_STYLE.fog_density, 0.032)
        self.assertEqual(
            DEFAULT_VISUAL_STYLE.ambient_color,
            (0.09, 0.10, 0.14),
        )
        self.assertEqual(
            DEFAULT_VISUAL_STYLE.light_color,
            (0.64, 0.58, 0.50),
        )
        self.assertEqual(
            DEFAULT_VISUAL_STYLE.light_direction,
            (-0.4, 1.0, 0.7),
        )
        self.assertEqual(DEFAULT_VISUAL_STYLE.clear_color, (0.015, 0.018, 0.03))

    def test_world_starts_with_default_generated_state(self) -> None:
        world = World()

        self.assertEqual(world.box_materials, [])
        self.assertEqual(world.visual_style, DEFAULT_VISUAL_STYLE)
        self.assertIsNone(world.theme_name)
        self.assertEqual(world.generation_attempt, 0)

    def test_from_layout_maps_boxes_and_clamps_materials(self) -> None:
        world = World()

        world.from_layout(_sample_layout())

        self.assertEqual(len(world.boxes), 3)
        self.assertEqual(world.box_materials, [3, 7, 0])
        position, scale, color = world.boxes[0]
        self.assertEqual(position, glm.vec3(0.0, 1.0, 0.0))
        self.assertEqual(scale, glm.vec3(10.0, 2.0, 10.0))
        self.assertEqual(color, glm.vec3(*World.MATERIAL_PALETTE[3]))
        self.assertEqual(
            world.boxes[1][2],
            glm.vec3(*World.MATERIAL_PALETTE[7]),
        )
        self.assertEqual(
            world.boxes[2][2],
            glm.vec3(*World.MATERIAL_PALETTE[0]),
        )

    def test_from_layout_maps_spawns_exit_pickups_and_props(self) -> None:
        world = World()

        world.from_layout(_sample_layout())

        self.assertEqual(world.spawn_position, glm.vec3(1.0, 0.0, 2.0))
        self.assertEqual(world.level_exit_position, glm.vec3(20.0, 0.0, 20.0))
        self.assertEqual(world.melee_enemy_spawns, [glm.vec3(8.0, 0.0, 8.0)])
        self.assertEqual(world.ranged_enemy_spawns, [glm.vec3(10.0, 0.0, 4.0)])
        self.assertEqual(
            world.exploder_enemy_spawns,
            [glm.vec3(12.0, 0.0, 6.0)],
        )
        self.assertEqual(world.ammo_box_spawns, [glm.vec3(6.0, 0.0, 6.0)])
        self.assertEqual(world.health_pickup_spawns, [glm.vec3(7.0, 0.0, 7.0)])
        self.assertEqual(len(world.level_prop_spawns), 1)
        prop = world.level_prop_spawns[0]
        self.assertEqual(prop.prop_id, "wall_torch_sconce")
        self.assertEqual(prop.position, glm.vec3(3.0, 1.5, 0.0))
        self.assertEqual(prop.yaw_degrees, 90.0)
        self.assertEqual(prop.scale, 1.5)

    def test_from_layout_sets_bounds_style_theme_and_attempt(self) -> None:
        world = World()
        layout = _sample_layout()

        world.from_layout(layout)

        self.assertEqual(world.floor_y, 0.0)
        self.assertEqual(world.kill_y, -18.5)
        self.assertEqual(world.visual_style, layout.theme.style)
        self.assertEqual(world.theme_name, "Test Theme")
        self.assertEqual(world.generation_attempt, 3)

    def test_from_layout_clears_legacy_campaign_state(self) -> None:
        levels_directory = Path(__file__).resolve().parents[1] / "assets" / "levels"
        world = World()
        world.load_level(levels_directory / "original_test_area.json")
        self.assertIsNotNone(world.target_position)

        world.from_layout(_sample_layout())

        self.assertEqual(world.target_positions, [])
        self.assertEqual(world.named_target_positions, [])
        self.assertIsNone(world.target_position)
        self.assertIsNone(world.target_scale)
        self.assertEqual(world.target_colors, [])
        self.assertIsNone(world.target_color)
        self.assertEqual(world.target_hit_count, 0)
        self.assertEqual(world.slopes, [])
        self.assertEqual(world.prop_collision_boxes, [])

    def test_load_level_resets_generated_state(self) -> None:
        levels_directory = Path(__file__).resolve().parents[1] / "assets" / "levels"
        world = World()
        world.from_layout(_sample_layout())

        world.load_level(levels_directory / "test.bbmodel")

        self.assertEqual(world.box_materials, [])
        self.assertEqual(world.visual_style, DEFAULT_VISUAL_STYLE)
        self.assertIsNone(world.theme_name)
        self.assertEqual(world.generation_attempt, 0)

    def test_load_blockbench_resets_generated_state(self) -> None:
        levels_directory = Path(__file__).resolve().parents[1] / "assets" / "levels"
        world = World()
        world.from_layout(_sample_layout())

        world.load_blockbench(levels_directory / "test.bbmodel")

        self.assertEqual(world.box_materials, [])
        self.assertEqual(world.visual_style, DEFAULT_VISUAL_STYLE)
        self.assertIsNone(world.theme_name)
        self.assertEqual(world.generation_attempt, 0)


if __name__ == "__main__":
    unittest.main()
