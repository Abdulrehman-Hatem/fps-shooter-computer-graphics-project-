"""Focused tests for persisted best-time records."""

import json
import tempfile
import unittest
from pathlib import Path

from src.game.core.records import best_time, load_records, save_record


class RecordsTests(unittest.TestCase):
    def test_missing_file_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "missing.json"

            self.assertEqual(load_records(path), {})
            self.assertIsNone(best_time("level1", path))

    def test_first_save_is_best_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save" / "times.json"

            is_best, best = save_record("level1", 42.5, path)
            loaded = load_records(path)
            stored = best_time("level1", path)

        self.assertTrue(is_best)
        self.assertEqual(best, 42.5)
        self.assertEqual(loaded, {"level1": 42.5})
        self.assertEqual(stored, 42.5)

    def test_slower_time_does_not_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"

            save_record("level1", 30.0, path)
            is_best, best = save_record("level1", 45.0, path)

            self.assertFalse(is_best)
            self.assertEqual(best, 30.0)
            self.assertEqual(best_time("level1", path), 30.0)

    def test_faster_time_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"

            save_record("level1", 30.0, path)
            is_best, best = save_record("level1", 20.0, path)

            self.assertTrue(is_best)
            self.assertEqual(best, 20.0)
            self.assertEqual(best_time("level1", path), 20.0)

    def test_corrupt_json_falls_back_and_still_saves(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"
            path.write_text("{not json", encoding="utf-8")

            self.assertEqual(load_records(path), {})
            is_best, best = save_record("level1", 12.0, path)

            self.assertTrue(is_best)
            self.assertEqual(best, 12.0)
            self.assertEqual(best_time("level1", path), 12.0)

    def test_non_dict_json_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"
            path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")

            self.assertEqual(load_records(path), {})

    def test_invalid_values_are_ignored_on_load(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"
            path.write_text(
                json.dumps({
                    "valid": 10.0,
                    "negative": -3.0,
                    "zero": 0.0,
                    "string": "12.0",
                    "none": None,
                    "boolean": True,
                    "nan": float("nan"),
                    "inf": float("inf"),
                }),
                encoding="utf-8",
            )

            records = load_records(path)

        self.assertEqual(records, {"valid": 10.0})

    def test_save_record_rejects_invalid_times(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"

            for seconds in (0.0, -1.0, float("nan"), float("inf"), float("-inf")):
                with self.subTest(seconds=seconds):
                    with self.assertRaises(ValueError):
                        save_record("level1", seconds, path)

    def test_records_are_keyed_by_level_and_independent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "times.json"

            save_record("level1", 50.0, path)
            save_record("level2", 80.0, path)
            save_record("level1", 40.0, path)

            self.assertEqual(best_time("level1", path), 40.0)
            self.assertEqual(best_time("level2", path), 80.0)
            self.assertIsNone(best_time("level3", path))


if __name__ == "__main__":
    unittest.main()
