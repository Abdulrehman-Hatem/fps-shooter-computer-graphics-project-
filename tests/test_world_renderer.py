"""Tests for world material metadata and CPU-side geometry helpers."""

import inspect
import json
import unittest
from pathlib import Path

import glm
from PIL import Image

from src.game.world.level_layout import (
    DEFAULT_VISUAL_STYLE,
    BoxSpec,
    LevelLayout,
    Theme,
    VisualStyle,
)
from src.game.world.world import World
from src.game.rendering.world_renderer import (
    MATERIALS_PATH,
    MARKER_NAMES,
    WorldRenderer,
)


def _generated_theme() -> Theme:
    return Theme(
        theme_id="renderer_test",
        name="Renderer Test",
        style=VisualStyle(),
        wall_materials=(0,),
        floor_materials=(3,),
        ceiling_materials=(4,),
        accent_materials=(7,),
        archetypes=("pillar_hall",),
        enemy_weights={"melee": 1.0},
        light_props=(),
    )


def _generated_world(box_materials: list[int] | None) -> World:
    layout = LevelLayout(
        seed=7,
        floor_index=1,
        floor_count=5,
        theme=_generated_theme(),
        boxes=[
            BoxSpec(glm.vec3(0.0, 1.0, 0.0), glm.vec3(4.0, 2.0, 4.0), 3),
            BoxSpec(glm.vec3(6.0, 1.0, 0.0), glm.vec3(2.0, 2.0, 2.0), 2),
        ],
        spawn_position=glm.vec3(0.0, 0.0, 0.0),
        exit_position=glm.vec3(10.0, 0.0, 10.0),
    )
    world = World()
    world.from_layout(layout)
    if box_materials is not None:
        world.box_materials = box_materials
    return world


class WorldRendererTests(unittest.TestCase):
    def test_material_manifest_covers_the_blockbench_palette(self) -> None:
        manifest = json.loads(MATERIALS_PATH.read_text(encoding="utf-8"))
        materials = manifest["materials"]

        self.assertEqual(
            {int(key) for key in materials},
            set(World.MATERIAL_PALETTE),
        )
        for material in materials.values():
            for key in ("albedo", "normal", "roughness"):
                image_path = MATERIALS_PATH.parent / material[key]
                self.assertTrue(image_path.is_file(), image_path)
                with Image.open(image_path) as image:
                    self.assertEqual(image.size, (256, 256))

    def test_axis_aligned_cube_produces_six_outward_faces(self) -> None:
        faces = WorldRenderer._cube_faces(
            glm.vec3(2.0, 3.0, 4.0),
            glm.vec3(2.0, 4.0, 6.0),
        )

        self.assertEqual(len(faces), 6)
        expected_normals = {
            "north": glm.vec3(0.0, 0.0, -1.0),
            "south": glm.vec3(0.0, 0.0, 1.0),
            "west": glm.vec3(-1.0, 0.0, 0.0),
            "east": glm.vec3(1.0, 0.0, 0.0),
            "up": glm.vec3(0.0, 1.0, 0.0),
            "down": glm.vec3(0.0, -1.0, 0.0),
        }
        for name, points, normal in faces:
            self.assertEqual(len(points), 4)
            self.assertAlmostEqual(
                glm.length(normal - expected_normals[name]),
                0.0,
            )

    def test_world_aligned_uvs_repeat_by_material_tile_size(self) -> None:
        renderer = WorldRenderer.__new__(WorldRenderer)
        points = [
            glm.vec3(0.0, 0.0, 0.0),
            glm.vec3(2.0, 0.0, 0.0),
            glm.vec3(2.0, 0.0, -2.0),
            glm.vec3(0.0, 0.0, -2.0),
        ]

        uvs = renderer._projected_uvs(
            points,
            glm.vec3(0.0, 1.0, 0.0),
            1.0,
            "up",
        )

        self.assertEqual(uvs, [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)])

    def test_only_named_gameplay_markers_are_filtered(self) -> None:
        self.assertIn("spawnpoint", MARKER_NAMES)
        self.assertIn("level exit", MARKER_NAMES)
        self.assertIn("level prop", MARKER_NAMES)
        self.assertNotIn("target", MARKER_NAMES)

    def test_default_visual_style_matches_the_legacy_hardcoded_values(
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

    def test_draw_accepts_an_optional_style_parameter(self) -> None:
        parameters = inspect.signature(WorldRenderer.draw).parameters

        self.assertIn("style", parameters)
        self.assertIsNone(parameters["style"].default)

    def test_generated_material_id_prefers_parallel_materials(self) -> None:
        color = glm.vec3(*World.MATERIAL_PALETTE[3])

        material_id = WorldRenderer._generated_material_id([5, 6], 1, color)

        self.assertEqual(material_id, 6)

    def test_generated_material_id_falls_back_to_nearest_colour(self) -> None:
        hazard_red = glm.vec3(*World.MATERIAL_PALETTE[2])

        self.assertEqual(
            WorldRenderer._generated_material_id([], 0, hazard_red),
            2,
        )
        self.assertEqual(
            WorldRenderer._generated_material_id([99], 0, hazard_red),
            2,
        )
        self.assertEqual(
            WorldRenderer._generated_material_id([2.5], 0, hazard_red),
            2,
        )
        self.assertEqual(
            WorldRenderer._generated_material_id([7], 5, hazard_red),
            2,
        )

    def test_load_generated_appends_every_box_with_layout_materials(
        self,
    ) -> None:
        renderer = WorldRenderer.__new__(WorldRenderer)
        renderer._batches = []
        cleared = []
        appended = []
        uploaded = []
        renderer._clear_batches = lambda: cleared.append(True)
        def fake_append_box(
            batches, albedos, position, scale, material_id, tint, f, t,
        ):
            appended.append((position, scale, material_id, tint))
            batches[(material_id, 0)] = []

        renderer._append_box = fake_append_box
        renderer._upload_batches = (
            lambda batches, albedos: uploaded.append(len(batches))
        )
        world = _generated_world(box_materials=[3, 2])

        renderer.load_generated(world)

        self.assertEqual(cleared, [True])
        self.assertEqual(len(appended), 2)
        self.assertEqual(appended[0][2], 3)
        self.assertEqual(appended[1][2], 2)
        self.assertEqual(appended[0][0], glm.vec3(0.0, 1.0, 0.0))
        # Generated geometry uses neutral tint; material textures carry the
        # palette, so tinting by the box colour would darken it twice.
        self.assertEqual(appended[0][3], glm.vec3(1.0))
        self.assertEqual(uploaded, [2])

    def test_load_generated_falls_back_when_materials_are_missing(
        self,
    ) -> None:
        renderer = WorldRenderer.__new__(WorldRenderer)
        renderer._batches = []
        appended = []
        renderer._clear_batches = lambda: None
        renderer._append_box = (
            lambda batches, albedos, position, scale, material_id, tint, f, t:
            appended.append(material_id)
        )
        renderer._upload_batches = lambda batches, albedos: None
        world = _generated_world(box_materials=None)
        world.box_materials = []

        renderer.load_generated(world)

        self.assertEqual(appended, [3, 2])


if __name__ == "__main__":
    unittest.main()
