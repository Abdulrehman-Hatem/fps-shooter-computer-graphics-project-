"""Registry for the PSX per-floor world texture sets.

The textures are albedo-only 128x128 PNGs. They are deliberately kept out of
``materials.json`` so the legacy Blockbench material IDs 0-7 stay stable for
campaign levels. ``WorldRenderer`` registers one synthetic material per
``(texture_set, slot)`` pair using these paths.
"""

from __future__ import annotations

from pathlib import Path

from src.game.world.level_layout import TEXTURE_SLOTS


ROOT = Path(__file__).resolve().parents[3]
PSX_TEXTURE_DIR = ROOT / "assets" / "textures" / "world" / "psx"

FLOOR_TEXTURE_SETS: tuple[str, ...] = (
    "floor1",
    "floor2",
    "floor3",
    "floor4",
    "floor5",
)

# Tiling density in metres for one repeat of each surface type. Walls and
# ceilings are allowed a slightly coarser repeat than floors so the 128 px
# source textures stay readable at corridor distance.
TILE_SIZE_BY_SLOT: dict[str, float] = {
    "wall": 2.4,
    "floor": 2.0,
    "ceiling": 2.4,
    "trim": 1.0,
    "pillar": 1.4,
    "door": 1.8,
}

TEXTURE_SETS: dict[str, dict[str, str]] = {
    texture_set: {
        slot: f"{texture_set}_{slot}.png"
        for slot in TEXTURE_SLOTS
    }
    for texture_set in FLOOR_TEXTURE_SETS
}


def texture_path(texture_set: str, slot: str) -> Path | None:
    """Return the PNG path for a set/slot pair, or ``None`` if unknown."""
    filenames = TEXTURE_SETS.get(texture_set)
    if filenames is None:
        return None
    filename = filenames.get(slot)
    if filename is None:
        return None
    return PSX_TEXTURE_DIR / filename


def has_texture_set(texture_set: str) -> bool:
    return texture_set in TEXTURE_SETS
