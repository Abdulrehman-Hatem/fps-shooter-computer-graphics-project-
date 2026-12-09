#!/usr/bin/env python3
"""
PSX / PS1 / PS2 Survival-Horror 3D Asset & Environment Texture Builder (v2 — Anatomical Chiaroscuro & Outward CCW Normals)
Generates:
1. Enemy 1: Melee Buff Amputee Zombie (both arms amputated at mid-bicep with protruding fractured humerus bones, jaw falling off / hanging askew, violent headbutt attack, organic flayed skin exposing muscle striations & ribs, soiled khaki pants, high-contrast head for headshots)
2. Enemy 2: Ranged Skinny Suit Pistol Zombie (gaunt lanky proportions matching reference photo, early stage zombie, roughened-up tattered suit & tie, holds boxy PSX service pistol, high-contrast head for headshots)
3. Enemy 3: Exploder Skinny Tank-Carrier Creature (smaller hunched skinny zombie with visible gaunt screeching head at chest level, carrying a HUGE volatile fuel tank in the headshot slot that explodes in 1 hit)
4. Health Drop: 3D Floating Plus Sign (crisp flat-faced chamfered 3D medical cross `+` with gritty enamel & blood-specked dithering)
5. Ammo Drop: 3D Revolver Ammo Cartridge / Speedloader Cluster (6 detailed .357 brass revolver cartridges with copper hollow-point tips in a fluted speedloader ring)
6. Environment Textures: 5 Distinct Floors x 6 Surface & In-Between Types (Wall, Floor, Ceiling, Trim/In-Between Molding, Pillar/Support, Door/Bulkhead) = 30 PSX textures + 6Shooter base textures.
"""

import json
import math
import os
import struct
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

BASE_DIR = Path("/working_dir/c_81222ff869180f9b")
INTER_DIR = BASE_DIR / "artifacts/file_generation/ttl=63d/intermediate"
OUT_DIR = BASE_DIR / "artifacts/file_generation/ttl=63d/output"
PACK_DIR = INTER_DIR / "psx_asset_pack"

INTER_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)
PACK_DIR.mkdir(parents=True, exist_ok=True)

BAYER_4X4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    / 16.0
    - 0.5
)


def psx_quantize_dither(img_rgb: np.ndarray, levels: int = 24, dither_strength: float = 11.0) -> np.ndarray:
    """Applies authentic PS1 ordered 4x4 Bayer dithering and 15-bit RGB555 color quantization."""
    h, w, _ = img_rgb.shape
    bayer = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w, None]
    dithered = np.clip(img_rgb.astype(np.float32) + bayer * dither_strength, 0.0, 255.0)
    step = 255.0 / (levels - 1)
    quantized = np.round(dithered / step) * step
    return np.clip(quantized, 0, 255).astype(np.uint8)


def hash_noise_2d(h: int, w: int, scale: int = 1, seed: int = 42) -> np.ndarray:
    """Tileable multi-scale noise in [0, 1]."""
    rng = np.random.RandomState(seed)
    gh = max(2, h // scale)
    gw = max(2, w // scale)
    grid = rng.rand(gh, gw).astype(np.float32)
    yy = np.linspace(0, gh, h, endpoint=False)
    xx = np.linspace(0, gw, w, endpoint=False)
    yi = np.floor(yy).astype(int) % gh
    xi = np.floor(xx).astype(int) % gw
    yf = (yy - np.floor(yy))[:, None]
    xf = (xx - np.floor(xx))[None, :]
    yi1 = (yi + 1) % gh
    xi1 = (xi + 1) % gw

    v00 = grid[yi[:, None], xi[None, :]]
    v10 = grid[yi[:, None], xi1[None, :]]
    v01 = grid[yi1[:, None], xi[None, :]]
    v11 = grid[yi1[:, None], xi1[None, :]]
    uf = xf * xf * (3 - 2 * xf)
    vf = yf * yf * (3 - 2 * yf)
    top = v00 * (1 - uf) + v10 * uf
    bot = v01 * (1 - uf) + v11 * uf
    return top * (1 - vf) + bot * vf


def fbm_noise(h: int, w: int, seed: int = 100) -> np.ndarray:
    """Multi-octave seamless fBm grunge noise."""
    return (
        0.50 * hash_noise_2d(h, w, scale=16, seed=seed)
        + 0.25 * hash_noise_2d(h, w, scale=8, seed=seed + 1)
        + 0.15 * hash_noise_2d(h, w, scale=4, seed=seed + 2)
        + 0.10 * hash_noise_2d(h, w, scale=1, seed=seed + 3)
    )


def _normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 1e-8 else np.array([0.0, 1.0, 0.0], dtype=np.float32)


class PartMesh:
    """Represents a rigid anatomical part connected to a named bone/pivot."""

    def __init__(self, name: str, pivot: tuple, parent: str = None):
        self.name = name
        self.pivot = np.array(pivot, dtype=np.float32)
        self.parent = parent
        self.positions = []
        self.normals = []
        self.uvs = []
        self.triangles = []


def _append_outward_tri(part: PartMesh, i0: int, i1: int, i2: int):
    """Appends triangle (i0, i1, i2) ensuring counter-clockwise outward winding relative to vertex normals."""
    p0 = part.positions[i0]
    p1 = part.positions[i1]
    p2 = part.positions[i2]
    avg_n = part.normals[i0] + part.normals[i1] + part.normals[i2]
    fn = np.cross(p1 - p0, p2 - p0)
    if float(np.dot(fn, avg_n)) < 0.0:
        part.triangles.append((i0, i2, i1))
    else:
        part.triangles.append((i0, i1, i2))


def add_lofted_limb(
    part: PartMesh,
    rings: list,
    uv_rect: tuple,
    cap_start: bool = True,
    cap_end: bool = True,
):
    """
    Lofts a faceted low-poly mesh through `rings` with seam-free Front/Back UV islands
    and guaranteed outward-facing CCW triangle winding.
    """
    u0, v0, u1, v1 = uv_rect
    u_mid = 0.5 * (u0 + u1)
    pad_u = (u1 - u0) * 0.03
    pad_v = (v1 - v0) * 0.03

    f_u0, f_u1 = u0 + pad_u, u_mid - pad_u * 0.5
    b_u0, b_u1 = u_mid + pad_u * 0.5, u1 - pad_u
    sv0, sv1 = v0 + pad_v, v1 - pad_v

    num_rings = len(rings)
    n_sides = len(rings[0])
    half = n_sides // 2

    centers = [np.mean(np.array(r, dtype=np.float32), axis=0) for r in rings]

    # FRONT half (indices 0 .. half)
    front_grid = []
    for r_idx, ring in enumerate(rings):
        v_coord = sv0 + (sv1 - sv0) * (1.0 - r_idx / max(1, num_rings - 1))
        row_indices = []
        for s_idx in range(half + 1):
            p = np.array(ring[s_idx % n_sides], dtype=np.float32)
            n = _normalize(p - centers[r_idx])
            u_coord = f_u1 - (f_u1 - f_u0) * (s_idx / max(1, half))
            idx = len(part.positions)
            part.positions.append(p)
            part.normals.append(n)
            part.uvs.append(np.array([u_coord, v_coord], dtype=np.float32))
            row_indices.append(idx)
        front_grid.append(row_indices)

    for r_idx in range(num_rings - 1):
        for s_idx in range(half):
            i00 = front_grid[r_idx][s_idx]
            i10 = front_grid[r_idx][s_idx + 1]
            i01 = front_grid[r_idx + 1][s_idx]
            i11 = front_grid[r_idx + 1][s_idx + 1]
            _append_outward_tri(part, i00, i10, i11)
            _append_outward_tri(part, i00, i11, i01)

    # BACK half (indices half .. n_sides)
    back_grid = []
    for r_idx, ring in enumerate(rings):
        v_coord = sv0 + (sv1 - sv0) * (1.0 - r_idx / max(1, num_rings - 1))
        row_indices = []
        for k in range(n_sides - half + 1):
            s_idx = (half + k) % n_sides
            p = np.array(ring[s_idx], dtype=np.float32)
            n = _normalize(p - centers[r_idx])
            u_coord = b_u0 + (b_u1 - b_u0) * (k / max(1, n_sides - half))
            idx = len(part.positions)
            part.positions.append(p)
            part.normals.append(n)
            part.uvs.append(np.array([u_coord, v_coord], dtype=np.float32))
            row_indices.append(idx)
        back_grid.append(row_indices)

    for r_idx in range(num_rings - 1):
        for k in range(n_sides - half):
            i00 = back_grid[r_idx][k]
            i10 = back_grid[r_idx][k + 1]
            i01 = back_grid[r_idx + 1][k]
            i11 = back_grid[r_idx + 1][k + 1]
            _append_outward_tri(part, i00, i10, i11)
            _append_outward_tri(part, i00, i11, i01)

    if cap_start:
        c0 = centers[0]
        n0 = _normalize(centers[0] - centers[min(1, num_rings - 1)])
        c_idx = len(part.positions)
        part.positions.append(c0)
        part.normals.append(n0)
        part.uvs.append(np.array([0.5 * (f_u0 + f_u1), sv1], dtype=np.float32))
        cap_verts = []
        for s_idx in range(n_sides):
            p = np.array(rings[0][s_idx], dtype=np.float32)
            ang = 2.0 * math.pi * s_idx / n_sides
            cu = 0.5 * (f_u0 + f_u1) + 0.08 * (f_u1 - f_u0) * math.cos(ang)
            cv = sv1 - 0.08 * (sv1 - sv0) * (0.5 + 0.5 * math.sin(ang))
            idx = len(part.positions)
            part.positions.append(p)
            part.normals.append(n0)
            part.uvs.append(np.array([cu, cv], dtype=np.float32))
            cap_verts.append(idx)
        for s_idx in range(n_sides):
            _append_outward_tri(part, c_idx, cap_verts[s_idx], cap_verts[(s_idx + 1) % n_sides])

    if cap_end:
        c1 = centers[-1]
        n1 = _normalize(centers[-1] - centers[max(0, num_rings - 2)])
        c_idx = len(part.positions)
        part.positions.append(c1)
        part.normals.append(n1)
        part.uvs.append(np.array([0.5 * (f_u0 + f_u1), sv0], dtype=np.float32))
        cap_verts = []
        for s_idx in range(n_sides):
            p = np.array(rings[-1][s_idx], dtype=np.float32)
            ang = 2.0 * math.pi * s_idx / n_sides
            cu = 0.5 * (f_u0 + f_u1) + 0.08 * (f_u1 - f_u0) * math.cos(ang)
            cv = sv0 + 0.08 * (sv1 - sv0) * (0.5 + 0.5 * math.sin(ang))
            idx = len(part.positions)
            part.positions.append(p)
            part.normals.append(n1)
            part.uvs.append(np.array([cu, cv], dtype=np.float32))
            cap_verts.append(idx)
        for s_idx in range(n_sides):
            _append_outward_tri(part, c_idx, cap_verts[s_idx], cap_verts[(s_idx + 1) % n_sides])


def make_anatomical_ring(
    cx: float,
    cy: float,
    cz: float,
    rx: float,
    rz_front: float,
    rz_back: float,
    n_sides: int = 10,
    pinch_x: float = 0.0,
    chest_groove: float = 0.0,
    back_arch: float = 0.0,
    rot_x: float = 0.0,
    rot_z: float = 0.0,
    boxiness: float = 0.0,
) -> list:
    """
    Creates an N-sided low-poly anatomical or chamfered-box cross-section ring around (cx, cy, cz).
    If `boxiness > 0`, blends the circle toward a flat-sided chamfered box (perfect for PSX weapons & 3D Plus Sign).
    """
    pts = []
    cx_r, sx_r = math.cos(rot_x), math.sin(rot_x)
    cz_r, sz_r = math.cos(rot_z), math.sin(rot_z)
    for i in range(n_sides):
        ang = 2.0 * math.pi * i / n_sides
        ca = math.cos(ang)
        sa = math.sin(ang)
        if boxiness > 0.0:
            m = max(abs(ca), abs(sa), 1e-6)
            sq_c = ca / m
            sq_s = sa / m
            ca = (1.0 - boxiness) * ca + boxiness * sq_c
            sa = (1.0 - boxiness) * sa + boxiness * sq_s
        rz = rz_front if sa >= 0.0 else rz_back
        local_x = ca * rx * (1.0 + pinch_x * sa)
        local_z = sa * rz
        if sa > 0.3 and chest_groove != 0.0:
            center_factor = max(0.0, 1.0 - (ca / 0.45) ** 2)
            local_z -= chest_groove * center_factor
        if sa < -0.3 and back_arch != 0.0:
            center_factor = max(0.0, 1.0 - (ca / 0.45) ** 2)
            local_z += back_arch * center_factor
        local_y = 0.0
        y1 = local_y * cx_r - local_z * sx_r
        z1 = local_y * sx_r + local_z * cx_r
        x2 = local_x * cz_r - y1 * sz_r
        y2 = local_x * sz_r + y1 * cz_r
        pts.append((cx + x2, cy + y2, cz + z1))
    return pts


def recompute_faceted_normals(part: PartMesh, smooth_blend: float = 0.32):
    """Computes crisp low-poly PSX outward normals."""
    if not part.triangles:
        return
    pos = np.array(part.positions, dtype=np.float32)
    accum = np.zeros_like(pos)
    for i0, i1, i2 in part.triangles:
        v0, v1, v2 = pos[i0], pos[i1], pos[i2]
        fn = np.cross(v1 - v0, v2 - v0)
        norm = np.linalg.norm(fn)
        if norm > 1e-9:
            fn = fn / norm
        accum[i0] += fn
        accum[i1] += fn
        accum[i2] += fn
    for idx in range(len(part.normals)):
        n_orig = part.normals[idx]
        n_face = _normalize(accum[idx])
        part.normals[idx] = _normalize((1.0 - smooth_blend) * n_face + smooth_blend * n_orig)


# ==============================================================================
# HELPER: SHARED PS1 ANATOMICAL FACE, HAIR, HAND & VISCERAL JAGGED GORE PAINTERS
# ==============================================================================
def compute_jagged_slash_field(
    u: np.ndarray,
    v: np.ndarray,
    grunge: np.ndarray,
    fine: np.ndarray,
    segments: list,
    width: float = 0.022,
) -> tuple:
    """
    Computes an organic, irregular, jagged gore gash & arterial blood spurt field along
    a list of line segments `[(u0, v0, u1, v1, w_scale), ...]`.
    Uses domain-warped coordinates so wounds are NEVER circular or oval!
    Returns (core_wound_mask, torn_rim_mask, arterial_spurt_mask, wound_depth_01).
    """
    # Domain-warp U and V with multi-scale noise so lines fracture into jagged flesh tears
    wu = u + 0.026 * (grunge - 0.5) + 0.012 * (fine - 0.5)
    wv = v + 0.026 * (grunge - 0.5) - 0.012 * (fine - 0.5)

    min_dist = np.full_like(u, 999.0)
    for u0, v0, u1, v1, w_sc in segments:
        dx = u1 - u0
        dy = v1 - v0
        seg_len2 = max(1e-6, dx * dx + dy * dy)
        t = np.clip(((wu - u0) * dx + (wv - v0) * dy) / seg_len2, 0.0, 1.0)
        px = u0 + t * dx
        py = v0 + t * dy
        # Taper width at ends of slash so every gash has sharp torn tips
        taper = 0.35 + 0.65 * np.sin(t * math.pi)
        d = np.sqrt((wu - px) ** 2 + (wv - py) ** 2) / np.maximum(1e-4, width * w_sc * taper)
        min_dist = np.minimum(min_dist, d)

    core_wound = min_dist < 1.0
    torn_rim = (min_dist >= 1.0) & (min_dist < 1.45)

    # High-velocity directional arterial blood spurts & gravity drip trails below the gashes
    spurt_angle = np.sin((u * 190.0 + v * 140.0 + grunge * 8.0))
    drip_streaks = np.sin(u * 260.0 + grunge * 5.0) > 0.35
    arterial_spurt = (
        ~core_wound
        & (
            ((min_dist < 2.6) & (spurt_angle > 0.25) & (grunge > 0.44))
            | ((min_dist < 3.4) & drip_streaks & (grunge > 0.52) & (fine > 0.35))
        )
    )
    depth = np.clip(1.0 - min_dist, 0.0, 1.0)
    return core_wound, torn_rim, arterial_spurt, depth


def paint_zombie_hand_island(
    img: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
    grunge: np.ndarray,
    fine: np.ndarray,
    rect: tuple,
    pale_rgb: tuple = (186.0, 164.0, 196.0),
    dark_rgb: tuple = (54.0, 34.0, 66.0),
):
    """
    Paints a detailed PS1 zombie hand texture inside `rect = (u0, v0, u1, v1)`:
    - Vertical dark inter-finger shadow crevices separating the 4 fingers & thumb
    - Pale bony extensor tendons running down the back of the hand
    - Dark bruised knuckle ridges across mid-hand
    - Blood-stained necrotic fingernails and fingertips at the bottom of the hand island
    """
    u0, v0, u1, v1 = rect
    mask = (u >= u0) & (u < u1) & (v >= v0) & (v < v1)
    hu = (u - u0) / max(1e-5, u1 - u0)  # 0..1 across width (front & back halves)
    hv = (v - v0) / max(1e-5, v1 - v0)  # 0..1 from fingertip (0) to wrist (1)

    # Repeat 4 finger columns across each half (front half 0..0.5, back half 0.5..1.0)
    half_u = (hu * 2.0) % 1.0
    finger_wave = np.sin(half_u * 4.0 * math.pi)  # 4 distinct finger ridges
    is_crevice = (hv < 0.58) & (np.abs(finger_wave) < 0.28)

    # Knuckle ridge shadow & highlight bands at hv ~ 0.55 and hv ~ 0.32
    knuckle_band = np.exp(-(((hv - 0.55) / 0.06) ** 2)) + 0.7 * np.exp(-(((hv - 0.32) / 0.05) ** 2))
    tendon_ridge = np.clip(np.abs(finger_wave), 0.0, 1.0)

    shade = np.clip(0.45 + 0.42 * tendon_ridge + 0.18 * knuckle_band, 0.15, 1.1)
    for c in range(3):
        col = dark_rgb[c] + (pale_rgb[c] - dark_rgb[c]) * shade
        img[mask, c] = col[mask] * (0.75 + 0.35 * grunge[mask]) + (fine[mask] - 0.5) * 14.0

    # Deep dark gap between fingers so the hand NEVER looks like a solid block/stub!
    img[mask & is_crevice] = np.array([18.0, 12.0, 22.0])

    # Blood-caked necrotic fingertips & dark fingernails (hv < 0.24)
    fingertips = mask & (hv < 0.24) & ~is_crevice
    for c, b_val in enumerate([116.0, 18.0, 26.0]):
        img[fingertips, c] = b_val * (0.65 + 0.45 * grunge[fingertips])
    nails = mask & (hv < 0.13) & (np.abs(finger_wave) > 0.55)
    img[nails] = np.array([34.0, 20.0, 26.0])


def paint_psx_zombie_face_island(
    img: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
    grunge: np.ndarray,
    fine: np.ndarray,
    u_center: float,
    v_top: float,
    v_bot: float,
    u_max: float,
    pale_rgb: tuple = (196.0, 178.0, 208.0),
    shadow_rgb: tuple = (58.0, 38.0, 72.0),
    jaw_missing: bool = False,
    has_hair: bool = True,
):
    """
    Paints an authentic PS1 survival-horror zombie face.
    - When `has_hair=False` (Enemy 1 Melee Buff): completely bald, bruised, battle-scarred necrotic cranium
      with dark cranial sutures and jagged scalp blood spurts (zero hair!).
    - When `has_hair=True` (Enemy 2 Ranged Suit): natural scalp-hugging dark matted hair with a jagged widow's-peak
      and temple strands painted directly onto the skull (no clunky side tubes!).
    """
    mask = (u < u_max) & (v >= v_top) & (v < v_bot)
    vh = (v - v_top) / max(1e-5, (v_bot - v_top))
    du = (u - u_center) / 0.11

    radial = np.clip(1.0 - 0.38 * (du ** 2) - 0.22 * ((vh - 0.42) ** 2), 0.35, 1.05)
    cheek_sink = np.exp(-(((np.abs(du) - 0.62) / 0.25) ** 2 + ((vh - 0.64) / 0.16) ** 2))
    brow_highlight = np.exp(-(((vh - 0.32) / 0.08) ** 2)) * np.exp(-((du / 0.75) ** 2))
    cheek_highlight = np.exp(-(((np.abs(du) - 0.52) / 0.20) ** 2 + ((vh - 0.50) / 0.08) ** 2))
    nose_highlight = np.exp(-((du / 0.14) ** 2)) * np.exp(-(((vh - 0.46) / 0.16) ** 2))

    shade = np.clip(
        radial - 0.28 * cheek_sink + 0.18 * brow_highlight + 0.15 * cheek_highlight + 0.22 * nose_highlight,
        0.18,
        1.15,
    )

    for c in range(3):
        base_c = shadow_rgb[c] + (pale_rgb[c] - shadow_rgb[c]) * shade
        img[mask, c] = base_c[mask] * (0.76 + 0.34 * grunge[mask]) + (fine[mask] - 0.5) * 15.0

    # Deep Sunken Orbital Eye Sockets
    eye_l_d = ((du + 0.38) / 0.24) ** 2 + ((vh - 0.42) / 0.11) ** 2
    eye_r_d = ((du - 0.38) / 0.24) ** 2 + ((vh - 0.42) / 0.11) ** 2
    eye_field = np.exp(-1.6 * np.minimum(eye_l_d, eye_r_d))
    for c, dark_val in enumerate([16.0, 10.0, 22.0]):
        img[mask, c] = img[mask, c] * (1.0 - 0.88 * eye_field[mask]) + dark_val * (0.88 * eye_field[mask])

    # Jagged necrotic tear/blood streaks below eyes
    tear_streak = (np.abs(np.abs(du) - 0.38) < 0.08) & (vh > 0.45) & (vh < 0.78) & (grunge > 0.42)
    img[mask & tear_streak] *= 0.60

    # Nostril cavities
    nostril_d = ((np.abs(du) - 0.11) / 0.08) ** 2 + ((vh - 0.58) / 0.045) ** 2
    nostril_f = np.exp(-1.8 * nostril_d)
    img[mask] *= (1.0 - 0.65 * nostril_f[mask, None])

    # Exposed Stained Teeth & Gums
    mouth_mask = mask & (np.abs(du) < 0.48) & (vh >= 0.66) & (vh < 0.84)
    img[mouth_mask] = np.array([42.0, 12.0, 18.0])
    tooth_band = mask & (np.abs(du) < 0.42) & (vh >= 0.68) & (vh < 0.79)
    tooth_wave = np.cos(du * 7.5 * math.pi)
    is_tooth = tooth_band & (tooth_wave > -0.35)
    tooth_shade = np.clip(0.75 + 0.25 * tooth_wave, 0.5, 1.0)
    img[is_tooth, 0] = 228.0 * tooth_shade[is_tooth] * (0.82 + 0.25 * grunge[is_tooth])
    img[is_tooth, 1] = 212.0 * tooth_shade[is_tooth] * (0.82 + 0.25 * grunge[is_tooth])
    img[is_tooth, 2] = 168.0 * tooth_shade[is_tooth] * (0.82 + 0.25 * grunge[is_tooth])

    if jaw_missing:
        # Irregular jagged blood spurts & torn gum tissue across lower face
        gore_mouth = mask & (vh >= 0.75 - 0.06 * grunge) & (np.abs(du) < 0.78)
        for c, b_val in enumerate([136.0, 16.0, 24.0]):
            img[gore_mouth, c] = b_val * (0.55 + 0.60 * grunge[gore_mouth])

    if has_hair:
        # Natural scalp-hugging dark hair: jagged hairline across upper forehead/temples + full back scalp
        strand_jag = 0.07 * np.sin(u * 220.0 + grunge * 5.0) + 0.04 * np.cos(u * 390.0)
        front_hairline = (u < u_max * 0.50) & (
            (vh < 0.16 + strand_jag)
            | ((np.abs(du) > 0.72) & (vh < 0.48 + strand_jag))
        )
        back_hair = (u >= u_max * 0.50) & (vh < 0.82 + strand_jag)
        hair_mask = mask & (front_hairline | back_hair)
        hair_tex = 0.55 + 0.45 * np.sin(u * 210.0 + grunge * 6.0)
        for c, h_val in enumerate([24.0, 19.0, 28.0]):
            img[hair_mask, c] = h_val * hair_tex[hair_mask]
    else:
        # Bald scarred cranium for Melee Buff Enemy: pale bruised back-of-skull + jagged scalp slash & blood spurts
        back_skull = mask & (u >= u_max * 0.50)
        ub_du = (u - u_max * 0.75) / 0.11
        back_radial = np.clip(0.95 - 0.35 * (ub_du ** 2) - 0.22 * ((vh - 0.45) ** 2), 0.35, 1.0)
        for c in range(3):
            b_col = shadow_rgb[c] + (pale_rgb[c] - shadow_rgb[c]) * back_radial
            img[back_skull, c] = b_col[back_skull] * (0.76 + 0.34 * grunge[back_skull]) + (fine[back_skull] - 0.5) * 14.0
        # Jagged diagonal cranial gash & blood spurt on bald temple/crown
        scalp_w, _, scalp_spurt, _ = compute_jagged_slash_field(
            u, v, grunge, fine,
            [(u_center + 0.03, v_top + 0.03, u_center + 0.08, v_top + 0.09, 0.7),
             (u_max * 0.70, v_top + 0.05, u_max * 0.82, v_top + 0.14, 0.8)],
            width=0.012,
        )
        img[mask & (scalp_w | scalp_spurt), 0] = 132.0 * grunge[mask & (scalp_w | scalp_spurt)] + 30.0
        img[mask & (scalp_w | scalp_spurt), 1] = 16.0
        img[mask & (scalp_w | scalp_spurt), 2] = 24.0


# ==============================================================================
# PART 2: ENEMY 1 — MELEE BUFF AMPUTEE ZOMBIE (BALD, ASYMMETRICAL ARMS, JAGGED GORE)
# ==============================================================================
def build_melee_buff_enemy():
    """
    Enemy 1:
    - Bald, scarred pale skull (no clunky hair!) + gaping unhinged lower jaw hanging askew
    - Asymmetrical amputated arms:
      * Right arm (`side = -1.0`): cut high at mid-bicep (`y = 1.31`) with a short jagged humerus bone spike.
      * Left arm (`side = +1.0`): longer arm cut AFTER the elbow (`y = 1.03, z = 0.14`) with a bent elbow joint and twin jagged radius/ulna forearm bone spikes!
    - Irregular jagged flayed muscle gashes and blood spurts (zero circular wounds)
    """
    parts = {}

    # 1. Pelvis (soiled khaki trousers hip block)
    pelvis = PartMesh("Pelvis", pivot=(0.0, 0.94, 0.0), parent=None)
    pelvis_rings = [
        make_anatomical_ring(0.0, 0.84, 0.00, rx=0.22, rz_front=0.14, rz_back=0.16, n_sides=10),
        make_anatomical_ring(0.0, 0.93, 0.00, rx=0.24, rz_front=0.16, rz_back=0.17, n_sides=10),
        make_anatomical_ring(0.0, 1.02, 0.01, rx=0.23, rz_front=0.15, rz_back=0.15, n_sides=10),
    ]
    add_lofted_limb(pelvis, pelvis_rings, (0.02, 0.36, 0.48, 0.54))
    parts["Pelvis"] = pelvis

    # 2. Torso (Buff, heavy muscular chest, lats, abs, thick trapezius + jagged torn flesh flaps)
    torso = PartMesh("Torso", pivot=(0.0, 1.00, 0.0), parent="Pelvis")
    torso_rings = [
        make_anatomical_ring(0.0, 1.00, 0.01, rx=0.21, rz_front=0.15, rz_back=0.14, n_sides=12),
        make_anatomical_ring(0.0, 1.12, 0.02, rx=0.24, rz_front=0.18, rz_back=0.16, n_sides=12, chest_groove=0.015),
        make_anatomical_ring(0.0, 1.26, 0.03, rx=0.28, rz_front=0.21, rz_back=0.19, n_sides=12, chest_groove=0.025, back_arch=0.02),
        make_anatomical_ring(0.0, 1.40, 0.03, rx=0.33, rz_front=0.23, rz_back=0.21, n_sides=12, chest_groove=0.035, back_arch=0.025),
        make_anatomical_ring(0.0, 1.51, 0.01, rx=0.30, rz_front=0.18, rz_back=0.19, n_sides=12, chest_groove=0.015),
        make_anatomical_ring(0.0, 1.59, 0.01, rx=0.13, rz_front=0.12, rz_back=0.13, n_sides=12),
    ]
    add_lofted_limb(torso, torso_rings, (0.50, 0.02, 0.98, 0.43))

    # Jagged triangular peeling skin flap hanging diagonally off the ripped right chest
    flap_rings = [
        make_anatomical_ring(-0.08, 1.20, 0.21, rx=0.018, rz_front=0.015, rz_back=0.015, n_sides=6, rot_x=0.45, rot_z=-0.35),
        make_anatomical_ring(-0.13, 1.29, 0.22, rx=0.055, rz_front=0.020, rz_back=0.018, n_sides=6, rot_x=0.25, rot_z=-0.25),
        make_anatomical_ring(-0.16, 1.36, 0.20, rx=0.045, rz_front=0.015, rz_back=0.015, n_sides=6, rot_z=-0.15),
    ]
    add_lofted_limb(torso, flap_rings, (0.52, 0.08, 0.72, 0.22))
    parts["Torso"] = torso

    # 3. Head (Bald angular PSX skull — zero hair meshes! + Gaping unhinged lower jaw hanging down and askew)
    head = PartMesh("Head", pivot=(0.0, 1.58, 0.02), parent="Torso")
    cranium_rings = [
        make_anatomical_ring(0.0, 1.57, 0.02, rx=0.095, rz_front=0.09, rz_back=0.10, n_sides=10),
        make_anatomical_ring(0.0, 1.65, 0.04, rx=0.112, rz_front=0.135, rz_back=0.11, n_sides=10, pinch_x=0.12),
        make_anatomical_ring(0.0, 1.73, 0.04, rx=0.122, rz_front=0.13, rz_back=0.125, n_sides=10, chest_groove=-0.025),
        make_anatomical_ring(0.0, 1.80, 0.04, rx=0.122, rz_front=0.145, rz_back=0.13, n_sides=10),
        make_anatomical_ring(0.0, 1.87, 0.02, rx=0.106, rz_front=0.12, rz_back=0.122, n_sides=10),
        make_anatomical_ring(0.0, 1.92, 0.00, rx=0.066, rz_front=0.08, rz_back=0.088, n_sides=10),
    ]
    add_lofted_limb(head, cranium_rings, (0.02, 0.02, 0.48, 0.24))

    # Gaping unhinged lower jaw hanging slack down onto the upper throat/collarbone, twisted askew
    jaw_rings = [
        make_anatomical_ring(-0.035, 1.46, 0.16, rx=0.052, rz_front=0.045, rz_back=0.035, n_sides=8, rot_x=0.72, rot_z=-0.28),
        make_anatomical_ring(-0.025, 1.53, 0.14, rx=0.082, rz_front=0.065, rz_back=0.045, n_sides=8, rot_x=0.65, rot_z=-0.24),
        make_anatomical_ring(-0.010, 1.61, 0.08, rx=0.092, rz_front=0.045, rz_back=0.045, n_sides=8, rot_x=0.45, rot_z=-0.15),
    ]
    add_lofted_limb(head, jaw_rings, (0.04, 0.24, 0.46, 0.33))
    parts["Head"] = head

    # 4. Special (ASYMMETRICAL Amputated Arms!)
    special = PartMesh("Special", pivot=(0.0, 1.44, 0.0), parent="Torso")

    # RIGHT ARM (`side = -1.0`): Cut HIGH above the elbow (mid-bicep at y = 1.30) with single jagged humerus bone shard
    r_stump_rings = [
        make_anatomical_ring(-0.31, 1.46, 0.01, rx=0.082, rz_front=0.085, rz_back=0.085, n_sides=8, rot_z=-0.22),
        make_anatomical_ring(-0.35, 1.38, 0.02, rx=0.072, rz_front=0.074, rz_back=0.074, n_sides=8, rot_z=-0.25),
        make_anatomical_ring(-0.37, 1.30, 0.03, rx=0.064, rz_front=0.064, rz_back=0.064, n_sides=8, rot_z=-0.28),
    ]
    add_lofted_limb(special, r_stump_rings, (0.52, 0.45, 0.76, 0.56))

    r_bone_rings = [
        make_anatomical_ring(-0.37, 1.31, 0.03, rx=0.028, rz_front=0.028, rz_back=0.028, n_sides=6, rot_z=-0.28),
        make_anatomical_ring(-0.39, 1.23, 0.04, rx=0.023, rz_front=0.024, rz_back=0.021, n_sides=6, rot_z=-0.30),
        make_anatomical_ring(-0.41, 1.15, 0.06, rx=0.006, rz_front=0.011, rz_back=0.006, n_sides=6, rot_z=-0.32),
    ]
    add_lofted_limb(special, r_bone_rings, (0.77, 0.45, 0.98, 0.64))

    # LEFT ARM (`side = +1.0`): LONGER arm — full muscular upper bicep down to the ELBOW (`y = 1.20`),
    # bending slightly forward and severed AFTER the elbow at mid-forearm (`y = 1.03, z = 0.14`)!
    l_arm_rings = [
        # Upper deltoid / shoulder
        make_anatomical_ring(0.31, 1.46, 0.01, rx=0.084, rz_front=0.086, rz_back=0.086, n_sides=8, rot_z=0.18),
        # Mid bicep
        make_anatomical_ring(0.35, 1.33, 0.01, rx=0.074, rz_front=0.078, rz_back=0.076, n_sides=8, rot_z=0.14),
        # Elbow joint (y = 1.20)
        make_anatomical_ring(0.37, 1.20, 0.02, rx=0.066, rz_front=0.068, rz_back=0.072, n_sides=8, rot_x=0.25, rot_z=0.10),
        # Upper forearm muscle belly after the elbow
        make_anatomical_ring(0.38, 1.11, 0.08, rx=0.064, rz_front=0.066, rz_back=0.066, n_sides=8, rot_x=0.45, rot_z=0.08),
        # Jagged severed mid-forearm stump face (y = 1.03, z = 0.14)
        make_anatomical_ring(0.38, 1.03, 0.14, rx=0.054, rz_front=0.056, rz_back=0.056, n_sides=8, rot_x=0.52, rot_z=0.08),
    ]
    add_lofted_limb(special, l_arm_rings, (0.52, 0.45, 0.76, 0.58))

    # Twin fractured forearm bones (Radius & Ulna) jutting out of the longer left forearm stump!
    for b_off_x, b_len in [(-0.018, 0.11), (0.018, 0.085)]:
        forearm_bone = [
            make_anatomical_ring(0.38 + b_off_x, 1.04, 0.13, rx=0.018, rz_front=0.018, rz_back=0.018, n_sides=6, rot_x=0.52),
            make_anatomical_ring(0.38 + b_off_x, 1.04 - b_len * 0.6, 0.13 + b_len * 0.35, rx=0.014, rz_front=0.015, rz_back=0.014, n_sides=6, rot_x=0.52),
            make_anatomical_ring(0.38 + b_off_x, 1.04 - b_len, 0.13 + b_len * 0.60, rx=0.005, rz_front=0.007, rz_back=0.005, n_sides=6, rot_x=0.52),
        ]
        add_lofted_limb(special, forearm_bone, (0.77, 0.45, 0.98, 0.64))

    parts["Special"] = special

    # 5. Legs (Soiled khaki trousers + bare necrotic feet)
    for side, prefix in [(1.0, "Left"), (-1.0, "Right")]:
        x_hip = side * 0.125
        thigh = PartMesh(f"{prefix}Thigh", pivot=(x_hip, 0.88, 0.0), parent="Pelvis")
        thigh_rings = [
            make_anatomical_ring(x_hip * 1.05, 0.48, 0.01, rx=0.095, rz_front=0.10, rz_back=0.10, n_sides=8),
            make_anatomical_ring(x_hip * 1.03, 0.68, 0.01, rx=0.115, rz_front=0.12, rz_back=0.12, n_sides=8),
            make_anatomical_ring(x_hip, 0.89, 0.00, rx=0.125, rz_front=0.13, rz_back=0.13, n_sides=8),
        ]
        add_lofted_limb(thigh, thigh_rings, (0.02, 0.54, 0.48, 0.78))
        parts[f"{prefix}Thigh"] = thigh

        shin = PartMesh(f"{prefix}Shin", pivot=(x_hip * 1.05, 0.48, 0.01), parent=f"{prefix}Thigh")
        shin_rings = [
            make_anatomical_ring(x_hip * 1.08, 0.10, -0.01, rx=0.082, rz_front=0.085, rz_back=0.085, n_sides=8),
            make_anatomical_ring(x_hip * 1.07, 0.28, 0.00, rx=0.092, rz_front=0.095, rz_back=0.10, n_sides=8),
            make_anatomical_ring(x_hip * 1.05, 0.49, 0.01, rx=0.098, rz_front=0.105, rz_back=0.095, n_sides=8),
        ]
        add_lofted_limb(shin, shin_rings, (0.02, 0.56, 0.48, 0.80))

        foot_rings = [
            make_anatomical_ring(x_hip * 1.08, 0.03, -0.04, rx=0.055, rz_front=0.06, rz_back=0.06, n_sides=8),
            make_anatomical_ring(x_hip * 1.08, 0.04, 0.05, rx=0.062, rz_front=0.07, rz_back=0.05, n_sides=8),
            make_anatomical_ring(x_hip * 1.10, 0.025, 0.15, rx=0.068, rz_front=0.04, rz_back=0.04, n_sides=8),
        ]
        add_lofted_limb(shin, foot_rings, (0.04, 0.82, 0.48, 0.98))
        parts[f"{prefix}Shin"] = shin

    for p in parts.values():
        recompute_faceted_normals(p, smooth_blend=0.30)
    return parts


def paint_melee_buff_texture(size: int = 256) -> Image.Image:
    """
    Paints the 256x256 PS1 texture for Enemy 1:
    - Bald scarred necrotic skull (`has_hair=False`)
    - Non-circular jagged diagonal flayed-skin gashes, exposed rib splinters, and radiating arterial blood spurts!
    """
    img = np.zeros((size, size, 3), dtype=np.float32)
    grunge = fbm_noise(size, size, seed=101)
    fine = hash_noise_2d(size, size, scale=2, seed=202)

    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)

    flesh_light = np.array([164.0, 138.0, 172.0])
    flesh_dark = np.array([68.0, 48.0, 82.0])
    for c in range(3):
        img[:, :, c] = (flesh_dark[c] + (flesh_light[c] - flesh_dark[c]) * grunge) + (fine - 0.5) * 16.0

    # --- 1. BALD SCARRED HEAD ISLAND (u: 0.00..0.50, v: 0.00..0.24, has_hair=False) ---
    paint_psx_zombie_face_island(
        img, u, v, grunge, fine,
        u_center=0.135, v_top=0.02, v_bot=0.24, u_max=0.50,
        pale_rgb=(218.0, 204.0, 228.0),
        shadow_rgb=(68.0, 46.0, 82.0),
        jaw_missing=True,
        has_hair=False,
    )

    # Unhinged Hanging Lower Jaw Island (u: 0.02..0.48, v: 0.24..0.34)
    jaw_zone = (u >= 0.02) & (u < 0.48) & (v >= 0.24) & (v < 0.34)
    for c, val in enumerate([124.0, 18.0, 28.0]):
        img[jaw_zone, c] = val * (0.60 + 0.55 * grunge[jaw_zone])
    l_teeth = (u > 0.075) & (u < 0.195) & (v >= 0.244) & (v < 0.268) & (np.cos((u - 0.135) * 75.0 * math.pi) > -0.3)
    img[l_teeth] = np.array([216.0, 196.0, 156.0])

    # --- 2. MUSCULAR TORSO ISLAND (u: 0.50..1.00, v: 0.00..0.44) ---
    torso_mask = (u >= 0.50) & (v < 0.44)
    uf = (u - 0.625) / 0.12
    ub = (u - 0.875) / 0.12
    vt = v / 0.44

    pec_belly = np.exp(-(((np.abs(uf) - 0.45) / 0.32) ** 2 + ((vt - 0.28) / 0.14) ** 2))
    ab_row = np.sin((vt - 0.44) * 3.0 * math.pi) ** 2
    ab_col = np.exp(-(((np.abs(uf) - 0.24) / 0.16) ** 2))
    ab_bellies = np.where((vt > 0.44) & (vt < 0.88), ab_row * ab_col, 0.0)
    rib_ripple = np.where(
        (vt > 0.36) & (vt < 0.74),
        np.exp(-(((np.abs(uf) - 0.70) / 0.22) ** 2)) * (0.5 + 0.5 * np.cos(vt * 11.0 * math.pi)),
        0.0,
    )
    sternum_crease = np.exp(-((uf / 0.09) ** 2)) * np.where((vt > 0.15) & (vt < 0.90), 1.0, 0.0)
    under_pec_crease = np.exp(-(((vt - 0.40 - 0.04 * np.abs(uf)) / 0.035) ** 2)) * np.exp(-((uf / 0.85) ** 2))
    back_spine_crease = np.exp(-((ub / 0.10) ** 2))

    muscle_light = np.clip(
        0.55 + 0.38 * pec_belly + 0.32 * ab_bellies + 0.25 * rib_ripple
        - 0.38 * sternum_crease - 0.42 * under_pec_crease - 0.30 * back_spine_crease,
        0.15, 1.12,
    )

    for c in range(3):
        c_val = flesh_dark[c] + (flesh_light[c] - flesh_dark[c]) * muscle_light
        img[torso_mask, c] = c_val[torso_mask] * (0.74 + 0.38 * grunge[torso_mask]) + (fine[torso_mask] - 0.5) * 16.0

    # VISCERAL NON-CIRCULAR JAGGED GASHES & RADIATING ARTERIAL BLOOD SPURTS!
    slash_segments = [
        # Jagged diagonal chest rip across right pectoral down toward sternum
        (0.535, 0.105, 0.615, 0.215, 1.25),
        (0.555, 0.185, 0.605, 0.125, 0.85),
        # Cross-ripped lower left ribcage & oblique gash
        (0.635, 0.210, 0.715, 0.335, 1.20),
        (0.650, 0.295, 0.705, 0.240, 0.80),
        # Massive jagged V-rip across the upper back scapula & spine
        (0.795, 0.110, 0.885, 0.255, 1.35),
        (0.865, 0.235, 0.945, 0.130, 1.15),
    ]
    core_w, rim_w, spurt_w, w_depth = compute_jagged_slash_field(u, v, grunge, fine, slash_segments, width=0.024)
    wounds = torso_mask & core_w
    peel_rim = torso_mask & rim_w
    spurts = torso_mask & spurt_w

    # Dark ragged skin border & coagulated blood crust
    img[peel_rim] *= 0.42

    # Deep visceral subdermal muscle cavity + jagged bone/tendon flecks inside the slashes
    sinew_n = hash_noise_2d(size, size, scale=4, seed=919)
    muscle_mottle = (0.45 + 0.55 * grunge) * (0.65 + 0.40 * sinew_n) * (0.55 + 0.45 * w_depth)
    img[wounds, 0] = (148.0 * muscle_mottle)[wounds]
    img[wounds, 1] = (16.0 * muscle_mottle)[wounds]
    img[wounds, 2] = (24.0 * muscle_mottle)[wounds]

    # Exposed jagged ivory-yellow rib splinters deep inside the diagonal slashes
    rib_splinters = wounds & (w_depth > 0.38) & (sinew_n > 0.68) & (grunge > 0.48)
    img[rib_splinters, 0] = 196.0 * grunge[rib_splinters]
    img[rib_splinters, 1] = 164.0 * grunge[rib_splinters]
    img[rib_splinters, 2] = 138.0 * grunge[rib_splinters]

    # Radiating arterial blood spurts & long vertical gravity blood drips down the torso
    img[spurts, 0] = 132.0 * (0.6 + 0.4 * grunge[spurts])
    img[spurts, 1] = 12.0
    img[spurts, 2] = 18.0

    # Jagged arterial blood cascade from the unhinged jaw down the neck & upper chest
    neck_drips = torso_mask & (v < 0.08 + 0.09 * (grunge * np.sin(u * 180.0) ** 2)) & (np.abs(u - 0.625) < 0.105)
    for c, b_val in enumerate([118.0, 12.0, 18.0]):
        img[neck_drips, c] = b_val * (0.60 + 0.45 * grunge[neck_drips])

    # --- 3. AMPUTATED ARM STUMPS & FRACTURED BONES (u: 0.50..1.00, v: 0.44..0.65) ---
    stump_mask = (u >= 0.50) & (u < 0.76) & (v >= 0.44) & (v < 0.59)
    stump_v = (v - 0.44) / 0.15
    # Irregular jagged amputation line using high-frequency noise
    jagged_cut = stump_v - 0.18 * (grunge - 0.5) - 0.10 * np.sin(u * 210.0)
    for c in range(3):
        skin_c = flesh_dark[c] + (flesh_light[c] - flesh_dark[c]) * grunge
        cut_c = [132.0, 14.0, 22.0][c] * (0.55 + 0.55 * grunge)
        blend = np.clip((jagged_cut - 0.30) / 0.25, 0.0, 1.0)
        img[stump_mask, c] = (cut_c * (1.0 - blend) + skin_c * blend)[stump_mask]

    bone_mask = (u >= 0.76) & (v >= 0.44) & (v < 0.65)
    bone_v = (v - 0.44) / 0.21
    for c, iv_val in enumerate([226.0, 210.0, 180.0]):
        blood_val = [136.0, 16.0, 24.0][c]
        b_blend = np.clip((bone_v - 0.42 + 0.15 * (grunge - 0.5)) / 0.32, 0.0, 1.0)
        img[bone_mask, c] = ((iv_val * (1.0 - b_blend) + blood_val * b_blend) * (0.75 + 0.30 * grunge))[bone_mask]

    # --- 4. SOILED KHAKI CANVAS PANTS WITH JAGGED BLOOD STREAKS (u: 0.00..0.50, v: 0.34..0.82) ---
    pants_mask = (u < 0.50) & (v >= 0.34) & (v < 0.82)
    khaki_light = np.array([142.0, 134.0, 122.0])
    khaki_dark = np.array([72.0, 66.0, 60.0])
    leg_cyl = 0.5 + 0.5 * np.cos(((u % 0.24) / 0.24 - 0.5) * 1.6 * math.pi)
    wrinkles = 0.88 + 0.12 * np.sin((v * 85.0 + grunge * 4.0) * math.pi)
    for c in range(3):
        p_col = (khaki_dark[c] + (khaki_light[c] - khaki_dark[c]) * leg_cyl) * wrinkles
        img[pants_mask, c] = p_col[pants_mask] * (0.72 + 0.38 * grunge[pants_mask]) + (fine[pants_mask] - 0.5) * 16.0

    waist_seam = pants_mask & (np.abs(v - 0.375) < 0.012)
    fly_line = pants_mask & (np.abs(u - 0.13) < 0.010) & (v >= 0.375) & (v < 0.51)
    img[waist_seam | fly_line] *= 0.58

    # Directional vertical blood drips & jagged arterial splatters on upper thighs/waistband
    p_w, _, p_spurt, _ = compute_jagged_slash_field(
        u, v, grunge, fine,
        [(0.08, 0.36, 0.09, 0.52, 0.9), (0.18, 0.36, 0.17, 0.55, 1.0), (0.34, 0.37, 0.36, 0.49, 0.8)],
        width=0.016,
    )
    pants_blood = pants_mask & (p_w | p_spurt)
    img[pants_blood, 0] = 104.0 * (0.65 + 0.35 * grunge[pants_blood])
    img[pants_blood, 1] = 18.0
    img[pants_blood, 2] = 24.0

    # --- 5. BARE NECROTIC FEET (v >= 0.82) ---
    feet_mask = (v >= 0.82)
    for c in range(3):
        img[feet_mask, c] = flesh_dark[c] * (0.75 + 0.45 * grunge[feet_mask])

    return Image.fromarray(psx_quantize_dither(img, levels=22, dither_strength=11.5), mode="RGB")


# ==============================================================================
# PART 3: ENEMY 2 — RANGED SKINNY SUIT PISTOL ZOMBIE (IMPROVED HAIR & ARTICULATED HANDS)
# ==============================================================================
def build_ranged_suit_enemy():
    """
    Enemy 2:
    - Improved PSX hair: scalp-hugging painted hairline + thin, flat, tapered nape hair wisps (no clunky side cylinders!)
    - Articulated 3D Zombie Hands (no stubs!):
      * Left hanging hand has narrow wrist, flattened palm, angled 3D thumb, and 3 long curled bony zombie fingers (matching image_ad98a3.jpg!).
      * Right pistol hand has narrow wrist, palm, 3D thumb on pistol frame, extended 3D trigger finger, and wrapped grip fingers.
    """
    parts = {}

    # 1. Pelvis
    pelvis = PartMesh("Pelvis", pivot=(0.0, 0.96, 0.0), parent=None)
    pelvis_rings = [
        make_anatomical_ring(0.0, 0.88, 0.0, rx=0.145, rz_front=0.095, rz_back=0.105, n_sides=10),
        make_anatomical_ring(0.0, 0.96, 0.0, rx=0.155, rz_front=0.105, rz_back=0.11, n_sides=10),
        make_anatomical_ring(0.0, 1.04, 0.0, rx=0.145, rz_front=0.095, rz_back=0.10, n_sides=10),
    ]
    add_lofted_limb(pelvis, pelvis_rings, (0.02, 0.34, 0.46, 0.50))
    parts["Pelvis"] = pelvis

    # 2. Torso
    torso = PartMesh("Torso", pivot=(0.0, 1.02, 0.0), parent="Pelvis")
    torso_rings = [
        make_anatomical_ring(0.0, 1.00, 0.00, rx=0.165, rz_front=0.115, rz_back=0.115, n_sides=10),
        make_anatomical_ring(0.0, 1.13, 0.00, rx=0.145, rz_front=0.105, rz_back=0.105, n_sides=10),
        make_anatomical_ring(0.0, 1.28, 0.01, rx=0.175, rz_front=0.125, rz_back=0.12, n_sides=10, chest_groove=0.012),
        make_anatomical_ring(0.0, 1.44, 0.01, rx=0.225, rz_front=0.135, rz_back=0.13, n_sides=10, chest_groove=0.015),
        make_anatomical_ring(0.0, 1.54, 0.01, rx=0.092, rz_front=0.085, rz_back=0.09, n_sides=10),
    ]
    add_lofted_limb(torso, torso_rings, (0.48, 0.02, 0.98, 0.44))
    parts["Torso"] = torso

    # 3. Head (Gaunt elongated skull + thin, tapered nape/temple hair wisps hugging the back of the skull)
    head = PartMesh("Head", pivot=(0.0, 1.54, 0.01), parent="Torso")
    head_rings = [
        make_anatomical_ring(0.0, 1.53, 0.01, rx=0.068, rz_front=0.068, rz_back=0.072, n_sides=10),
        make_anatomical_ring(0.0, 1.61, 0.03, rx=0.078, rz_front=0.11, rz_back=0.085, n_sides=10, pinch_x=0.15),
        make_anatomical_ring(0.0, 1.68, 0.04, rx=0.092, rz_front=0.12, rz_back=0.10, n_sides=10, pinch_x=0.10),
        make_anatomical_ring(0.0, 1.76, 0.04, rx=0.102, rz_front=0.118, rz_back=0.11, n_sides=10, chest_groove=-0.025),
        make_anatomical_ring(0.0, 1.82, 0.03, rx=0.102, rz_front=0.13, rz_back=0.115, n_sides=10),
        make_anatomical_ring(0.0, 1.89, 0.01, rx=0.082, rz_front=0.095, rz_back=0.10, n_sides=10),
    ]
    add_lofted_limb(head, head_rings, (0.02, 0.02, 0.46, 0.30))

    # Thin, flat, tapered low-poly lanky hair wisps sitting flush behind the ears & nape (like image_ad98a3.jpg)
    for w_x, w_z, w_rot in [(-0.082, -0.055, -0.08), (0.082, -0.055, 0.08), (-0.042, -0.095, -0.03), (0.042, -0.095, 0.03)]:
        wisp_rings = [
            make_anatomical_ring(w_x * 1.05, 1.52, w_z - 0.01, rx=0.004, rz_front=0.008, rz_back=0.008, n_sides=6, rot_z=w_rot),
            make_anatomical_ring(w_x, 1.66, w_z, rx=0.012, rz_front=0.022, rz_back=0.018, n_sides=6, rot_z=w_rot),
            make_anatomical_ring(w_x * 0.92, 1.81, w_z + 0.01, rx=0.010, rz_front=0.018, rz_back=0.016, n_sides=6, rot_z=w_rot),
        ]
        add_lofted_limb(head, wisp_rings, (0.26, 0.04, 0.46, 0.22))
    parts["Head"] = head

    # 4. Special (Suit Arms + Articulated 3D Zombie Hands with Palm, Thumb & Curled Fingers + PSX Service Pistol!)
    special = PartMesh("Special", pivot=(0.0, 1.42, 0.02), parent="Torso")

    # LEFT ARM: Suit sleeve ending at frayed cuff (y = 0.97)
    l_sleeve_rings = [
        make_anatomical_ring(0.23, 1.42, 0.01, rx=0.060, rz_front=0.060, rz_back=0.060, n_sides=8),
        make_anatomical_ring(0.26, 1.18, 0.02, rx=0.050, rz_front=0.050, rz_back=0.050, n_sides=8),
        make_anatomical_ring(0.27, 0.97, 0.05, rx=0.044, rz_front=0.044, rz_back=0.044, n_sides=8),
    ]
    add_lofted_limb(special, l_sleeve_rings, (0.50, 0.56, 0.72, 0.72))

    # LEFT ZOMBIE HAND (modeled after the long clawed hand in image_ad98a3.jpg!):
    # Narrow wrist -> wide flattened palm -> angled thumb + 3 distinct curled bony fingers!
    l_palm_rings = [
        make_anatomical_ring(0.27, 0.97, 0.05, rx=0.026, rz_front=0.032, rz_back=0.028, n_sides=8),
        make_anatomical_ring(0.275, 0.88, 0.07, rx=0.024, rz_front=0.052, rz_back=0.042, n_sides=8),
    ]
    add_lofted_limb(special, l_palm_rings, (0.50, 0.73, 0.73, 0.88))

    # Left angled 3D Thumb jutting forward/inward from the palm
    l_thumb_rings = [
        make_anatomical_ring(0.255, 0.90, 0.09, rx=0.014, rz_front=0.016, rz_back=0.016, n_sides=6, rot_x=0.55, rot_z=-0.35),
        make_anatomical_ring(0.235, 0.84, 0.13, rx=0.011, rz_front=0.013, rz_back=0.013, n_sides=6, rot_x=0.65, rot_z=-0.40),
        make_anatomical_ring(0.225, 0.80, 0.15, rx=0.006, rz_front=0.007, rz_back=0.007, n_sides=6, rot_x=0.70, rot_z=-0.40),
    ]
    add_lofted_limb(special, l_thumb_rings, (0.50, 0.85, 0.73, 0.98))

    # 3 distinct long curled bony zombie fingers hanging below the left palm (`y = 0.88 -> 0.75`)
    for f_off_z, f_len in [(0.032, 0.125), (0.00, 0.138), (-0.030, 0.115)]:
        l_finger_rings = [
            make_anatomical_ring(0.278, 0.88, 0.07 + f_off_z, rx=0.011, rz_front=0.013, rz_back=0.013, n_sides=6),
            make_anatomical_ring(0.272, 0.88 - f_len * 0.55, 0.08 + f_off_z, rx=0.009, rz_front=0.011, rz_back=0.011, n_sides=6, rot_z=-0.22),
            make_anatomical_ring(0.252, 0.88 - f_len, 0.075 + f_off_z, rx=0.005, rz_front=0.007, rz_back=0.007, n_sides=6, rot_z=-0.45),
        ]
        add_lofted_limb(special, l_finger_rings, (0.50, 0.84, 0.73, 0.98))

    # RIGHT ARM: Suit sleeve extending forward to wrist cuff at z = 0.45
    r_sleeve_rings = [
        make_anatomical_ring(-0.22, 1.42, 0.02, rx=0.060, rz_front=0.060, rz_back=0.060, n_sides=8, rot_x=1.15),
        make_anatomical_ring(-0.19, 1.35, 0.24, rx=0.050, rz_front=0.050, rz_back=0.050, n_sides=8, rot_x=1.42),
        make_anatomical_ring(-0.16, 1.33, 0.45, rx=0.042, rz_front=0.042, rz_back=0.042, n_sides=8, rot_x=1.52),
    ]
    add_lofted_limb(special, r_sleeve_rings, (0.50, 0.56, 0.72, 0.72))

    # RIGHT ZOMBIE PISTOL-GRIP HAND: Narrow wrist -> palm -> wrapped grip fingers + trigger index finger + thumb!
    r_palm_rings = [
        make_anatomical_ring(-0.155, 1.33, 0.45, rx=0.024, rz_front=0.032, rz_back=0.030, n_sides=8, rot_x=1.55),
        make_anatomical_ring(-0.150, 1.33, 0.52, rx=0.026, rz_front=0.046, rz_back=0.042, n_sides=8, rot_x=1.55),
    ]
    add_lofted_limb(special, r_palm_rings, (0.50, 0.73, 0.73, 0.88))

    # Extended trigger index finger reaching onto pistol trigger (`z = 0.52 -> 0.60`)
    r_trig_finger = [
        make_anatomical_ring(-0.132, 1.34, 0.52, rx=0.009, rz_front=0.011, rz_back=0.011, n_sides=6, rot_x=1.55),
        make_anatomical_ring(-0.132, 1.34, 0.58, rx=0.008, rz_front=0.009, rz_back=0.009, n_sides=6, rot_x=1.55),
        make_anatomical_ring(-0.145, 1.33, 0.59, rx=0.006, rz_front=0.007, rz_back=0.007, n_sides=6, rot_x=1.55),
    ]
    add_lofted_limb(special, r_trig_finger, (0.50, 0.84, 0.73, 0.98))

    # Curled lower grip fingers wrapped around the pistol handle (`y = 1.25 .. 1.31`)
    for g_y in [1.31, 1.28, 1.25]:
        r_grip_f = [
            make_anatomical_ring(-0.130, g_y, 0.53, rx=0.009, rz_front=0.012, rz_back=0.012, n_sides=6, rot_x=1.55),
            make_anatomical_ring(-0.145, g_y, 0.56, rx=0.009, rz_front=0.012, rz_back=0.012, n_sides=6, rot_x=1.55),
            make_anatomical_ring(-0.165, g_y, 0.54, rx=0.007, rz_front=0.009, rz_back=0.009, n_sides=6, rot_x=1.55),
        ]
        add_lofted_limb(special, r_grip_f, (0.50, 0.84, 0.73, 0.98))

    # Boxy PSX Semi-Auto Service Pistol
    pistol_grip_rings = [
        make_anatomical_ring(-0.15, 1.22, 0.50, rx=0.022, rz_front=0.038, rz_back=0.038, n_sides=8, boxiness=0.85),
        make_anatomical_ring(-0.15, 1.36, 0.55, rx=0.024, rz_front=0.044, rz_back=0.044, n_sides=8, boxiness=0.85),
    ]
    add_lofted_limb(special, pistol_grip_rings, (0.74, 0.46, 0.98, 0.64))

    pistol_slide_rings = [
        make_anatomical_ring(-0.15, 1.39, 0.49, rx=0.026, rz_front=0.036, rz_back=0.036, n_sides=8, rot_x=1.5708, boxiness=0.88),
        make_anatomical_ring(-0.15, 1.39, 0.68, rx=0.026, rz_front=0.036, rz_back=0.036, n_sides=8, rot_x=1.5708, boxiness=0.88),
        make_anatomical_ring(-0.15, 1.39, 0.84, rx=0.022, rz_front=0.032, rz_back=0.032, n_sides=8, rot_x=1.5708, boxiness=0.88),
    ]
    add_lofted_limb(special, pistol_slide_rings, (0.74, 0.64, 0.98, 0.81))
    parts["Special"] = special

    # 5. Long skinny suit legs + dress shoes
    for side, prefix in [(1.0, "Left"), (-1.0, "Right")]:
        x_hip = side * 0.088
        thigh = PartMesh(f"{prefix}Thigh", pivot=(x_hip, 0.90, 0.0), parent="Pelvis")
        thigh_rings = [
            make_anatomical_ring(x_hip * 1.04, 0.48, 0.01, rx=0.064, rz_front=0.068, rz_back=0.068, n_sides=8),
            make_anatomical_ring(x_hip * 1.02, 0.69, 0.01, rx=0.072, rz_front=0.076, rz_back=0.076, n_sides=8),
            make_anatomical_ring(x_hip, 0.90, 0.00, rx=0.078, rz_front=0.082, rz_back=0.082, n_sides=8),
        ]
        add_lofted_limb(thigh, thigh_rings, (0.02, 0.48, 0.46, 0.68))
        parts[f"{prefix}Thigh"] = thigh

        shin = PartMesh(f"{prefix}Shin", pivot=(x_hip * 1.04, 0.48, 0.01), parent=f"{prefix}Thigh")
        shin_rings = [
            make_anatomical_ring(x_hip * 1.06, 0.08, -0.01, rx=0.054, rz_front=0.058, rz_back=0.058, n_sides=8),
            make_anatomical_ring(x_hip * 1.05, 0.28, 0.00, rx=0.060, rz_front=0.064, rz_back=0.066, n_sides=8),
            make_anatomical_ring(x_hip * 1.04, 0.49, 0.01, rx=0.065, rz_front=0.070, rz_back=0.065, n_sides=8),
        ]
        add_lofted_limb(shin, shin_rings, (0.02, 0.66, 0.46, 0.84))

        shoe_rings = [
            make_anatomical_ring(x_hip * 1.06, 0.03, -0.04, rx=0.046, rz_front=0.05, rz_back=0.05, n_sides=8),
            make_anatomical_ring(x_hip * 1.06, 0.04, 0.06, rx=0.050, rz_front=0.055, rz_back=0.045, n_sides=8),
            make_anatomical_ring(x_hip * 1.06, 0.025, 0.15, rx=0.044, rz_front=0.035, rz_back=0.035, n_sides=8),
        ]
        add_lofted_limb(shin, shoe_rings, (0.04, 0.85, 0.46, 0.98))
        parts[f"{prefix}Shin"] = shin

    for p in parts.values():
        recompute_faceted_normals(p, smooth_blend=0.30)
    return parts


def paint_ranged_suit_texture(size: int = 256) -> Image.Image:
    """
    Paints the 256x256 PS1 texture for Enemy 2 (Ranged Skinny Suit Zombie):
    - Natural scalp-hugging jagged hair (`has_hair=True`)
    - Detailed zombie hand texture island (`(0.50, 0.72, 0.73, 0.98)`) with finger crevices, tendons, knuckles, and bloodied nails
    - Non-circular jagged diagonal suit slash & radiating arterial blood spurts!
    """
    img = np.zeros((size, size, 3), dtype=np.float32)
    grunge = fbm_noise(size, size, seed=303)
    fine = hash_noise_2d(size, size, scale=2, seed=404)

    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)

    pinstripe = 1.0 + 0.07 * ((np.floor(u * 128.0) % 4) == 0)
    fold_wave = 0.82 + 0.22 * np.cos((u * 18.0 + 0.3 * np.sin(v * 20.0)) * math.pi)
    suit_col = np.array([48.0, 50.0, 62.0])
    for c in range(3):
        img[:, :, c] = suit_col[c] * pinstripe * fold_wave * (0.68 + 0.45 * grunge) + (fine - 0.5) * 14.0

    # --- 1. HEAD ISLAND WITH IMPROVED SCALP-HUGGING HAIR (u: 0.00..0.48, v: 0.00..0.32) ---
    paint_psx_zombie_face_island(
        img, u, v, grunge, fine,
        u_center=0.130, v_top=0.02, v_bot=0.30, u_max=0.48,
        pale_rgb=(212.0, 196.0, 224.0),
        shadow_rgb=(60.0, 42.0, 74.0),
        jaw_missing=False,
        has_hair=True,
    )

    # --- 2. ROUGHENED-UP SUIT TORSO ISLAND WITH JAGGED GASHES & BLOOD SPURTS (u: 0.48..1.00, v: 0.00..0.45) ---
    u_fc = u - 0.61
    shirt_v = (u >= 0.48) & (u < 0.74) & (v >= 0.02) & (v < 0.28) & (np.abs(u_fc) < (0.058 * (1.0 - (v - 0.02) / 0.28)))
    for c, val in enumerate([206.0, 196.0, 186.0]):
        img[shirt_v, c] = val * (0.72 + 0.36 * grunge[shirt_v])

    tie_u = u_fc - 0.009 * np.sin(v * 22.0)
    tie_mask = (u >= 0.48) & (u < 0.74) & (v >= 0.04) & (v < 0.32) & (np.abs(tie_u) < 0.016)
    for c, val in enumerate([164.0, 24.0, 30.0]):
        img[tie_mask, c] = val * (0.75 + 0.35 * grunge[tie_mask])

    lapel_mask = (
        (u >= 0.48) & (u < 0.74) & (v >= 0.03) & (v < 0.30) & ~shirt_v
        & (np.abs(u_fc) < (0.082 * (1.0 - (v - 0.02) / 0.31)))
    )
    img[lapel_mask] *= 0.56

    # Non-circular jagged diagonal claw/bullet slashes across suit chest & back with arterial blood spurts!
    suit_slashes = [
        (0.625, 0.160, 0.705, 0.295, 1.15),
        (0.640, 0.255, 0.695, 0.195, 0.85),
        (0.530, 0.220, 0.585, 0.320, 0.90),
        (0.810, 0.140, 0.905, 0.270, 1.10),
    ]
    s_core, s_rim, s_spurt, s_depth = compute_jagged_slash_field(u, v, grunge, fine, suit_slashes, width=0.018)
    torso_m = (u >= 0.48) & (v < 0.45)
    img[torso_m & s_rim] = np.array([152.0, 142.0, 134.0]) * (0.55 + 0.45 * grunge[torso_m & s_rim, None])
    img[torso_m & s_core, 0] = 142.0 * (0.6 + 0.4 * grunge[torso_m & s_core])
    img[torso_m & s_core, 1] = 16.0
    img[torso_m & s_core, 2] = 24.0
    img[torso_m & s_spurt, 0] = 118.0 * (0.6 + 0.4 * grunge[torso_m & s_spurt])
    img[torso_m & s_spurt, 1] = 14.0
    img[torso_m & s_spurt, 2] = 20.0

    # --- 3. DETAILED ZOMBIE HAND ISLAND (u: 0.50..0.73, v: 0.72..0.98) & PISTOL ISLAND ---
    paint_zombie_hand_island(
        img, u, v, grunge, fine,
        rect=(0.50, 0.72, 0.73, 0.98),
        pale_rgb=(194.0, 174.0, 206.0),
        dark_rgb=(54.0, 36.0, 68.0),
    )

    pistol_mask = (u >= 0.73) & (v >= 0.45) & (v < 0.82)
    for c, val in enumerate([82.0, 88.0, 100.0]):
        img[pistol_mask, c] = val * (0.68 + 0.50 * grunge[pistol_mask])
    grip_patch = (u >= 0.75) & (u < 0.96) & (v >= 0.47) & (v < 0.62)
    for c, val in enumerate([74.0, 46.0, 30.0]):
        img[grip_patch, c] = val * (0.7 + 0.4 * fine[grip_patch])
    slide_serr = (u >= 0.75) & (u < 0.96) & (v >= 0.65) & (v < 0.80) & ((np.floor(v * 140) % 2) == 0)
    img[slide_serr] = np.array([142.0, 150.0, 166.0])

    # --- 4. SHOES ISLAND (v >= 0.84, u < 0.48) ---
    shoes_mask = (v >= 0.84) & (u < 0.48)
    for c, val in enumerate([28.0, 24.0, 26.0]):
        img[shoes_mask, c] = val * (0.7 + 0.45 * grunge[shoes_mask])

    return Image.fromarray(psx_quantize_dither(img, levels=22, dither_strength=11.5), mode="RGB")


# ==============================================================================
# PART 4: ENEMY 3 — EXPLODER SKINNY CREATURE WITH ARTICULATED CLAWED HANDS & JAGGED GORE
# ==============================================================================
def build_exploder_tank_enemy():
    """
    Enemy 3:
    - Smaller, skinnier hunched zombie creature carrying the HUGE volatile Fuel Tank in the `Head` (headshot) slot
    - Articulated 3D clawed zombie hands (palm + angled thumb + 3 splayed hooked fingers digging into the sides of the tank — no stubs!)
    """
    parts = {}

    # 1. Pelvis
    pelvis = PartMesh("Pelvis", pivot=(0.0, 0.66, -0.04), parent=None)
    pelvis_rings = [
        make_anatomical_ring(0.0, 0.58, -0.04, rx=0.125, rz_front=0.085, rz_back=0.095, n_sides=8),
        make_anatomical_ring(0.0, 0.66, -0.04, rx=0.135, rz_front=0.095, rz_back=0.105, n_sides=8),
        make_anatomical_ring(0.0, 0.74, -0.02, rx=0.125, rz_front=0.085, rz_back=0.095, n_sides=8),
    ]
    add_lofted_limb(pelvis, pelvis_rings, (0.02, 0.77, 0.48, 0.90))
    parts["Pelvis"] = pelvis

    # 2. Torso + Small Gaunt Screaming Zombie Head jutting forward at chest level
    torso = PartMesh("Torso", pivot=(0.0, 0.72, -0.02), parent="Pelvis")
    torso_rings = [
        make_anatomical_ring(0.0, 0.72, -0.02, rx=0.11, rz_front=0.08, rz_back=0.085, n_sides=10, rot_x=0.40),
        make_anatomical_ring(0.0, 0.85, 0.04, rx=0.14, rz_front=0.105, rz_back=0.105, n_sides=10, rot_x=0.48, chest_groove=0.015),
        make_anatomical_ring(0.0, 0.98, 0.11, rx=0.16, rz_front=0.115, rz_back=0.115, n_sides=10, rot_x=0.55),
        make_anatomical_ring(0.0, 1.07, 0.16, rx=0.12, rz_front=0.085, rz_back=0.095, n_sides=10, rot_x=0.58),
    ]
    add_lofted_limb(torso, torso_rings, (0.02, 0.50, 0.52, 0.66))

    small_head_rings = [
        make_anatomical_ring(0.0, 0.96, 0.25, rx=0.062, rz_front=0.075, rz_back=0.06, n_sides=8),
        make_anatomical_ring(0.0, 1.05, 0.29, rx=0.082, rz_front=0.100, rz_back=0.08, n_sides=8),
        make_anatomical_ring(0.0, 1.13, 0.27, rx=0.072, rz_front=0.090, rz_back=0.08, n_sides=8),
    ]
    add_lofted_limb(torso, small_head_rings, (0.02, 0.66, 0.52, 0.76))
    parts["Torso"] = torso

    # 3. Head = THE HUGE EXPLODING FUEL TANK (`Head` part = 1-Hit Headshot AABB Target!)
    tank_part = PartMesh("Head", pivot=(0.0, 1.34, 0.00), parent="Torso")
    tank_rings = [
        make_anatomical_ring(0.0, 1.12, -0.06, rx=0.13, rz_front=0.13, rz_back=0.13, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.19, -0.04, rx=0.235, rz_front=0.235, rz_back=0.235, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.31, -0.02, rx=0.250, rz_front=0.250, rz_back=0.250, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.45, 0.00, rx=0.260, rz_front=0.260, rz_back=0.260, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.59, 0.02, rx=0.250, rz_front=0.250, rz_back=0.250, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.69, 0.04, rx=0.215, rz_front=0.215, rz_back=0.215, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.76, 0.06, rx=0.105, rz_front=0.105, rz_back=0.105, n_sides=12, rot_x=0.14),
        make_anatomical_ring(0.0, 1.83, 0.07, rx=0.055, rz_front=0.055, rz_back=0.055, n_sides=12, rot_x=0.14),
    ]
    add_lofted_limb(tank_part, tank_rings, (0.02, 0.02, 0.98, 0.46))
    parts["Head"] = tank_part

    # 4. Special (Skinny bony arms + Articulated 3D Clawed Zombie Hands gripping the sides of the Fuel Tank!)
    special = PartMesh("Special", pivot=(0.0, 1.02, 0.12), parent="Torso")
    for side in (-1.0, 1.0):
        # Skinny upper arm & forearm up to wrist at y = 1.35
        arm_rings = [
            make_anatomical_ring(side * 0.16, 1.02, 0.12, rx=0.040, rz_front=0.040, rz_back=0.040, n_sides=8),
            make_anatomical_ring(side * 0.27, 1.14, 0.14, rx=0.035, rz_front=0.035, rz_back=0.035, n_sides=8),
            make_anatomical_ring(side * 0.26, 1.35, 0.10, rx=0.026, rz_front=0.026, rz_back=0.026, n_sides=8),
        ]
        add_lofted_limb(special, arm_rings, (0.56, 0.48, 0.98, 0.60))

        # Flattened bony palm pressing against the side of the fuel tank (y = 1.35 .. 1.43)
        palm_rings = [
            make_anatomical_ring(side * 0.255, 1.35, 0.10, rx=0.018, rz_front=0.028, rz_back=0.026, n_sides=8),
            make_anatomical_ring(side * 0.245, 1.43, 0.08, rx=0.018, rz_front=0.048, rz_back=0.042, n_sides=8),
        ]
        add_lofted_limb(special, palm_rings, (0.56, 0.60, 0.98, 0.76))

        # Angled 3D Thumb hooking onto the front curve of the tank
        thumb_rings = [
            make_anatomical_ring(side * 0.24, 1.39, 0.12, rx=0.010, rz_front=0.012, rz_back=0.012, n_sides=6),
            make_anatomical_ring(side * 0.21, 1.42, 0.16, rx=0.008, rz_front=0.010, rz_back=0.010, n_sides=6),
            make_anatomical_ring(side * 0.18, 1.44, 0.18, rx=0.005, rz_front=0.006, rz_back=0.006, n_sides=6),
        ]
        add_lofted_limb(special, thumb_rings, (0.56, 0.60, 0.98, 0.76))

        # 3 Splayed, hooked bony claw fingers wrapping up & over the fuel tank drum (`y = 1.43 -> 1.54`)
        for f_z, f_h in [(0.11, 0.10), (0.075, 0.115), (0.04, 0.095)]:
            claw_rings = [
                make_anatomical_ring(side * 0.245, 1.43, f_z, rx=0.009, rz_front=0.011, rz_back=0.011, n_sides=6),
                make_anatomical_ring(side * 0.232, 1.43 + f_h * 0.55, f_z, rx=0.008, rz_front=0.009, rz_back=0.009, n_sides=6),
                make_anatomical_ring(side * 0.205, 1.43 + f_h, f_z, rx=0.004, rz_front=0.006, rz_back=0.006, n_sides=6),
            ]
            add_lofted_limb(special, claw_rings, (0.56, 0.60, 0.98, 0.76))

    parts["Special"] = special

    # 5. Skinny crouched scrambling legs
    for side, prefix in [(1.0, "Left"), (-1.0, "Right")]:
        x_hip = side * 0.092
        thigh = PartMesh(f"{prefix}Thigh", pivot=(x_hip, 0.62, -0.04), parent="Pelvis")
        thigh_rings = [
            make_anatomical_ring(x_hip * 1.15, 0.33, 0.06, rx=0.050, rz_front=0.052, rz_back=0.052, n_sides=8),
            make_anatomical_ring(x_hip * 1.08, 0.48, 0.01, rx=0.058, rz_front=0.060, rz_back=0.060, n_sides=8),
            make_anatomical_ring(x_hip, 0.62, -0.04, rx=0.064, rz_front=0.066, rz_back=0.066, n_sides=8),
        ]
        add_lofted_limb(thigh, thigh_rings, (0.50, 0.77, 0.98, 0.90))
        parts[f"{prefix}Thigh"] = thigh

        shin = PartMesh(f"{prefix}Shin", pivot=(x_hip * 1.15, 0.33, 0.06), parent=f"{prefix}Thigh")
        shin_rings = [
            make_anatomical_ring(x_hip * 1.15, 0.03, -0.02, rx=0.040, rz_front=0.042, rz_back=0.042, n_sides=8),
            make_anatomical_ring(x_hip * 1.15, 0.18, 0.02, rx=0.044, rz_front=0.048, rz_back=0.048, n_sides=8),
            make_anatomical_ring(x_hip * 1.15, 0.34, 0.06, rx=0.050, rz_front=0.052, rz_back=0.052, n_sides=8),
        ]
        add_lofted_limb(shin, shin_rings, (0.50, 0.88, 0.98, 0.99))
        parts[f"{prefix}Shin"] = shin

    for p in parts.values():
        recompute_faceted_normals(p, smooth_blend=0.28)
    return parts


def paint_exploder_tank_texture(size: int = 256) -> Image.Image:
    """
    Paints the 256x256 PS1 texture for Enemy 3:
    - Detailed clawed zombie hand island (`(0.56, 0.60, 0.98, 0.76)`)
    - Non-circular jagged strap-cut flesh slashes & arterial blood spurts on the ribcage and tank!
    """
    img = np.zeros((size, size, 3), dtype=np.float32)
    grunge = fbm_noise(size, size, seed=505)
    fine = hash_noise_2d(size, size, scale=2, seed=606)

    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)

    flesh = np.array([134.0, 108.0, 136.0])
    for c in range(3):
        img[:, :, c] = flesh[c] * (0.68 + 0.50 * grunge) + (fine - 0.5) * 18.0

    # --- 1. HUGE FUEL TANK ISLAND (v < 0.48) ---
    tank_mask = (v < 0.48)
    cyl_shade = 0.65 + 0.45 * np.sin(((u % 0.50) / 0.50) * math.pi)
    tank_col = np.array([224.0, 72.0, 28.0])
    for c in range(3):
        img[tank_mask, c] = tank_col[c] * cyl_shade[tank_mask] * (0.72 + 0.38 * grunge[tank_mask]) + (fine[tank_mask] - 0.5) * 15.0

    hazard_band = (v >= 0.14) & (v < 0.22)
    chev = ((np.floor((u * 18.0 + v * 18.0)) % 2) == 0)
    img[hazard_band & chev] = np.array([242.0, 202.0, 36.0]) * (0.78 + 0.30 * grunge[hazard_band & chev, None])
    img[hazard_band & ~chev] = np.array([26.0, 22.0, 22.0])

    straps = ((v >= 0.11) & (v < 0.14)) | ((v >= 0.33) & (v < 0.36))
    img[straps] = np.array([52.0, 56.0, 64.0]) * (0.7 + 0.4 * grunge[straps, None])

    gauge_ring = ((u - 0.25) / 0.055) ** 2 + ((v - 0.265) / 0.045) ** 2 < 1.0
    gauge_face = ((u - 0.25) / 0.040) ** 2 + ((v - 0.265) / 0.032) ** 2 < 1.0
    img[gauge_ring] = np.array([42.0, 38.0, 38.0])
    img[gauge_face] = np.array([248.0, 234.0, 168.0])
    gauge_needle = gauge_face & (u > 0.25) & (v < 0.265)
    img[gauge_needle] = np.array([235.0, 32.0, 24.0])

    # Jagged rust & blood streaks across the fuel tank (non-circular!)
    t_w, _, t_spurt, _ = compute_jagged_slash_field(
        u, v, grunge, fine,
        [(0.12, 0.24, 0.22, 0.38, 1.1), (0.35, 0.22, 0.44, 0.40, 1.2), (0.62, 0.18, 0.78, 0.36, 1.3)],
        width=0.020,
    )
    img[tank_mask & (t_w | t_spurt)] = np.array([96.0, 24.0, 18.0]) * (0.7 + 0.4 * grunge[tank_mask & (t_w | t_spurt), None])

    valve_mask = (v < 0.055)
    img[valve_mask] = np.array([178.0, 148.0, 68.0])

    # --- 2. EMACIATED TORSO (u: 0.00..0.52, v: 0.50..0.66) & SMALL ZOMBIE HEAD (v: 0.66..0.76) ---
    rib_wave = 0.65 + 0.35 * np.cos(v * 85.0 * math.pi)
    torso_m = (u < 0.52) & (v >= 0.50) & (v < 0.66)
    img[torso_m] *= rib_wave[torso_m, None]

    # Jagged strap-cut flesh slashes & arterial blood spurts across the hunched ribcage & shoulders
    e_w, e_rim, e_spurt, _ = compute_jagged_slash_field(
        u, v, grunge, fine,
        [(0.06, 0.52, 0.22, 0.62, 1.1), (0.28, 0.51, 0.46, 0.63, 1.2), (0.15, 0.60, 0.38, 0.53, 0.9)],
        width=0.018,
    )
    img[torso_m & e_rim] *= 0.45
    img[torso_m & (e_w | e_spurt), 0] = 142.0 * (0.6 + 0.4 * grunge[torso_m & (e_w | e_spurt)])
    img[torso_m & (e_w | e_spurt), 1] = 16.0
    img[torso_m & (e_w | e_spurt), 2] = 24.0

    paint_psx_zombie_face_island(
        img, u, v, grunge, fine,
        u_center=0.14, v_top=0.66, v_bot=0.76, u_max=0.52,
        pale_rgb=(194.0, 174.0, 204.0),
        shadow_rgb=(56.0, 38.0, 68.0),
        jaw_missing=False,
        has_hair=False,
    )

    # --- 3. ARTICULATED CLAWED ZOMBIE HAND ISLAND (u: 0.56..0.98, v: 0.60..0.76) ---
    paint_zombie_hand_island(
        img, u, v, grunge, fine,
        rect=(0.56, 0.60, 0.98, 0.76),
        pale_rgb=(176.0, 152.0, 184.0),
        dark_rgb=(48.0, 30.0, 58.0),
    )

    # --- 4. BURNT RAGS / SHORTS (u: 0.00..0.50, v: 0.76..0.92) ---
    shorts_mask = (u < 0.50) & (v >= 0.76) & (v < 0.92)
    for c, val in enumerate([62.0, 56.0, 50.0]):
        img[shorts_mask, c] = val * (0.65 + 0.5 * grunge[shorts_mask])

    return Image.fromarray(psx_quantize_dither(img, levels=22, dither_strength=11.5), mode="RGB")


# ==============================================================================
# PART 5: HEALTH DROP (CRISP FLAT-FACED 3D FLOATING PLUS SIGN) & AMMO DROP
# ==============================================================================
def build_health_drop_plus():
    """
    Health Drop: Crisp, flat-faced, chamfered 3D Floating Plus Sign (+)
    Uses `boxiness=0.92` on 8-sided cross-sections so all 4 arms of the plus sign
    have crisp flat vertical/horizontal faces and 45-degree beveled edges!
    """
    part = PartMesh("HealthPlus", pivot=(0.0, 0.45, 0.0), parent=None)

    # Vertical arm of the 3D Plus Sign (y from 0.09 to 0.81, x half-width 0.115, z half-depth 0.095)
    v_rings = [
        make_anatomical_ring(0.0, 0.09, 0.0, rx=0.085, rz_front=0.070, rz_back=0.070, n_sides=8, boxiness=0.92),
        make_anatomical_ring(0.0, 0.13, 0.0, rx=0.118, rz_front=0.098, rz_back=0.098, n_sides=8, boxiness=0.92),
        make_anatomical_ring(0.0, 0.45, 0.0, rx=0.122, rz_front=0.105, rz_back=0.105, n_sides=8, boxiness=0.92),
        make_anatomical_ring(0.0, 0.77, 0.0, rx=0.118, rz_front=0.098, rz_back=0.098, n_sides=8, boxiness=0.92),
        make_anatomical_ring(0.0, 0.81, 0.0, rx=0.085, rz_front=0.070, rz_back=0.070, n_sides=8, boxiness=0.92),
    ]
    add_lofted_limb(part, v_rings, (0.02, 0.02, 0.48, 0.98))

    # Left horizontal arm (x from -0.10 to -0.36, y centered at 0.45)
    l_rings = [
        make_anatomical_ring(-0.10, 0.45, 0.0, rx=0.120, rz_front=0.102, rz_back=0.102, n_sides=8, rot_z=1.5708, boxiness=0.92),
        make_anatomical_ring(-0.32, 0.45, 0.0, rx=0.118, rz_front=0.098, rz_back=0.098, n_sides=8, rot_z=1.5708, boxiness=0.92),
        make_anatomical_ring(-0.36, 0.45, 0.0, rx=0.085, rz_front=0.070, rz_back=0.070, n_sides=8, rot_z=1.5708, boxiness=0.92),
    ]
    add_lofted_limb(part, l_rings, (0.52, 0.02, 0.98, 0.48))

    # Right horizontal arm (x from +0.10 to +0.36, y centered at 0.45)
    r_rings = [
        make_anatomical_ring(0.10, 0.45, 0.0, rx=0.120, rz_front=0.102, rz_back=0.102, n_sides=8, rot_z=-1.5708, boxiness=0.92),
        make_anatomical_ring(0.32, 0.45, 0.0, rx=0.118, rz_front=0.098, rz_back=0.098, n_sides=8, rot_z=-1.5708, boxiness=0.92),
        make_anatomical_ring(0.36, 0.45, 0.0, rx=0.085, rz_front=0.070, rz_back=0.070, n_sides=8, rot_z=-1.5708, boxiness=0.92),
    ]
    add_lofted_limb(part, r_rings, (0.52, 0.52, 0.98, 0.98))

    recompute_faceted_normals(part, smooth_blend=0.08)
    return {"HealthPlus": part}



def paint_health_drop_texture(size: int = 128) -> Image.Image:
    """Paints a gritty PS1 medical crimson-and-bone enamel texture for the 3D Floating Plus Sign."""
    img = np.zeros((size, size, 3), dtype=np.float32)
    grunge = fbm_noise(size, size, seed=707)
    fine = hash_noise_2d(size, size, scale=2, seed=708)
    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)

    # Rich arterial medical crimson enamel base
    crimson = np.array([204.0, 28.0, 38.0])
    for c in range(3):
        img[:, :, c] = crimson[c] * (0.72 + 0.42 * grunge) + (fine - 0.5) * 16.0

    # Bone-white medical cross inlay strips along the centers of the arms
    inlay_v = (u > 0.08) & (u < 0.42) & (np.abs(u - 0.14) < 0.038) & (v > 0.14) & (v < 0.86)
    inlay_h = (u > 0.56) & (np.abs(u - 0.64) < 0.038) & (((v > 0.10) & (v < 0.40)) | ((v > 0.60) & (v < 0.90)))
    inlay = inlay_v | inlay_h
    for c, val in enumerate([236.0, 224.0, 206.0]):
        img[inlay, c] = val * (0.82 + 0.25 * grunge[inlay])

    # Dark scuffed iron bevel borders at tips and edges
    tips = (v < 0.09) | (v > 0.91) | ((v > 0.43) & (v < 0.57) & (u > 0.50))
    img[tips] = np.array([64.0, 24.0, 28.0]) * (0.7 + 0.4 * grunge[tips, None])

    quant = psx_quantize_dither(img, levels=20, dither_strength=11.0)
    return Image.fromarray(quant, mode="RGB")


def build_ammo_drop_cartridge():
    """
    Ammo Drop: Revolver Ammo Cartridge / Speedloader Cluster
    Features 6 distinct .357/.44 magnum revolver cartridges arranged in a revolver cylinder circle
    held together by a fluted knurled gunmetal speedloader collar + central release knob!
    Each cartridge has:
      - Rimmed brass base + primer cap
      - Cylindrical brass casing
      - Crimped neck + copper-jacketed hollow-point bullet tip
    """
    part = PartMesh("AmmoCartridge", pivot=(0.0, 0.42, 0.0), parent=None)

    # UV Layout in 128x128:
    # Brass Casing & Rim (Left Half):       (0.00, 0.00, 0.50, 0.65)
    # Copper Hollow-Point Bullet Tip (BL):  (0.00, 0.65, 0.50, 1.00)
    # Knurled Gunmetal Speedloader Collar:  (0.50, 0.00, 1.00, 1.00)

    # 1. Fluted gunmetal speedloader collar ring & central release spindle
    collar_rings = [
        make_anatomical_ring(0.0, 0.30, 0.0, rx=0.26, rz_front=0.26, rz_back=0.26, n_sides=12),
        make_anatomical_ring(0.0, 0.43, 0.0, rx=0.26, rz_front=0.26, rz_back=0.26, n_sides=12),
    ]
    add_lofted_limb(part, collar_rings, (0.52, 0.05, 0.98, 0.55))

    # Central thumb-release knob rising through the middle of the 6 cartridges
    knob_rings = [
        make_anatomical_ring(0.0, 0.20, 0.0, rx=0.055, rz_front=0.055, rz_back=0.055, n_sides=8),
        make_anatomical_ring(0.0, 0.62, 0.0, rx=0.048, rz_front=0.048, rz_back=0.048, n_sides=8),
        make_anatomical_ring(0.0, 0.70, 0.0, rx=0.085, rz_front=0.085, rz_back=0.085, n_sides=8),
    ]
    add_lofted_limb(part, knob_rings, (0.52, 0.55, 0.98, 0.95))

    # 2. Six Revolver Cartridges arranged in a 6-chamber ring (radius = 0.165 m)
    for c_idx in range(6):
        ang = 2.0 * math.pi * c_idx / 6.0
        cx = 0.165 * math.cos(ang)
        cz = 0.165 * math.sin(ang)

        # Rimmed brass cartridge case (y = 0.14 .. 0.52)
        case_rings = [
            # Extractor rim flange at bottom
            make_anatomical_ring(cx, 0.14, cz, rx=0.072, rz_front=0.072, rz_back=0.072, n_sides=8),
            make_anatomical_ring(cx, 0.17, cz, rx=0.072, rz_front=0.072, rz_back=0.072, n_sides=8),
            # Brass shell wall
            make_anatomical_ring(cx, 0.18, cz, rx=0.062, rz_front=0.062, rz_back=0.062, n_sides=8),
            make_anatomical_ring(cx, 0.52, cz, rx=0.060, rz_front=0.060, rz_back=0.060, n_sides=8),
        ]
        add_lofted_limb(part, case_rings, (0.02, 0.04, 0.48, 0.62), cap_start=True, cap_end=False)

        # Copper-jacketed lead hollow-point bullet tip (y = 0.52 .. 0.72)
        tip_rings = [
            make_anatomical_ring(cx, 0.52, cz, rx=0.058, rz_front=0.058, rz_back=0.058, n_sides=8),
            make_anatomical_ring(cx, 0.64, cz, rx=0.046, rz_front=0.046, rz_back=0.046, n_sides=8),
            make_anatomical_ring(cx, 0.72, cz, rx=0.022, rz_front=0.022, rz_back=0.022, n_sides=8),
        ]
        add_lofted_limb(part, tip_rings, (0.02, 0.66, 0.48, 0.98), cap_start=False, cap_end=True)

    recompute_faceted_normals(part, smooth_blend=0.22)
    return {"AmmoCartridge": part}


def paint_ammo_drop_texture(size: int = 128) -> Image.Image:
    """Paints a gritty PS1 tarnished brass, copper hollow-point, and knurled gunmetal texture for the Ammo Drop."""
    img = np.zeros((size, size, 3), dtype=np.float32)
    grunge = fbm_noise(size, size, seed=808)
    fine = hash_noise_2d(size, size, scale=2, seed=809)
    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)

    # Left top: Tarnished brushed brass casing (u < 0.50, v < 0.65)
    brass_mask = (u < 0.50) & (v < 0.65)
    spec_band = 0.80 + 0.35 * np.exp(-((u - 0.14) / 0.06) ** 2)
    brass_col = np.array([218.0, 174.0, 68.0])
    for c in range(3):
        img[brass_mask, c] = brass_col[c] * spec_band[brass_mask] * (0.72 + 0.38 * grunge[brass_mask])

    # Casing rim shadow groove
    rim_line = brass_mask & (v > 0.52) & (v < 0.57)
    img[rim_line] *= 0.55

    # Left bottom: Copper-jacketed hollow-point bullet tip (u < 0.50, v >= 0.65)
    tip_mask = (u < 0.50) & (v >= 0.65)
    copper_col = np.array([196.0, 108.0, 58.0])
    for c in range(3):
        img[tip_mask, c] = copper_col[c] * spec_band[tip_mask] * (0.75 + 0.35 * grunge[tip_mask])
    # Dark lead hollow-point cavity at very tip (v < 0.72)
    lead_tip = tip_mask & (v < 0.72)
    img[lead_tip] = np.array([62.0, 66.0, 74.0])

    # Right half: Knurled dark gunmetal speedloader collar (u >= 0.50)
    steel_mask = (u >= 0.50)
    knurl = 0.85 + 0.25 * (((np.floor(u * 64) + np.floor(v * 64)) % 2) == 0)
    steel_col = np.array([64.0, 70.0, 80.0])
    for c in range(3):
        img[steel_mask, c] = steel_col[c] * knurl[steel_mask] * (0.70 + 0.42 * grunge[steel_mask])

    quant = psx_quantize_dither(img, levels=20, dither_strength=11.0)
    return Image.fromarray(quant, mode="RGB")


# ==============================================================================
# PART 6: ENVIRONMENT TEXTURES — 5 FLOORS x 6 VARIATIONS (WALL, FLOOR, CEILING,
#         TRIM/IN-BETWEEN, PILLAR/COLUMN, DOOR/BULKHEAD)
# ==============================================================================
FLOOR_THEMES = [
    {
        "id": "floor1",
        "name": "Floor 1: Cinder Foundry & Slaughterhouse",
        "desc": "Soot-charred industrial bricks, dried arterial rust, oiled checkerplate grates, and riveted iron blast doors.",
        "wall_base": (108, 74, 62),
        "wall_mortar": (36, 26, 24),
        "wall_stain": (118, 24, 24),
        "floor_base": (78, 74, 72),
        "floor_groove": (30, 28, 28),
        "ceil_base": (58, 52, 50),
        "trim_accent": (184, 128, 34),
        "door_metal": (88, 64, 56),
        "seed": 1100,
    },
    {
        "id": "floor2",
        "name": "Floor 2: Drowned Sewer Works & Cistern",
        "desc": "Slime-streaked damp slate tiles, verdigris copper drainage pipes, flooded iron grates, and moss-crusted masonry.",
        "wall_base": (68, 96, 88),
        "wall_mortar": (24, 38, 34),
        "wall_stain": (44, 112, 58),
        "floor_base": (56, 76, 74),
        "floor_groove": (18, 32, 30),
        "ceil_base": (44, 62, 58),
        "trim_accent": (82, 152, 118),
        "door_metal": (62, 88, 82),
        "seed": 2200,
    },
    {
        "id": "floor3",
        "name": "Floor 3: Ivory Ossuary & Blood Crypt",
        "desc": "Cracked bleached bone-limestone masonry, recessed skull friezes, blood-channeled crypt slabs, and ribbed vaults.",
        "wall_base": (152, 138, 122),
        "wall_mortar": (54, 36, 34),
        "wall_stain": (132, 22, 28),
        "floor_base": (124, 112, 102),
        "floor_groove": (46, 24, 26),
        "ceil_base": (94, 84, 76),
        "trim_accent": (168, 34, 38),
        "door_metal": (104, 88, 78),
        "seed": 3300,
    },
    {
        "id": "floor4",
        "name": "Floor 4: Necrotic Lab & Quarantine Ward",
        "desc": "Cracked institutional ceramic tiles, bruised violet-blue necrotic fluid leaks, biohazard wainscoting, and airlock steel.",
        "wall_base": (112, 114, 134),
        "wall_mortar": (38, 38, 52),
        "wall_stain": (88, 42, 114),
        "floor_base": (82, 86, 104),
        "floor_groove": (28, 30, 42),
        "ceil_base": (64, 68, 84),
        "trim_accent": (212, 174, 42),
        "door_metal": (76, 82, 98),
        "seed": 4400,
    },
    {
        "id": "floor5",
        "name": "Floor 5: Abyssal Flesh-Core & Hell Furnace",
        "desc": "Charred obsidian stone fused with pulsing visceral muscle sinew, bone teeth trim, and glowing ember floor vents.",
        "wall_base": (88, 42, 48),
        "wall_mortar": (26, 12, 16),
        "wall_stain": (176, 28, 36),
        "floor_base": (58, 36, 40),
        "floor_groove": (196, 56, 24),
        "ceil_base": (68, 28, 34),
        "trim_accent": (214, 64, 32),
        "door_metal": (74, 32, 38),
        "seed": 5500,
    },
]


def generate_floor_texture_set(theme: dict, size: int = 128) -> dict:
    """
    Generates all 6 seamless PSX environment textures for a given floor theme:
    - wall: Gritty staggered masonry / paneling with cracks, spalling, and vertical leak streaks
    - floor: Heavy slab tiles with recessed drainage grates, rivets, and grime pools
    - ceiling: Ribbed structural beams, recessed coffered panels, and conduit pipes
    - trim: In-between baseboard + upper cornice molding + hazard/frieze divider strip
    - pillar: Vertical fluted/riveted support column with reinforced corner brackets
    - door: Heavy industrial bulkhead / crypt gate with cross-bracing and wheel/lock latch
    """
    seed = theme["seed"]
    grunge = fbm_noise(size, size, seed=seed)
    cracks_n = hash_noise_2d(size, size, scale=4, seed=seed + 7)
    fine = hash_noise_2d(size, size, scale=1, seed=seed + 13)

    yy, xx = np.mgrid[0:size, 0:size]
    u = xx / float(size)
    v = yy / float(size)

    wb = np.array(theme["wall_base"], dtype=np.float32)
    wm = np.array(theme["wall_mortar"], dtype=np.float32)
    ws = np.array(theme["wall_stain"], dtype=np.float32)
    fb = np.array(theme["floor_base"], dtype=np.float32)
    fg = np.array(theme["floor_groove"], dtype=np.float32)
    cb = np.array(theme["ceil_base"], dtype=np.float32)
    ta = np.array(theme["trim_accent"], dtype=np.float32)
    dm = np.array(theme["door_metal"], dtype=np.float32)

    out = {}

    # 1. WALL TEXTURE (Gritty non-uniform masonry/panels + cracks + vertical drip streaks)
    wall = np.zeros((size, size, 3), dtype=np.float32)
    rows = 6
    cols = 3
    row_idx = np.floor(v * rows).astype(int)
    row_frac = (v * rows) - row_idx
    col_shift = (row_idx % 2) * 0.5
    col_val = (u * cols + col_shift) % cols
    col_idx = np.floor(col_val).astype(int)
    col_frac = col_val - col_idx

    # Non-uniform chipped mortar joints using noise perturbation
    j_w = 0.08 + 0.05 * (cracks_n - 0.5)
    is_mortar = (row_frac < j_w) | (row_frac > 1.0 - j_w) | (col_frac < j_w * 0.7) | (col_frac > 1.0 - j_w * 0.7)

    # Per-brick tonal variation so bricks don't look repetitive
    brick_hash = ((row_idx * 17 + col_idx * 31) % 7) / 6.0 - 0.5
    bevel = np.clip(1.0 + 0.18 * (0.5 - row_frac) - 0.12 * (0.5 - col_frac), 0.75, 1.22)

    for c in range(3):
        wall[:, :, c] = wb[c] * (1.0 + 0.22 * brick_hash) * bevel * (0.68 + 0.50 * grunge) + (fine - 0.5) * 20.0
        wall[is_mortar, c] = wm[c] * (0.7 + 0.5 * grunge[is_mortar])

    # Diagonal masonry cracks & spalled chunks
    diag_crack = np.abs(np.sin((u * 2.0 + v * 3.0 + 0.25 * grunge) * math.pi)) < 0.045
    wall[diag_crack] = wm * 0.85

    # Vertical water/blood/slime grime streaks running down from top and bottom
    drip_factor = np.clip((1.0 - v * 1.3) * (0.4 + 0.8 * hash_noise_2d(size, size, scale=8, seed=seed + 19)), 0.0, 1.0)
    stain_mask = (grunge * drip_factor) > 0.36
    for c in range(3):
        wall[stain_mask, c] = wall[stain_mask, c] * 0.45 + ws[c] * 0.55

    out["wall"] = Image.fromarray(psx_quantize_dither(wall, levels=20, dither_strength=13.0), mode="RGB")

    # 2. FLOOR TEXTURE (Heavy slab tiles + recessed iron drainage grating + corner bolts)
    floor_img = np.zeros((size, size, 3), dtype=np.float32)
    tile_u = (u * 2.0) % 1.0
    tile_v = (v * 2.0) % 1.0
    tile_seam = (tile_u < 0.06) | (tile_u > 0.94) | (tile_v < 0.06) | (tile_v > 0.94)
    center_grate = (u > 0.28) & (u < 0.72) & (v > 0.28) & (v < 0.72)
    grate_holes = center_grate & (((xx // 4) % 2 == 0) & ((yy // 4) % 2 == 0))

    for c in range(3):
        floor_img[:, :, c] = fb[c] * (0.68 + 0.50 * grunge) + (fine - 0.5) * 18.0
        floor_img[tile_seam, c] = fg[c] * (0.8 + 0.3 * grunge[tile_seam])
        floor_img[center_grate, c] = fb[c] * 0.72 * (0.7 + 0.4 * grunge[center_grate])
        floor_img[grate_holes, c] = fg[c] * 0.85

    # Stain pools near seams
    floor_stain = (grunge > 0.64) & ~grate_holes
    for c in range(3):
        floor_img[floor_stain, c] = floor_img[floor_stain, c] * 0.5 + ws[c] * 0.5

    out["floor"] = Image.fromarray(psx_quantize_dither(floor_img, levels=20, dither_strength=13.0), mode="RGB")

    # 3. CEILING TEXTURE (Coffered vault ribs + overhead pipes & dark recesses)
    ceil_img = np.zeros((size, size, 3), dtype=np.float32)
    rib_mask = (u < 0.12) | (u > 0.88) | (v < 0.12) | (v > 0.88) | (np.abs(u - 0.50) < 0.07) | (np.abs(v - 0.50) < 0.07)
    coffer_deep = (u > 0.18) & (u < 0.40) & (v > 0.18) & (v < 0.40)
    coffer_deep |= (u > 0.60) & (u < 0.82) & (v > 0.18) & (v < 0.40)
    coffer_deep |= (u > 0.18) & (u < 0.40) & (v > 0.60) & (v < 0.82)
    coffer_deep |= (u > 0.60) & (u < 0.82) & (v > 0.60) & (v < 0.82)

    for c in range(3):
        ceil_img[:, :, c] = cb[c] * (0.70 + 0.45 * grunge) + (fine - 0.5) * 15.0
        ceil_img[rib_mask, c] = cb[c] * 1.25 * (0.75 + 0.35 * grunge[rib_mask])
        ceil_img[coffer_deep, c] = wm[c] * (0.75 + 0.35 * grunge[coffer_deep])

    out["ceiling"] = Image.fromarray(psx_quantize_dither(ceil_img, levels=18, dither_strength=12.0), mode="RGB")

    # 4. IN-BETWEEN TRIM / BASEBOARD / MOLDING TEXTURE (Cornice top, frieze middle, hazard/riveted baseboard bottom)
    trim_img = np.zeros((size, size, 3), dtype=np.float32)
    for c in range(3):
        trim_img[:, :, c] = wb[c] * 0.85 * (0.70 + 0.45 * grunge) + (fine - 0.5) * 16.0

    # Top cornice molding (v < 0.22)
    cornice = (v < 0.22)
    trim_img[cornice] *= 1.20
    # Horizontal shadow grooves
    grooves = (np.abs(v - 0.22) < 0.03) | (np.abs(v - 0.48) < 0.03) | (np.abs(v - 0.74) < 0.03)
    trim_img[grooves] = wm * 0.85
    # Middle accent / hazard chevron or frieze band (v: 0.50..0.72)
    band = (v >= 0.50) & (v < 0.72)
    stripe = ((np.floor((u * 12.0 + v * 8.0)) % 2) == 0)
    for c in range(3):
        trim_img[band & stripe, c] = ta[c] * (0.75 + 0.35 * grunge[band & stripe])
        trim_img[band & ~stripe, c] = wm[c] * (0.85 + 0.25 * grunge[band & ~stripe])
    # Heavy riveted steel baseboard kickplate (v >= 0.76)
    baseboard = (v >= 0.76)
    for c in range(3):
        trim_img[baseboard, c] = dm[c] * 0.78 * (0.7 + 0.4 * grunge[baseboard])

    out["trim"] = Image.fromarray(psx_quantize_dither(trim_img, levels=20, dither_strength=12.0), mode="RGB")

    # 5. IN-BETWEEN PILLAR / SUPPORT COLUMN TEXTURE (Vertical reinforced ribs + bolted collar bands)
    pillar_img = np.zeros((size, size, 3), dtype=np.float32)
    flute = 0.82 + 0.32 * np.cos(u * 4.0 * 2.0 * math.pi)
    collar = (v < 0.14) | (v > 0.86) | (np.abs(v - 0.50) < 0.06)
    for c in range(3):
        pillar_img[:, :, c] = wb[c] * flute * (0.70 + 0.45 * grunge) + (fine - 0.5) * 16.0
        pillar_img[collar, c] = dm[c] * 1.12 * (0.75 + 0.35 * grunge[collar])
    rivets = collar & ((xx % 16 >= 6) & (xx % 16 <= 9)) & ((yy % 8 >= 2) & (yy % 8 <= 5))
    pillar_img[rivets] = ta * 1.1

    out["pillar"] = Image.fromarray(psx_quantize_dither(pillar_img, levels=20, dither_strength=12.0), mode="RGB")

    # 6. IN-BETWEEN BULKHEAD DOOR / GATE TEXTURE (Heavy framed gate with X-brace & center wheel latch)
    door_img = np.zeros((size, size, 3), dtype=np.float32)
    frame = (u < 0.12) | (u > 0.88) | (v < 0.10) | (v > 0.90) | (np.abs(v - 0.50) < 0.06)
    x_brace = (np.abs(u - v) < 0.055) | (np.abs(u - (1.0 - v)) < 0.055)
    wheel = (((u - 0.50) / 0.16) ** 2 + ((v - 0.50) / 0.16) ** 2 < 1.0) & (
        ((u - 0.50) / 0.10) ** 2 + ((v - 0.50) / 0.10) ** 2 > 1.0
    )
    for c in range(3):
        door_img[:, :, c] = dm[c] * (0.68 + 0.46 * grunge) + (fine - 0.5) * 16.0
        door_img[frame | x_brace, c] = dm[c] * 1.25 * (0.75 + 0.35 * grunge[frame | x_brace])
        door_img[wheel, c] = ta[c] * (0.80 + 0.30 * grunge[wheel])

    out["door"] = Image.fromarray(psx_quantize_dither(door_img, levels=20, dither_strength=12.0), mode="RGB")

    return out


# ==============================================================================
# PART 7: ANIMATION RIG & EXPORTERS (.OBJ, .GLB, .BBMODEL)
# ==============================================================================
def get_enemy_animations(enemy_type: str) -> dict:
    """
    Returns Blockbench / glTF keyframe animations for `idle`, `walk`, `attack`, `hit`, `death`.
    Rotations are in degrees (X=pitch forward/back, Y=yaw, Z=roll).
    """
    if enemy_type == "melee":
        # Melee Buff Amputee Zombie: attacks with a violent full-body HEADBUTT / SKULL-SLAM lunge!
        return {
            "idle": {
                "loop": "loop",
                "length": 1.6,
                "bones": {
                    "Torso": {"rotation": {"0.0": [4, 0, 0], "0.8": [11, 0, 2], "1.6": [4, 0, 0]}},
                    "Head": {"rotation": {"0.0": [6, 0, -3], "0.8": [15, -4, 4], "1.6": [6, 0, -3]}},
                    "Special": {"rotation": {"0.0": [0, 0, 0], "0.8": [8, 0, 0], "1.6": [0, 0, 0]}},
                    "LeftThigh": {"rotation": {"0.0": [-3, 0, 0], "0.8": [-6, 0, 0], "1.6": [-3, 0, 0]}},
                    "RightThigh": {"rotation": {"0.0": [3, 0, 0], "0.8": [6, 0, 0], "1.6": [3, 0, 0]}},
                },
            },
            "walk": {
                "loop": "loop",
                "length": 1.0,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.25": [0, -0.05, 0], "0.5": [0, 0, 0], "0.75": [0, -0.05, 0], "1.0": [0, 0, 0]}},
                    "Torso": {"rotation": {"0.0": [12, -8, -4], "0.5": [12, 8, 4], "1.0": [12, -8, -4]}},
                    "Head": {"rotation": {"0.0": [14, 6, 3], "0.5": [18, -6, -3], "1.0": [14, 6, 3]}},
                    "LeftThigh": {"rotation": {"0.0": [-32, 0, 0], "0.5": [28, 0, 0], "1.0": [-32, 0, 0]}},
                    "LeftShin": {"rotation": {"0.0": [8, 0, 0], "0.25": [36, 0, 0], "0.5": [6, 0, 0], "1.0": [8, 0, 0]}},
                    "RightThigh": {"rotation": {"0.0": [28, 0, 0], "0.5": [-32, 0, 0], "1.0": [28, 0, 0]}},
                    "RightShin": {"rotation": {"0.0": [6, 0, 0], "0.5": [8, 0, 0], "0.75": [36, 0, 0], "1.0": [6, 0, 0]}},
                },
            },
            "attack": {
                # Violent Headbutt Lunge: winds torso & head sharply back (0.0 -> 0.25s), then slams skull forward (0.42s)!
                "loop": "once",
                "length": 0.9,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.25": [0, -0.04, -0.08], "0.42": [0, -0.08, 0.22], "0.9": [0, 0, 0]}},
                    "Torso": {"rotation": {"0.0": [8, 0, 0], "0.25": [-28, 0, 0], "0.42": [48, 0, 0], "0.65": [22, 0, 0], "0.9": [8, 0, 0]}},
                    "Head": {"rotation": {"0.0": [6, 0, 0], "0.25": [-36, 0, -4], "0.42": [54, 0, 3], "0.65": [18, 0, 0], "0.9": [6, 0, 0]}},
                    "Special": {"rotation": {"0.0": [0, 0, 0], "0.25": [-22, 0, 0], "0.42": [32, 0, 0], "0.9": [0, 0, 0]}},
                    "LeftThigh": {"rotation": {"0.0": [0, 0, 0], "0.25": [18, 0, 0], "0.42": [-34, 0, 0], "0.9": [0, 0, 0]}},
                    "RightThigh": {"rotation": {"0.0": [0, 0, 0], "0.25": [-14, 0, 0], "0.42": [24, 0, 0], "0.9": [0, 0, 0]}},
                },
            },
            "hit": {
                "loop": "once",
                "length": 0.5,
                "bones": {
                    "Torso": {"rotation": {"0.0": [0, 0, 0], "0.12": [-26, 8, -6], "0.5": [6, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.12": [-38, -12, 10], "0.5": [6, 0, 0]}},
                },
            },
            "death": {
                "loop": "hold",
                "length": 1.1,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.5": [0, -0.35, -0.05], "1.1": [0, -0.82, 0.25]}, "rotation": {"0.0": [0, 0, 0], "0.5": [25, 0, 0], "1.1": [86, 0, 4]}},
                    "Torso": {"rotation": {"0.0": [0, 0, 0], "0.5": [-18, 0, 0], "1.1": [12, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.5": [-25, 0, 0], "1.1": [-15, 18, 0]}},
                    "LeftThigh": {"rotation": {"0.0": [0, 0, 0], "0.5": [-55, 0, 0], "1.1": [-8, 0, 0]}},
                    "LeftShin": {"rotation": {"0.0": [0, 0, 0], "0.5": [95, 0, 0], "1.1": [15, 0, 0]}},
                    "RightThigh": {"rotation": {"0.0": [0, 0, 0], "0.5": [-48, 0, 0], "1.1": [-5, 0, 0]}},
                    "RightShin": {"rotation": {"0.0": [0, 0, 0], "0.5": [88, 0, 0], "1.1": [12, 0, 0]}},
                },
            },
        }
    elif enemy_type == "ranged":
        # Ranged Skinny Suit Pistol Zombie: aims pistol and fires with sharp recoil kick
        return {
            "idle": {
                "loop": "loop",
                "length": 1.8,
                "bones": {
                    "Torso": {"rotation": {"0.0": [3, -4, 0], "0.9": [7, 4, 3], "1.8": [3, -4, 0]}},
                    "Head": {"rotation": {"0.0": [2, 4, -4], "0.9": [6, -5, 5], "1.8": [2, 4, -4]}},
                    "Special": {"rotation": {"0.0": [4, 0, 0], "0.9": [-3, 0, 0], "1.8": [4, 0, 0]}},
                },
            },
            "walk": {
                "loop": "loop",
                "length": 1.1,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.28": [0, -0.04, 0], "0.55": [0, 0, 0], "0.82": [0, -0.04, 0], "1.1": [0, 0, 0]}},
                    "Torso": {"rotation": {"0.0": [8, -6, -3], "0.55": [8, 6, 3], "1.1": [8, -6, -3]}},
                    "Head": {"rotation": {"0.0": [-4, 6, -5], "0.55": [2, -6, 5], "1.1": [-4, 6, -5]}},
                    "Special": {"rotation": {"0.0": [6, 4, 0], "0.55": [-4, -4, 0], "1.1": [6, 4, 0]}},
                    "LeftThigh": {"rotation": {"0.0": [-26, 0, 0], "0.55": [22, 0, 0], "1.1": [-26, 0, 0]}},
                    "LeftShin": {"rotation": {"0.0": [6, 0, 0], "0.28": [30, 0, 0], "0.55": [4, 0, 0], "1.1": [6, 0, 0]}},
                    "RightThigh": {"rotation": {"0.0": [22, 0, 0], "0.55": [-26, 0, 0], "1.1": [22, 0, 0]}},
                    "RightShin": {"rotation": {"0.0": [4, 0, 0], "0.55": [6, 0, 0], "0.82": [30, 0, 0], "1.1": [4, 0, 0]}},
                },
            },
            "attack": {
                "loop": "once",
                "length": 0.8,
                "bones": {
                    "Torso": {"rotation": {"0.0": [4, 0, 0], "0.22": [0, -10, 0], "0.30": [-14, -14, 0], "0.8": [4, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.22": [-2, 10, 0], "0.30": [-10, 12, 0], "0.8": [0, 0, 0]}},
                    "Special": {"rotation": {"0.0": [0, 0, 0], "0.22": [-6, 0, 0], "0.28": [-32, 0, 0], "0.55": [-4, 0, 0], "0.8": [0, 0, 0]}},
                },
            },
            "hit": {
                "loop": "once",
                "length": 0.5,
                "bones": {
                    "Torso": {"rotation": {"0.0": [0, 0, 0], "0.12": [-22, 12, -5], "0.5": [4, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.12": [-30, -14, 8], "0.5": [0, 0, 0]}},
                    "Special": {"rotation": {"0.0": [0, 0, 0], "0.12": [18, 0, 0], "0.5": [0, 0, 0]}},
                },
            },
            "death": {
                "loop": "hold",
                "length": 1.1,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.5": [0, -0.38, -0.10], "1.1": [0, -0.86, -0.35]}, "rotation": {"0.0": [0, 0, 0], "0.5": [-32, 0, 0], "1.1": [-88, 0, -5]}},
                    "Torso": {"rotation": {"0.0": [0, 0, 0], "0.5": [16, 0, 0], "1.1": [-8, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "1.1": [22, -15, 0]}},
                    "Special": {"rotation": {"0.0": [0, 0, 0], "1.1": [45, 0, 0]}},
                },
            },
        }
    else:
        # Exploder Skinny Creature with Huge Fuel Tank: frantic sprint & volatile tank convulsion
        return {
            "idle": {
                "loop": "loop",
                "length": 1.0,
                "bones": {
                    "Torso": {"rotation": {"0.0": [6, 0, -2], "0.5": [14, 0, 2], "1.0": [6, 0, -2]}},
                    "Head": {"rotation": {"0.0": [0, 0, -3], "0.5": [6, 0, 3], "1.0": [0, 0, -3]}},
                },
            },
            "walk": {
                # Frantic rapid charge toward player under the heavy tank
                "loop": "loop",
                "length": 0.65,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.16": [0, -0.06, 0], "0.32": [0, 0.02, 0], "0.48": [0, -0.06, 0], "0.65": [0, 0, 0]}},
                    "Torso": {"rotation": {"0.0": [16, -8, -5], "0.32": [16, 8, 5], "0.65": [16, -8, -5]}},
                    "Head": {"rotation": {"0.0": [4, 6, 6], "0.32": [10, -6, -6], "0.65": [4, 6, 6]}},
                    "LeftThigh": {"rotation": {"0.0": [-42, 0, 0], "0.32": [36, 0, 0], "0.65": [-42, 0, 0]}},
                    "LeftShin": {"rotation": {"0.0": [14, 0, 0], "0.16": [48, 0, 0], "0.32": [10, 0, 0], "0.65": [14, 0, 0]}},
                    "RightThigh": {"rotation": {"0.0": [36, 0, 0], "0.32": [-42, 0, 0], "0.65": [36, 0, 0]}},
                    "RightShin": {"rotation": {"0.0": [10, 0, 0], "0.32": [14, 0, 0], "0.48": [48, 0, 0], "0.65": [10, 0, 0]}},
                },
            },
            "attack": {
                "loop": "once",
                "length": 0.7,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.25": [0, -0.08, 0.12], "0.45": [0, 0.08, 0.28], "0.7": [0, 0, 0]}},
                    "Torso": {"rotation": {"0.0": [10, 0, 0], "0.25": [28, 0, -6], "0.45": [42, 0, 6], "0.7": [10, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.20": [-14, 0, -8], "0.35": [24, 0, 8], "0.7": [0, 0, 0]}},
                },
            },
            "hit": {
                "loop": "once",
                "length": 0.45,
                "bones": {
                    "Torso": {"rotation": {"0.0": [0, 0, 0], "0.12": [-24, 6, -8], "0.45": [8, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.12": [-18, -8, 12], "0.45": [0, 0, 0]}},
                },
            },
            "death": {
                "loop": "hold",
                "length": 0.9,
                "bones": {
                    "Pelvis": {"position": {"0.0": [0, 0, 0], "0.9": [0, -0.60, 0.15]}, "rotation": {"0.0": [0, 0, 0], "0.9": [84, 0, 0]}},
                    "Head": {"rotation": {"0.0": [0, 0, 0], "0.9": [22, 0, 14]}},
                },
            },
        }


def export_wavefront_obj(parts: dict, obj_path: Path, mtl_name: str, tex_name: str):
    """Exports a multi-part model to Wavefront .obj and .mtl."""
    mtl_path = obj_path.with_name(mtl_name)
    mtl_path.write_text(
        f"# PSX Model Material\nnewmtl psx_mat\nKa 1.0 1.0 1.0\nKd 1.0 1.0 1.0\nKs 0.0 0.0 0.0\nd 1.0\nillum 1\nmap_Kd {tex_name}\n",
        encoding="utf-8",
    )
    lines = [f"# PSX Low-Poly Model\nmtllib {mtl_name}\nusemtl psx_mat\n"]
    v_offset = 1
    for p_name, part in parts.items():
        lines.append(f"o {p_name}\ng {p_name}\n")
        for x, y, z in part.positions:
            lines.append(f"v {x:.5f} {y:.5f} {z:.5f}\n")
        for u, v in part.uvs:
            # Flip V for standard OBJ convention (1.0 - v)
            lines.append(f"vt {u:.5f} {1.0 - v:.5f}\n")
        for nx, ny, nz in part.normals:
            lines.append(f"vn {nx:.5f} {ny:.5f} {nz:.5f}\n")
        for i0, i1, i2 in part.triangles:
            a, b, c = i0 + v_offset, i1 + v_offset, i2 + v_offset
            lines.append(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}\n")
        v_offset += len(part.positions)
    obj_path.write_text("".join(lines), encoding="utf-8")


def export_blockbench_bbmodel(parts: dict, tex_img: Image.Image, bb_path: Path, model_id: str, animations: dict = None):
    """Exports a Blockbench 4.x free-mesh .bbmodel with embedded PNG texture and keyframe animations."""
    import base64
    import io
    import uuid

    buf = io.BytesIO()
    tex_img.save(buf, format="PNG")
    b64_png = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    elements = []
    outliner_by_name = {}
    root_outliner = []
    part_uuids = {}

    for p_name, part in parts.items():
        m_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{model_id}_{p_name}_mesh"))
        g_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{model_id}_{p_name}_group"))
        part_uuids[p_name] = g_uuid

        verts_dict = {}
        for idx, pos in enumerate(part.positions):
            # Blockbench converts 16 units = 1 meter, mesh vertices relative to part pivot
            rel = (pos - part.pivot) * 16.0
            verts_dict[f"v{idx}"] = [round(float(rel[0]), 4), round(float(rel[1]), 4), round(float(rel[2]), 4)]

        faces_dict = {}
        w, h = tex_img.size
        for f_idx, (i0, i1, i2) in enumerate(part.triangles):
            uv0 = part.uvs[i0]
            uv1 = part.uvs[i1]
            uv2 = part.uvs[i2]
            faces_dict[f"f{f_idx}"] = {
                "vertices": [f"v{i0}", f"v{i1}", f"v{i2}"],
                "uv": {
                    f"v{i0}": [round(float(uv0[0] * w), 2), round(float(uv0[1] * h), 2)],
                    f"v{i1}": [round(float(uv1[0] * w), 2), round(float(uv1[1] * h), 2)],
                    f"v{i2}": [round(float(uv2[0] * w), 2), round(float(uv2[1] * h), 2)],
                },
                "texture": 0,
            }

        piv16 = [round(float(part.pivot[0] * 16.0), 4), round(float(part.pivot[1] * 16.0), 4), round(float(part.pivot[2] * 16.0), 4)]
        elements.append(
            {
                "name": f"{p_name}_mesh",
                "type": "mesh",
                "uuid": m_uuid,
                "origin": piv16,
                "rotation": [0, 0, 0],
                "visibility": True,
                "vertices": verts_dict,
                "faces": faces_dict,
            }
        )
        group_obj = {
            "name": p_name,
            "origin": piv16,
            "rotation": [0, 0, 0],
            "uuid": g_uuid,
            "export": True,
            "isOpen": True,
            "visibility": True,
            "children": [m_uuid],
        }
        outliner_by_name[p_name] = group_obj

    for p_name, part in parts.items():
        if part.parent and part.parent in outliner_by_name:
            outliner_by_name[part.parent]["children"].append(outliner_by_name[p_name])
        else:
            root_outliner.append(outliner_by_name[p_name])

    bb_anims = []
    if animations:
        for a_name, a_spec in animations.items():
            animators = {}
            for b_name, channels in a_spec["bones"].items():
                if b_name not in part_uuids:
                    continue
                b_uuid = part_uuids[b_name]
                kfs = []
                for ch_type, ch_frames in channels.items():
                    for t_str, vals in ch_frames.items():
                        scale = 16.0 if ch_type == "position" else 1.0
                        kfs.append(
                            {
                                "channel": ch_type,
                                "time": float(t_str),
                                "interpolation": "linear",
                                "data_points": [{"x": vals[0] * scale, "y": vals[1] * scale, "z": vals[2] * scale}],
                            }
                        )
                animators[b_uuid] = {"name": b_name, "type": "bone", "keyframes": kfs}
            bb_anims.append(
                {
                    "uuid": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{model_id}_anim_{a_name}")),
                    "name": a_name,
                    "loop": a_spec["loop"],
                    "length": a_spec["length"],
                    "snapping": 24,
                    "animators": animators,
                }
            )

    bb_doc = {
        "meta": {"format_version": "4.10", "model_format": "free", "box_uv": False},
        "name": model_id,
        "resolution": {"width": tex_img.size[0], "height": tex_img.size[1]},
        "elements": elements,
        "outliner": root_outliner,
        "textures": [
            {
                "name": f"{model_id}_texture.png",
                "id": "0",
                "uuid": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{model_id}_tex")),
                "source": b64_png,
                "mode": "bitmap",
                "saved": True,
            }
        ],
        "animations": bb_anims,
    }
    bb_path.write_text(json.dumps(bb_doc, indent=2), encoding="utf-8")


def export_binary_glb(parts: dict, tex_img: Image.Image, glb_path: Path):
    """Exports a standard Binary glTF 2.0 (.glb) with embedded PNG texture and hierarchical nodes."""
    import io

    buf = io.BytesIO()
    tex_img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    bin_chunks = bytearray()
    buffer_views = []
    accessors = []
    meshes = []
    nodes = []

    def append_bytes(data: bytes, target: int = None) -> int:
        while len(bin_chunks) % 4 != 0:
            bin_chunks.append(0)
        offset = len(bin_chunks)
        bin_chunks.extend(data)
        bv = {"buffer": 0, "byteOffset": offset, "byteLength": len(data)}
        if target is not None:
            bv["target"] = target
        bv_idx = len(buffer_views)
        buffer_views.append(bv)
        return bv_idx

    part_names = list(parts.keys())
    name_to_node = {name: idx for idx, name in enumerate(part_names)}

    for idx, p_name in enumerate(part_names):
        part = parts[p_name]
        # Positions relative to node pivot
        parent_pivot = parts[part.parent].pivot if (part.parent and part.parent in parts) else np.zeros(3, dtype=np.float32)
        node_translation = (part.pivot - parent_pivot).tolist()

        rel_pos = np.array([p - part.pivot for p in part.positions], dtype=np.float32)
        norms = np.array(part.normals, dtype=np.float32)
        uvs = np.array(part.uvs, dtype=np.float32)
        tris = np.array(part.triangles, dtype=np.uint16).flatten()

        pos_bv = append_bytes(rel_pos.tobytes(), 34962)
        norm_bv = append_bytes(norms.tobytes(), 34962)
        uv_bv = append_bytes(uvs.tobytes(), 34962)
        idx_bv = append_bytes(tris.tobytes(), 34963)

        p_min = rel_pos.min(axis=0).tolist()
        p_max = rel_pos.max(axis=0).tolist()

        pos_acc = len(accessors)
        accessors.append({"bufferView": pos_bv, "componentType": 5126, "count": len(rel_pos), "type": "VEC3", "min": p_min, "max": p_max})
        norm_acc = len(accessors)
        accessors.append({"bufferView": norm_bv, "componentType": 5126, "count": len(norms), "type": "VEC3"})
        uv_acc = len(accessors)
        accessors.append({"bufferView": uv_bv, "componentType": 5126, "count": len(uvs), "type": "VEC2"})
        idx_acc = len(accessors)
        accessors.append({"bufferView": idx_bv, "componentType": 5123, "count": len(tris), "type": "SCALAR"})

        mesh_idx = len(meshes)
        meshes.append(
            {
                "name": f"{p_name}_mesh",
                "primitives": [
                    {
                        "attributes": {"POSITION": pos_acc, "NORMAL": norm_acc, "TEXCOORD_0": uv_acc},
                        "indices": idx_acc,
                        "material": 0,
                    }
                ],
            }
        )

        children = [name_to_node[c_name] for c_name, c_part in parts.items() if c_part.parent == p_name]
        node_obj = {"name": p_name, "mesh": mesh_idx, "translation": [round(x, 5) for x in node_translation]}
        if children:
            node_obj["children"] = children
        nodes.append(node_obj)

    root_nodes = [name_to_node[p_name] for p_name, part in parts.items() if not part.parent]
    img_bv = append_bytes(png_bytes)

    gltf_json = {
        "asset": {"version": "2.0", "generator": "6Shooter PSX Asset Pipeline"},
        "scene": 0,
        "scenes": [{"nodes": root_nodes}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": [
            {
                "name": "PSX_Material",
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicFactor": 0.0,
                    "roughnessFactor": 1.0,
                },
            }
        ],
        "textures": [{"sampler": 0, "source": 0}],
        "images": [{"bufferView": img_bv, "mimeType": "image/png"}],
        "samplers": [{"magFilter": 9728, "minFilter": 9728, "wrapS": 10497, "wrapT": 10497}],
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_chunks)}],
    }

    json_bytes = json.dumps(gltf_json, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "
    while len(bin_chunks) % 4 != 0:
        bin_chunks.append(0)

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_chunks)
    with open(glb_path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_chunks), 0x004E4942))
        f.write(bin_chunks)


# ==============================================================================
# PART 8: SOFTWARE PSX 3D RENDERER FOR VISUAL CRITIQUE CONTACT SHEETS
# ==============================================================================

def render_psx_preview(parts: dict, tex_img: Image.Image, yaw_deg: float, pitch_deg: float = 10.0, img_size: int = 360, draw_head_box: tuple = None) -> Image.Image:
    """
    Renders a crisp software-rasterized PSX 3D view with outward CCW triangles.
    Because screen Y increases downward (`sy_scr = center_y - y2 * scale`), a 3D counter-clockwise
    front-facing triangle projects to `area = (x1-x0)*(y2-y0) - (x2-x0)*(y1-y0) < 0` on screen.
    Wait: let's verify using the 3D view-space normal directly (`fn_z > 0`), which is 100% immune to 2D Y-flip!
    """
    tex_arr = np.array(tex_img, dtype=np.float32)
    th, tw, _ = tex_arr.shape

    canvas = np.full((img_size, img_size, 3), [36, 30, 44], dtype=np.uint8)
    zbuf = np.full((img_size, img_size), -1e9, dtype=np.float32)

    all_pts = np.vstack([np.array(p.positions, dtype=np.float32) for p in parts.values()])
    min_b = all_pts.min(axis=0)
    max_b = all_pts.max(axis=0)
    center = 0.5 * (min_b + max_b)
    span = max(float(max_b[1] - min_b[1]), float(max_b[0] - min_b[0]) * 1.2, 0.5)
    scale = (img_size * 0.78) / span

    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)

    light_dir = _normalize(np.array([0.45, 0.70, 0.65], dtype=np.float32))

    def view_pt(pt):
        p = pt - center
        x1 = p[0] * cy + p[2] * sy
        z1 = -p[0] * sy + p[2] * cy
        y2 = p[1] * cp - z1 * sp
        z2 = p[1] * sp + z1 * cp
        sx = img_size * 0.5 + x1 * scale
        sy_scr = img_size * 0.52 - y2 * scale
        return sx, sy_scr, z2, np.array([x1, y2, z2], dtype=np.float32)

    for part in parts.values():
        pos = np.array(part.positions, dtype=np.float32)
        norms = np.array(part.normals, dtype=np.float32)
        uvs = np.array(part.uvs, dtype=np.float32)

        for i0, i1, i2 in part.triangles:
            p0, p1, p2 = pos[i0], pos[i1], pos[i2]
            x0, y0, z0, v0 = view_pt(p0)
            x1, y1, z1, v1 = view_pt(p1)
            x2, y2, z2, v2 = view_pt(p2)

            # True 3D view-space outward normal test (CCW front face has cross(v1-v0, v2-v0).z > 0)
            fn_view = np.cross(v1 - v0, v2 - v0)
            if fn_view[2] <= 0.0:
                continue

            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(area) < 1e-5:
                continue

            lights = []
            for idx in (i0, i1, i2):
                n = norms[idx]
                nx1 = n[0] * cy + n[2] * sy
                nz1 = -n[0] * sy + n[2] * cy
                ny2 = n[1] * cp - nz1 * sp
                nz2 = n[1] * sp + nz1 * cp
                ndotl = max(0.0, nx1 * light_dir[0] + ny2 * light_dir[1] + nz2 * light_dir[2])
                q_diff = round(ndotl * 4.0) / 4.0
                lights.append(0.45 + 0.68 * q_diff)

            min_x = max(0, int(math.floor(min(x0, x1, x2))))
            max_x = min(img_size - 1, int(math.ceil(max(x0, x1, x2))))
            min_y = max(0, int(math.floor(min(y0, y1, y2))))
            max_y = min(img_size - 1, int(math.ceil(max(y0, y1, y2))))
            if min_x > max_x or min_y > max_y:
                continue

            yy, xx = np.mgrid[min_y : max_y + 1, min_x : max_x + 1]
            px = xx + 0.5
            py = yy + 0.5

            w0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) / area
            w1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) / area
            w2 = 1.0 - w0 - w1

            mask = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not np.any(mask):
                continue

            z_interp = w0 * z0 + w1 * z1 + w2 * z2
            z_slice = zbuf[min_y : max_y + 1, min_x : max_x + 1]
            vis = mask & (z_interp > z_slice)
            if not np.any(vis):
                continue

            z_slice[vis] = z_interp[vis]

            uv0, uv1, uv2 = uvs[i0], uvs[i1], uvs[i2]
            u_interp = w0[vis] * uv0[0] + w1[vis] * uv1[0] + w2[vis] * uv2[0]
            v_interp = w0[vis] * uv0[1] + w1[vis] * uv1[1] + w2[vis] * uv2[1]
            l_interp = w0[vis] * lights[0] + w1[vis] * lights[1] + w2[vis] * lights[2]

            tx = np.clip((u_interp * tw).astype(int), 0, tw - 1)
            ty = np.clip((v_interp * th).astype(int), 0, th - 1)
            sampled = tex_arr[ty, tx] * l_interp[:, None]
            canvas_slice = canvas[min_y : max_y + 1, min_x : max_x + 1]
            canvas_slice[vis] = np.clip(sampled, 0, 255).astype(np.uint8)

    pil_out = Image.fromarray(canvas, mode="RGB")
    if draw_head_box is not None:
        draw = ImageDraw.Draw(pil_out)
        b_min, b_max = draw_head_box
        corners = [
            np.array([b_min[0], b_min[1], b_min[2]]),
            np.array([b_max[0], b_min[1], b_min[2]]),
            np.array([b_max[0], b_max[1], b_min[2]]),
            np.array([b_min[0], b_max[1], b_min[2]]),
            np.array([b_min[0], b_min[1], b_max[2]]),
            np.array([b_max[0], b_min[1], b_max[2]]),
            np.array([b_max[0], b_max[1], b_max[2]]),
            np.array([b_min[0], b_max[1], b_max[2]]),
        ]
        proj_c = [view_pt(c)[:2] for c in corners]
        edges = [(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]
        for a, b in edges:
            draw.line([proj_c[a], proj_c[b]], fill=(255, 64, 64), width=2)
    return pil_out

def main():
    print("Building Enemy 1: Melee Buff Amputee Zombie...")
    melee_parts = build_melee_buff_enemy()
    melee_tex = paint_melee_buff_texture(256)
    melee_anims = get_enemy_animations("melee")

    print("Building Enemy 2: Ranged Skinny Suit Pistol Zombie...")
    ranged_parts = build_ranged_suit_enemy()
    ranged_tex = paint_ranged_suit_texture(256)
    ranged_anims = get_enemy_animations("ranged")

    print("Building Enemy 3: Exploder Skinny Tank-Carrier Creature...")
    exploder_parts = build_exploder_tank_enemy()
    exploder_tex = paint_exploder_tank_texture(256)
    exploder_anims = get_enemy_animations("exploder")

    print("Building Health Drop (3D Floating Plus Sign) & Ammo Drop (Revolver Cartridge)...")
    health_parts = build_health_drop_plus()
    health_tex = paint_health_drop_texture(128)
    ammo_parts = build_ammo_drop_cartridge()
    ammo_tex = paint_ammo_drop_texture(128)

    # Export all 3 enemies + 2 drops to .glb, .obj, .bbmodel, .png in PACK_DIR
    models_dir = PACK_DIR / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    asset_specs = [
        ("melee_buff_zombie", melee_parts, melee_tex, melee_anims),
        ("ranged_suit_zombie", ranged_parts, ranged_tex, ranged_anims),
        ("exploder_tank_zombie", exploder_parts, exploder_tex, exploder_anims),
        ("health_drop_plus", health_parts, health_tex, None),
        ("ammo_drop_cartridge", ammo_parts, ammo_tex, None),
    ]

    for name, parts, tex, anims in asset_specs:
        tex_path = models_dir / f"{name}_texture.png"
        tex.save(tex_path)
        export_wavefront_obj(parts, models_dir / f"{name}.obj", f"{name}.mtl", f"{name}_texture.png")
        export_binary_glb(parts, tex, models_dir / f"{name}.glb")
        export_blockbench_bbmodel(parts, tex, models_dir / f"{name}.bbmodel", name, anims)
        tri_count = sum(len(p.triangles) for p in parts.values())
        print(f"  Exported {name}: {tri_count} triangles (.glb, .obj, .bbmodel, .png)")

    # Generate 5 Floor Environment Texture Sets (5 floors x 6 types = 30 PNGs)
    print("Generating 30 PSX Environment Textures across 5 Floors...")
    tex_out_dir = PACK_DIR / "assets/textures/world"
    tex_out_dir.mkdir(parents=True, exist_ok=True)

    all_floor_sets = {}
    for theme in FLOOR_THEMES:
        f_id = theme["id"]
        t_set = generate_floor_texture_set(theme, size=128)
        all_floor_sets[f_id] = t_set
        for t_kind, img in t_set.items():
            img.save(tex_out_dir / f"{f_id}_{t_kind}.png")

    # Also save the standard 6Shooter world texture names (`*_albedo.png`) mapped from the 5 floors
    compat_map = {
        "catacomb_brick_albedo.png": all_floor_sets["floor1"]["wall"],
        "rusted_iron_albedo.png": all_floor_sets["floor1"]["door"],
        "floor_slabs_albedo.png": all_floor_sets["floor1"]["floor"],
        "ceiling_vault_albedo.png": all_floor_sets["floor1"]["ceiling"],
        "bone_ossuary_albedo.png": all_floor_sets["floor3"]["wall"],
        "blood_stone_albedo.png": all_floor_sets["floor5"]["wall"],
        "plasma_conduit_albedo.png": all_floor_sets["floor4"]["wall"],
        "hazard_trim_albedo.png": all_floor_sets["floor1"]["trim"],
    }
    for fname, img in compat_map.items():
        img.save(tex_out_dir / fname)

    # Render Contact Sheets for visual inspection via view_file!
    print("Rendering Visual Critique Contact Sheets...")
    sheet_enemies = Image.new("RGB", (1480, 1140), (24, 20, 30))
    draw_e = ImageDraw.Draw(sheet_enemies)

    enemy_rows = [
        ("ENEMY 1: MELEE BUFF AMPUTEE (No Arms, Jaw Falling Off, Headbutt, Peeling Skin)", melee_parts, melee_tex),
        ("ENEMY 2: RANGED SKINNY SUIT ZOMBIE (Early Stage, Tattered Suit, Holds Pistol)", ranged_parts, ranged_tex),
        ("ENEMY 3: EXPLODER SKINNY TANK CARRIER (Huge 1-Hit Headshot Fuel Tank)", exploder_parts, exploder_tex),
    ]
    for r_idx, (title, parts, tex) in enumerate(enemy_rows):
        y_top = 15 + r_idx * 375
        draw_e.text((20, y_top), title, fill=(235, 220, 245))
        head_pos = np.array(parts["Head"].positions, dtype=np.float32)
        h_box = (head_pos.min(axis=0), head_pos.max(axis=0))

        v_front = render_psx_preview(parts, tex, yaw_deg=15.0, pitch_deg=8.0, img_size=330, draw_head_box=h_box)
        v_side = render_psx_preview(parts, tex, yaw_deg=65.0, pitch_deg=10.0, img_size=330)
        v_back = render_psx_preview(parts, tex, yaw_deg=160.0, pitch_deg=8.0, img_size=330)
        tex_prev = tex.resize((330, 330), Image.NEAREST)

        sheet_enemies.paste(v_front, (20, y_top + 25))
        sheet_enemies.paste(v_side, (370, y_top + 25))
        sheet_enemies.paste(v_back, (720, y_top + 25))
        sheet_enemies.paste(tex_prev, (1090, y_top + 25))

    enemies_preview_path = INTER_DIR / "preview_enemies_contact_sheet.png"
    sheet_enemies.save(enemies_preview_path)

    # Render Pickups + 5 Floor Textures Contact Sheet
    sheet_env = Image.new("RGB", (1480, 1180), (24, 20, 30))
    draw_env = ImageDraw.Draw(sheet_env)
    draw_env.text((20, 12), "HEALTH DROP (3D Floating Plus Sign) & AMMO DROP (Revolver Cartridge Speedloader)", fill=(235, 220, 245))

    hp_1 = render_psx_preview(health_parts, health_tex, yaw_deg=28.0, pitch_deg=18.0, img_size=260)
    hp_2 = render_psx_preview(health_parts, health_tex, yaw_deg=68.0, pitch_deg=-12.0, img_size=260)
    am_1 = render_psx_preview(ammo_parts, ammo_tex, yaw_deg=25.0, pitch_deg=26.0, img_size=260)
    am_2 = render_psx_preview(ammo_parts, ammo_tex, yaw_deg=75.0, pitch_deg=38.0, img_size=260)

    sheet_env.paste(hp_1, (20, 38))
    sheet_env.paste(hp_2, (295, 38))
    sheet_env.paste(health_tex.resize((160, 160), Image.NEAREST), (570, 88))
    sheet_env.paste(am_1, (760, 38))
    sheet_env.paste(am_2, (1035, 38))
    sheet_env.paste(ammo_tex.resize((160, 160), Image.NEAREST), (1305, 88))

    # 5 Floors x 6 Texture Types grid below
    kinds = ["wall", "floor", "ceiling", "trim", "pillar", "door"]
    for f_idx, theme in enumerate(FLOOR_THEMES):
        f_id = theme["id"]
        y_row = 325 + f_idx * 168
        draw_env.text((20, y_row), f"{theme['name']} ({theme['desc']})", fill=(230, 210, 190))
        for k_idx, k_name in enumerate(kinds):
            x_col = 20 + k_idx * 240
            t_img = all_floor_sets[f_id][k_name].resize((132, 132), Image.NEAREST)
            sheet_env.paste(t_img, (x_col, y_row + 22))
            draw_env.text((x_col + 140, y_row + 65), f"{f_id}_\n{k_name}", fill=(180, 175, 195))

    env_preview_path = INTER_DIR / "preview_drops_and_floors_sheet.png"
    sheet_env.save(env_preview_path)

    print("PREVIEW_ENEMIES:", enemies_preview_path.resolve())
    print("PREVIEW_ENV:", env_preview_path.resolve())


if __name__ == "__main__":
    main()
