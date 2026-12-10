"""Hitscan combat resolution against enemies, shootable props, and world geometry."""

from dataclasses import dataclass
from typing import Any, Callable, Sequence

import glm

from src.game.entities.camera import Camera
from src.game.world.collision import Collision
from src.game.world.raycast import ray_aabb_distance
from src.game.entities.weapon import Weapon


BODY_DAMAGE = 25.0
HEADSHOT_MULTIPLIER = 4.0
CANISTER_HIT_DAMAGE = 50.0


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
    enemy: Any | None = None
    prop: Any | None = None
    world_box: tuple | None = None


def _canister_aabb(prop: Any) -> tuple[glm.vec3, glm.vec3]:
    """Return world-space (position, scale) AABB for a shootable plasma canister."""
    scale = float(getattr(prop, "scale", 1.0))
    pos = prop.position
    half_xz = 0.36 * scale
    height = 1.08 * scale
    box_position = glm.vec3(pos.x, pos.y + height * 0.5, pos.z)
    box_scale = glm.vec3(half_xz * 2.0, height, half_xz * 2.0)
    return box_position, box_scale


def resolve_shot(
    camera: Camera,
    collision: Collision,
    enemies: Sequence[Any],
    weapon: Weapon,
    range: float | None = None,
    fire_shot: Callable[[], dict] | None = None,
    props: Sequence[Any] = (),
) -> ShotResult:
    """Fire a hitscan shot and apply damage to the nearest living enemy or shootable prop.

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
    nearest_enemy: Any | None = None
    nearest_distance = maximum
    nearest_headshot = False

    for enemy in enemies:
        if (
            enemy.health <= 0.0
            or getattr(enemy, "state", None) == "die"
            or getattr(enemy, "is_dead", False)
        ):
            continue

        get_head_aabb = getattr(enemy, "get_head_aabb", None)
        get_body_aabb = getattr(enemy, "get_body_aabb", None)
        if callable(get_head_aabb) and callable(get_body_aabb):
            boxes = (
                (True, get_head_aabb()),
                (False, get_body_aabb()),
            )
        else:
            boxes = ((False, enemy.hitbox),)

        enemy_hit = None
        for is_headshot, (minimum, maximum_corner) in boxes:
            box_position = (minimum + maximum_corner) * 0.5
            box_scale = maximum_corner - minimum
            distance = ray_aabb_distance(
                origin,
                direction,
                box_position,
                box_scale,
                maximum,
            )
            if distance is not None and (
                enemy_hit is None or distance < enemy_hit[0]
            ):
                enemy_hit = (distance, is_headshot)

        if enemy_hit is not None and enemy_hit[0] < nearest_distance:
            nearest_enemy = enemy
            nearest_distance, nearest_headshot = enemy_hit

    # Check shootable volatile_plasma_canister props. Because solid props are
    # included in collision.prop_collision_boxes, shot["distance"] stops at the
    # front face of the canister, so we allow a small epsilon past maximum.
    nearest_prop: Any | None = None
    nearest_prop_distance = nearest_distance + 0.08
    for prop in props:
        if (
            getattr(prop, "prop_id", None) != "volatile_plasma_canister"
            or getattr(prop, "detonating", False)
            or getattr(prop, "destroyed", False)
        ):
            continue
        box_position, box_scale = _canister_aabb(prop)
        distance = ray_aabb_distance(
            origin,
            direction,
            box_position,
            box_scale,
            nearest_prop_distance,
        )
        if distance is not None and distance < nearest_prop_distance:
            nearest_prop = prop
            nearest_prop_distance = distance

    if nearest_prop is not None and (
        nearest_enemy is None or nearest_prop_distance <= nearest_distance
    ):
        end = origin + direction * nearest_prop_distance
        detonated = nearest_prop.on_hit(CANISTER_HIT_DAMAGE)
        weapon.refund_ammo()
        return ShotResult(
            fired=True,
            origin=origin,
            end=end,
            distance=nearest_prop_distance,
            hit=True,
            headshot=False,
            killed=bool(detonated),
            damage=CANISTER_HIT_DAMAGE,
            prop=nearest_prop,
            world_box=shot["box"],
        )

    if nearest_enemy is None:
        return ShotResult(
            fired=True,
            origin=origin,
            end=glm.vec3(shot["point"]),
            distance=shot["distance"],
            world_box=shot["box"],
        )

    end = origin + direction * nearest_distance
    has_3d_hitboxes = callable(
        getattr(nearest_enemy, "get_head_aabb", None)
    )
    if has_3d_hitboxes:
        headshot = nearest_headshot
        damage = BODY_DAMAGE * (
            HEADSHOT_MULTIPLIER if headshot else 1.0
        )
        nearest_enemy.on_hit(BODY_DAMAGE, is_headshot=headshot)
    else:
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
