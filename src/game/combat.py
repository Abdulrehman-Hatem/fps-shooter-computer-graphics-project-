"""Hitscan combat resolution against enemies and world geometry."""

from dataclasses import dataclass
from typing import Callable, Sequence

import glm

from src.game.camera import Camera
from src.game.collision import Collision
from src.game.enemy import Enemy
from src.game.raycast import ray_aabb_distance
from src.game.weapon import Weapon


BODY_DAMAGE = 25.0
HEADSHOT_MULTIPLIER = 4.0


@dataclass(frozen=True)
class ShotResult:
    """Outcome of a revolver shot, before HUD or audio feedback."""

    fired: bool
    origin: glm.vec3
    end: glm.vec3
    distance: float = 0.0
    hit: bool = False
    headshot: bool = False
    killed: bool = False
    damage: float = 0.0
    enemy: Enemy | None = None
    world_box: tuple | None = None


def resolve_shot(
    camera: Camera,
    collision: Collision,
    enemies: Sequence[Enemy],
    weapon: Weapon,
    range: float | None = None,
    fire_shot: Callable[[], dict] | None = None,
) -> ShotResult:
    """Fire a hitscan shot and apply damage to the nearest living enemy.

    The aim direction is captured before firing so enemy hit detection uses the
    pre-recoil view. ``fire_shot`` defaults to ``weapon.fire``; callers that
    need extra firing side effects (for example camera recoil) can supply it.
    """
    origin = glm.vec3(camera.position)
    direction = glm.vec3(camera.front)

    shot = fire_shot() if fire_shot is not None else weapon.fire(camera, collision)
    if not shot["fired"]:
        return ShotResult(fired=False, origin=origin, end=origin)

    maximum = shot["distance"] if range is None else min(range, shot["distance"])
    nearest_enemy: Enemy | None = None
    nearest_distance = maximum

    for enemy in enemies:
        if enemy.health <= 0.0:
            continue

        minimum, maximum_corner = enemy.hitbox
        box_position = (minimum + maximum_corner) * 0.5
        box_scale = maximum_corner - minimum
        distance = ray_aabb_distance(
            origin,
            direction,
            box_position,
            box_scale,
            maximum,
        )
        if distance is not None and distance < nearest_distance:
            nearest_enemy = enemy
            nearest_distance = distance

    if nearest_enemy is None:
        return ShotResult(
            fired=True,
            origin=origin,
            end=glm.vec3(shot["point"]),
            distance=shot["distance"],
            world_box=shot["box"],
        )

    end = origin + direction * nearest_distance
    headshot = (
        end.y >= nearest_enemy.position.y + nearest_enemy.height * 0.75
    )
    damage = nearest_enemy.take_damage(
        BODY_DAMAGE,
        end.y,
        headshot_multiplier=HEADSHOT_MULTIPLIER,
    )
    weapon.refund_ammo()

    return ShotResult(
        fired=True,
        origin=origin,
        end=end,
        distance=nearest_distance,
        hit=True,
        headshot=headshot,
        killed=nearest_enemy.health <= 0.0,
        damage=damage,
        enemy=nearest_enemy,
    )
