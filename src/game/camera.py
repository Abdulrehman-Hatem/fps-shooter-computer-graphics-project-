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
        self._frustum_planes: list[glm.vec4] = []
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

    def update_frustum(self, projection: glm.mat4, view: glm.mat4) -> None:
        """Extract 6 frustum planes from view-projection matrix."""
        vp = projection * view
        m = [vp[i][j] for i in range(4) for j in range(4)]
        # Planes: left, right, bottom, top, near, far
        self._frustum_planes = [
            glm.vec4(m[3] + m[0], m[7] + m[4], m[11] + m[8], m[15] + m[12]),  # left
            glm.vec4(m[3] - m[0], m[7] - m[4], m[11] - m[8], m[15] - m[12]),  # right
            glm.vec4(m[3] + m[1], m[7] + m[5], m[11] + m[9], m[15] + m[13]),  # bottom
            glm.vec4(m[3] - m[1], m[7] - m[5], m[11] - m[9], m[15] - m[13]),  # top
            glm.vec4(m[3] + m[2], m[7] + m[6], m[11] + m[10], m[15] + m[14]), # near
            glm.vec4(m[3] - m[2], m[7] - m[6], m[11] - m[10], m[15] - m[14]), # far
        ]
        # Normalize planes
        for i, p in enumerate(self._frustum_planes):
            length = glm.length(glm.vec3(p.x, p.y, p.z))
            if length > 0:
                self._frustum_planes[i] = p / length

    def is_sphere_in_frustum(self, center: glm.vec3, radius: float) -> bool:
        """Test if a sphere intersects the view frustum."""
        if not self._frustum_planes:
            return True
        for plane in self._frustum_planes:
            if plane.x * center.x + plane.y * center.y + plane.z * center.z + plane.w < -radius:
                return False
        return True

    def is_box_in_frustum(self, min_corner: glm.vec3, max_corner: glm.vec3) -> bool:
        """Test if an AABB intersects the view frustum."""
        if not self._frustum_planes:
            return True
        for plane in self._frustum_planes:
            # Find the positive vertex (furthest in plane normal direction)
            px = max_corner.x if plane.x >= 0 else min_corner.x
            py = max_corner.y if plane.y >= 0 else min_corner.y
            pz = max_corner.z if plane.z >= 0 else min_corner.z
            if plane.x * px + plane.y * py + plane.z * pz + plane.w < 0:
                return False
        return True
