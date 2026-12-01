"""Startup level selection and spawn fallbacks."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEVELS_DIRECTORY = PROJECT_ROOT / "assets" / "levels"

ACTIVE_LEVEL = "level1.bbmodel"

# Legacy fallback only for maps without a `spawnpoint` marker.
# Enemy, pickup, and exit placement always comes from Blockbench markers.
BLOCKBENCH_SPAWNS = {
    "test.bbmodel": (-34.0, 0.0, 9.0),
}

