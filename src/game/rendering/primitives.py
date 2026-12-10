"""Reusable OpenGL mesh primitives."""

import ctypes

import numpy as np
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_FLOAT,
    GL_STATIC_DRAW,
    GL_TRIANGLES,
    glBindBuffer,
    glBindVertexArray,
    glBufferData,
    glDrawArrays,
    glEnableVertexAttribArray,
    glGenBuffers,
    glGenVertexArrays,
    glVertexAttribPointer,
)


class CubeMesh:
    def __init__(self) -> None:
        # Each vertex stores position (XYZ) followed by normal (XYZ).
        vertices = np.array([
            # Back face
            -0.5,-0.5,-0.5,  0.0, 0.0,-1.0,   0.5,-0.5,-0.5,  0.0, 0.0,-1.0,   0.5, 0.5,-0.5,  0.0, 0.0,-1.0,
             0.5, 0.5,-0.5,  0.0, 0.0,-1.0,  -0.5, 0.5,-0.5,  0.0, 0.0,-1.0,  -0.5,-0.5,-0.5,  0.0, 0.0,-1.0,
            # Front face
            -0.5,-0.5, 0.5,  0.0, 0.0, 1.0,   0.5, 0.5, 0.5,  0.0, 0.0, 1.0,   0.5,-0.5, 0.5,  0.0, 0.0, 1.0,
             0.5, 0.5, 0.5,  0.0, 0.0, 1.0,  -0.5,-0.5, 0.5,  0.0, 0.0, 1.0,  -0.5, 0.5, 0.5,  0.0, 0.0, 1.0,
            # Left face
            -0.5, 0.5, 0.5, -1.0, 0.0, 0.0,  -0.5, 0.5,-0.5, -1.0, 0.0, 0.0,  -0.5,-0.5,-0.5, -1.0, 0.0, 0.0,
            -0.5,-0.5,-0.5, -1.0, 0.0, 0.0,  -0.5,-0.5, 0.5, -1.0, 0.0, 0.0,  -0.5, 0.5, 0.5, -1.0, 0.0, 0.0,
            # Right face
             0.5, 0.5, 0.5,  1.0, 0.0, 0.0,   0.5,-0.5,-0.5,  1.0, 0.0, 0.0,   0.5, 0.5,-0.5,  1.0, 0.0, 0.0,
             0.5,-0.5,-0.5,  1.0, 0.0, 0.0,   0.5, 0.5, 0.5,  1.0, 0.0, 0.0,   0.5,-0.5, 0.5,  1.0, 0.0, 0.0,
            # Bottom face
            -0.5,-0.5,-0.5,  0.0,-1.0, 0.0,   0.5,-0.5,-0.5,  0.0,-1.0, 0.0,   0.5,-0.5, 0.5,  0.0,-1.0, 0.0,
             0.5,-0.5, 0.5,  0.0,-1.0, 0.0,  -0.5,-0.5, 0.5,  0.0,-1.0, 0.0,  -0.5,-0.5,-0.5,  0.0,-1.0, 0.0,
            # Top face
            -0.5, 0.5,-0.5,  0.0, 1.0, 0.0,   0.5, 0.5, 0.5,  0.0, 1.0, 0.0,   0.5, 0.5,-0.5,  0.0, 1.0, 0.0,
             0.5, 0.5, 0.5,  0.0, 1.0, 0.0,  -0.5, 0.5,-0.5,  0.0, 1.0, 0.0,  -0.5, 0.5, 0.5,  0.0, 1.0, 0.0,
        ], dtype=np.float32)

        self.vertex_count = 36
        self.vao = glGenVertexArrays(1)
        self.vbo = glGenBuffers(1)

        glBindVertexArray(self.vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo)
        glBufferData(GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL_STATIC_DRAW)

        glVertexAttribPointer(0, 3, GL_FLOAT, False, 6 * 4, None)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(1, 3, GL_FLOAT, False, 6 * 4, ctypes.c_void_p(3 * 4))
        glEnableVertexAttribArray(1)

    def draw(self) -> None:
        glBindVertexArray(self.vao)
        glDrawArrays(GL_TRIANGLES, 0, self.vertex_count)
