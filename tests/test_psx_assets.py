"""Headless tests for the imported PSX textures, meshes, and animation data."""

import unittest
from pathlib import Path

import glm
import numpy as np

from src.game.generation import generate_floor, theme_for_floor
from src.game.generation.themes import FLOOR_THEMES
from src.game.world.level_layout import (
    TEXTURE_SLOTS,
    BoxSpec,
    LevelLayout,
    Theme,
    VisualStyle,
)
from src.game.rendering.psx_models import (
    STATE_TO_CLIP,
    load_enemy_asset,
    load_obj_groups,
    load_pickup_asset,
    sample_enemy_pose,
)
from src.game.rendering.psx_textures import (
    FLOOR_TEXTURE_SETS,
    TILE_SIZE_BY_SLOT,
    TEXTURE_SETS,
    has_texture_set,
    texture_path,
)
from src.game.world.world import World
from src.game.rendering.world_renderer import WorldRenderer


class PsxTextureRegistryTests(unittest.TestCase):
    def test_five_floor_sets_with_every_surface_slot(self) -> None:
        self.assertEqual(FLOOR_TEXTURE_SETS, ("floor1", "floor2", "floor3", "floor4", "floor5"))
        for texture_set in FLOOR_TEXTURE_SETS:
            self.assertTrue(has_texture_set(texture_set))
            self.assertEqual(
                set(TEXTURE_SETS[texture_set]),
                set(TEXTURE_SLOTS),
            )
            for slot in TEXTURE_SLOTS:
                path = texture_path(texture_set, slot)
                self.assertIsNotNone(path)
                self.assertTrue(path.is_file(), path)

    def test_tile_sizes_are_positive_metres(self) -> None:
        self.assertEqual(set(TILE_SIZE_BY_SLOT), set(TEXTURE_SLOTS))
        for slot, size in TILE_SIZE_BY_SLOT.items():
            self.assertGreater(size, 0.0, slot)

    def test_unknown_set_or_slot_returns_none(self) -> None:
        self.assertIsNone(texture_path("", "wall"))
        self.assertIsNone(texture_path("floor9", "wall"))
        self.assertIsNone(texture_path("floor1", "mystery"))
        self.assertFalse(has_texture_set(""))


class ObjMeshTests(unittest.TestCase):
    def test_enemy_obj_groups_match_the_rig_bones(self) -> None:
        for kind in ("melee", "ranged", "exploder"):
            with self.subTest(kind=kind):
                asset = load_enemy_asset(kind)
                self.assertEqual(
                    set(asset.meshes),
                    {bone.name for bone in asset.bones},
                )
                for verts in asset.meshes.values():
                    self.assertEqual(verts.ndim, 2)
                    self.assertEqual(verts.shape[1], 8)
                    self.assertGreater(verts.shape[0], 0)
                    self.assertEqual(verts.shape[0] % 3, 0)
                    self.assertTrue(np.isfinite(verts).all())

    def test_obj_uvs_are_normalised_and_v_flipped_for_upload(self) -> None:
        path = Path("assets/models/psx/melee_buff_zombie.obj")
        groups = load_obj_groups(path)
        uvs = np.vstack(list(groups.values()))[:, 6:8]
        self.assertGreaterEqual(float(uvs.min()), 0.0)
        self.assertLessEqual(float(uvs.max()), 1.0)

        # The source OBJ uses the OpenGL bottom-left origin; the loader flips v
        # to match textures uploaded top-row-first. Spot-check the first vt.
        raw_uvs = [
            tuple(float(value) for value in line.split()[1:3])
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("vt ")
        ]
        loaded = {
            (round(float(u), 5), round(float(v), 5))
            for verts in groups.values()
            for u, v in verts[:, 6:8]
        }
        expected_first = (round(raw_uvs[0][0], 5), round(1.0 - raw_uvs[0][1], 5))
        self.assertIn(expected_first, loaded)

    def test_pickup_meshes_are_normalised_to_the_ground_and_centred(self) -> None:
        for kind in ("health", "ammo"):
            with self.subTest(kind=kind):
                asset = load_pickup_asset(kind)
                positions = asset.vertices[:, 0:3]
                self.assertAlmostEqual(float(positions[:, 1].min()), 0.0, places=5)
                self.assertAlmostEqual(
                    (float(positions[:, 0].min()) + float(positions[:, 0].max())) * 0.5,
                    0.0,
                    places=5,
                )
                self.assertAlmostEqual(
                    (float(positions[:, 2].min()) + float(positions[:, 2].max())) * 0.5,
                    0.0,
                    places=5,
                )


class EnemyRigTests(unittest.TestCase):
    def test_bones_form_the_expected_eight_node_hierarchy(self) -> None:
        expected = [
            ("Pelvis", None),
            ("Torso", 0),
            ("Head", 1),
            ("Special", 1),
            ("LeftThigh", 0),
            ("LeftShin", 4),
            ("RightThigh", 0),
            ("RightShin", 6),
        ]
        for kind in ("melee", "ranged", "exploder"):
            with self.subTest(kind=kind):
                asset = load_enemy_asset(kind)
                self.assertEqual(
                    [(bone.name, bone.parent) for bone in asset.bones],
                    expected,
                )
                for bone in asset.bones:
                    if bone.parent is not None:
                        self.assertLess(bone.parent, len(asset.bones))

    def test_all_five_animation_clips_exist(self) -> None:
        for kind in ("melee", "ranged", "exploder"):
            with self.subTest(kind=kind):
                asset = load_enemy_asset(kind)
                self.assertEqual(
                    set(asset.clips),
                    {"idle", "walk", "attack", "hit", "death"},
                )
                self.assertEqual(asset.clips["idle"].loop, "loop")
                self.assertEqual(asset.clips["walk"].loop, "loop")
                self.assertEqual(asset.clips["death"].loop, "hold")
                self.assertGreater(asset.clips["idle"].length, 0.0)

    def test_state_names_map_to_the_source_clips(self) -> None:
        self.assertEqual(
            STATE_TO_CLIP,
            {
                "idle": "idle",
                "walk": "walk",
                "attack": "attack",
                "hit": "hit",
                "die": "death",
            },
        )

    def test_sample_pose_returns_every_bone_with_rest_pivots(self) -> None:
        asset = load_enemy_asset("melee")
        pose = sample_enemy_pose(asset, "idle", 0.0)
        self.assertEqual(set(pose), {bone.name for bone in asset.bones})
        for bone in asset.bones:
            entry = pose[bone.name]
            self.assertEqual(len(entry["pos"]), 3)
            self.assertEqual(len(entry["rot"]), 3)
            self.assertEqual(entry["scale"], [1.0, 1.0, 1.0])
            if bone.name not in asset.clips["idle"].tracks:
                self.assertEqual(entry["pos"], list(bone.pivot))

    def test_imported_pose_evaluator_bends_body_parts_over_time(self) -> None:
        asset = load_enemy_asset("melee")
        start = sample_enemy_pose(asset, "idle", 0.0)
        mid = sample_enemy_pose(asset, "idle", asset.clips["idle"].length * 0.5)
        self.assertNotAlmostEqual(
            start["Head"]["rot"][0],
            mid["Head"]["rot"][0],
            places=4,
        )

    def test_death_pose_holds_after_the_clip_ends(self) -> None:
        asset = load_enemy_asset("melee")
        length = asset.clips["death"].length
        at_end = sample_enemy_pose(asset, "die", length)
        later = sample_enemy_pose(asset, "die", length * 4.0)
        self.assertEqual(at_end, later)
        rest = sample_enemy_pose(asset, "idle", 0.0)
        self.assertLess(at_end["Pelvis"]["pos"][1], rest["Pelvis"]["pos"][1])
        self.assertGreater(abs(at_end["Pelvis"]["rot"][0]), 1.0)

    def test_hitboxes_cover_the_imported_model_bounds(self) -> None:
        from src.game.rendering.melee_enemy_model import (
            ExplodingEnemy3D,
            MeleeEnemy3D,
            RangedEnemy3D,
        )

        cases = (
            (MeleeEnemy3D, 1.43, 1.92),
            (RangedEnemy3D, 1.52, 1.89),
            (ExplodingEnemy3D, 1.12, 1.83),
        )
        for enemy_type, head_min, head_max in cases:
            with self.subTest(enemy=enemy_type.__name__):
                enemy = enemy_type(position=(0.0, 0.0, 0.0))
                body_min, body_max = enemy.get_body_aabb()
                head_min_vec, head_max_vec = enemy.get_head_aabb()
                self.assertAlmostEqual(body_max.y, head_min, places=5)
                self.assertAlmostEqual(head_min_vec.y, head_min, places=5)
                self.assertAlmostEqual(head_max_vec.y, head_max, places=5)
                # The campaign test rays at y=0.9 and y=1.7 must stay valid.
                self.assertLess(body_min.y, 0.9)
                self.assertGreater(body_max.y, 0.9)
                self.assertLess(head_min_vec.y, 1.7)
                self.assertGreater(head_max_vec.y, 1.7)


class TextureSlotWiringTests(unittest.TestCase):
    def test_box_spec_defaults_to_wall(self) -> None:
        box = BoxSpec(glm.vec3(0.0), glm.vec3(1.0), 0)
        self.assertEqual(box.texture_slot, "wall")

    def test_world_from_layout_records_parallel_slots(self) -> None:
        theme = Theme(
            theme_id="slot-test",
            name="Slot Test",
            style=VisualStyle(texture_set="floor1"),
            wall_materials=(0,),
            floor_materials=(3,),
            ceiling_materials=(4,),
            accent_materials=(2,),
            archetypes=("pillar_hall",),
            enemy_weights={"melee": 1.0},
            light_props=(),
        )
        layout = LevelLayout(
            seed=1,
            floor_index=1,
            floor_count=5,
            theme=theme,
            boxes=[
                BoxSpec(glm.vec3(0.0), glm.vec3(1.0), 0, "wall"),
                BoxSpec(glm.vec3(0.0), glm.vec3(1.0), 3, "floor"),
                BoxSpec(glm.vec3(0.0), glm.vec3(1.0), 7, "emissive"),
            ],
            spawn_position=glm.vec3(0.0),
            exit_position=glm.vec3(1.0),
        )
        world = World()
        world.from_layout(layout)

        self.assertEqual(world.box_texture_slots, ["wall", "floor", "emissive"])
        self.assertEqual(world.visual_style.texture_set, "floor1")

    def test_renderer_prefers_the_box_slot(self) -> None:
        world = World()
        world.box_texture_slots = ["floor", "pillar"]

        self.assertEqual(
            WorldRenderer._generated_texture_slot(world, 0, 0),
            "floor",
        )
        self.assertEqual(
            WorldRenderer._generated_texture_slot(world, 1, 0),
            "pillar",
        )

    def test_renderer_keeps_the_emissive_beacon_on_its_legacy_material(self) -> None:
        world = World()
        world.box_texture_slots = ["emissive"]

        self.assertIsNone(
            WorldRenderer._generated_texture_slot(world, 0, 7)
        )

    def test_renderer_falls_back_to_material_slots(self) -> None:
        world = World()
        world.box_texture_slots = []

        self.assertEqual(
            WorldRenderer._generated_texture_slot(world, 0, 3),
            "floor",
        )
        self.assertEqual(
            WorldRenderer._generated_texture_slot(world, 0, 4),
            "ceiling",
        )
        self.assertEqual(
            WorldRenderer._generated_texture_slot(world, 0, 1),
            "wall",
        )


class GeneratedFloorTextureTests(unittest.TestCase):
    def test_fixed_themes_map_to_the_five_texture_sets(self) -> None:
        self.assertEqual(
            [theme.style.texture_set for theme in FLOOR_THEMES],
            ["floor1", "floor2", "floor3", "floor4", "floor5"],
        )
        for floor_index, texture_set in enumerate(
            ("floor1", "floor2", "floor3", "floor4", "floor5"),
            start=1,
        ):
            self.assertEqual(
                theme_for_floor(1234, floor_index, 5).style.texture_set,
                texture_set,
            )

    def test_generated_boxes_only_use_known_slots(self) -> None:
        layout = generate_floor(seed=4242, floor_index=1, floor_count=5)
        slots = {box.texture_slot for box in layout.boxes}
        self.assertTrue(slots.issubset(set(TEXTURE_SLOTS) | {"emissive"}))
        self.assertIn("floor", slots)
        self.assertIn("ceiling", slots)
        self.assertIn("wall", slots)
        self.assertIn("emissive", slots)

    def test_generated_texture_slots_are_deterministic(self) -> None:
        first = generate_floor(seed=99, floor_index=3, floor_count=5)
        second = generate_floor(seed=99, floor_index=3, floor_count=5)
        self.assertEqual(
            [box.texture_slot for box in first.boxes],
            [box.texture_slot for box in second.boxes],
        )


class PickupModelKeyTests(unittest.TestCase):
    def test_pickups_declare_the_imported_model_keys(self) -> None:
        from src.game.entities.pickup import AmmoBox, HealthPickup, Pickup

        self.assertEqual(Pickup.model_key, "")
        self.assertEqual(AmmoBox.model_key, "ammo")
        self.assertEqual(HealthPickup.model_key, "health")


if __name__ == "__main__":
    unittest.main()
