"""Batch and render textured level geometry."""

import base64
import ctypes
import json
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import glm
import numpy as np
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_FLOAT,
    GL_LINEAR,
    GL_LINEAR_MIPMAP_LINEAR,
    GL_NEAREST,
    GL_NEAREST_MIPMAP_LINEAR,
    GL_REPEAT,
    GL_RGBA,
    GL_RGBA8,
    GL_SRGB8_ALPHA8,
    GL_STATIC_DRAW,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_UNPACK_ALIGNMENT,
    GL_UNSIGNED_BYTE,
    GL_TRIANGLES,
    glActiveTexture,
    glBindBuffer,
    glBindTexture,
    glBindVertexArray,
    glBufferData,
    glDeleteBuffers,
    glDeleteTextures,
    glDeleteVertexArrays,
    glDrawArrays,
    glEnableVertexAttribArray,
    glGenBuffers,
    glGenTextures,
    glGenVertexArrays,
    glPixelStorei,
    glTexImage2D,
    glTexParameteri,
    glGenerateMipmap,
    glVertexAttribPointer,
)
from PIL import Image

from src.game.rendering.shader import Shader
from src.game.world.lighting import PointLight, upload_point_lights
from src.game.world.level_layout import DEFAULT_VISUAL_STYLE, VisualStyle
from src.game.rendering.psx_textures import (
    FLOOR_TEXTURE_SETS,
    TILE_SIZE_BY_SLOT,
    TEXTURE_SETS,
    texture_path,
)
from src.game.world.world import World


ROOT = Path(__file__).resolve().parents[3]
MATERIALS_PATH = ROOT / "assets" / "textures" / "world" / "materials.json"
VERTEX_SIZE = 17
# Synthetic material IDs live above the legacy 0-7 palette so campaign
# material lookups and ``World.MATERIAL_PALETTE`` stay untouched.
PSX_MATERIAL_BASE = 100
PSX_SLOT_IDS = {
    slot: index
    for index, slot in enumerate(
        ("wall", "floor", "ceiling", "trim", "pillar", "door")
    )
}
LEGACY_SLOT_BY_MATERIAL = {
    0: "wall",
    1: "wall",
    2: "trim",
    3: "floor",
    4: "ceiling",
    5: "pillar",
    6: "pillar",
}
MARKER_NAMES = {
    "spawn point",
    "spawnpoint",
    "melee enemy",
    "ranged enemy",
    "exploder enemy",
    "ammo box",
    "health pickup",
    "level exit",
    "level prop",
}


@dataclass
class _Material:
    albedo: int
    normal: int
    roughness: int
    tile_size: float
    emission: float


@dataclass
class _Batch:
    material_id: int
    albedo: int
    vao: int
    vbo: int
    vertex_count: int


class WorldRenderer:
    """Render all static level boxes through one material-aware shader."""

    def __init__(self) -> None:
        self.shader = Shader(
            "assets/shaders/world.vert",
            "assets/shaders/world.frag",
        )
        self.materials: dict[int, _Material] = {}
        self._texture_cache: dict[str, int] = {}
        self._batches: list[_Batch] = []
        self.psx_materials: dict[tuple[str, str], int] = {}
        self._psx_loaded = False
        self._load_materials()
        self._make_fallback_maps()

    def _load_materials(self) -> None:
        data = json.loads(MATERIALS_PATH.read_text(encoding="utf-8"))
        for material_key, definition in data["materials"].items():
            material_id = int(material_key)
            albedo_path = MATERIALS_PATH.parent / definition["albedo"]
            normal_path = MATERIALS_PATH.parent / definition["normal"]
            roughness_path = MATERIALS_PATH.parent / definition["roughness"]
            self.materials[material_id] = _Material(
                albedo=self._load_texture(albedo_path, srgb=True),
                normal=self._load_texture(normal_path, srgb=False),
                roughness=self._load_texture(roughness_path, srgb=False),
                tile_size=float(definition.get("tile_size_meters", 1.0)),
                emission=float(definition.get("emission", 0.0)),
            )

    def _make_fallback_maps(self) -> None:
        self._flat_normal = self._upload_image(
            Image.new("RGBA", (1, 1), (128, 128, 255, 255)),
            srgb=False,
        )
        self._flat_roughness = self._upload_image(
            Image.new("RGBA", (1, 1), (190, 190, 190, 255)),
            srgb=False,
        )

    def _upload_image(self, image: Image.Image, srgb: bool, nearest: bool = False) -> int:
        rgba = image.convert("RGBA").transpose(
            Image.Transpose.FLIP_TOP_BOTTOM
        )
        pixels = np.ascontiguousarray(np.asarray(rgba, dtype=np.uint8))
        texture_id = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        glTexParameteri(
            GL_TEXTURE_2D,
            GL_TEXTURE_MIN_FILTER,
            GL_NEAREST_MIPMAP_LINEAR if nearest else GL_LINEAR_MIPMAP_LINEAR,
        )
        glTexParameteri(
            GL_TEXTURE_2D,
            GL_TEXTURE_MAG_FILTER,
            GL_NEAREST if nearest else GL_LINEAR,
        )
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
        glTexImage2D(
            GL_TEXTURE_2D,
            0,
            GL_SRGB8_ALPHA8 if srgb else GL_RGBA8,
            rgba.width,
            rgba.height,
            0,
            GL_RGBA,
            GL_UNSIGNED_BYTE,
            pixels,
        )
        glGenerateMipmap(GL_TEXTURE_2D)
        return texture_id

    def _load_texture(self, path: Path, srgb: bool, nearest: bool = False) -> int:
        key = f"{path.resolve()}|{'nearest' if nearest else 'linear'}"
        texture_id = self._texture_cache.get(key)
        if texture_id is None:
            with Image.open(path) as image:
                texture_id = self._upload_image(image, srgb, nearest=nearest)
            self._texture_cache[key] = texture_id
        return texture_id

    def _ensure_psx_materials(self) -> None:
        """Register one synthetic material per (texture set, surface slot)."""
        if self._psx_loaded:
            return
        self._psx_loaded = True
        for set_index, texture_set in enumerate(FLOOR_TEXTURE_SETS):
            for slot, filename in TEXTURE_SETS[texture_set].items():
                path = texture_path(texture_set, slot)
                if path is None or not path.exists():
                    continue
                material_id = (
                    PSX_MATERIAL_BASE
                    + set_index * 16
                    + PSX_SLOT_IDS[slot]
                )
                self.materials[material_id] = _Material(
                    albedo=self._load_texture(path, srgb=True, nearest=True),
                    normal=self._flat_normal,
                    roughness=self._flat_roughness,
                    tile_size=TILE_SIZE_BY_SLOT.get(slot, 2.0),
                    emission=0.0,
                )
                self.psx_materials[(texture_set, slot)] = material_id

    def load_level(self, world: World, filepath: Path) -> None:
        """Build static batches from a loaded level and its material metadata."""
        self._clear_batches()
        batches: dict[tuple[int, int], list[float]] = {}
        batch_albedos: dict[tuple[int, int], int] = {}

        if filepath.suffix.lower() == ".bbmodel":
            data = json.loads(filepath.read_text(encoding="utf-8"))
            textures = self._blockbench_textures(data, filepath)

            # Pre-count renderable (non-marker, geometric) elements for validation
            renderable_elements = [
                e for e in data.get("elements", [])
                if self._normal_name(e.get("name", "")) not in MARKER_NAMES
                and ("from" in e or "vertices" in e)
            ]
            if len(renderable_elements) != len(world.boxes):
                raise ValueError(
                    f"Blockbench render geometry mismatch in {filepath}: "
                    f"{len(renderable_elements)} renderable elements vs "
                    f"{len(world.boxes)} collision boxes"
                )

            box_index = 0
            for element in renderable_elements:
                name = self._normal_name(element.get("name", ""))
                if box_index >= len(world.boxes):
                    raise ValueError(
                        f"Blockbench render geometry mismatch in {filepath}"
                    )
                box = world.boxes[box_index]
                box_index += 1
                material_id = self._valid_material_id(
                    element.get("color", 1)
                )
                tint = (
                    glm.vec3(box[2])
                    if name == "target"
                    else glm.vec3(1.0)
                )
                self._append_element(
                    batches,
                    batch_albedos,
                    element,
                    box[0],
                    box[1],
                    material_id,
                    tint,
                    textures,
                    data,
                    filepath,
                )
        else:
            for position, scale, color in world.boxes:
                material_id = self._nearest_material_id(color)
                self._append_box(
                    batches,
                    batch_albedos,
                    position,
                    scale,
                    material_id,
                    color,
                    None,
                    None,
                )
            for position, scale, angle, color in world.slopes:
                material_id = self._nearest_material_id(color)
                self._append_box(
                    batches,
                    batch_albedos,
                    position,
                    scale,
                    material_id,
                    color,
                    None,
                    None,
                    rotation_x=angle,
                )

        self._upload_batches(batches, batch_albedos)

    def load_generated(self, world: World) -> None:
        """Build static batches from an in-memory generated layout.

        Uses ``world.boxes`` directly, so the Blockbench renderable-count
        validation in :meth:`load_level` does not apply here. When the world's
        visual style names a PSX texture set, each box is rendered with the
        synthetic material for its surface slot.
        """
        self._clear_batches()
        texture_set = getattr(world.visual_style, "texture_set", "")
        raw_slots = getattr(world, "box_texture_slots", ())
        has_per_box_set = any(isinstance(s, str) and ":" in s for s in raw_slots)
        if texture_set or has_per_box_set:
            self._ensure_psx_materials()
        batches: dict[tuple[int, int], list[float]] = {}
        batch_albedos: dict[tuple[int, int], int] = {}

        for index, (position, scale, color) in enumerate(world.boxes):
            material_id = self._generated_material_id(
                world.box_materials,
                index,
                color,
            )
            box_set = texture_set
            raw_slot = raw_slots[index] if 0 <= index < len(raw_slots) else None
            if isinstance(raw_slot, str) and ":" in raw_slot:
                box_set, slot_name = raw_slot.split(":", 1)
                psx_id = self._psx_material_id(box_set, slot_name)
            else:
                psx_id = self._psx_material_id(
                    box_set,
                    self._generated_texture_slot(world, index, material_id),
                )
            material_id = psx_id or material_id
            self._append_box(
                batches,
                batch_albedos,
                position,
                scale,
                material_id,
                # Materials already carry their own albedo; tinting by the
                # palette colour would double-darken generated geometry.
                glm.vec3(1.0),
                None,
                None,
            )

        self._upload_batches(batches, batch_albedos)

    def _psx_material_id(self, texture_set: str, slot: str | None) -> int | None:
        if not texture_set or slot is None:
            return None
        return self.psx_materials.get((texture_set, slot))

    @staticmethod
    def _generated_texture_slot(
        world: World,
        index: int,
        material_id: int,
    ) -> str | None:
        """Return the box's surface slot, or ``None`` to keep legacy material."""
        # Emissive accents (the exit beacon) intentionally stay on the legacy
        # ember material so they keep glowing.
        if material_id == 7:
            return None
        slots = getattr(world, "box_texture_slots", ())
        if 0 <= index < len(slots):
            slot = slots[index]
            if slot in PSX_SLOT_IDS:
                return slot
        return LEGACY_SLOT_BY_MATERIAL.get(material_id, "wall")

    def _upload_batches(
        self,
        batches: dict[tuple[int, int], list[float]],
        batch_albedos: dict[tuple[int, int], int],
    ) -> None:
        """Upload accumulated vertex data as one batch per material."""
        for (material_id, albedo_id), vertices in batches.items():
            self._batches.append(
                self._upload_batch(
                    material_id,
                    batch_albedos[(material_id, albedo_id)],
                    vertices,
                )
            )

    @staticmethod
    def _generated_material_id(
        box_materials: Sequence[int],
        index: int,
        color: glm.vec3,
    ) -> int:
        """Prefer the layout's material id, else derive from box colour."""
        if 0 <= index < len(box_materials):
            material = box_materials[index]
            if (
                isinstance(material, int)
                and not isinstance(material, bool)
                and material in World.MATERIAL_PALETTE
            ):
                return material
        return WorldRenderer._nearest_material_id(color)

    def _append_element(
        self,
        batches: dict[tuple[int, int], list[float]],
        batch_albedos: dict[tuple[int, int], int],
        element: dict,
        position: glm.vec3,
        scale: glm.vec3,
        material_id: int,
        tint: glm.vec3,
        textures: dict[str, dict],
        level_data: dict,
        filepath: Path,
    ) -> None:
        if "vertices" in element and "faces" in element:
            vertices = element["vertices"]
            origin = element.get("origin", (0.0, 0.0, 0.0))
            center = glm.vec3(position)
            for face in element["faces"].values():
                vertex_ids = face.get("vertices", [])
                if len(vertex_ids) < 3:
                    continue
                points = [
                    glm.vec3(*(
                        (vertices[vertex_id][axis] + origin[axis])
                        for axis in range(3)
                    ))
                    for vertex_id in vertex_ids
                ]
                normal = self._polygon_normal(points)
                face_center = sum(points, glm.vec3(0.0)) / len(points)
                if glm.dot(normal, face_center - center) < 0.0:
                    points.reverse()
                    vertex_ids = list(reversed(vertex_ids))
                    normal = -normal
                custom_albedo, texture_size = self._face_texture(
                    face,
                    textures,
                    filepath,
                )
                uvs = self._element_face_uvs(
                    face,
                    vertex_ids,
                    texture_size,
                ) if custom_albedo is not None else None
                if uvs is None:
                    uvs = self._projected_uvs(
                        points,
                        normal,
                        self.materials[material_id].tile_size,
                    )
                self._append_polygon(
                    batches,
                    batch_albedos,
                    material_id,
                    custom_albedo,
                    points,
                    normal,
                    uvs,
                    tint,
                )
            return

        face_data = element.get("faces", {})
        self._append_box(
            batches,
            batch_albedos,
            position,
            scale,
            material_id,
            tint,
            face_data,
            (textures, filepath),
        )

    def _append_box(
        self,
        batches: dict[tuple[int, int], list[float]],
        batch_albedos: dict[tuple[int, int], int],
        position: glm.vec3,
        scale: glm.vec3,
        material_id: int,
        tint: glm.vec3,
        face_data: dict | None,
        texture_context: tuple[dict[str, dict], Path] | None,
        rotation_x: float = 0.0,
    ) -> None:
        for face_name, points, normal in self._cube_faces(
            position,
            scale,
            rotation_x,
        ):
            face = (face_data or {}).get(face_name, {})
            custom_albedo = None
            texture_size = None
            if face and texture_context:
                textures, filepath = texture_context
                custom_albedo, texture_size = self._face_texture(
                    face,
                    textures,
                    filepath,
                )
            uvs = None
            if custom_albedo is not None:
                uvs = self._rectangle_uvs(face, texture_size, len(points))
            if uvs is None:
                uvs = self._projected_uvs(
                    points,
                    normal,
                    self.materials[material_id].tile_size,
                    face_name,
                    rotation_x,
                    position,
                )
            self._append_polygon(
                batches,
                batch_albedos,
                material_id,
                custom_albedo,
                points,
                normal,
                uvs,
                tint,
            )

    def _append_polygon(
        self,
        batches: dict[tuple[int, int], list[float]],
        batch_albedos: dict[tuple[int, int], int],
        material_id: int,
        custom_albedo: int | None,
        points: list[glm.vec3],
        normal: glm.vec3,
        uvs: list[tuple[float, float]],
        tint: glm.vec3,
    ) -> None:
        material = self.materials[material_id]
        albedo = custom_albedo or material.albedo
        key = (material_id, albedo)
        batch = batches.setdefault(key, [])
        batch_albedos[key] = albedo
        tangent, bitangent = self._tangent_basis(points, uvs, normal)
        for index in range(1, len(points) - 1):
            for vertex_index in (0, index, index + 1):
                point = points[vertex_index]
                uv = uvs[vertex_index]
                batch.extend((
                    float(point.x), float(point.y), float(point.z),
                    float(normal.x), float(normal.y), float(normal.z),
                    uv[0], uv[1],
                    float(tangent.x), float(tangent.y), float(tangent.z),
                    float(bitangent.x), float(bitangent.y), float(bitangent.z),
                    float(tint.x), float(tint.y), float(tint.z),
                ))

    def _upload_batch(
        self,
        material_id: int,
        albedo: int,
        vertices: list[float],
    ) -> _Batch:
        data = np.asarray(vertices, dtype=np.float32)
        vao = glGenVertexArrays(1)
        vbo = glGenBuffers(1)
        glBindVertexArray(vao)
        glBindBuffer(GL_ARRAY_BUFFER, vbo)
        glBufferData(GL_ARRAY_BUFFER, data.nbytes, data, GL_STATIC_DRAW)
        stride = VERTEX_SIZE * 4
        attributes = (
            (0, 3, 0),
            (1, 3, 3),
            (2, 2, 6),
            (3, 3, 8),
            (4, 3, 11),
            (5, 3, 14),
        )
        for index, size, offset in attributes:
            glVertexAttribPointer(
                index,
                size,
                GL_FLOAT,
                False,
                stride,
                ctypes.c_void_p(offset * 4),
            )
            glEnableVertexAttribArray(index)
        return _Batch(
            material_id,
            albedo,
            vao,
            vbo,
            len(vertices) // VERTEX_SIZE,
        )

    def draw(
        self,
        projection,
        view,
        camera_position: glm.vec3,
        point_lights: Sequence[PointLight] = (),
        style: VisualStyle | None = None,
    ) -> None:
        if not self._batches:
            return
        style = style or DEFAULT_VISUAL_STYLE
        self.shader.use()
        self.shader.set_mat4("uProjection", projection)
        self.shader.set_mat4("uView", view)
        self.shader.set_vec3(
            "uCameraPosition",
            camera_position.x,
            camera_position.y,
            camera_position.z,
        )
        self.shader.set_vec3("uFogColor", *style.fog_color)
        self.shader.set_float("uFogDensity", style.fog_density)
        self.shader.set_vec3("uLightDirection", *style.light_direction)
        self.shader.set_vec3("uLightColor", *style.light_color)
        self.shader.set_vec3("uAmbientColor", *style.ambient_color)
        upload_point_lights(self.shader.program, list(point_lights))
        self.shader.set_int("uAlbedoMap", 0)
        self.shader.set_int("uNormalMap", 1)
        self.shader.set_int("uRoughnessMap", 2)

        for batch in self._batches:
            material = self.materials[batch.material_id]
            self.shader.set_float(
                "uEmissionStrength",
                material.emission,
            )
            for unit, texture_id in enumerate((
                batch.albedo,
                material.normal,
                material.roughness,
            )):
                glActiveTexture(GL_TEXTURE0 + unit)
                glBindTexture(GL_TEXTURE_2D, texture_id)
            glBindVertexArray(batch.vao)
            glDrawArrays(GL_TRIANGLES, 0, batch.vertex_count)

    def _clear_batches(self) -> None:
        if not self._batches:
            return
        glDeleteBuffers(
            len(self._batches),
            [batch.vbo for batch in self._batches],
        )
        glDeleteVertexArrays(
            len(self._batches),
            [batch.vao for batch in self._batches],
        )
        self._batches.clear()

    def close(self) -> None:
        self._clear_batches()
        texture_ids = list(self._texture_cache.values())
        texture_ids.extend((self._flat_normal, self._flat_roughness))
        unique_texture_ids = list(set(texture_ids))
        if unique_texture_ids:
            glDeleteTextures(len(unique_texture_ids), unique_texture_ids)
        self._texture_cache.clear()

    def _blockbench_textures(
        self,
        data: dict,
        filepath: Path,
    ) -> dict[str, dict]:
        result = {}
        for index, texture in enumerate(data.get("textures", [])):
            result[str(index)] = texture
            for key in ("id", "uuid", "name"):
                value = texture.get(key)
                if value is not None:
                    result[str(value)] = texture
        return result

    def _face_texture(
        self,
        face: dict,
        textures: dict[str, dict],
        filepath: Path,
    ) -> tuple[int | None, tuple[int, int] | None]:
        texture_ref = face.get("texture")
        if texture_ref is None or str(texture_ref) in ("-1", "None"):
            return None, None
        descriptor = textures.get(str(texture_ref))
        if descriptor is None:
            raise ValueError(
                f"Blockbench face refers to missing texture {texture_ref!r}"
            )
        image, cache_key = self._read_blockbench_image(descriptor, filepath)
        texture_id = self._texture_cache.get(cache_key)
        if texture_id is None:
            texture_id = self._upload_image(image, srgb=True)
            self._texture_cache[cache_key] = texture_id
        return texture_id, image.size

    def _read_blockbench_image(
        self,
        descriptor: dict,
        filepath: Path,
    ) -> tuple[Image.Image, str]:
        source = descriptor.get("source", "")
        if isinstance(source, str) and source.startswith("data:"):
            if "base64," not in source:
                raise ValueError("Blockbench texture source must be base64 data")
            image_data = base64.b64decode(source.split("base64,", 1)[1])
            with Image.open(BytesIO(image_data)) as image:
                return image.convert("RGBA"), (
                    f"embedded:{filepath.resolve()}:{descriptor.get('id', '')}"
                )

        raw_path = descriptor.get("path") or source or descriptor.get("name")
        if not isinstance(raw_path, str) or not raw_path:
            raise ValueError("Blockbench texture has neither path nor source")
        candidate = Path(raw_path)
        paths = (
            candidate if candidate.is_absolute() else filepath.parent / candidate,
            ROOT / candidate,
            ROOT / "assets" / "textures" / candidate,
        )
        image_path = next((path.resolve() for path in paths if path.is_file()), None)
        if image_path is None:
            raise FileNotFoundError(
                f"Could not find Blockbench texture {raw_path!r} "
                f"referenced by {filepath}"
            )
        with Image.open(image_path) as image:
            return image.convert("RGBA"), str(image_path)

    def _element_face_uvs(
        self,
        face: dict,
        vertex_ids: list,
        texture_size: tuple[int, int] | None,
    ) -> list[tuple[float, float]] | None:
        uv_data = face.get("uv")
        if not isinstance(uv_data, dict) or texture_size is None:
            return None
        try:
            return [
                self._normalized_uv(uv_data[str(vertex_id)], texture_size)
                for vertex_id in vertex_ids
            ]
        except KeyError:
            return None

    def _rectangle_uvs(
        self,
        face: dict,
        texture_size: tuple[int, int] | None,
        vertex_count: int,
    ) -> list[tuple[float, float]] | None:
        rect = face.get("uv")
        if (
            not isinstance(rect, (list, tuple))
            or len(rect) != 4
            or texture_size is None
        ):
            return None
        left, top, right, bottom = rect
        corners = (
            (left, top),
            (right, top),
            (right, bottom),
            (left, bottom),
        )
        points = [
            self._normalized_uv(point, texture_size)
            for point in corners
        ]
        if vertex_count == 4:
            return points
        return [
            points[min(index, len(points) - 1)]
            for index in range(vertex_count)
        ]

    @staticmethod
    def _normalized_uv(
        uv: list[float] | tuple[float, float],
        texture_size: tuple[int, int],
    ) -> tuple[float, float]:
        return (
            float(uv[0]) / texture_size[0],
            1.0 - float(uv[1]) / texture_size[1],
        )

    @staticmethod
    def _normal_name(name: str) -> str:
        return " ".join(
            name.strip().lower().replace("_", " ").replace("-", " ").split()
        )

    @staticmethod
    def _valid_material_id(value: object) -> int:
        if isinstance(value, int) and value in World.MATERIAL_PALETTE:
            return value
        return 1

    @staticmethod
    def _nearest_material_id(color: glm.vec3) -> int:
        return min(
            World.MATERIAL_PALETTE,
            key=lambda index: sum(
                (
                    float(color[axis])
                    - World.MATERIAL_PALETTE[index][axis]
                ) ** 2
                for axis in range(3)
            ),
        )

    @staticmethod
    def _cube_faces(
        center: glm.vec3,
        scale: glm.vec3,
        rotation_x: float = 0.0,
    ) -> list[tuple[str, list[glm.vec3], glm.vec3]]:
        half = scale * 0.5
        definitions = (
            ("north", ((-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)), (0, 0, -1)),
            ("south", ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), (0, 0, 1)),
            ("west", ((-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)), (-1, 0, 0)),
            ("east", ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)), (1, 0, 0)),
            ("up", ((-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)), (0, 1, 0)),
            ("down", ((-1, -1, 1), (-1, -1, -1), (1, -1, -1), (1, -1, 1)), (0, -1, 0)),
        )
        rotation = glm.rotate(
            glm.mat4(1.0),
            rotation_x,
            glm.vec3(1.0, 0.0, 0.0),
        )
        result = []
        for face_name, corners, normal_values in definitions:
            points = []
            for x, y, z in corners:
                local = glm.vec3(x * half.x, y * half.y, z * half.z)
                rotated = glm.vec3(rotation * glm.vec4(local, 1.0))
                points.append(center + rotated)
            normal = glm.vec3(
                rotation * glm.vec4(*normal_values, 0.0)
            )
            result.append((face_name, points, glm.normalize(normal)))
        return result

    def _projected_uvs(
        self,
        points: list[glm.vec3],
        normal: glm.vec3,
        tile_size: float,
        face_name: str | None = None,
        rotation_x: float = 0.0,
        rotation_center: glm.vec3 | None = None,
    ) -> list[tuple[float, float]]:
        uv_points = points
        if rotation_x and face_name and rotation_center is not None:
            rotation = glm.rotate(
                glm.mat4(1.0),
                -rotation_x,
                glm.vec3(1.0, 0.0, 0.0),
            )
            uv_points = [
                rotation_center
                + glm.vec3(rotation * glm.vec4(point - rotation_center, 0.0))
                for point in points
            ]

        result = []
        for point in uv_points:
            if face_name == "up":
                u, v = point.x, -point.z
            elif face_name == "down":
                u, v = point.x, point.z
            elif face_name == "north":
                u, v = -point.x, point.y
            elif face_name == "south":
                u, v = point.x, point.y
            elif face_name == "west":
                u, v = point.z, point.y
            elif face_name == "east":
                u, v = -point.z, point.y
            else:
                absolute = (abs(normal.x), abs(normal.y), abs(normal.z))
                if absolute[1] >= max(absolute[0], absolute[2]):
                    u, v = point.x, -point.z if normal.y > 0 else point.z
                elif absolute[0] >= absolute[2]:
                    u, v = -point.z if normal.x > 0 else point.z, point.y
                else:
                    u, v = point.x if normal.z > 0 else -point.x, point.y
            result.append((float(u / tile_size), float(v / tile_size)))
        return result

    @staticmethod
    def _polygon_normal(points: list[glm.vec3]) -> glm.vec3:
        normal = glm.cross(points[1] - points[0], points[2] - points[0])
        if glm.length(normal) < 1e-8:
            return glm.vec3(0.0, 1.0, 0.0)
        return glm.normalize(normal)

    @staticmethod
    def _tangent_basis(
        points: list[glm.vec3],
        uvs: list[tuple[float, float]],
        normal: glm.vec3,
    ) -> tuple[glm.vec3, glm.vec3]:
        edge1 = points[1] - points[0]
        edge2 = points[2] - points[0]
        delta1 = glm.vec2(
            uvs[1][0] - uvs[0][0],
            uvs[1][1] - uvs[0][1],
        )
        delta2 = glm.vec2(
            uvs[2][0] - uvs[0][0],
            uvs[2][1] - uvs[0][1],
        )
        determinant = delta1.x * delta2.y - delta2.x * delta1.y
        if abs(determinant) < 1e-8:
            axis = (
                glm.vec3(1.0, 0.0, 0.0)
                if abs(normal.x) < 0.9
                else glm.vec3(0.0, 0.0, 1.0)
            )
            tangent = glm.normalize(glm.cross(axis, normal))
            return tangent, glm.normalize(glm.cross(normal, tangent))

        reciprocal = 1.0 / determinant
        tangent = (edge1 * delta2.y - edge2 * delta1.y) * reciprocal
        tangent -= normal * glm.dot(normal, tangent)
        if glm.length(tangent) < 1e-8:
            tangent = glm.vec3(1.0, 0.0, 0.0)
        tangent = glm.normalize(tangent)
        bitangent = glm.cross(normal, tangent)
        if glm.dot(bitangent, edge2 * delta1.x - edge1 * delta2.x) < 0.0:
            bitangent = -bitangent
        return tangent, glm.normalize(bitangent)
