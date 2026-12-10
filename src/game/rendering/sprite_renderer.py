"""Screen-space textured sprite rendering."""

import ctypes
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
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

from src.game.rendering.shader import Shader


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
            return self._upload_texture(image)

    def load_solid_texture(
        self,
        color: tuple[int, int, int, int] = (255, 255, 255, 255),
    ) -> SpriteTexture:
        """Create a 1x1 texture used for tinted screen-space rectangles."""
        return self._upload_texture(Image.new("RGBA", (1, 1), color))

    _FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}

    @classmethod
    def _load_font(cls, size: int, display: bool = False):
        """Load a bold industrial/condensed TrueType font with safe fallbacks."""
        style_key = "display" if display else "ui"
        cache_key = (style_key, size)
        cached = cls._FONT_CACHE.get(cache_key)
        if cached is not None:
            return cached

        candidates = (
            (
                "assets/fonts/display.ttf",
                "C:/Windows/Fonts/impact.ttf",
                "C:/Windows/Fonts/ariblk.ttf",
                "C:/Windows/Fonts/bahnschrift.ttf",
                "C:/Windows/Fonts/arialbd.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "impact.ttf",
                "bahnschrift.ttf",
                "arialbd.ttf",
                "DejaVuSans-Bold.ttf",
            )
            if display
            else (
                "assets/fonts/ui.ttf",
                "C:/Windows/Fonts/bahnschrift.ttf",
                "C:/Windows/Fonts/consolab.ttf",
                "C:/Windows/Fonts/arialbd.ttf",
                "C:/Windows/Fonts/impact.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "bahnschrift.ttf",
                "consolab.ttf",
                "arialbd.ttf",
                "DejaVuSans-Bold.ttf",
            )
        )
        font = None
        for font_path in candidates:
            try:
                font = ImageFont.truetype(font_path, size=size)
                break
            except OSError:
                continue
        if font is None:
            font = ImageFont.load_default(size=size)
        cls._FONT_CACHE[cache_key] = font
        return font

    def load_text_texture(
        self,
        text: str,
        size: int,
        color: tuple[int, int, int, int] = (255, 255, 255, 255),
        stroke_color: tuple[int, int, int, int] | None = None,
        stroke_width: int = 0,
    ) -> SpriteTexture:
        """Render a crisp UI string with bold industrial typography and drop shadow."""
        font = self._load_font(size, display=(size >= 40))
        stroke = stroke_width if stroke_color is not None else 0
        shadow_offset = max(2, int(round(size * 0.06))) if stroke > 0 else 0
        probe = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        probe_draw = ImageDraw.Draw(probe)
        left, top, right, bottom = probe_draw.textbbox(
            (0, 0),
            text,
            font=font,
            stroke_width=stroke,
        )
        width = max(1, right - left + stroke * 2 + shadow_offset)
        height = max(1, bottom - top + stroke * 2 + shadow_offset)
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        if shadow_offset > 0:
            draw.text(
                (stroke - left + shadow_offset, stroke - top + shadow_offset),
                text,
                font=font,
                fill=(8, 6, 8, 225),
                stroke_width=stroke,
                stroke_fill=(8, 6, 8, 225),
            )
        draw.text(
            (stroke - left, stroke - top),
            text,
            font=font,
            fill=color,
            stroke_width=stroke,
            stroke_fill=stroke_color,
        )
        return self._upload_texture(image)

    def _upload_texture(self, image: Image.Image) -> SpriteTexture:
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
        tint: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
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
        self.shader.set_vec4("uTint", *tint)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, texture.texture_id)
        glBindVertexArray(self.vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)

        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)

    def draw_rect(
        self,
        solid: SpriteTexture,
        x: float,
        y: float,
        width: float,
        height: float,
        color: tuple[float, float, float, float],
    ) -> None:
        """Draw a solid screen-space rectangle with per-draw color/alpha."""
        self.draw_sprite(solid, x, y, width, height, tint=color)
