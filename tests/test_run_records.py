"""Headless tests for the separate run-record file."""

import json
import tempfile
import unittest
from pathlib import Path

from src.game.core.run_records import (
    RUNS_PATH,
    best_run,
    load_runs,
    save_run_record,
)


def _run(
    seed: int = 1,
    completed: bool = False,
    floors_cleared: int = 0,
    seconds: float = 60.0,
    kills: int = 0,
) -> dict:
    return {
        "seed": seed,
        "completed": completed,
        "floors_cleared": floors_cleared,
        "floor_count": 5,
        "seconds": seconds,
        "kills": kills,
        "accuracy": 50.0,
        "attempts_left": 1,
    }


class RunRecordTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.path = Path(self._temp.name) / "runs.json"

    def tearDown(self) -> None:
        self._temp.cleanup()

    def test_missing_file_loads_empty(self) -> None:
        self.assertEqual(load_runs(self.path), [])

    def test_first_run_is_best_and_round_trips(self) -> None:
        is_new_best, best = save_run_record(_run(seed=7), self.path)

        self.assertTrue(is_new_best)
        self.assertEqual(best["seed"], 7)
        self.assertEqual(load_runs(self.path)[0]["seed"], 7)
        self.assertTrue(json.loads(self.path.read_text())[0]["completed"] is False)

    def test_completed_run_outranks_a_faster_failed_run(self) -> None:
        save_run_record(_run(seed=1, seconds=10.0, floors_cleared=4), self.path)

        is_new_best, best = save_run_record(
            _run(seed=2, completed=True, floors_cleared=5, seconds=300.0),
            self.path,
        )

        self.assertTrue(is_new_best)
        self.assertEqual(best["seed"], 2)

    def test_more_floors_then_lower_time_breaks_ties(self) -> None:
        save_run_record(
            _run(seed=1, completed=True, floors_cleared=5, seconds=200.0),
            self.path,
        )

        is_new_best, best = save_run_record(
            _run(seed=2, completed=True, floors_cleared=5, seconds=100.0),
            self.path,
        )

        self.assertTrue(is_new_best)
        self.assertEqual(best["seed"], 2)

    def test_worse_run_is_not_best(self) -> None:
        save_run_record(
            _run(seed=1, completed=True, floors_cleared=5, seconds=100.0),
            self.path,
        )

        is_new_best, best = save_run_record(
            _run(seed=2, completed=False, floors_cleared=2, seconds=50.0),
            self.path,
        )

        self.assertFalse(is_new_best)
        self.assertEqual(best["seed"], 1)

    def test_invalid_rows_are_filtered_and_bad_input_rejected(self) -> None:
        self.path.write_text(
            json.dumps([{"seed": 1}, "nope", {"seed": 2}]),
            encoding="utf-8",
        )
        self.assertEqual(load_runs(self.path), [])

        with self.assertRaises(ValueError):
            save_run_record({"seed": 1}, self.path)

    def test_best_run_handles_empty_history(self) -> None:
        self.assertIsNone(best_run([]))
        self.assertEqual(RUNS_PATH.name, "runs.json")



    def test_real_timed_completion_outranks_zero_second_synthetic_entry(self) -> None:
        save_run_record(
            _run(seed=424242, completed=True, floors_cleared=5, seconds=0.0),
            self.path,
        )
        is_new_best, best = save_run_record(
            _run(seed=99, completed=True, floors_cleared=5, seconds=45.2),
            self.path,
        )
        self.assertTrue(is_new_best)
        self.assertEqual(best["seed"], 99)


if __name__ == "__main__":

    unittest.main()
