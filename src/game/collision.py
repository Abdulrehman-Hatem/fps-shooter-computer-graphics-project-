"""Player/world collision and ground queries.

This module is intentionally independent of GLFW and rendering. Keeping all
geometry tests here makes it easier to tune and debug movement in isolation.
"""

import glm


class Collision:
    """Kinematic capsule-vs-AABB collision and ground/slope resolution.

    The player is represented by a vertical cylinder/capsule: a horizontal
    collision radius and a vertical height. This mirrors a typical FPS
    character controller while remaining small enough for this test world.
    """

    def __init__(self, world) -> None:
        self.world = world
        self.step_height = 0.35

    def ground_height(self, position: glm.vec3) -> float:
        """Return the highest nearby walkable height at an XZ position."""
        highest = self.world.floor_y
        feet_y = position.y

        for box_position, scale, _ in self.world.boxes:
            half_x = scale.x * 0.5
            half_z = scale.z * 0.5
            if not (box_position.x - half_x <= position.x <= box_position.x + half_x
                    and box_position.z - half_z <= position.z <= box_position.z + half_z):
                continue

            top = box_position.y + scale.y * 0.5
            # Only accept a surface close to the player's feet. This prevents
            # ground queries under the arena or inside solid blocks.
            if abs(feet_y - top) <= 0.75:
                highest = max(highest, top)

        for ramp_position, scale, angle, _ in self.world.slopes:
            half_x = scale.x * 0.5
            half_z = scale.z * 0.5
            if not (ramp_position.x - half_x <= position.x <= ramp_position.x + half_x
                    and ramp_position.z - half_z <= position.z <= ramp_position.z + half_z):
                continue

            local_z = position.z - ramp_position.z
            # Approximate the visual top plane of the rotated ramp cube.
            surface_y = (
                ramp_position.y
                + scale.y * 0.5 / glm.cos(angle)
                - local_z * glm.tan(angle)
            )
            if abs(feet_y - surface_y) <= 0.75:
                highest = max(highest, surface_y)

        return highest

    def _ramp_surface(
        self,
        position: glm.vec3,
        ramp_position: glm.vec3,
        scale: glm.vec3,
        angle: float,
    ) -> float | None:
        """Return ramp surface height if position is inside the ramp footprint."""
        half_x = scale.x * 0.5
        half_z = scale.z * 0.5
        if not (ramp_position.x - half_x <= position.x <= ramp_position.x + half_x):
            return None

        local_z = position.z - ramp_position.z
        if not (-half_z <= local_z <= half_z):
            return None

        return (
            ramp_position.y
            + scale.y * 0.5 / glm.cos(angle)
            - local_z * glm.tan(angle)
        )

    def overlaps_box(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
        box_position: glm.vec3,
        scale: glm.vec3,
    ) -> bool:
        """Test a vertical cylinder against an axis-aligned solid box."""
        half_x = scale.x * 0.5
        half_z = scale.z * 0.5
        nearest_x = max(box_position.x - half_x, min(position.x, box_position.x + half_x))
        nearest_z = max(box_position.z - half_z, min(position.z, box_position.z + half_z))

        distance_x = position.x - nearest_x
        distance_z = position.z - nearest_z
        if distance_x * distance_x + distance_z * distance_z >= radius * radius:
            return False

        box_bottom = box_position.y - scale.y * 0.5
        box_top = box_position.y + scale.y * 0.5
        player_top = position.y + height
        return player_top > box_bottom and position.y < box_top

    def resolve_horizontal(
        self,
        position: glm.vec3,
        move: glm.vec3,
        radius: float,
        height: float,
    ) -> glm.vec3:
        """Resolve a horizontal movement with substeps and collision normals."""
        move_distance = glm.length(move)
        if move_distance == 0.0:
            return position

        # Substeps prevent tunneling. Penetration correction and normal
        # projection then provide standard "collide and slide" behavior.
        steps = max(1, int(move_distance / 0.10) + 1)
        step_move = move / float(steps)
        resolved = glm.vec3(position)

        for _ in range(steps):
            remaining = glm.vec3(step_move)
            for _ in range(3):
                candidate = resolved + remaining
                normal, penetration = self._collision_normal(candidate, radius, height)
                if normal == glm.vec3(0.0):
                    resolved = candidate
                    break

                # Push out to the exact expanded-box boundary.
                resolved += normal * (penetration + 0.002)

                # Remove the remaining movement component into the surface.
                remaining_length = glm.dot(remaining, normal)
                remaining -= normal * remaining_length
                if glm.length(remaining) <= 0.0001:
                    break

        # A final solver pass catches diagonal corner cases where a face was
        # reached by sliding and not removed in the main substep loop.
        for _ in range(4):
            normal, penetration = self._collision_normal(resolved, radius, height)
            if normal == glm.vec3(0.0):
                break
            resolved += normal * (penetration + 0.002)

        return resolved

    def _collision_normal(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
    ) -> tuple[glm.vec3, float]:
        """Return the best 2D collision normal and penetration distance."""
        best_normal = glm.vec3(0.0)
        best_penetration = -1.0

        for box_position, scale, _ in self.world.boxes:
            box_bottom = box_position.y - scale.y * 0.5
            box_top = box_position.y + scale.y * 0.5
            player_top = position.y + height
            if player_top <= box_bottom or position.y >= box_top:
                continue

            box_top = box_position.y + scale.y * 0.5
            if box_top <= position.y + self.step_height:
                continue

            half_x = scale.x * 0.5
            half_z = scale.z * 0.5
            nearest_x = max(
                box_position.x - half_x,
                min(position.x, box_position.x + half_x),
            )
            nearest_z = max(
                box_position.z - half_z,
                min(position.z, box_position.z + half_z),
            )

            dx = position.x - nearest_x
            dz = position.z - nearest_z
            distance_squared = dx * dx + dz * dz

            if distance_squared < radius * radius:
                if distance_squared > 0.000001:
                    normal = glm.normalize(glm.vec3(dx, 0.0, dz))
                else:
                    # At an exact AABB center, expand to the closest face.
                    distances = [
                        (abs(position.x - (box_position.x - half_x)), glm.vec3(-1.0, 0.0, 0.0)),
                        (abs(position.x - (box_position.x + half_x)), glm.vec3(1.0, 0.0, 0.0)),
                        (abs(position.z - (box_position.z - half_z)), glm.vec3(0.0, 0.0, -1.0)),
                        (abs(position.z - (box_position.z + half_z)), glm.vec3(0.0, 0.0, 1.0)),
                    ]
                    _, normal = min(distances, key=lambda item: item[0])

                if distance_squared > 0.000001:
                    penetration = radius - glm.sqrt(distance_squared)
                else:
                    penetration = radius

                if penetration > best_penetration:
                    best_penetration = penetration
                    best_normal = normal

        return best_normal, best_penetration

    def resolve_vertical(
        self,
        position: glm.vec3,
        vertical_move: float,
        height: float,
    ) -> tuple[glm.vec3, bool]:
        """Resolve vertical movement against ground and overhead boxes."""
        resolved = glm.vec3(position)
        resolved.y += vertical_move

        ground = self.ground_height(resolved)
        if vertical_move <= 0.0 and resolved.y <= ground:
            resolved.y = ground
            return resolved, True

        # Stop the player at the underside of any solid box.
        player_top = resolved.y + height
        for box_position, scale, _ in self.world.boxes:
            box_bottom = box_position.y - scale.y * 0.5
            box_top = box_position.y + scale.y * 0.5
            if box_bottom >= box_top:
                continue

            half_x = scale.x * 0.5
            half_z = scale.z * 0.5
            inside_x = box_position.x - half_x - 0.001 <= resolved.x <= box_position.x + half_x + 0.001
            inside_z = box_position.z - half_z - 0.001 <= resolved.z <= box_position.z + half_z + 0.001
            if inside_x and inside_z and resolved.y < box_top and player_top >= box_bottom:
                resolved.y = box_bottom - height
                return resolved, False

        return resolved, False

    def _horizontal_collision(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
    ) -> bool:
        for box_position, scale, _ in self.world.boxes:
            box_top = box_position.y + scale.y * 0.5

            # Step Height is allowed: if the player's entire body is below the
            # next surface by no more than this value, horizontal movement may
            # continue and vertical ground resolution will raise the player.
            if box_top <= position.y + self.step_height:
                continue

            if self.overlaps_box(position, radius, height, box_position, scale):
                return True

        # Sloped cubes are walkable surfaces, not solid vertical walls.
        return False

    def has_line_of_sight_ground(self, position: glm.vec3) -> bool:
        """Reserved hook for future LOS/ground probes."""
        return position.y >= self.world.floor_y
