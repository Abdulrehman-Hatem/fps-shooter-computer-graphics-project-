"""Focused tests for enemy damage, movement, and billboard orientation."""

import math
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import glm

from src.game.core.app import App
from src.game.world.collision import Collision
from src.game.entities.enemy import (
    Enemy,
    ExploderEnemy,
    MeleeEnemy,
    MeleeEnemyState,
    RangedEnemy,
    RangedEnemyState,
)
from src.game.entities.player import Player
from src.game.entities.pickup import AmmoBox
from src.game.world.world import World


class EnemyTests(unittest.TestCase):
    def test_death_animation_fades_and_expires(self) -> None:
        enemy = Enemy(glm.vec3(0.0), health=25.0)

        enemy.take_damage(25.0, 0.0)
        self.assertTrue(enemy.is_dying)
        enemy.tick_death(enemy.death_duration * 0.5)

        self.assertAlmostEqual(enemy._death_alpha(), 0.5)
        self.assertLess(enemy._visual_scale(), 1.0)

        enemy.tick_death(enemy.death_duration * 0.5)
        self.assertFalse(enemy.is_dying)

    def test_enemy_separation_uses_world_collision(self) -> None:
        world = World()
        world.boxes.append((
            glm.vec3(-1.0, 0.9, 0.0),
            glm.vec3(0.2, 1.8, 2.0),
            glm.vec3(1.0),
        ))
        enemy = Enemy(glm.vec3(0.0))
        other = Enemy(glm.vec3(0.5, 0.0, 0.0))

        for _ in range(4):
            enemy._separate_from(
                [other],
                0.1,
                collision=Collision(world),
            )

        self.assertLess(enemy.position.x, 0.0)
        self.assertGreater(enemy.position.x, -0.51)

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
        player = Player(glm.vec3(1.0, 0.0, 0.0))

        enemy.update(0.1, player.position, player=player)
        self.assertEqual(player.health, 100.0)
        enemy.update(0.5, player.position, player=player)

        self.assertEqual(enemy.position, glm.vec3(0.0))
        self.assertEqual(player.health, 75.0)
        self.assertIs(enemy.state, MeleeEnemyState.RECOVER)

    def test_melee_enemy_damages_player_after_windup(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(1.0, 0.0, 0.0))

        enemy.update(0.1, player.position, player=player)

        self.assertEqual(player.health, 100.0)
        self.assertIs(enemy.state, MeleeEnemyState.WINDUP)
        self.assertAlmostEqual(enemy.telegraph_timer, 0.5)

        enemy.update(0.5, player.position, player=player)

        self.assertEqual(player.health, 75.0)
        self.assertIs(enemy.state, MeleeEnemyState.RECOVER)
        self.assertAlmostEqual(enemy.cooldown_timer, 1.0)

    def test_melee_enemy_misses_when_player_leaves_range_during_windup(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(1.0, 0.0, 0.0))

        enemy.update(0.1, player.position, player=player)
        player.position = glm.vec3(3.0, 0.0, 0.0)
        enemy.update(0.5, player.position, player=player)

        self.assertEqual(player.health, 100.0)
        self.assertIs(enemy.state, MeleeEnemyState.RECOVER)

    def test_melee_enemy_cooldown_prevents_immediate_second_hit(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(1.0, 0.0, 0.0))

        enemy.update(0.1, player.position, player=player)
        enemy.update(0.5, player.position, player=player)
        self.assertEqual(player.health, 75.0)

        enemy.update(0.4, player.position, player=player)
        self.assertEqual(player.health, 75.0)
        self.assertIs(enemy.state, MeleeEnemyState.RECOVER)

        enemy.update(0.6, player.position, player=player)
        self.assertEqual(player.health, 75.0)
        self.assertIs(enemy.state, MeleeEnemyState.WINDUP)

        # The test drives the enemy directly, so expire the player's i-frames
        # explicitly before the second hit lands.
        player.invulnerability_timer = 0.0
        enemy.update(0.5, player.position, player=player)
        self.assertEqual(player.health, 50.0)

    def test_melee_enemy_without_player_does_not_apply_damage(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(1.0, 0.0, 0.0))

        enemy.update(0.1, player.position)
        enemy.update(0.5, player.position)

        self.assertEqual(player.health, 100.0)
        self.assertIs(enemy.state, MeleeEnemyState.RECOVER)

    def test_melee_enemy_default_health_damage_and_timers(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))

        self.assertEqual(enemy.health, 60.0)
        self.assertEqual(enemy.damage, 25.0)
        self.assertEqual(enemy.speed, 3.0)
        self.assertEqual(enemy.attack_range, 1.5)
        self.assertEqual(enemy.attack_cooldown, 1.0)
        self.assertEqual(enemy.windup_duration, 0.5)
        self.assertIs(enemy.state, MeleeEnemyState.CHASING)

    def test_melee_enemy_default_speed_is_increased(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0))

        self.assertEqual(enemy.speed, 3.0)

    def test_melee_enemy_stays_dormant_behind_cover_until_los(self) -> None:
        world = World()
        wall = (
            glm.vec3(0.0, 0.9, -10.0),
            glm.vec3(2.0, 2.0, 1.0),
            glm.vec3(1.0),
        )
        world.boxes.append(wall)
        collision = Collision(world)
        enemy = MeleeEnemy(glm.vec3(0.0))
        player_position = glm.vec3(0.0, 0.0, -20.0)

        enemy.update(0.1, player_position, collision)

        self.assertFalse(enemy.activated)
        self.assertEqual(enemy.position, glm.vec3(0.0))

        world.boxes.clear()
        enemy.update(0.1, player_position, collision)

        self.assertTrue(enemy.activated)
        self.assertLess(enemy.position.z, 0.0)

    def test_melee_enemy_activates_when_close_behind_cover(self) -> None:
        world = World()
        world.boxes.append((
            glm.vec3(0.0, 0.9, -4.0),
            glm.vec3(2.0, 2.0, 1.0),
            glm.vec3(1.0),
        ))
        enemy = MeleeEnemy(glm.vec3(0.0))

        enemy.update(
            0.1,
            glm.vec3(0.0, 0.0, -8.0),
            Collision(world),
        )

        self.assertTrue(enemy.activated)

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
            weapons=[SimpleNamespace(
                current_ammo=6,
                refund_ammo=lambda: None,
            )],
            active_weapon_index=0,
        )
        app.collision = None
        app.enemies = [enemy]
        app.ranged_enemies = []
        app.gun_shoot_timer = 0.0
        app.shots_fired = 0
        app.shots_hit = 0
        app.kills = 0
        app.tracers = []
        app.pickups = []
        app.audio = Mock()
        app.world = SimpleNamespace(target_position=None)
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

        app._fire_revolver()
        return app, enemy

    def test_gun_body_shot_deals_25_and_leaves_enemy_alive(self) -> None:
        app, enemy = self._fire_test_shot(camera_y=0.9)

        self.assertEqual(enemy.health, 35.0)
        self.assertEqual(len(app.enemies), 1)

    def test_gun_headshot_deals_100_and_keeps_enemy_for_death_animation(self) -> None:
        app, enemy = self._fire_test_shot(camera_y=1.5)

        self.assertEqual(enemy.health, 0.0)
        self.assertEqual(app.enemies, [enemy])
        self.assertTrue(enemy.is_dying)

    def test_shot_plays_fire_and_headshot_sounds(self) -> None:
        app, _ = self._fire_test_shot(camera_y=1.5)

        self.assertEqual(
            app.audio.play.call_args_list,
            [call("shoot"), call("headshot")],
        )

    def test_rate_limited_shot_does_not_play_empty_sound(self) -> None:
        app, _ = self._fire_test_shot(camera_y=0.9)
        app.audio.reset_mock()
        app.player.fire_weapon = lambda _collision: {"fired": False}

        app._fire_revolver()

        app.audio.play.assert_not_called()

    def test_empty_chamber_plays_empty_sound(self) -> None:
        app, _ = self._fire_test_shot(camera_y=0.9)
        app.player.weapons[0].current_ammo = 0
        app.pickups = [AmmoBox(glm.vec3(10.0, 0.0, 10.0))]
        app.audio.reset_mock()
        app.player.fire_weapon = lambda _collision: {"fired": False}

        app._fire_revolver()

        app.audio.play.assert_called_once_with("empty")

    def test_enemy_behind_obstruction_is_not_damaged(self) -> None:
        app, enemy = self._fire_test_shot(camera_y=0.9, distance=3.0)

        self.assertEqual(enemy.health, 60.0)
        self.assertEqual(len(app.enemies), 1)

    def test_revolver_hits_far_enemy_using_pre_recoil_aim_direction(self) -> None:
        player = Player(glm.vec3(0.0))
        player.camera.position = glm.vec3(0.0, 0.9, 0.0)
        player.camera.front = glm.vec3(0.0, 0.0, -1.0)
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -150.0))
        world = World()
        app = App.__new__(App)
        app.player = player
        app.collision = Collision(world)
        app.enemies = [enemy]
        app.ranged_enemies = []
        app.gun_shoot_timer = 0.0
        app.shots_fired = 0
        app.shots_hit = 0
        app.kills = 0
        app.tracers = []
        app.world = world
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

        app._fire_revolver()

        self.assertEqual(enemy.health, 35.0)
        self.assertAlmostEqual(app.tracers[0]["end"].z, -149.6, places=1)

    def _create_live_shot_app(
        self,
        world: World,
        enemies: list[Enemy] | None = None,
        camera_y: float = 0.9,
    ) -> App:
        player = Player(glm.vec3(0.0))
        player.camera.position = glm.vec3(0.0, camera_y, 0.0)
        player.camera.front = glm.vec3(0.0, 0.0, -1.0)
        app = App.__new__(App)
        app.player = player
        app.collision = Collision(world)
        app.enemies = list(enemies or [])
        app.ranged_enemies = []
        app.gun_shoot_timer = 0.0
        app.shots_fired = 0
        app.shots_hit = 0
        app.kills = 0
        app.tracers = []
        app.world = world
        app.pickups = []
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

    def test_enemy_hits_refund_ammo(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        enemy_app = self._create_live_shot_app(World(), [enemy])
        enemy_app._fire_revolver()
        self.assertEqual(enemy.health, 35.0)
        self.assertEqual(
            enemy_app.player.weapons[0].current_ammo,
            enemy_app.player.weapons[0].max_ammo,
        )

        headshot_enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        headshot_app = self._create_live_shot_app(
            World(),
            [headshot_enemy],
            camera_y=1.5,
        )
        headshot_app._fire_revolver()
        self.assertEqual(
            headshot_app.player.weapons[0].current_ammo,
            headshot_app.player.weapons[0].max_ammo,
        )

        miss_app = self._create_live_shot_app(World())
        miss_app._fire_revolver()
        self.assertEqual(miss_app.player.weapons[0].current_ammo, 5)

        ordinary_world = World()
        ordinary_world.boxes.append((
            glm.vec3(0.0, 0.9, -5.0),
            glm.vec3(2.0, 2.0, 0.2),
            glm.vec3(0.4),
        ))
        ordinary_hit_app = self._create_live_shot_app(ordinary_world)
        ordinary_hit_app._fire_revolver()
        self.assertEqual(ordinary_hit_app.player.weapons[0].current_ammo, 5)

    def test_last_round_enemy_hit_refund_prevents_ammo_run_over(self) -> None:
        enemy = MeleeEnemy(glm.vec3(0.0, 0.0, -5.0))
        app = self._create_live_shot_app(World(), [enemy])
        app.player.weapons[0].current_ammo = 1
        app.pickups = []

        app._fire_revolver()

        self.assertEqual(app.player.weapons[0].current_ammo, 1)
        self.assertFalse(app.player.is_dead)

    def test_named_target_hit_does_not_refill_the_revolver(self) -> None:
        world = World()
        target_position = glm.vec3(0.0, 0.9, -5.0)
        target_scale = glm.vec3(2.0, 2.0, 0.2)
        world.boxes.append((
            target_position,
            target_scale,
            glm.vec3(1.0, 0.0, 0.0),
        ))
        world.target_positions = [target_position]
        world.named_target_positions = [target_position]
        world.target_position = target_position
        world.target_scale = target_scale
        world.target_colors = [glm.vec3(1.0, 0.0, 0.0)]
        world.target_color = glm.vec3(1.0, 0.0, 0.0)
        app = self._create_live_shot_app(world)
        app.player.weapons[0].current_ammo = 2

        app._fire_revolver()

        # Legacy target props are world geometry: they still flash, but the
        # round is consumed and ammo is never refunded.
        self.assertEqual(app.player.weapons[0].current_ammo, 1)
        self.assertEqual(world.target_hit_count, 1)

    def test_ranged_enemy_starts_with_80_health_and_requested_texture(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))

        self.assertEqual(enemy.health, 80.0)
        self.assertEqual(enemy.speed, 3.0)
        self.assertEqual(
            enemy.texture_path,
            Path("assets/textures/enemyranged.png"),
        )
        self.assertTrue(enemy.texture_path.is_file())

    def test_ranged_enemy_chases_when_wall_blocks_line_of_sight(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0), speed=2.0)
        wall = (
            glm.vec3(0.0, 0.9, -2.0),
            glm.vec3(2.0, 1.8, 0.2),
            glm.vec3(1.0),
        )

        enemy.update(0.5, glm.vec3(0.0, 0.0, -5.0), [wall])

        self.assertIs(enemy.state, RangedEnemyState.SEEKING)
        self.assertLess(enemy.position.z, 0.0)
        self.assertGreater(enemy.position.z, -1.61)

    def test_ranged_enemy_stays_dormant_behind_cover_until_los(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        wall = (
            glm.vec3(0.0, 0.9, -10.0),
            glm.vec3(2.0, 2.0, 1.0),
            glm.vec3(1.0),
        )
        player_position = glm.vec3(0.0, 0.0, -20.0)

        enemy.update(0.1, player_position, [wall])

        self.assertFalse(enemy.activated)
        self.assertEqual(enemy.position, glm.vec3(0.0))
        self.assertIs(enemy.state, RangedEnemyState.SEEKING)

        enemy.update(0.1, player_position, [])

        self.assertTrue(enemy.activated)
        self.assertIs(enemy.state, RangedEnemyState.SHOOTING)

    def test_ranged_enemy_activates_when_close_behind_cover(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        wall = (
            glm.vec3(0.0, 0.9, -4.0),
            glm.vec3(2.0, 2.0, 1.0),
            glm.vec3(1.0),
        )

        enemy.update(0.1, glm.vec3(0.0, 0.0, -8.0), [wall])

        self.assertTrue(enemy.activated)
        self.assertIs(enemy.state, RangedEnemyState.SEEKING)
        self.assertLess(enemy.position.z, 0.0)

    def test_ranged_enemy_telegraphs_then_applies_damage(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(0.0, 0.0, -5.0))

        enemy.update(0.3, player.position, [])
        self.assertEqual(len(enemy.projectiles), 0)
        self.assertAlmostEqual(enemy.telegraph_timer, 0.3)
        enemy.update(0.35, player.position, [])

        self.assertEqual(len(enemy.projectiles), 1)
        self.assertEqual(player.health, 100.0)
        self.assertIs(enemy.state, RangedEnemyState.SHOOTING)

        enemy.projectiles[0].update(1.0, player, [])

        self.assertEqual(player.health, 70.0)
        self.assertFalse(enemy.projectiles[0].active)

    def test_ranged_enemy_uses_locked_defaults(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))

        self.assertEqual(enemy.health, 80.0)
        self.assertEqual(enemy.damage, 30.0)
        self.assertEqual(enemy.telegraph_duration, 0.6)
        self.assertEqual(enemy.shot_cooldown, 2.5)
        self.assertEqual(enemy.min_range, 8.0)
        self.assertEqual(enemy.max_range, 12.0)

    def test_ranged_enemy_cancels_telegraph_if_los_breaks(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        player_position = glm.vec3(0.0, 0.0, -5.0)
        wall = (
            glm.vec3(0.0, 0.9, -2.0),
            glm.vec3(2.0, 1.8, 0.2),
            glm.vec3(1.0),
        )

        enemy.update(0.2, player_position, [])
        enemy.update(0.1, player_position, [wall])
        enemy.update(0.59, player_position, [])
        enemy.update(0.02, player_position, [])

        self.assertEqual(len(enemy.projectiles), 1)

    def test_ranged_projectile_aims_at_shot_time_position_and_can_be_dodged(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(0.0, 0.0, -5.0))
        enemy.update(0.81, player.position, [])
        projectile = enemy.projectiles[0]
        shot_target = glm.vec3(projectile.target_position)

        player.position.x = 2.0
        projectile.update(1.0, player, [])

        self.assertEqual(projectile.target_position, shot_target)
        self.assertEqual(player.health, 100.0)
        self.assertFalse(projectile.active)

    def test_ranged_projectile_stops_at_world_obstacle(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(0.0, 0.0, -5.0))
        enemy.update(0.81, player.position, [])
        projectile = enemy.projectiles[0]
        wall = (
            glm.vec3(0.0, 0.9, -2.0),
            glm.vec3(2.0, 1.8, 0.2),
            glm.vec3(1.0),
        )

        projectile.update(1.0, player, [wall])

        self.assertEqual(player.health, 100.0)
        self.assertFalse(projectile.active)

    def test_exploder_uses_locked_defaults(self) -> None:
        enemy = ExploderEnemy(glm.vec3(0.0))

        self.assertEqual(enemy.health, 50.0)
        self.assertEqual(enemy.damage, 50.0)
        self.assertAlmostEqual(enemy.speed, 3.0 * 1.2)
        self.assertEqual(enemy.blast_radius, 2.5)
        self.assertFalse(enemy.exploded)

    def test_exploder_detonates_on_contact_and_damages_player(self) -> None:
        enemy = ExploderEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(0.5, 0.0, 0.0))

        enemy.update(0.1, player.position, player=player)

        self.assertTrue(enemy.exploded)
        self.assertEqual(enemy.health, 0.0)
        self.assertEqual(player.health, 50.0)

    def test_exploder_blast_damages_nearby_enemies_only(self) -> None:
        enemy = ExploderEnemy(glm.vec3(0.0))
        player = Player(glm.vec3(0.5, 0.0, 0.0))
        near = MeleeEnemy(glm.vec3(2.0, 0.0, 0.0))
        far = MeleeEnemy(glm.vec3(4.0, 0.0, 0.0))

        enemy.update(
            0.1,
            player.position,
            player=player,
            enemies=(near, far),
        )

        self.assertEqual(near.health, 10.0)
        self.assertEqual(far.health, 60.0)

    def test_shooting_an_exploder_kills_it_without_exploding(self) -> None:
        enemy = ExploderEnemy(glm.vec3(0.0))
        enemy.take_damage(50.0, enemy.position.y, headshot_multiplier=1.0)

        self.assertEqual(enemy.health, 0.0)
        self.assertFalse(enemy.exploded)

    def test_ranged_enemy_does_not_move_while_shooting(self) -> None:
        enemy = RangedEnemy(glm.vec3(0.0))
        starting_position = glm.vec3(enemy.position)

        enemy.update(0.2, glm.vec3(0.0, 0.0, -5.0), [])
        enemy.update(0.2, glm.vec3(0.0, 0.0, -5.0), [])

        self.assertEqual(enemy.state, RangedEnemyState.SHOOTING)
        self.assertEqual(enemy.position, starting_position)


if __name__ == "__main__":
    unittest.main()
