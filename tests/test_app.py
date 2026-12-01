"""Focused tests for level restart state."""

import unittest
from types import SimpleNamespace
from unittest import mock

import glm

from src.game.app import App
from src.game.enemy import MeleeEnemy
from src.game.level_config import ACTIVE_LEVEL
from src.game.settings import DEFAULT_SETTINGS
from src.game.world import World


class AppRestartTests(unittest.TestCase):
    def _make_app(self) -> App:
        app = App.__new__(App)
        app.world = World()
        app.current_level = ACTIVE_LEVEL
        app.settings = dict(DEFAULT_SETTINGS)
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


class AppExitTests(unittest.TestCase):
    def _make_app(self, exit_position) -> App:
        app = App.__new__(App)
        app.world = SimpleNamespace(level_exit_position=exit_position)
        app.player = SimpleNamespace(position=glm.vec3(0.0, 0.0, 0.0))
        return app

    def test_player_on_the_exit_marker_finishes_the_level(self) -> None:
        app = self._make_app(glm.vec3(0.5, 0.0, 0.5))

        self.assertTrue(app._at_level_exit())

    def test_player_far_from_the_exit_does_not_finish(self) -> None:
        app = self._make_app(glm.vec3(4.0, 0.0, 0.0))

        self.assertFalse(app._at_level_exit())

    def test_height_does_not_matter_for_exit_detection(self) -> None:
        app = self._make_app(glm.vec3(0.0, 3.0, 0.0))
        app.player.position = glm.vec3(0.0, 2.0, 0.0)

        self.assertTrue(app._at_level_exit())

    def test_level_without_an_exit_never_finishes(self) -> None:
        app = self._make_app(None)

        self.assertFalse(app._at_level_exit())


class AppSceneTests(unittest.TestCase):
    def test_resuming_play_arms_the_click_guard(self) -> None:
        app = App.__new__(App)
        app.window = object()
        app._previous_fire_pressed = False

        with mock.patch("src.game.app.glfw.set_input_mode"):
            app._set_scene("paused")
            self.assertFalse(app.mouse_captured)
            self.assertTrue(app._previous_fire_pressed)

            app._previous_fire_pressed = False
            app._set_scene("play")
            self.assertTrue(app.mouse_captured)
            self.assertTrue(app._previous_fire_pressed)


class AppMenuTests(unittest.TestCase):
    def test_display_level_name_adds_a_space_before_the_number(self) -> None:
        self.assertEqual(App._display_level_name("level1.bbmodel"), "Level 1")
        self.assertEqual(App._display_level_name("level_2.bbmodel"), "Level 2")


if __name__ == "__main__":
    unittest.main()
