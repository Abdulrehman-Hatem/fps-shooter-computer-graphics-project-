"""Focused tests for persisted settings."""

import json
import tempfile
import unittest
from pathlib import Path

from src.game.core.settings import (
    DEFAULT_SETTINGS,
    load_settings,
    save_settings,
)


class SettingsTests(unittest.TestCase):
    def test_missing_file_returns_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = load_settings(Path(temp_dir) / "missing.json")

        self.assertEqual(settings, DEFAULT_SETTINGS)

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save" / "settings.json"
            settings = dict(DEFAULT_SETTINGS)
            settings["mouse_sensitivity"] = 0.21
            settings["fov"] = 88.0
            settings["fullscreen"] = True

            save_settings(settings, path)
            loaded = load_settings(path)

        self.assertEqual(loaded["mouse_sensitivity"], 0.21)
        self.assertEqual(loaded["fov"], 88.0)
        self.assertTrue(loaded["fullscreen"])

    def test_out_of_range_values_are_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "settings.json"
            path.write_text(
                json.dumps({
                    "mouse_sensitivity": 9.0,
                    "fov": 10.0,
                    "master_volume": 2.0,
                }),
                encoding="utf-8",
            )

            settings = load_settings(path)

        self.assertEqual(settings["mouse_sensitivity"], 0.40)
        self.assertEqual(settings["fov"], 65.0)
        self.assertEqual(settings["master_volume"], 1.0)

    def test_corrupt_file_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "settings.json"
            path.write_text("{not json", encoding="utf-8")

            settings = load_settings(path)

        self.assertEqual(settings, DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main()
