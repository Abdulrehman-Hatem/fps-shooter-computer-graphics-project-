import unittest
from pathlib import Path

import glm

from src.game.world.raycast import ray_aabb_distance
from src.game.entities.weapon import Revolver
from src.game.entities.camera import Camera
from src.game.world.collision import Collision
from src.game.world.world import World


ORIGINAL_TEST_LEVEL = (
    Path(__file__).resolve().parents[1]
    / "assets"
    / "levels"
    / "original_test_area.json"
)


class WeaponTests(unittest.TestCase):
    def make_original_test_world(self) -> World:
        world = World()
        world.load_level(ORIGINAL_TEST_LEVEL)
        return world

    def test_revolver_starts_with_six_rounds(self) -> None:
        revolver = Revolver()
        self.assertEqual(revolver.current_ammo, 6)

    def test_revolver_cannot_fire_below_zero(self) -> None:
        revolver = Revolver()
        revolver.current_ammo = 1
        world = self.make_original_test_world()
        collision = Collision(world)
        camera = Camera(glm.vec3(0.0, 1.0, 8.0), yaw=-90.0)
        shot = revolver.fire(camera, collision)
        self.assertTrue(shot["fired"])
        revolver.current_ammo = 0
        revolver.cooldown_timer = 0.0
        blocked = revolver.fire(camera, collision)
        self.assertFalse(blocked["fired"])

    def test_revolver_refill_restores_all_six_chambers(self) -> None:
        revolver = Revolver()
        revolver.current_ammo = 0
        revolver.refill()
        self.assertEqual(revolver.current_ammo, 6)

        revolver.current_ammo = 2
        revolver.refill()
        self.assertEqual(revolver.current_ammo, 6)

    def test_revolver_uses_six_chambers_and_quarter_second_cooldown(self) -> None:
        revolver = Revolver()
        self.assertEqual(revolver.max_ammo, 6)
        self.assertEqual(revolver.fire_rate, 4.0)
        self.assertAlmostEqual(1.0 / revolver.fire_rate, 0.25)

        world = self.make_original_test_world()
        collision = Collision(world)
        camera = Camera(glm.vec3(0.0, 1.0, -10.0), yaw=0.0)

        first = revolver.fire(camera, collision)
        self.assertTrue(first["fired"])
        self.assertAlmostEqual(revolver.cooldown_timer, 0.25)

        blocked = revolver.fire(camera, collision)
        self.assertFalse(blocked["fired"])
        self.assertEqual(revolver.current_ammo, 5)

        revolver.update(0.24)
        self.assertFalse(revolver.fire(camera, collision)["fired"])

        revolver.update(0.02)
        self.assertTrue(revolver.fire(camera, collision)["fired"])
        self.assertEqual(revolver.current_ammo, 4)

    def test_empty_revolver_clicks_without_firing(self) -> None:
        world = self.make_original_test_world()
        collision = Collision(world)
        camera = Camera(glm.vec3(0.0, 1.0, -10.0), yaw=0.0)
        revolver = Revolver()
        revolver.current_ammo = 0

        shot = revolver.fire(camera, collision)

        self.assertFalse(shot["fired"])
        self.assertFalse(shot["hit"])
        self.assertEqual(shot["distance"], 0.0)
        self.assertEqual(revolver.current_ammo, 0)
        self.assertEqual(revolver.cooldown_timer, 0.0)

    def test_target_hit_changes_target_color(self) -> None:
        world = self.make_original_test_world()
        original = glm.vec3(world.target_color)
        world.hit_target()
        self.assertNotEqual(world.target_color, original)
        self.assertEqual(world.target_hit_count, 1)

    def test_ray_hits_revolver_test_target(self) -> None:
        world = self.make_original_test_world()
        distance = ray_aabb_distance(
            glm.vec3(0.0, 1.0, 8.0),
            glm.vec3(0.0, 0.0, -1.0),
            world.target_position,
            world.target_scale,
            100.0,
        )
        self.assertIsNotNone(distance)
        self.assertAlmostEqual(distance, 4.9, places=5)

    def test_collision_raycast_returns_hit_point_and_box(self) -> None:
        world = self.make_original_test_world()
        collision = Collision(world)
        hit, distance, box, point = collision.raycast(
            glm.vec3(0.0, 1.0, 8.0),
            glm.vec3(0.0, 0.0, -1.0),
            100.0,
        )
        self.assertTrue(hit)
        self.assertIsNotNone(box)
        self.assertGreater(distance, 0.0)
        self.assertAlmostEqual(point.z, 3.1, places=5)

    def test_revolver_consumes_ammo_on_misses_and_world_hits(self) -> None:
        world = self.make_original_test_world()
        collision = Collision(world)
        camera = Camera(glm.vec3(0.0, 1.0, -10.0), yaw=0.0)
        revolver = Revolver()

        miss = revolver.fire(camera, collision)
        self.assertTrue(miss["fired"])
        self.assertFalse(miss["hit"])
        self.assertEqual(revolver.current_ammo, 5)

        hit_camera = Camera(glm.vec3(0.0, 1.0, 8.0), yaw=-90.0)
        revolver.cooldown_timer = 0.0
        hit = revolver.fire(hit_camera, collision)
        self.assertTrue(hit["hit"])
        self.assertEqual(revolver.current_ammo, 4)

    def test_revolver_hits_target_beyond_previous_range(self) -> None:
        world = World()
        world.boxes.append((
            glm.vec3(150.0, 0.0, 0.0),
            glm.vec3(2.0, 2.0, 2.0),
            glm.vec3(1.0),
        ))
        revolver = Revolver()
        camera = Camera(glm.vec3(0.0), yaw=0.0)

        shot = revolver.fire(camera, Collision(world))

        self.assertTrue(shot["hit"])
        self.assertAlmostEqual(shot["distance"], 149.0)
        self.assertEqual(revolver.current_ammo, 5)

    def test_revolver_ammo_refund_is_capped_at_capacity(self) -> None:
        revolver = Revolver()
        revolver.current_ammo = 5

        revolver.refund_ammo()
        self.assertEqual(revolver.current_ammo, 6)

        revolver.refund_ammo()
        self.assertEqual(revolver.current_ammo, 6)


if __name__ == "__main__":
    unittest.main()
