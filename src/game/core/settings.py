"""Persistent player settings stored inside the project folder."""

import json
from pathlib import Path

from src.game.world.level_config import PROJECT_ROOT

SETTINGS_PATH = PROJECT_ROOT / "save" / "settings.json"

SHADER_MODES = ("none", "crt", "crt_flat", "psx", "vhs", "noir", "amber")

DEFAULT_SETTINGS = {
    "mouse_sensitivity": 0.12,
    "fov": 75.0,
    "brightness": 1.0,
    "master_volume": 0.8,
    "music_volume": 0.6,
    "sfx_volume": 0.9,
    "enemy_volume": 0.8,
    "fullscreen": False,
    "vsync": True,
    "shader_mode": "none",
}

_LIMITS = {
    "mouse_sensitivity": (0.02, 0.40),
    "fov": (65.0, 95.0),
    "brightness": (0.50, 1.80),
    "master_volume": (0.0, 1.0),
    "music_volume": (0.0, 1.0),
    "sfx_volume": (0.0, 1.0),
    "enemy_volume": (0.0, 1.0),
}


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    """Load settings, filling any missing keys with defaults."""
    settings = dict(DEFAULT_SETTINGS)
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = {}
        if isinstance(saved, dict):
            for key in settings:
                if key in saved:
                    settings[key] = saved[key]
    return _sanitize(settings)


def save_settings(settings: dict, path: Path = SETTINGS_PATH) -> None:
    """Write settings, creating the save directory when needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_sanitize(settings), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def _sanitize(settings: dict) -> dict:
    clean = dict(DEFAULT_SETTINGS)
    for key, value in settings.items():
        if key not in clean:
            continue
        if key in _LIMITS:
            low, high = _LIMITS[key]
            try:
                clean[key] = max(low, min(high, float(value)))
            except (TypeError, ValueError):
                continue
        elif key in ("fullscreen", "vsync"):
            clean[key] = bool(value)
        elif key == "shader_mode":
            mode = str(value).strip().lower()
            if mode in SHADER_MODES:
                clean[key] = mode
    return clean
