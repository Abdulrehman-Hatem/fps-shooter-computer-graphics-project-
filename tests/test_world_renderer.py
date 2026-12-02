"""Tests for world material metadata and CPU-side geometry helpers."""

import json
import unittest
from pathlib import Path

import glm
from PIL import Image

from src.game.world import World
from src.game.world_renderer import (
    MATERIALS_PATH,
    MARKER_NAMES,
    WorldRenderer,
)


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


if __name__ == "__main__":
    unittest.main()
