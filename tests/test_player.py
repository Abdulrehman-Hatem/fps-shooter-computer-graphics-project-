"""Focused tests for player camera collision clearance."""

import unittest
from unittest.mock import patch

import glfw
import glm

from src.game.collision import Collision
from src.game.player import Player
from src.game.world import World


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

        with patch("src.game.player.glfw.get_key", side_effect=key_state):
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

        with patch("src.game.player.glfw.get_key", side_effect=key_state):
            player.update(None, Collision(world), 1.0 / 60.0)

        self.assertTrue(player.is_dead)
        self.assertEqual(player.health, 0.0)


if __name__ == "__main__":
    unittest.main()
