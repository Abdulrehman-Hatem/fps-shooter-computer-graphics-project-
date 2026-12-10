"""Pure progression state for a procedural run.

The app owns presentation and level loading; this module owns the rules:
which floor is active, how many attempts remain, and the health/ammo snapshot
restored when a floor is retried. It has no GL, file, or timing dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_FLOOR_COUNT = 5
DEFAULT_ATTEMPTS = 3
MIN_FLOOR_COUNT = 4
MAX_FLOOR_COUNT = 6
MAX_HEALTH = 100.0
MAX_AMMO = 6


def clamp_health(value: float) -> float:
    """Keep carried health finite and inside the playable range."""
    health = float(value)
    if health != health:  # NaN
        return MAX_HEALTH
    return max(1.0, min(MAX_HEALTH, health))


def clamp_ammo(value: int) -> int:
    """Keep carried chambers inside the revolver's capacity."""
    try:
        ammo = int(value)
    except (TypeError, ValueError):
        return MAX_AMMO
    return max(0, min(MAX_AMMO, ammo))


@dataclass
class RunState:
    """One run: seed, floor progress, attempts, and carried loadout."""

    seed: int
    floor_count: int = DEFAULT_FLOOR_COUNT
    attempts_left: int = DEFAULT_ATTEMPTS
    floor_index: int = 1
    floors_cleared: int = 0
    elapsed: float = 0.0
    kills: int = 0
    shots_fired: int = 0
    shots_hit: int = 0
    carried_health: float = MAX_HEALTH
    carried_ammo: int = MAX_AMMO
    floor_entry_health: float = MAX_HEALTH
    floor_entry_ammo: int = MAX_AMMO
    finished: bool = False
    completed: bool = False
    failed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.seed, int) or isinstance(self.seed, bool):
            raise ValueError(f"seed must be an integer, got {self.seed!r}")
        if not MIN_FLOOR_COUNT <= self.floor_count <= MAX_FLOOR_COUNT:
            raise ValueError(
                f"floor_count must be {MIN_FLOOR_COUNT}-{MAX_FLOOR_COUNT}"
            )
        if not 1 <= self.attempts_left <= DEFAULT_ATTEMPTS:
            raise ValueError("attempts_left must be 1-3")
        if not 1 <= self.floor_index <= self.floor_count:
            raise ValueError("floor_index must be within the run")
        self.carried_health = clamp_health(self.carried_health)
        self.carried_ammo = clamp_ammo(self.carried_ammo)
        self.floor_entry_health = clamp_health(self.floor_entry_health)
        self.floor_entry_ammo = clamp_ammo(self.floor_entry_ammo)

    @property
    def accuracy(self) -> float:
        """Return hit percentage for cleared floors, or 0 when none fired."""
        if self.shots_fired <= 0:
            return 0.0
        return 100.0 * self.shots_hit / self.shots_fired

    @property
    def floor_label(self) -> str:
        return f"FLOOR {self.floor_index}/{self.floor_count}"

    @property
    def hud_label(self) -> str:
        return f"{self.floor_label}   ATTEMPTS {self.attempts_left}"

    @property
    def can_retry(self) -> bool:
        return not self.finished and self.attempts_left > 1

    def enter_floor(self, health: float, ammo: int) -> None:
        """Set the loadout and the snapshot restored if this floor is retried."""
        self.carried_health = clamp_health(health)
        self.carried_ammo = clamp_ammo(ammo)
        self.floor_entry_health = self.carried_health
        self.floor_entry_ammo = self.carried_ammo

    def complete_floor(
        self,
        health: float,
        ammo: int,
        kills: int,
        shots_fired: int,
        shots_hit: int,
    ) -> None:
        """Bank a cleared floor, then advance or finish the run."""
        if self.finished:
            raise RuntimeError("cannot complete a floor on a finished run")
        self.floors_cleared += 1
        self.kills += max(0, int(kills))
        self.shots_fired += max(0, int(shots_fired))
        self.shots_hit += max(0, min(int(shots_hit), self.shots_fired))
        self.carried_health = clamp_health(health)
        self.carried_ammo = clamp_ammo(ammo)
        if self.floor_index >= self.floor_count:
            self.finish(completed=True)
        else:
            self.floor_index += 1

    def retry_floor(self) -> bool:
        """Spend one attempt; return True when the floor can be retried."""
        if self.finished:
            return False
        self.attempts_left -= 1
        if self.attempts_left <= 0:
            self.attempts_left = 0
            self.finish(completed=False)
            return False
        return True

    def finish(self, completed: bool) -> None:
        self.finished = True
        self.completed = bool(completed)
        self.failed = not self.completed

    def add_elapsed(self, seconds: float) -> None:
        if self.finished:
            return
        delta = float(seconds)
        if delta > 0.0 and delta == delta:
            self.elapsed += delta

    def record(self) -> dict:
        """Return the JSON-safe result row written to ``save/runs.json``."""
        return {
            "seed": self.seed,
            "completed": self.completed,
            "floors_cleared": self.floors_cleared,
            "floor_count": self.floor_count,
            "seconds": round(self.elapsed, 2),
            "kills": self.kills,
            "accuracy": round(self.accuracy, 1),
            "attempts_left": self.attempts_left,
        }
