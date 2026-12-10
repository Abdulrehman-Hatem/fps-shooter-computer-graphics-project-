"""Textured mesh renderer for the PSX pickup models.

The pickups ship as ``.obj`` meshes with one 128x128 texture each. This module
uploads them once and draws them with the same fog, directional light, ambient
colour, and point lights as the generated world, so they sit in the scene
instead of looking like flat props.
"""

from __future__ import annotations

import ctypes
from collections.abc import Sequence
from pathlib import Path

import glm
import numpy as np
from OpenGL.GL import *
from OpenGL.GL import shaders
from PIL import Image

from src.game.world.level_layout import DEFAULT_VISUAL_STYLE, VisualStyle
from src.game.world.lighting import PointLight, upload_point_lights
from src.game.rendering.psx_models import MeshAsset, load_pickup_asset


VERTEX_SHADER_SRC = """
#version 330 core
layout(location = 0) in vec3 aPosition;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aTexCoord;

uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProjection;

out vec3 vWorldPosition;
out vec3 vNormal;
out vec2 vTexCoord;

void main()
{
    vec4 worldPosition = uModel * vec4(aPosition, 1.0);
    vWorldPosition = worldPosition.xyz;
    vNormal = mat3(transpose(inverse(uModel))) * aNormal;
    vTexCoord = aTexCoord;
    gl_Position = uProjection * uView * worldPosition;
}
"""

FRAGMENT_SHADER_SRC = """
#version 330 core
in vec3 vWorldPosition;
in vec3 vNormal;
in vec2 vTexCoord;

out vec4 FragColor;

uniform sampler2D uTexture;
uniform vec3 uCameraPosition;
uniform vec3 uFogColor;
uniform float uFogDensity;
uniform vec3 uLightDirection;
uniform vec3 uLightColor;
uniform vec3 uAmbientColor;
uniform float uEmissiveStrength;
uniform int uPointLightCount;
uniform vec4 uPointLightPositionRadius[8];
uniform vec4 uPointLightColorIntensity[8];

void main()
{
    vec4 texel = texture(uTexture, vTexCoord);
    if (texel.a < 0.5) {
        discard;
    }
    vec3 normal = normalize(vNormal);
    vec3 lightDirection = normalize(uLightDirection);
    float diffuse = max(dot(normal, lightDirection), 0.0);

    vec3 litColor = texel.rgb * (
        uAmbientColor * 1.15 + uLightColor * (0.22 + 0.78 * diffuse)
    );
    for (int index = 0; index < uPointLightCount; ++index) {
        vec4 positionRadius = uPointLightPositionRadius[index];
        vec4 colorIntensity = uPointLightColorIntensity[index];
        vec3 toLight = positionRadius.xyz - vWorldPosition;
        float distanceToLight = length(toLight);
        float attenuation = max(
            0.0,
            1.0 - distanceToLight / max(positionRadius.w, 0.001)
        );
        attenuation *= attenuation;
        float pointDiffuse = max(dot(normal, normalize(toLight)), 0.0);
        litColor += texel.rgb * colorIntensity.rgb * colorIntensity.a
            * attenuation * (0.25 + pointDiffuse);
    }
    litColor += texel.rgb * uEmissiveStrength;

    vec3 fogColorLinear = pow(max(uFogColor, vec3(0.0)), vec3(2.2));
    float fogAmount = 1.0 - exp(
        -pow(length(uCameraPosition - vWorldPosition) * uFogDensity, 2.0)
    );
    litColor = mix(litColor, fogColorLinear, clamp(fogAmount, 0.0, 1.0));
    FragColor = vec4(pow(max(litColor, vec3(0.0)), vec3(1.0 / 2.2)), 1.0);
}
"""


class PsxModelRenderer:
    """Uploads and draws PSX pickup meshes with one shared shader."""

    def __init__(self) -> None:
        self.shader = shaders.compileProgram(
            shaders.compileShader(VERTEX_SHADER_SRC, GL_VERTEX_SHADER),
            shaders.compileShader(FRAGMENT_SHADER_SRC, GL_FRAGMENT_SHADER),
        )
        self.u_model = glGetUniformLocation(self.shader, "uModel")
        self.u_view = glGetUniformLocation(self.shader, "uView")
        self.u_projection = glGetUniformLocation(self.shader, "uProjection")
        self.u_texture = glGetUniformLocation(self.shader, "uTexture")
        self.u_camera = glGetUniformLocation(self.shader, "uCameraPosition")
        self.u_fog_color = glGetUniformLocation(self.shader, "uFogColor")
        self.u_fog_density = glGetUniformLocation(self.shader, "uFogDensity")
        self.u_light_direction = glGetUniformLocation(
            self.shader, "uLightDirection"
        )
        self.u_light_color = glGetUniformLocation(self.shader, "uLightColor")
        self.u_ambient_color = glGetUniformLocation(
            self.shader, "uAmbientColor"
        )
        self.u_emissive = glGetUniformLocation(self.shader, "uEmissiveStrength")

        self.meshes: dict[str, dict] = {}
        self._texture_cache: dict[Path, int] = {}

    def load_pickup(self, kind: str) -> bool:
        """Load a pickup mesh by kind (``"health"`` or ``"ammo"``)."""
        try:
            asset = load_pickup_asset(kind)
        except (OSError, ValueError):
            return False
        return self.load_asset(kind, asset)

    def load_asset(self, key: str, asset: MeshAsset) -> bool:
        if asset.vertices.size == 0:
            return False
        texture_id = self._texture_cache.get(asset.texture_path)
        if texture_id is None:
            if not asset.texture_path.exists():
                return False
            with Image.open(asset.texture_path) as image:
                rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
            texture_id = glGenTextures(1)
            glBindTexture(GL_TEXTURE_2D, texture_id)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
            glTexImage2D(
                GL_TEXTURE_2D,
                0,
                GL_RGBA,
                rgba.shape[1],
                rgba.shape[0],
                0,
                GL_RGBA,
                GL_UNSIGNED_BYTE,
                np.ascontiguousarray(rgba).tobytes(),
            )
            self._texture_cache[asset.texture_path] = texture_id

        data = np.ascontiguousarray(asset.vertices, dtype=np.float32).reshape(-1)
        stride = 8 * 4
        vao = glGenVertexArrays(1)
        vbo = glGenBuffers(1)
        glBindVertexArray(vao)
        glBindBuffer(GL_ARRAY_BUFFER, vbo)
        glBufferData(GL_ARRAY_BUFFER, data.nbytes, data, GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(0))
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(12))
        glEnableVertexAttribArray(2)
        glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(24))
        glBindVertexArray(0)

        self.meshes[key] = {
            "vao": vao,
            "vbo": vbo,
            "vertex_count": int(data.size // 8),
            "texture_id": texture_id,
        }
        return True

    def has(self, key: str) -> bool:
        return key in self.meshes

    def draw(
        self,
        key: str,
        model: glm.mat4,
        view: glm.mat4,
        projection: glm.mat4,
        camera_position: glm.vec3,
        point_lights: Sequence[PointLight] = (),
        style: VisualStyle | None = None,
        emissive: float = 0.0,
    ) -> None:
        mesh = self.meshes.get(key)
        if mesh is None:
            return
        style = style or DEFAULT_VISUAL_STYLE

        glUseProgram(self.shader)
        glUniformMatrix4fv(
            self.u_model, 1, GL_FALSE, glm.value_ptr(model)
        )
        glUniformMatrix4fv(
            self.u_view, 1, GL_FALSE, glm.value_ptr(view)
        )
        glUniformMatrix4fv(
            self.u_projection, 1, GL_FALSE, glm.value_ptr(projection)
        )
        glUniform3f(
            self.u_camera,
            camera_position.x,
            camera_position.y,
            camera_position.z,
        )
        glUniform3f(self.u_fog_color, *style.fog_color)
        glUniform1f(self.u_fog_density, style.fog_density)
        glUniform3f(self.u_light_direction, *style.light_direction)
        glUniform3f(self.u_light_color, *style.light_color)
        glUniform3f(self.u_ambient_color, *style.ambient_color)
        glUniform1f(self.u_emissive, emissive)
        upload_point_lights(self.shader, list(point_lights))

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, mesh["texture_id"])
        glUniform1i(self.u_texture, 0)
        glBindVertexArray(mesh["vao"])
        glDrawArrays(GL_TRIANGLES, 0, mesh["vertex_count"])
        glBindVertexArray(0)
        glUseProgram(0)

    def close(self) -> None:
        if self.meshes:
            glDeleteBuffers(
                len(self.meshes),
                [mesh["vbo"] for mesh in self.meshes.values()],
            )
            glDeleteVertexArrays(
                len(self.meshes),
                [mesh["vao"] for mesh in self.meshes.values()],
            )
            self.meshes.clear()
        if self._texture_cache:
            glDeleteTextures(
                len(self._texture_cache),
                list(self._texture_cache.values()),
            )
            self._texture_cache.clear()
        glDeleteProgram(self.shader)
