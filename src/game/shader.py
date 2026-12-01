"""Small shader loading and uniform helper."""

from pathlib import Path

from OpenGL.GL import (
    GL_COMPILE_STATUS,
    GL_FALSE,
    GL_FRAGMENT_SHADER,
    GL_LINK_STATUS,
    GL_VERTEX_SHADER,
    glAttachShader,
    glCompileShader,
    glCreateProgram,
    glCreateShader,
    glDeleteShader,
    glGetProgramInfoLog,
    glGetProgramiv,
    glGetShaderInfoLog,
    glGetShaderiv,
    glGetUniformLocation,
    glLinkProgram,
    glShaderSource,
    glUniform3f,
    glUniform1f,
    glUniform1i,
    glUniform2f,
    glUniform4f,
    glUniformMatrix4fv,
    glUseProgram,
)
from glm import value_ptr


class Shader:
    def __init__(self, vertex_path: str, fragment_path: str) -> None:
        vertex_source = Path(vertex_path).read_text(encoding="utf-8")
        fragment_source = Path(fragment_path).read_text(encoding="utf-8")

        vertex_shader = self._compile_shader(GL_VERTEX_SHADER, vertex_source)
        fragment_shader = self._compile_shader(GL_FRAGMENT_SHADER, fragment_source)

        self.program = glCreateProgram()
        glAttachShader(self.program, vertex_shader)
        glAttachShader(self.program, fragment_shader)
        glLinkProgram(self.program)

        if not glGetProgramiv(self.program, GL_LINK_STATUS):
            raise RuntimeError(glGetProgramInfoLog(self.program).decode())

        glDeleteShader(vertex_shader)
        glDeleteShader(fragment_shader)
        self._uniform_locations: dict[str, int] = {}

    @staticmethod
    def _compile_shader(shader_type: int, source: str) -> int:
        shader = glCreateShader(shader_type)
        glShaderSource(shader, source)
        glCompileShader(shader)

        if not glGetShaderiv(shader, GL_COMPILE_STATUS):
            raise RuntimeError(glGetShaderInfoLog(shader).decode())

        return shader

    def use(self) -> None:
        glUseProgram(self.program)

    def _location(self, name: str) -> int:
        """Return a cached uniform location for this shader program."""
        location = self._uniform_locations.get(name)
        if location is None:
            location = glGetUniformLocation(self.program, name)
            self._uniform_locations[name] = location
        return location

    def set_mat4(self, name: str, matrix) -> None:
        glUniformMatrix4fv(
            self._location(name),
            1,
            GL_FALSE,
            value_ptr(matrix),
        )

    def set_vec3(self, name: str, x: float, y: float, z: float) -> None:
        glUniform3f(self._location(name), x, y, z)

    def set_float(self, name: str, value: float) -> None:
        glUniform1f(self._location(name), value)

    def set_int(self, name: str, value: int) -> None:
        glUniform1i(self._location(name), value)

    def set_vec2(self, name: str, x: float, y: float) -> None:
        glUniform2f(self._location(name), x, y)

    def set_vec4(
        self,
        name: str,
        x: float,
        y: float,
        z: float,
        w: float,
    ) -> None:
        glUniform4f(self._location(name), x, y, z, w)
