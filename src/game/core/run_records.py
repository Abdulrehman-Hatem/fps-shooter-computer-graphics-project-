"""Best procedural runs, stored separately from campaign level times."""

from __future__ import annotations

import json
import math
from pathlib import Path

from src.game.world.level_config import PROJECT_ROOT

RUNS_PATH = PROJECT_ROOT / "save" / "runs.json"
_MAX_STORED_RUNS = 50


def load_runs(path: Path = RUNS_PATH) -> list[dict]:
    """Load valid run rows, ignoring a missing or damaged file."""
    if not path.is_file():
        return []
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(saved, dict):
        saved = saved.get("runs", [])
    if not isinstance(saved, list):
        return []
    return [row for row in (_valid_record(item) for item in saved) if row]


def save_run_record(
    record: dict,
    path: Path = RUNS_PATH,
) -> tuple[bool, dict | None]:
    """Append a run, keep the best rows, and report whether it is the best.

    Returns ``(is_new_best, best_row)``. A completed run always outranks a
    failed one; ties break on floors cleared, then lower total time.
    """
    clean = _valid_record(record)
    if clean is None:
        raise ValueError(f"invalid run record: {record!r}")

    runs = load_runs(path)
    previous_best = best_run(runs)
    runs.append(clean)
    runs.sort(key=_sort_key, reverse=True)
    runs = runs[:_MAX_STORED_RUNS]
    _write_runs(runs, path)

    best = best_run(runs)
    is_new_best = best is not None and best == clean and (
        previous_best is None or best != previous_best
    )
    return is_new_best, best


def best_run(runs: list[dict]) -> dict | None:
    """Return the strongest run row, or ``None`` for an empty history."""
    valid = [row for row in (_valid_record(item) for item in runs) if row]
    if not valid:
        return None
    return max(valid, key=_sort_key)


def _sort_key(row: dict) -> tuple:
    # max() wants the strongest first; lower time must sort higher.
    # Completed runs with 0.0s (from synthetic tests) never outrank real timed completions.
    seconds = float(row["seconds"])
    effective_time = seconds if seconds > 0.0 else float("inf")
    return (
        bool(row["completed"]) and seconds > 0.0,
        int(row["floors_cleared"]),
        -effective_time,
        int(row["kills"]),
    )


def _valid_record(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    try:
        seed = int(value["seed"])
        completed = bool(value["completed"])
        floors_cleared = int(value["floors_cleared"])
        floor_count = int(value["floor_count"])
        seconds = float(value["seconds"])
        kills = int(value["kills"])
        accuracy = float(value["accuracy"])
    except (KeyError, TypeError, ValueError):
        return None
    if isinstance(value.get("seed"), bool):
        return None
    if not math.isfinite(seconds) or seconds < 0.0:
        return None
    if not math.isfinite(accuracy):
        return None
    if floors_cleared < 0 or floor_count < 1 or kills < 0:
        return None
    return {
        "seed": seed,
        "completed": completed,
        "floors_cleared": min(floors_cleared, floor_count),
        "floor_count": floor_count,
        "seconds": seconds,
        "kills": kills,
        "accuracy": max(0.0, min(100.0, accuracy)),
        "attempts_left": max(0, int(value.get("attempts_left", 0))),
    }


def _write_runs(runs: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(runs, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    temp_path.replace(path)
