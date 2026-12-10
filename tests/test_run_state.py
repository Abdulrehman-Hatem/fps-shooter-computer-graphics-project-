"""Headless tests for procedural run progression rules."""

import unittest

from src.game.core.run_state import RunState


class RunStateTests(unittest.TestCase):
    def test_new_run_starts_on_floor_one_with_three_attempts(self) -> None:
        run = RunState(seed=42)

        self.assertEqual(run.floor_index, 1)
        self.assertEqual(run.floor_count, 5)
        self.assertEqual(run.attempts_left, 3)
        self.assertEqual(run.floors_cleared, 0)
        self.assertFalse(run.finished)
        self.assertFalse(run.completed)

    def test_invalid_arguments_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            RunState(seed=True)
        with self.assertRaises(ValueError):
            RunState(seed=1, floor_count=3)
        with self.assertRaises(ValueError):
            RunState(seed=1, attempts_left=0)
        with self.assertRaises(ValueError):
            RunState(seed=1, floor_index=6)

    def test_hud_label_shows_floor_and_remaining_attempts(self) -> None:
        run = RunState(seed=1)

        self.assertEqual(run.hud_label, "FLOOR 1/5   ATTEMPTS 3")
        run.retry_floor()
        self.assertEqual(run.hud_label, "FLOOR 1/5   ATTEMPTS 2")

    def test_enter_floor_clamps_and_snapshots_loadout(self) -> None:
        run = RunState(seed=7)

        run.enter_floor(health=140.0, ammo=99)

        self.assertEqual(run.carried_health, 100.0)
        self.assertEqual(run.carried_ammo, 6)
        self.assertEqual(run.floor_entry_health, 100.0)
        self.assertEqual(run.floor_entry_ammo, 6)

        run.enter_floor(health=-20.0, ammo=-4)

        self.assertEqual(run.carried_health, 1.0)
        self.assertEqual(run.carried_ammo, 0)
        self.assertEqual(run.floor_entry_health, 1.0)
        self.assertEqual(run.floor_entry_ammo, 0)

    def test_complete_floor_banks_stats_and_advances(self) -> None:
        run = RunState(seed=11)
        run.enter_floor(80.0, 3)

        run.complete_floor(
            health=65.0,
            ammo=2,
            kills=7,
            shots_fired=10,
            shots_hit=6,
        )

        self.assertEqual(run.floor_index, 2)
        self.assertEqual(run.floors_cleared, 1)
        self.assertEqual(run.kills, 7)
        self.assertEqual(run.shots_fired, 10)
        self.assertEqual(run.shots_hit, 6)
        self.assertEqual(run.carried_health, 65.0)
        self.assertEqual(run.carried_ammo, 2)
        self.assertAlmostEqual(run.accuracy, 60.0)
        self.assertFalse(run.finished)

    def test_completing_the_last_floor_finishes_the_run(self) -> None:
        run = RunState(seed=11, floor_count=4, floor_index=4)
        run.enter_floor(50.0, 1)

        run.complete_floor(50.0, 1, 3, 4, 3)

        self.assertTrue(run.finished)
        self.assertTrue(run.completed)
        self.assertFalse(run.failed)
        self.assertEqual(run.floors_cleared, 1)
        self.assertEqual(run.floor_index, 4)

    def test_retry_spends_attempts_then_fails_the_run(self) -> None:
        run = RunState(seed=3)

        self.assertTrue(run.retry_floor())
        self.assertEqual(run.attempts_left, 2)
        self.assertTrue(run.retry_floor())
        self.assertEqual(run.attempts_left, 1)
        self.assertFalse(run.retry_floor())

        self.assertEqual(run.attempts_left, 0)
        self.assertTrue(run.finished)
        self.assertTrue(run.failed)
        self.assertFalse(run.completed)

    def test_elapsed_only_accumulates_while_active(self) -> None:
        run = RunState(seed=5)

        run.add_elapsed(1.5)
        run.add_elapsed(-2.0)
        run.add_elapsed(float("nan"))
        self.assertEqual(run.elapsed, 1.5)

        run.finish(completed=True)
        run.add_elapsed(4.0)
        self.assertEqual(run.elapsed, 1.5)

    def test_record_is_json_safe(self) -> None:
        run = RunState(seed=99)
        run.add_elapsed(63.456)
        run.complete_floor(70.0, 4, 12, 20, 13)

        record = run.record()

        self.assertEqual(record["seed"], 99)
        self.assertEqual(record["floors_cleared"], 1)
        self.assertEqual(record["seconds"], 63.46)
        self.assertEqual(record["accuracy"], 65.0)
        self.assertEqual(record["attempts_left"], 3)

    def test_completing_a_finished_run_is_rejected(self) -> None:
        run = RunState(seed=1)
        run.finish(completed=True)

        with self.assertRaises(RuntimeError):
            run.complete_floor(1.0, 1, 0, 0, 0)


if __name__ == "__main__":
    unittest.main()
