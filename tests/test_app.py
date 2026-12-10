"""Focused tests for level restart state."""

import unittest
from types import SimpleNamespace
from unittest import mock

import glm

from src.game.core.app import App
from src.game.world.collision import Collision
from src.game.entities.enemy import RangedProjectile
from src.game.world.lighting import MAX_POINT_LIGHTS
from src.game.world.level_props_3d import LevelProp3D, build_all_15_prop_specs
from src.game.rendering.melee_enemy_model import (
    ANIM_DURATIONS,
    ExplodingEnemy3D,
    MeleeEnemy3D,
    RangedEnemy3D,
)
from src.game.world.level_config import ACTIVE_LEVEL
from src.game.entities.pickup import AmmoBox
from src.game.core.run_state import RunState
from src.game.core.settings import DEFAULT_SETTINGS
from src.game.world.world import LevelPropSpawn, World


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
        app.exploders = []
        # Mock visual_feedback
        from unittest.mock import MagicMock
        app.visual_feedback = MagicMock()
        app.visual_feedback.update = lambda dt: None
        app.visual_feedback.on_hit = lambda *args, **kwargs: None
        app.visual_feedback.on_kill = lambda: None
        app.visual_feedback.on_damage_taken = lambda: None
        app.visual_feedback.get_shake_offset = lambda: glm.vec3(0.0)
        app.visual_feedback.draw_hit_markers = lambda: None
        app.visual_feedback.draw_blood_decals = lambda *args: None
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
        app.enemies = [MeleeEnemy3D(position=(9.0, 0.0, 9.0))]

        app._reset_level_state()

        self.assertEqual(len(app.enemies), 1)
        self.assertEqual(app.enemies[0].position, glm.vec3(4.0, 0.0, 4.0))
        self.assertIsInstance(app.enemies[0], MeleeEnemy3D)
        self.assertEqual(app.enemies[0].health, 75.0)

    def test_restart_uses_3d_classes_for_all_marker_enemy_types(self) -> None:
        app = self._make_app()
        app.world.melee_enemy_spawns = [glm.vec3(1.0, 0.0, 1.0)]
        app.world.ranged_enemy_spawns = [glm.vec3(2.0, 0.0, 2.0)]
        app.world.exploder_enemy_spawns = [glm.vec3(3.0, 0.0, 3.0)]

        app._reset_level_state()

        self.assertIsInstance(app.enemies[0], MeleeEnemy3D)
        self.assertIsInstance(app.ranged_enemies[0], RangedEnemy3D)
        self.assertIsInstance(app.exploders[0], ExplodingEnemy3D)
        self.assertEqual(app.enemies[0].health, 75.0)
        self.assertEqual(app.ranged_enemies[0].health, 100.0)
        self.assertEqual(app.exploders[0].health, 50.0)

    def test_restart_instantiates_level_props_and_adds_solid_prop_colliders(self) -> None:
        app = self._make_app()
        app.world.level_prop_spawns = [
            LevelPropSpawn(
                "sacrificial_floor_brazier",
                glm.vec3(4.0, 0.0, 5.0),
                yaw_degrees=0.0,
                scale=1.0,
            ),
        ]
        app.prop_renderer = SimpleNamespace(specs=build_all_15_prop_specs())

        app._reset_level_state()

        self.assertEqual(len(app.level_props), 1)
        self.assertEqual(app.level_props[0].prop_id, "sacrificial_floor_brazier")
        self.assertEqual(len(app.world.prop_collision_boxes), 1)

    def test_fixed_step_accumulator_runs_simulation_at_120_hz(self) -> None:
        app = App.__new__(App)
        app.player = SimpleNamespace(is_dead=False)
        app.level_complete = False
        app.mouse_captured = True
        app.hitstop_timer = 0.0
        app._simulation_accumulator = 0.0
        app._previous_fire_pressed = False
        app._update_gameplay = mock.Mock()

        app._advance_fixed_simulation(1.0 / 30.0)

        self.assertEqual(app._update_gameplay.call_count, 4)
        for call_args in app._update_gameplay.call_args_list:
            self.assertAlmostEqual(call_args.args[0], App.SIMULATION_STEP)
        self.assertAlmostEqual(app._simulation_accumulator, 0.0)

    def test_frozen_simulation_drops_accumulated_time(self) -> None:
        app = App.__new__(App)
        app.player = SimpleNamespace(is_dead=False)
        app.level_complete = False
        app.mouse_captured = False
        app.hitstop_timer = 0.0
        app._simulation_accumulator = 0.004
        app._previous_fire_pressed = False
        app._tick_dead_enemies = mock.Mock()
        app._advance_fixed_simulation(1.0 / 60.0)

        self.assertEqual(app._simulation_accumulator, 0.0)
        self.assertTrue(app._previous_fire_pressed)

    def test_zero_ammo_without_remaining_pickups_ends_the_run(self) -> None:
        app = App.__new__(App)
        weapon = SimpleNamespace(current_ammo=0)
        app.player = SimpleNamespace(
            weapons=[weapon],
            active_weapon_index=0,
            is_dead=False,
            health=100.0,
        )
        app.pickups = []
        app._play_sound = mock.Mock()

        app._check_ammo_failure()

        self.assertTrue(app.player.is_dead)
        self.assertEqual(app.player.health, 0.0)
        self.assertEqual(app.player.death_reason, "out_of_ammo")

    def test_ammo_box_prevents_zero_ammo_run_over(self) -> None:
        app = App.__new__(App)
        app.player = SimpleNamespace(
            weapons=[SimpleNamespace(current_ammo=0)],
            active_weapon_index=0,
            is_dead=False,
            health=100.0,
        )
        app.pickups = [AmmoBox(glm.vec3(5.0, 0.0, 5.0))]
        app._play_sound = mock.Mock()

        app._check_ammo_failure()

        self.assertFalse(app.player.is_dead)

    def test_dead_melee_enemy_ticks_without_exploder_attributes(self) -> None:
        app = App.__new__(App)
        melee = MeleeEnemy3D()
        melee.on_hit(melee.health)
        app.enemies = [melee]
        app.ranged_enemies = []
        app.exploders = []
        app.player = SimpleNamespace(position=glm.vec3(1.0, 0.0, 0.0))

        app._tick_dead_enemies(0.1)

        self.assertAlmostEqual(melee.anim_time, 0.1)

    def test_level_completion_persists_best_time_and_next_level_option(self) -> None:
        app = App.__new__(App)
        app.current_level = "level1.bbmodel"
        app.level_time = 42.5
        app.kills = 4
        app.shots_hit = 3
        app.shots_fired = 5
        app.hud = mock.Mock()
        app._next_level = mock.Mock(return_value="level2.bbmodel")

        with mock.patch(
            "src.game.core.app.save_record",
            return_value=(True, 42.5),
        ) as save:
            app._complete_level()

        save.assert_called_once_with("level1", 42.5)
        app.hud.show_results.assert_called_once_with(
            42.5,
            4,
            3,
            5,
            best_seconds=42.5,
            is_new_best=True,
            has_next_level=True,
        )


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
    def test_prop_flicker_changes_intensity_over_time(self) -> None:
        app = App.__new__(App)
        app.exploders = []
        app.tracers = []
        app.player = SimpleNamespace(position=glm.vec3(0.0))
        app.prop_renderer = SimpleNamespace(specs=build_all_15_prop_specs())
        prop = LevelProp3D("wall_torch_sconce", position=(1.0, 0.0, 0.0))
        prop.time = 0.0
        app.level_props = [prop]
        initial = app._scene_point_lights(0.0)[0][3]
        prop.time = 0.04
        flickered = app._scene_point_lights(0.0)[0][3]

        self.assertNotAlmostEqual(initial, flickered)

    def test_scene_includes_nearby_level_lights_after_dynamic_lights(self) -> None:
        app = App.__new__(App)
        app.exploders = []
        app.tracers = []
        app.player = SimpleNamespace(position=glm.vec3(0.0))
        app.prop_renderer = SimpleNamespace(specs=build_all_15_prop_specs())
        app.level_props = [
            LevelProp3D("caged_ceiling_pendant", (8.0, 1.0, 0.0)),
            LevelProp3D("industrial_flood_bar", (2.0, 1.0, 0.0)),
        ]

        lights = app._scene_point_lights(0.0)

        self.assertEqual(len(lights), 2)
        self.assertEqual(lights[0][0], glm.vec3(2.0, 0.55, 0.0))
        self.assertEqual(lights[1][0], glm.vec3(8.0, 0.05, 0.0))

    def test_exploder_emits_flickering_light_and_brightens_for_attack(self) -> None:
        app = App.__new__(App)
        exploder = ExplodingEnemy3D(position=(1.0, 0.0, 2.0))
        app.exploders = [exploder]
        app.tracers = []

        idle_intensity = app._scene_point_lights(0.0)[0][3]
        exploder.anim_time = 0.05
        flickered_intensity = app._scene_point_lights(0.0)[0][3]
        exploder.set_state("attack")
        exploder.anim_time = ANIM_DURATIONS["attack"] * 0.8
        attack_intensity = app._scene_point_lights(0.0)[0][3]

        self.assertNotAlmostEqual(idle_intensity, flickered_intensity)
        self.assertGreater(attack_intensity, flickered_intensity)

    def test_exploders_and_tracers_produce_capped_scene_lights(self) -> None:
        app = App.__new__(App)
        exploder = ExplodingEnemy3D(position=(1.0, 0.0, 2.0))
        exploder.set_state("attack")
        exploder.anim_time = ANIM_DURATIONS["attack"] * 0.55
        app.exploders = [exploder]
        app.tracers = [
            {
                "start": glm.vec3(0.0),
                "end": glm.vec3(10.0, 0.0, 0.0),
                "life": 0.12,
                "duration": 0.12,
            }
            for _ in range(MAX_POINT_LIGHTS + 5)
        ]

        lights = app._scene_point_lights(0.03)

        self.assertEqual(len(lights), MAX_POINT_LIGHTS)
        self.assertEqual(lights[0][0], exploder.position + glm.vec3(0.0, 1.2, 0.0))
        self.assertAlmostEqual(lights[1][0].x, 2.5)
        self.assertGreater(lights[0][3], 1.0)

    def test_dead_or_finished_exploders_stop_emitting_light(self) -> None:
        app = App.__new__(App)
        exploder = ExplodingEnemy3D()
        exploder.set_state("attack")
        exploder.anim_time = ANIM_DURATIONS["attack"]
        exploder.is_dead = True
        app.exploders = [exploder]
        app.tracers = []

        self.assertEqual(app._scene_point_lights(0.0), [])

    def test_resuming_play_disarms_click_guard(self) -> None:
        """Click guard should be disarmed when entering play so first shot fires."""
        app = App.__new__(App)
        app.window = object()
        app._previous_fire_pressed = True  # Simulate held from menu

        with mock.patch("src.game.core.app.glfw.set_input_mode"):
            app._set_scene("paused")
            self.assertFalse(app.mouse_captured)
            # _set_scene always disarms click guard
            self.assertFalse(app._previous_fire_pressed)

            app._set_scene("play")
            self.assertTrue(app.mouse_captured)
            self.assertFalse(app._previous_fire_pressed)  # Disarmed for first shot

    def test_tutorial_card_starts_on_first_gameplay_entry(self) -> None:
        app = App.__new__(App)
        app.window = object()
        app._previous_fire_pressed = False
        app.tutorial_seen = False
        app.controls_card_timer = 0.0

        with mock.patch("src.game.core.app.glfw.set_input_mode"):
            app._set_scene("menu")
            self.assertEqual(app.controls_card_timer, 0.0)
            self.assertFalse(app.tutorial_seen)
            app._set_scene("play")

        self.assertEqual(app.controls_card_timer, 12.0)
        self.assertTrue(app.tutorial_seen)


class AppMenuTests(unittest.TestCase):
    def test_display_level_name_adds_a_space_before_the_number(self) -> None:
        self.assertEqual(App._display_level_name("level1.bbmodel"), "Level 1")
        self.assertEqual(App._display_level_name("level_2.bbmodel"), "Level 2")

    def test_audio_volumes_follow_saved_settings(self) -> None:
        app = App.__new__(App)
        app.audio = mock.Mock()
        app.settings = {
            "master_volume": 0.4,
            "music_volume": 0.5,
            "sfx_volume": 0.6,
        }

        app._sync_audio_volumes()

        app.audio.set_volumes.assert_called_once_with(0.4, 0.5, 0.6)

    def test_prune_removes_only_enemies_with_finished_death_animations(self) -> None:
        app = App.__new__(App)
        melee = MeleeEnemy3D()
        dead_exploder = ExplodingEnemy3D(position=(1.0, 0.0, 0.0))
        dead_exploder.is_dead = True
        app.enemies = [melee]
        app.ranged_enemies = []
        app.exploders = [dead_exploder]

        app._prune_dead_enemies()

        self.assertEqual(app.enemies, [melee])
        self.assertEqual(app.exploders, [])


class AppVideoSettingsTests(unittest.TestCase):
    def test_fullscreen_uses_glfw_video_mode_size(self) -> None:
        app = App.__new__(App)
        app.window = object()
        app.settings = {"fullscreen": True, "vsync": True}
        app.windowed_size = (1280, 720)
        monitor = object()
        mode = SimpleNamespace(
            size=SimpleNamespace(width=1920, height=1080),
            refresh_rate=144,
        )

        with (
            mock.patch("src.game.core.app.glfw.swap_interval") as swap_interval,
            mock.patch(
                "src.game.core.app.glfw.get_primary_monitor",
                return_value=monitor,
            ),
            mock.patch(
                "src.game.core.app.glfw.get_video_mode",
                return_value=mode,
            ),
            mock.patch("src.game.core.app.glfw.set_window_monitor") as set_monitor,
        ):
            app._apply_video_settings()

        swap_interval.assert_called_once_with(1)
        set_monitor.assert_called_once_with(
            app.window,
            monitor,
            0,
            0,
            1920,
            1080,
            144,
        )


class AppEnemyIntegrationTests(unittest.TestCase):
    def _make_app(self, player_position: glm.vec3) -> App:
        app = App.__new__(App)
        app.player = SimpleNamespace(
            position=glm.vec3(player_position),
            height=1.8,
            take_damage=mock.Mock(),
        )
        app.world = World()
        app.collision = Collision(app.world)
        app.enemies = []
        app.ranged_enemies = []
        app.exploders = []
        app.ranged_projectiles = []
        app.audio = mock.Mock()
        # Mock visual_feedback
        from unittest.mock import MagicMock
        app.visual_feedback = MagicMock()
        app.visual_feedback.update = lambda dt: None
        app.visual_feedback.on_hit = lambda *args, **kwargs: None
        app.visual_feedback.on_kill = lambda: None
        app.visual_feedback.on_damage_taken = lambda: None
        app.visual_feedback.get_shake_offset = lambda: glm.vec3(0.0)
        app.visual_feedback.draw_hit_markers = lambda: None
        app.visual_feedback.draw_blood_decals = lambda *args: None
        return app

    def test_melee_trigger_damages_the_player(self) -> None:
        enemy = MeleeEnemy3D()
        enemy.state = "attack"
        enemy.anim_time = ANIM_DURATIONS["attack"] * 0.45 - 0.01
        app = self._make_app(glm.vec3(0.0, 0.0, 1.0))
        app.enemies = [enemy]

        app._update_enemies(0.01)

        app.player.take_damage.assert_called_once_with(enemy.attack_damage)

    def test_ranged_trigger_spawns_projectile_from_enemy_muzzle(self) -> None:
        enemy = RangedEnemy3D()
        enemy.state = "attack"
        enemy.anim_time = ANIM_DURATIONS["attack"] * 0.40 - 0.01
        app = self._make_app(glm.vec3(0.0, 0.0, 8.0))
        app.ranged_enemies = [enemy]

        app._update_enemies(0.01)

        self.assertEqual(len(app.ranged_projectiles), 1)
        projectile = app.ranged_projectiles[0]
        self.assertIsInstance(projectile, RangedProjectile)
        self.assertEqual(projectile.position, glm.vec3(0.0, 1.35, 0.0))
        self.assertEqual(projectile.damage, enemy.attack_damage)

    def test_exploder_trigger_damages_and_plays_burst_sound(self) -> None:
        enemy = ExplodingEnemy3D()
        enemy.state = "attack"
        enemy.anim_time = ANIM_DURATIONS["attack"] * 0.52 - 0.01
        app = self._make_app(glm.vec3(0.0, 0.0, 2.0))
        app.exploders = [enemy]

        app._update_enemies(0.01)

        app.player.take_damage.assert_called_once_with(enemy.attack_damage)
        # Detonation always plays the explosion cue, even while the optional
        # enemy voice lines are disabled.
        app.audio.play.assert_called_once_with("explosion")

    def test_enemy_body_aabb_stops_before_level_wall(self) -> None:
        world = World()
        wall = (
            glm.vec3(1.0, 0.9, 0.0),
            glm.vec3(0.2, 1.8, 4.0),
            glm.vec3(1.0),
        )
        world.boxes.append(wall)
        enemy = MeleeEnemy3D()
        app = self._make_app(glm.vec3(5.0, 0.0, 0.0))
        app.world = world
        app.collision = Collision(world)
        app.enemies = [enemy]

        app._update_enemies(0.1)

        _, body_max = enemy.get_body_aabb()
        wall_min_x = wall[0].x - wall[1].x * 0.5
        self.assertLessEqual(body_max.x, wall_min_x)

    def test_dead_melee_corpse_is_retained_for_rendering(self) -> None:
        enemy = MeleeEnemy3D()
        enemy.on_hit(enemy.health)
        app = self._make_app(glm.vec3(0.0))
        app.enemies = [enemy]

        app._prune_dead_enemies()

        self.assertEqual(app.enemies, [enemy])


class AppRunFlowTests(unittest.TestCase):
    def _make_run_app(self, **state) -> App:
        app = App.__new__(App)
        app.run_state = RunState(seed=1234, **state)
        app.run_finished = False
        app.level_complete = False
        app.floor_card_timer = 0.0
        app.kills = 4
        app.shots_fired = 10
        app.shots_hit = 6
        app.player = SimpleNamespace(
            health=72.0,
            is_dead=False,
            weapons=[SimpleNamespace(current_ammo=3, max_ammo=6)],
            active_weapon_index=0,
        )
        app.hud = mock.MagicMock()
        app._load_generated_floor = mock.MagicMock()
        app._set_scene = mock.MagicMock()
        app._complete_run = mock.MagicMock()
        return app

    def test_loadout_is_clamped_so_a_run_cannot_softlock(self) -> None:
        app = self._make_run_app()

        health, ammo = app._apply_run_loadout(500.0, 0)

        self.assertEqual((health, ammo), (100.0, 1))
        self.assertEqual(app.player.health, 100.0)
        self.assertEqual(app.player.weapons[0].current_ammo, 1)
        self.assertFalse(app.player.is_dead)

    def test_start_run_loads_floor_one_with_the_requested_seed(self) -> None:
        app = self._make_run_app()
        app.run_state = None

        app._start_run(seed=777)

        self.assertEqual(app.run_state.seed, 777)
        self.assertEqual(app.run_state.floor_index, 1)
        app._load_generated_floor.assert_called_once_with(1)
        app._set_scene.assert_called_once_with("play")

    def test_clearing_a_floor_banks_stats_and_loads_the_next(self) -> None:
        app = self._make_run_app()

        app._complete_run_floor()

        self.assertEqual(app.run_state.floor_index, 2)
        self.assertEqual(app.run_state.floors_cleared, 1)
        self.assertEqual(app.run_state.kills, 4)
        self.assertEqual(app.run_state.carried_health, 72.0)
        self.assertEqual(app.run_state.carried_ammo, 3)
        app._load_generated_floor.assert_called_once_with(2)
        app._complete_run.assert_not_called()

    def test_clearing_the_last_floor_completes_the_run(self) -> None:
        app = self._make_run_app(floor_index=5)

        app._complete_run_floor()

        self.assertTrue(app.run_state.finished)
        self.assertTrue(app.run_state.completed)
        app._complete_run.assert_called_once_with(completed=True)
        app._load_generated_floor.assert_not_called()

    def test_retry_spends_an_attempt_and_restores_the_snapshot(self) -> None:
        app = self._make_run_app()

        app._retry_run_floor()

        self.assertEqual(app.run_state.attempts_left, 2)
        app._load_generated_floor.assert_called_once_with(
            1,
            restore_snapshot=True,
        )
        app._set_scene.assert_called_once_with("play")
        app._complete_run.assert_not_called()

    def test_last_attempt_finishes_the_run_instead_of_retrying(self) -> None:
        app = self._make_run_app(attempts_left=1)

        app._retry_run_floor()

        self.assertTrue(app.run_state.finished)
        self.assertFalse(app.run_state.completed)
        app._complete_run.assert_called_once_with(completed=False)
        app._load_generated_floor.assert_not_called()

    @mock.patch("src.game.core.app.save_run_record")
    def test_complete_run_records_and_shows_results(
        self,
        save_run_record: mock.MagicMock,
    ) -> None:
        save_run_record.return_value = (True, {"seconds": 75.0})
        app = self._make_run_app()
        app._complete_run = App._complete_run.__get__(app)
        app.run_state.elapsed = 75.0

        app._complete_run(completed=False)

        self.assertTrue(app.run_finished)
        self.assertTrue(app.level_complete)
        self.assertTrue(app.run_state.failed)
        save_run_record.assert_called_once()
        self.assertEqual(app.hud.show_results.call_count, 1)
        kwargs = app.hud.show_results.call_args.kwargs
        self.assertEqual(kwargs["title"], "RUN OVER")
        self.assertIn("SEED 1234", kwargs["subtitle"])
        self.assertEqual(kwargs["prompt"], "ENTER NEW RUN   T NEW RUN   M MAIN MENU")



    def test_canister_blast_damages_enemies_and_clears_collider(self) -> None:
        app = App.__new__(App)
        app.world = World()
        app.prop_renderer = SimpleNamespace(specs=build_all_15_prop_specs())
        canister = LevelProp3D("volatile_plasma_canister", position=(0.0, 0.0, -4.0))
        canister.on_hit(50.0)
        canister.detonate_timer = 0.16
        app.level_props = [canister]
        app._rebuild_prop_collision_boxes()
        enemy = MeleeEnemy3D(position=(1.5, 0.0, -4.0))
        app.enemies = [enemy]
        app.ranged_enemies = []
        app.exploders = []
        app.player = SimpleNamespace(
            position=glm.vec3(0.0, 0.0, 0.0),
            is_dead=False,
            take_damage=mock.Mock(),
        )
        app.kills = 0
        app.audio = mock.Mock()
        app.visual_feedback = mock.MagicMock()

        app._apply_canister_blast(canister)

        self.assertEqual(enemy.health, 0.0)
        self.assertEqual(app.kills, 1)
        self.assertEqual(app.world.prop_collision_boxes, [])
        app.audio.play.assert_called_once_with("explosion")

    def test_floor_modifier_and_f3_inspector_label(self) -> None:
        app = App.__new__(App)
        app.world = World()
        app.current_level = "level1.bbmodel"
        app.enemies = [MeleeEnemy3D()]
        app.ranged_enemies = [RangedEnemy3D()]
        app.exploders = [ExplodingEnemy3D()]
        app.pickups = []
        app.level_props = []
        app.inspector_enabled = True

        app._apply_floor_modifier("restless_dead")
        self.assertGreater(app.enemies[0].move_speed, 6.5)
        label = app._inspector_hud_label()
        self.assertIn("F3 BLOCKBENCH INSPECTOR", label)
        self.assertIn("ENEMIES 3", label)


if __name__ == "__main__":

    unittest.main()
