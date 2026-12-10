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
        self.step_height = 0.5

    def _boxes(
        self,
    ) -> tuple[tuple[glm.vec3, glm.vec3, glm.vec3], ...]:
        return tuple(self.world.boxes) + tuple(
            getattr(self.world, "prop_collision_boxes", ())
        )

    def raycast(
        self,
        origin: glm.vec3,
        direction: glm.vec3,
        max_distance: float,
    ) -> tuple[bool, float, tuple | None, glm.vec3]:
        """Cast a ray against every world box using slab intersection."""
        ray_direction = glm.normalize(direction)
        nearest_distance = max_distance
        nearest_box: tuple | None = None

        for box in self._boxes():
            box_position, scale, _ = box
            box_min = box_position - scale * 0.5
            box_max = box_position + scale * 0.5
            near_distance = 0.0
            far_distance = max_distance

            for axis in range(3):
                origin_axis = float(origin[axis])
                direction_axis = float(ray_direction[axis])
                min_axis = float(box_min[axis])
                max_axis = float(box_max[axis])

                if abs(direction_axis) < 1e-8:
                    if origin_axis < min_axis or origin_axis > max_axis:
                        break
                    continue

                first = (min_axis - origin_axis) / direction_axis
                second = (max_axis - origin_axis) / direction_axis
                slab_near = min(first, second)
                slab_far = max(first, second)
                near_distance = max(near_distance, slab_near)
                far_distance = min(far_distance, slab_far)
            else:
                if near_distance <= far_distance and far_distance >= 0.0:
                    hit_distance = max(0.0, near_distance)
                    if hit_distance <= nearest_distance:
                        nearest_distance = hit_distance
                        nearest_box = box

        hit_point = origin + ray_direction * nearest_distance
        if nearest_box is None:
            return False, max_distance, None, origin + ray_direction * max_distance
        return True, nearest_distance, nearest_box, hit_point

    def has_clear_standing_space(
        self,
        position: glm.vec3,
        radius: float,
        base_height: float,
    ) -> bool:
        """Return True if the player's standing-height volume clears all boxes."""
        for box_position, scale, _ in self._boxes():
            if self.overlaps_box(
                position,
                radius,
                base_height,
                box_position,
                scale,
            ):
                return False
        return True

    def ground_height(self, position: glm.vec3) -> float:
        """Return the highest nearby walkable height at an XZ position."""
        highest = self.world.floor_y
        feet_y = position.y

        for box_position, scale, _ in self._boxes():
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
        is_grounded: bool = False,
    ) -> glm.vec3:
        """Apply horizontal AABB movement with X resolution before Z resolution."""
        move_distance = glm.length(move)
        if move_distance == 0.0:
            return position

        # Substeps prevent tunneling. Resolve every substep in X first and Z
        # second, so neither axis is projected by the other at the same time.
        steps = max(1, int(move_distance / 0.10) + 1)
        step_move = move / float(steps)
        start_position = glm.vec3(position)
        resolved = glm.vec3(position)

        for _ in range(steps):
            previous_x = resolved.x
            # Apply only X, then check and resolve against every AABB.
            resolved.x += step_move.x
            resolved = self._resolve_x_axis(
                resolved,
                step_move.x,
                radius,
                height,
                is_grounded,
                previous_x,
            )

            previous_z = resolved.z
            # Apply only Z, then check and resolve against every AABB.
            resolved.z += step_move.z
            resolved = self._resolve_z_axis(
                resolved,
                step_move.z,
                radius,
                height,
                is_grounded,
                previous_z,
            )

        if is_grounded:
            stepped = self._try_step_up(resolved, radius, height)
            if stepped is not None:
                return stepped
            # A low obstacle was allowed through horizontally because it was
            # within step height, but there was no headroom to stand on it.
            # Reject the move instead of leaving the player embedded in it.
            if self._overlaps_any(resolved, radius, height):
                return start_position

        return resolved

    def resolve_aabb_motion(
        self,
        position: glm.vec3,
        move: glm.vec3,
        minimum_offset: glm.vec3,
        maximum_offset: glm.vec3,
    ) -> glm.vec3:
        """Resolve a moving AABB against world boxes on X, Y, and Z."""
        move_distance = glm.length(move)
        if move_distance <= 1e-8:
            return glm.vec3(position)

        steps = max(1, int(move_distance / 0.05) + 1)
        step_move = move / float(steps)
        resolved = glm.vec3(position)

        for _ in range(steps):
            for axis in range(3):
                axis_move = float(step_move[axis])
                if abs(axis_move) <= 1e-8:
                    continue

                candidate = glm.vec3(resolved)
                candidate[axis] += axis_move
                for box_position, scale, _ in self._boxes():
                    box_min = box_position - scale * 0.5
                    box_max = box_position + scale * 0.5
                    candidate_min = candidate + minimum_offset
                    candidate_max = candidate + maximum_offset
                    overlaps_other_axes = all(
                        candidate_max[other] > box_min[other]
                        and candidate_min[other] < box_max[other]
                        for other in range(3)
                        if other != axis
                    )
                    overlaps_axis = (
                        candidate_min[axis] < box_max[axis]
                        and candidate_max[axis] > box_min[axis]
                    )
                    if not (overlaps_other_axes and overlaps_axis):
                        continue

                    if axis_move > 0.0:
                        candidate[axis] = (
                            box_min[axis] - maximum_offset[axis] - 0.001
                        )
                    else:
                        candidate[axis] = (
                            box_max[axis] - minimum_offset[axis] + 0.001
                        )
                resolved = candidate

        return resolved

    def _try_step_up(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
    ) -> glm.vec3 | None:
        """Raise the player onto a nearby low box when there is headroom."""
        best_top: float | None = None
        for box_position, scale, _ in self._boxes():
            top = box_position.y + scale.y * 0.5
            if top <= position.y + 1e-4:
                continue
            if top > position.y + self.step_height + 1e-4:
                continue
            if not self._horizontal_radius_overlap(
                position,
                radius,
                box_position,
                scale,
            ):
                continue

            candidate = glm.vec3(position.x, top, position.z)
            if self._overlaps_any(candidate, radius, height):
                continue
            if best_top is None or top > best_top:
                best_top = top

        if best_top is None:
            return None
        return glm.vec3(position.x, best_top, position.z)

    def _overlaps_any(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
    ) -> bool:
        """Return True if the player volume overlaps any world box."""
        for box_position, scale, _ in self._boxes():
            if self.overlaps_box(
                position,
                radius,
                height,
                box_position,
                scale,
            ):
                return True
        return False

    def _resolve_x_axis(
        self,
        position: glm.vec3,
        x_movement: float,
        radius: float,
        height: float,
        is_grounded: bool = False,
        previous_x: float | None = None,
    ) -> glm.vec3:
        """Resolve all X-axis intersections and leave Z unchanged."""
        resolved = glm.vec3(position)

        for box_position, scale, _ in self._boxes():
            if not self._aabb_intersects_player(
                resolved,
                radius,
                height,
                box_position,
                scale,
                is_grounded,
            ):
                continue

            box_min_x = box_position.x - scale.x * 0.5
            box_max_x = box_position.x + scale.x * 0.5
            # Resolve in the direction of attempted travel. This avoids
            # flipping back and forth at grazing/diagonal wall contacts.
            if previous_x is None:
                previous_x = position.x - x_movement

            crossed_left_face = (
                x_movement > 0.0
                and previous_x <= box_min_x
                and position.x + radius >= box_min_x
            )
            crossed_right_face = (
                x_movement < 0.0
                and previous_x >= box_max_x
                and position.x - radius <= box_max_x
            )
            if crossed_left_face:
                resolved.x = box_min_x - radius - 0.001
            elif crossed_right_face:
                resolved.x = box_max_x + radius + 0.001

        return resolved

    def _resolve_z_axis(
        self,
        position: glm.vec3,
        z_movement: float,
        radius: float,
        height: float,
        is_grounded: bool = False,
        previous_z: float | None = None,
    ) -> glm.vec3:
        """Resolve all Z-axis intersections and leave X unchanged."""
        resolved = glm.vec3(position)

        for box_position, scale, _ in self._boxes():
            if not self._aabb_intersects_player(
                resolved,
                radius,
                height,
                box_position,
                scale,
                is_grounded,
            ):
                continue

            box_min_z = box_position.z - scale.z * 0.5
            box_max_z = box_position.z + scale.z * 0.5

            if previous_z is None:
                previous_z = position.z - z_movement

            crossed_near_face = (
                z_movement > 0.0
                and previous_z <= box_min_z
                and position.z + radius >= box_min_z
            )
            crossed_far_face = (
                z_movement < 0.0
                and previous_z >= box_max_z
                and position.z - radius <= box_max_z
            )

            if crossed_near_face:
                resolved.z = box_min_z - radius - 0.001
            elif crossed_far_face:
                resolved.z = box_max_z + radius + 0.001

        return resolved

    def _aabb_intersects_player(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
        box_position: glm.vec3,
        scale: glm.vec3,
        is_grounded: bool = False,
    ) -> bool:
        """Test player AABB against one world AABB."""
        box_min_x = box_position.x - scale.x * 0.5
        box_max_x = box_position.x + scale.x * 0.5
        box_min_y = box_position.y - scale.y * 0.5
        box_max_y = box_position.y + scale.y * 0.5
        box_min_z = box_position.z - scale.z * 0.5
        box_max_z = box_position.z + scale.z * 0.5

        # Step-height walking is allowed only while grounded. While airborne,
        # the player must collide with the full side/top edge of every box.
        active_step_height = self.step_height if is_grounded else 0.0
        if box_max_y <= position.y + active_step_height:
            return False

        player_min_x = position.x - radius
        player_max_x = position.x + radius
        player_min_y = position.y
        player_max_y = position.y + height
        player_min_z = position.z - radius
        player_max_z = position.z + radius

        return (
            player_min_x < box_max_x
            and player_max_x > box_min_x
            and player_min_y < box_max_y
            and player_max_y > box_min_y
            and player_min_z < box_max_z
            and player_max_z > box_min_z
        )

    def resolve_vertical(
        self,
        position: glm.vec3,
        vertical_move: float,
        height: float,
        radius: float = 0.35,
    ) -> tuple[glm.vec3, bool]:
        """Resolve vertical movement without jumping an edge or teleporting.

        Downward movement only snaps to a crossed top surface. Upward movement
        only stops at a crossed underside (ceiling). This avoids using a
        distant AABB face merely because the player's foot or top grazes a box.
        """
        resolved = glm.vec3(position)
        remaining = vertical_move

        # Substep large vertical jumps/falls so a fast frame cannot cross a
        # platform top or ceiling and miss it.
        steps = max(1, int(abs(remaining) / 0.05) + 1)
        step_move = remaining / float(steps)

        for _ in range(steps):
            previous_y = resolved.y
            resolved.y += step_move

            if step_move < 0.0:
                landing = self._downward_landing(
                    resolved,
                    previous_y,
                    height,
                    radius,
                )
                if landing is not None:
                    resolved.y = landing
                    return resolved, True

            else:
                ceiling = self._upward_ceiling(
                    resolved,
                    previous_y,
                    height,
                    radius,
                )
                if ceiling is not None:
                    resolved.y = ceiling
                    return resolved, False

        # If neither a crossed surface nor ceiling remains, return in-place.
        return resolved, False

    def _horizontal_radius_overlap(
        self,
        position: glm.vec3,
        radius: float,
        box_position: glm.vec3,
        scale: glm.vec3,
    ) -> bool:
        """Check circular player radius against an AABB in XZ."""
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
        return dx * dx + dz * dz < radius * radius

    def _downward_landing(
        self,
        position: glm.vec3,
        previous_y: float,
        height: float,
        radius: float,
    ) -> float | None:
        """Find the nearest crossed walkable top, never an arbitrary wall face."""
        del height
        nearest: float | None = None

        # The main floor is a crossed surface, not a teleport target.
        if previous_y >= self.world.floor_y - 0.002 and position.y <= self.world.floor_y:
            nearest = self.world.floor_y

        for box_position, scale, _ in self._boxes():
            top = box_position.y + scale.y * 0.5
            if top <= self.world.floor_y:
                continue
            if not self._horizontal_radius_overlap(
                position,
                radius,
                box_position,
                scale,
            ):
                continue

            # The feet must start above the top and cross it downward.
            if previous_y >= top - 0.002 and position.y <= top:
                if nearest is None or top > nearest:
                    nearest = top

        for ramp_position, scale, angle, _ in self.world.slopes:
            local_z = position.z - ramp_position.z
            half_z = scale.z * 0.5
            if abs(local_z) > half_z:
                continue
            half_x = scale.x * 0.5
            if abs(position.x - ramp_position.x) > half_x:
                continue

            top = (
                ramp_position.y
                + scale.y * 0.5 / glm.cos(angle)
                - local_z * glm.tan(angle)
            )
            if abs(previous_y - top) <= 0.75 and position.y <= top:
                if nearest is None or top > nearest:
                    nearest = top

        if nearest is not None and position.y <= nearest:
            return nearest
        return None

    def _upward_ceiling(
        self,
        position: glm.vec3,
        previous_y: float,
        height: float,
        radius: float,
    ) -> float | None:
        """Find the nearest crossed underside and stop directly below it."""
        lowest_ceiling: float | None = None
        player_top = position.y + height
        previous_top = previous_y + height

        for box_position, scale, _ in self._boxes():
            bottom = box_position.y - scale.y * 0.5
            if not self._horizontal_radius_overlap(
                position,
                radius,
                box_position,
                scale,
            ):
                continue

            # Cross the underside from below only; do not snap to distant faces.
            if previous_top <= bottom + 0.002 and player_top >= bottom:
                if lowest_ceiling is None or bottom < lowest_ceiling:
                    lowest_ceiling = bottom

        for ramp_position, scale, angle, _ in self.world.slopes:
            bottom = self._ramp_underside_height(
                position,
                radius,
                ramp_position,
                scale,
                angle,
            )
            if bottom is None:
                continue

            if previous_top <= bottom + 0.002 and player_top >= bottom:
                if lowest_ceiling is None or bottom < lowest_ceiling:
                    lowest_ceiling = bottom

        if lowest_ceiling is not None:
            return lowest_ceiling - height
        return None

    def camera_bob_clearance(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
    ) -> float:
        """Return the upward camera-bob clearance below nearby undersides."""
        player_top = position.y + height
        nearest_underside: float | None = None

        for box_position, scale, _ in self._boxes():
            bottom = box_position.y - scale.y * 0.5
            if bottom <= position.y or not self._horizontal_radius_overlap(
                position,
                radius,
                box_position,
                scale,
            ):
                continue
            if nearest_underside is None or bottom < nearest_underside:
                nearest_underside = bottom

        for ramp_position, scale, angle, _ in self.world.slopes:
            bottom = self._ramp_underside_height(
                position,
                radius,
                ramp_position,
                scale,
                angle,
            )
            if bottom is None:
                continue
            ramp_top = bottom + scale.y / glm.cos(angle)
            if ramp_top <= player_top:
                continue
            if nearest_underside is None or bottom < nearest_underside:
                nearest_underside = bottom

        if nearest_underside is None:
            return float("inf")
        return nearest_underside - player_top

    def _ramp_underside_height(
        self,
        position: glm.vec3,
        radius: float,
        ramp_position: glm.vec3,
        scale: glm.vec3,
        angle: float,
    ) -> float | None:
        """Find the lowest underside point of a ramp within the player radius."""
        cosine = float(glm.cos(angle))
        if cosine <= 1e-8:
            return None

        half_x = scale.x * 0.5
        if position.x < ramp_position.x - half_x - radius:
            return None
        if position.x > ramp_position.x + half_x + radius:
            return None

        nearest_x = max(
            ramp_position.x - half_x,
            min(position.x, ramp_position.x + half_x),
        )
        x_distance = abs(position.x - nearest_x)
        if x_distance >= radius:
            return None

        z_radius = glm.sqrt(radius * radius - x_distance * x_distance)
        half_y = scale.y * 0.5
        half_z = scale.z * 0.5
        ramp_z_center = ramp_position.z - half_y * glm.sin(angle)
        projected_half_z = half_z * cosine
        z_min = ramp_z_center - projected_half_z
        z_max = ramp_z_center + projected_half_z
        overlap_min = max(z_min, position.z - z_radius)
        overlap_max = min(z_max, position.z + z_radius)
        if overlap_min >= overlap_max:
            return None

        contact_z = overlap_max if angle > 0.0 else overlap_min
        return (
            ramp_position.y
            - half_y / cosine
            - (contact_z - ramp_position.z) * glm.tan(angle)
        )

    def _horizontal_collision(
        self,
        position: glm.vec3,
        radius: float,
        height: float,
    ) -> bool:
        for box_position, scale, _ in self._boxes():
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
