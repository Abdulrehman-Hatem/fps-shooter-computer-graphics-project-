"""Focused tests for enemy damage, movement, and billboard orientation."""

import contextlib
import io
import math
import unittest
from types import SimpleNamespace

import glm

from src.game.app import App
from src.game.collision import Collision
from src.game.enemy import Enemy, MeleeEnemy
from src.game.level_config import (
    ACTIVE_LEVEL,
    ENEMY_SPAWN_OFFSETS,
    LEVELS_DIRECTORY,
)
from src.game.world import World


class EnemyTests(unittest.TestCase):
    def test_hitbox_uses_width_and_height_from_feet_origin(self) -> None:
        enemy = Enemy(glm.vec3(2.0, 3.0, 4.0), width=2.0, height=4.0)

        minimum, maximum = enemy.hitbox

        self.assertEqual(minimum, glm.vec3(1.0, 3.0, 3.0))
        self.assertEqual(maximum, glm.vec3(3.0, 7.0, 5.0))

    def test_headshot_threshold_doubles_damage(self) -> None:
        enemy = Enemy(glm.vec3(0.0, 2.0, 0.0), health=100.0, height=2.0)

        applied_damage = enemy.take_damage(10.0, 3.5)

        self.assertEqual(applied_damage, 20.0)
        self.assertEqual(enemy.health, 80.0)

    def test_body_shot_applies_standard_damage(self) -> None:
        enemy = Enemy(glm.vec3(0.0), health=100.0, height=2.0)

        applied_damage = enemy.take_damage(10.0, 1.49)

        self.assertEqual(applied_damage, 10.0)
        self.assertEqual(enemy.health, 90.0)

    def test_melee_enemy_moves_in_xz_toward_player(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0), speed=2.0)

        enemy.update(0.5, glm.vec3(3.0, 5.0, 0.0))

        self.assertAlmostEqual(enemy.position.x, 1.0)
        self.assertEqual(enemy.position.y, 0.0)
        self.assertEqual(enemy.position.z, 0.0)

    def test_melee_enemy_stops_at_world_aabb(self) -> None:
        world = World()
        world.boxes.append((
            glm.vec3(1.0, 0.9, 0.0),
            glm.vec3(0.5, 1.8, 4.0),
            glm.vec3(1.0),
        ))
        enemy = MeleeEnemy(glm.vec3(0.0), speed=5.0)

        enemy.update(
            1.0,
            glm.vec3(5.0, 0.0, 0.0),
            Collision(world),
        )

        self.assertLessEqual(enemy.position.x, 0.351)
        self.assertGreater(enemy.position.x, 0.3)

    def test_melee_enemy_attacks_without_moving_in_range(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0), attack_range=1.5)
        output = io.StringIO()

        with contextlib.redirect_stdout(output):
            enemy.update(0.1, glm.vec3(1.0, 0.0, 0.0))
            enemy.update(0.5, glm.vec3(1.0, 0.0, 0.0))
            enemy.update(0.49, glm.vec3(1.0, 0.0, 0.0))
            self.assertEqual(output.getvalue().count("attacks player"), 1)
            enemy.update(0.02, glm.vec3(1.0, 0.0, 0.0))

        self.assertEqual(enemy.position, glm.vec3(0.0))
        self.assertEqual(output.getvalue().count("attacks player"), 2)

    def test_melee_enemy_default_speed_is_increased(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))

        self.assertEqual(enemy.speed, 2.5)

    def test_billboard_rotation_uses_horizontal_camera_direction(self) -> None:
        model = Enemy._create_billboard_model(
            glm.vec3(1.0, 2.0, 3.0),
            1.0,
            2.0,
            glm.vec3(5.0, 20.0, 3.0),
        )

        facing = glm.vec3(model * glm.vec4(0.0, 0.0, 1.0, 0.0))
        up = glm.vec3(model * glm.vec4(0.0, 1.0, 0.0, 0.0))
        expected = glm.vec3(1.0, 0.0, 0.0)
        self.assertAlmostEqual(glm.length(facing - expected), 0.0)
        self.assertAlmostEqual(
            glm.length(up - glm.vec3(0.0, 2.0, 0.0)),
            0.0,
            places=5,
        )
        self.assertAlmostEqual(math.atan2(facing.x, facing.z), math.pi / 2)

    def test_selected_level_has_four_enemy_spawns_near_player_spawn(self) -> None:
        world = World()
        world.load_level(LEVELS_DIRECTORY / ACTIVE_LEVEL)
        offsets = ENEMY_SPAWN_OFFSETS[ACTIVE_LEVEL]

        self.assertEqual(len(offsets), 4)
        for offset in offsets:
            enemy_position = world.spawn_position + glm.vec3(*offset)
            self.assertLess(glm.length(enemy_position - world.spawn_position), 5.0)

    def _fire_test_shot(self, camera_y: float, distance: float = 100.0):
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        shot = {
            "fired": True,
            "distance": distance,
            "box": None,
            "point": glm.vec3(0.0, camera_y, -distance),
        }
        app = App.__new__(App)
        app.player = SimpleNamespace(
            camera=SimpleNamespace(
                position=glm.vec3(0.0, camera_y, 0.0),
                front=glm.vec3(0.0, 0.0, -1.0),
            ),
            fire_weapon=lambda _collision: shot,
        )
        app.collision = None
        app.enemies = [enemy]
        app.gun_shoot_timer = 0.0
        app.tracers = []
        app.world = SimpleNamespace(target_position=None)

        app._fire_revolver()
        return app, enemy

    def test_gun_body_shot_deals_25_and_leaves_enemy_alive(self) -> None:
        app, enemy = self._fire_test_shot(camera_y=0.9)

        self.assertEqual(enemy.health, 35.0)
        self.assertEqual(len(app.enemies), 1)

    def test_gun_headshot_deals_100_and_despawns_enemy(self) -> None:
        app, enemy = self._fire_test_shot(camera_y=1.5)

        self.assertEqual(enemy.health, 0.0)
        self.assertEqual(app.enemies, [])

    def test_enemy_behind_obstruction_is_not_damaged(self) -> None:
        app, enemy = self._fire_test_shot(camera_y=0.9, distance=3.0)

        self.assertEqual(enemy.health, 60.0)
        self.assertEqual(len(app.enemies), 1)


if __name__ == "__main__":
    unittest.main()
