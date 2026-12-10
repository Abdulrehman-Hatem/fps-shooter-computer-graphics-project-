"""One-time ammo and health pickups placed by level markers.

Renders articulated 3D rotating assemblies (Revolver Speedloader Cylinder for
AmmoBox and Glowing Crimson Bio-Vial Cross for HealthPickup) using the shared
world shader and unit CubeMesh.
"""

import math

import glm

from src.game.entities.player import Player
from src.game.rendering.shader import Shader


class Pickup:
    """A floating one-time pickup that refills ammo or restores health."""

    kind = "pickup"
    model_key = ""
    color = glm.vec3(1.0, 1.0, 1.0)
    pickup_radius = 0.9
    vertical_tolerance = 1.6

    def __init__(self, position: glm.vec3) -> None:
        self.position = glm.vec3(position)
        self.collected = False

    def _can_collect(self, player: Player) -> bool:
        horizontal = glm.vec3(
            player.position.x - self.position.x,
            0.0,
            player.position.z - self.position.z,
        )
        return (
            glm.length(horizontal) <= self.pickup_radius
            and abs(player.position.y - self.position.y)
            <= self.vertical_tolerance
        )

    def apply(self, player: Player) -> bool:
        """Apply the pickup effect. Return False if it would be wasted."""
        raise NotImplementedError

    def update(self, player: Player) -> bool:
        """Collect the pickup when the player touches it."""
        if self.collected or player.is_dead:
            return False
        if not self._can_collect(player):
            return False
        if not self.apply(player):
            return False
        self.collected = True
        return True

    def _draw_part(
        self,
        shader: Shader,
        cube,
        root_model: glm.mat4,
        offset: tuple[float, float, float],
        scale: tuple[float, float, float],
        color: tuple[float, float, float],
        emissive: float = 0.0,
        rot_angle: float = 0.0,
        rot_axis: tuple[float, float, float] = (0.0, 1.0, 0.0),
    ) -> None:
        m = glm.translate(root_model, glm.vec3(*offset))
        if abs(rot_angle) > 1e-5:
            m = glm.rotate(m, rot_angle, glm.vec3(*rot_axis))
        m = glm.scale(m, glm.vec3(*scale))
        shader.set_mat4("uModel", m)
        shader.set_vec3("uObjectColor", *color)
        shader.set_float("uEmissiveStrength", emissive)
        cube.draw()

    def draw_model(
        self,
        renderer,
        view,
        projection,
        camera_position,
        point_lights,
        style,
        time: float,
    ) -> None:
        """Draw the imported PSX mesh for this pickup, if one is available."""
        if self.collected or not self.model_key:
            return
        bob = math.sin(time * 2.8 + self.position.x) * 0.11
        root = glm.translate(
            glm.mat4(1.0),
            self.position + glm.vec3(0.0, 0.35 + bob, 0.0),
        )
        root = glm.rotate(root, time * 1.85, glm.vec3(0.0, 1.0, 0.0))
        root = glm.rotate(
            root,
            0.22 * math.sin(time * 1.9),
            glm.vec3(1.0, 0.0, 0.2),
        )
        emissive = 0.55 if self.kind == "health" else 0.20
        renderer.draw(
            self.model_key,
            root,
            view,
            projection,
            camera_position,
            point_lights,
            style,
            emissive,
        )

    def draw(self, shader: Shader, cube, time: float) -> None:
        """Draw a stylized 3D floating, rotating pickup assembly."""
        if self.collected:
            return
        bob = math.sin(time * 2.8 + self.position.x) * 0.11
        pulse = 0.5 + 0.5 * math.sin(time * 5.0 + self.position.z)
        root = glm.translate(
            glm.mat4(1.0),
            self.position + glm.vec3(0.0, 0.62 + bob, 0.0),
        )
        root = glm.rotate(root, time * 1.85, glm.vec3(0.0, 1.0, 0.0))
        root = glm.rotate(root, 0.22 * math.sin(time * 1.9), glm.vec3(1.0, 0.0, 0.2))

        if self.kind == "ammo":
            # 3D 6-Chamber Revolver Speedloader + 6 Gleaming Brass Cartridges
            # Central gunmetal speedloader hub & top twist knob
            self._draw_part(shader, cube, root, (0.0, -0.04, 0.0), (0.36, 0.16, 0.36), (0.22, 0.24, 0.28), 0.0)
            self._draw_part(shader, cube, root, (0.0, -0.04, 0.0), (0.36, 0.16, 0.36), (0.22, 0.24, 0.28), 0.0, math.pi * 0.25)
            self._draw_part(shader, cube, root, (0.0,  0.16, 0.0), (0.12, 0.18, 0.12), (0.38, 0.40, 0.44), 0.0)
            # 6 Brass Cartridges + glowing crimson-copper hollow-point tips arranged in a hex circle
            radius = 0.155
            for i in range(6):
                ang = i * (math.pi / 3.0)
                cx = math.cos(ang) * radius
                cz = math.sin(ang) * radius
                # Brass casing
                self._draw_part(
                    shader, cube, root,
                    (cx, 0.02, cz),
                    (0.085, 0.28, 0.085),
                    (0.95, 0.74, 0.24),
                    0.45 + 0.25 * pulse,
                    ang,
                )
                # Glowing crimson-copper warhead tip
                self._draw_part(
                    shader, cube, root,
                    (cx, 0.19, cz),
                    (0.062, 0.09, 0.062),
                    (1.0, 0.28, 0.10),
                    1.35 + 0.35 * pulse,
                    ang,
                )
            # Ground beacon ring beneath the speedloader
            self._draw_part(
                shader, cube, root,
                (0.0, -0.26, 0.0),
                (0.46, 0.03, 0.46),
                (1.0, 0.65, 0.18),
                1.15 * pulse,
                time * 2.5,
            )

        elif self.kind == "health":
            # 3D Brutalist Blood-Injector Vial & Sculpted Crimson Cross
            # Glowing crimson blood-core cross
            self._draw_part(
                shader, cube, root,
                (0.0, 0.0, 0.0),
                (0.16, 0.48, 0.16),
                (0.96, 0.10, 0.12),
                1.35 + 0.40 * pulse,
            )
            self._draw_part(
                shader, cube, root,
                (0.0, 0.0, 0.0),
                (0.48, 0.16, 0.16),
                (0.96, 0.10, 0.12),
                1.35 + 0.40 * pulse,
            )
            self._draw_part(
                shader, cube, root,
                (0.0, 0.0, 0.0),
                (0.16, 0.16, 0.48),
                (0.96, 0.10, 0.12),
                1.35 + 0.40 * pulse,
            )
            # Ivory-bone armored frame caps around the cross arms
            self._draw_part(
                shader, cube, root,
                (0.0, 0.0, 0.0),
                (0.22, 0.22, 0.22),
                (0.92, 0.88, 0.80),
                0.35,
                math.pi * 0.25,
            )
            # Two counter-rotating crimson vitality halo shards
            for sign in (-1.0, 1.0):
                ang = -time * 3.2 + (0.0 if sign > 0 else math.pi)
                ox = math.cos(ang) * 0.34
                oz = math.sin(ang) * 0.34
                self._draw_part(
                    shader, cube, root,
                    (ox, 0.05 * sign, oz),
                    (0.08, 0.14, 0.08),
                    (1.0, 0.22, 0.25),
                    1.55,
                    ang,
                )
        else:
            self._draw_part(
                shader, cube, root,
                (0.0, 0.0, 0.0),
                (0.45, 0.45, 0.45),
                (self.color.x, self.color.y, self.color.z),
                0.0,
            )

        shader.set_float("uEmissiveStrength", 0.0)


class AmmoBox(Pickup):
    """Refills all six chambers once."""

    kind = "ammo"
    model_key = "ammo"
    color = glm.vec3(0.92, 0.92, 0.86)

    def apply(self, player: Player) -> bool:
        weapon = player.weapons[player.active_weapon_index]
        if weapon.current_ammo >= weapon.max_ammo:
            return False
        weapon.refill()
        return True


class HealthPickup(Pickup):
    """Restores 25 health once, without exceeding 100."""

    kind = "health"
    model_key = "health"
    color = glm.vec3(0.86, 0.08, 0.08)

    def apply(self, player: Player) -> bool:
        return player.heal(25.0)
