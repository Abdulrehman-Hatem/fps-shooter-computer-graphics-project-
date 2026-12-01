"""One-time ammo and health pickups placed by level markers."""

import math

import glm

from src.game.player import Player
from src.game.shader import Shader


class Pickup:
    """A floating one-time pickup that refills ammo or restores health."""

    kind = "pickup"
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

    def draw(self, shader: Shader, cube, time: float) -> None:
        """Draw a small floating, slowly spinning cube."""
        bob = math.sin(time * 2.4 + self.position.x) * 0.12
        model = glm.translate(
            glm.mat4(1.0),
            self.position + glm.vec3(0.0, 0.6 + bob, 0.0),
        )
        model = glm.rotate(model, time * 1.6, glm.vec3(0.0, 1.0, 0.0))
        model = glm.scale(model, glm.vec3(0.45))
        shader.set_mat4("uModel", model)
        shader.set_vec3("uObjectColor", self.color.x, self.color.y, self.color.z)
        cube.draw()


class AmmoBox(Pickup):
    """Refills all six chambers once."""

    kind = "ammo"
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
    color = glm.vec3(0.86, 0.08, 0.08)

    def apply(self, player: Player) -> bool:
        return player.heal(25.0)
