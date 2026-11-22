"""Player state, first-person controls, and movement."""

import glfw
import glm

from src.game.camera import Camera
from src.game.collision import Collision


class Player:
    """Owns the player body, camera, and movement state."""

    def __init__(self, position: glm.vec3) -> None:
        self.position = position
        self.radius = 0.35
        self.eye_height = 1.70

        self.vertical_velocity = 0.0
        self.on_ground = True
        self.move_speed = 4.5
        self.jump_speed = 6.5
        self.gravity = -18.0

        self.camera = Camera(glm.vec3(
            self.position.x,
            self.position.y + self.eye_height,
            self.position.z,
        ))
        self.mouse_sensitivity = 0.12
        self.horizontal_velocity = glm.vec3(0.0)
        self.acceleration = 28.0
        self.friction = 20.0
        self.height = 1.70
        self.coyote_time = 0.10
        self.coyote_timer = 0.0
        self.jump_buffer = 0.12
        self.jump_buffer_timer = 0.0

    def try_jump(self) -> None:
        """Start a jump only when the player is standing on a surface."""
        self.jump_buffer_timer = self.jump_buffer
        if self.on_ground or self.coyote_timer > 0.0:
            self.vertical_velocity = self.jump_speed
            self.on_ground = False
            self.coyote_timer = 0.0
            self.jump_buffer_timer = 0.0

    def process_mouse_movement(self, offset_x: float, offset_y: float) -> None:
        """Turn the view based on relative mouse movement."""
        self.camera.yaw += offset_x * self.mouse_sensitivity
        self.camera.pitch = glm.clamp(
            self.camera.pitch + offset_y * self.mouse_sensitivity,
            -89.0,
            89.0,
        )
        self.camera.update_vectors()

    def update(self, window, collision: Collision, delta_time: float) -> None:
        """Update horizontal movement, gravity, and the camera position."""
        self.jump_buffer_timer = max(0.0, self.jump_buffer_timer - delta_time)
        # Read WASD once per frame and combine horizontal axes as a 2D vector.
        # Normalizing prevents diagonal movement from becoming faster.
        horizontal = glm.vec3(0.0)
        forward = glm.normalize(glm.vec3(
            self.camera.front.x,
            0.0,
            self.camera.front.z,
        ))
        right = glm.normalize(glm.cross(forward, glm.vec3(0.0, 1.0, 0.0)))

        if glfw.get_key(window, glfw.KEY_W) == glfw.PRESS:
            horizontal += forward
        if glfw.get_key(window, glfw.KEY_S) == glfw.PRESS:
            horizontal -= forward
        if glfw.get_key(window, glfw.KEY_D) == glfw.PRESS:
            horizontal += right
        if glfw.get_key(window, glfw.KEY_A) == glfw.PRESS:
            horizontal -= right

        if glm.length(horizontal) > 0.0:
            horizontal = glm.normalize(horizontal)
            # Hold Shift for a faster straight-line speed pass. It keeps the
            # normal movement speed available as a baseline while tuning jumps.
            speed = self.move_speed
            if (glfw.get_key(window, glfw.KEY_LEFT_SHIFT) == glfw.PRESS
                    or glfw.get_key(window, glfw.KEY_RIGHT_SHIFT) == glfw.PRESS):
                speed *= 1.55
            desired_velocity = horizontal * speed
            difference = desired_velocity - self.horizontal_velocity
            acceleration = min(glm.length(difference), self.acceleration * delta_time)
            if glm.length(difference) > 0.0:
                self.horizontal_velocity += glm.normalize(difference) * acceleration
        else:
            # Exponential drag removes residual motion without an abrupt stop.
            speed = glm.length(self.horizontal_velocity)
            if speed > 0.0:
                new_speed = max(0.0, speed - self.friction * delta_time)
                self.horizontal_velocity *= new_speed / speed

        # 1. Resolve vertical movement first. Gravity, floor, slope, and ceiling
        # collision are completed before the player position is moved sideways.
        self.vertical_velocity += self.gravity * delta_time
        vertical_move = self.vertical_velocity * delta_time
        self.position, grounded = collision.resolve_vertical(
            self.position,
            vertical_move,
            self.height,
            self.radius,
        )

        # Keep self.on_ground synchronized before sideways collision resolution,
        # because grounding determines whether step-height bypass is allowed.
        if grounded:
            self.vertical_velocity = 0.0
            self.on_ground = True
            self.coyote_timer = self.coyote_time
        else:
            self.on_ground = False
            self.coyote_timer = max(0.0, self.coyote_timer - delta_time)

        # 2 and 3. Resolve horizontal movement only after vertical movement.
        # resolve_horizontal applies X first and Z second without a combined
        # normal projection, keeping wall edges and corners stable.
        move = glm.vec3(
            self.horizontal_velocity.x * delta_time,
            0.0,
            self.horizontal_velocity.z * delta_time,
        )
        self.position = collision.resolve_horizontal(
            self.position,
            move,
            self.radius,
            self.height,
            self.on_ground
        )

        # Jump input remains active briefly and may be consumed after landing.
        if self.jump_buffer_timer > 0.0 and (self.on_ground or self.coyote_timer > 0.0):
            self.vertical_velocity = self.jump_speed
            self.on_ground = False
            self.coyote_timer = 0.0
            self.jump_buffer_timer = 0.0

        self.camera.position = glm.vec3(
            self.position.x,
            self.position.y + self.eye_height,
            self.position.z,
        )
