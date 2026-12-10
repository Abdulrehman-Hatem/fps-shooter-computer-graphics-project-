"""Best completion times per level, stored inside the project folder."""

import json
import math
from pathlib import Path

from src.game.world.level_config import PROJECT_ROOT

RECORDS_PATH = PROJECT_ROOT / "save" / "times.json"


def load_records(path: Path = RECORDS_PATH) -> dict[str, float]:
    """Load best times as ``{level_name: best_seconds}``, skipping bad entries."""
    if not path.is_file():
        return {}

    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    if not isinstance(saved, dict):
        return {}

    records: dict[str, float] = {}
    for key, value in saved.items():
        if not isinstance(key, str):
            continue
        seconds = _valid_seconds(value)
        if seconds is None:
            continue
        records[key] = seconds
    return records


def save_record(
    level_name: str,
    seconds: float,
    path: Path = RECORDS_PATH,
) -> tuple[bool, float]:
    """Store ``seconds`` when it beats the stored time for ``level_name``."""
    valid = _valid_seconds(seconds)
    if valid is None:
        raise ValueError(f"seconds must be a finite positive number, got {seconds!r}")
    seconds = valid

    records = load_records(path)
    best = records.get(level_name)
    if best is not None and seconds >= best:
        return False, best

    records[level_name] = seconds
    _write_records(records, path)
    return True, seconds


def best_time(level_name: str, path: Path = RECORDS_PATH) -> float | None:
    """Return the stored best time for ``level_name``, or ``None``."""
    return load_records(path).get(level_name)


def _valid_seconds(value: object) -> float | None:
    """Coerce to a finite positive float, or return ``None``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0.0:
        return None
    return seconds


def _write_records(records: dict[str, float], path: Path) -> None:
    """Write records atomically enough to avoid a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(records, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    temp_path.replace(path)
