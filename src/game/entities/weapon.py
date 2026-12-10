"""Reusable weapon classes."""

from src.game.entities.camera import Camera
from src.game.world.collision import Collision


class Weapon:
    """Base weapon state shared by all firearms."""

    def __init__(
        self,
        max_ammo: int,
        fire_rate: float,
        recoil_pitch: float,
    ) -> None:
        self.max_ammo = max_ammo
        self.current_ammo = max_ammo
        self.fire_rate = fire_rate
        self.recoil_pitch = recoil_pitch
        self.cooldown_timer = 0.0

    def update(self, delta_time: float) -> None:
        self.cooldown_timer = max(0.0, self.cooldown_timer - delta_time)

    def refill(self) -> None:
        """Restore the magazine to capacity, e.g. from an ammo box."""
        self.current_ammo = self.max_ammo

    def reload(self) -> None:
        """Backward-compatible alias for existing callers."""
        self.refill()

    def refund_ammo(self) -> None:
        self.current_ammo = min(self.max_ammo, self.current_ammo + 1)

    def fire(self, camera: Camera, collision: Collision) -> dict:
        raise NotImplementedError


class Revolver(Weapon):
    """Six-round revolver that refunds ammunition for enemy hits."""

    CHAMBER_COUNT = 6
    FIRE_RATE = 4.0  # Semi-auto: exactly 0.25 s between shots.

    def __init__(self) -> None:
        super().__init__(
            max_ammo=self.CHAMBER_COUNT,
            fire_rate=self.FIRE_RATE,
            recoil_pitch=1.8,
        )
        self.range = 1000.0

    def fire(self, camera: Camera, collision: Collision) -> dict:
        if self.cooldown_timer > 0.0 or self.current_ammo <= 0:
            return {
                "fired": False,
                "hit": False,
                "distance": 0.0,
                "box": None,
                "point": camera.position,
            }

        self.cooldown_timer = 1.0 / self.fire_rate
        hit, distance, box, hit_point = collision.raycast(
            camera.position,
            camera.front,
            self.range,
        )
        self.current_ammo -= 1

        return {
            "fired": True,
            "hit": hit,
            "distance": distance,
            "box": box,
            "point": hit_point,
        }
