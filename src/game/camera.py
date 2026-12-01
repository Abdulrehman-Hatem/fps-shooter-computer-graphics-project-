"""First-person camera."""

import glm


class Camera:
    def __init__(self, position: glm.vec3, yaw: float = -90.0, pitch: float = 0.0) -> None:
        self.position = position
        self.yaw = yaw
        self.pitch = pitch
        self.up = glm.vec3(0.0, 1.0, 0.0)
        self.front = glm.vec3(0.0, 0.0, -1.0)
        self.roll = 0.0
        self.recoil_pitch = 0.0
        self.shake_offset = glm.vec3(0.0)
        self.update_vectors()

    def update_vectors(self) -> None:
        yaw_radians = glm.radians(self.yaw)
        pitch_radians = glm.radians(self.pitch + self.recoil_pitch)

        self.front = glm.normalize(glm.vec3(
            glm.cos(yaw_radians) * glm.cos(pitch_radians),
            glm.sin(pitch_radians),
            glm.sin(yaw_radians) * glm.cos(pitch_radians),
        ))

    def get_view_matrix(self) -> glm.mat4:
        eye = self.position + self.shake_offset
        view = glm.lookAt(eye, eye + self.front, self.up)
        if self.roll != 0.0:
            view = glm.rotate(view, glm.radians(self.roll), glm.vec3(0.0, 0.0, 1.0))
        return view
