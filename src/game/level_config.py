"""Startup level selection and per-level spawn positions."""

from pathlib import Path


LEVELS_DIRECTORY = Path(__file__).resolve().parents[2] / "assets" / "levels"

ACTIVE_LEVEL = "copilot/velocity_run.json"

BLOCKBENCH_SPAWNS = {
    "test.bbmodel": (-34.0, 0.0, 9.0),
}

ENEMY_SPAWN_OFFSETS = {
    "copilot/velocity_run.json": (
        (-3.0, 0.0, -2.0),
        (3.0, 0.0, -2.0),
        (-3.0, 0.0, 2.0),
        (3.0, 0.0, 2.0),
    ),
}
