"""Enemy state, melee behavior, and cylindrical billboard rendering."""

import ctypes
import math
from pathlib import Path

import glm
import numpy as np
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_BLEND,
    GL_CLAMP_TO_EDGE,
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

from src.game.collision import Collision
from src.game.shader import Shader


class Enemy:
    """Base enemy state with a feet-origin AABB hitbox."""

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
        return applied_damage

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

    _vao = 0
    _vbo = 0
    _texture = 0

    @classmethod
    def _ensure_render_resources(cls) -> None:
        if cls._vao:
            return

        vertices = np.array([
            -0.5, 0.0, 0.0, 0.0, 1.0,
             0.5, 0.0, 0.0, 1.0, 1.0,
             0.5, 1.0, 0.0, 1.0, 0.0,
            -0.5, 0.0, 0.0, 0.0, 1.0,
             0.5, 1.0, 0.0, 1.0, 0.0,
            -0.5, 1.0, 0.0, 0.0, 0.0,
        ], dtype=np.float32)

        cls._vao = glGenVertexArrays(1)
        cls._vbo = glGenBuffers(1)
        glBindVertexArray(cls._vao)
        glBindBuffer(GL_ARRAY_BUFFER, cls._vbo)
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

        with Image.open(Path("assets/textures/enemymelee.png")) as image:
            pixels = np.array(image.convert("RGBA"), dtype=np.uint8)
            width, height = image.size

        cls._texture = glGenTextures(1)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, cls._texture)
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

    def draw(self, shader: Shader, camera_position: glm.vec3) -> None:
        """Draw the textured quad facing the camera around the Y axis."""
        self._ensure_render_resources()
        model = self._create_billboard_model(
            self.position,
            self.width,
            self.height,
            camera_position,
        )

        shader.use()
        shader.set_mat4("uModel", model)
        shader.set_int("uTexture", 0)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self._texture)
        glBindVertexArray(self._vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)
        glDisable(GL_BLEND)


class MeleeEnemy(Enemy):
    """Enemy that approaches and attacks the player at close range."""

    def __init__(
        self,
        position: glm.vec3,
        health: float = 60.0,
        speed: float = 2.5,
        damage: float = 10.0,
        width: float = 0.8,
        height: float = 1.8,
        attack_range: float = 1.5,
        attack_cooldown: float = 1.0,
    ) -> None:
        if attack_range < 0.0 or attack_cooldown < 0.0:
            raise ValueError("Attack range and cooldown cannot be negative")
        super().__init__(position, health, speed, damage, width, height)
        self.attack_range = attack_range
        self.attack_cooldown = attack_cooldown
        self._attack_timer = 0.0

    def update(
        self,
        delta_time: float,
        player_position: glm.vec3,
        collision: Collision | None = None,
    ) -> None:
        """Move horizontally toward the player or print an in-range attack."""
        self._attack_timer = max(0.0, self._attack_timer - delta_time)
        direction = glm.vec3(
            player_position.x - self.position.x,
            0.0,
            player_position.z - self.position.z,
        )
        distance = glm.length(direction)

        if distance <= self.attack_range:
            if self._attack_timer == 0.0:
                print(f"Melee enemy attacks player for {self.damage} damage")
                self._attack_timer = self.attack_cooldown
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
