"""Player state, first-person controls, and movement."""

import math

import glfw
import glm

from src.game.camera import Camera
from src.game.collision import Collision
from src.game.weapon import Revolver


class Player:
    """Owns the player body, camera, and movement state."""

    def __init__(self, position: glm.vec3) -> None:
        self.position = position
        self.health = 100.0
        self.is_dead = False
        self.death_reason: str | None = None
        self.invulnerability_duration = 0.5
        self.invulnerability_timer = 0.0
        self.radius = 0.35
        self.base_height = 1.70
        self.slide_height = 0.85
        self.height = self.base_height
        self.eye_height = self.base_height

        self.vertical_velocity = 0.0
        self.on_ground = True
        self.move_speed = 11.0
        self.slide_move_speed = 13.5
        self.jump_speed = 7.5
        self.gravity = -18.0
        self.air_control = 0.35
        self.slide_steering = 0.30
        self.slide_turn_rate = 1.2

        self.camera = Camera(glm.vec3(
            self.position.x,
            self.position.y + self.height,
            self.position.z,
        ))
        self.mouse_sensitivity = 0.12
        self.horizontal_velocity = glm.vec3(0.0)
        self.acceleration = 28.0
        self.ground_turnaround_acceleration = 112.0
        self.base_friction = 32.0
        self.slide_friction = 3.0
        self.friction = self.base_friction

        self.dash_charges = 2
        self.dash_cooldown = 1.2
        self.dash_recharge_timer = 0.0
        self._previous_left_shift_pressed = False
        self._is_dashing = False
        self._dash_direction = glm.vec3(0.0)
        self._dash_timer = 0.0
        self.dash_speed = 22.0
        self.dash_duration = 0.20
        self._dash_coasting = False
        self._dash_coast_timer = 0.0
        self.dash_coast_duration = 0.12
        self.is_dashing = False

        self.is_sliding = False
        self.slide_time = 0.0
        self._previous_control_pressed = False
        self._jump_cancelled = False
        self._bob_time = 0.0
        self._view_bob = 0.0
        self._lean_amount = 0.0
        self._recoil_velocity = 0.0

        self.coyote_time = 0.10
        self.coyote_timer = 0.0
        self.jump_buffer = 0.10
        self.jump_buffer_timer = 0.0

        self.weapons = [Revolver()]
        self.active_weapon_index = 0

    def take_damage(self, amount: float) -> None:
        """Apply damage unless the player is dead or still invulnerable."""
        if self.is_dead or self.invulnerability_timer > 0.0:
            return
        self.health = max(0.0, self.health - amount)
        self.invulnerability_timer = self.invulnerability_duration
        if self.health <= 0.0:
            self.is_dead = True
            self.death_reason = "damage"

    def heal(self, amount: float) -> bool:
        """Restore health up to 100. Return False when already full."""
        if self.is_dead or self.health >= 100.0:
            return False
        self.health = min(100.0, self.health + amount)
        return True

    def fire_weapon(self, collision: Collision) -> dict:
        """Fire the active weapon and apply camera recoil."""
        weapon = self.weapons[self.active_weapon_index]
        shot = weapon.fire(self.camera, collision)
        if shot["fired"]:
            self.camera.recoil_pitch = min(
                12.0,
                self.camera.recoil_pitch + weapon.recoil_pitch,
            )
            self._recoil_velocity += 18.0
            self.camera.update_vectors()
        return shot

    def try_jump(self) -> None:
        """Start a jump only when the player is standing on a surface."""
        self.jump_buffer_timer = self.jump_buffer
        if self.on_ground or self.coyote_timer > 0.0:
            self._start_jump()

    def _start_jump(self) -> None:
        """Apply jump velocity and leave the slide state cleanly."""
        if self.is_sliding:
            self.is_sliding = False
            self.height = self.base_height
            self.eye_height = self.base_height
            self.slide_time = 0.0
            self.friction = self.base_friction
        self.vertical_velocity = self.jump_speed
        self.on_ground = False
        self.coyote_timer = 0.0
        self.jump_buffer_timer = 0.0
        self._jump_cancelled = False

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
        if self.is_dead:
            return
        self.invulnerability_timer = max(
            0.0,
            self.invulnerability_timer - delta_time,
        )
        self.jump_buffer_timer = max(0.0, self.jump_buffer_timer - delta_time)
        self.weapons[self.active_weapon_index].update(delta_time)

        if abs(self.camera.recoil_pitch) > 0.001 or abs(self._recoil_velocity) > 0.001:
            spring_acceleration = (
                -75.0 * self.camera.recoil_pitch
                - 11.0 * self._recoil_velocity
            )
            self._recoil_velocity += spring_acceleration * delta_time
            self.camera.recoil_pitch += self._recoil_velocity * delta_time
            if (
                abs(self.camera.recoil_pitch) < 0.001
                and abs(self._recoil_velocity) < 0.05
            ):
                self.camera.recoil_pitch = 0.0
                self._recoil_velocity = 0.0
            self.camera.update_vectors()
        strafe = 0.0
        if glfw.get_key(window, glfw.KEY_A) == glfw.PRESS:
            strafe -= 1.0
        if glfw.get_key(window, glfw.KEY_D) == glfw.PRESS:
            strafe += 1.0

        space_pressed = glfw.get_key(window, glfw.KEY_SPACE)
        if (
            space_pressed == glfw.RELEASE
            and self.vertical_velocity > 0.0
            and not self._jump_cancelled
        ):
            self.vertical_velocity *= 0.5
            self._jump_cancelled = True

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
        else:
            horizontal = glm.vec3(0.0)

        # Dash on a single left-shift press. Multiple charges recharge one at a
        # time, preserving the remaining fraction of each cooldown period.
        left_shift_pressed = glfw.get_key(window, glfw.KEY_LEFT_SHIFT) == glfw.PRESS
        if (
            left_shift_pressed
            and not self._previous_left_shift_pressed
            and self.dash_charges > 0
            and not self._is_dashing
        ):
            self.dash_charges -= 1
            dash_direction = horizontal
            if glm.length(dash_direction) == 0.0:
                dash_direction = forward
            dash_direction = glm.normalize(dash_direction)
            self._dash_direction = dash_direction
            self._dash_timer = self.dash_duration
            self._is_dashing = True
            self.is_dashing = True
            self.horizontal_velocity = dash_direction * self.dash_speed
        self._previous_left_shift_pressed = left_shift_pressed

        if self._is_dashing:
            self._dash_timer -= delta_time
            if self._dash_timer <= 0.0:
                self._is_dashing = False
                self.is_dashing = False
                self._dash_coasting = True
                self._dash_coast_timer = self.dash_coast_duration
                self.horizontal_velocity = (
                    self._dash_direction * (self.dash_speed * 0.65)
                )
            else:
                self.horizontal_velocity = (
                    self._dash_direction * self.dash_speed
                )

        if not self._is_dashing:
            if self._dash_coasting:
                if glm.length(horizontal) > 0.0:
                    self._dash_coasting = False
                else:
                    self._dash_coast_timer -= delta_time
                    speed = glm.length(self.horizontal_velocity)
                    if speed > 0.0:
                        new_speed = max(
                            0.0,
                            speed - self.friction * delta_time,
                        )
                        self.horizontal_velocity *= new_speed / speed
                    if (
                        self._dash_coast_timer <= 0.0
                        or glm.length(self.horizontal_velocity) == 0.0
                    ):
                        self._dash_coasting = False
            elif self.is_sliding:
                speed = glm.length(self.horizontal_velocity)
                if speed > 0.0:
                    if glm.length(horizontal) > 0.0:
                        current_direction = self.horizontal_velocity / speed
                        blend = min(
                            1.0,
                            self.slide_turn_rate * delta_time,
                        )
                        steered = (
                            current_direction * (1.0 - blend)
                            + horizontal * blend
                        )
                        if glm.length(steered) > 0.0:
                            self.horizontal_velocity = (
                                glm.normalize(steered) * speed
                            )
                    new_speed = max(
                        0.0,
                        speed - self.slide_friction * delta_time,
                    )
                    self.horizontal_velocity *= new_speed / speed
            elif glm.length(horizontal) > 0.0:
                desired_velocity = horizontal * self.move_speed
                difference = desired_velocity - self.horizontal_velocity
                control = 1.0 if self.on_ground else self.air_control
                acceleration_rate = self.acceleration * control
                if (
                    self.on_ground
                    and glm.dot(horizontal, self.horizontal_velocity) < 0.0
                ):
                    acceleration_rate = max(
                        acceleration_rate,
                        self.ground_turnaround_acceleration,
                    )
                acceleration = min(
                    glm.length(difference),
                    acceleration_rate * delta_time,
                )
                if glm.length(difference) > 0.0:
                    self.horizontal_velocity += (
                        glm.normalize(difference) * acceleration
                    )
            elif self.on_ground:
                speed = glm.length(self.horizontal_velocity)
                if speed > 0.0:
                    new_speed = max(
                        0.0,
                        speed - self.base_friction * delta_time,
                    )
                    self.horizontal_velocity *= new_speed / speed

        if self.dash_charges < 2:
            self.dash_recharge_timer += delta_time
            while (
                self.dash_recharge_timer >= self.dash_cooldown
                and self.dash_charges < 2
            ):
                self.dash_recharge_timer -= self.dash_cooldown
                self.dash_charges += 1

        # Left control creates a low-friction slide while the player is fast.
        control_pressed = glfw.get_key(window, glfw.KEY_LEFT_CONTROL) == glfw.PRESS
        speed = glm.length(self.horizontal_velocity)
        control_pressed_now = control_pressed and not self._previous_control_pressed
        if (
            control_pressed_now
            and speed > 2.0
            and not self.is_sliding
            and self.on_ground
        ):
            self.is_sliding = True
            self.slide_time = 0.0
            self.height = self.slide_height
            self.eye_height = self.slide_height
            self.friction = self.slide_friction
        self._previous_control_pressed = control_pressed

        if self.is_sliding:
            self.slide_time += delta_time
            if self.slide_time > 1.2 or not control_pressed:
                if collision.has_clear_standing_space(
                    self.position,
                    self.radius,
                    self.base_height,
                ):
                    self.is_sliding = False
                    self.height = self.base_height
                    self.eye_height = self.base_height
                    self.friction = self.base_friction
                    self.slide_time = 0.0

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

        if self.position.y < collision.world.kill_y:
            self.health = 0.0
            self.is_dead = True
            self.death_reason = "fall"
            return

        # Jump input remains active briefly and may be consumed after landing.
        if self.jump_buffer_timer > 0.0 and (self.on_ground or self.coyote_timer > 0.0):
            self._start_jump()

        horizontal_speed = glm.length(self.horizontal_velocity)
        if horizontal_speed > 0.5 and self.on_ground:
            self._bob_time += delta_time * (7.0 + min(horizontal_speed, 12.0) * 0.25)
            bob_strength = min(horizontal_speed / self.move_speed, 1.0)
            bob_amplitude = 0.052 if not self.is_sliding else 0.008
            self._view_bob = (
                math.sin(self._bob_time * 2.0)
                * bob_amplitude
                * bob_strength
            )
        else:
            self._view_bob += (0.0 - self._view_bob) * min(
                1.0,
                delta_time * 8.0,
            )

        target_lean = 0.0 if self.is_sliding else strafe * -0.3
        self._lean_amount += (target_lean - self._lean_amount) * min(
            1.0,
            delta_time * 5.0,
        )
        self.camera.roll = self._lean_amount

        self.camera.position = glm.vec3(
            self.position.x,
            self.position.y
            + self.height
            + min(
                self._view_bob,
                collision.camera_bob_clearance(
                    self.position,
                    self.radius,
                    self.height,
                ),
            ),
            self.position.z,
        )
