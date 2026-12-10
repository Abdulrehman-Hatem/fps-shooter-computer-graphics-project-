"""Load the PSX enemy and pickup meshes plus their Blockbench rigs.

The assets are plain ``.obj`` geometry (positions, normals, UVs) with a
``.bbmodel`` file that supplies the bone hierarchy and baked animation clips.
Everything here is pure Python/numpy and safe to import without a GL context.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = ROOT / "assets" / "models" / "psx"

ENEMY_MODEL_FILES: dict[str, str] = {
    "melee": "melee_buff_zombie",
    "ranged": "ranged_suit_zombie",
    "exploder": "exploder_tank_zombie",
}
PICKUP_MODEL_FILES: dict[str, str] = {
    "ammo": "ammo_drop_cartridge",
    "health": "health_drop_plus",
}
STATE_TO_CLIP: dict[str, str] = {
    "idle": "idle",
    "walk": "walk",
    "attack": "attack",
    "hit": "hit",
    "die": "death",
}
BBMODEL_UNIT = 1.0 / 16.0


@dataclass(frozen=True)
class Bone:
    name: str
    parent: int | None
    pivot: tuple[float, float, float]


@dataclass(frozen=True)
class AnimationClip:
    name: str
    length: float
    loop: str
    # node name -> channel ("rotation" | "position") -> ((time, (x, y, z)), ...)
    tracks: dict[str, dict[str, tuple[tuple[float, tuple[float, float, float]], ...]]]


@dataclass(frozen=True)
class EnemyAsset:
    kind: str
    bones: tuple[Bone, ...]
    meshes: dict[str, np.ndarray]
    clips: dict[str, AnimationClip]
    texture_path: Path


@dataclass(frozen=True)
class MeshAsset:
    vertices: np.ndarray
    texture_path: Path
    min_bound: tuple[float, float, float]
    max_bound: tuple[float, float, float]


def _resolve_index(value: str, count: int) -> int:
    index = int(value)
    return index - 1 if index > 0 else count + index


def load_obj_groups(path: Path) -> dict[str, np.ndarray]:
    """Parse an OBJ into ``(count, 8)`` interleaved triangle arrays.

    Each row is ``(x, y, z, nx, ny, nz, u, v)``. The source files use the
    standard OBJ bottom-left UV origin while the renderer uploads textures
    top-row-first, so ``v`` is flipped here to match the PNG orientation
    (verified against the accompanying glTF files).
    """
    positions: list[tuple[float, float, float]] = []
    texcoords: list[tuple[float, float]] = []
    normals: list[tuple[float, float, float]] = []
    group_faces: dict[str, list[tuple[tuple[int, int, int], ...]]] = {}
    current = "default"

    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("o ") or line.startswith("g "):
                current = line.split(None, 1)[1].strip()
                group_faces.setdefault(current, [])
                continue
            if line.startswith("v "):
                parts = line.split()
                positions.append((
                    float(parts[1]),
                    float(parts[2]),
                    float(parts[3]),
                ))
                continue
            if line.startswith("vt "):
                parts = line.split()
                texcoords.append((float(parts[1]), float(parts[2])))
                continue
            if line.startswith("vn "):
                parts = line.split()
                normals.append((
                    float(parts[1]),
                    float(parts[2]),
                    float(parts[3]),
                ))
                continue
            if not line.startswith("f "):
                continue
            face = []
            for token in line.split()[1:]:
                pieces = token.split("/")
                vertex_index = _resolve_index(pieces[0], len(positions))
                uv_index = (
                    _resolve_index(pieces[1], len(texcoords))
                    if len(pieces) > 1 and pieces[1]
                    else -1
                )
                normal_index = (
                    _resolve_index(pieces[2], len(normals))
                    if len(pieces) > 2 and pieces[2]
                    else -1
                )
                face.append((vertex_index, uv_index, normal_index))
            if len(face) < 3:
                continue
            group_faces.setdefault(current, [])
            for index in range(1, len(face) - 1):
                group_faces[current].append((face[0], face[index], face[index + 1]))

    groups: dict[str, np.ndarray] = {}
    for name, faces in group_faces.items():
        if not faces:
            continue
        vertices: list[float] = []
        for triangle in faces:
            for vertex_index, uv_index, normal_index in triangle:
                position = positions[vertex_index]
                normal = (
                    normals[normal_index]
                    if 0 <= normal_index < len(normals)
                    else (0.0, 1.0, 0.0)
                )
                uv = (
                    texcoords[uv_index]
                    if 0 <= uv_index < len(texcoords)
                    else (0.0, 0.0)
                )
                vertices.extend((
                    position[0], position[1], position[2],
                    normal[0], normal[1], normal[2],
                    uv[0], 1.0 - uv[1],
                ))
        groups[name] = np.asarray(vertices, dtype=np.float32).reshape(-1, 8)
    if not groups:
        raise ValueError(f"No triangle geometry found in {path}")
    return groups


def _read_bbmodel(path: Path) -> dict:
    import json

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _walk_outliner(
    items: list,
    parent: int | None = None,
    parent_origin: tuple[float, float, float] | None = None,
    bones: list[Bone] | None = None,
    origins: dict[str, tuple[float, float, float]] | None = None,
    groups_by_uuid: dict[str, str] | None = None,
) -> tuple[list[Bone], dict[str, tuple[float, float, float]], dict[str, str]]:
    if bones is None:
        bones = []
    if origins is None:
        origins = {}
    if groups_by_uuid is None:
        groups_by_uuid = {}

    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name", "")
        origin = tuple(float(value) for value in item.get("origin", (0.0, 0.0, 0.0)))
        if parent_origin is None:
            pivot = tuple(value * BBMODEL_UNIT for value in origin)
        else:
            pivot = tuple(
                (origin[axis] - parent_origin[axis]) * BBMODEL_UNIT
                for axis in range(3)
            )
        index = len(bones)
        bones.append(Bone(name=name, parent=parent, pivot=pivot))
        origins[name] = origin
        uuid = item.get("uuid")
        if uuid:
            groups_by_uuid[uuid] = name
        _walk_outliner(
            item.get("children", []),
            parent=index,
            parent_origin=origin,
            bones=bones,
            origins=origins,
            groups_by_uuid=groups_by_uuid,
        )
    return bones, origins, groups_by_uuid


def _parse_animations(
    data: dict,
    groups_by_uuid: dict[str, str],
) -> dict[str, AnimationClip]:
    clips: dict[str, AnimationClip] = {}
    for animation in data.get("animations", ()):
        tracks: dict[str, dict[str, list[tuple[float, tuple[float, float, float]]]]] = {}
        for animator_uuid, animator in animation.get("animators", {}).items():
            node_name = groups_by_uuid.get(animator_uuid)
            if node_name is None:
                continue
            for keyframe in animator.get("keyframes", ()):
                channel = keyframe.get("channel")
                if channel not in ("rotation", "position"):
                    continue
                points = keyframe.get("data_points") or ()
                if not points:
                    continue
                point = points[0]
                values = (
                    float(point.get("x", 0.0)),
                    float(point.get("y", 0.0)),
                    float(point.get("z", 0.0)),
                )
                if channel == "rotation":
                    values = tuple(np.deg2rad(value) for value in values)
                else:
                    values = tuple(value * BBMODEL_UNIT for value in values)
                tracks.setdefault(node_name, {}).setdefault(channel, []).append(
                    (float(keyframe.get("time", 0.0)), values)
                )
        if not tracks:
            continue
        for channels in tracks.values():
            for channel, keys in channels.items():
                keys.sort(key=lambda entry: entry[0])
                channels[channel] = tuple(keys)
        name = str(animation.get("name", "")).lower()
        clips[name] = AnimationClip(
            name=name,
            length=float(animation.get("length", 1.0)) or 1.0,
            loop=str(animation.get("loop", "once")),
            tracks={
                node: {channel: tuple(keys) for channel, keys in channels.items()}
                for node, channels in tracks.items()
            },
        )
    return clips


def load_enemy_asset(kind: str) -> EnemyAsset:
    """Load one enemy's geometry, rig, animations, and texture."""
    model_name = ENEMY_MODEL_FILES[kind]
    obj_path = MODELS_DIR / f"{model_name}.obj"
    bbmodel_path = MODELS_DIR / f"{model_name}.bbmodel"
    texture_path = MODELS_DIR / f"{model_name}_texture.png"

    groups = load_obj_groups(obj_path)
    data = _read_bbmodel(bbmodel_path)
    bones, origins, groups_by_uuid = _walk_outliner(data.get("outliner", []))

    meshes: dict[str, np.ndarray] = {}
    for bone in bones:
        vertices = groups.get(bone.name)
        if vertices is None:
            continue
        origin = origins.get(bone.name, (0.0, 0.0, 0.0))
        offset = np.asarray(
            [value * BBMODEL_UNIT for value in origin],
            dtype=np.float32,
        )
        shifted = vertices.copy()
        shifted[:, 0:3] -= offset
        meshes[bone.name] = shifted

    return EnemyAsset(
        kind=kind,
        bones=tuple(bones),
        meshes=meshes,
        clips=_parse_animations(data, groups_by_uuid),
        texture_path=texture_path,
    )


def load_pickup_asset(kind: str) -> MeshAsset:
    """Load and normalise a pickup mesh with its bottom at ``y=0``."""
    model_name = PICKUP_MODEL_FILES[kind]
    obj_path = MODELS_DIR / f"{model_name}.obj"
    texture_path = MODELS_DIR / f"{model_name}_texture.png"
    groups = load_obj_groups(obj_path)
    vertices = np.vstack(list(groups.values()))

    positions = vertices[:, 0:3]
    min_bound = positions.min(axis=0)
    max_bound = positions.max(axis=0)
    center_x = (float(min_bound[0]) + float(max_bound[0])) * 0.5
    center_z = (float(min_bound[2]) + float(max_bound[2])) * 0.5
    bottom = float(min_bound[1])
    vertices[:, 0] -= center_x
    vertices[:, 1] -= bottom
    vertices[:, 2] -= center_z

    shifted_min = vertices[:, 0:3].min(axis=0)
    shifted_max = vertices[:, 0:3].max(axis=0)
    return MeshAsset(
        vertices=vertices,
        texture_path=texture_path,
        min_bound=tuple(float(value) for value in shifted_min),
        max_bound=tuple(float(value) for value in shifted_max),
    )


def _sample_keys(
    keys: tuple[tuple[float, tuple[float, float, float]], ...],
    time: float,
) -> tuple[float, float, float]:
    if not keys:
        return (0.0, 0.0, 0.0)
    if time <= keys[0][0]:
        return keys[0][1]
    if time >= keys[-1][0]:
        return keys[-1][1]
    for index in range(len(keys) - 1):
        time_a, value_a = keys[index]
        time_b, value_b = keys[index + 1]
        if time_a <= time <= time_b:
            span = time_b - time_a
            blend = 0.0 if span <= 1e-9 else (time - time_a) / span
            return tuple(
                value_a[axis] + (value_b[axis] - value_a[axis]) * blend
                for axis in range(3)
            )
    return keys[-1][1]


def sample_enemy_pose(
    asset: EnemyAsset,
    state: str,
    anim_time: float,
) -> dict[str, dict[str, list[float]]]:
    """Return a renderer-compatible pose for the current state and time."""
    pose = {
        bone.name: {
            "pos": [float(bone.pivot[0]), float(bone.pivot[1]), float(bone.pivot[2])],
            "rot": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
        }
        for bone in asset.bones
    }
    clip = asset.clips.get(STATE_TO_CLIP.get(state, state))
    if clip is None:
        return pose

    if clip.loop == "loop":
        sample_time = anim_time % clip.length if clip.length > 0.0 else 0.0
    else:
        sample_time = min(max(anim_time, 0.0), clip.length)

    for node_name, channels in clip.tracks.items():
        entry = pose.get(node_name)
        if entry is None:
            continue
        rotations = channels.get("rotation")
        if rotations:
            entry["rot"] = list(_sample_keys(rotations, sample_time))
        positions = channels.get("position")
        if positions:
            offset = _sample_keys(positions, sample_time)
            entry["pos"] = [
                entry["pos"][axis] + offset[axis] for axis in range(3)
            ]
    return pose
