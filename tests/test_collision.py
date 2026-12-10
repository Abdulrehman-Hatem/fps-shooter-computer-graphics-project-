"""Focused tests for the movement test area's collision helpers."""

import unittest
from pathlib import Path

import glm

from src.game.world.collision import Collision
from src.game.world.world import World


ORIGINAL_TEST_LEVEL = (
    Path(__file__).resolve().parents[1]
    / "assets"
    / "levels"
    / "original_test_area.json"
)


class CollisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.world.load_level(ORIGINAL_TEST_LEVEL)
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

    def test_aabb_motion_resolves_world_walls_on_all_axes(self) -> None:
        body_min = glm.vec3(-0.4, 0.0, -0.4)
        body_max = glm.vec3(0.4, 1.5, 0.4)
        walls = (
            (glm.vec3(1.0, 0.75, 0.0), glm.vec3(0.5, 1.5, 4.0)),
            (glm.vec3(0.0, 2.0, 0.0), glm.vec3(4.0, 0.5, 4.0)),
            (glm.vec3(0.0, 0.75, 1.0), glm.vec3(4.0, 1.5, 0.5)),
        )
        moves = (
            glm.vec3(2.0, 0.0, 0.0),
            glm.vec3(0.0, 2.0, 0.0),
            glm.vec3(0.0, 0.0, 2.0),
        )

        for wall, move, axis in zip(walls, moves, range(3)):
            with self.subTest(axis=axis):
                world = World()
                world.boxes.append((*wall, glm.vec3(1.0)))
                resolved = Collision(world).resolve_aabb_motion(
                    glm.vec3(0.0),
                    move,
                    body_min,
                    body_max,
                )
                self.assertLess(resolved[axis], 0.5)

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

    def test_x_axis_wall_stops_before_box(self) -> None:
        start = glm.vec3(2.0, 0.0, -3.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(5.0, 0.0, 0.0),
            0.35,
            1.70,
        )
        box_min_x = 3.5 - 1.5 * 0.5
        self.assertLessEqual(resolved.x + 0.35, box_min_x)

    def test_corner_overlap_is_not_teleported_across_box(self) -> None:
        box_position = glm.vec3(3.5, 0.75, -3.0)
        scale = glm.vec3(1.5, 1.5, 1.5)
        position = glm.vec3(3.5, 0.0, -2.0)

        resolved_x = self.collision._resolve_x_axis(
            position,
            0.1,
            0.35,
            1.70,
            True,
            previous_x=3.5,
        )
        resolved_z = self.collision._resolve_z_axis(
            resolved_x,
            -0.1,
            0.35,
            1.70,
            True,
            previous_z=-2.0,
        )

        self.assertEqual(resolved_z.x, position.x)
        self.assertGreaterEqual(resolved_z.z, box_position.z - scale.z * 0.5)

    def test_z_axis_wall_stops_before_box(self) -> None:
        start = glm.vec3(3.5, 0.0, -4.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(0.0, 0.0, 5.0),
            0.35,
            1.70,
        )
        box_min_z = -3.0 - 1.5 * 0.5
        self.assertLessEqual(resolved.z + 0.35, box_min_z)

    def test_x_then_z_resolution_slides_along_wall(self) -> None:
        start = glm.vec3(2.0, 0.0, -3.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(5.0, 0.0, 2.0),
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

    def test_jump_at_top_edge_does_not_teleport_down(self) -> None:
        box_position = glm.vec3(5.0, 0.75, -3.0)
        scale = glm.vec3(1.5, 1.5, 1.5)
        self.world.boxes.append((box_position, scale, glm.vec3(1.0)))

        position = glm.vec3(5.0 + 0.75 - 0.05, 1.55, -3.0)
        resolved, grounded = self.collision.resolve_vertical(
            position,
            -0.10,
            1.70,
            0.35,
        )

        top = box_position.y + scale.y * 0.5
        self.assertTrue(grounded)
        self.assertEqual(resolved.y, top)
        self.assertGreater(resolved.y, 0.0)

    def test_upward_edge_hit_stops_below_underside(self) -> None:
        box_position = glm.vec3(0.0, 3.0, 0.0)
        scale = glm.vec3(2.0, 0.5, 2.0)
        self.world.boxes.append((box_position, scale, glm.vec3(1.0)))

        position = glm.vec3(0.95, 1.0, 0.0)
        resolved, grounded = self.collision.resolve_vertical(
            position,
            0.20,
            1.70,
            0.35,
        )

        bottom = box_position.y - scale.y * 0.5
        self.assertFalse(grounded)
        self.assertLessEqual(resolved.y + 1.70, bottom + 0.001)

    def test_upward_movement_hits_ramp_underside(self) -> None:
        for angle in (glm.radians(15.0), glm.radians(-15.0)):
            with self.subTest(angle=angle):
                ramp_position = glm.vec3(0.0, 2.2, 0.0)
                ramp_scale = glm.vec3(4.0, 0.5, 4.0)
                world = World()
                world.slopes.append((
                    ramp_position,
                    ramp_scale,
                    angle,
                    glm.vec3(1.0),
                ))
                collision = Collision(world)

                resolved, grounded = collision.resolve_vertical(
                    glm.vec3(0.0, 0.0, 0.0),
                    0.2,
                    1.70,
                    0.35,
                )

                contact_z = 0.35 if angle > 0.0 else -0.35
                underside = (
                    ramp_position.y
                    - ramp_scale.y * 0.5 / glm.cos(angle)
                    - contact_z * glm.tan(angle)
                )
                self.assertFalse(grounded)
                self.assertAlmostEqual(resolved.y + 1.70, underside, places=5)
                self.assertAlmostEqual(
                    collision.camera_bob_clearance(
                        resolved,
                        0.35,
                        1.70,
                    ),
                    0.0,
                    places=5,
                )

    def test_falling_beside_tall_box_does_not_snap_to_top(self) -> None:
        box_position = glm.vec3(3.5, 0.75, -3.0)
        scale = glm.vec3(1.5, 1.5, 1.5)
        position = glm.vec3(2.5, 0.0, -3.0)

        resolved, grounded = self.collision.resolve_vertical(
            position,
            -0.10,
            1.70,
            0.35,
        )

        self.assertEqual(resolved.y, 0.0)
        self.assertTrue(grounded)

    def test_standing_space_detects_low_ceiling(self) -> None:
        self.world.boxes.append((
            glm.vec3(0.0, 1.25, 0.0),
            glm.vec3(3.0, 1.0, 3.0),
            glm.vec3(1.0, 1.0, 1.0),
        ))

        clear = self.collision.has_clear_standing_space(
            glm.vec3(0.0, 0.0, 0.0),
            0.35,
            1.70,
        )

        self.assertFalse(clear)

    def test_standing_space_is_clear_in_open_area(self) -> None:
        clear = self.collision.has_clear_standing_space(
            glm.vec3(0.0, 0.0, 8.0),
            0.35,
            1.70,
        )

        self.assertTrue(clear)

    def test_airborne_step_height_is_disabled_near_box_top(self) -> None:
        box_position = glm.vec3(3.5, 0.75, -3.0)
        scale = glm.vec3(1.5, 1.5, 1.5)
        position = glm.vec3(2.75, 1.20, -3.0)

        grounded_intersection = self.collision._aabb_intersects_player(
            position,
            0.35,
            1.70,
            box_position,
            scale,
            True,
        )
        airborne_intersection = self.collision._aabb_intersects_player(
            position,
            0.35,
            1.70,
            box_position,
            scale,
            False,
        )

        self.assertFalse(grounded_intersection)
        self.assertTrue(airborne_intersection)

    def test_airborne_x_movement_resolves_top_corner(self) -> None:
        start = glm.vec3(2.75, 1.20, -3.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(1.0, 0.0, 0.0),
            0.35,
            1.70,
            False,
        )
        box_min_x = 3.5 - 1.5 * 0.5
        self.assertLessEqual(resolved.x + 0.35, box_min_x)

    def test_grounded_step_up_raises_player_onto_half_meter_box(self) -> None:
        self.world.boxes.append((
            glm.vec3(1.0, 0.25, 0.0),
            glm.vec3(1.0, 0.5, 1.0),
            glm.vec3(1.0, 1.0, 1.0),
        ))
        resolved = self.collision.resolve_horizontal(
            glm.vec3(-0.5, 0.0, 0.0),
            glm.vec3(1.0, 0.0, 0.0),
            0.35,
            1.70,
            True,
        )

        self.assertAlmostEqual(resolved.y, 0.5, places=5)
        self.assertGreaterEqual(resolved.x, 0.5)

    def test_step_up_is_rejected_without_headroom(self) -> None:
        self.world.boxes.append((
            glm.vec3(1.0, 0.25, 0.0),
            glm.vec3(1.0, 0.5, 1.0),
            glm.vec3(1.0, 1.0, 1.0),
        ))
        self.world.boxes.append((
            glm.vec3(1.0, 2.0, 0.0),
            glm.vec3(1.0, 0.5, 1.0),
            glm.vec3(1.0, 1.0, 1.0),
        ))
        start = glm.vec3(-0.5, 0.0, 0.0)
        resolved = self.collision.resolve_horizontal(
            start,
            glm.vec3(1.0, 0.0, 0.0),
            0.35,
            1.70,
            True,
        )

        self.assertEqual(resolved, start)


if __name__ == "__main__":
    unittest.main()
