"""Focused tests for player camera collision clearance."""

import unittest
from unittest.mock import patch

import glfw
import glm

from src.game.world.collision import Collision
from src.game.entities.player import Player
from src.game.world.world import World


class PlayerTests(unittest.TestCase):
    def test_camera_does_not_bob_through_ceiling_on_jump(self) -> None:
        world = World()
        world.boxes.append((
            glm.vec3(0.0, 3.0, 0.0),
            glm.vec3(4.0, 0.5, 4.0),
            glm.vec3(1.0),
        ))
        player = Player(glm.vec3(0.0, 0.0, 0.0))
        player.vertical_velocity = player.jump_speed
        player.on_ground = False
        player._view_bob = 0.05
        ceiling_bottom = 2.75
        reached_ceiling = False

        def key_state(_window, key):
            return glfw.PRESS if key == glfw.KEY_SPACE else glfw.RELEASE

        with patch("src.game.entities.player.glfw.get_key", side_effect=key_state):
            for _ in range(30):
                player.update(None, Collision(world), 1.0 / 60.0)
                if player.position.y + player.height >= ceiling_bottom - 0.02:
                    reached_ceiling = True
                    self.assertLessEqual(
                        player.camera.position.y,
                        ceiling_bottom + 1e-6,
                    )
                    break
        self.assertTrue(reached_ceiling)

    def test_player_dies_below_kill_plane(self) -> None:
        world = World()
        world.boxes = []
        world.kill_y = -5.0
        player = Player(glm.vec3(0.0, -6.0, 0.0))

        def key_state(_window, _key):
            return glfw.RELEASE

        with patch("src.game.entities.player.glfw.get_key", side_effect=key_state):
            player.update(None, Collision(world), 1.0 / 60.0)

        self.assertTrue(player.is_dead)
        self.assertEqual(player.health, 0.0)

    @staticmethod
    def _keys(*pressed: int):
        pressed_keys = set(pressed)

        def key_state(_window, key):
            return glfw.PRESS if key in pressed_keys else glfw.RELEASE

        return key_state

    def test_air_control_preserves_momentum_without_input(self) -> None:
        world = World()
        player = Player(glm.vec3(0.0, 0.0, 0.0))
        player.on_ground = False
        player.horizontal_velocity = glm.vec3(5.0, 0.0, 0.0)

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(),
        ):
            player.update(None, Collision(world), 1.0 / 120.0)

        self.assertAlmostEqual(player.horizontal_velocity.x, 5.0, places=5)
        self.assertAlmostEqual(player.horizontal_velocity.z, 0.0, places=5)

    def test_air_control_steers_without_instant_direction_change(self) -> None:
        world = World()
        player = Player(glm.vec3(0.0, 0.0, 0.0))
        player.on_ground = False
        player.horizontal_velocity = glm.vec3(5.0, 0.0, 0.0)

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(glfw.KEY_W),
        ):
            player.update(None, Collision(world), 1.0 / 120.0)

        self.assertGreater(player.horizontal_velocity.x, 4.9)
        self.assertLess(abs(player.horizontal_velocity.z), 0.2)

    def test_ground_input_reverses_direction_with_fast_countersteering(self) -> None:
        world = World()
        collision = Collision(world)
        player = Player(glm.vec3(0.0, 0.0, 0.0))

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(glfw.KEY_D),
        ):
            for _ in range(120):
                player.update(None, collision, 1.0 / 120.0)

        self.assertAlmostEqual(player.horizontal_velocity.x, player.move_speed)

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(glfw.KEY_A),
        ):
            for _ in range(14):
                player.update(None, collision, 1.0 / 120.0)

        self.assertLess(player.horizontal_velocity.x, 0.0)
        self.assertGreater(player.horizontal_velocity.x, -3.0)

    def test_strafing_keeps_camera_level_and_height_direction_independent(self) -> None:
        collision = Collision(World())

        def move_for_key(key):
            player = Player(glm.vec3(0.0, 0.0, 0.0))
            with patch(
                "src.game.entities.player.glfw.get_key",
                side_effect=self._keys(key),
            ):
                for _ in range(120):
                    player.update(None, collision, 1.0 / 120.0)
            return player.camera.roll, player.camera.position.y

        right_roll, right_height = move_for_key(glfw.KEY_D)
        left_roll, left_height = move_for_key(glfw.KEY_A)

        self.assertEqual(right_roll, 0.0)
        self.assertEqual(left_roll, 0.0)
        self.assertAlmostEqual(right_height, left_height, places=6)

    def test_dash_uses_one_charge_and_locked_timing(self) -> None:
        world = World()
        player = Player(glm.vec3(0.0, 0.0, 0.0))

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(glfw.KEY_LEFT_SHIFT),
        ):
            player.update(None, Collision(world), 1.0 / 120.0)

        self.assertEqual(player.dash_charges, 1)
        self.assertEqual(player.dash_cooldown, 1.2)
        self.assertEqual(player.dash_duration, 0.20)
        self.assertAlmostEqual(
            glm.length(player.horizontal_velocity),
            22.0,
            places=5,
        )

    def test_slide_preserves_speed_and_ends_after_1_2_seconds(self) -> None:
        world = World()
        player = Player(glm.vec3(0.0, 0.0, 0.0))
        player.horizontal_velocity = glm.vec3(11.0, 0.0, 0.0)

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(glfw.KEY_LEFT_CONTROL),
        ):
            for _ in range(150):
                player.update(None, Collision(world), 1.0 / 120.0)

        self.assertFalse(player.is_sliding)
        self.assertAlmostEqual(player.height, player.base_height)
        self.assertGreater(glm.length(player.horizontal_velocity), 0.0)

    def test_slide_jump_restores_height_and_keeps_speed(self) -> None:
        world = World()
        player = Player(glm.vec3(0.0, 0.0, 0.0))
        player.horizontal_velocity = glm.vec3(11.0, 0.0, 0.0)
        player.is_sliding = True
        player.height = player.slide_height
        player.eye_height = player.slide_height
        player.slide_time = 0.4

        speed_before = glm.length(player.horizontal_velocity)
        player.try_jump()

        self.assertFalse(player.is_sliding)
        self.assertEqual(player.height, player.base_height)
        self.assertEqual(player.vertical_velocity, player.jump_speed)
        self.assertAlmostEqual(
            glm.length(player.horizontal_velocity),
            speed_before,
            places=5,
        )

    def test_player_has_half_second_invulnerability_after_damage(self) -> None:
        player = Player(glm.vec3(0.0, 0.0, 0.0))

        player.take_damage(25.0)
        player.take_damage(25.0)

        self.assertEqual(player.health, 75.0)
        self.assertAlmostEqual(player.invulnerability_timer, 0.5)

    def test_player_takes_damage_again_after_invulnerability_expires(self) -> None:
        world = World()
        player = Player(glm.vec3(0.0, 0.0, 0.0))
        player.take_damage(25.0)

        with patch(
            "src.game.entities.player.glfw.get_key",
            side_effect=self._keys(),
        ):
            for _ in range(70):
                player.update(None, Collision(world), 1.0 / 120.0)

        player.take_damage(25.0)

        self.assertEqual(player.health, 50.0)

    def test_player_death_ignores_further_damage(self) -> None:
        player = Player(glm.vec3(0.0, 0.0, 0.0))

        player.take_damage(100.0)
        player.invulnerability_timer = 0.0
        player.take_damage(25.0)

        self.assertEqual(player.health, 0.0)
        self.assertTrue(player.is_dead)


if __name__ == "__main__":
    unittest.main()
