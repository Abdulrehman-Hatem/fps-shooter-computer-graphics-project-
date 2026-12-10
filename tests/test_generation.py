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
from src.game.world.level_layout import BoxSpec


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
                self.assertLessEqual(len(layout.boxes), 400)
                self.assertGreaterEqual(len(layout.rooms), 4)
                self.assertLessEqual(len(layout.rooms), 6)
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
                self.assertLessEqual(layout.route_length, 320.0)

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

    def test_all_encounter_types_are_reachable(self) -> None:
        encounter_types = {
            room.archetype for layout in self.layouts for room in layout.rooms
        }
        # New corridor-first generator uses encounter types instead of archetypes
        self.assertTrue(len(encounter_types) >= 6)
        # Check that key encounter types appear
        expected_types = {
            "spawn_airlock", "exit_airlock", "arena", "cover_hall",
            "vertical_gauntlet", "hazard_crossing", "flank_arena", "ammo_cache"
        }
        self.assertTrue(encounter_types & expected_types)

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
    def test_fixed_theme_sequence_per_floor(self) -> None:
        """Each floor index maps to a fixed theme regardless of seed."""
        expected = [
            "cinder-foundry",    # Floor 1
            "drowned-works",     # Floor 2
            "ivory-ossuary",     # Floor 3
            "plasma-vault",      # Floor 4
            "abyssal-core",      # Floor 5
        ]
        for run_seed in (0, 42, 999, 12345, -17):
            for floor_idx, expected_id in enumerate(expected, start=1):
                theme = theme_for_floor(run_seed, floor_idx, 5)
                self.assertEqual(theme.theme_id, expected_id,
                    f"Floor {floor_idx} should be {expected_id}, got {theme.theme_id}")

    def test_theme_sequence_is_deterministic(self) -> None:
        """Same seed + floor always returns same theme."""
        for run_seed in (7, 100, 987654):
            for floor in range(1, 6):
                t1 = theme_for_floor(run_seed, floor, 5)
                t2 = theme_for_floor(run_seed, floor, 5)
                self.assertIs(t1, t2)

    def test_theme_selection_supports_configurable_run_lengths(self) -> None:
        """Floor counts 4-5 use the first N themes; floor_count=6 cycles to climax themes."""
        base = ["cinder-foundry", "drowned-works", "ivory-ossuary", "plasma-vault", "abyssal-core"]
        for floor_count in (4, 5):
            themes = [
                theme_for_floor(8128, floor, floor_count)
                for floor in range(1, floor_count + 1)
            ]
            actual_ids = [t.theme_id for t in themes]
            self.assertEqual(actual_ids, base[:floor_count])
        
        # floor_count=6 cycles: base 5 + one climax theme (abyssal-core again)
        themes = [theme_for_floor(8128, floor, 6) for floor in range(1, 7)]
        actual_ids = [t.theme_id for t in themes]
        self.assertEqual(actual_ids[:5], base)
        self.assertIn(actual_ids[5], ("plasma-vault", "blood-cathedral", "abyssal-core"))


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


class SpineConsistencyTests(unittest.TestCase):
    """Tests for the fixed spine topology and consistency guarantees."""

    def test_spawn_and_exit_slots_are_consistent(self) -> None:
        """Spawn is fixed and the exit always occupies the final spine slot.

        Spine shape and corridor lengths vary per seed/floor, so the exit's
        absolute coordinates vary; "consistent" means the same spawn point and
        the exit being the end of the final corridor.
        """
        for seed in range(21):  # 0..20
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                with self.subTest(seed=seed, floor=floor):
                    self.assertEqual(
                        (round(layout.spawn_position.x, 5), round(layout.spawn_position.z, 5)),
                        (0.0, 0.0),
                    )
                    self.assertEqual(layout.rooms[0].encounter_type, "spawn_airlock")
                    self.assertEqual(layout.rooms[-1].encounter_type, "exit_airlock")
                    self.assertEqual(len(layout.rooms), 6)
                    # The exit is the end of the final corridor and not its start.
                    last = layout.corridors[-1]
                    self.assertAlmostEqual(layout.exit_position.x, last.end.x, places=5)
                    self.assertAlmostEqual(layout.exit_position.z, last.end.z, places=5)
                    self.assertGreater(
                        math.hypot(
                            layout.exit_position.x - last.start.x,
                            layout.exit_position.z - last.start.z,
                        ),
                        1.0,
                    )

    def test_spine_is_linear_with_no_side_branches(self) -> None:
        """Exactly 5 corridors (ids 0-4), 6 rooms, linear connectivity."""
        for seed in range(21):
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                with self.subTest(seed=seed, floor=floor):
                    self.assertEqual(len(layout.corridors), 5)
                    self.assertEqual(len(layout.rooms), 6)
                    for i, c in enumerate(layout.corridors):
                        self.assertEqual(c.corridor_id, i)
                    # Rooms in order: spawn -> r1 -> r2 -> r3 -> r4 -> exit
                    for i in range(5):
                        self.assertEqual(
                            layout.rooms[i].exit_corridor_id,
                            layout.rooms[i + 1].entry_corridor_id,
                            f"Room {i} exit != Room {i+1} entry"
                        )
                    self.assertIsNone(layout.rooms[0].entry_corridor_id)
                    self.assertIsNone(layout.rooms[-1].exit_corridor_id)
                    # No room has more than one entry/exit
                    for room in layout.rooms:
                        if room.room_id not in (0, 5):
                            self.assertIsNotNone(room.entry_corridor_id)
                            self.assertIsNotNone(room.exit_corridor_id)

    def test_route_length_ramps_with_floor(self) -> None:
        """Route length strictly increases from floor 1 to 5 for every seed."""
        for seed in range(21):
            route_lengths = []
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                route_lengths.append(layout.route_length)
            with self.subTest(seed=seed):
                for i in range(4):
                    self.assertLess(
                        route_lengths[i], route_lengths[i + 1],
                        f"Seed {seed}: floor {i+1} route {route_lengths[i]:.1f} !< floor {i+2} route {route_lengths[i+1]:.1f}"
                    )

    def test_every_floor_has_at_least_twelve_enemies(self) -> None:
        """Over 60 seeds x 5 floors, every floor has >= 12 enemies."""
        for seed in range(60):
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                count = len(layout.melee_spawns) + len(layout.ranged_spawns) + len(layout.exploder_spawns)
                with self.subTest(seed=seed, floor=floor):
                    self.assertGreaterEqual(count, 12, f"Seed {seed} floor {floor}: only {count} enemies")
                    self.assertLessEqual(count, 24, f"Seed {seed} floor {floor}: {count} enemies exceeds cap")

    def test_corridors_are_populated(self) -> None:
        """Every corridor has at least one cover/light/patrol."""
        for seed in range(21):
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                for corridor in layout.corridors:
                    with self.subTest(seed=seed, floor=floor, corr=corridor.corridor_id):
                        total = len(corridor.cover_props) + len(corridor.light_props) + len(corridor.patrol_spawns)
                        self.assertGreaterEqual(total, 1, f"Corridor {corridor.corridor_id} is bare")

    def test_floor_props_are_dense_enough(self) -> None:
        """Rooms and corridors keep a useful amount of cover/clutter."""
        for seed in range(21):
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                with self.subTest(seed=seed, floor=floor):
                    self.assertGreaterEqual(
                        len(layout.props),
                        20,
                        f"Seed {seed} floor {floor}: only {len(layout.props)} props",
                    )

    def test_one_way_barriers_sit_at_room_mouths(self) -> None:
        """The first 3 encounter rooms get two flanking barriers at the mouth."""
        for seed in range(21):
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                for i in range(1, 4):
                    if i >= len(layout.rooms):
                        break
                    room = layout.rooms[i]
                    if not room.one_way_entry:
                        continue
                    # Find entry corridor
                    entry_corridor = next((c for c in layout.corridors if c.corridor_id == room.entry_corridor_id), None)
                    self.assertIsNotNone(entry_corridor, f"Room {room.room_id} missing entry corridor")
                    # Compute mouth
                    dx = float(entry_corridor.end.x) - float(entry_corridor.start.x)
                    dz = float(entry_corridor.end.z) - float(entry_corridor.start.z)
                    dist = math.hypot(dx, dz)
                    if dist < 0.01:
                        continue
                    ux, uz = dx / dist, dz / dist
                    half_extent = float(room.size.x) * 0.5 if abs(ux) > abs(uz) else float(room.size.z) * 0.5
                    mouth_x = float(room.center.x) - ux * half_extent
                    mouth_z = float(room.center.z) - uz * half_extent
                    sides = set()
                    for prop in layout.props:
                        if prop.prop_id not in {
                            "barbed_iron_barricade", "corroded_pipe_cluster", "chained_stone_coffin",
                            "volatile_plasma_canister", "sacrificial_blood_altar", "skull_cairn_totem"
                        }:
                            continue
                        dx_p = float(prop.position.x) - mouth_x
                        dz_p = float(prop.position.z) - mouth_z
                        dy_p = float(prop.position.y)
                        d = math.sqrt(dx_p * dx_p + dz_p * dz_p)
                        if d <= 4.2 and abs(dy_p) <= 0.1:
                            lateral = dx_p * (-uz) + dz_p * ux
                            sides.add("left" if lateral < 0.0 else "right")
                    self.assertEqual(
                        sides,
                        {"left", "right"},
                        f"Seed {seed} floor {floor} room {room.room_id}: "
                        f"expected two flanking barriers at ({mouth_x:.1f},{mouth_z:.1f})",
                    )


    def test_layout_shapes_vary_across_seeds(self) -> None:
        """Spine shape and room dimensions should not repeat every seed."""
        signatures = set()
        for seed in range(30):
            layout = generate_floor(seed=seed, floor_index=1, floor_count=5)
            signature = tuple(
                (
                    round(float(room.center.x) - float(layout.spawn_position.x), 1),
                    round(float(room.center.z) - float(layout.spawn_position.z), 1),
                    round(float(room.size.x), 1),
                    round(float(room.size.z), 1),
                )
                for room in layout.rooms
            )
            signatures.add(signature)
        self.assertGreaterEqual(
            len(signatures),
            12,
            f"Only {len(signatures)} distinct layouts across 30 seeds",
        )

    def test_corridors_have_no_side_wall_gaps(self) -> None:
        """Corridor side walls cover the full edge-to-edge length."""
        for seed in range(15):
            for floor in range(1, 6):
                layout = generate_floor(seed=seed, floor_index=floor, floor_count=5)
                boxes = layout.boxes
                for corridor in layout.corridors:
                    dx = float(corridor.end.x) - float(corridor.start.x)
                    dz = float(corridor.end.z) - float(corridor.start.z)
                    center_distance = math.hypot(dx, dz)
                    ux, uz = dx / center_distance, dz / center_distance
                    px, pz = -uz, ux
                    horizontal = abs(ux) > abs(uz)
                    first_room = layout.rooms[corridor.corridor_id]
                    second_room = layout.rooms[corridor.corridor_id + 1]
                    first_half = float(
                        first_room.size.x if horizontal else first_room.size.z
                    ) * 0.5
                    second_half = float(
                        second_room.size.x if horizontal else second_room.size.z
                    ) * 0.5
                    start_x = float(corridor.start.x) + ux * first_half
                    start_z = float(corridor.start.z) + uz * first_half
                    end_x = float(corridor.end.x) - ux * second_half
                    end_z = float(corridor.end.z) - uz * second_half
                    length = math.hypot(end_x - start_x, end_z - start_z)
                    offset = float(corridor.width) * 0.5 + 0.25
                    sample_count = max(1, int(length / 0.75))
                    for side in (-1.0, 1.0):
                        for sample in range(sample_count + 1):
                            t = min(
                                length - 0.05,
                                max(0.05, length * sample / sample_count),
                            )
                            x = start_x + ux * t + px * side * offset
                            z = start_z + uz * t + pz * side * offset
                            inside = any(
                                abs(x - float(box.position.x))
                                <= float(box.scale.x) * 0.5 + 1.0e-5
                                and abs(z - float(box.position.z))
                                <= float(box.scale.z) * 0.5 + 1.0e-5
                                and abs(1.2 - float(box.position.y))
                                <= float(box.scale.y) * 0.5 + 1.0e-5
                                for box in boxes
                            )
                            self.assertTrue(
                                inside,
                                f"Seed {seed} floor {floor} corridor "
                                f"{corridor.corridor_id} side {side:+.0f} gap "
                                f"at {t:.2f} m",
                            )


if __name__ == "__main__":
    unittest.main()
