"""Test-area geometry, surfaces, and collision queries."""

import glm


class World:
    """Contains test geometry and answers movement and ground-height queries.

    Keep world data independent of rendering and GLFW. This makes the same
    geometry useful for physics tests, AI navigation, and future level loading.
    """

    def __init__(self) -> None:
        self.floor_y = 0.0
        self.target_position = glm.vec3(0.0, 1.0, 3.0)
        self.target_scale = glm.vec3(1.25, 1.25, 0.20)
        self.target_hit_count = 0
        self.target_colors = [
            glm.vec3(0.90, 0.20, 0.20),
            glm.vec3(0.95, 0.60, 0.15),
            glm.vec3(0.95, 0.90, 0.20),
            glm.vec3(0.20, 0.85, 0.35),
            glm.vec3(0.20, 0.55, 0.95),
            glm.vec3(0.72, 0.25, 0.95),
        ]
        self.target_color = self.target_colors[0]

        # Core floor and ordinary solid boxes. Each entry is:
        # (center position, size, display color).
        self.boxes = [
            (glm.vec3(0.0, -0.25, 0.0), glm.vec3(50.0, 0.5, 50.0),
             glm.vec3(0.30, 0.42, 0.34)),

            # Stepped parkour course near the left side.
            (glm.vec3(-10.0, 0.30, -4.0), glm.vec3(4.0, 0.60, 3.0),
             glm.vec3(0.38, 0.58, 0.78)),
            (glm.vec3(-10.0, 0.65, -7.5), glm.vec3(4.0, 1.30, 3.0),
             glm.vec3(0.32, 0.68, 0.76)),
            (glm.vec3(-10.0, 1.15, -11.0), glm.vec3(4.0, 2.30, 3.0),
             glm.vec3(0.28, 0.76, 0.68)),
            (glm.vec3(-10.0, 1.75, -15.0), glm.vec3(4.0, 3.50, 3.0),
             glm.vec3(0.38, 0.82, 0.56)),

            # Small obstacle cluster for strafing and turning tests.
            (glm.vec3(3.5, 0.75, -3.0), glm.vec3(1.5, 1.5, 1.5),
             glm.vec3(0.75, 0.28, 0.20)),
            (glm.vec3(-3.0, 0.5, -5.5), glm.vec3(2.0, 1.0, 1.0),
             glm.vec3(0.20, 0.45, 0.75)),

            # Increasing-gap jump course. Gaps are deliberately 0.75, 1.25,
            # 1.75, 2.25, and 2.75 meters, which gives a clear tuning scale.
            (glm.vec3(11.0, 0.40, 4.0), glm.vec3(3.0, 0.80, 3.0),
             glm.vec3(0.82, 0.62, 0.24)),
            (glm.vec3(11.0, 0.40, 7.75), glm.vec3(3.0, 0.80, 3.0),
             glm.vec3(0.82, 0.62, 0.24)),
            (glm.vec3(11.0, 0.40, 12.0), glm.vec3(3.0, 0.80, 3.0),
             glm.vec3(0.82, 0.62, 0.24)),
            (glm.vec3(11.0, 0.40, 16.75), glm.vec3(3.0, 0.80, 3.0),
             glm.vec3(0.82, 0.62, 0.24)),
            (glm.vec3(11.0, 0.40, 21.75), glm.vec3(3.0, 0.80, 3.0),
             glm.vec3(0.82, 0.62, 0.24)),

            # Raised endpoint and launch platform make the course easier to
            # identify at a glance.
            (glm.vec3(11.0, 0.90, 27.0), glm.vec3(5.0, 1.80, 3.0),
             glm.vec3(0.64, 0.30, 0.72)),
            (self.target_position, self.target_scale, self.target_color),
        ]

        # Sloped test surfaces. Entry format:
        # (center position, size, angle in radians, display color).
        # Position and angle are also used by get_ground_height().
        self.slopes = [
            (glm.vec3(-2.0, 0.65, -15.0), glm.vec3(5.0, 0.30, 7.0),
             glm.radians(12.0), glm.vec3(0.28, 0.62, 0.82)),
            (glm.vec3(-2.0, 1.10, -22.0), glm.vec3(5.0, 0.30, 6.0),
             glm.radians(20.0), glm.vec3(0.38, 0.72, 0.74)),
            (glm.vec3(-2.0, 1.55, -28.0), glm.vec3(5.0, 0.30, 5.0),
             glm.radians(28.0), glm.vec3(0.48, 0.78, 0.62)),
        ]

    def hit_target(self) -> glm.vec3:
        self.target_hit_count += 1
        self.target_color = self.target_colors[
            self.target_hit_count % len(self.target_colors)
        ]
        for index, (position, scale, _) in enumerate(self.boxes):
            if glm.length(position - self.target_position) < 0.001:
                self.boxes[index] = (
                    position,
                    scale,
                    self.target_color,
                )
                break
        return self.target_color

