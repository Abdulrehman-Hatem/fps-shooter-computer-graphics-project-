"""Screen-space textured sprite rendering."""

import ctypes
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_BLEND,
    GL_CLAMP_TO_EDGE,
    GL_DEPTH_TEST,
    GL_FLOAT,
    GL_LINEAR,
    GL_RGBA,
    GL_RGBA8,
    GL_ONE_MINUS_SRC_ALPHA,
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

from src.game.shader import Shader


@dataclass(frozen=True)
class SpriteTexture:
    texture_id: int
    width: int
    height: int


class SpriteRenderer:
    """Draw textured quads using top-left-origin window pixel coordinates."""

    def __init__(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = max(screen_width, 1)
        self.screen_height = max(screen_height, 1)
        self.shader = Shader(
            "assets/shaders/sprite.vert",
            "assets/shaders/sprite.frag",
        )

        # Each vertex stores a 2D position and its corresponding texture UV.
        vertices = np.array([
            0.0, 0.0, 0.0, 0.0,
            1.0, 0.0, 1.0, 0.0,
            1.0, 1.0, 1.0, 1.0,
            0.0, 0.0, 0.0, 0.0,
            1.0, 1.0, 1.0, 1.0,
            0.0, 1.0, 0.0, 1.0,
        ], dtype=np.float32)

        self.vao = glGenVertexArrays(1)
        self.vbo = glGenBuffers(1)
        glBindVertexArray(self.vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL_STATIC_DRAW)
        glVertexAttribPointer(
            0,
            2,
            GL_FLOAT,
            False,
            4 * 4,
            ctypes.c_void_p(0),
        )
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(
            1,
            2,
            GL_FLOAT,
            False,
            4 * 4,
            ctypes.c_void_p(2 * 4),
        )
        glEnableVertexAttribArray(1)

    def load_texture(self, path: Path) -> SpriteTexture:
        with Image.open(path) as image:
            rgba_image = image.convert("RGBA")
            width, height = rgba_image.size
            pixels = np.array(rgba_image, dtype=np.uint8)

        texture_id = glGenTextures(1)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, texture_id)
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
        return SpriteTexture(texture_id, width, height)

    def resize(self, width: int, height: int) -> None:
        self.screen_width = max(width, 1)
        self.screen_height = max(height, 1)

    def draw_sprite(
        self,
        texture: SpriteTexture,
        x: float,
        y: float,
        width: float,
        height: float,
    ) -> None:
        if width <= 0.0 or height <= 0.0:
            raise ValueError("Sprite width and height must be positive")

        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

        self.shader.use()
        self.shader.set_vec2("uScreenSize", self.screen_width, self.screen_height)
        self.shader.set_vec2("uPosition", x, y)
        self.shader.set_vec2("uSize", width, height)
        self.shader.set_int("uTexture", 0)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, texture.texture_id)
        glBindVertexArray(self.vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)

        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)
