"""Focused tests for the enemy AI budget and render LOD helpers."""

import unittest
from types import SimpleNamespace

import glm

from src.game.core.app import App
from src.game.rendering.melee_enemy_model import (
    CORE_ENEMY_NODE_NAMES,
    Enemy3D,
    should_draw_enemy_node,
)


class EnemyNodeLodTests(unittest.TestCase):
    def test_none_distance_preserves_full_detail(self) -> None:
        for name in (
            "Pelvis",
            "Torso",
            "Head",
            "Special",
            "LeftThigh",
            "LeftShin",
            "RightThigh",
            "RightShin",
        ):
            self.assertTrue(should_draw_enemy_node(name, None))

    def test_near_distance_draws_every_node(self) -> None:
        self.assertTrue(should_draw_enemy_node("LeftShin", 20.0))
        self.assertTrue(should_draw_enemy_node("Pelvis", 0.0))

    def test_far_distance_keeps_only_core_nodes(self) -> None:
        for name in CORE_ENEMY_NODE_NAMES:
            self.assertTrue(should_draw_enemy_node(name, 20.01))
        for name in ("LeftThigh", "LeftShin", "RightThigh", "RightShin"):
            self.assertFalse(should_draw_enemy_node(name, 20.01))


class _RecordingRenderer:
    def __init__(self) -> None:
        self.shadow_calls = []
        self.instance_calls = []

    def draw_shadow(self, *args):
        self.shadow_calls.append(args)

    def draw_instance(self, **kwargs):
        self.instance_calls.append(kwargs)


class EnemyDrawLodTests(unittest.TestCase):
    def _draw(self, distance) -> _RecordingRenderer:
        renderer = _RecordingRenderer()
        enemy = Enemy3D(kind="melee", position=(0.0, 0.0, 0.0))
        enemy.draw(
            renderer,
            glm.mat4(1.0),
            glm.mat4(1.0),
            distance=distance,
        )
        return renderer

    def test_shadow_drawn_without_distance(self) -> None:
        renderer = self._draw(None)
        self.assertEqual(len(renderer.shadow_calls), 1)
        self.assertIsNone(renderer.instance_calls[0]["lod_distance"])

    def test_shadow_drawn_inside_threshold(self) -> None:
        renderer = self._draw(18.0)
        self.assertEqual(len(renderer.shadow_calls), 1)

    def test_shadow_skipped_beyond_threshold(self) -> None:
        renderer = self._draw(18.01)
        self.assertEqual(renderer.shadow_calls, [])
        self.assertEqual(renderer.instance_calls[0]["lod_distance"], 18.01)


class _FakeEnemy:
    def __init__(self, x: float) -> None:
        self.position = glm.vec3(x, 0.0, 0.0)
        self.is_dead = False
        self.kind = "melee"
        self.state = "idle"
        self.gravity = -20.0
        self.vertical_velocity = 0.0
        self.on_ground = True
        self.simplify_flags = []
        self.update_calls = 0

    def update(
        self,
        dt,
        player_pos,
        world_boxes,
        prop_collision_boxes,
        all_enemies,
        simplify_ai,
    ):
        self.update_calls += 1
        self.simplify_flags.append(simplify_ai)
        return False


class EnemyAiBudgetTests(unittest.TestCase):
    def _make_app(self, enemies) -> App:
        app = App.__new__(App)
        app.player = SimpleNamespace(
            position=glm.vec3(0.0, 0.0, 0.0),
            take_damage=lambda amount: None,
        )
        app.world = SimpleNamespace(boxes=[], prop_collision_boxes=[])
        app.ranged_projectiles = []
        app._all_enemies = lambda: enemies
        app._update_enemy_audio = lambda *args: None
        app._resolve_enemy_wall_collision = lambda *args: None
        app._prune_dead_enemies = lambda: None
        return app

    def test_only_nearest_ten_enemies_run_full_ai(self) -> None:
        enemies = [_FakeEnemy(float(x)) for x in range(1, 16)]
        app = self._make_app(enemies)

        app._update_enemies(1.0 / 60.0)

        full_ai = [enemy for enemy in enemies if enemy.simplify_flags == [False]]
        simplified = [enemy for enemy in enemies if enemy.simplify_flags == [True]]
        self.assertEqual(len(full_ai), App.MAX_FULL_AI_ENEMIES)
        self.assertEqual(len(simplified), 5)
        # The nearest ten are the ones that kept full AI.
        self.assertEqual(
            sorted(enemy.position.x for enemy in full_ai),
            [float(x) for x in range(1, 11)],
        )

    def test_enemies_beyond_cull_distance_skip_ai_update(self) -> None:
        far = _FakeEnemy(50.0)
        app = self._make_app([far])

        app._update_enemies(0.5)

        self.assertEqual(far.update_calls, 0)
        self.assertTrue(far.on_ground)
        self.assertEqual(far.position.y, 0.0)

    def test_dead_enemies_are_ignored(self) -> None:
        dead = _FakeEnemy(1.0)
        dead.is_dead = True
        app = self._make_app([dead])

        app._update_enemies(1.0 / 60.0)

        self.assertEqual(dead.update_calls, 0)


if __name__ == "__main__":
    unittest.main()
