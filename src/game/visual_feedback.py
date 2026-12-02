"""
Visual Feedback Systems for 6Shooter
- Screen shake (trauma-based)
- Hit markers (cross/X/skull)
- Blood decals (projective, instanced)
"""

import ctypes
import math
import random
from dataclasses import dataclass
from typing import Deque, List, Tuple

import numpy as np
import glm
from OpenGL.GL import (
    GL_ARRAY_BUFFER, GL_BLEND, GL_DYNAMIC_DRAW, GL_FLOAT,
    GL_ONE_MINUS_SRC_ALPHA, GL_SRC_ALPHA, GL_STATIC_DRAW,
    GL_TEXTURE_2D, GL_TRIANGLES, GL_DEPTH_TEST,
    GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER,
    GL_CLAMP_TO_EDGE, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T,
    GL_RGBA, GL_RGBA8, GL_UNSIGNED_BYTE,
    glBindBuffer, glBindVertexArray, glBufferData, glClear,
    glDisable, glDrawArrays, glEnable, glGenBuffers,
    glGenVertexArrays, glVertexAttribPointer, glGenTextures,
    glBindTexture, glTexParameteri, glTexImage2D,
    glDrawArraysInstanced, glBlendFunc, glDepthMask,
    glVertexAttribDivisor,
)

from src.game.sprite_renderer import SpriteRenderer, SpriteTexture


# ============================================================
# 1. SCREEN SHAKE MANAGER (Trauma-based)
# ============================================================

class ScreenShakeManager:
    """
    Trauma-based screen shake.
    trauma: 0.0 to 1.0, decays over time.
    shake_offset = trauma^2 * max_offset * noise(time)
    """
    def __init__(self, max_offset: float = 0.12, max_rotation: float = 0.025):
        self.trauma = 0.0
        self.trauma_decay = 3.5  # per second
        self.max_offset = max_offset
        self.max_rotation = max_rotation
        self.time = 0.0
        self.seed = random.random() * 1000

    def add_trauma(self, amount: float):
        """Add trauma (0.0 to 1.0). Clamped."""
        self.trauma = min(1.0, self.trauma + amount)

    def update(self, dt: float):
        self.time += dt
        self.trauma = max(0.0, self.trauma - self.trauma_decay * dt)

    def get_shake_offset(self) -> glm.vec3:
        """Get camera position offset from shake."""
        if self.trauma <= 0.0:
            return glm.vec3(0.0)
        t = self.trauma ** 2  # Quadratic falloff
        x = self._noise(self.time * 18.0 + self.seed) * self.max_offset * t
        y = self._noise(self.time * 14.0 + self.seed + 100) * self.max_offset * t
        return glm.vec3(x, y, 0.0)

    def get_shake_rotation(self) -> float:
        """Get camera rotation offset from shake (radians)."""
        if self.trauma <= 0.0:
            return 0.0
        t = self.trauma ** 2
        return self._noise(self.time * 10.0 + self.seed + 500) * self.max_rotation * t

    def _noise(self, x: float) -> float:
        """Simple 1D value noise."""
        x = x * 0.01
        n = int(x)
        f = x - n
        f = f * f * (3.0 - 2.0 * f)  # Smoothstep
        a = self._hash(n)
        b = self._hash(n + 1)
        return a + (b - a) * f

    def _hash(self, n: int) -> float:
        n = (n ^ (n >> 16)) * 0x45d9f3b
        n = (n ^ (n >> 16)) * 0x45d9f3b
        n = n ^ (n >> 16)
        return (n & 0xFFFF) / 65535.0 * 2.0 - 1.0


# ============================================================
# 2. HIT MARKER SYSTEM
# ============================================================

@dataclass
class HitMarker:
    marker_type: str  # "body", "headshot", "kill"
    timer: float
    duration: float = 0.3
    screen_pos: Tuple[float, float] = (0.5, 0.5)

    @property
    def progress(self) -> float:
        return 1.0 - self.timer / self.duration


class HitMarkerSystem:
    """Manages hit markers: cross (body), X (headshot), skull (kill)."""
    def __init__(self, sprite_renderer: SpriteRenderer, screen_width: int, screen_height: int):
        self.sprite_renderer = sprite_renderer
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.markers: List[HitMarker] = []
        self.body_tex = None
        self.headshot_tex = None
        self.kill_tex = None
        self._create_marker_textures()

    def _create_marker_textures(self):
        """Create hit marker textures programmatically."""
        from PIL import Image, ImageDraw
        import numpy as np
        from OpenGL.GL import (
            GL_TEXTURE_2D, GL_RGBA, GL_RGBA8, GL_LINEAR,
            GL_CLAMP_TO_EDGE, GL_UNSIGNED_BYTE,
            glGenTextures, glBindTexture, glTexParameteri, glTexImage2D,
        )

        def make_texture(draw_fn) -> SpriteTexture:
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw_fn(draw)
            pixels = np.array(img.convert("RGBA"), dtype=np.uint8)
            tex = glGenTextures(1)
            glBindTexture(GL_TEXTURE_2D, tex)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 64, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels.tobytes())
            return SpriteTexture(texture_id=tex, width=64, height=64)

        # Body hit: simple cross
        self.body_tex = make_texture(lambda d: (
            d.line([(16, 8), (16, 56)], fill=(255, 255, 255, 255), width=4),
            d.line([(8, 32), (56, 32)], fill=(255, 255, 255, 255), width=4)
        ))

        # Headshot: X
        self.headshot_tex = make_texture(lambda d: (
            d.line([(12, 12), (52, 52)], fill=(255, 64, 64, 255), width=5),
            d.line([(52, 12), (12, 52)], fill=(255, 64, 64, 255), width=5)
        ))

        # Kill: skull (simplified)
        self.kill_tex = make_texture(lambda d: (
            d.ellipse([16, 10, 48, 42], outline=(255, 220, 180, 255), width=3),
            d.rectangle([22, 28, 42, 34], fill=(0, 0, 0, 255)),
            d.rectangle([20, 18, 24, 24], fill=(0, 0, 0, 255)),
            d.rectangle([40, 18, 44, 24], fill=(0, 0, 0, 255)),
            d.rectangle([22, 36, 42, 38], fill=(0, 0, 0, 255)),
        ))

    def add_hit(self, marker_type: str, screen_pos: Tuple[float, float] = (0.5, 0.5)):
        """Add a hit marker at screen position (0-1 normalized)."""
        duration = 0.4 if marker_type == "kill" else 0.25
        self.markers.append(HitMarker(marker_type, duration, duration, screen_pos))

    def update(self, dt: float):
        for m in self.markers:
            m.timer -= dt
        self.markers = [m for m in self.markers if m.timer > 0]

    def draw(self):
        """Draw all active hit markers at center screen."""
        if not self.markers:
            return

        cx = self.screen_width * 0.5
        cy = self.screen_height * 0.5
        base_size = 52

        for m in self.markers:
            alpha = max(0.0, min(1.0, m.timer / m.duration * 2.5))
            scale = 1.0 + (1.0 - m.progress) * 0.4

            if m.marker_type == "body":
                tex = self.body_tex
                color = (1.0, 1.0, 1.0, alpha)
                size = 48 * scale
            elif m.marker_type == "headshot":
                tex = self.headshot_tex
                color = (1.0, 0.25, 0.25, alpha)
                size = 56 * scale
            else:  # kill
                tex = self.kill_tex
                color = (1.0, 0.85, 0.2, alpha)
                size = 64 * scale

            x = cx - size * 0.5
            y = cy - size * 0.5
            self.sprite_renderer.draw_sprite(tex, x, y, size, size, tint=color)


# ============================================================
# 3. BLOOD DECAL SYSTEM (Simple Projective)
# ============================================================

@dataclass
class BloodDecal:
    position: glm.vec3
    normal: glm.vec3
    rotation: float
    scale: float
    life: float
    max_life: float = 25.0

    @property
    def alpha(self) -> float:
        return max(0.0, min(1.0, self.life / self.max_life))


class BloodDecalSystem:
    """
    Simple blood decal system - creates small quads at hit position
    oriented to surface normal. Fades over time.
    """
    MAX_DECALS = 128

    def __init__(self):
        self.decals: List[BloodDecal] = []
        self.vao = 0
        self.vbo = 0
        self.instance_vbo = 0
        self.shader = 0
        self._init_resources()

    def _init_resources(self):
        from OpenGL.GL import (
            glCreateProgram, glCreateShader, glShaderSource,
            glCompileShader, glAttachShader, glLinkProgram,
            glGetProgramiv, glGetShaderiv, glGetShaderInfoLog,
            glGetProgramInfoLog, glDeleteShader, glUseProgram,
            glGenVertexArrays, glGenBuffers, glBindVertexArray,
            glBindBuffer, glBufferData, glVertexAttribPointer,
            glEnableVertexAttribArray, GL_VERTEX_SHADER, GL_FRAGMENT_SHADER,
            GL_LINK_STATUS, GL_COMPILE_STATUS, GL_ARRAY_BUFFER,
            GL_STATIC_DRAW, GL_FLOAT, GL_FALSE, GL_DYNAMIC_DRAW,
        )
        from src.game.shader import Shader

        # Simple quad for decal
        vertices = np.array([
            -0.5, -0.5, 0.0, 0.0, 0.0,
             0.5, -0.5, 0.0, 1.0, 0.0,
             0.5,  0.5, 0.0, 1.0, 1.0,
            -0.5, -0.5, 0.0, 0.0, 0.0,
             0.5,  0.5, 0.0, 1.0, 1.0,
            -0.5,  0.5, 0.0, 0.0, 1.0,
        ], dtype=np.float32)

        self.vao = glGenVertexArrays(1)
        self.vbo = glGenBuffers(1)
        glBindVertexArray(self.vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL_STATIC_DRAW)
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 20, ctypes.c_void_p(0))
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 20, ctypes.c_void_p(12))
        glEnableVertexAttribArray(1)

        # Instance buffer for decal transforms (mat4 + color)
        self.instance_vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self.instance_vbo)
        glBufferData(GL_ARRAY_BUFFER, 128 * 80, None, GL_DYNAMIC_DRAW)
        # mat4 = 4 vec4s (attr 2,3,4,5)
        for i in range(4):
            glVertexAttribPointer(2 + i, 4, GL_FLOAT, GL_FALSE, 80, ctypes.c_void_p(i * 16))
            glEnableVertexAttribArray(2 + i)
        # color (attr 6)
        glVertexAttribPointer(6, 4, GL_FLOAT, GL_FALSE, 80, ctypes.c_void_p(64))
        glEnableVertexAttribArray(6)
        for attribute in range(2, 7):
            glVertexAttribDivisor(attribute, 1)

        # Shader
        self.shader = Shader(
            "assets/shaders/blood_decal.vert",
            "assets/shaders/blood_decal.frag",
        )

    def add_decal(self, position: glm.vec3, normal: glm.vec3, decal_type: str = "blood"):
        if len(self.decals) >= self.MAX_DECALS:
            self.decals.pop(0)

        surface_normal = glm.vec3(normal)
        if glm.length(surface_normal) > 1e-6:
            surface_normal = glm.normalize(surface_normal)
            surface_position = glm.vec3(position) + surface_normal * 0.01
        else:
            surface_normal = glm.vec3(0.0, 1.0, 0.0)
            surface_position = glm.vec3(position)

        decal = BloodDecal(
            position=surface_position,
            normal=surface_normal,
            rotation=random.uniform(0, 2 * math.pi),
            scale=random.uniform(0.25, 0.45),
            life=20.0,
        )
        self.decals.append(decal)

    def update(self, dt: float):
        for d in self.decals:
            d.life -= dt
        self.decals = [d for d in self.decals if d.life > 0]

    def draw(self, view: glm.mat4, proj: glm.mat4):
        if not self.decals:
            return

        # Build instance data
        instance_data = []
        for d in self.decals:
            # Build a basis whose local +Z matches the surface normal.
            normal = glm.normalize(d.normal)
            reference = (
                glm.vec3(1.0, 0.0, 0.0)
                if abs(normal.y) > 0.99
                else glm.vec3(0.0, 1.0, 0.0)
            )
            right = glm.normalize(glm.cross(reference, normal))
            up = glm.normalize(glm.cross(normal, right))
            rotation = glm.mat4(1.0)
            rotation[0] = glm.vec4(right, 0.0)
            rotation[1] = glm.vec4(up, 0.0)
            rotation[2] = glm.vec4(normal, 0.0)
            rotation[3] = glm.vec4(0.0, 0.0, 0.0, 1.0)

            m = glm.translate(glm.mat4(1.0), d.position)
            m = m * rotation
            m = glm.rotate(m, d.rotation, glm.vec3(0.0, 0.0, 1.0))
            m = glm.scale(m, glm.vec3(d.scale))

            # Color: red with alpha based on life
            alpha = d.alpha
            color = (1.0, 0.15, 0.1, alpha)  # Dark red blood

            # Each attribute is one column of the column-major matrix.
            instance_data.extend([
                m[0][0], m[0][1], m[0][2], m[0][3],
                m[1][0], m[1][1], m[1][2], m[1][3],
                m[2][0], m[2][1], m[2][2], m[2][3],
                m[3][0], m[3][1], m[3][2], m[3][3],
                color[0], color[1], color[2], color[3],
            ])

        if not instance_data:
            return

        data = np.array(instance_data, dtype=np.float32)
        glBindBuffer(GL_ARRAY_BUFFER, self.instance_vbo)
        glBufferData(GL_ARRAY_BUFFER, data.nbytes, data, GL_DYNAMIC_DRAW)

        self.shader.use()
        self.shader.set_mat4("uView", view)
        self.shader.set_mat4("uProj", proj)

        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glDepthMask(False)
        glBindVertexArray(self.vao)
        glDrawArraysInstanced(GL_TRIANGLES, 0, 6, len(self.decals))
        glBindVertexArray(0)
        glDepthMask(True)
        glDisable(GL_BLEND)


# ============================================================
# 4. MAIN VISUAL FEEDBACK SYSTEM
# ============================================================

class VisualFeedbackSystem:
    """Single entry point for all visual feedback."""

    def __init__(self, sprite_renderer: SpriteRenderer, screen_width: int, screen_height: int):
        self.shake = ScreenShakeManager()
        self.hit_markers = HitMarkerSystem(sprite_renderer, screen_width, screen_height)
        self.blood_decals = BloodDecalSystem()
        self._enabled = True

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool):
        self._enabled = value

    def on_hit(self, hit_type: str, position: glm.vec3, normal: glm.vec3, screen_pos: Tuple[float, float] = (0.5, 0.5)):
        """Call when player hits something."""
        if not self._enabled:
            return
        if hit_type == "body":
            self.hit_markers.add_hit("body", screen_pos)
            self.blood_decals.add_decal(position, normal, "blood")
        elif hit_type == "headshot":
            self.hit_markers.add_hit("headshot", screen_pos)
            self.blood_decals.add_decal(position, normal, "blood")
        elif hit_type == "kill":
            self.hit_markers.add_hit("kill", screen_pos)

    def on_damage_taken(self):
        """Call when player takes damage."""
        if self._enabled:
            self.shake.add_trauma(0.35)

    def on_kill(self):
        """Call when player kills enemy."""
        if self._enabled:
            self.shake.add_trauma(0.15)

    def update(self, dt: float):
        if not self._enabled:
            return
        self.shake.update(dt)
        self.hit_markers.update(dt)
        self.blood_decals.update(dt)

    def reset(self) -> None:
        """Clear transient effects when a level starts or restarts."""
        self.shake.trauma = 0.0
        self.shake.time = 0.0
        self.hit_markers.markers.clear()
        self.blood_decals.decals.clear()

    def get_shake_offset(self) -> glm.vec3:
        return self.shake.get_shake_offset()

    def get_shake_rotation(self) -> float:
        return self.shake.get_shake_rotation()

    def draw_hit_markers(self):
        if self._enabled:
            self.hit_markers.draw()

    def draw_blood_decals(self, view: glm.mat4, proj: glm.mat4):
        if self._enabled:
            self.blood_decals.draw(view, proj)