"""Focused tests for the movement test area's collision helpers."""

import unittest

import glm

from src.game.collision import Collision
from src.game.world import World


class CollisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.collision = Collision(self.world)

    def test_floor_is_ground(self) -> None:
        height = self.collision.ground_height(glm.vec3(0.0, 0.0, 0.0))
        self.assertEqual(height, 0.0)

    def test_full_body_collides_with_tall_obstacle(self) -> None:
        position = glm.vec3(3.5, 0.0, -3.0)
        box_position = glm.vec3(3.5, 0.75, -3.0)
        scale = glm.vec3(1.5, 1.5, 1.5)
        self.assertTrue(
            self.collision.overlaps_box(
                position,
                0.35,
                1.70,
                box_position,
                scale,
            )
        )

    def test_player_above_obstacle_does_not_overlap(self) -> None:
        position = glm.vec3(3.5, 1.5, -3.0)
        box_position = glm.vec3(3.5, 0.75, -3.0)
        scale = glm.vec3(1.5, 1.5, 1.5)
        self.assertFalse(
            self.collision.overlaps_box(
                position,
                0.35,
                1.70,
                box_position,
                scale,
            )
        )

    def test_slope_height_is_within_ramp_bounds(self) -> None:
        ramp_position, scale, angle, _ = self.world.slopes[0]
        local_z = 0.0
        position = glm.vec3(
            ramp_position.x,
            ramp_position.y,
            ramp_position.z + local_z,
        )
        height = self.collision.ground_height(position)
        self.assertGreater(height, 0.0)

    def test_horizontal_move_is_substepped(self) -> None:
        start = glm.vec3(2.0, 0.0, -3.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(20.0, 0.0, 0.0),
            0.35,
            1.70,
        )
        # The player must stop before the 1.5-meter tall box instead of
        # tunneling through it in one large move.
        # The stopped position may be slightly farther left of the expanded
        # boundary, depending on the final substep and surface normal.
        self.assertGreaterEqual(resolved.x, 2.29)
        self.assertLessEqual(resolved.x, 2.41)

    def test_fast_diagonal_move_stays_outside_box(self) -> None:
        start = glm.vec3(1.5, 0.0, -2.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(30.0, 0.0, -30.0),
            0.35,
            1.70,
        )
        self.assertFalse(
            self.collision.overlaps_box(
                resolved,
                0.35,
                1.70,
                glm.vec3(3.5, 0.75, -3.0),
                glm.vec3(1.5, 1.5, 1.5),
            )
        )

    def test_vertical_resolution_snaps_to_slope_surface(self) -> None:
        ramp_position, scale, angle, _ = self.world.slopes[0]
        position = glm.vec3(ramp_position.x, 0.60, ramp_position.z)
        resolved, grounded = self.collision.resolve_vertical(
            position,
            -0.05,
            1.70,
        )
        self.assertTrue(grounded)
        self.assertGreaterEqual(resolved.y, 0.60)

    def test_vertical_resolution_stops_at_ceiling(self) -> None:
        self.world.boxes.append((
            glm.vec3(0.0, 3.0, 0.0),
            glm.vec3(3.0, 0.5, 3.0),
            glm.vec3(1.0, 1.0, 1.0),
        ))
        position = glm.vec3(0.0, 1.0, 0.0)
        resolved, grounded = self.collision.resolve_vertical(
            position,
            1.0,
            1.70,
        )
        self.assertFalse(grounded)
        self.assertLessEqual(resolved.y + 1.70, 2.75 + 0.001)


if __name__ == "__main__":
    unittest.main()
