"""Startup level selection and per-level spawn positions."""

from pathlib import Path


LEVELS_DIRECTORY = Path(__file__).resolve().parents[2] / "assets" / "levels"

ACTIVE_LEVEL = "copilot/velocity_run.json"

BLOCKBENCH_SPAWNS = {
    "test.bbmodel": (-34.0, 0.0, 9.0),
}
