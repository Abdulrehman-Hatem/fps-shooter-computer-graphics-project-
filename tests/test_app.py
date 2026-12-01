"""Focused tests for level restart state."""

import unittest

import glm

from src.game.app import App
from src.game.enemy import MeleeEnemy
from src.game.world import World


class AppRestartTests(unittest.TestCase):
    def _make_app(self) -> App:
        app = App.__new__(App)
        app.world = World()
        app.spawn_position = glm.vec3(1.0, 0.0, 2.0)
        app.tracers = [{"start": glm.vec3(0.0), "end": glm.vec3(1.0)}]
        app.ranged_projectiles = [object()]
        app.gun_shoot_timer = 0.2
        app.speed_lines_opacity = 0.8
        app.player = None
        app.enemies = []
        app.ranged_enemies = []
        return app

    def test_restart_resets_player_to_full_health_and_six_chambers(self) -> None:
        app = self._make_app()
        app._reset_level_state()

        self.assertEqual(app.player.health, 100.0)
        self.assertFalse(app.player.is_dead)
        self.assertEqual(app.player.position, app.spawn_position)
        self.assertEqual(app.player.weapons[0].current_ammo, 6)
        self.assertEqual(app.tracers, [])
        self.assertEqual(app.ranged_projectiles, [])
        self.assertEqual(app.gun_shoot_timer, 0.0)
        self.assertEqual(app.speed_lines_opacity, 0.0)

    def test_restart_respawns_level_enemies(self) -> None:
        app = self._make_app()
        app.world.melee_enemy_spawns = [glm.vec3(4.0, 0.0, 4.0)]
        app.enemies = [MeleeEnemy(glm.vec3(9.0, 0.0, 9.0))]

        app._reset_level_state()

        self.assertEqual(len(app.enemies), 1)
        self.assertEqual(app.enemies[0].position, glm.vec3(4.0, 0.0, 4.0))
        self.assertEqual(app.enemies[0].health, 60.0)


if __name__ == "__main__":
    unittest.main()
