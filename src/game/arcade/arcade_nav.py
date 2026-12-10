"""Fast 2D grid BFS flow-field navigation & fair LOS-seeking AI for Arcade Mode."""

from __future__ import annotations

from collections import deque
import math
import random
from typing import Sequence

import glm

from src.game.world.raycast import ray_aabb_distance


class ArcadeNavGrid:
    """1.0m-cell 2D navigation grid with BFS flow field toward the active Player Post."""

    CELL_SIZE = 0.5
    AGENT_PAD = 0.16

    def __init__(
        self,
        min_x: float,
        max_x: float,
        min_z: float,
        max_z: float,
        solid_boxes: Sequence[tuple[glm.vec3, glm.vec3, glm.vec3]],
        goal_pos: glm.vec3,
    ) -> None:
        self.min_x = math.floor(min_x) - 1.0
        self.min_z = math.floor(min_z) - 1.0
        self.cols = max(4, int(math.ceil((max_x - self.min_x) / self.CELL_SIZE)) + 2)
        self.rows = max(4, int(math.ceil((max_z - self.min_z) / self.CELL_SIZE)) + 2)
        self.blocked = [[False] * self.cols for _ in range(self.rows)]
        self.dist = [[-1] * self.cols for _ in range(self.rows)]
        self.flow: list[list[tuple[float, float]]] = [
            [(0.0, 0.0)] * self.cols for _ in range(self.rows)
        ]

        # Rasterize solid vertical obstacles (walls & props at waist/body height)
        for pos, scale, _ in solid_boxes:
            py = float(pos.y)
            hy = float(scale.y) * 0.5
            # Ignore floors (top <= 0.15) and ceilings/lintels (bottom >= 2.2)
            if py + hy <= 0.15 or py - hy >= 2.2:
                continue
            bx0 = float(pos.x) - float(scale.x) * 0.5 - self.AGENT_PAD
            bx1 = float(pos.x) + float(scale.x) * 0.5 + self.AGENT_PAD
            bz0 = float(pos.z) - float(scale.z) * 0.5 - self.AGENT_PAD
            bz1 = float(pos.z) + float(scale.z) * 0.5 + self.AGENT_PAD
            c0 = max(0, int(math.floor((bx0 - self.min_x) / self.CELL_SIZE)))
            c1 = min(self.cols - 1, int(math.floor((bx1 - self.min_x) / self.CELL_SIZE)))
            r0 = max(0, int(math.floor((bz0 - self.min_z) / self.CELL_SIZE)))
            r1 = min(self.rows - 1, int(math.floor((bz1 - self.min_z) / self.CELL_SIZE)))
            for r in range(r0, r1 + 1):
                row_arr = self.blocked[r]
                for c in range(c0, c1 + 1):
                    row_arr[c] = True

        self._build_flow_field(goal_pos)

    def world_to_cell(self, x: float, z: float) -> tuple[int, int]:
        c = int(math.floor((x - self.min_x) / self.CELL_SIZE))
        r = int(math.floor((z - self.min_z) / self.CELL_SIZE))
        return max(0, min(self.cols - 1, c)), max(0, min(self.rows - 1, r))

    def cell_center(self, c: int, r: int) -> tuple[float, float]:
        return (
            self.min_x + (c + 0.5) * self.CELL_SIZE,
            self.min_z + (r + 0.5) * self.CELL_SIZE,
        )

    def _build_flow_field(self, goal_pos: glm.vec3) -> None:
        gc, gr = self.world_to_cell(float(goal_pos.x), float(goal_pos.z))
        # Ensure goal neighborhood is reachable even if goal sits near cover lip
        q: deque[tuple[int, int]] = deque()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nc, nr = gc + dc, gr + dr
                if 0 <= nc < self.cols and 0 <= nr < self.rows and not self.blocked[nr][nc]:
                    if self.dist[nr][nc] == -1:
                        self.dist[nr][nc] = 0
                        q.append((nc, nr))
        if not q:
            self.blocked[gr][gc] = False
            self.dist[gr][gc] = 0
            q.append((gc, gr))

        dirs4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
        while q:
            c, r = q.popleft()
            d_next = self.dist[r][c] + 1
            for dc, dr in dirs4:
                nc, nr = c + dc, r + dr
                if 0 <= nc < self.cols and 0 <= nr < self.rows:
                    if not self.blocked[nr][nc] and self.dist[nr][nc] == -1:
                        self.dist[nr][nc] = d_next
                        q.append((nc, nr))

        # Compute smoothed 8-neighbor steepest-descent direction per cell
        dirs8 = (
            (1, 0), (-1, 0), (0, 1), (0, -1),
            (1, 1), (1, -1), (-1, 1), (-1, -1),
        )
        for r in range(self.rows):
            for c in range(self.cols):
                best_d = self.dist[r][c]
                if best_d <= 0:
                    continue
                best_dx, best_dz = 0.0, 0.0
                for dc, dr in dirs8:
                    nc, nr = c + dc, r + dr
                    if not (0 <= nc < self.cols and 0 <= nr < self.rows):
                        continue
                    # Don't cut diagonally through a blocked corner
                    if dc != 0 and dr != 0:
                        if self.blocked[r][c + dc] or self.blocked[r + dr][c]:
                            continue
                    nd = self.dist[nr][nc]
                    if 0 <= nd < best_d:
                        best_d = nd
                        best_dx, best_dz = float(dc), float(dr)
                mag = math.hypot(best_dx, best_dz)
                if mag > 1e-5:
                    self.flow[r][c] = (best_dx / mag, best_dz / mag)

    def nearest_open_world_pos(self, pos: glm.vec3, max_radius_cells: int = 8) -> glm.vec3:
        """Snap a spawn point that clips a back wall onto the nearest reachable alcove cell."""
        c0, r0 = self.world_to_cell(float(pos.x), float(pos.z))
        if self.dist[r0][c0] >= 0:
            return glm.vec3(pos.x, 0.0, pos.z)
        best = None
        best_d2 = 1e9
        for rad in range(1, max_radius_cells + 1):
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    nc, nr = c0 + dc, r0 + dr
                    if 0 <= nc < self.cols and 0 <= nr < self.rows and self.dist[nr][nc] >= 0:
                        d2 = dc * dc + dr * dr
                        if d2 < best_d2:
                            best_d2 = d2
                            cx, cz = self.cell_center(nc, nr)
                            best = glm.vec3(cx, 0.0, cz)
            if best is not None:
                return best
        return glm.vec3(pos.x, 0.0, pos.z)

    def direction_from(self, pos: glm.vec3, fallback_target: glm.vec3) -> glm.vec3:
        """Return a horizontal unit direction from pos toward the Player Post."""
        c, r = self.world_to_cell(float(pos.x), float(pos.z))
        fx, fz = self.flow[r][c]
        if abs(fx) + abs(fz) > 1e-4:
            return glm.vec3(fx, 0.0, fz)
        # If standing on a slightly padded border cell, sample nearest reachable neighbor
        best_d = 10**9
        best_vec = None
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nc, nr = c + dc, r + dr
                if 0 <= nc < self.cols and 0 <= nr < self.rows:
                    nd = self.dist[nr][nc]
                    if 0 <= nd < best_d:
                        best_d = nd
                        cx, cz = self.cell_center(nc, nr)
                        best_vec = glm.vec3(cx - float(pos.x), 0.0, cz - float(pos.z))
        if best_vec is not None and glm.length(best_vec) > 1e-4:
            return glm.normalize(best_vec)
        delta = glm.vec3(
            float(fallback_target.x - pos.x), 0.0, float(fallback_target.z - pos.z)
        )
        if glm.length(delta) > 1e-4:
            return glm.normalize(delta)
        return glm.vec3(0.0, 0.0, -1.0)


def has_clear_los(
    origin: glm.vec3,
    target: glm.vec3,
    boxes: Sequence[tuple[glm.vec3, glm.vec3, glm.vec3]],
) -> bool:
    """Return True if a ray from origin to target is unobstructed by boxes."""
    delta = target - origin
    dist = glm.length(delta)
    if dist < 0.2:
        return True
    direction = delta / dist
    for b_pos, b_scale, _ in boxes:
        hit = ray_aabb_distance(origin, direction, b_pos, b_scale, dist - 0.15)
        if hit is not None:
            return False
    return True


def step_arcade_enemy(
    enemy,
    dt: float,
    player_pos: glm.vec3,
    nav_grid: ArcadeNavGrid,
    all_solid_boxes: Sequence[tuple[glm.vec3, glm.vec3, glm.vec3]],
    collision,
    allow_ranged_fire: bool = True,
    post_front_z: float | None = None,
    arena_bounds: tuple[float, float, float, float] | None = None,
    speed_scales: tuple[float, float, float] = (0.56, 0.68, 0.65),
) -> tuple[bool, glm.vec3 | None]:
    """Update one Arcade enemy using the BFS flow field + fair LOS-seeking AI.

    Returns (triggered_attack, aim_target_override_for_ranged).
    """
    enemy.anim_time += dt
    if enemy.hurt_timer > 0.0:
        enemy.hurt_timer = max(0.0, enemy.hurt_timer - dt)
    if getattr(enemy, "cooldown_timer", 0.0) > 0.0:
        enemy.cooldown_timer = max(0.0, enemy.cooldown_timer - dt)

    if enemy.state == "die":
        from src.game.rendering.melee_enemy_model import ANIM_DURATIONS
        if enemy.anim_time >= ANIM_DURATIONS["die"]:
            enemy.anim_time = ANIM_DURATIONS["die"]
            enemy.is_dead = True
        return False, None

    to_player = glm.vec3(
        float(player_pos.x - enemy.position.x),
        0.0,
        float(player_pos.z - enemy.position.z),
    )
    dist = glm.length(to_player)

    if enemy.state == "hit":
        from src.game.rendering.melee_enemy_model import ANIM_DURATIONS
        if enemy.anim_time >= ANIM_DURATIONS["hit"]:
            enemy.set_state("walk")
        return False, None

    # Handle active attack animation
    if enemy.state == "attack":
        from src.game.rendering.melee_enemy_model import ANIM_DURATIONS
        dur = ANIM_DURATIONS["attack"]
        progress = enemy.anim_time / max(dur, 1e-4)
        if dist > 1e-4:
            enemy.yaw = math.atan2(-to_player.x, -to_player.z)

        if enemy.kind == "melee":
            triggered = False
            if 0.45 <= progress <= 0.62 and not enemy._triggered_action_this_cycle:
                enemy._triggered_action_this_cycle = True
                if dist <= 3.1:
                    triggered = True
            if enemy.anim_time >= dur:
                enemy.cooldown_timer = 0.65
                enemy.set_state("walk")
            return triggered, None

        if enemy.kind == "exploder":
            triggered = False
            if progress >= 0.52 and not enemy._triggered_action_this_cycle:
                enemy._triggered_action_this_cycle = True
                enemy.exploded = True
                if dist <= 3.8:
                    triggered = True
            if enemy.anim_time >= dur:
                enemy.is_dead = True
            return triggered, None

        # Ranged enemy attack with slight fair aim spread so strafing/ducking works
        triggered = False
        aim_override = None
        if 0.42 <= progress <= 0.58 and not enemy._triggered_action_this_cycle:
            enemy._triggered_action_this_cycle = True
            triggered = True
            # Slight "dumb" angular inaccuracy (+/- 0.75m at player distance)
            spread_x = random.uniform(-0.70, 0.70)
            spread_y = random.uniform(-0.18, 0.25)
            aim_override = glm.vec3(
                float(player_pos.x) + spread_x,
                1.32 + spread_y,
                float(player_pos.z),
            )
        if enemy.anim_time >= dur:
            # Fair cooldown + brief stumble/reposition pause
            enemy.cooldown_timer = random.uniform(1.85, 2.75)
            enemy._arcade_hesitate = random.uniform(0.35, 0.85)
            enemy.set_state("idle")
        return triggered, aim_override

    # --- Movement & Decision Logic ---
    eye_origin = enemy.position + glm.vec3(0.0, 1.35, 0.0)
    player_chest = glm.vec3(float(player_pos.x), 1.35, float(player_pos.z))

    # Melee & Exploder: follow BFS flow field straight to the front of the Player Post!
    if enemy.kind in ("melee", "exploder"):
        stop_dist = 2.65 if enemy.kind == "melee" else 2.85
        at_barrier = (
            post_front_z is not None
            and float(enemy.position.z) <= post_front_z + 0.95
            and abs(float(enemy.position.x - player_pos.x)) <= 2.9
        )
        if dist <= stop_dist or at_barrier:
            if dist > 1e-4:
                enemy.yaw = math.atan2(-to_player.x, -to_player.z)
            if getattr(enemy, "cooldown_timer", 0.0) <= 0.0:
                enemy.set_state("attack")
            else:
                # Stand planted cleanly during attack cooldown instead of slamming into the barrier
                enemy.set_state("idle")
            return False, None

        move_dir = nav_grid.direction_from(enemy.position, player_pos)
        if glm.length(move_dir) > 1e-4:
            enemy.yaw = math.atan2(-move_dir.x, -move_dir.z)
        enemy.set_state("walk")
        speed = enemy.move_speed * (speed_scales[0] if enemy.kind == "melee" else speed_scales[1])
        desired = move_dir * speed * dt
        if collision is not None:
            enemy.position = collision.resolve_horizontal(
                enemy.position, desired, enemy.radius, enemy.height, True
            )
        else:
            enemy.position += desired
        enemy.position.y = 0.0
        return False, None

    # Ranged enemy: exit alcove via flow field, then seek LOS with slight hesitation
    hesitate = getattr(enemy, "_arcade_hesitate", 0.0)
    if hesitate > 0.0:
        enemy._arcade_hesitate = max(0.0, hesitate - dt)
        enemy.set_state("idle")
        if dist > 1e-4:
            enemy.yaw = math.atan2(-to_player.x, -to_player.z)
        return False, None

    # Require ranged enemies to step fully clear of doorways/side walls into the open room
    in_open_arena = True
    if arena_bounds is not None:
        ax0, ax1, az0, az1 = arena_bounds
        ex, ez = float(enemy.position.x), float(enemy.position.z)
        in_open_arena = (
            (ax0 + 1.5) <= ex <= (ax1 - 1.5)
            and (az0 + 0.8) <= ez <= (az1 - 1.2)
        )

    # Cache full-body LOS checks (left + right shoulders so they don't head-glitch behind cover!)
    los_t = getattr(enemy, "_arcade_los_t", 0.0) - dt
    if los_t <= 0.0:
        enemy._arcade_los_t = 0.20
        if in_open_arena and dist > 1e-4:
            side = glm.normalize(glm.vec3(-to_player.z, 0.0, to_player.x)) * 0.36
            enemy._arcade_has_los = (
                has_clear_los(eye_origin, player_chest, all_solid_boxes)
                and has_clear_los(eye_origin + side, player_chest, all_solid_boxes)
                and has_clear_los(eye_origin - side, player_chest, all_solid_boxes)
            )
        else:
            enemy._arcade_has_los = False
    else:
        enemy._arcade_los_t = los_t

    in_range = 4.0 <= dist <= 14.5
    if in_open_arena and getattr(enemy, "_arcade_has_los", False) and in_range:
        if dist > 1e-4:
            enemy.yaw = math.atan2(-to_player.x, -to_player.z)
        if getattr(enemy, "cooldown_timer", 0.0) <= 0.0 and allow_ranged_fire:
            enemy.set_state("attack")
            return False, None
        enemy.set_state("idle")
        return False, None

    # Otherwise follow flow field out of spawn alcove / around cover to find LOS
    move_dir = nav_grid.direction_from(enemy.position, player_pos)
    if glm.length(move_dir) > 1e-4:
        enemy.yaw = math.atan2(-move_dir.x, -move_dir.z)
    enemy.set_state("walk")
    desired = move_dir * (enemy.move_speed * speed_scales[2]) * dt
    if collision is not None:
        enemy.position = collision.resolve_horizontal(
            enemy.position, desired, enemy.radius, enemy.height, True
        )
    else:
        enemy.position += desired
    enemy.position.y = 0.0
    return False, None
