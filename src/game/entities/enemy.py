"""Enemy state, melee behavior, and cylindrical billboard rendering."""

import ctypes
import math
from collections.abc import Iterable
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar

import glm
import numpy as np
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_BLEND,
    GL_CLAMP_TO_EDGE,
    GL_FALSE,
    GL_FLOAT,
    GL_LINEAR,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_RGBA,
    GL_RGBA8,
    GL_SRC_ALPHA,
    GL_STATIC_DRAW,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_TRIANGLES,
    GL_UNSIGNED_BYTE,
    glActiveTexture,
    glBindBuffer,
    glBindTexture,
    glBindVertexArray,
    glBlendFunc,
    glBufferData,
    glDisable,
    glDrawArrays,
    glEnable,
    glEnableVertexAttribArray,
    glGenBuffers,
    glGenTextures,
    glGenVertexArrays,
    glTexImage2D,
    glTexParameteri,
    glVertexAttribPointer,
)
from PIL import Image

from src.game.world.collision import Collision
from src.game.rendering.shader import Shader
from src.game.world.raycast import ray_aabb_distance

if TYPE_CHECKING:
    from src.game.entities.player import Player


class Enemy:
    """Base enemy state with a feet-origin AABB hitbox."""

    texture_path: ClassVar[Path] = Path("assets/textures/enemymelee.png")
    _render_resources: ClassVar[dict[str, tuple[int, int, int]]] = {}
    activation_range = 12.0

    def __init__(
        self,
        position: glm.vec3,
        health: float = 100.0,
        speed: float = 2.5,
        damage: float = 10.0,
        width: float = 0.8,
        height: float = 1.8,
    ) -> None:
        if width <= 0.0 or height <= 0.0:
            raise ValueError("Enemy width and height must be positive")

        self.position = glm.vec3(position)
        self.health = health
        self.speed = speed
        self.damage = damage
        self.width = width
        self.height = height
        self.activated = False
        self.hit_flash_timer = 0.0
        self.death_timer = 0.0
        self.death_duration = 0.25
        self._death_started = False

    def _has_line_of_sight(
        self,
        player_position: glm.vec3,
        world_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]],
    ) -> tuple[bool, glm.vec3]:
        origin = self.position + glm.vec3(0.0, self.height * 0.5, 0.0)
        target = player_position + glm.vec3(0.0, 0.9, 0.0)
        to_player = target - origin
        player_distance = glm.length(to_player)
        if player_distance == 0.0:
            return True, glm.vec3(0.0)

        direction = to_player / player_distance
        nearest_wall_distance = math.inf
        for box_position, box_scale, _ in world_boxes:
            wall_distance = ray_aabb_distance(
                origin,
                direction,
                box_position,
                box_scale,
                player_distance,
            )
            if wall_distance is not None:
                nearest_wall_distance = min(nearest_wall_distance, wall_distance)

        return player_distance < nearest_wall_distance, direction

    def _activate_if_ready(
        self,
        player_position: glm.vec3,
        world_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]] | None,
    ) -> bool:
        if self.activated:
            return True

        horizontal_distance = glm.length(glm.vec3(
            player_position.x - self.position.x,
            0.0,
            player_position.z - self.position.z,
        ))
        if horizontal_distance <= self.activation_range:
            self.activated = True
        elif (
            world_boxes is not None
            and self._has_line_of_sight(player_position, world_boxes)[0]
        ):
            self.activated = True
        return self.activated

    @property
    def hitbox(self) -> tuple[glm.vec3, glm.vec3]:
        """Return the AABB's minimum and maximum corners."""
        half_width = self.width * 0.5
        return (
            self.position + glm.vec3(-half_width, 0.0, -half_width),
            self.position + glm.vec3(half_width, self.height, half_width),
        )

    def take_damage(
        self,
        amount: float,
        hit_point_y: float,
        headshot_multiplier: float = 2.0,
    ) -> float:
        """Apply damage, multiplying top-quarter hits by the given amount."""
        applied_damage = amount
        if hit_point_y >= self.position.y + self.height * 0.75:
            applied_damage *= headshot_multiplier
        self.health = max(0.0, self.health - applied_damage)
        if applied_damage > 0.0:
            self.hit_flash_timer = 0.12
        if self.health <= 0.0:
            self._start_death()
        return applied_damage

    @property
    def is_dying(self) -> bool:
        """Whether the enemy is in its shrinking/fading death animation."""
        return self.health <= 0.0 and self.death_timer > 0.0

    def _start_death(self) -> None:
        """Begin the death animation once, without restarting it."""
        if self._death_started:
            return
        self._death_started = True
        self.death_timer = self.death_duration

    def tick_death(self, delta_time: float) -> None:
        """Advance the death animation, clamping the timer at zero."""
        self.death_timer = max(0.0, self.death_timer - delta_time)

    def _tick_flash(self, delta_time: float) -> None:
        self.hit_flash_timer = max(0.0, self.hit_flash_timer - delta_time)
        self.tick_death(delta_time)

    def _death_progress(self) -> float:
        """Return 0 at the start of death and 1 once the timer has expired."""
        if not self._death_started:
            return 0.0
        if self.death_duration <= 0.0:
            return 1.0
        progress = 1.0 - self.death_timer / self.death_duration
        return min(1.0, max(0.0, progress))

    def _visual_scale(self) -> float:
        """Shrink the billboard as the death animation progresses."""
        return max(0.55, 1.0 - 0.35 * self._death_progress())

    def _death_alpha(self) -> float:
        """Return the alpha multiplier for the current death progress."""
        if not self._death_started:
            return 1.0
        return 1.0 - self._death_progress()

    def _separate_from(
        self,
        other_enemies: Iterable["Enemy"],
        delta_time: float,
        strength: float = 2.0,
        collision: Collision | None = None,
    ) -> None:
        """Nudge horizontally away from living enemies that overlap self."""
        if self.health <= 0.0 or delta_time <= 0.0:
            return

        nudge = glm.vec3(0.0)
        for other in other_enemies:
            if other is self or other.health <= 0.0:
                continue
            offset = glm.vec3(
                self.position.x - other.position.x,
                0.0,
                self.position.z - other.position.z,
            )
            distance = glm.length(offset)
            minimum_distance = self.width * 0.5 + other.width * 0.5
            if distance >= minimum_distance:
                continue
            if distance == 0.0:
                push = glm.vec3(1.0, 0.0, 0.0)
            else:
                push = offset / distance
            nudge += push * ((minimum_distance - distance) * strength)

        nudge_length = glm.length(nudge)
        maximum_nudge = 2.0 * delta_time
        if nudge_length > maximum_nudge:
            nudge = nudge / nudge_length * maximum_nudge

        if collision is not None:
            self.position = collision.resolve_horizontal(
                self.position,
                nudge,
                self.width * 0.5,
                self.height,
            )
        else:
            self.position.x += nudge.x
            self.position.z += nudge.z

    @staticmethod
    def _create_billboard_model(
        position: glm.vec3,
        width: float,
        height: float,
        camera_position: glm.vec3,
    ) -> glm.mat4:
        direction_x = camera_position.x - position.x
        direction_z = camera_position.z - position.z
        yaw = math.atan2(direction_x, direction_z)

        model = glm.translate(glm.mat4(1.0), position)
        model = glm.rotate(model, yaw, glm.vec3(0.0, 1.0, 0.0))
        return glm.scale(model, glm.vec3(width, height, 1.0))

    @classmethod
    def _ensure_render_resources(
        cls,
        texture_path: Path | None = None,
    ) -> tuple[int, int, int]:
        texture_path = texture_path or cls.texture_path
        texture_key = str(texture_path)
        if texture_key in Enemy._render_resources:
            return Enemy._render_resources[texture_key]

        vertices = np.array([
            -0.5, 0.0, 0.0, 0.0, 1.0,
             0.5, 0.0, 0.0, 1.0, 1.0,
             0.5, 1.0, 0.0, 1.0, 0.0,
            -0.5, 0.0, 0.0, 0.0, 1.0,
             0.5, 1.0, 0.0, 1.0, 0.0,
            -0.5, 1.0, 0.0, 0.0, 0.0,
        ], dtype=np.float32)

        vao = glGenVertexArrays(1)
        vbo = glGenBuffers(1)
        glBindVertexArray(vao)
        glBindBuffer(GL_ARRAY_BUFFER, vbo)
        glBufferData(GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL_STATIC_DRAW)
        glVertexAttribPointer(
            0,
            3,
            GL_FLOAT,
            False,
            5 * 4,
            ctypes.c_void_p(0),
        )
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(
            1,
            2,
            GL_FLOAT,
            False,
            5 * 4,
            ctypes.c_void_p(3 * 4),
        )
        glEnableVertexAttribArray(1)

        with Image.open(texture_path) as image:
            pixels = np.array(image.convert("RGBA"), dtype=np.uint8)
            width, height = image.size

        texture = glGenTextures(1)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, texture)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            GL_RGBA8,
            width,
            height,
            0,
            GL_RGBA,
            GL_UNSIGNED_BYTE,
            pixels,
        )
        resources = (vao, vbo, texture)
        Enemy._render_resources[texture_key] = resources
        return resources

    @classmethod
    def cleanup_render_resources(cls) -> None:
        """Release cached OpenGL resources (VAOs, VBOs, textures)."""
        from OpenGL.GL import glDeleteVertexArrays, glDeleteBuffers, glDeleteTextures
        for vao, vbo, tex in cls._render_resources.values():
            glDeleteVertexArrays(1, [vao])
            glDeleteBuffers(1, [vbo])
            glDeleteTextures(1, [tex])
        cls._render_resources.clear()

    def _tint(self) -> tuple[float, float, float, float]:
        """Return the billboard tint used by the enemy shader."""
        alpha = self._death_alpha()
        if self.hit_flash_timer > 0.0:
            return (1.8, 1.5, 1.5, alpha)
        return (1.0, 1.0, 1.0, alpha)

    def draw(self, shader: Shader, camera_position: glm.vec3) -> None:
        """Draw the textured quad facing the camera around the Y axis."""
        vao, _, texture = self._ensure_render_resources()
        visual_scale = self._visual_scale()
        model = self._create_billboard_model(
            self.position,
            self.width * visual_scale,
            self.height * visual_scale,
            camera_position,
        )

        shader.use()
        shader.set_mat4("uModel", model)
        shader.set_int("uTexture", 0)
        shader.set_vec4("uTint", *self._tint())
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, texture)
        glBindVertexArray(vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)
        glDisable(GL_BLEND)


class MeleeEnemyState(Enum):
    CHASING = "CHASING"
    WINDUP = "WINDUP"
    RECOVER = "RECOVER"


class MeleeEnemy(Enemy):
    """Enemy that approaches and attacks the player at close range."""

    hit_tolerance = 0.2

    def __init__(
        self,
        position: glm.vec3,
        health: float = 60.0,
        speed: float = 3.0,
        damage: float = 25.0,
        width: float = 0.8,
        height: float = 1.8,
        attack_range: float = 1.5,
        attack_cooldown: float = 1.0,
        windup_duration: float = 0.5,
    ) -> None:
        if attack_range < 0.0 or attack_cooldown < 0.0 or windup_duration < 0.0:
            raise ValueError(
                "Attack range, cooldown, and windup duration cannot be negative"
            )
        super().__init__(position, health, speed, damage, width, height)
        self.attack_range = attack_range
        self.attack_cooldown = attack_cooldown
        self.windup_duration = windup_duration
        self.state = MeleeEnemyState.CHASING
        self.telegraph_timer = 0.0
        self.cooldown_timer = 0.0

    def _horizontal_distance(self, player_position: glm.vec3) -> float:
        return glm.length(glm.vec3(
            player_position.x - self.position.x,
            0.0,
            player_position.z - self.position.z,
        ))

    def _move_toward(
        self,
        player_position: glm.vec3,
        delta_time: float,
        collision: Collision | None,
    ) -> None:
        direction = glm.vec3(
            player_position.x - self.position.x,
            0.0,
            player_position.z - self.position.z,
        )
        distance = glm.length(direction)
        if distance == 0.0:
            return

        move = direction / distance * (self.speed * delta_time)
        if collision is not None:
            self.position = collision.resolve_horizontal(
                self.position,
                move,
                self.width * 0.5,
                self.height,
            )
        else:
            self.position.x += move.x
            self.position.z += move.z

    def update(
        self,
        delta_time: float,
        player_position: glm.vec3,
        collision: Collision | None = None,
        player: "Player | None" = None,
        enemies: Iterable["Enemy"] = (),
    ) -> None:
        """Advance the chase/windup/recover FSM toward the player."""
        self._tick_flash(delta_time)
        if self.health <= 0.0:
            return
        self._separate_from(enemies, delta_time, collision=collision)
        world_boxes = collision.world.boxes if collision is not None else None
        if not self._activate_if_ready(player_position, world_boxes):
            return

        self.cooldown_timer = max(0.0, self.cooldown_timer - delta_time)
        if (
            self.state is MeleeEnemyState.RECOVER
            and self.cooldown_timer == 0.0
        ):
            self.state = MeleeEnemyState.CHASING

        distance = self._horizontal_distance(player_position)

        if self.state is MeleeEnemyState.WINDUP:
            self.telegraph_timer = max(
                0.0,
                self.telegraph_timer - delta_time,
            )
            if self.telegraph_timer > 0.0:
                return
            if (
                player is not None
                and distance <= self.attack_range + self.hit_tolerance
            ):
                player.take_damage(self.damage)
            self.state = MeleeEnemyState.RECOVER
            self.cooldown_timer = self.attack_cooldown
            return

        if self.state is MeleeEnemyState.CHASING:
            if distance <= self.attack_range and self.cooldown_timer == 0.0:
                self.state = MeleeEnemyState.WINDUP
                self.telegraph_timer = self.windup_duration
                return
            if distance > self.attack_range:
                self._move_toward(player_position, delta_time, collision)


class RangedEnemyState(Enum):
    SEEKING = "SEEKING"
    SHOOTING = "SHOOTING"


class RangedProjectile:
    """A glowing 3D cylindrical bullet aimed at a fixed target position."""

    speed = 14.0
    width = 0.14
    height = 0.42
    _cylinder_vao: int | None = None
    _cylinder_vbo: int | None = None
    _cylinder_vertex_count: int = 0
    _cone_vao: int | None = None
    _cone_vbo: int | None = None
    _cone_vertex_count: int = 0

    def __init__(
        self,
        position: glm.vec3,
        target_position: glm.vec3,
        damage: float,
    ) -> None:
        self.position = glm.vec3(position)
        self.target_position = glm.vec3(target_position)
        offset = self.target_position - self.position
        self.remaining_distance = glm.length(offset)
        self.direction = (
            glm.normalize(offset)
            if self.remaining_distance > 0.0
            else glm.vec3(0.0)
        )
        self.damage = damage
        self.active = self.remaining_distance > 0.0

    def update(
        self,
        delta_time: float,
        player,
        world_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]],
    ) -> None:
        """Advance toward the shot-time target, damaging the player on impact."""
        if not self.active:
            return

        travel_distance = min(self.speed * delta_time, self.remaining_distance)
        nearest_wall_distance = math.inf
        for box_position, box_scale, _ in world_boxes:
            wall_distance = ray_aabb_distance(
                self.position,
                self.direction,
                box_position,
                box_scale,
                travel_distance,
            )
            if wall_distance is not None:
                nearest_wall_distance = min(nearest_wall_distance, wall_distance)

        player_box_position = player.position + glm.vec3(
            0.0,
            player.height * 0.5,
            0.0,
        )
        player_box_scale = glm.vec3(
            player.radius * 2.0,
            player.height,
            player.radius * 2.0,
        )
        player_distance = ray_aabb_distance(
            self.position,
            self.direction,
            player_box_position,
            player_box_scale,
            travel_distance,
        )
        if (
            player_distance is not None
            and player_distance < nearest_wall_distance
        ):
            self.position += self.direction * player_distance
            player.take_damage(self.damage)
            self.active = False
            return

        if nearest_wall_distance <= travel_distance:
            self.position += self.direction * nearest_wall_distance
            self.active = False
            return

        self.position += self.direction * travel_distance
        self.remaining_distance -= travel_distance
        if self.remaining_distance <= 0.0:
            self.active = False

    @classmethod
    def _build_cylinder_vertices(cls, segments: int = 12) -> np.ndarray:
        """Build a unit cylinder along Z in [-0.5, 0.5] with position+normal."""
        verts: list[float] = []
        for i in range(segments):
            a0 = (2.0 * math.pi * i) / segments
            a1 = (2.0 * math.pi * (i + 1)) / segments
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            # Side quad (2 triangles)
            verts.extend([
                c0, s0, -0.5, c0, s0, 0.0,
                c1, s1, -0.5, c1, s1, 0.0,
                c1, s1,  0.5, c1, s1, 0.0,
                c0, s0, -0.5, c0, s0, 0.0,
                c1, s1,  0.5, c1, s1, 0.0,
                c0, s0,  0.5, c0, s0, 0.0,
            ])
            # Back cap (-Z)
            verts.extend([
                0.0, 0.0, -0.5, 0.0, 0.0, -1.0,
                c1,  s1,  -0.5, 0.0, 0.0, -1.0,
                c0,  s0,  -0.5, 0.0, 0.0, -1.0,
            ])
            # Front cap (+Z)
            verts.extend([
                0.0, 0.0,  0.5, 0.0, 0.0,  1.0,
                c0,  s0,   0.5, 0.0, 0.0,  1.0,
                c1,  s1,   0.5, 0.0, 0.0,  1.0,
            ])
        return np.array(verts, dtype=np.float32)

    @classmethod
    def _build_cone_vertices(cls, segments: int = 12) -> np.ndarray:
        """Build a tapered nose cone along +Z from z=0 to z=1."""
        verts: list[float] = []
        inv_len = 1.0 / math.hypot(1.0, 0.5)
        nz = 0.5 * inv_len
        nr = 1.0 * inv_len
        for i in range(segments):
            a0 = (2.0 * math.pi * i) / segments
            a1 = (2.0 * math.pi * (i + 1)) / segments
            am = 0.5 * (a0 + a1)
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            cm, sm = math.cos(am), math.sin(am)
            verts.extend([
                c0,  s0,  0.0, c0 * nr, s0 * nr, nz,
                c1,  s1,  0.0, c1 * nr, s1 * nr, nz,
                0.0, 0.0, 1.0, cm * nr, sm * nr, nz,
            ])
        return np.array(verts, dtype=np.float32)

    @classmethod
    def _upload_mesh(cls, vertices: np.ndarray) -> tuple[int, int, int]:
        vao = glGenVertexArrays(1)
        vbo = glGenBuffers(1)
        glBindVertexArray(vao)
        glBindBuffer(GL_ARRAY_BUFFER, vbo)
        glBufferData(GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL_STATIC_DRAW)
        stride = 6 * vertices.itemsize
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(0))
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(
            1, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(3 * vertices.itemsize)
        )
        glEnableVertexAttribArray(1)
        glBindVertexArray(0)
        return vao, vbo, len(vertices) // 6

    @classmethod
    def _ensure_3d_meshes(cls) -> tuple[int, int, int, int]:
        if cls._cylinder_vao is None:
            (
                cls._cylinder_vao,
                cls._cylinder_vbo,
                cls._cylinder_vertex_count,
            ) = cls._upload_mesh(cls._build_cylinder_vertices(12))
        if cls._cone_vao is None:
            (
                cls._cone_vao,
                cls._cone_vbo,
                cls._cone_vertex_count,
            ) = cls._upload_mesh(cls._build_cone_vertices(12))
        return (
            cls._cylinder_vao,
            cls._cylinder_vertex_count,
            cls._cone_vao,
            cls._cone_vertex_count,
        )

    def _orientation_matrix(self) -> glm.mat4:
        """Build a world transform aligned with the projectile's flight vector."""
        dx = float(self.direction.x)
        dy = float(self.direction.y)
        dz = float(self.direction.z)
        horiz = math.hypot(dx, dz)
        yaw = math.atan2(dx, dz) if horiz > 1e-6 else 0.0
        pitch = -math.atan2(dy, horiz) if (horiz > 1e-6 or abs(dy) > 1e-6) else 0.0
        model = glm.translate(glm.mat4(1.0), self.position)
        model = glm.rotate(model, yaw, glm.vec3(0.0, 1.0, 0.0))
        model = glm.rotate(model, pitch, glm.vec3(1.0, 0.0, 0.0))
        return model

    def draw_3d(self, shader: Shader, time_seconds: float = 0.0) -> None:
        """Render a glowing 3D cylindrical bullet oriented along its trajectory."""
        cyl_vao, cyl_count, cone_vao, cone_count = self._ensure_3d_meshes()
        base = self._orientation_matrix()
        pulse = 0.5 + 0.5 * math.sin(time_seconds * 26.0)

        # 1. Machined dark-brass / iron rear casing cylinder
        casing_model = glm.translate(base, glm.vec3(0.0, 0.0, -0.09))
        casing_model = glm.scale(casing_model, glm.vec3(0.052, 0.052, 0.24))
        shader.set_mat4("uModel", casing_model)
        shader.set_vec3("uObjectColor", 0.74, 0.56, 0.30)
        shader.set_float("uEmissiveStrength", 0.50)
        glBindVertexArray(cyl_vao)
        glDrawArrays(GL_TRIANGLES, 0, cyl_count)

        # 2. Glowing tracer core ring at the tail
        tail_model = glm.translate(base, glm.vec3(0.0, 0.0, -0.23))
        tail_model = glm.scale(tail_model, glm.vec3(0.036, 0.036, 0.08))
        shader.set_mat4("uModel", tail_model)
        shader.set_vec3("uObjectColor", 1.0, 0.88, 0.52)
        shader.set_float("uEmissiveStrength", 1.95)
        glDrawArrays(GL_TRIANGLES, 0, cyl_count)

        # 3. Glowing hot-amber/crimson tapered bullet nose cone
        nose_model = glm.translate(base, glm.vec3(0.0, 0.0, 0.02))
        nose_model = glm.scale(nose_model, glm.vec3(0.060, 0.060, 0.22))
        shader.set_mat4("uModel", nose_model)
        shader.set_vec3("uObjectColor", 1.0, 0.38 + 0.10 * pulse, 0.10)
        shader.set_float("uEmissiveStrength", 1.75 + 0.25 * pulse)
        glBindVertexArray(cone_vao)
        glDrawArrays(GL_TRIANGLES, 0, cone_count)
        glBindVertexArray(0)
        shader.set_float("uEmissiveStrength", 0.0)

    def draw(self, shader: Shader, camera_position: glm.vec3) -> None:
        """Backward-compatible wrapper that renders the 3D glowing bullet."""
        self.draw_3d(shader, 0.0)


class ExploderEnemy(Enemy):
    """Suicide charger that detonates on contact but dies harmlessly to shots."""

    texture_path = Path("assets/textures/enemymelee.png")

    def __init__(
        self,
        position: glm.vec3,
        health: float = 50.0,
        speed: float = 3.6,
        damage: float = 50.0,
        blast_radius: float = 2.5,
        width: float = 0.9,
        height: float = 1.7,
        contact_range: float = 0.9,
    ) -> None:
        if blast_radius < 0.0 or contact_range < 0.0:
            raise ValueError("Blast radius and contact range cannot be negative")
        super().__init__(position, health, speed, damage, width, height)
        self.blast_radius = blast_radius
        self.contact_range = contact_range
        self.exploded = False

    def _tint(self) -> tuple[float, float, float, float]:
        alpha = self._death_alpha()
        if self.hit_flash_timer > 0.0:
            return (1.8, 1.5, 1.5, alpha)
        if self.exploded:
            return (1.0, 0.55, 0.10, alpha)
        return (1.0, 0.32, 0.16, alpha)

    @property
    def is_dying(self) -> bool:
        """An exploded exploder is always treated as dying/removed."""
        return self.exploded or super().is_dying

    def update(
        self,
        delta_time: float,
        player_position: glm.vec3,
        collision=None,
        player=None,
        enemies=(),
    ) -> None:
        """Chase the player and detonate on contact, or move harmlessly."""
        self._tick_flash(delta_time)
        if self.exploded or self.health <= 0.0:
            return
        self._separate_from(enemies, delta_time, collision=collision)

        to_player = glm.vec3(
            player_position.x - self.position.x,
            0.0,
            player_position.z - self.position.z,
        )
        distance = glm.length(to_player)
        contact_distance = self.contact_range + self.width * 0.5
        if distance <= contact_distance:
            self._detonate(player, enemies)
            return

        if distance > 0.0:
            move = (to_player / distance) * (self.speed * delta_time)
            if collision is not None:
                self.position = collision.resolve_horizontal(
                    self.position,
                    move,
                    self.width * 0.5,
                    self.height,
                )
            else:
                self.position += move

    def _detonate(self, player, enemies) -> None:
        """Apply blast damage to the player and every nearby enemy."""
        if self.exploded:
            return
        self.exploded = True
        self.health = 0.0
        self._start_death()
        blast_center = glm.vec3(self.position)

        if player is not None and not player.is_dead:
            player_distance = glm.length(
                glm.vec3(
                    player.position.x - blast_center.x,
                    0.0,
                    player.position.z - blast_center.z,
                )
            )
            if player_distance <= self.blast_radius:
                player.take_damage(self.damage)

        for enemy in enemies:
            if (
                enemy is self
                or enemy.health <= 0.0
                or getattr(enemy, "exploded", False)
            ):
                continue
            enemy_distance = glm.length(
                glm.vec3(
                    enemy.position.x - blast_center.x,
                    0.0,
                    enemy.position.z - blast_center.z,
                )
            )
            if enemy_distance <= self.blast_radius:
                enemy.take_damage(
                    self.damage,
                    enemy.position.y,
                    headshot_multiplier=1.0,
                )


class RangedEnemy(Enemy):
    """Enemy that seeks line of sight, telegraphs, then fires at the player."""

    texture_path = Path("assets/textures/enemyranged.png")
    SEEKING = RangedEnemyState.SEEKING
    SHOOTING = RangedEnemyState.SHOOTING

    def __init__(
        self,
        position: glm.vec3,
        health: float = 80.0,
        speed: float = 3.0,
        damage: float = 30.0,
        width: float = 0.8,
        height: float = 1.8,
        telegraph_duration: float = 0.6,
        shot_cooldown: float = 2.5,
        min_range: float = 8.0,
        max_range: float = 12.0,
    ) -> None:
        if telegraph_duration < 0.0 or shot_cooldown < 0.0:
            raise ValueError("Telegraph duration and shot cooldown cannot be negative")
        super().__init__(position, health, speed, damage, width, height)
        if min_range < 0.0 or max_range < min_range:
            raise ValueError("Ranged leash requires 0 <= min_range <= max_range")
        self.telegraph_duration = telegraph_duration
        self.shot_cooldown = shot_cooldown
        self.min_range = min_range
        self.max_range = max_range
        self.state = self.SEEKING
        self._telegraph_timer = 0.0
        self._shot_cooldown_timer = 0.0
        self.projectiles: list[RangedProjectile] = []

    @property
    def telegraph_timer(self) -> float:
        """Remaining windup time for telegraph visuals."""
        return self._telegraph_timer

    @property
    def cooldown_timer(self) -> float:
        """Remaining delay before the next telegraph can begin."""
        return self._shot_cooldown_timer

    def _keep_distance(
        self,
        horizontal_direction: glm.vec3,
        distance: float,
        world_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]],
        prop_collision_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]],
        delta_time: float,
    ) -> None:
        """Retreat or approach to stay inside the 8-12 m firing band."""
        if distance <= 0.0:
            return
        if distance < self.min_range:
            step_direction = -horizontal_direction
        elif distance > self.max_range:
            step_direction = horizontal_direction
        else:
            return
        move = step_direction * (self.speed * delta_time)
        self.position = Collision(
            SimpleNamespace(boxes=world_boxes, prop_collision_boxes=prop_boxes)
        ).resolve_horizontal(
            self.position,
            move,
            self.width * 0.5,
            self.height,
        )

    def update(
        self,
        delta_time: float,
        player_position: glm.vec3,
        world_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]],
        prop_collision_boxes: list[tuple[glm.vec3, glm.vec3, glm.vec3]] | None = None,
        enemies: Iterable["Enemy"] = (),
    ) -> None:
        """Update LOS and fire a projectile after a completed telegraph."""
        self._tick_flash(delta_time)
        if self.health <= 0.0:
            return
        prop_boxes = prop_collision_boxes or []
        # Reposition between shots, but never while a telegraph is active.
        if self._telegraph_timer <= 0.0 and enemies:
            self._separate_from(
                enemies,
                delta_time,
                collision=Collision(SimpleNamespace(boxes=world_boxes, prop_collision_boxes=prop_boxes)),
            )
        if not self._activate_if_ready(player_position, world_boxes):
            return

        has_line_of_sight, direction = self._has_line_of_sight(
            player_position,
            world_boxes,
        )

        horizontal_direction = glm.vec3(direction.x, 0.0, direction.z)
        horizontal_distance = glm.length(horizontal_direction)
        if horizontal_distance > 0.0:
            horizontal_direction /= horizontal_distance

        if not has_line_of_sight:
            self.state = self.SEEKING
            self._telegraph_timer = 0.0
            self._shot_cooldown_timer = 0.0
            if horizontal_distance > 0.0:
                move = horizontal_direction * (self.speed * delta_time)
                self.position = Collision(
                    SimpleNamespace(boxes=world_boxes, prop_collision_boxes=prop_boxes)
                ).resolve_horizontal(
                    self.position,
                    move,
                    self.width * 0.5,
                    self.height,
                )
            return

        if self.state is self.SEEKING:
            self.state = self.SHOOTING
            self._telegraph_timer = self.telegraph_duration
            self._shot_cooldown_timer = 0.0

        if self._shot_cooldown_timer > 0.0:
            # The enemy repositions between shots instead of moving mid-windup.
            self._keep_distance(
                horizontal_direction,
                horizontal_distance,
                world_boxes,
                prop_boxes,
                delta_time,
            )
            self._shot_cooldown_timer = max(
                0.0,
                self._shot_cooldown_timer - delta_time,
            )
            if self._shot_cooldown_timer > 0.0:
                return
            self._telegraph_timer = self.telegraph_duration

        self._telegraph_timer -= delta_time
        if self._telegraph_timer > 0.0:
            return

        self._shot_cooldown_timer = self.shot_cooldown
        target_position = player_position + glm.vec3(0.0, 0.9, 0.0)
        projectile_origin = self.position + glm.vec3(
            0.0,
            self.height * 0.5,
            0.0,
        )
        self.projectiles.append(RangedProjectile(
            projectile_origin,
            target_position,
            self.damage,
        ))

    def draw(self, shader: Shader, camera_position: glm.vec3) -> None:
        """Draw using the base cylindrical billboard with the ranged texture."""
        super().draw(shader, camera_position)
