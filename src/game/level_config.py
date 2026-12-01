"""Startup level selection and per-level spawn positions."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEVELS_DIRECTORY = PROJECT_ROOT / "assets" / "levels"

ACTIVE_LEVEL = "level1.bbmodel"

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

RANGED_ENEMY_SPAWN_OFFSETS = {
    "copilot/velocity_run.json": (
        (-8.0, 0.0, -6.0),
        (8.0, 0.0, -6.0),
        (-8.0, 0.0, -12.0),
        (8.0, 0.0, -18.0),
        (0.0, 0.0, -30.0),
    ),
}
