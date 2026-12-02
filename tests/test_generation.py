"""Headless determinism, budget, and navigation tests for floor generation."""

from __future__ import annotations

import copy
import math
import time
import unittest
from unittest import mock

import glm

from src.game.generation import (
    THEMES,
    generate_floor,
    theme_for_floor,
    validate_layout,
)
from src.game.level_layout import BoxSpec


_LIGHT_PROP_IDS = {
    "caged_ceiling_pendant",
    "industrial_flood_bar",
    "wall_torch_sconce",
    "sacrificial_floor_brazier",
    "portable_tripod_worklight",
}


def _vector_signature(vector: glm.vec3) -> tuple[float, float, float]:
    return tuple(round(float(value), 5) for value in vector)


def _layout_signature(layout) -> tuple:
    """Capture every generated field that affects runtime or debugging."""
    return (
        layout.seed,
        layout.floor_index,
        layout.floor_count,
        layout.theme.theme_id,
        tuple(
            (
                _vector_signature(box.position),
                _vector_signature(box.scale),
                box.material,
            )
            for box in layout.boxes
        ),
        _vector_signature(layout.spawn_position),
        _vector_signature(layout.exit_position),
        tuple(_vector_signature(position) for position in layout.melee_spawns),
        tuple(_vector_signature(position) for position in layout.ranged_spawns),
        tuple(_vector_signature(position) for position in layout.exploder_spawns),
        tuple(_vector_signature(position) for position in layout.ammo_spawns),
        tuple(_vector_signature(position) for position in layout.health_spawns),
        tuple(
            (
                prop.prop_id,
                _vector_signature(prop.position),
                prop.yaw_degrees,
                prop.scale,
            )
            for prop in layout.props
        ),
        tuple(
            (
                room.room_id,
                _vector_signature(room.center),
                _vector_signature(room.size),
                room.archetype,
                room.tags,
            )
            for room in layout.rooms
        ),
        layout.floor_y,
        layout.kill_y,
        layout.route_length,
        layout.generation_attempt,
    )


def _enemy_count(layout) -> int:
    return (
        len(layout.melee_spawns)
        + len(layout.ranged_spawns)
        + len(layout.exploder_spawns)
    )


def _assert_spawn_and_exit_clear(test: unittest.TestCase, layout) -> None:
    markers = (
        ("spawn", layout.spawn_position),
        ("exit", layout.exit_position),
    )
    for label, position in markers:
        supported = False
        for box in layout.boxes:
            half = box.scale * 0.5
            minimum = box.position - half
            maximum = box.position + half
            if (
                minimum.x <= position.x <= maximum.x
                and minimum.z <= position.z <= maximum.z
                and abs(maximum.y - position.y) <= 0.06
            ):
                supported = True
            if maximum.y <= position.y + 0.06 or minimum.y >= position.y + 1.8:
                continue
            closest_x = max(minimum.x, min(position.x, maximum.x))
            closest_z = max(minimum.z, min(position.z, maximum.z))
            distance_squared = (
                (position.x - closest_x) ** 2 + (position.z - closest_z) ** 2
            )
            test.assertGreaterEqual(
                distance_squared,
                0.35 ** 2 - 1.0e-5,
                f"{label} lacks standing clearance",
            )
        test.assertTrue(supported, f"{label} is not standing on a floor")


class GeneratedFloorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        started = time.perf_counter()
        cls.layouts = [
            generate_floor(seed=1000 + index, floor_index=index % 5 + 1)
            for index in range(210)
        ]
        cls.generation_seconds = time.perf_counter() - started

    def test_210_seeds_generate_without_validation_errors(self) -> None:
        failures = []
        for layout in self.layouts:
            errors = validate_layout(layout)
            if errors:
                failures.append((layout.seed, layout.floor_index, errors))
        self.assertEqual(failures, [])

    def test_210_floor_generation_stays_within_time_budget(self) -> None:
        self.assertLess(self.generation_seconds, 40.0)

    def test_geometry_entity_and_light_budgets(self) -> None:
        for layout in self.layouts:
            with self.subTest(seed=layout.seed, floor=layout.floor_index):
                self.assertGreaterEqual(len(layout.boxes), 150)
                self.assertLessEqual(len(layout.boxes), 450)
                self.assertGreaterEqual(len(layout.rooms), 10)
                self.assertLessEqual(len(layout.rooms), 14)
                self.assertTrue(all(0 <= box.material <= 7 for box in layout.boxes))
                light_count = sum(
                    prop.prop_id in _LIGHT_PROP_IDS for prop in layout.props
                )
                self.assertGreaterEqual(light_count, 3)
                self.assertLessEqual(light_count, 6)
                self.assertGreaterEqual(len(layout.health_spawns), 1)
                self.assertIn(len(layout.ammo_spawns), (1, 2))
                self.assertGreaterEqual(_enemy_count(layout), 12)
                self.assertLessEqual(_enemy_count(layout), 24)
                self.assertGreaterEqual(layout.route_length, 25.0)
                self.assertLessEqual(layout.route_length, 160.0)

    def test_enemies_have_spawn_distance_and_clear_markers(self) -> None:
        for layout in self.layouts:
            enemies = (
                layout.melee_spawns
                + layout.ranged_spawns
                + layout.exploder_spawns
            )
            for position in enemies:
                self.assertGreaterEqual(
                    math.dist(tuple(position), tuple(layout.spawn_position)),
                    8.0,
                )
            _assert_spawn_and_exit_clear(self, layout)

    def test_all_six_archetypes_are_reachable(self) -> None:
        archetypes = {
            room.archetype for layout in self.layouts for room in layout.rooms
        }
        self.assertEqual(archetypes, {
            "pillar_hall",
            "cross_arena",
            "catwalk_ring",
            "pit_and_bridge",
            "split_level",
            "crate_yard",
        })

    def test_different_seeds_produce_different_layouts(self) -> None:
        signatures = {
            _layout_signature(layout) for layout in self.layouts[:60]
        }
        self.assertGreaterEqual(len(signatures), 58)


class GenerationDeterminismTests(unittest.TestCase):
    def test_same_arguments_produce_identical_layout_and_attempt(self) -> None:
        for seed, floor_index in ((0, 1), (42, 3), (987654, 5), (-17, 2)):
            with self.subTest(seed=seed, floor=floor_index):
                first = generate_floor(seed, floor_index)
                second = generate_floor(seed, floor_index)
                self.assertEqual(_layout_signature(first), _layout_signature(second))
                self.assertEqual(first.generation_attempt, second.generation_attempt)

    def test_explicit_theme_is_used_deterministically(self) -> None:
        first = generate_floor(73, 2, theme=THEMES[0])
        second = generate_floor(73, 2, theme=THEMES[0])
        self.assertIs(first.theme, THEMES[0])
        self.assertEqual(_layout_signature(first), _layout_signature(second))

    def test_failed_attempt_rerolls_and_records_attempt_index(self) -> None:
        with mock.patch(
            "src.game.generation.generator.validate_layout",
            side_effect=(["forced failure"], []),
        ) as validator:
            layout = generate_floor(91, 2)
        self.assertEqual(layout.generation_attempt, 1)
        self.assertEqual(validator.call_count, 2)

    def test_exhausted_attempts_raise_with_validation_details(self) -> None:
        with mock.patch(
            "src.game.generation.generator.validate_layout",
            return_value=["forced validation detail"],
        ):
            with self.assertRaisesRegex(RuntimeError, "forced validation detail"):
                generate_floor(91, 2, max_attempts=2)

    def test_invalid_floor_and_attempt_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            generate_floor(1, 0)
        with self.assertRaises(ValueError):
            generate_floor(1, 1, max_attempts=0)


class ThemeSelectionTests(unittest.TestCase):
    def test_all_themes_are_reachable_and_runs_do_not_repeat_adjacently(self) -> None:
        seen = set()
        for run_seed in range(60):
            themes = [theme_for_floor(run_seed, floor, 5) for floor in range(1, 6)]
            seen.update(theme.theme_id for theme in themes)
            self.assertTrue(all(
                first.theme_id != second.theme_id
                for first, second in zip(themes, themes[1:])
            ))
            for floor, theme in enumerate(themes, start=1):
                self.assertEqual(theme, theme_for_floor(run_seed, floor, 5))
        self.assertEqual(seen, {theme.theme_id for theme in THEMES})

    def test_theme_selection_supports_configurable_run_lengths(self) -> None:
        for floor_count in range(4, 7):
            themes = [
                theme_for_floor(8128, floor, floor_count)
                for floor in range(1, floor_count + 1)
            ]
            self.assertTrue(all(
                first.theme_id != second.theme_id
                for first, second in zip(themes, themes[1:])
            ))


class ValidatorRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.layout = generate_floor(1234, 1)
        self.assertEqual(validate_layout(self.layout), [])

    def test_duplicate_markers_are_rejected(self) -> None:
        self.layout.ammo_spawns.append(glm.vec3(self.layout.health_spawns[0]))
        errors = validate_layout(self.layout)
        self.assertTrue(any("duplicate marker" in error for error in errors))

    def test_enemy_too_close_to_spawn_is_rejected(self) -> None:
        self.layout.melee_spawns[0] = glm.vec3(self.layout.spawn_position)
        errors = validate_layout(self.layout)
        self.assertTrue(any("from spawn" in error for error in errors))

    def test_buried_exit_is_rejected(self) -> None:
        exit_position = self.layout.exit_position
        self.layout.boxes.append(BoxSpec(
            glm.vec3(exit_position.x, 1.0, exit_position.z),
            glm.vec3(1.0, 2.0, 1.0),
            0,
        ))
        errors = validate_layout(self.layout)
        self.assertTrue(any("standing clearance" in error for error in errors))

    def test_validator_never_accepts_a_changed_invalid_layout(self) -> None:
        invalid = copy.deepcopy(self.layout)
        invalid.route_length = 500.0
        self.assertTrue(validate_layout(invalid))


if __name__ == "__main__":
    unittest.main()
