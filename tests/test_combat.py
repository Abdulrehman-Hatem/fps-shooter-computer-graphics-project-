"""Focused tests for the extracted combat shot resolution."""

import unittest

import glm

from src.game.entities.camera import Camera
from src.game.world.collision import Collision
from src.game.entities.combat import resolve_shot
from src.game.entities.enemy import MeleeEnemy
from src.game.rendering.melee_enemy_model import (
    ExplodingEnemy3D,
    MeleeEnemy3D,
    RangedEnemy3D,
)
from src.game.entities.weapon import Revolver
from src.game.world.world import World


class CombatTests(unittest.TestCase):
    def make_scene(
        self,
        enemies: list[object],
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

    def test_3d_body_hit_refunds_the_chamber(self) -> None:
        enemy = MeleeEnemy3D(position=(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene(
            [enemy],
            camera_y=0.9,
        )

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertTrue(result.hit)
        self.assertFalse(result.headshot)
        self.assertEqual(result.damage, 25.0)
        self.assertEqual(enemy.health, 50.0)
        self.assertEqual(revolver.current_ammo, 6)

    def test_3d_headshot_uses_head_aabb_and_refunds_chamber(self) -> None:
        enemy = MeleeEnemy3D(position=(0.0, 0.0, -5.0))
        _, collision, camera, revolver = self.make_scene(
            [enemy],
            camera_y=1.7,
        )

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertTrue(result.hit)
        self.assertTrue(result.headshot)
        self.assertTrue(result.killed)
        self.assertEqual(result.damage, 100.0)
        self.assertEqual(enemy.health, 0.0)
        self.assertEqual(revolver.current_ammo, 6)

    def test_body_shots_kill_each_3d_enemy_at_the_requested_count(self) -> None:
        cases = (
            ("melee", MeleeEnemy3D, 3),
            ("ranged", RangedEnemy3D, 4),
            ("exploder", ExplodingEnemy3D, 2),
        )
        for name, enemy_type, shot_count in cases:
            with self.subTest(enemy=name):
                enemy = enemy_type(position=(0.0, 0.0, -5.0))
                _, collision, camera, revolver = self.make_scene(
                    [enemy],
                    camera_y=0.9,
                )
                for shot_index in range(shot_count):
                    revolver.update(0.25)
                    result = resolve_shot(
                        camera,
                        collision,
                        [enemy],
                        revolver,
                    )
                    self.assertTrue(result.hit)
                    self.assertFalse(result.headshot)
                    self.assertEqual(revolver.current_ammo, 6)
                    self.assertEqual(
                        result.killed,
                        shot_index == shot_count - 1,
                    )
                self.assertEqual(enemy.health, 0.0)

    def test_one_headshot_kills_any_3d_enemy(self) -> None:
        enemy_types = (
            MeleeEnemy3D,
            RangedEnemy3D,
            ExplodingEnemy3D,
        )
        for enemy_type in enemy_types:
            with self.subTest(enemy=enemy_type.__name__):
                enemy = enemy_type(position=(0.0, 0.0, -5.0))
                _, collision, camera, revolver = self.make_scene(
                    [enemy],
                    camera_y=1.7,
                )

                result = resolve_shot(camera, collision, [enemy], revolver)

                self.assertTrue(result.hit)
                self.assertTrue(result.headshot)
                self.assertTrue(result.killed)
                self.assertEqual(result.damage, 100.0)
                self.assertEqual(enemy.health, 0.0)
                self.assertEqual(revolver.current_ammo, 6)

    def test_all_3d_enemy_types_activate_within_12_metres(self) -> None:
        enemy_types = (
            MeleeEnemy3D,
            RangedEnemy3D,
            ExplodingEnemy3D,
        )
        for enemy_type in enemy_types:
            with self.subTest(enemy=enemy_type.__name__):
                enemy = enemy_type()
                enemy.update(0.1, glm.vec3(13.0, 0.0, 0.0))
                self.assertEqual(enemy.state, "idle")
                self.assertEqual(enemy.position, glm.vec3(0.0))

                enemy.update(0.1, glm.vec3(11.0, 0.0, 0.0))
                self.assertNotEqual(enemy.state, "idle")

    def test_3d_enemy_activates_when_clear_line_of_sight_is_gained(self) -> None:
        enemy = MeleeEnemy3D()
        world = World()
        world.boxes.append((
            glm.vec3(0.0, 1.0, -6.5),
            glm.vec3(2.0, 2.0, 0.2),
            glm.vec3(1.0),
        ))
        player_position = glm.vec3(0.0, 0.0, -13.0)

        enemy.update(0.1, player_position, world.boxes)

        self.assertFalse(enemy.activated)
        self.assertEqual(enemy.position, glm.vec3(0.0))

        world.boxes.clear()
        enemy.update(0.1, player_position, world.boxes)

        self.assertTrue(enemy.activated)
        self.assertEqual(enemy.state, "walk")
        self.assertLess(enemy.position.z, 0.0)

    def test_3d_dead_enemy_is_not_hit_again(self) -> None:
        enemy = MeleeEnemy3D(position=(0.0, 0.0, -5.0))
        enemy.on_hit(enemy.health)
        _, collision, camera, revolver = self.make_scene([enemy])

        result = resolve_shot(camera, collision, [enemy], revolver)

        self.assertFalse(result.hit)
        self.assertEqual(revolver.current_ammo, 5)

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



    def test_shooting_volatile_plasma_canister_detonates_and_refunds_ammo(self) -> None:
        from src.game.world.level_props_3d import LevelProp3D, build_all_15_prop_specs
        from types import SimpleNamespace

        world, collision, camera, revolver = self.make_scene([], camera_y=0.6)
        canister = LevelProp3D("volatile_plasma_canister", position=(0.0, 0.0, -5.0))
        renderer = SimpleNamespace(specs=build_all_15_prop_specs())
        for mn, mx in canister.get_world_aabbs(renderer):
            world.prop_collision_boxes.append(((mn + mx) * 0.5, mx - mn, glm.vec3(0.25)))

        result = resolve_shot(camera, collision, [], revolver, props=[canister])

        self.assertTrue(result.fired)
        self.assertTrue(result.hit)
        self.assertIs(result.prop, canister)
        self.assertTrue(canister.detonating)
        self.assertEqual(revolver.current_ammo, 6)

    def test_3d_ranged_enemy_waits_for_cooldown_and_requires_los(self) -> None:
        from src.game.rendering.melee_enemy_model import ANIM_DURATIONS

        enemy = RangedEnemy3D(position=(0.0, 0.0, 0.0))
        player_pos = glm.vec3(0.0, 0.0, -10.0)
        enemy.update(0.1, player_pos, [])
        self.assertEqual(enemy.state, "attack")

        # Complete the attack animation; cooldown should prevent immediate re-attack
        enemy.update(ANIM_DURATIONS["attack"], player_pos, [])
        self.assertGreater(enemy.cooldown_timer, 1.0)
        enemy.update(0.1, player_pos, [])
        self.assertEqual(enemy.state, "idle")

        # Once cooldown expires, if a prop blocks LOS, enemy walks instead of shooting into cover
        enemy.cooldown_timer = 0.0
        pillar_box = (glm.vec3(0.0, 1.5, -5.0), glm.vec3(2.0, 3.0, 1.0), glm.vec3(0.25))
        enemy.update(0.1, player_pos, [], [pillar_box])
        self.assertEqual(enemy.state, "walk")


if __name__ == "__main__":

    unittest.main()
