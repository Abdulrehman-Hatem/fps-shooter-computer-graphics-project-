"""
level_props_3d.py
=================
Drop-in 15-Asset Low-Poly 3D Environment, Cover & Lighting Suite for PyOpenGL + PyGLM + GLFW.
Matches the retro PS1 / dark-fantasy industrial-catacomb aesthetic of `melee_enemy_model.py`.

Includes 15 Procedural 3D Props (Small Clutter -> Medium Tactical Cover -> Large Architectural Anchors):
  [5 LIGHT SOURCES with Emissive Glow, Procedural Flicker & Dynamic PointLight Export]
    1. "caged_ceiling_pendant"     : Hanging Caged Ceiling Lamp (Amber filament bulb + pendulum sway)
    2. "industrial_flood_bar"      : Dual-Tube Ceiling Strip Lamp (Cold cyan fluorescent hum & stutter flicker)
    3. "wall_torch_sconce"         : Rusted Iron Wall Torch Sconce (Flickering crimson-amber flame + rising embers)
    4. "sacrificial_floor_brazier" : Spiked Bone & Iron Floor Brazier (Roaring fire bowl + floating ember particles)
    5. "portable_tripod_worklight" : Tall Tripod Floodlight Work Stand (Directional warm halogen flood beam)

  [10 SMALL-TO-LARGE DEPTH, HAZARD & COVER PROPS with World AABB Collision & Shootable Barrel Detonation]
    6. "volatile_plasma_canister"  : Small Shootable Explosive Fuel Drum (Detonates into 3D shrapnel/embers on hitscan!)
    7. "skull_cairn_totem"         : Small Stacked Bone & Horned Skull Marker Pile with Iron Stake
    8. "rusted_ammo_crate"         : Small-Medium Reinforced Iron & Charred Timber Supply Crate (Stackable)
    9. "chained_stone_coffin"      : Medium Heavy Stone Sarcophagus Wrapped in Rusted Iron Chains (Solid Cover)
   10. "corroded_pipe_cluster"     : Medium Modular Wall Steam/Blood Pipe Manifold with Red Valve Wheel
   11. "barbed_iron_barricade"     : Medium Angled Trench Shield with Bone Spikes (Slide/Crouch Cover)
   12. "sacrificial_blood_altar"   : Medium-Large Stepped Stone Dais & Glowing Runic Basin Centerpiece
   13. "broken_catacomb_pillar"    : Large 3.4m Ribbed Brutalist Stone Support Column (Full LOS Blocker)
   14. "abyssal_obelisk_monolith"  : Large 4.1m Tapered Obsidian-Iron Spire with Pulsing Runic Core Fissure
   15. "iron_archway_gate"         : Large 3.8m Monumental Spiked Doorway Arch (Left & Right Pillar Colliders + Walkable Gap)
"""

import math
import ctypes
import numpy as np
from OpenGL.GL import *
from OpenGL.GL import shaders
import glm


# ==============================================================================
# 1. PROCEDURAL 64x64 RETRO PS1 ENVIRONMENT & LIGHTING TEXTURE ATLAS
# ==============================================================================
def generate_props_texture_rgba(seed: int = 77) -> np.ndarray:
    """
    Generates the 64x64 RGBA uint8 pixel-art texture atlas in memory:
      - Q1 (Top-Left     0..31,  0..31): Weathered catacomb stone, dark mortar & moss/blood stains
      - Q2 (Top-Right   32..63,  0..31): Emissive light cores (Amber bulb/flame, Cyan tube, Red-Orange plasma rune)
      - Q3 (Bottom-Left  0..31, 32..63): Rusted corrugated iron, rivets & chains
      - Q4 (Bottom-Right32..63, 32..63): Calcified skull/bone ivory & dark charred crate timber
    """
    rng = np.random.default_rng(seed)
    tex = np.zeros((64, 64, 4), dtype=np.uint8)

    for y in range(64):
        for x in range(64):
            noise = int(rng.integers(-12, 13))
            if x < 32 and y < 32:
                br, bg, bb = 92, 88, 84
                mortar = (y % 8 == 0) or ((x + (y // 8) * 7) % 11 == 0)
                if mortar:
                    br, bg, bb = 45, 42, 40
                elif ((x * 5 + y * 9) % 23) < 3:
                    br += 18; bg -= 12; bb -= 14
                r, g, b = br + noise, bg + noise, bb + noise

            elif x >= 32 and y < 32:
                lx, ly = x - 32, y
                if ly < 16:
                    cage = (lx in (0, 1, 15, 30, 31) or ly in (0, 1, 14, 15))
                    if cage:
                        r, g, b = 55 + noise, 38 + noise, 30 + noise
                    else:
                        dist = math.hypot(lx - 15.5, ly - 7.5)
                        r = 255
                        g = int(np.clip(225 - dist * 8 + noise, 110, 255))
                        b = int(np.clip(115 - dist * 9 + noise, 20, 180))
                else:
                    cage = (lx in (0, 1, 30, 31) or ly in (16, 17, 30, 31))
                    if cage:
                        r, g, b = 48 + noise, 54 + noise, 62 + noise
                    elif lx < 16:
                        r, g, b = 155 + noise, 248 + noise, 255
                    else:
                        r, g, b = 250 + noise, 95 + noise, 30 + noise

            elif x < 32 and y >= 32:
                lx, ly = x, y - 32
                band = (ly in (4, 5, 15, 16, 26, 27) or lx in (3, 4, 27, 28))
                rivet = (lx in (6, 25) and (ly % 6 == 2))
                if rivet:
                    r, g, b = 145 + noise, 110 + noise, 88 + noise
                elif band:
                    r, g, b = 68 + noise, 44 + noise, 34 + noise
                else:
                    rust = int(14 * math.sin(lx * 0.5 + ly * 0.3))
                    r, g, b = 88 + rust + noise, 66 + rust // 2 + noise, 58 + noise

            else:
                lx, ly = x - 32, y - 32
                if ly < 16:
                    cracks = ((lx * 7 + ly * 13) % 17 == 0)
                    if cracks:
                        r, g, b = 78 + noise, 64 + noise, 52 + noise
                    else:
                        r, g, b = 192 + noise, 176 + noise, 142 + noise
                else:
                    plank_gap = (ly in (16, 21, 26, 31))
                    grain = int(8 * math.sin(lx * 0.4))
                    if plank_gap:
                        r, g, b = 32 + noise // 2, 24 + noise // 2, 20 + noise // 2
                    else:
                        r, g, b = 82 + grain + noise, 58 + grain + noise, 42 + noise

            tex[y, x] = [
                int(np.clip(r, 8, 255)),
                int(np.clip(g, 8, 255)),
                int(np.clip(b, 8, 255)),
                255,
            ]
    return tex


# ==============================================================================
# 2. LOW-POLY PRISM BUILDER & 15 PROP SPECIFICATIONS
# ==============================================================================
UV_STONE  = (0.02, 0.02, 0.48, 0.48)
UV_AMBER  = (0.53, 0.02, 0.97, 0.23)
UV_CYAN   = (0.53, 0.27, 0.73, 0.48)
UV_PLASMA = (0.77, 0.27, 0.97, 0.48)
UV_IRON   = (0.02, 0.52, 0.48, 0.98)
UV_BONE   = (0.52, 0.52, 0.98, 0.73)
UV_WOOD   = (0.52, 0.77, 0.98, 0.98)


def _make_prism(w_bot, d_bot, w_top, d_top, y0, y1, uv_rect, base_offset=(0.0, 0.0), top_offset=(0.0, 0.0)):
    """
    Returns interleaved float32 vertex array [x, y, z, nx, ny, nz, u, v] (36 vertices = 12 triangles).
    Note: Vertices using UV_AMBER, UV_CYAN, or UV_PLASMA have UV.u > 0.50 and UV.v < 0.50,
    which the fragment shader automatically renders with full emissive self-illumination!
    """
    u0, v0, u1, v1 = uv_rect
    bx, bz = base_offset
    tx, tz = top_offset
    wb, db = w_bot * 0.5, d_bot * 0.5
    wt, dt = w_top * 0.5, d_top * 0.5

    b0 = [-wb + bx, y0, -db + bz]
    b1 = [ wb + bx, y0, -db + bz]
    b2 = [ wb + bx, y0,  db + bz]
    b3 = [-wb + bx, y0,  db + bz]

    t0 = [-wt + tx, y1, -dt + tz]
    t1 = [ wt + tx, y1, -dt + tz]
    t2 = [ wt + tx, y1,  dt + tz]
    t3 = [-wt + tx, y1,  dt + tz]

    quads = [
        (b1, b0, t0, t1),
        (b3, b2, t2, t3),
        (b2, b1, t1, t2),
        (b0, b3, t3, t0),
        (t0, t3, t2, t1),
        (b0, b1, b2, b3),
    ]

    verts = []
    tile_meter = 0.85  # 1 brick/metal texture tile = 0.85 world meters (uniform density across small & huge faces)
    du_full = u1 - u0
    dv_full = v1 - v0

    for q in quads:
        p0, p1, p2, p3 = [np.array(p, dtype=np.float32) for p in q]
        n = np.cross(p1 - p0, p3 - p0)
        norm_len = np.linalg.norm(n)
        n = (n / norm_len) if norm_len > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)

        # Measure real world width and height of this quad face
        face_w = max(0.08, float(0.5 * (np.linalg.norm(p1 - p0) + np.linalg.norm(p2 - p3))))
        face_h = max(0.08, float(0.5 * (np.linalg.norm(p3 - p0) + np.linalg.norm(p2 - p1))))

        tiles_u = face_w / tile_meter
        tiles_v = face_h / tile_meter
        nx_seg = max(1, int(math.ceil(tiles_u)))
        ny_seg = max(1, int(math.ceil(tiles_v)))

        for iy in range(ny_seg):
            ty0 = iy / float(ny_seg)
            ty1 = (iy + 1) / float(ny_seg)
            # Fractional UV height for this row cell (clamped inside [v0..v1] quadrant)
            sv0 = iy * (tiles_v / float(ny_seg))
            sv1 = (iy + 1) * (tiles_v / float(ny_seg))
            frac_v0 = min(1.0, max(0.0, sv0 - math.floor(sv0)))
            frac_v1 = min(1.0, max(0.08, sv1 - math.floor(sv0)))
            cv_bot = v0 + frac_v1 * dv_full
            cv_top = v0 + frac_v0 * dv_full

            # Interpolate left & right edges vertically
            left_b  = p0 * (1.0 - ty0) + p3 * ty0
            left_t  = p0 * (1.0 - ty1) + p3 * ty1
            right_b = p1 * (1.0 - ty0) + p2 * ty0
            right_t = p1 * (1.0 - ty1) + p2 * ty1

            for ix in range(nx_seg):
                tx0 = ix / float(nx_seg)
                tx1 = (ix + 1) / float(nx_seg)
                su0 = ix * (tiles_u / float(nx_seg))
                su1 = (ix + 1) * (tiles_u / float(nx_seg))
                frac_u0 = min(1.0, max(0.0, su0 - math.floor(su0)))
                frac_u1 = min(1.0, max(0.08, su1 - math.floor(su0)))
                cu_left  = u0 + frac_u0 * du_full
                cu_right = u0 + frac_u1 * du_full

                c00 = left_b * (1.0 - tx0) + right_b * tx0
                c10 = left_b * (1.0 - tx1) + right_b * tx1
                c11 = left_t * (1.0 - tx1) + right_t * tx1
                c01 = left_t * (1.0 - tx0) + right_t * tx0

                uv_quad = [(cu_left, cv_bot), (cu_right, cv_bot), (cu_right, cv_top), (cu_left, cv_top)]
                pts = [c00, c10, c11, c01]
                for tri_idx in (0, 1, 2, 0, 2, 3):
                    px, py, pz = pts[tri_idx]
                    tu, tv = uv_quad[tri_idx]
                    verts.append([px, py, pz, n[0], n[1], n[2], tu, tv])

    return np.array(verts, dtype=np.float32)


def build_all_15_prop_specs():
    """
    Returns dict mapping prop_id -> specification dict (mesh vertices, local AABB list, light metadata).
    """
    specs = {
        # 1. Caged Ceiling Pendant Lamp (Light)
        "caged_ceiling_pendant": {
            "category": "light_ceiling",
            "solid": False,
            "is_light": True,
            "light_offset": (0.0, -0.95, 0.0),
            "light_color": (1.00, 0.72, 0.32),
            "light_radius": 9.5,
            "flicker": "pendulum_hum",
            "aabbs": [((-0.24, -1.12, -0.24), (0.24, 0.00, 0.24))],
            "verts": np.vstack([
                _make_prism(0.32, 0.32, 0.24, 0.24, -0.10,  0.00, UV_IRON),
                _make_prism(0.06, 0.06, 0.06, 0.06, -0.62, -0.10, UV_IRON),
                _make_prism(0.46, 0.46, 0.16, 0.16, -0.76, -0.62, UV_IRON),
                _make_prism(0.24, 0.24, 0.28, 0.28, -1.06, -0.76, UV_AMBER),
                _make_prism(0.30, 0.05, 0.30, 0.05, -1.12, -0.76, UV_IRON),
                _make_prism(0.05, 0.30, 0.05, 0.30, -1.12, -0.76, UV_IRON),
            ]),
        },
        # 2. Industrial Dual-Tube Ceiling Strip (Light)
        "industrial_flood_bar": {
            "category": "light_ceiling",
            "solid": False,
            "is_light": True,
            "light_offset": (0.0, -0.45, 0.0),
            "light_color": (0.65, 0.95, 1.00),
            "light_radius": 12.0,
            "flicker": "fluorescent_stutter",
            "aabbs": [((-0.78, -0.42, -0.22), (0.78, 0.00, 0.22))],
            "verts": np.vstack([
                _make_prism(1.40, 0.10, 1.40, 0.10, -0.22,  0.00, UV_IRON),
                _make_prism(1.56, 0.44, 1.48, 0.32, -0.34, -0.20, UV_IRON),
                _make_prism(1.42, 0.10, 1.42, 0.10, -0.40, -0.32, UV_CYAN, (0.0, -0.10), (0.0, -0.10)),
                _make_prism(1.42, 0.10, 1.42, 0.10, -0.40, -0.32, UV_CYAN, (0.0,  0.10), (0.0,  0.10)),
            ]),
        },
        # 3. Rusted Iron Wall Torch Sconce (Light)
        "wall_torch_sconce": {
            "category": "light_wall",
            "solid": False,
            "is_light": True,
            "light_offset": (0.0, 0.38, -0.38),
            "light_color": (1.00, 0.56, 0.18),
            "light_radius": 8.0,
            "flicker": "torch_fire",
            "aabbs": [((-0.15, -0.25, -0.50), (0.15, 0.55, 0.00))],
            "verts": np.vstack([
                _make_prism(0.24, 0.08, 0.20, 0.08, -0.25, 0.25, UV_IRON, (0.0, -0.04), (0.0, -0.04)),
                _make_prism(0.08, 0.34, 0.08, 0.34, -0.08, 0.02, UV_IRON, (0.0, -0.18), (0.0, -0.18)),
                _make_prism(0.12, 0.12, 0.26, 0.26, -0.12, 0.22, UV_IRON, (0.0, -0.32), (0.0, -0.36)),
                _make_prism(0.20, 0.20, 0.08, 0.08,  0.20, 0.54, UV_AMBER,(0.0, -0.36), (0.0, -0.36)),
            ]),
        },
        # 4. Sacrificial Bone & Iron Floor Brazier (Light)
        "sacrificial_floor_brazier": {
            "category": "light_floor",
            "solid": True,
            "is_light": True,
            "light_offset": (0.0, 1.35, 0.0),
            "light_color": (1.00, 0.48, 0.14),
            "light_radius": 11.5,
            "flicker": "torch_fire",
            "aabbs": [((-0.42, 0.00, -0.42), (0.42, 1.35, 0.42))],
            "verts": np.vstack([
                _make_prism(0.76, 0.76, 0.48, 0.48, 0.00, 0.20, UV_STONE),
                _make_prism(0.32, 0.32, 0.28, 0.28, 0.20, 0.72, UV_IRON),
                _make_prism(0.36, 0.36, 0.88, 0.88, 0.72, 1.02, UV_IRON),
                _make_prism(0.68, 0.68, 0.24, 0.24, 1.00, 1.42, UV_AMBER),
                _make_prism(0.12, 0.12, 0.04, 0.04, 0.96, 1.28, UV_BONE, (-0.42, -0.42), (-0.52, -0.52)),
                _make_prism(0.12, 0.12, 0.04, 0.04, 0.96, 1.28, UV_BONE, ( 0.42, -0.42), ( 0.52, -0.52)),
                _make_prism(0.12, 0.12, 0.04, 0.04, 0.96, 1.28, UV_BONE, (-0.42,  0.42), (-0.52,  0.52)),
                _make_prism(0.12, 0.12, 0.04, 0.04, 0.96, 1.28, UV_BONE, ( 0.42,  0.42), ( 0.52,  0.52)),
            ]),
        },
        # 5. Portable Tripod Floodlight Stand (Light)
        "portable_tripod_worklight": {
            "category": "light_floor",
            "solid": True,
            "is_light": True,
            "light_offset": (0.0, 1.80, -0.25),
            "light_color": (1.00, 0.88, 0.62),
            "light_radius": 14.0,
            "flicker": "steady_hum",
            "aabbs": [((-0.38, 0.00, -0.38), (0.38, 1.94, 0.38))],
            "verts": np.vstack([
                _make_prism(0.10, 0.10, 0.08, 0.08, 0.00, 0.70, UV_IRON, ( 0.00, -0.44), (0.0, 0.0)),
                _make_prism(0.10, 0.10, 0.08, 0.08, 0.00, 0.70, UV_IRON, (-0.40,  0.34), (0.0, 0.0)),
                _make_prism(0.10, 0.10, 0.08, 0.08, 0.00, 0.70, UV_IRON, ( 0.40,  0.34), (0.0, 0.0)),
                _make_prism(0.10, 0.10, 0.08, 0.08, 0.68, 1.68, UV_IRON),
                _make_prism(0.56, 0.24, 0.56, 0.24, 1.66, 1.94, UV_IRON),
                _make_prism(0.48, 0.08, 0.48, 0.08, 1.70, 1.90, UV_AMBER, (0.0, -0.14), (0.0, -0.14)),
            ]),
        },
        # 6. Volatile Plasma Fuel Canister (Small Shootable Hazard)
        "volatile_plasma_canister": {
            "category": "small_hazard",
            "solid": True,
            "is_light": False,
            "explosive": True,
            "aabbs": [((-0.24, 0.00, -0.24), (0.24, 1.02, 0.24))],
            "verts": np.vstack([
                _make_prism(0.46, 0.46, 0.46, 0.46, 0.00, 0.16, UV_IRON),
                _make_prism(0.42, 0.42, 0.42, 0.42, 0.16, 0.74, UV_PLASMA),
                _make_prism(0.46, 0.46, 0.46, 0.46, 0.74, 0.90, UV_IRON),
                _make_prism(0.16, 0.16, 0.10, 0.10, 0.90, 1.02, UV_IRON),
            ]),
        },
        # 7. Skull Cairn & Iron Stake Totem (Small Clutter)
        "skull_cairn_totem": {
            "category": "small_clutter",
            "solid": False,
            "is_light": False,
            "aabbs": [((-0.34, 0.00, -0.34), (0.34, 1.15, 0.34))],
            "verts": np.vstack([
                _make_prism(0.68, 0.68, 0.44, 0.44, 0.00, 0.26, UV_BONE),
                _make_prism(0.42, 0.42, 0.28, 0.28, 0.26, 0.56, UV_BONE, (0.04, -0.03), (0.02, -0.02)),
                _make_prism(0.08, 0.08, 0.04, 0.04, 0.20, 1.15, UV_IRON),
                _make_prism(0.28, 0.32, 0.22, 0.26, 0.72, 1.00, UV_BONE, (0.0, -0.04), (0.0, -0.06)),
            ]),
        },
        # 8. Reinforced Iron & Timber Supply Crate (Small-Med Cover)
        "rusted_ammo_crate": {
            "category": "small_cover",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.46, 0.00, -0.46), (0.46, 0.86, 0.46))],
            "verts": np.vstack([
                _make_prism(0.86, 0.86, 0.86, 0.86, 0.00, 0.74, UV_WOOD),
                _make_prism(0.92, 0.92, 0.90, 0.90, 0.72, 0.86, UV_IRON),
                _make_prism(0.90, 0.90, 0.90, 0.90, 0.00, 0.12, UV_IRON),
            ]),
        },
        # 9. Chained Catacomb Sarcophagus (Medium Cover)
        "chained_stone_coffin": {
            "category": "medium_cover",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.48, 0.00, -1.03), (0.48, 0.99, 1.03))],
            "verts": np.vstack([
                _make_prism(0.92, 2.05, 0.84, 1.96, 0.00, 0.78, UV_STONE),
                _make_prism(0.88, 2.00, 0.64, 1.76, 0.78, 0.98, UV_STONE),
                _make_prism(0.96, 0.18, 0.92, 0.18, 0.10, 0.99, UV_IRON, (0.0, -0.50), (0.0, -0.50)),
                _make_prism(0.96, 0.18, 0.92, 0.18, 0.10, 0.99, UV_IRON, (0.0,  0.50), (0.0,  0.50)),
            ]),
        },
        # 10. Corroded Steam & Blood Pipe Manifold (Medium Wall Detail)
        "corroded_pipe_cluster": {
            "category": "medium_wall",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.50, 0.00, -0.24), (0.50, 2.50, 0.20))],
            "verts": np.vstack([
                _make_prism(0.32, 0.32, 0.32, 0.32, 0.00, 2.50, UV_IRON, (-0.32, 0.0), (-0.32, 0.0)),
                _make_prism(0.24, 0.24, 0.24, 0.24, 0.00, 2.50, UV_IRON, ( 0.32, 0.0), ( 0.32, 0.0)),
                _make_prism(0.92, 0.22, 0.92, 0.22, 1.15, 1.35, UV_IRON),
                _make_prism(0.34, 0.10, 0.34, 0.10, 1.10, 1.44, UV_PLASMA, (-0.32, -0.18), (-0.32, -0.18)),
            ]),
        },
        # 11. Barbed Iron Trench Barricade (Medium Tactical Cover)
        "barbed_iron_barricade": {
            "category": "medium_cover",
            "solid": True,
            "is_light": False,
            "aabbs": [((-1.05, 0.00, -0.36), (1.05, 1.25, 0.34))],
            "verts": np.vstack([
                _make_prism(2.10, 0.65, 1.96, 0.28, 0.00, 1.05, UV_IRON, (0.0, 0.0), (0.0, 0.10)),
                _make_prism(0.14, 0.14, 0.04, 0.04, 0.90, 1.38, UV_BONE, (-0.70, -0.10), (-0.70, -0.35)),
                _make_prism(0.14, 0.14, 0.04, 0.04, 0.90, 1.42, UV_BONE, ( 0.00, -0.10), ( 0.00, -0.35)),
                _make_prism(0.14, 0.14, 0.04, 0.04, 0.90, 1.38, UV_BONE, ( 0.70, -0.10), ( 0.70, -0.35)),
            ]),
        },
        # 12. Sacrificial Runic Blood Altar (Medium-Large Centerpiece)
        "sacrificial_blood_altar": {
            "category": "large_centerpiece",
            "solid": True,
            "is_light": False,
            "aabbs": [((-1.20, 0.00, -0.75), (1.20, 1.25, 0.75))],
            "verts": np.vstack([
                _make_prism(2.40, 1.50, 2.20, 1.35, 0.00, 0.24, UV_STONE),
                _make_prism(1.85, 1.05, 1.75, 0.98, 0.24, 0.96, UV_STONE),
                _make_prism(2.05, 1.20, 2.00, 1.15, 0.96, 1.14, UV_IRON),
                _make_prism(1.40, 0.65, 1.40, 0.65, 1.12, 1.17, UV_PLASMA),
                _make_prism(0.18, 0.18, 0.10, 0.10, 1.14, 1.46, UV_BONE, (-0.88, -0.46), (-0.88, -0.46)),
                _make_prism(0.18, 0.18, 0.10, 0.10, 1.14, 1.46, UV_BONE, ( 0.88, -0.46), ( 0.88, -0.46)),
            ]),
        },
        # 13. Ribbed Brutalist Catacomb Pillar (Large LOS Blocker)
        "broken_catacomb_pillar": {
            "category": "large_pillar",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.62, 0.00, -0.62), (0.62, 3.40, 0.62))],
            "verts": np.vstack([
                _make_prism(1.25, 1.25, 1.05, 1.05, 0.00, 0.45, UV_STONE),
                _make_prism(0.88, 0.88, 0.82, 0.82, 0.45, 2.85, UV_STONE),
                _make_prism(0.98, 0.98, 0.98, 0.98, 1.40, 1.62, UV_IRON),
                _make_prism(0.96, 0.96, 1.28, 1.28, 2.85, 3.40, UV_STONE),
            ]),
        },
        # 14. Abyssal Runic Obelisk Monolith (Large Vertical Landmark)
        "abyssal_obelisk_monolith": {
            "category": "large_landmark",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.75, 0.00, -0.75), (0.75, 4.10, 0.75))],
            "verts": np.vstack([
                _make_prism(1.50, 1.50, 1.20, 1.20, 0.00, 0.50, UV_STONE),
                _make_prism(1.05, 1.05, 0.68, 0.68, 0.50, 3.30, UV_IRON),
                _make_prism(0.32, 1.08, 0.22, 0.72, 0.80, 3.00, UV_PLASMA),
                _make_prism(0.68, 0.68, 0.06, 0.06, 3.30, 4.10, UV_PLASMA),
            ]),
        },
        # 15. Monumental Spiked Iron Archway Gate (Large Choke-Point Frame)
        # Uses 2 separate side-column AABBs so the player & enemies can walk right through the middle!
        "iron_archway_gate": {
            "category": "large_archway",
            "solid": True,
            "is_light": False,
            "aabbs": [
                ((-1.85, 0.00, -0.45), (-1.05, 3.10, 0.45)),  # Left column collider
                (( 1.05, 0.00, -0.45), ( 1.85, 3.10, 0.45)),  # Right column collider
            ],
            "verts": np.vstack([
                _make_prism(0.75, 0.85, 0.65, 0.75, 0.00, 3.10, UV_STONE, (-1.45, 0.0), (-1.45, 0.0)),
                _make_prism(0.75, 0.85, 0.65, 0.75, 0.00, 3.10, UV_STONE, ( 1.45, 0.0), ( 1.45, 0.0)),
                _make_prism(3.90, 0.95, 3.70, 0.85, 3.10, 3.75, UV_IRON),
                _make_prism(0.18, 0.18, 0.06, 0.06, 2.70, 3.10, UV_IRON, (-0.75, 0.0), (-0.75, 0.0)),
                _make_prism(0.18, 0.18, 0.06, 0.06, 2.65, 3.10, UV_IRON, ( 0.00, 0.0), ( 0.00, 0.0)),
                _make_prism(0.18, 0.18, 0.06, 0.06, 2.70, 3.10, UV_IRON, ( 0.75, 0.0), ( 0.75, 0.0)),
            ]),
        },
        # 16. Industrial Steel Oil Drum (Arcade clusterable cover prop: 1-3 drums)
        "steel_oil_drum": {
            "category": "small_cover",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.34, 0.00, -0.34), (0.34, 1.06, 0.34))],
            "verts": np.vstack([
                _make_prism(0.62, 0.62, 0.62, 0.62, 0.00, 1.02, UV_IRON),
                _make_prism(0.68, 0.68, 0.68, 0.68, 0.25, 0.33, UV_STONE),
                _make_prism(0.68, 0.68, 0.68, 0.68, 0.68, 0.76, UV_STONE),
                _make_prism(0.66, 0.66, 0.64, 0.64, 1.00, 1.06, UV_IRON),
            ]),
        },
        # 17. Reinforced Industrial Cargo Crate (Arcade clusterable: 1, 2, or 3-stack)
        "industrial_cargo_crate": {
            "category": "small_cover",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.48, 0.00, -0.48), (0.48, 0.96, 0.48))],
            "verts": np.vstack([
                _make_prism(0.92, 0.92, 0.92, 0.92, 0.00, 0.94, UV_WOOD),
                _make_prism(0.98, 0.98, 0.98, 0.98, 0.00, 0.14, UV_IRON),
                _make_prism(0.98, 0.98, 0.98, 0.98, 0.82, 0.96, UV_IRON),
                _make_prism(0.22, 1.00, 0.22, 1.00, 0.06, 0.90, UV_IRON),
            ]),
        },
        # 18. Sandbag Cover Wall (Arcade low gritty cover bunker)
        "sandbag_cover_wall": {
            "category": "medium_cover",
            "solid": True,
            "is_light": False,
            "aabbs": [((-0.94, 0.00, -0.26), (0.94, 0.94, 0.26))],
            "verts": np.vstack([
                # Bottom row (3 bags)
                _make_prism(0.58, 0.44, 0.54, 0.40, 0.00, 0.30, UV_BONE, (-0.60, 0.0), (-0.60, 0.0)),
                _make_prism(0.58, 0.44, 0.54, 0.40, 0.00, 0.30, UV_STONE, (0.00, 0.0), (0.00, 0.0)),
                _make_prism(0.58, 0.44, 0.54, 0.40, 0.00, 0.30, UV_BONE, (0.60, 0.0), (0.60, 0.0)),
                # Middle row (3 staggered bags)
                _make_prism(0.56, 0.42, 0.52, 0.38, 0.30, 0.60, UV_STONE, (-0.54, 0.0), (-0.54, 0.0)),
                _make_prism(0.56, 0.42, 0.52, 0.38, 0.30, 0.60, UV_BONE, (0.04, 0.0), (0.04, 0.0)),
                _make_prism(0.56, 0.42, 0.52, 0.38, 0.30, 0.60, UV_STONE, (0.62, 0.0), (0.62, 0.0)),
                # Top row (2 bags)
                _make_prism(0.56, 0.40, 0.50, 0.34, 0.60, 0.90, UV_BONE, (-0.30, 0.0), (-0.30, 0.0)),
                _make_prism(0.56, 0.40, 0.50, 0.34, 0.60, 0.90, UV_BONE, (0.30, 0.0), (0.30, 0.0)),
                # Rear rebar stakes
                _make_prism(0.08, 0.08, 0.06, 0.06, 0.00, 0.96, UV_IRON, (-0.86, -0.22), (-0.86, -0.22)),
                _make_prism(0.08, 0.08, 0.06, 0.06, 0.00, 0.96, UV_IRON, ( 0.86, -0.22), ( 0.86, -0.22)),
            ]),
        },
        # 19. Wall-Mounted Directional Industrial Spotlight (casts directional pools on walls & floor)
        "wall_directional_lamp": {
            "category": "light_wall",
            "solid": False,
            "is_light": True,
            "light_offset": (0.0, -0.28, -0.65),
            "light_color": (1.0, 0.72, 0.34),
            "light_radius": 11.5,
            "flicker": False,
            "aabbs": [((-0.34, -0.45, -0.58), (0.34, 0.34, 0.05))],
            "verts": np.vstack([
                # Steel wall mounting backplate
                _make_prism(0.46, 0.08, 0.46, 0.08, -0.22, 0.22, UV_IRON, (0.0, -0.04), (0.0, -0.04)),
                # Angled support arm projecting out from wall (-Z is into room)
                _make_prism(0.14, 0.40, 0.14, 0.36, -0.06, 0.12, UV_IRON, (0.0, -0.22), (0.0, -0.24)),
                # Heavy downward-angled spotlight hood
                _make_prism(0.54, 0.34, 0.40, 0.28, -0.34, 0.04, UV_IRON, (0.0, -0.38), (0.0, -0.34)),
                # Bright glowing emissive directional lens face
                _make_prism(0.44, 0.24, 0.44, 0.24, -0.38, -0.30, UV_AMBER, (0.0, -0.40), (0.0, -0.40)),
                # Glowing side visor vents
                _make_prism(0.56, 0.12, 0.56, 0.12, -0.24, -0.14, UV_AMBER, (0.0, -0.38), (0.0, -0.38)),
            ]),
        },
    }
    return specs


# ==============================================================================
# 3. PYOPENGL PROP & LIGHT RENDERER (WITH EMISSIVE SHADER & EMBER/EXPLOSION FX)
# ==============================================================================
PROP_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aTexCoord;

uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProj;

out vec3 vNormal;
out vec2 vTexCoord;

void main() {
    vec4 worldPos = uModel * vec4(aPos, 1.0);
    vNormal = mat3(transpose(inverse(uModel))) * aNormal;
    vTexCoord = aTexCoord;
    gl_Position = uProj * uView * worldPos;
}
"""

PROP_FRAGMENT_SHADER = """
#version 330 core
in vec3 vNormal;
in vec2 vTexCoord;

uniform sampler2D uTexture;
uniform vec3 uLightDir;
uniform vec3 uTint;
uniform float uEmissiveBoost;

out vec4 FragColor;

void main() {
    vec4 texColor = texture(uTexture, vTexCoord);
    vec3 norm = normalize(vNormal);
    vec3 lightDir = normalize(uLightDir);

    // Quadrant 2 (u > 0.50 and v < 0.50) contains our emissive lamp bulbs, flames & glowing runes
    bool isEmissive = (vTexCoord.x > 0.50 && vTexCoord.y < 0.50);

    float lighting;
    if (isEmissive) {
        lighting = 1.25 * uEmissiveBoost;
    } else {
        float diff = max(dot(norm, lightDir), 0.0);
        float quantizedDiff = floor(diff * 4.0) / 4.0;
        lighting = 0.36 + 0.68 * quantizedDiff;
    }

    vec3 finalRGB = texColor.rgb * lighting * uTint;
    FragColor = vec4(finalRGB, texColor.a);
}
"""


class LevelPropRenderer:
    """
    Shared GPU manager for all 15 level props, flickering light cores,
    and exploding plasma canister shrapnel particles.
    """
    def __init__(self):
        self.shader = shaders.compileProgram(
            shaders.compileShader(PROP_VERTEX_SHADER, GL_VERTEX_SHADER),
            shaders.compileShader(PROP_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
        )
        self.u_model = glGetUniformLocation(self.shader, "uModel")
        self.u_view = glGetUniformLocation(self.shader, "uView")
        self.u_proj = glGetUniformLocation(self.shader, "uProj")
        self.u_light = glGetUniformLocation(self.shader, "uLightDir")
        self.u_tint = glGetUniformLocation(self.shader, "uTint")
        self.u_emissive = glGetUniformLocation(self.shader, "uEmissiveBoost")
        self.u_tex = glGetUniformLocation(self.shader, "uTexture")

        tex_rgba = generate_props_texture_rgba()
        self.texture_id = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self.texture_id)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 64, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, tex_rgba.tobytes())

        self.specs = build_all_15_prop_specs()
        stride = 8 * 4
        for prop_id, spec in self.specs.items():
            verts = spec["verts"]
            vao = glGenVertexArrays(1)
            vbo = glGenBuffers(1)
            glBindVertexArray(vao)
            glBindBuffer(GL_ARRAY_BUFFER, vbo)
            glBufferData(GL_ARRAY_BUFFER, verts.nbytes, verts, GL_STATIC_DRAW)

            glEnableVertexAttribArray(0)
            glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(0))
            glEnableVertexAttribArray(1)
            glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(12))
            glEnableVertexAttribArray(2)
            glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(24))

            spec["vao"] = vao
            spec["vbo"] = vbo
            spec["vertex_count"] = len(verts)

        # Particle chunk VAO for rising brazier embers & exploding plasma canisters
        chunk_verts = _make_prism(1.0, 1.0, 0.6, 0.6, -0.5, 0.5, UV_AMBER)
        self.particle_vao = glGenVertexArrays(1)
        self.particle_vbo = glGenBuffers(1)
        glBindVertexArray(self.particle_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.particle_vbo)
        glBufferData(GL_ARRAY_BUFFER, chunk_verts.nbytes, chunk_verts, GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(0))
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(12))
        glEnableVertexAttribArray(2)
        glVertexAttribPointer(2, 2, GL_FLOAT, GL_FALSE, stride, ctypes.c_void_p(24))
        self.particle_vertex_count = len(chunk_verts)

        glBindVertexArray(0)
        glBindTexture(GL_TEXTURE_2D, 0)

    def close(self):
        vaos = [spec["vao"] for spec in self.specs.values()]
        vbos = [spec["vbo"] for spec in self.specs.values()]
        glDeleteVertexArrays(len(vaos), vaos)
        glDeleteBuffers(len(vbos), vbos)
        glDeleteVertexArrays(1, [self.particle_vao])
        glDeleteBuffers(1, [self.particle_vbo])
        glDeleteTextures(1, [self.texture_id])
        glDeleteProgram(self.shader)


# ==============================================================================
# 4. PROP INSTANCE CONTROLLER (COLLISION AABB, FLICKERING LIGHTS & CANISTER BLAST)
# ==============================================================================
class LevelProp3D:
    """
    Represents a placed 3D environment asset or light fixture in your level.
    """
    def __init__(self, prop_id: str, position=(0.0, 0.0, 0.0), yaw_degrees: float = 0.0, scale: float = 1.0):
        self.prop_id = prop_id
        self.position = glm.vec3(*position)
        self.yaw = math.radians(yaw_degrees)
        self.scale = scale
        self.time = float((hash(position) & 0xFF) * 0.05)  # Desynchronize flicker phase

        # Interactive shootable state (for "volatile_plasma_canister")
        self.health = 45.0
        self.hurt_timer = 0.0
        self.detonating = False
        self.detonate_timer = 0.0
        self.destroyed = False

    def evaluate_light_flicker(self, spec) -> float:
        style = spec.get("flicker", "steady_hum")
        t = self.time
        if style == "torch_fire":
            return 0.88 + 0.14 * math.sin(t * 7.5) + 0.08 * math.cos(t * 17.3)
        elif style == "fluorescent_stutter":
            # Occasional harsh cyberpunk/industrial tube dip
            stutter = 0.35 if (math.sin(t * 3.7) > 0.92 and math.cos(t * 29.0) > 0.2) else 1.0
            return stutter * (0.96 + 0.04 * math.sin(t * 20.0))
        elif style == "pendulum_hum":
            return 0.92 + 0.08 * math.sin(t * 4.0)
        return 1.0

    def update(self, dt: float) -> bool:
        """
        Advances flicker/sway timers and handles explosive plasma canister detonation.
        Returns True on the exact frame a shot `volatile_plasma_canister` explodes!
        """
        self.time += dt
        if self.hurt_timer > 0.0:
            self.hurt_timer = max(0.0, self.hurt_timer - dt)

        if self.detonating and not self.destroyed:
            prev_t = self.detonate_timer
            self.detonate_timer += dt
            if self.detonate_timer >= 0.70:
                self.destroyed = True
            # Explosion blast wave triggers at 0.15s into detonation
            if prev_t < 0.15 <= self.detonate_timer:
                return True
        return False

    def on_hit(self, damage: float) -> bool:
        """
        Call when a weapon raycast hits `volatile_plasma_canister`.
        """
        if self.prop_id != "volatile_plasma_canister" or self.detonating or self.destroyed:
            return False
        self.health -= damage
        self.hurt_timer = 0.12
        if self.health <= 0.0:
            self.detonating = True
            self.detonate_timer = 0.0
            return True
        return False

    def get_world_aabbs(self, renderer: LevelPropRenderer):
        """
        Returns a list of (min_vec3, max_vec3) world-space AABB collision boxes.
        Returns an empty list for non-solid ceiling lights or destroyed canisters.
        Note: `iron_archway_gate` returns 2 side-pillar AABBs so the center doorway is walkable!
        """
        if self.destroyed or (self.detonating and self.detonate_timer >= 0.15):
            return []
        spec = renderer.specs[self.prop_id]
        if not spec.get("solid", True):
            return []

        boxes = []
        c = math.cos(self.yaw)
        s = math.sin(self.yaw)
        for (mn, mx) in spec["aabbs"]:
            # Rotate 4 XZ corners to compute tight axis-aligned world bounding box
            corners_x = [mn[0], mx[0]]
            corners_z = [mn[2], mx[2]]
            wx_list, wz_list = [], []
            for lx in corners_x:
                for lz in corners_z:
                    sx = lx * self.scale
                    sz = lz * self.scale
                    wx_list.append(self.position.x + (sx * c + sz * s))
                    wz_list.append(self.position.z + (-sx * s + sz * c))
            min_v = glm.vec3(min(wx_list), self.position.y + mn[1] * self.scale, min(wz_list))
            max_v = glm.vec3(max(wx_list), self.position.y + mx[1] * self.scale, max(wz_list))
            boxes.append((min_v, max_v))
        return boxes

    def get_point_light_data(self, renderer: LevelPropRenderer):
        """
        If this prop is one of the 5 light sources, returns a dict with:
          {"position": glm.vec3, "color": glm.vec3, "radius": float, "intensity": float}
        Otherwise returns None. Feed this directly into your level lighting shader!
        """
        spec = renderer.specs[self.prop_id]
        if not spec.get("is_light", False):
            return None
        ox, oy, oz = spec["light_offset"]
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        wx = self.position.x + (ox * c + oz * s) * self.scale
        wy = self.position.y + oy * self.scale
        wz = self.position.z + (-ox * s + oz * c) * self.scale
        flicker = self.evaluate_light_flicker(spec)
        r, g, b = spec["light_color"]
        return {
            "position": glm.vec3(wx, wy, wz),
            "color": glm.vec3(r * flicker, g * flicker, b * flicker),
            "radius": spec["light_radius"] * self.scale,
            "intensity": flicker,
        }

    def draw(self, renderer: LevelPropRenderer, view_matrix: glm.mat4, proj_matrix: glm.mat4):
        if self.destroyed:
            return
        spec = renderer.specs[self.prop_id]
        flicker = self.evaluate_light_flicker(spec)

        model = glm.translate(glm.mat4(1.0), self.position)
        model = glm.rotate(model, self.yaw, glm.vec3(0.0, 1.0, 0.0))

        # Subtle pendulum sway on hanging ceiling lamp
        if self.prop_id == "caged_ceiling_pendant":
            sway = 0.045 * math.sin(self.time * 2.2)
            model = glm.rotate(model, sway, glm.vec3(0.0, 0.0, 1.0))

        # Swell before plasma canister explosion
        if self.detonating and self.detonate_timer < 0.15:
            p = self.detonate_timer / 0.15
            sc = self.scale * (1.0 + 0.45 * p)
            model = glm.scale(model, glm.vec3(sc))
        else:
            model = glm.scale(model, glm.vec3(self.scale))

        glUseProgram(renderer.shader)
        glUniformMatrix4fv(renderer.u_view, 1, GL_FALSE, glm.value_ptr(view_matrix))
        glUniformMatrix4fv(renderer.u_proj, 1, GL_FALSE, glm.value_ptr(proj_matrix))
        glUniform3f(renderer.u_light, 0.45, 0.85, 0.35)
        glUniform1f(renderer.u_emissive, flicker)

        if self.hurt_timer > 0.0 or (self.detonating and self.detonate_timer < 0.15):
            glUniform3f(renderer.u_tint, 2.0, 0.55, 0.25)
        else:
            glUniform3f(renderer.u_tint, 1.0, 1.0, 1.0)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, renderer.texture_id)
        glUniform1i(renderer.u_tex, 0)

        # Draw main prop mesh (unless canister just ruptured at t >= 0.15)
        if not (self.detonating and self.detonate_timer >= 0.15):
            glUniformMatrix4fv(renderer.u_model, 1, GL_FALSE, glm.value_ptr(model))
            glBindVertexArray(spec["vao"])
            glDrawArrays(GL_TRIANGLES, 0, spec["vertex_count"])

        # Rising fire ember particles for Floor Brazier & Wall Torch
        if self.prop_id in ("sacrificial_floor_brazier", "wall_torch_sconce"):
            glBindVertexArray(renderer.particle_vao)
            glUniform1f(renderer.u_emissive, 1.6)
            ox, oy, oz = spec["light_offset"]
            num_embers = 6 if self.prop_id == "sacrificial_floor_brazier" else 4
            for i in range(num_embers):
                phase = ((self.time * 1.1 + i * 0.37) % 1.0)
                ang = i * 2.1 + self.time * 2.5
                rad = (0.16 if self.prop_id == "sacrificial_floor_brazier" else 0.07) * (1.0 - phase * 0.5)
                ex = ox + math.cos(ang) * rad
                ey = oy + phase * 0.65
                ez = oz + math.sin(ang) * rad
                es = 0.055 * (1.0 - phase * 0.7)

                em = glm.translate(model, glm.vec3(ex, ey, ez))
                em = glm.scale(em, glm.vec3(es))
                glUniformMatrix4fv(renderer.u_model, 1, GL_FALSE, glm.value_ptr(em))
                glDrawArrays(GL_TRIANGLES, 0, renderer.particle_vertex_count)

        # 3D Explosion Shrapnel & Plasma Burst when `volatile_plasma_canister` detonates
        if self.detonating and self.detonate_timer >= 0.15:
            bt = (self.detonate_timer - 0.15) / 0.55
            glBindVertexArray(renderer.particle_vao)
            glUniform1f(renderer.u_emissive, 1.8)
            for i in range(24):
                theta = i * 1.37
                speed = 3.5 + (i % 5) * 1.1
                vx = math.cos(theta) * speed
                vy = 2.5 + (i % 4) * 1.4
                vz = math.sin(theta) * speed
                px = self.position.x + vx * bt * 0.55
                py = max(self.position.y + 0.05, self.position.y + 0.5 + vy * bt * 0.55 - 0.5 * 14.0 * (bt * 0.55) ** 2)
                pz = self.position.z + vz * bt * 0.55
                ps = 0.14 * (1.0 - bt * 0.75) * self.scale

                pm = glm.translate(glm.mat4(1.0), glm.vec3(px, py, pz))
                pm = glm.rotate(pm, bt * 8.0 * (i % 3 + 1), glm.vec3(1.0, 0.5, 0.2))
                pm = glm.scale(pm, glm.vec3(ps))
                glUniformMatrix4fv(renderer.u_model, 1, GL_FALSE, glm.value_ptr(pm))
                glDrawArrays(GL_TRIANGLES, 0, renderer.particle_vertex_count)

        glBindVertexArray(0)
        glUseProgram(0)