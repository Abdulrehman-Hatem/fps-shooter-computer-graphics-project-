"""Focused tests for the extracted combat shot resolution."""

import unittest

import glm

from src.game.camera import Camera
from src.game.collision import Collision
from src.game.combat import resolve_shot
from src.game.enemy import MeleeEnemy
from src.game.weapon import Revolver
from src.game.world import World


class CombatTests(unittest.TestCase):
    def make_scene(
        self,
        enemies: list[MeleeEnemy],
        camera_y: float = 0.9,
    ) -> tuple[World, Collision, Camera, Revolver]:
        world = World()
        collision = Collision(world)
        camera = Camera(glm.vec3(0.0, camera_y, 0.0), yaw=-90.0)
        return world, collision, camera, Revolver()

    def test_body_shot_deals_25_and_refunds_the_chamber(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene([enemy])

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertTrue(result.fired)
        self.assertTrue(result.hit)
        self.assertFalse(result.headshot)
        self.assertFalse(result.killed)
        self.assertEqual(result.damage, 25.0)
        self.assertEqual(enemy.health, 35.0)
        self.assertIs(result.enemy, enemy)
        self.assertEqual(revolver.current_ammo, 6)
        self.assertAlmostEqual(result.end.z, -4.6, places=5)

    def test_headshot_deals_100_and_refunds_on_kill(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene(
            [enemy],
            camera_y=1.5,
        )

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertTrue(result.hit)
        self.assertTrue(result.headshot)
        self.assertTrue(result.killed)
        self.assertEqual(result.damage, 100.0)
        self.assertEqual(enemy.health, 0.0)
        self.assertEqual(revolver.current_ammo, 6)

    def test_miss_consumes_the_chamber(self) -> None:
        _, collision, camera, revolver = self.make_scene([])

        result = resolve_shot(camera, collision, [], revolver)

        self.assertTrue(result.fired)
        self.assertFalse(result.hit)
        self.assertIsNone(result.enemy)
        self.assertIsNone(result.world_box)
        self.assertEqual(revolver.current_ammo, 5)

    def test_world_wall_blocks_an_enemy_behind_it(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        world, collision, camera, revolver = self.make_scene([enemy])
        wall = (
            glm.vec3(0.0, 0.9, -3.0),
            glm.vec3(2.0, 2.0, 0.2),
            glm.vec3(1.0),
        )
        world.boxes.append(wall)

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertFalse(result.hit)
        self.assertEqual(enemy.health, 60.0)
        self.assertIs(result.world_box, wall)
        self.assertEqual(revolver.current_ammo, 5)

    def test_nearest_enemy_takes_the_shot(self) -> None:
        near_enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -3.0))
        far_enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene(
            [near_enemy, far_enemy],
        )

        result = resolve_shot(
            camera,
            collision,
            [near_enemy, far_enemy],
            revolver,
        )

        self.assertIs(result.enemy, near_enemy)
        self.assertEqual(near_enemy.health, 35.0)
        self.assertEqual(far_enemy.health, 60.0)

    def test_explicit_range_limits_enemy_hits(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene([enemy])

        result = resolve_shot(
            camera,
            collision,
            [enemy],
            revolver,
            range=3.0,
        )

        self.assertFalse(result.hit)
        self.assertEqual(enemy.health, 60.0)
        self.assertEqual(revolver.current_ammo, 5)

    def test_empty_weapon_does_not_fire_or_damage(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene([enemy])
        revolver.current_ammo = 0

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertFalse(result.fired)
        self.assertFalse(result.hit)
        self.assertEqual(enemy.health, 60.0)
        self.assertEqual(revolver.current_ammo, 0)


if __name__ == "__main__":
    unittest.main()
