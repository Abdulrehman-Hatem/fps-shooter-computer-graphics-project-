"""Main application and game loop."""

import math
import ctypes
import numpy as np
from pathlib import Path

import glfw
import glm
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_BLEND,
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_TEST,
    GL_FLOAT,
    GL_LINES,
    GL_LINE_SMOOTH,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_SRC_ALPHA,
    GL_STATIC_DRAW,
    GL_DYNAMIC_DRAW,
    GL_TRIANGLES,
    glBindBuffer,
    glBindVertexArray,
    glBlendFunc,
    glLineWidth,
    glEnable,
    glBufferData,
    glClear,
    glClearColor,
    glDepthMask,
    glDisable,
    glDrawArrays,
    glEnable,
    glEnableVertexAttribArray,
    glGenBuffers,
    glGenVertexArrays,
    glViewport,
    glVertexAttribPointer,
)

from src.game.primitives import CubeMesh
from src.game.shader import Shader
from src.game.world import World
from src.game.player import Player
from src.game.collision import Collision
from src.game.hud import HUD
from src.game.enemy import ExploderEnemy, MeleeEnemy, RangedEnemy
from src.game.combat import resolve_shot
from src.game.pickup import AmmoBox, HealthPickup
from src.game.level_config import (
    ACTIVE_LEVEL,
    BLOCKBENCH_SPAWNS,
    ENEMY_SPAWN_OFFSETS,
    LEVELS_DIRECTORY,
    RANGED_ENEMY_SPAWN_OFFSETS,
)


class App:
    def __init__(self) -> None:
        if not glfw.init():
            raise RuntimeError("Could not initialize GLFW")

        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)

        level_name = Path(ACTIVE_LEVEL).stem.replace("_", " ").title()
        self.window = glfw.create_window(
            1280,
            720,
            f"6Shooter - {level_name}",
            None,
            None,
        )
        if not self.window:
            glfw.terminate()
            raise RuntimeError("Could not create GLFW window")

        glfw.make_context_current(self.window)
        glfw.swap_interval(1)
        glfw.set_window_size_callback(self.window, self._resize)
        glfw.set_key_callback(self.window, self._key_callback)

        glEnable(GL_DEPTH_TEST)
        glViewport(0, 0, 1280, 720)
        self.window_width = 1280
        self.window_height = 720
        self.hud = HUD(
            self.window_width,
            self.window_height,
        )

        self.shader = Shader(
            "assets/shaders/basic.vert",
            "assets/shaders/basic.frag",
        )
        self.speed_lines_shader = Shader(
            "assets/shaders/fullscreen.vert",
            "assets/shaders/speed_lines.frag",
        )
        self.enemy_shader = Shader(
            "assets/shaders/enemy.vert",
            "assets/shaders/enemy.frag",
        )
        self.speed_lines_opacity = 0.0
        fullscreen_vertices = np.array([
            -1.0, -1.0,
             1.0, -1.0,
            -1.0,  1.0,
            -1.0,  1.0,
             1.0, -1.0,
             1.0,  1.0,
        ], dtype=np.float32)
        self.fullscreen_vao = glGenVertexArrays(1)
        self.fullscreen_vbo = glGenBuffers(1)
        glBindVertexArray(self.fullscreen_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.fullscreen_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            fullscreen_vertices.nbytes,
            fullscreen_vertices,
            GL_STATIC_DRAW,
        )
        glVertexAttribPointer(0, 2, GL_FLOAT, False, 2 * 4, ctypes.c_void_p(0))
        glEnableVertexAttribArray(0)
        self.tracer_vao = glGenVertexArrays(1)
        self.tracer_vbo = glGenBuffers(1)
        glBindVertexArray(self.tracer_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            12 * 4,
            None,
            GL_DYNAMIC_DRAW,
        )
        glVertexAttribPointer(0, 3, GL_FLOAT, False, 6 * 4, None)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(1, 3, GL_FLOAT, False, 6 * 4, ctypes.c_void_p(12))
        glEnableVertexAttribArray(1)
        self.cube = CubeMesh()
        self.world = World()
        self.world.load_level(LEVELS_DIRECTORY / ACTIVE_LEVEL)
        self.collision = Collision(self.world)
        self.tracers = []
        self.ranged_projectiles = []
        self._previous_fire_pressed = False
        self.gun_shoot_timer = 0.0

        if self.world.spawn_position is not None:
            self.spawn_position = glm.vec3(self.world.spawn_position)
        elif ACTIVE_LEVEL in BLOCKBENCH_SPAWNS:
            self.spawn_position = glm.vec3(*BLOCKBENCH_SPAWNS[ACTIVE_LEVEL])
        else:
            raise RuntimeError(
                f"No spawn position configured for level: {ACTIVE_LEVEL}"
            )
        self._reset_level_state()
        self.mouse_captured = True
        glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_DISABLED)
        glfw.set_cursor_pos_callback(self.window, self._mouse_callback)

        self.first_mouse = True
        self.last_mouse_x = 640.0
        self.last_mouse_y = 360.0
        self.last_time = glfw.get_time()

    def _reset_level_state(self) -> None:
        """Restore the player, enemies, and pickups to the level start."""
        self.player = Player(glm.vec3(self.spawn_position))
        melee_spawns = self.world.melee_enemy_spawns or [
            self.spawn_position + glm.vec3(*offset)
            for offset in ENEMY_SPAWN_OFFSETS.get(ACTIVE_LEVEL, ())
        ]
        ranged_spawns = self.world.ranged_enemy_spawns or [
            self.spawn_position + glm.vec3(*offset)
            for offset in RANGED_ENEMY_SPAWN_OFFSETS.get(ACTIVE_LEVEL, ())
        ]
        self.enemies = [MeleeEnemy(position) for position in melee_spawns]
        self.ranged_enemies = [
            RangedEnemy(position) for position in ranged_spawns
        ]
        self.exploders = [
            ExploderEnemy(position)
            for position in self.world.exploder_enemy_spawns
        ]
        self.ranged_projectiles = []
        self.tracers = []
        self.pickups = [
            AmmoBox(position)
            for position in self.world.ammo_box_spawns
        ] + [
            HealthPickup(position)
            for position in self.world.health_pickup_spawns
        ]
        self.level_complete = False
        self.level_time = 0.0
        self.kills = 0
        self.shots_fired = 0
        self.shots_hit = 0
        self._previous_fire_pressed = False
        self.gun_shoot_timer = 0.0
        self.hitmarker_timer = 0.0
        self.hitmarker_headshot = False
        self.hitstop_timer = 0.0
        self.shake_timer = 0.0
        self.shake_strength = 0.0
        self.fov = 75.0
        self.speed_lines_opacity = 0.0
        self.first_mouse = True

    def _resize(self, _window, width: int, height: int) -> None:
        # Keep the rendered viewport and perspective matching the resized window.
        glViewport(0, 0, width, height)
        self.window_width = width
        self.window_height = height
        self.hud.resize(width, height)

    def _key_callback(self, _window, key: int, _scancode: int, action: int, _mods: int) -> None:
        if action == glfw.PRESS:
            if key == glfw.KEY_ESCAPE:
                self.mouse_captured = not self.mouse_captured
                mode = glfw.CURSOR_DISABLED if self.mouse_captured else glfw.CURSOR_NORMAL
                glfw.set_input_mode(self.window, glfw.CURSOR, mode)
                self.first_mouse = True

            if key == glfw.KEY_SPACE:
                self.player.try_jump()

            if key == glfw.KEY_R:
                self._reset_level_state()

            if key == glfw.KEY_Q:
                glfw.set_window_should_close(self.window, True)

    def _mouse_callback(self, _window, mouse_x: float, mouse_y: float) -> None:
        if not self.mouse_captured:
            return

        if self.first_mouse:
            self.last_mouse_x = mouse_x
            self.last_mouse_y = mouse_y
            self.first_mouse = False

        offset_x = mouse_x - self.last_mouse_x
        offset_y = self.last_mouse_y - mouse_y
        self.last_mouse_x = mouse_x
        self.last_mouse_y = mouse_y

        self.player.process_mouse_movement(offset_x, offset_y)

    def _fire_revolver(self) -> None:
        weapon = self.player.weapons[self.player.active_weapon_index]
        result = resolve_shot(
            self.player.camera,
            self.collision,
            (
                *self.enemies,
                *self.ranged_enemies,
                *getattr(self, "exploders", ()),
            ),
            weapon,
            fire_shot=lambda: self.player.fire_weapon(self.collision),
        )
        if not result.fired:
            # Empty chamber: a short dry-click pulse, no tracer or shake.
            self.gun_shoot_timer = 0.06
            return

        self.shots_fired += 1
        self.gun_shoot_timer = 0.2
        if result.hit:
            self.shots_hit += 1
            if result.killed:
                self.kills += 1
            self.hitmarker_timer = 0.14
            self.hitmarker_headshot = result.headshot
            # 30 ms of hitstop makes landed shots feel weighty.
            self.hitstop_timer = 0.03
            self.shake_timer = 0.12
            self.shake_strength = 0.035 if result.headshot else 0.018

        if result.enemy is None and result.world_box is not None:
            box_position = result.world_box[0]
            if self.world.is_target_box(box_position):
                # Targets are legacy practice props; they never refill ammo.
                self.world.hit_target(box_position)

        self.tracers.append({
            "start": result.origin,
            "end": result.end,
            "life": 0.12,
            "duration": 0.12,
        })
        self.enemies = [
            enemy for enemy in self.enemies
            if enemy.health > 0.0
        ]
        self.ranged_enemies = [
            enemy for enemy in self.ranged_enemies
            if enemy.health > 0.0
        ]
        self.exploders = [
            enemy for enemy in getattr(self, "exploders", ())
            if enemy.health > 0.0 and not enemy.exploded
        ]

    def _draw_tracers(
        self,
        delta_time: float,
        projection,
        view,
    ) -> None:
        for tracer in self.tracers:
            tracer["life"] -= delta_time

        self.tracers = [
            tracer for tracer in self.tracers
            if tracer["life"] > 0.0
        ]
        if not self.tracers:
            return

        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glEnable(GL_LINE_SMOOTH)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        self.shader.use()
        identity = glm.mat4(1.0)
        self.shader.set_mat4("uModel", identity)
        self.shader.set_mat4("uProjection", projection)
        self.shader.set_mat4("uView", view)

        glBindVertexArray(self.tracer_vao)
        for tracer in self.tracers:
            duration = tracer["duration"]
            fade = tracer["life"] / duration
            progress = 1.0 - fade
            segment_length = min(
                0.18,
                glm.length(tracer["end"] - tracer["start"]) * 0.12,
            )
            travel_start = (
                tracer["start"]
                + (tracer["end"] - tracer["start"]) * progress
            )
            direction = glm.normalize(
                tracer["end"] - tracer["start"]
            )
            segment_start = travel_start - direction * segment_length
            segment_end = travel_start + direction * segment_length
            vertices = np.array([
                segment_start.x, segment_start.y, segment_start.z, 0.0, 0.0, 0.0,
                segment_end.x, segment_end.y, segment_end.z, 0.0, 0.0, 0.0,
            ], dtype=np.float32)
            glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
            glBufferData(
                GL_ARRAY_BUFFER,
                vertices.nbytes,
                vertices,
                GL_DYNAMIC_DRAW,
            )
            glLineWidth(5.0)
            self.shader.set_vec3(
                "uObjectColor",
                1.0 * fade,
                0.20 * fade,
                0.02 * fade,
            )
            glDrawArrays(GL_LINES, 0, 2)
            glLineWidth(2.2)
            self.shader.set_vec3(
                "uObjectColor",
                1.0,
                0.72 * fade,
                0.18 * fade,
            )
            glDrawArrays(GL_LINES, 0, 2)

        glLineWidth(1.0)
        glDisable(GL_LINE_SMOOTH)
        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)

    def _draw_crosshair(self) -> None:
        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_LINE_SMOOTH)

        identity = glm.mat4(1.0)
        self.shader.use()
        self.shader.set_mat4("uModel", identity)
        self.shader.set_mat4("uProjection", identity)
        self.shader.set_mat4("uView", identity)
        self.shader.set_vec3("uObjectColor", 1.0, 1.0, 1.0)

        gap = 0.012
        arm = 0.026
        vertices = np.array([
            -arm, 0.0, 0.0, 0.0, 0.0, 0.0,
            -gap, 0.0, 0.0, 0.0, 0.0, 0.0,
             gap, 0.0, 0.0, 0.0, 0.0, 0.0,
             arm, 0.0, 0.0, 0.0, 0.0, 0.0,
             0.0, -arm, 0.0, 0.0, 0.0, 0.0,
             0.0, -gap, 0.0, 0.0, 0.0, 0.0,
             0.0, gap, 0.0, 0.0, 0.0, 0.0,
             0.0, arm, 0.0, 0.0, 0.0, 0.0,
        ], dtype=np.float32)
        glBindVertexArray(self.tracer_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            vertices.nbytes,
            vertices,
            GL_DYNAMIC_DRAW,
        )
        glLineWidth(2.0)
        glDrawArrays(GL_LINES, 0, 8)

        if self.hitmarker_timer > 0.0:
            inner = 0.020
            outer = 0.038
            marker = np.array([
                -outer, -outer, 0.0, 0.0, 0.0, 0.0,
                -inner, -inner, 0.0, 0.0, 0.0, 0.0,
                 outer, -outer, 0.0, 0.0, 0.0, 0.0,
                 inner, -inner, 0.0, 0.0, 0.0, 0.0,
                -outer,  outer, 0.0, 0.0, 0.0, 0.0,
                -inner,  inner, 0.0, 0.0, 0.0, 0.0,
                 outer,  outer, 0.0, 0.0, 0.0, 0.0,
                 inner,  inner, 0.0, 0.0, 0.0, 0.0,
            ], dtype=np.float32)
            glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
            glBufferData(
                GL_ARRAY_BUFFER,
                marker.nbytes,
                marker,
                GL_DYNAMIC_DRAW,
            )
            fade = min(1.0, self.hitmarker_timer / 0.08)
            if self.hitmarker_headshot:
                self.shader.set_vec3(
                    "uObjectColor",
                    1.0,
                    0.16 * fade,
                    0.10 * fade,
                )
            else:
                self.shader.set_vec3(
                    "uObjectColor",
                    1.0 * fade,
                    1.0 * fade,
                    1.0 * fade,
                )
            glLineWidth(3.0)
            glDrawArrays(GL_LINES, 0, 8)
            glLineWidth(1.0)

        glLineWidth(1.0)
        glDisable(GL_LINE_SMOOTH)
        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)

    def _draw(self, delta_time: float) -> None:
        glClearColor(0.08, 0.09, 0.12, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        is_dashing = self.player.is_dashing
        is_sliding = self.player.is_sliding
        target_fov = 95.0 if (
            is_dashing
            or getattr(self.player, "_dash_coasting", False)
            or is_sliding
        ) else (
            82.0 if glm.length(self.player.horizontal_velocity) > 0.5 else 75.0
        )
        interpolation = 1.0 - math.exp(-10.0 * delta_time)
        self.fov += (target_fov - self.fov) * interpolation

        aspect_ratio = self.window_width / max(self.window_height, 1)
        projection = glm.perspective(
            glm.radians(self.fov),
            aspect_ratio,
            0.1,
            500.0,
        )
        view = self.player.camera.get_view_matrix()

        self.shader.use()
        self.shader.set_mat4("uProjection", projection)
        self.shader.set_mat4("uView", view)
        self.shader.set_vec3(
            "uCameraPosition",
            self.player.camera.position.x,
            self.player.camera.position.y,
            self.player.camera.position.z,
        )

        for position, scale, color in self.world.boxes:
            model = glm.translate(glm.mat4(1.0), position)
            model = glm.scale(model, scale)
            self.shader.set_mat4("uModel", model)
            self.shader.set_vec3("uObjectColor", color.x, color.y, color.z)
            self.cube.draw()

        # Pickups are small floating cubes, drawn with the world shader.
        if getattr(self, "pickups", None):
            self.shader.use()
            self.shader.set_mat4("uProjection", projection)
            self.shader.set_mat4("uView", view)
            clock = glfw.get_time()
            for pickup in self.pickups:
                pickup.draw(self.shader, self.cube, clock)

        # Slopes are rendered as rotated cubes and share the same angle with
        # their collision/ground-height calculation in World.
        self.shader.use()
        for position, scale, angle, color in self.world.slopes:
            model = glm.translate(glm.mat4(1.0), position)
            model = glm.rotate(model, angle, glm.vec3(1.0, 0.0, 0.0))
            model = glm.scale(model, scale)
            self.shader.set_mat4("uModel", model)
            self.shader.set_vec3("uObjectColor", color.x, color.y, color.z)
            self.cube.draw()

        exploders = getattr(self, "exploders", ())
        if (
            self.enemies
            or self.ranged_enemies
            or exploders
            or self.ranged_projectiles
        ):
            self.enemy_shader.use()
            self.enemy_shader.set_mat4("uProjection", projection)
            self.enemy_shader.set_mat4("uView", view)
            camera_position = self.player.camera.position
            visible_enemies = sorted(
                (*self.enemies, *self.ranged_enemies, *exploders),
                key=lambda enemy: glm.length(
                    enemy.position - camera_position
                ),
                reverse=True,
            )
            # Billboards are alpha-blended. Keep depth testing for occlusion,
            # but do not write transparent pixels into the depth buffer.
            glDepthMask(False)
            for enemy in visible_enemies:
                enemy.draw(self.enemy_shader, camera_position)
            for projectile in self.ranged_projectiles:
                projectile.draw(self.enemy_shader, camera_position)
            glDepthMask(True)

        self._draw_tracers(delta_time, projection, view)

        movement_state = 0
        if is_dashing:
            movement_state = 1
        elif is_sliding:
            movement_state = 2

        target_opacity = 0.0
        if is_dashing:
            target_opacity = 0.58
        elif is_sliding:
            target_opacity = 0.38
        opacity_interpolation = 1.0 - math.exp(-10.0 * delta_time)
        self.speed_lines_opacity += (
            target_opacity - self.speed_lines_opacity
        ) * opacity_interpolation

        if self.speed_lines_opacity > 0.01:
            glDisable(GL_DEPTH_TEST)
            glEnable(GL_BLEND)
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            self.speed_lines_shader.use()
            self.speed_lines_shader.set_float(
                "uOpacity",
                self.speed_lines_opacity,
            )
            self.speed_lines_shader.set_float("uTime", glfw.get_time())
            self.speed_lines_shader.set_vec2(
                "uResolution",
                float(self.window_width),
                float(self.window_height),
            )
            self.speed_lines_shader.set_int(
                "u_movement_state",
                movement_state,
            )
            glBindVertexArray(self.fullscreen_vao)
            glDrawArrays(GL_TRIANGLES, 0, 6)
            glDisable(GL_BLEND)
            glEnable(GL_DEPTH_TEST)

        if not self.player.is_dead:
            self._draw_crosshair()
        weapon = self.player.weapons[self.player.active_weapon_index]
        self.hud.draw(
            weapon.current_ammo,
            self.gun_shoot_timer > 0.0,
            is_dead=self.player.is_dead,
            is_complete=self.level_complete,
            show_stats=True,
            health=self.player.health,
            dash_charges=self.player.dash_charges,
            elapsed_seconds=self.level_time,
        )

    def run(self) -> None:
        try:
            while not glfw.window_should_close(self.window):
                current_time = glfw.get_time()
                delta_time = min(current_time - self.last_time, 0.05)
                self.last_time = current_time
                self.gun_shoot_timer = max(
                    0.0,
                    self.gun_shoot_timer - delta_time,
                )
                self.hitmarker_timer = max(
                    0.0,
                    self.hitmarker_timer - delta_time,
                )
                self.shake_timer = max(
                    0.0,
                    self.shake_timer - delta_time,
                )
                if self.shake_timer > 0.0:
                    now = glfw.get_time()
                    decay = self.shake_timer / 0.12
                    self.player.camera.shake_offset = glm.vec3(
                        math.sin(now * 97.0),
                        math.cos(now * 83.0),
                        0.0,
                    ) * (self.shake_strength * decay)
                else:
                    self.player.camera.shake_offset = glm.vec3(0.0)

                hitstop = self.hitstop_timer > 0.0
                if hitstop:
                    self.hitstop_timer = max(
                        0.0,
                        self.hitstop_timer - delta_time,
                    )
                is_frozen = (
                    self.player.is_dead
                    or self.level_complete
                    or not self.mouse_captured
                    or hitstop
                )
                if not is_frozen:
                    self.level_time += delta_time
                    self.player.update(
                        self.window,
                        self.collision,
                        delta_time,
                    )
                    for enemy in self.enemies:
                        enemy.update(
                            delta_time,
                            self.player.position,
                            self.collision,
                            player=self.player,
                        )
                    blast_targets = (
                        *self.enemies,
                        *self.ranged_enemies,
                        *self.exploders,
                    )
                    for enemy in self.exploders:
                        enemy.update(
                            delta_time,
                            self.player.position,
                            self.collision,
                            player=self.player,
                            enemies=blast_targets,
                        )
                    self.enemies = [
                        enemy for enemy in self.enemies
                        if enemy.health > 0.0
                    ]
                    self.exploders = [
                        enemy for enemy in self.exploders
                        if enemy.health > 0.0 and not enemy.exploded
                    ]
                    for enemy in self.ranged_enemies:
                        enemy.update(
                            delta_time,
                            self.player.position,
                            self.world.boxes,
                        )
                        self.ranged_projectiles.extend(enemy.projectiles)
                        enemy.projectiles.clear()
                    for projectile in self.ranged_projectiles:
                        projectile.update(
                            delta_time,
                            self.player,
                            self.world.boxes,
                        )
                    self.ranged_projectiles = [
                        projectile for projectile in self.ranged_projectiles
                        if projectile.active
                    ]
                    self.ranged_enemies = [
                        enemy for enemy in self.ranged_enemies
                        if enemy.health > 0.0
                    ]
                    for pickup in self.pickups:
                        pickup.update(self.player)
                    self.pickups = [
                        pickup for pickup in self.pickups
                        if not pickup.collected
                    ]
                    exit_position = self.world.level_exit_position
                    if (
                        exit_position is not None
                        and not self.level_complete
                        and glm.length(glm.vec3(
                            self.player.position.x - exit_position.x,
                            0.0,
                            self.player.position.z - exit_position.z,
                        )) <= 1.5
                    ):
                        self.level_complete = True
                        self.hud.show_results(
                            self.level_time,
                            self.kills,
                            self.shots_hit,
                            self.shots_fired,
                        )
                    fire_pressed = (
                        glfw.get_mouse_button(
                            self.window,
                            glfw.MOUSE_BUTTON_LEFT,
                        ) == glfw.PRESS
                    )
                    if fire_pressed and not self._previous_fire_pressed:
                        self._fire_revolver()
                    self._previous_fire_pressed = fire_pressed
                else:
                    # Do not queue a shot while paused or dead.
                    self._previous_fire_pressed = True
                self._draw(delta_time)

                glfw.swap_buffers(self.window)
                glfw.poll_events()
        finally:
            glfw.destroy_window(self.window)
            glfw.terminate()
