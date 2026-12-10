"""Shared point-light uniform uploads for the scene shaders."""

from collections.abc import Sequence
from functools import lru_cache
from typing import TypeAlias

import glm
from OpenGL.GL import (
    glGetUniformLocation,
    glUniform1i,
    glUniform4f,
)


MAX_POINT_LIGHTS = 8
PointLight: TypeAlias = tuple[glm.vec3, glm.vec3, float, float]


@lru_cache(maxsize=16)
def _uniform_locations(program: int) -> tuple[int, tuple[int, ...], tuple[int, ...]]:
    count_location = glGetUniformLocation(program, "uPointLightCount")
    position_locations = tuple(
        glGetUniformLocation(program, f"uPointLightPositionRadius[{index}]")
        for index in range(MAX_POINT_LIGHTS)
    )
    color_locations = tuple(
        glGetUniformLocation(program, f"uPointLightColorIntensity[{index}]")
        for index in range(MAX_POINT_LIGHTS)
    )
    return count_location, position_locations, color_locations


def upload_point_lights(
    program: int,
    point_lights: Sequence[PointLight],
) -> None:
    """Upload up to eight ``(position, color, radius, intensity)`` lights."""
    count_location, position_locations, color_locations = _uniform_locations(
        int(program)
    )
    count = min(len(point_lights), MAX_POINT_LIGHTS)
    glUniform1i(count_location, count)
    for index, (position, color, radius, intensity) in enumerate(
        point_lights[:count]
    ):
        glUniform4f(
            position_locations[index],
            position.x,
            position.y,
            position.z,
            radius,
        )
        glUniform4f(
            color_locations[index],
            color.x,
            color.y,
            color.z,
            intensity,
        )
