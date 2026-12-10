"""
Visual Feedback Systems for 6Shooter
- Screen shake (trauma-based)
- Hit markers (cross/X/skull)
- Blood decals (projective wall/floor splatters, instanced) & 3D flying blood droplets
"""

import ctypes
import math
import random
from dataclasses import dataclass
from typing import List, Tuple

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

from src.game.rendering.sprite_renderer import SpriteRenderer, SpriteTexture


# ============================================================
# 1. SCREEN SHAKE MANAGER (Trauma-based)
# ============================================================

class ScreenShakeManager:
    """
    Trauma-based screen shake.
    trauma: 0.0 to 1.0, decays over time.
    shake_offset = trauma^2 * max_offset * noise(time)
    """
    def __init__(self, max_offset: float = 0.14, max_rotation: float = 0.028):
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

    def resize(self, width: int, height: int) -> None:
        self.screen_width = max(width, 1)
        self.screen_height = max(height, 1)

    def update(self, dt: float):
        for m in self.markers:
            m.timer -= dt
        self.markers = [m for m in self.markers if m.timer > 0]

    def draw(self):
        """Draw all active hit markers at center screen."""
        if not self.markers:
            return

        # The sprite renderer owns the live window size; read it every frame so
        # markers stay centred after a resize even if resize() was missed.
        width = getattr(
            self.sprite_renderer,
            "screen_width",
            self.screen_width,
        )
        height = getattr(
            self.sprite_renderer,
            "screen_height",
            self.screen_height,
        )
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

            sx, sy = m.screen_pos if m.screen_pos is not None else (0.5, 0.5)
            cx = width * float(sx)
            cy = height * float(sy)
            x = cx - size * 0.5
            y = cy - size * 0.5
            self.sprite_renderer.draw_sprite(tex, x, y, size, size, tint=color)


# ============================================================
# 3. BLOOD DECAL & FLYING DROPLET SYSTEM
# ============================================================

@dataclass
class BloodDecal:
    position: glm.vec3
    normal: glm.vec3
    rotation: float
    scale: float
    life: float
    max_life: float = 25.0
    color: Tuple[float, float, float] = (0.82, 0.04, 0.03)

    @property
    def alpha(self) -> float:
        return max(0.0, min(1.0, self.life / self.max_life))


@dataclass
class BloodDroplet:
    position: glm.vec3
    velocity: glm.vec3
    scale: float
    life: float
    color: Tuple[float, float, float]
    floor_y: float = 0.015


class BloodDecalSystem:
    """
    Brutalist blood splatter & 3D ballistic droplet system.
    - Body hits spawn deep arterial crimson droplets & floor/wall stains.
    - Headshots spawn high-velocity crimson-gold fountain sprays & wide pools.
    """
    MAX_DECALS = 260
    MAX_DROPLETS = 240

    def __init__(self):
        self.decals: List[BloodDecal] = []
        self.droplets: List[BloodDroplet] = []
        self.vao = 0
        self.vbo = 0
        self.instance_vbo = 0
        self.shader = 0
        self._init_resources()

    def _init_resources(self):
        from OpenGL.GL import (
            glGenVertexArrays, glGenBuffers, glBindVertexArray,
            glBindBuffer, glBufferData, glVertexAttribPointer,
            glEnableVertexAttribArray, GL_ARRAY_BUFFER,
            GL_STATIC_DRAW, GL_FLOAT, GL_FALSE, GL_DYNAMIC_DRAW,
        )
        from src.game.rendering.shader import Shader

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

        # Instance buffer for decal + droplet transforms (mat4 + color)
        self.instance_vbo = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self.instance_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            (self.MAX_DECALS + self.MAX_DROPLETS) * 80,
            None,
            GL_DYNAMIC_DRAW,
        )
        for i in range(4):
            glVertexAttribPointer(2 + i, 4, GL_FLOAT, GL_FALSE, 80, ctypes.c_void_p(i * 16))
            glEnableVertexAttribArray(2 + i)
        glVertexAttribPointer(6, 4, GL_FLOAT, GL_FALSE, 80, ctypes.c_void_p(64))
        glEnableVertexAttribArray(6)
        for attribute in range(2, 7):
            glVertexAttribDivisor(attribute, 1)

        self.shader = Shader(
            "assets/shaders/blood_decal.vert",
            "assets/shaders/blood_decal.frag",
        )

    def add_decal(
        self,
        position: glm.vec3,
        normal: glm.vec3,
        decal_type: str = "blood",
        scale_override: float | None = None,
    ):
        if len(self.decals) >= self.MAX_DECALS:
            self.decals.pop(0)

        surface_normal = glm.vec3(normal)
        if glm.length(surface_normal) > 1e-6:
            surface_normal = glm.normalize(surface_normal)
            surface_position = glm.vec3(position) + surface_normal * 0.015
        else:
            surface_normal = glm.vec3(0.0, 1.0, 0.0)
            surface_position = glm.vec3(position)

        if decal_type == "headshot":
            color = (1.0, 0.18, 0.05)  # Bright arterial crimson-gold burst
            scale = scale_override if scale_override is not None else random.uniform(0.70, 1.15)
        elif decal_type == "kill":
            color = (0.88, 0.04, 0.03)
            scale = scale_override if scale_override is not None else random.uniform(0.60, 0.95)
        else:
            color = (0.78, 0.03, 0.03)
            scale = scale_override if scale_override is not None else random.uniform(0.38, 0.65)

        decal = BloodDecal(
            position=surface_position,
            normal=surface_normal,
            rotation=random.uniform(0, 2 * math.pi),
            scale=scale,
            life=35.0,
            color=color,
        )
        self.decals.append(decal)

    def add_burst(
        self,
        position: glm.vec3,
        spray_dir: glm.vec3,
        hit_type: str = "body",
        floor_y: float = 0.015,
    ) -> None:
        """Spawn ballistic 3D blood droplets + immediate floor pool beneath hit."""
        base_dir = glm.vec3(spray_dir)
        if glm.length(base_dir) > 1e-6:
            base_dir = glm.normalize(base_dir)
        else:
            base_dir = glm.vec3(0.0, 0.5, 1.0)

        if hit_type == "headshot":
            count = 28
            color = (1.0, 0.14, 0.04)
            speed_min, speed_max = 3.8, 9.2
            up_boost = (3.0, 6.8)
            drop_scale = (0.17, 0.34)
            # Massive headshot primary blood pool + organic satellite pools
            self.add_decal(
                glm.vec3(position.x, floor_y, position.z),
                glm.vec3(0.0, 1.0, 0.0),
                decal_type="headshot",
                scale_override=random.uniform(2.05, 2.75),
            )
            for _ in range(3):
                ox = random.uniform(-0.85, 0.85)
                oz = random.uniform(-0.85, 0.85)
                self.add_decal(
                    glm.vec3(position.x + ox, floor_y, position.z + oz),
                    glm.vec3(0.0, 1.0, 0.0),
                    decal_type="kill",
                    scale_override=random.uniform(1.05, 1.65),
                )
        elif hit_type == "kill":
            count = 22
            color = (0.90, 0.03, 0.025)
            speed_min, speed_max = 2.8, 7.2
            up_boost = (1.8, 4.8)
            drop_scale = (0.15, 0.30)
            # Large multi-lobe crimson death pool spreading beneath dead enemy
            self.add_decal(
                glm.vec3(position.x, floor_y, position.z),
                glm.vec3(0.0, 1.0, 0.0),
                decal_type="kill",
                scale_override=random.uniform(1.80, 2.40),
            )
            for _ in range(2):
                ox = random.uniform(-0.70, 0.70)
                oz = random.uniform(-0.70, 0.70)
                self.add_decal(
                    glm.vec3(position.x + ox, floor_y, position.z + oz),
                    glm.vec3(0.0, 1.0, 0.0),
                    decal_type="kill",
                    scale_override=random.uniform(0.95, 1.50),
                )
        else:
            count = 12
            color = (0.82, 0.03, 0.025)
            speed_min, speed_max = 2.0, 5.4
            up_boost = (1.0, 3.2)
            drop_scale = (0.12, 0.24)
            self.add_decal(
                glm.vec3(position.x, floor_y, position.z),
                glm.vec3(0.0, 1.0, 0.0),
                decal_type="blood",
                scale_override=random.uniform(0.60, 0.95),
            )

        for _ in range(count):
            if len(self.droplets) >= self.MAX_DROPLETS:
                self.droplets.pop(0)
            jitter = glm.vec3(
                random.uniform(-0.85, 0.85),
                random.uniform(-0.25, 0.65),
                random.uniform(-0.85, 0.85),
            )
            vel_dir = glm.normalize(base_dir * 0.65 + jitter)
            speed = random.uniform(speed_min, speed_max)
            vel = vel_dir * speed + glm.vec3(0.0, random.uniform(*up_boost), 0.0)
            self.droplets.append(
                BloodDroplet(
                    position=glm.vec3(position),
                    velocity=vel,
                    scale=random.uniform(*drop_scale),
                    life=random.uniform(0.45, 0.85),
                    color=color,
                    floor_y=floor_y,
                )
            )

    def update(self, dt: float):
        for d in self.decals:
            d.life -= dt
        self.decals = [d for d in self.decals if d.life > 0]

        remaining_droplets: List[BloodDroplet] = []
        for p in self.droplets:
            p.life -= dt
            if p.life <= 0.0:
                continue
            p.velocity.y -= 18.0 * dt
            p.position += p.velocity * dt
            if p.position.y <= p.floor_y:
                # Stamp a floor splatter where the droplet lands!
                decal_kind = "headshot" if p.color[1] > 0.10 else "blood"
                self.add_decal(
                    glm.vec3(p.position.x, p.floor_y, p.position.z),
                    glm.vec3(0.0, 1.0, 0.0),
                    decal_type=decal_kind,
                    scale_override=p.scale * random.uniform(2.8, 4.2),
                )
                continue
            remaining_droplets.append(p)
        self.droplets = remaining_droplets

    def draw(self, view: glm.mat4, proj: glm.mat4):
        if not self.decals and not self.droplets:
            return

        instance_data = []
        for d in self.decals:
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

            alpha = d.alpha
            r, g, b = d.color
            instance_data.extend([
                m[0][0], m[0][1], m[0][2], m[0][3],
                m[1][0], m[1][1], m[1][2], m[1][3],
                m[2][0], m[2][1], m[2][2], m[2][3],
                m[3][0], m[3][1], m[3][2], m[3][3],
                r, g, b, alpha,
            ])

        # Billboard flying 3D blood droplets toward the camera
        if self.droplets:
            cam_right = glm.vec3(view[0][0], view[1][0], view[2][0])
            cam_up = glm.vec3(view[0][1], view[1][1], view[2][1])
            cam_fwd = glm.normalize(glm.cross(cam_right, cam_up))
            billboard_rot = glm.mat4(1.0)
            billboard_rot[0] = glm.vec4(cam_right, 0.0)
            billboard_rot[1] = glm.vec4(cam_up, 0.0)
            billboard_rot[2] = glm.vec4(cam_fwd, 0.0)
            billboard_rot[3] = glm.vec4(0.0, 0.0, 0.0, 1.0)

            for p in self.droplets:
                m = glm.translate(glm.mat4(1.0), p.position)
                m = m * billboard_rot
                m = glm.scale(m, glm.vec3(p.scale))
                r, g, b = p.color
                alpha = min(1.0, p.life * 2.5)
                instance_data.extend([
                    m[0][0], m[0][1], m[0][2], m[0][3],
                    m[1][0], m[1][1], m[1][2], m[1][3],
                    m[2][0], m[2][1], m[2][2], m[2][3],
                    m[3][0], m[3][1], m[3][2], m[3][3],
                    r, g, b, alpha,
                ])

        total_instances = len(self.decals) + len(self.droplets)
        if total_instances == 0:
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
        glDrawArraysInstanced(GL_TRIANGLES, 0, 6, total_instances)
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

    def on_hit(
        self,
        hit_type: str,
        position: glm.vec3,
        normal: glm.vec3,
        screen_pos: Tuple[float, float] = (0.5, 0.5),
        wall_hit: Tuple[glm.vec3, glm.vec3] | None = None,
    ):
        """Call when player hits an enemy: triggers hitmarker, ballistic blood spray, and floor/wall splatters."""
        if not self._enabled:
            return
        if hit_type == "body":
            self.hit_markers.add_hit("body", screen_pos)
            self.blood_decals.add_burst(position, -normal, hit_type="body")
            self.shake.add_trauma(0.08)
        elif hit_type == "headshot":
            self.hit_markers.add_hit("headshot", screen_pos)
            self.blood_decals.add_burst(position, -normal, hit_type="headshot")
            self.shake.add_trauma(0.24)
        elif hit_type == "kill":
            self.hit_markers.add_hit("kill", screen_pos)
            self.blood_decals.add_burst(position, -normal, hit_type="kill")
            self.shake.add_trauma(0.16)

        if wall_hit is not None:
            w_pos, w_normal = wall_hit
            decal_kind = "headshot" if hit_type == "headshot" else ("kill" if hit_type == "kill" else "blood")
            self.blood_decals.add_decal(w_pos, w_normal, decal_kind)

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

    def resize(self, width: int, height: int) -> None:
        """Keep screen-space feedback in sync with the window size."""
        self.hit_markers.resize(width, height)

    def reset(self) -> None:
        """Clear transient effects when a level starts or restarts."""
        self.shake.trauma = 0.0
        self.shake.time = 0.0
        self.hit_markers.markers.clear()
        self.blood_decals.decals.clear()
        self.blood_decals.droplets.clear()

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