"""Weapon definitions and raycast hit detection."""

import glfw
import glm


class Revolver:
    """Six-round, semi-automatic revolver."""

    def __init__(self) -> None:
        self.capacity = 6
        self.ammo = self.capacity
        self.fire_cooldown = 0.22
        self.cooldown_timer = 0.0
        self.range = 100.0
        self._previous_fire_pressed = False

    def try_fire(self) -> bool:
        if self.cooldown_timer > 0.0 or self.ammo <= 0:
            return False

        self.ammo -= 1
        self.cooldown_timer = self.fire_cooldown
        return True

    def reload(self) -> None:
        self.ammo = self.capacity

    def update(self, window, delta_time: float) -> bool:
        self.cooldown_timer = max(0.0, self.cooldown_timer - delta_time)
        fire_pressed = (
            glfw.get_mouse_button(window, glfw.MOUSE_BUTTON_LEFT) == glfw.PRESS
        )
        fired = False
        if fire_pressed and not self._previous_fire_pressed:
            fired = self.try_fire()
        self._previous_fire_pressed = fire_pressed
        return fired


def ray_aabb_distance(
    origin: glm.vec3,
    direction: glm.vec3,
    box_position: glm.vec3,
    scale: glm.vec3,
    maximum: float,
) -> float | None:
    """Return the nearest ray-AABB intersection distance, or None."""
    direction = glm.normalize(direction)
    inv_x = 1.0 / direction.x if abs(direction.x) > 1e-8 else 1e8
    inv_y = 1.0 / direction.y if abs(direction.y) > 1e-8 else 1e8
    inv_z = 1.0 / direction.z if abs(direction.z) > 1e-8 else 1e8

    box_min = box_position - scale * 0.5
    box_max = box_position + scale * 0.5
    t_min = 0.0
    t_max = maximum

    for axis in range(3):
        near = (box_min[axis] - origin[axis]) * (inv_x if axis == 0 else inv_y if axis == 1 else inv_z)
        far = (box_max[axis] - origin[axis]) * (inv_x if axis == 0 else inv_y if axis == 1 else inv_z)
        if near > far:
            near, far = far, near
        t_min = max(t_min, near)
        t_max = min(t_max, far)
        if t_max < t_min:
            return None

    return t_min if t_min >= 0.0 else t_max
