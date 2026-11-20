"""Main application and game loop."""

import glfw
import glm
from OpenGL.GL import (
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_TEST,
    glClear,
    glClearColor,
    glEnable,
    glViewport,
)

from src.game.primitives import CubeMesh
from src.game.shader import Shader
from src.game.world import World
from src.game.player import Player
from src.game.collision import Collision


class App:
    def __init__(self) -> None:
        if not glfw.init():
            raise RuntimeError("Could not initialize GLFW")

        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)

        self.window = glfw.create_window(1280, 720, "6Shooter Test Area", None, None)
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

        self.shader = Shader(
            "assets/shaders/basic.vert",
            "assets/shaders/basic.frag",
        )
        self.cube = CubeMesh()
        self.world = World()
        self.collision = Collision(self.world)

        # Spawn in the open part of the test area and expose reset state for
        # repeated parkour attempts without restarting the entire process.
        self.spawn_position = glm.vec3(0.0, 0.0, 8.0)
        self.player = Player(self.spawn_position)
        self.mouse_captured = True
        glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_DISABLED)
        glfw.set_cursor_pos_callback(self.window, self._mouse_callback)

        self.first_mouse = True
        self.last_mouse_x = 640.0
        self.last_mouse_y = 360.0
        self.last_time = glfw.get_time()

    def _resize(self, _window, width: int, height: int) -> None:
        # Keep the rendered viewport and perspective matching the resized window.
        glViewport(0, 0, width, height)
        self.window_width = width
        self.window_height = height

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
                self.player.position = glm.vec3(
                    self.spawn_position.x,
                    self.spawn_position.y,
                    self.spawn_position.z,
                )
                self.player.vertical_velocity = 0.0
                self.player.on_ground = True
                self.player.camera.position = glm.vec3(
                    self.spawn_position.x,
                    self.spawn_position.y + self.player.eye_height,
                    self.spawn_position.z,
                )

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

    def _draw(self) -> None:
        glClearColor(0.08, 0.09, 0.12, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        aspect_ratio = self.window_width / max(self.window_height, 1)
        projection = glm.perspective(glm.radians(75.0), aspect_ratio, 0.1, 100.0)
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

        # Slopes are rendered as rotated cubes and share the same angle with
        # their collision/ground-height calculation in World.
        for position, scale, angle, color in self.world.slopes:
            model = glm.translate(glm.mat4(1.0), position)
            model = glm.rotate(model, angle, glm.vec3(1.0, 0.0, 0.0))
            model = glm.scale(model, scale)
            self.shader.set_mat4("uModel", model)
            self.shader.set_vec3("uObjectColor", color.x, color.y, color.z)
            self.cube.draw()

    def run(self) -> None:
        try:
            while not glfw.window_should_close(self.window):
                current_time = glfw.get_time()
                delta_time = min(current_time - self.last_time, 0.05)
                self.last_time = current_time

                self.player.update(
                    self.window,
                    self.collision,
                    delta_time,
                )
                self._draw()

                glfw.swap_buffers(self.window)
                glfw.poll_events()
        finally:
            glfw.destroy_window(self.window)
            glfw.terminate()
