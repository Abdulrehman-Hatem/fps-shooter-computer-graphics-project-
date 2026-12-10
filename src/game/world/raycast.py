"""Ray/AABB intersection helpers used by hitscan and line-of-sight checks."""

import glm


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
