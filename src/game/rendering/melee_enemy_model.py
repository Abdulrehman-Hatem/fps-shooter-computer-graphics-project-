"""
melee_enemy_model.py (Full 3-Enemy 3D OpenGL Suite)
===================================================
Drop-in Low-Poly 3D Enemy & Particle System for PyOpenGL + PyGLM + GLFW.
Replaces static 2D billboarded enemy sprites with three articulated, flat-shaded
PS1/retro-horror 3D hierarchical enemies sharing a cohesive dark-fantasy aesthetic:

  1. MELEE ENEMY    ("melee")    : Void-Maw Stalker (Split-mandible maw, ribcage armor, fast lunge bite)
  2. RANGED ENEMY   ("ranged")   : Abyssal Rail-Spitter (Glowing cyan visor, dorsal plasma pylons, right-arm bio-railgun)
  3. EXPLODING ENEMY("exploder") : Volatile Blight-Husk (Swollen glowing orange pustule sac, kamikaze swell & 3D explosion particles)

All 3 enemies include 5 real-time procedural animations:
  - "idle"   : Predatory breathing, visor scanning, or volatile sac pulsing
  - "walk"   : Articulated sprint / tactical march / kamikaze scramble
  - "attack" : Lunge & snap-bite (Melee), charge & recoil shot (Ranged), or hyper-swell detonation + 3D particle burst (Exploder)
  - "hit"    : Sharp flinch/stagger backward + red hurt-flash shader tint when damaged
  - "die"    : Dramatic stagger and full collapse onto the arena floor

Includes:
  - `Enemy3DRenderer` (also aliased as `VoidStalkerRenderer` for backwards compatibility):
    Manages VAOs/VBOs, 64x64 GL_NEAREST textures for all 3 enemy types, AND instanced 3D explosion shrapnel/ember particles.
  - `Enemy3D` (plus subclasses `MeleeEnemy3D`, `RangedEnemy3D`, `ExplodingEnemy3D`):
    Full AI state machine, separate Headshot AABB (`get_head_aabb`) & Body AABB (`get_body_aabb`),
    hit-stagger interruption, death animation state, ranged projectile spawn signal, and 3D explosion particle burst.
"""

import math
import ctypes
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from OpenGL.GL import *
from OpenGL.GL import shaders
from PIL import Image
import glm

from src.game.world.lighting import PointLight, upload_point_lights
from src.game.rendering.psx_models import load_enemy_asset, sample_enemy_pose
from src.game.world.raycast import ray_aabb_distance
from src.game.rendering.shader import Shader
from src.game.world.collision import Collision


# ==============================================================================
# Render LOD thresholds
# ==============================================================================
# Beyond this distance the cheap blob shadow is skipped entirely.
ENEMY_SHADOW_LOD_DISTANCE = 18.0
# Beyond this distance only the core torso/head nodes are drawn, skipping the
# four articulated leg nodes. Poses and matrices are still evaluated, so the
# visible silhouette stays anchored in the full hierarchy.
ENEMY_NODE_LOD_DISTANCE = 20.0
CORE_ENEMY_NODE_NAMES = frozenset({"Pelvis", "Torso", "Head", "Special"})


def should_draw_enemy_node(name: str, distance: float | None = None) -> bool:
    """Return whether an enemy body node should be drawn at ``distance``.

    ``distance=None`` preserves the original full-detail behaviour (every
    node). Past :data:`ENEMY_NODE_LOD_DISTANCE` only the core nodes
    (``Pelvis``, ``Torso``, ``Head``, ``Special``) are drawn.
    """
    if distance is None or distance <= ENEMY_NODE_LOD_DISTANCE:
        return True
    return name in CORE_ENEMY_NODE_NAMES


# ==============================================================================
# 1. PROCEDURAL 64x64 RETRO PS1 PIXEL-ART TEXTURE GENERATOR (ALL 3 ARCHETYPES)
# ==============================================================================
def generate_enemy_texture_rgba(kind: str = "melee", seed: int = 42) -> np.ndarray:
    """
    Generates a 64x64 RGBA uint8 pixel-art texture atlas in memory for:
      - "melee"    : Ashen bruised chitin, crimson maw & ivory fangs, calcified ribs, rusted shackles
      - "ranged"   : Slate-obsidian carapace, glowing cyan plasma visor & vents, bronze-iron bio-railgun
      - "exploder" : Charred gangrenous husk, incandescent amber-orange volatile sac, rusted iron cage straps
    """
    rng = np.random.default_rng(seed)
    tex = np.zeros((64, 64, 4), dtype=np.uint8)

    for y in range(64):
        for x in range(64):
            noise = int(rng.integers(-14, 15))
            if kind == "melee":
                if x < 32 and y < 32:
                    br, bg, bb = 118, 102, 88
                    st = int(12 * math.sin(x * 0.7) + 8 * math.cos(y * 0.45))
                    if ((x * 7 + y * 13) % 19) < 4:
                        br += 35; bg -= 22; bb -= 25
                    r, g, b = br + st + noise, bg + st // 2 + noise, bb + noise
                elif x >= 32 and y < 32:
                    lx, ly = x - 32, y
                    is_tooth = (ly < 7 or ly > 24 or lx < 6 or lx > 25) and ((lx // 2 + ly // 2) % 2 == 0)
                    if is_tooth:
                        r, g, b = 215 + noise, 195 + noise, 145 + noise
                    elif ly == 15 or lx == 15:
                        r, g, b = 235 + noise, 75 + noise, 30 + noise
                    else:
                        r, g, b = 45 + noise, 14 + noise // 2, 18 + noise // 2
                elif x < 32 and y >= 32:
                    lx, ly = x, y - 32
                    if abs(lx - 16) < 4:
                        r, g, b = 78 + noise, 54 + noise, 46 + noise
                    elif (ly % 5) < 3:
                        r, g, b = 156 + noise, 138 + noise, 110 + noise
                    else:
                        r, g, b = 92 + noise, 38 + noise, 32 + noise
                else:
                    ly = y - 32
                    if ly in (5, 6, 18, 19, 26, 27):
                        r, g, b = 85 + noise, 48 + noise, 38 + noise
                    else:
                        r, g, b = 96 + noise, 88 + noise, 74 + noise

            elif kind == "ranged":
                if x < 32 and y < 32:
                    br, bg, bb = 78, 86, 98
                    st = int(10 * math.sin(x * 0.65) + 8 * math.cos(y * 0.5))
                    if ((x * 5 + y * 11) % 17) < 3:
                        br -= 15; bg += 22; bb += 28
                    r, g, b = br + st + noise, bg + st + noise, bb + st + noise
                elif x >= 32 and y < 32:
                    lx, ly = x - 32, y
                    is_visor = (10 <= ly <= 21 and 5 <= lx <= 26 and (ly in (12, 13, 18, 19) or lx in (15, 16)))
                    is_border = (ly < 5 or ly > 26 or lx < 5 or lx > 26)
                    if is_visor:
                        r, g, b = 45 + noise, 235 + noise, 220 + noise
                    elif is_border:
                        r, g, b = 135 + noise, 125 + noise, 110 + noise
                    else:
                        r, g, b = 28 + noise, 38 + noise, 48 + noise
                elif x < 32 and y >= 32:
                    lx, ly = x, y - 32
                    if abs(lx - 16) < 4:
                        r, g, b = 52 + noise, 58 + noise, 68 + noise
                    elif (ly % 6) < 4:
                        r, g, b = 112 + noise, 118 + noise, 128 + noise
                    else:
                        r, g, b = 35 + noise, 190 + noise, 175 + noise
                else:
                    lx, ly = x - 32, y - 32
                    if ly in (8, 9, 20, 21) and (6 <= lx <= 25):
                        r, g, b = 50 + noise, 240 + noise, 215 + noise
                    elif ly in (4, 5, 15, 16, 27, 28):
                        r, g, b = 72 + noise, 56 + noise, 46 + noise
                    else:
                        r, g, b = 64 + noise, 68 + noise, 76 + noise

            else:  # "exploder"
                if x < 32 and y < 32:
                    br, bg, bb = 92, 82, 66
                    st = int(11 * math.sin(x * 0.6) + 9 * math.cos(y * 0.6))
                    if ((x * 9 + y * 7) % 16) < 4:
                        br += 48; bg += 12; bb -= 20
                    r, g, b = br + st + noise, bg + st // 2 + noise, bb + noise
                elif x >= 32 and y < 32:
                    lx, ly = x - 32, y
                    dist_c = math.hypot(lx - 15.5, ly - 15.5)
                    vein = ((lx * 3 + ly * 5) % 11 == 0)
                    if vein and dist_c > 5:
                        r, g, b = 65 + noise, 28 + noise, 18 + noise
                    elif dist_c < 9:
                        r, g, b = 250 + noise, 210 + noise, 55 + noise
                    else:
                        r, g, b = 235 + noise, 115 + noise, 25 + noise
                elif x < 32 and y >= 32:
                    lx, ly = x, y - 32
                    is_strap = (ly in (6, 7, 15, 16, 24, 25) or lx in (7, 8, 23, 24))
                    if is_strap:
                        r, g, b = 70 + noise, 45 + noise, 36 + noise
                    else:
                        r, g, b = 225 + noise, 130 + noise, 32 + noise
                else:
                    ly = y - 32
                    if ly in (5, 6, 17, 18, 26, 27):
                        r, g, b = 195 + noise, 85 + noise, 22 + noise
                    else:
                        r, g, b = 78 + noise, 66 + noise, 56 + noise

            tex[y, x] = [
                int(np.clip(r, 10, 255)),
                int(np.clip(g, 10, 255)),
                int(np.clip(b, 10, 255)),
                255,
            ]
    return tex


# ==============================================================================
# 2. LOW-POLY HIERARCHICAL MESH BUILDERS FOR ALL 3 ENEMIES
# ==============================================================================
UV_FLESH = (0.02, 0.02, 0.48, 0.48)
UV_CORE  = (0.52, 0.02, 0.98, 0.48)
UV_RIBS  = (0.02, 0.52, 0.48, 0.98)
UV_LIMB  = (0.52, 0.52, 0.98, 0.98)
UV_FANG  = (0.55, 0.02, 0.95, 0.16)


def _make_tapered_prism(w_bot, d_bot, w_top, d_top, y0, y1, uv_rect, top_offset=(0.0, 0.0)):
    u0, v0, u1, v1 = uv_rect
    ox, oz = top_offset
    wb, db = w_bot * 0.5, d_bot * 0.5
    wt, dt = w_top * 0.5, d_top * 0.5

    b0 = [-wb, y0, -db]
    b1 = [ wb, y0, -db]
    b2 = [ wb, y0,  db]
    b3 = [-wb, y0,  db]

    t0 = [-wt + ox, y1, -dt + oz]
    t1 = [ wt + ox, y1, -dt + oz]
    t2 = [ wt + ox, y1,  dt + oz]
    t3 = [-wt + ox, y1,  dt + oz]

    quads = [
        (b1, b0, t0, t1),
        (b3, b2, t2, t3),
        (b2, b1, t1, t2),
        (b0, b3, t3, t0),
        (t0, t3, t2, t1),
        (b0, b1, b2, b3),
    ]

    verts = []
    for q in quads:
        p0, p1, p2, p3 = [np.array(p, dtype=np.float32) for p in q]
        n = np.cross(p1 - p0, p3 - p0)
        norm_len = np.linalg.norm(n)
        n = (n / norm_len) if norm_len > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)

        uv_quad = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
        pts = [p0, p1, p2, p3]
        for tri_idx in (0, 1, 2, 0, 2, 3):
            px, py, pz = pts[tri_idx]
            tu, tv = uv_quad[tri_idx]
            verts.append([px, py, pz, n[0], n[1], n[2], tu, tv])

    return np.array(verts, dtype=np.float32)


def build_enemy_hierarchy_specs(kind: str = "melee"):
    """
    Returns the 8 articulated body nodes for the specified enemy archetype:
      0: Pelvis (Root)
      1: Torso (Child of Pelvis)
      2: Head (Child of Torso)
      3: Special (Child of Head for Melee Jaw; Child of Torso for Ranged Bio-Cannon or Exploder Volatile Sac)
      4: LeftThigh, 5: LeftShin, 6: RightThigh, 7: RightShin
    """
    if kind == "melee":
        pelvis_v = np.vstack([
            _make_tapered_prism(0.32, 0.24, 0.24, 0.20, -0.12, 0.10, UV_FLESH),
            _make_tapered_prism(0.14, 0.16, 0.06, 0.08, -0.20, -0.10, UV_RIBS, (0.0, -0.02)),
        ])
        torso_v = np.vstack([
            _make_tapered_prism(0.24, 0.20, 0.58, 0.36, 0.00, 0.42, UV_RIBS, (0.0, -0.04)),
            _make_tapered_prism(0.58, 0.36, 0.36, 0.26, 0.42, 0.56, UV_FLESH, (0.0, -0.05)),
            _make_tapered_prism(0.18, 0.22, 0.08, 0.10, 0.34, 0.48, UV_LIMB, (-0.36, -0.02)),
            _make_tapered_prism(0.18, 0.22, 0.08, 0.10, 0.34, 0.48, UV_LIMB, ( 0.36, -0.02)),
            _make_tapered_prism(0.08, 0.12, 0.02, 0.26, 0.10, 0.28, UV_RIBS, (0.0, 0.22)),
            _make_tapered_prism(0.09, 0.14, 0.02, 0.32, 0.28, 0.54, UV_RIBS, (0.0, 0.26)),
            # Curved crimson-tipped mantis-scythe arm blades
            _make_tapered_prism(0.10, 0.16, 0.03, 0.42, 0.08, 0.36, UV_CORE, (-0.42, -0.24)),
            _make_tapered_prism(0.10, 0.16, 0.03, 0.42, 0.08, 0.36, UV_CORE, ( 0.42, -0.24)),
        ])
        head_v = np.vstack([
            _make_tapered_prism(0.22, 0.22, 0.30, 0.32, 0.00, 0.12, UV_FLESH, (0.0, -0.04)),
            _make_tapered_prism(0.32, 0.36, 0.26, 0.42, 0.12, 0.36, UV_CORE,  (0.0, -0.06)),
            _make_tapered_prism(0.20, 0.28, 0.08, 0.16, 0.36, 0.48, UV_RIBS,  (0.0, 0.06)),
            _make_tapered_prism(0.24, 0.08, 0.20, 0.04, 0.06, 0.15, UV_FANG,  (0.0, -0.20)),
        ])
        special_v = np.vstack([
            _make_tapered_prism(0.26, 0.34, 0.20, 0.18, -0.10, 0.02, UV_CORE, (0.0, -0.12)),
            _make_tapered_prism(0.20, 0.08, 0.22, 0.06,  0.00, 0.09, UV_FANG, (0.0, -0.16)),
        ])
        l_thigh_v = _make_tapered_prism(0.18, 0.20, 0.22, 0.22, -0.44, 0.0, UV_FLESH, (0.02, 0.03))
        l_shin_v = np.vstack([
            _make_tapered_prism(0.14, 0.15, 0.18, 0.18, -0.42,  0.00, UV_LIMB, (0.0, -0.02)),
            _make_tapered_prism(0.18, 0.34, 0.14, 0.18, -0.52, -0.40, UV_LIMB, (0.0,  0.06)),
        ])
        r_thigh_v = _make_tapered_prism(0.18, 0.20, 0.22, 0.22, -0.44, 0.0, UV_FLESH, (-0.02, 0.03))
        r_shin_v = np.vstack([
            _make_tapered_prism(0.14, 0.15, 0.18, 0.18, -0.42,  0.00, UV_LIMB, (0.0, -0.02)),
            _make_tapered_prism(0.18, 0.34, 0.14, 0.18, -0.52, -0.40, UV_LIMB, (0.0,  0.06)),
        ])
        return [
            {"name": "Pelvis",     "parent": None, "pivot": ( 0.00,  0.96,  0.00), "verts": pelvis_v},
            {"name": "Torso",      "parent": 0,    "pivot": ( 0.00,  0.10,  0.00), "verts": torso_v},
            {"name": "Head",       "parent": 1,    "pivot": ( 0.00,  0.54, -0.06), "verts": head_v},
            {"name": "Special",    "parent": 2,    "pivot": ( 0.00,  0.10, -0.04), "verts": special_v},
            {"name": "LeftThigh",  "parent": 0,    "pivot": (-0.15, -0.06,  0.00), "verts": l_thigh_v},
            {"name": "LeftShin",   "parent": 4,    "pivot": (-0.02, -0.42, -0.02), "verts": l_shin_v},
            {"name": "RightThigh", "parent": 0,    "pivot": ( 0.15, -0.06,  0.00), "verts": r_thigh_v},
            {"name": "RightShin",  "parent": 6,    "pivot": ( 0.02, -0.42, -0.02), "verts": r_shin_v},
        ]

    elif kind == "ranged":
        pelvis_v = np.vstack([
            _make_tapered_prism(0.34, 0.26, 0.26, 0.22, -0.12, 0.10, UV_FLESH),
            _make_tapered_prism(0.16, 0.18, 0.08, 0.10, -0.22, -0.10, UV_LIMB),
        ])
        torso_v = np.vstack([
            _make_tapered_prism(0.26, 0.22, 0.54, 0.34, 0.00, 0.44, UV_RIBS, (0.0, 0.02)),
            _make_tapered_prism(0.54, 0.34, 0.40, 0.28, 0.44, 0.58, UV_FLESH, (0.0, 0.0)),
            _make_tapered_prism(0.16, 0.20, 0.12, 0.30, 0.30, 0.46, UV_LIMB, (-0.34, -0.10)),
            _make_tapered_prism(0.12, 0.16, 0.08, 0.12, 0.24, 0.72, UV_RIBS, (-0.18, 0.22)),
            _make_tapered_prism(0.12, 0.16, 0.08, 0.12, 0.24, 0.72, UV_RIBS, ( 0.18, 0.22)),
        ])
        head_v = np.vstack([
            _make_tapered_prism(0.20, 0.22, 0.28, 0.34, 0.00, 0.28, UV_CORE, (0.0, -0.06)),
            _make_tapered_prism(0.26, 0.30, 0.12, 0.22, 0.28, 0.46, UV_RIBS, (0.0, 0.08)),
        ])
        special_v = np.vstack([
            _make_tapered_prism(0.22, 0.24, 0.20, 0.24, -0.10, 0.12, UV_LIMB, (0.04, -0.06)),
            # Twin split-rail gunmetal barrels with glowing cyan plasma core channel
            _make_tapered_prism(0.18, 0.76, 0.14, 0.72,  0.03, 0.11, UV_LIMB, (0.04, -0.40)),
            _make_tapered_prism(0.18, 0.76, 0.14, 0.72, -0.11,-0.03, UV_LIMB, (0.04, -0.40)),
            _make_tapered_prism(0.10, 0.70, 0.12, 0.70, -0.04, 0.04, UV_CORE, (0.04, -0.42)),
            _make_tapered_prism(0.22, 0.16, 0.24, 0.16, -0.10, 0.10, UV_CORE, (0.04, -0.76)),
        ])
        l_thigh_v = _make_tapered_prism(0.18, 0.20, 0.22, 0.22, -0.44, 0.0, UV_FLESH, (-0.02, 0.02))
        l_shin_v = np.vstack([
            _make_tapered_prism(0.15, 0.16, 0.18, 0.18, -0.42,  0.00, UV_LIMB, (0.0, -0.02)),
            _make_tapered_prism(0.18, 0.32, 0.15, 0.18, -0.52, -0.40, UV_LIMB, (0.0,  0.05)),
        ])
        r_thigh_v = _make_tapered_prism(0.18, 0.20, 0.22, 0.22, -0.44, 0.0, UV_FLESH, (0.02, 0.02))
        r_shin_v = np.vstack([
            _make_tapered_prism(0.15, 0.16, 0.18, 0.18, -0.42,  0.00, UV_LIMB, (0.0, -0.02)),
            _make_tapered_prism(0.18, 0.32, 0.15, 0.18, -0.52, -0.40, UV_LIMB, (0.0,  0.05)),
        ])
        return [
            {"name": "Pelvis",     "parent": None, "pivot": ( 0.00,  0.96,  0.00), "verts": pelvis_v},
            {"name": "Torso",      "parent": 0,    "pivot": ( 0.00,  0.10,  0.00), "verts": torso_v},
            {"name": "Head",       "parent": 1,    "pivot": ( 0.00,  0.56, -0.02), "verts": head_v},
            {"name": "Special",    "parent": 1,    "pivot": ( 0.32,  0.38, -0.04), "verts": special_v},
            {"name": "LeftThigh",  "parent": 0,    "pivot": (-0.16, -0.06,  0.00), "verts": l_thigh_v},
            {"name": "LeftShin",   "parent": 4,    "pivot": (-0.02, -0.42, -0.02), "verts": l_shin_v},
            {"name": "RightThigh", "parent": 0,    "pivot": ( 0.16, -0.06,  0.00), "verts": r_thigh_v},
            {"name": "RightShin",  "parent": 6,    "pivot": ( 0.02, -0.42, -0.02), "verts": r_shin_v},
        ]

    else:  # "exploder"
        pelvis_v = _make_tapered_prism(0.36, 0.28, 0.28, 0.24, -0.12, 0.10, UV_FLESH)
        torso_v = np.vstack([
            _make_tapered_prism(0.28, 0.24, 0.56, 0.40, 0.00, 0.38, UV_FLESH, (0.0, -0.06)),
            _make_tapered_prism(0.22, 0.24, 0.12, 0.14, 0.22, 0.40, UV_LIMB, (-0.34, -0.04)),
            _make_tapered_prism(0.22, 0.24, 0.12, 0.14, 0.22, 0.40, UV_LIMB, ( 0.34, -0.04)),
        ])
        head_v = np.vstack([
            _make_tapered_prism(0.24, 0.26, 0.28, 0.32, -0.04, 0.18, UV_CORE, (0.0, -0.14)),
            _make_tapered_prism(0.20, 0.20, 0.14, 0.14,  0.18, 0.28, UV_LIMB, (0.0, -0.10)),
        ])
        special_v = np.vstack([
            _make_tapered_prism(0.54, 0.50, 0.78, 0.72, -0.08, 0.28, UV_CORE, (0.0, 0.06)),
            _make_tapered_prism(0.78, 0.72, 0.46, 0.44,  0.28, 0.58, UV_CORE, (0.0, 0.08)),
            _make_tapered_prism(0.26, 0.28, 0.14, 0.18,  0.08, 0.42, UV_CORE, (-0.44, 0.04)),
            _make_tapered_prism(0.26, 0.28, 0.14, 0.18,  0.08, 0.42, UV_CORE, ( 0.44, 0.04)),
            # Protruding bone/iron cage spikes bursting out of the volatile sac
            _make_tapered_prism(0.14, 0.14, 0.03, 0.03,  0.42, 0.74, UV_RIBS, (-0.22, 0.16)),
            _make_tapered_prism(0.14, 0.14, 0.03, 0.03,  0.42, 0.74, UV_RIBS, ( 0.22, 0.16)),
        ])
        l_thigh_v = _make_tapered_prism(0.20, 0.22, 0.24, 0.24, -0.42, 0.0, UV_FLESH, (0.02, 0.03))
        l_shin_v = np.vstack([
            _make_tapered_prism(0.16, 0.16, 0.20, 0.20, -0.42,  0.00, UV_LIMB, (0.0, -0.02)),
            _make_tapered_prism(0.20, 0.34, 0.16, 0.18, -0.52, -0.40, UV_LIMB, (0.0,  0.06)),
        ])
        r_thigh_v = _make_tapered_prism(0.20, 0.22, 0.24, 0.24, -0.42, 0.0, UV_FLESH, (-0.02, 0.03))
        r_shin_v = np.vstack([
            _make_tapered_prism(0.16, 0.16, 0.20, 0.20, -0.42,  0.00, UV_LIMB, (0.0, -0.02)),
            _make_tapered_prism(0.20, 0.34, 0.16, 0.18, -0.52, -0.40, UV_LIMB, (0.0,  0.06)),
        ])
        return [
            {"name": "Pelvis",     "parent": None, "pivot": ( 0.00,  0.92,  0.00), "verts": pelvis_v},
            {"name": "Torso",      "parent": 0,    "pivot": ( 0.00,  0.10,  0.00), "verts": torso_v},
            {"name": "Head",       "parent": 1,    "pivot": ( 0.00,  0.34, -0.18), "verts": head_v},
            {"name": "Special",    "parent": 1,    "pivot": ( 0.00,  0.26,  0.06), "verts": special_v},
            {"name": "LeftThigh",  "parent": 0,    "pivot": (-0.17, -0.06,  0.00), "verts": l_thigh_v},
            {"name": "LeftShin",   "parent": 4,    "pivot": (-0.02, -0.40, -0.02), "verts": l_shin_v},
            {"name": "RightThigh", "parent": 0,    "pivot": ( 0.17, -0.06,  0.00), "verts": r_thigh_v},
            {"name": "RightShin",  "parent": 6,    "pivot": ( 0.02, -0.40, -0.02), "verts": r_shin_v},
        ]


# ==============================================================================
# 3. 5-STATE ANIMATION EVALUATOR ("idle", "walk", "attack", "hit", "die")
# ==============================================================================
ANIM_DURATIONS = {
    "idle":   1.60,
    "walk":   0.80,
    "attack": 0.95,
    "hit":    0.45,
    "die":    1.10,
}


def evaluate_enemy_pose(kind: str, state: str, anim_time: float, nodes_spec):
    """
    Evaluates local position, Euler XYZ rotation (radians), and scale for all 8 body nodes.
    state: "idle", "walk", "attack", "hit", or "die"
    """
    key = state.lower()
    duration = ANIM_DURATIONS.get(key, 1.0)
    if key in ("attack", "hit", "die"):
        t_norm = min(1.0, max(0.0, anim_time / duration))
    else:
        t_norm = (anim_time % duration) / duration

    tau = 2.0 * math.pi * t_norm
    s1, c1 = math.sin(tau), math.cos(tau)
    s2 = math.sin(2.0 * tau)
    s4 = math.sin(4.0 * tau)

    pose = {
        n["name"]: {
            "pos": list(n["pivot"]),
            "rot": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
        }
        for n in nodes_spec
    }
    base_y = nodes_spec[0]["pivot"][1]

    # 1. GETTING HIT ANIMATION (All 3 enemies)
    if key == "hit":
        flinch = math.sin(t_norm * math.pi)
        jolt = math.sin(t_norm * math.pi * 3.0) * (1.0 - t_norm)
        pose["Pelvis"]["pos"][1] = base_y - 0.08 * flinch
        pose["Pelvis"]["pos"][2] = 0.16 * flinch
        pose["Pelvis"]["rot"] = [0.18 * flinch, 0.22 * jolt, -0.10 * flinch]
        pose["Torso"]["rot"]  = [0.42 * flinch, -0.28 * flinch, 0.15 * jolt]
        pose["Head"]["rot"]   = [0.48 * flinch, 0.20 * jolt, -0.18 * flinch]
        if kind == "melee":
            pose["Special"]["rot"] = [-0.70 * flinch, 0.0, 0.0]
        elif kind == "ranged":
            pose["Special"]["rot"] = [0.55 * flinch, -0.25 * flinch, 0.20 * flinch]
        else:
            sc = 1.0 + 0.22 * abs(jolt)
            pose["Special"]["scale"] = [sc, sc, sc]
        pose["LeftThigh"]["rot"]  = [-0.25 * flinch, 0.0, -0.08]
        pose["LeftShin"]["rot"]   = [-0.45 * flinch, 0.0, 0.0]
        pose["RightThigh"]["rot"] = [ 0.20 * flinch, 0.0,  0.08]
        pose["RightShin"]["rot"]  = [-0.55 * flinch, 0.0, 0.0]
        return pose

    # 2. DYING ANIMATION (All 3 enemies)
    if key == "die":
        if t_norm < 0.35:
            p = t_norm / 0.35
            e = math.sin(p * math.pi * 0.5)
            pose["Pelvis"]["pos"][1] = base_y - 0.22 * e
            pose["Pelvis"]["pos"][2] = 0.12 * e
            pose["Pelvis"]["rot"] = [0.25 * e, -0.18 * e, 0.12 * e]
            pose["Torso"]["rot"]  = [0.45 * e,  0.22 * e, -0.15 * e]
            pose["Head"]["rot"]   = [0.50 * e, -0.25 * e, 0.20 * e]
            pose["LeftThigh"]["rot"]  = [0.35 * e, 0.0, -0.10 * e]
            pose["LeftShin"]["rot"]   = [-0.85 * e, 0.0, 0.0]
            pose["RightThigh"]["rot"] = [0.25 * e, 0.0,  0.10 * e]
            pose["RightShin"]["rot"]  = [-0.75 * e, 0.0, 0.0]
        else:
            p = min(1.0, (t_norm - 0.35) / 0.65)
            fall = 1.0 - math.pow(1.0 - p, 2.0)
            pose["Pelvis"]["pos"][1] = (base_y - 0.22) * (1.0 - fall) + 0.16 * fall
            pose["Pelvis"]["pos"][2] = 0.12 - 0.38 * fall
            pose["Pelvis"]["rot"] = [
                0.25 * (1.0 - fall) - 1.48 * fall,
                -0.18 + 0.35 * fall,
                0.12 + 0.25 * fall,
            ]
            pose["Torso"]["rot"] = [0.45 * (1.0 - fall) - 0.15 * fall, 0.22, -0.15]
            pose["Head"]["rot"]  = [0.50 * (1.0 - fall) + 0.25 * fall, -0.35 * fall, 0.20]
            if kind == "melee":
                pose["Special"]["rot"] = [-0.45, 0.0, 0.0]
            elif kind == "ranged":
                pose["Special"]["rot"] = [-0.30 * fall, 0.0, 0.45 * fall]
            else:
                sh = 1.0 - 0.65 * fall
                pose["Special"]["scale"] = [sh, sh * 0.5, sh]
            pose["LeftThigh"]["rot"]  = [0.35 * (1.0 - fall) + 0.15 * fall, 0.0, -0.18 * fall]
            pose["LeftShin"]["rot"]   = [-0.85 * (1.0 - fall) - 0.20 * fall, 0.0, 0.0]
            pose["RightThigh"]["rot"] = [0.25 * (1.0 - fall) - 0.10 * fall, 0.0,  0.22 * fall]
            pose["RightShin"]["rot"]  = [-0.75 * (1.0 - fall) - 0.15 * fall, 0.0, 0.0]
        return pose

    # 3. ARCHETYPE-SPECIFIC IDLE / WALK / ATTACK
    if kind == "melee":
        if key == "idle":
            pose["Pelvis"]["pos"][1] = 0.94 + 0.025 * s1
            pose["Pelvis"]["rot"] = [-0.05, 0.06 * s1, 0.03 * c1]
            pose["Torso"]["rot"]  = [-0.14 + 0.06 * s1, -0.08 * s1, 0.04 * s2]
            pose["Head"]["rot"]   = [ 0.10 + 0.08 * c1,  0.14 * s1, 0.08 * c1]
            pose["Special"]["rot"]= [-0.22 - 0.18 * (0.5 + 0.5 * s2), 0.0, 0.0]
            pose["LeftThigh"]["rot"]  = [ 0.12 - 0.04 * s1, 0.0, -0.04]
            pose["LeftShin"]["rot"]   = [-0.22 + 0.05 * s1, 0.0,  0.0]
            pose["RightThigh"]["rot"] = [-0.08 - 0.04 * s1, 0.0,  0.04]
            pose["RightShin"]["rot"]  = [-0.14 + 0.05 * s1, 0.0,  0.0]
        elif key == "walk":
            pose["Pelvis"]["pos"][1] = 0.92 + 0.06 * abs(s1)
            pose["Pelvis"]["pos"][0] = 0.04 * c1
            pose["Pelvis"]["rot"] = [-0.10, -0.16 * s1, 0.06 * c1]
            pose["Torso"]["rot"]  = [-0.32 + 0.08 * s2, 0.22 * s1, -0.08 * c1]
            pose["Head"]["rot"]   = [ 0.24 - 0.10 * s2, -0.15 * s1, 0.10 * c1]
            pose["Special"]["rot"]= [-0.35 - 0.20 * (0.5 + 0.5 * s2), 0.0, 0.0]
            pose["LeftThigh"]["rot"]  = [ 0.72 * s1 + 0.10, 0.0, -0.03]
            pose["LeftShin"]["rot"]   = [-0.65 * max(0.0, -s1) - 0.18, 0.0, 0.0]
            pose["RightThigh"]["rot"] = [-0.72 * s1 + 0.10, 0.0,  0.03]
            pose["RightShin"]["rot"]  = [-0.65 * max(0.0,  s1) - 0.18, 0.0, 0.0]
        elif key == "attack":
            if t_norm < 0.35:
                p = math.sin((t_norm / 0.35) * (math.pi * 0.5))
                pose["Pelvis"]["pos"][1] = 0.94 - 0.10 * p
                pose["Pelvis"]["pos"][2] = 0.14 * p
                pose["Torso"]["rot"]  = [ 0.28 * p, 0.0, 0.0]
                pose["Head"]["rot"]   = [ 0.35 * p, 0.0, 0.0]
                pose["Special"]["rot"]= [-0.85 * p, 0.0, 0.0]
                pose["LeftThigh"]["rot"]  = [ 0.45 * p, 0.0, -0.05]
                pose["LeftShin"]["rot"]   = [-0.60 * p, 0.0,  0.0]
                pose["RightThigh"]["rot"] = [-0.30 * p, 0.0,  0.05]
                pose["RightShin"]["rot"]  = [-0.35 * p, 0.0,  0.0]
            elif t_norm < 0.62:
                p = (t_norm - 0.35) / 0.27
                snap = math.sin(p * math.pi * 0.5)
                pose["Pelvis"]["pos"][1] = 0.84 + 0.14 * snap
                pose["Pelvis"]["pos"][2] = 0.14 - 0.48 * snap
                pose["Torso"]["rot"]  = [ 0.28 - 0.92 * snap, 0.0, 0.0]
                pose["Head"]["rot"]   = [ 0.35 - 0.60 * snap, 0.0, 0.0]
                jaw_open = (1.0 - snap) * 0.85 if p > 0.4 else 0.85
                pose["Special"]["rot"]= [-jaw_open - 0.05, 0.0, 0.0]
                pose["LeftThigh"]["rot"]  = [ 0.45 - 0.85 * snap, 0.0, -0.05]
                pose["LeftShin"]["rot"]   = [-0.60 + 0.45 * snap, 0.0,  0.0]
                pose["RightThigh"]["rot"] = [-0.30 + 0.85 * snap, 0.0,  0.05]
                pose["RightShin"]["rot"]  = [-0.35 - 0.25 * snap, 0.0,  0.0]
            else:
                p = (t_norm - 0.62) / 0.38
                rec = 1.0 - (0.5 - 0.5 * math.cos(p * math.pi))
                pose["Pelvis"]["pos"][1] = 0.94 + 0.04 * rec
                pose["Pelvis"]["pos"][2] = -0.34 * rec
                pose["Torso"]["rot"]  = [-0.64 * rec, 0.0, 0.0]
                pose["Head"]["rot"]   = [-0.25 * rec, 0.0, 0.0]
                pose["Special"]["rot"]= [-0.20 * rec, 0.0, 0.0]
                pose["LeftThigh"]["rot"]  = [-0.40 * rec, 0.0, -0.05 * rec]
                pose["LeftShin"]["rot"]   = [-0.15 * rec, 0.0,  0.0]
                pose["RightThigh"]["rot"] = [ 0.55 * rec, 0.0,  0.05 * rec]
                pose["RightShin"]["rot"]  = [-0.60 * rec, 0.0,  0.0]

    elif kind == "ranged":
        if key == "idle":
            pose["Pelvis"]["pos"][1] = 0.95 + 0.018 * s1
            pose["Pelvis"]["rot"] = [0.0, 0.08 * s1, 0.0]
            pose["Torso"]["rot"]  = [-0.06 + 0.03 * s1, -0.10 * s1, 0.0]
            pose["Head"]["rot"]   = [ 0.04 * c1, 0.16 * s1, 0.0]
            pose["Special"]["rot"]= [ 0.05 * s1, -0.06 * c1, 0.0]
            pose["LeftThigh"]["rot"]  = [ 0.10, 0.0, -0.05]
            pose["LeftShin"]["rot"]   = [-0.18, 0.0,  0.0]
            pose["RightThigh"]["rot"] = [-0.10, 0.0,  0.05]
            pose["RightShin"]["rot"]  = [-0.12, 0.0,  0.0]
        elif key == "walk":
            pose["Pelvis"]["pos"][1] = 0.93 + 0.04 * abs(s1)
            pose["Pelvis"]["rot"] = [-0.06, -0.12 * s1, 0.04 * c1]
            pose["Torso"]["rot"]  = [-0.10 + 0.04 * s2, 0.12 * s1, -0.04 * c1]
            pose["Head"]["rot"]   = [ 0.06, -0.06 * s1, 0.0]
            pose["Special"]["rot"]= [ 0.08 + 0.06 * s2, 0.0, 0.0]
            pose["LeftThigh"]["rot"]  = [ 0.52 * s1 + 0.06, 0.0, -0.04]
            pose["LeftShin"]["rot"]   = [-0.50 * max(0.0, -s1) - 0.14, 0.0, 0.0]
            pose["RightThigh"]["rot"] = [-0.52 * s1 + 0.06, 0.0,  0.04]
            pose["RightShin"]["rot"]  = [-0.50 * max(0.0,  s1) - 0.14, 0.0, 0.0]
        elif key == "attack":
            if t_norm < 0.40:
                p = t_norm / 0.40
                pose["Pelvis"]["pos"][1] = 0.95 - 0.05 * p
                pose["Torso"]["rot"]  = [-0.12 * p, -0.15 * p, 0.0]
                pose["Head"]["rot"]   = [ 0.08 * p,  0.15 * p, 0.0]
                pose["Special"]["rot"]= [ 0.05 * math.sin(p * math.pi * 6.0), 0.08 * p, 0.0]
                swell = 1.0 + 0.18 * p
                pose["Special"]["scale"]= [swell, swell, 1.0]
            elif t_norm < 0.65:
                p = (t_norm - 0.40) / 0.25
                kick = math.sin(p * math.pi * 0.5)
                pose["Pelvis"]["pos"][2] = 0.16 * kick
                pose["Torso"]["rot"]  = [-0.12 + 0.42 * kick, -0.15 + 0.30 * kick, 0.0]
                pose["Head"]["rot"]   = [ 0.08 + 0.25 * kick,  0.15 - 0.20 * kick, 0.0]
                pose["Special"]["pos"][2] = -0.04 + 0.22 * kick
                pose["Special"]["rot"]= [ 0.55 * kick, 0.08 - 0.15 * kick, 0.0]
                pose["LeftThigh"]["rot"]  = [-0.25 * kick, 0.0, -0.05]
                pose["RightThigh"]["rot"] = [ 0.28 * kick, 0.0,  0.05]
            else:
                p = (t_norm - 0.65) / 0.35
                rec = 1.0 - (0.5 - 0.5 * math.cos(p * math.pi))
                pose["Pelvis"]["pos"][2] = 0.16 * rec
                pose["Torso"]["rot"]  = [0.30 * rec, 0.15 * rec, 0.0]
                pose["Head"]["rot"]   = [0.33 * rec, -0.05 * rec, 0.0]
                pose["Special"]["pos"][2] = -0.04 + 0.22 * rec
                pose["Special"]["rot"]= [0.55 * rec, -0.07 * rec, 0.0]
                pose["LeftThigh"]["rot"]  = [-0.25 * rec, 0.0, -0.05]
                pose["RightThigh"]["rot"] = [ 0.28 * rec, 0.0,  0.05]

    else:  # "exploder"
        if key == "idle":
            pose["Pelvis"]["pos"][1] = 0.90 + 0.03 * s1
            pose["Pelvis"]["rot"] = [-0.12, 0.08 * s2, 0.05 * c1]
            pose["Torso"]["rot"]  = [-0.28 + 0.08 * s1, 0.06 * c1, 0.06 * s2]
            pose["Head"]["rot"]   = [ 0.18 + 0.10 * s2, 0.12 * s1, 0.0]
            pulse = 1.0 + 0.14 * (0.5 + 0.5 * s2)
            pose["Special"]["scale"] = [pulse, pulse, pulse]
            pose["LeftThigh"]["rot"]  = [ 0.16, 0.0, -0.06]
            pose["LeftShin"]["rot"]   = [-0.28, 0.0,  0.0]
            pose["RightThigh"]["rot"] = [ 0.10, 0.0,  0.06]
            pose["RightShin"]["rot"]  = [-0.22, 0.0,  0.0]
        elif key == "walk":
            pose["Pelvis"]["pos"][1] = 0.88 + 0.07 * abs(s1)
            pose["Pelvis"]["pos"][0] = 0.06 * c1
            pose["Pelvis"]["rot"] = [-0.18, -0.20 * s1, 0.10 * c1]
            pose["Torso"]["rot"]  = [-0.42 + 0.12 * s2, 0.24 * s1, -0.12 * c1]
            pose["Head"]["rot"]   = [ 0.30 + 0.12 * s2, -0.18 * s1, 0.0]
            pulse = 1.0 + 0.18 * (0.5 + 0.5 * s4)
            pose["Special"]["scale"] = [pulse, pulse, pulse]
            pose["LeftThigh"]["rot"]  = [ 0.82 * s1 + 0.12, 0.0, -0.05]
            pose["LeftShin"]["rot"]   = [-0.75 * max(0.0, -s1) - 0.20, 0.0, 0.0]
            pose["RightThigh"]["rot"] = [-0.82 * s1 + 0.12, 0.0,  0.05]
            pose["RightShin"]["rot"]  = [-0.75 * max(0.0,  s1) - 0.20, 0.0, 0.0]
        elif key == "attack":
            if t_norm < 0.52:
                p = t_norm / 0.52
                jitter = math.sin(p * math.pi * 10.0) * 0.12 * p
                pose["Pelvis"]["pos"][1] = 0.90 - 0.14 * p + 0.08 * (p ** 3)
                pose["Torso"]["rot"]  = [-0.25 + 0.55 * p + jitter, jitter, -jitter]
                pose["Head"]["rot"]   = [ 0.45 * p, -jitter * 1.5, 0.0]
                swell = 1.0 + 1.15 * (p ** 1.6)
                pose["Special"]["scale"] = [swell + jitter, swell - jitter * 0.5, swell + jitter]
                pose["LeftThigh"]["rot"]  = [ 0.35 * p, 0.0, -0.15 * p]
                pose["LeftShin"]["rot"]   = [-0.65 * p, 0.0,  0.0]
                pose["RightThigh"]["rot"] = [ 0.35 * p, 0.0,  0.15 * p]
                pose["RightShin"]["rot"]  = [-0.65 * p, 0.0,  0.0]
            else:
                p = (t_norm - 0.52) / 0.48
                blast = min(1.0, p * 2.2)
                pose["Pelvis"]["pos"][1] = 0.84 * (1.0 - blast) + 0.14 * blast
                pose["Pelvis"]["pos"][2] = 0.35 * blast
                pose["Pelvis"]["rot"] = [1.45 * blast, 0.25 * blast, -0.20 * blast]
                pose["Torso"]["rot"]  = [0.35 * (1.0 - blast), 0.0, 0.0]
                rupture = max(0.08, 2.15 * (1.0 - min(1.0, p * 3.5)))
                pose["Special"]["scale"] = [rupture, rupture, rupture]
                pose["LeftThigh"]["rot"]  = [-0.60 * blast, 0.0, -0.35 * blast]
                pose["RightThigh"]["rot"] = [-0.55 * blast, 0.0,  0.35 * blast]

    return pose


# ==============================================================================
# 4. 3D EXPLOSION PARTICLE SYSTEM (FOR EXPLODING ENEMY DETONATION)
# ==============================================================================
class ExplosionParticleBurst:
    """
    Deterministic 36-chunk low-poly 3D shrapnel, bone, & volatile ember burst
    triggered at t >= 0.52 of the Exploding Enemy's "attack" animation.
    """
    def __init__(self, count: int = 36, seed: int = 99):
        rng = np.random.default_rng(seed)
        self.particles = []
        for i in range(count):
            theta = rng.uniform(0.0, 2.0 * math.pi)
            phi = rng.uniform(0.15, math.pi * 0.78)
            speed = rng.uniform(3.2, 8.8)
            vx = speed * math.sin(phi) * math.cos(theta)
            vy = speed * math.cos(phi) + rng.uniform(1.5, 4.0)
            vz = speed * math.sin(phi) * math.sin(theta)
            spin = rng.uniform(-10.0, 10.0, size=3).tolist()
            size = float(rng.uniform(0.09, 0.24))
            # Alternate between glowing volatile orange-amber embers and charred shrapnel
            if i % 3 == 0:
                tint = (2.2, 1.35, 0.35)  # Incandescent amber core
            elif i % 3 == 1:
                tint = (1.9, 0.45, 0.15)  # Fiery blood-crimson
            else:
                tint = (0.55, 0.45, 0.40) # Charred bone/iron shrapnel
            self.particles.append({
                "vel": (vx, vy, vz),
                "spin": spin,
                "size": size,
                "tint": tint,
            })


# ==============================================================================
# 5. UNIFIED PYOPENGL RENDERER (ALL 3 ENEMIES + 3D EXPLOSION PARTICLES)
# ==============================================================================
VERTEX_SHADER_SRC = """
#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aTexCoord;

uniform mat4 uModel;
uniform mat4 uView;
uniform mat4 uProj;

out vec3 vNormal;
out vec2 vTexCoord;
out vec3 vWorldPosition;

void main() {
    vec4 worldPos = uModel * vec4(aPos, 1.0);
    vNormal = mat3(transpose(inverse(uModel))) * aNormal;
    vTexCoord = aTexCoord;
    vWorldPosition = worldPos.xyz;
    gl_Position = uProj * uView * worldPos;
}
"""

FRAGMENT_SHADER_SRC = """
#version 330 core
in vec3 vNormal;
in vec2 vTexCoord;
in vec3 vWorldPosition;

uniform sampler2D uTexture;
uniform vec3 uLightDir;
uniform vec3 uHurtTint;
uniform mat4 uView;
uniform int uUseUvEmissive;
uniform int uPointLightCount;
uniform vec4 uPointLightPositionRadius[8];
uniform vec4 uPointLightColorIntensity[8];

out vec4 FragColor;

float bayer4x4(vec2 screenPos) {
    ivec2 p = ivec2(mod(screenPos, 4.0));
    int index = p.y * 4 + p.x;
    const float table[16] = float[16](
         0.0,  8.0,  2.0, 10.0,
        12.0,  4.0, 14.0,  6.0,
         3.0, 11.0,  1.0,  9.0,
        15.0,  7.0, 13.0,  5.0
    );
    return (table[index] / 16.0) - 0.5;
}

void main() {
    vec4 texColor = texture(uTexture, vTexCoord);
    vec3 norm = normalize(vNormal);
    vec3 lightDir = normalize(uLightDir);
    float dither = bayer4x4(gl_FragCoord.xy);

    // Self-illuminated emissive weakpoint quadrant (only for procedural fallback/particles)
    bool isEmissiveCore = uUseUvEmissive == 1
        && (vTexCoord.x > 0.50 && vTexCoord.y < 0.50);

    // Half-Lambert wrap diffuse + hemisphere fill so PSX textures stay vivid and readable
    float wrapDiff = dot(norm, lightDir) * 0.5 + 0.5;
    float quantizedDiff = clamp(floor((wrapDiff + dither * 0.10) * 5.0) / 5.0, 0.0, 1.0);
    float hemiFill = 0.86 + 0.14 * clamp(norm.y, -1.0, 1.0);
    float lighting = (0.48 + 0.68 * quantizedDiff) * hemiFill;

    vec3 pointLighting = vec3(0.0);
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
        float pointDiffuse = max(dot(norm, normalize(toLight)), 0.0);
        pointLighting += colorIntensity.rgb * colorIntensity.a * attenuation
            * (0.35 + 0.65 * pointDiffuse);
    }

    // Lift dim PSX texture midtones slightly while preserving deep shadows
    vec3 albedo = pow(max(texColor.rgb, vec3(0.0)), vec3(0.90)) * 1.18;
    vec3 baseLit = albedo * (lighting + pointLighting);
    if (isEmissiveCore) {
        baseLit = max(baseLit, texColor.rgb * 1.60);
    }

    vec3 finalRGB = clamp(baseLit * uHurtTint, 0.0, 1.35);
    FragColor = vec4(finalRGB, texColor.a);
}
"""


class Enemy3DRenderer:
    """
    Shared GPU renderer for all 3 enemy archetypes ("melee", "ranged", "exploder")
    plus 3D explosion particle bursts. Initialize once after creating your GLFW context.
    """
    def __init__(self):
        self.shader = shaders.compileProgram(
            shaders.compileShader(VERTEX_SHADER_SRC, GL_VERTEX_SHADER),
            shaders.compileShader(FRAGMENT_SHADER_SRC, GL_FRAGMENT_SHADER),
        )
        self.u_model = glGetUniformLocation(self.shader, "uModel")
        self.u_view = glGetUniformLocation(self.shader, "uView")
        self.u_proj = glGetUniformLocation(self.shader, "uProj")
        self.u_light = glGetUniformLocation(self.shader, "uLightDir")
        self.u_tint = glGetUniformLocation(self.shader, "uHurtTint")
        self.u_tex = glGetUniformLocation(self.shader, "uTexture")
        self.u_use_uv_emissive = glGetUniformLocation(
            self.shader, "uUseUvEmissive"
        )

        # The shrapnel burst keeps the procedural exploder atlas so the UV_CORE
        # glow quadrant keeps working even when enemy bodies use PSX art.
        self.particle_texture_id = self._upload_rgba(
            generate_enemy_texture_rgba("exploder"),
        )

        self.archetypes = {}
        for kind in ("melee", "ranged", "exploder"):
            asset = self._load_asset(kind)
            if asset is not None:
                tex_id = self._upload_texture_file(asset.texture_path)
                nodes = []
                for bone in asset.bones:
                    verts = asset.meshes.get(bone.name)
                    vao, vbo, vertex_count = self._upload_mesh(verts)
                    nodes.append({
                        "name": bone.name,
                        "parent": bone.parent,
                        "pivot": bone.pivot,
                        "verts": verts,
                        "vao": vao,
                        "vbo": vbo,
                        "vertex_count": vertex_count,
                    })
                self.archetypes[kind] = {
                    "texture_id": tex_id,
                    "nodes": nodes,
                    "asset": asset,
                }
                continue

            tex_id = self._upload_rgba(generate_enemy_texture_rgba(kind))
            nodes = build_enemy_hierarchy_specs(kind)
            for node in nodes:
                vao, vbo, vertex_count = self._upload_mesh(node["verts"])
                node["vao"] = vao
                node["vbo"] = vbo
                node["vertex_count"] = vertex_count

            self.archetypes[kind] = {
                "texture_id": tex_id,
                "nodes": nodes,
                "asset": None,
            }

        # Build reusable unit low-poly shrapnel chunk VAO for explosion particles
        chunk_verts = _make_tapered_prism(1.0, 1.0, 0.65, 0.65, -0.5, 0.5, UV_CORE)
        self.particle_vao, self.particle_vbo, self.particle_vertex_count = (
            self._upload_mesh(chunk_verts)
        )
        self.explosion_burst = ExplosionParticleBurst(count=36)

        self.shadow_shader = Shader(
            "assets/shaders/enemy_shadow.vert",
            "assets/shaders/enemy_shadow.frag",
        )
        shadow_vertices = np.array([
            -1.0, 0.0, -1.0, 0.0, 0.0,
             1.0, 0.0,  1.0, 1.0, 1.0,
             1.0, 0.0, -1.0, 1.0, 0.0,
            -1.0, 0.0, -1.0, 0.0, 0.0,
            -1.0, 0.0,  1.0, 0.0, 1.0,
             1.0, 0.0,  1.0, 1.0, 1.0,
        ], dtype=np.float32)
        self.shadow_vao = glGenVertexArrays(1)
        self.shadow_vbo = glGenBuffers(1)
        glBindVertexArray(self.shadow_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.shadow_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            shadow_vertices.nbytes,
            shadow_vertices,
            GL_STATIC_DRAW,
        )
        glVertexAttribPointer(
            0,
            3,
            GL_FLOAT,
            GL_FALSE,
            5 * 4,
            ctypes.c_void_p(0),
        )
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(
            1,
            2,
            GL_FLOAT,
            GL_FALSE,
            5 * 4,
            ctypes.c_void_p(3 * 4),
        )
        glEnableVertexAttribArray(1)

        glBindVertexArray(0)
        glBindTexture(GL_TEXTURE_2D, 0)

    @staticmethod
    def _load_asset(kind: str):
        """Load a PSX enemy model, returning ``None`` on any failure."""
        try:
            asset = load_enemy_asset(kind)
        except (OSError, ValueError, KeyError):
            return None
        if not asset.clips:
            return None
        if any(bone.name not in asset.meshes for bone in asset.bones):
            return None
        return asset

    @staticmethod
    def _upload_mesh(verts: np.ndarray | None) -> tuple[int, int, int]:
        """Upload interleaved position/normal/uv triangles to a VAO."""
        if verts is None or verts.size == 0:
            return 0, 0, 0
        data = np.ascontiguousarray(verts, dtype=np.float32).reshape(-1)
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
        return vao, vbo, int(data.size // 8)

    @staticmethod
    def _upload_rgba(rgba: np.ndarray) -> int:
        """Upload a top-row-first RGBA array with crisp PSX filtering."""
        height, width = rgba.shape[:2]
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
            width,
            height,
            0,
            GL_RGBA,
            GL_UNSIGNED_BYTE,
            np.ascontiguousarray(rgba, dtype=np.uint8).tobytes(),
        )
        return texture_id

    @classmethod
    def _upload_texture_file(cls, path: Path) -> int:
        with Image.open(path) as image:
            rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
        return cls._upload_rgba(rgba)

    def set_point_lights(self, point_lights: Sequence[PointLight]) -> None:
        glUseProgram(self.shader)
        upload_point_lights(self.shader, list(point_lights))
        glUseProgram(0)

    def draw_shadow(
        self,
        position: glm.vec3,
        kind: str,
        scale: float,
        state: str,
        view_matrix: glm.mat4,
        proj_matrix: glm.mat4,
    ) -> None:
        radius = {
            "melee": 0.62,
            "ranged": 0.58,
            "exploder": 0.78,
        }.get(kind, 0.62) * scale
        is_dead = state.lower() == "die"
        if is_dead:
            radius *= 1.25
        model = glm.translate(
            glm.mat4(1.0),
            glm.vec3(position.x, position.y + 0.018, position.z),
        )
        model = glm.scale(model, glm.vec3(radius, 1.0, radius))

        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glDepthMask(GL_FALSE)
        self.shadow_shader.use()
        self.shadow_shader.set_mat4("uModel", model)
        self.shadow_shader.set_mat4("uView", view_matrix)
        self.shadow_shader.set_mat4("uProjection", proj_matrix)
        self.shadow_shader.set_float("uOpacity", 0.58 if is_dead else 0.42)
        glBindVertexArray(self.shadow_vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)
        glBindVertexArray(0)
        glDepthMask(GL_TRUE)
        glDisable(GL_BLEND)

    def draw_instance(
        self,
        world_pos: glm.vec3,
        yaw_radians: float,
        state: str,
        anim_time: float,
        view_matrix: glm.mat4,
        proj_matrix: glm.mat4,
        kind: str = "melee",
        scale: float = 1.0,
        hurt_flash: float = 0.0,
        lod_distance: float | None = None,
    ):
        arch = self.archetypes.get(kind, self.archetypes["melee"])
        nodes = arch["nodes"]
        asset = arch.get("asset")
        if asset is not None:
            pose = sample_enemy_pose(asset, state, anim_time)
            # Imported models are authored facing +Z; the procedural bodies and
            # the AI yaw convention both face -Z, so rotate the asset bodies.
            model_yaw = yaw_radians + math.pi
        else:
            pose = evaluate_enemy_pose(kind, state, anim_time, nodes)
            model_yaw = yaw_radians

        root_mat = glm.translate(glm.mat4(1.0), world_pos)
        root_mat = glm.rotate(root_mat, model_yaw, glm.vec3(0.0, 1.0, 0.0))
        root_mat = glm.scale(root_mat, glm.vec3(scale))

        world_mats = [None] * len(nodes)
        for i, node in enumerate(nodes):
            p = pose[node["name"]]
            tx, ty, tz = p["pos"]
            rx, ry, rz = p["rot"]
            sx, sy, sz = p["scale"]

            local_m = glm.translate(glm.mat4(1.0), glm.vec3(tx, ty, tz))
            local_m = glm.rotate(local_m, rx, glm.vec3(1.0, 0.0, 0.0))
            local_m = glm.rotate(local_m, ry, glm.vec3(0.0, 1.0, 0.0))
            local_m = glm.rotate(local_m, rz, glm.vec3(0.0, 0.0, 1.0))
            local_m = glm.scale(local_m, glm.vec3(sx, sy, sz))

            parent_idx = node["parent"]
            world_mats[i] = (root_mat * local_m) if parent_idx is None else (world_mats[parent_idx] * local_m)

        glUseProgram(self.shader)
        glUniformMatrix4fv(self.u_view, 1, GL_FALSE, glm.value_ptr(view_matrix))
        glUniformMatrix4fv(self.u_proj, 1, GL_FALSE, glm.value_ptr(proj_matrix))
        glUniform3f(self.u_light, 0.45, 0.85, 0.35)

        # Glowing orange swell tint right before exploder detonation
        if hurt_flash > 0.0 or state.lower() == "hit":
            glUniform3f(self.u_tint, 1.85, 0.35, 0.35)
        elif kind == "exploder" and state.lower() == "attack":
            t_norm = min(1.0, anim_time / ANIM_DURATIONS["attack"])
            glow = 1.0 + 1.2 * math.sin(min(1.0, t_norm / 0.52) * math.pi * 0.5)
            glUniform3f(self.u_tint, glow, glow * 0.78, 0.65)
        else:
            glUniform3f(self.u_tint, 1.0, 1.0, 1.0)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, arch["texture_id"])
        glUniform1i(self.u_tex, 0)
        glUniform1i(self.u_use_uv_emissive, 0 if asset is not None else 1)

        for i, node in enumerate(nodes):
            if node["vertex_count"] <= 0:
                continue
            if not should_draw_enemy_node(node["name"], lod_distance):
                continue
            glUniformMatrix4fv(self.u_model, 1, GL_FALSE, glm.value_ptr(world_mats[i]))
            glBindVertexArray(node["vao"])
            glDrawArrays(GL_TRIANGLES, 0, node["vertex_count"])

        # Render 3D Explosion Particles when Exploding Enemy detonates (t_norm >= 0.50)
        if kind == "exploder" and state.lower() == "attack":
            t_norm = min(1.0, anim_time / ANIM_DURATIONS["attack"])
            if t_norm >= 0.50:
                bt = (t_norm - 0.50) / 0.50  # 0.0 -> 1.0 over blast duration (0.475s)
                sec = bt * 0.65
                origin = glm.vec3(world_pos.x, world_pos.y + 1.15 * scale, world_pos.z)
                # The shrapnel keeps the procedural atlas so UV_CORE still glows.
                glBindTexture(GL_TEXTURE_2D, self.particle_texture_id)
                glUniform1i(self.u_use_uv_emissive, 1)
                glBindVertexArray(self.particle_vao)
                for pt in self.explosion_burst.particles:
                    vx, vy, vz = pt["vel"]
                    px = origin.x + vx * sec * scale
                    py = max(world_pos.y + 0.05, origin.y + (vy * sec - 0.5 * 15.0 * sec * sec) * scale)
                    pz = origin.z + vz * sec * scale
                    s_cur = pt["size"] * (1.0 - 0.75 * bt) * scale

                    pm = glm.translate(glm.mat4(1.0), glm.vec3(px, py, pz))
                    pm = glm.rotate(pm, pt["spin"][0] * sec, glm.vec3(1.0, 0.0, 0.0))
                    pm = glm.rotate(pm, pt["spin"][1] * sec, glm.vec3(0.0, 1.0, 0.0))
                    pm = glm.scale(pm, glm.vec3(s_cur))

                    tr, tg, tb = pt["tint"]
                    glUniform3f(self.u_tint, tr, tg, tb)
                    glUniformMatrix4fv(self.u_model, 1, GL_FALSE, glm.value_ptr(pm))
                    glDrawArrays(GL_TRIANGLES, 0, self.particle_vertex_count)

        glBindVertexArray(0)
        glUseProgram(0)

    def close(self) -> None:
        """Release shared OpenGL resources while the context is current."""
        buffers = []
        vertex_arrays = []
        textures = [self.particle_texture_id]
        for archetype in self.archetypes.values():
            textures.append(archetype["texture_id"])
            for node in archetype["nodes"]:
                if node["vbo"]:
                    buffers.append(node["vbo"])
                if node["vao"]:
                    vertex_arrays.append(node["vao"])
        buffers.append(self.particle_vbo)
        buffers.append(self.shadow_vbo)
        vertex_arrays.append(self.particle_vao)
        vertex_arrays.append(self.shadow_vao)

        if buffers:
            glDeleteBuffers(len(buffers), buffers)
        if vertex_arrays:
            glDeleteVertexArrays(len(vertex_arrays), vertex_arrays)
        if textures:
            glDeleteTextures(len(textures), textures)
        glDeleteProgram(self.shader)
        glDeleteProgram(self.shadow_shader.program)


# Backwards-compatible alias
VoidStalkerRenderer = Enemy3DRenderer


# ==============================================================================
# 6. GAMEPLAY ENTITY CONTROLLERS (MELEE, RANGED, EXPLODER)
# ==============================================================================
class Enemy3D:
    """
    Base 3D Enemy controller supporting all 5 animations ("idle", "walk", "attack", "hit", "die"),
    Headshot AABB vs Body AABB hitscan detection, and AI state transitions.
    Includes gravity, vertical collision, and enemy-enemy separation.
    """
    def __init__(self, kind: str = "melee", position=(0.0, 0.0, 0.0), scale: float = 1.0):
        self.kind = kind
        self.position = glm.vec3(*position)
        self.yaw = 0.0
        self.scale = scale
        self.state = "idle"
        self.anim_time = 0.0
        self.hurt_timer = 0.0
        self.is_dead = False
        self.activated = False
        self.exploded = False
        self._triggered_action_this_cycle = False

        # Collision dimensions (feet-origin capsule)
        self.radius = 0.45 * scale
        self.height = 1.9 * scale

        # Gravity & vertical motion
        self.vertical_velocity = 0.0
        self.gravity = -20.0
        self.on_ground = False
        self.step_height = 0.5

        if kind == "melee":
            self.health = 75.0
            self.move_speed = 6.5
            self.aggro_range = 12.0
            self.attack_range = 2.1
            self.attack_damage = 25.0
        elif kind == "ranged":
            self.health = 100.0
            self.move_speed = 4.2
            self.aggro_range = 12.0
            self.attack_range = 15.0
            self.attack_damage = 18.0
            self.attack_cooldown = 1.65
            self.cooldown_timer = 0.0
        else:  # "exploder"
            self.health = 50.0
            self.move_speed = 8.2
            self.aggro_range = 12.0
            self.attack_range = 2.5
            self.attack_damage = 55.0
            self.explosion_radius = 4.2
            self.explosion_enemy_radius = 7.5   # Larger radius for damaging other enemies
            # Exploder deals 3x damage to other enemies
            self.explosion_enemy_damage_multiplier = 3.0

    def set_state(self, new_state: str):
        if self.state != new_state:
            self.state = new_state
            self.anim_time = 0.0
            self._triggered_action_this_cycle = False

    def on_hit(self, damage: float, is_headshot: bool = False):
        """
        Call when your Revolver or Sniper raycast intersects get_head_aabb() or get_body_aabb().
        Automatically triggers the "hit" stagger animation or "die" collapse animation.
        """
        if self.is_dead or self.state == "die":
            return
        self.health -= damage * (4.0 if is_headshot else 1.0)
        self.hurt_timer = 0.14
        if self.health <= 0.0:
            self.health = 0.0
            self.set_state("die")
        else:
            # Don't interrupt an exploder that has already started its final detonation swell
            if not (self.kind == "exploder" and self.state == "attack"):
                self.set_state("hit")

    def _has_line_of_sight(
        self,
        player_pos: glm.vec3,
        world_boxes: Sequence[tuple[glm.vec3, glm.vec3, glm.vec3]],
        prop_collision_boxes: Sequence[tuple[glm.vec3, glm.vec3, glm.vec3]] | None = None,
    ) -> bool:
        origin = self.position + glm.vec3(0.0, 1.0, 0.0)
        target = player_pos + glm.vec3(0.0, 0.9, 0.0)
        offset = target - origin
        distance = glm.length(offset)
        if distance <= 1e-8:
            return True

        direction = offset / distance
        combined_boxes = (
            tuple(world_boxes) + tuple(prop_collision_boxes)
            if prop_collision_boxes
            else world_boxes
        )
        for box_position, scale, _ in combined_boxes:
            wall_distance = ray_aabb_distance(
                origin,
                direction,
                box_position,
                scale,
                distance,
            )
            if (
                wall_distance is not None
                and wall_distance < distance - 1e-4
            ):
                return False
        return True

    def update(
        self,
        dt: float,
        player_pos: glm.vec3,
        world_boxes: Sequence[
            tuple[glm.vec3, glm.vec3, glm.vec3]
        ] | None = None,
        prop_collision_boxes: Sequence[
            tuple[glm.vec3, glm.vec3, glm.vec3]
        ] | None = None,
        enemies: Sequence["Enemy3D"] = (),
        simplify_ai: bool = False,
        collision: Collision | None = None,
    ) -> bool:
        """
        Updates animation timer, AI movement, gravity, collision, and attack/explosion triggers.
        Returns True on the exact frame the enemy deals damage (or fires a ranged shot).
        """
        self.anim_time += dt
        if self.hurt_timer > 0.0:
            self.hurt_timer = max(0.0, self.hurt_timer - dt)
        if getattr(self, "cooldown_timer", 0.0) > 0.0:
            self.cooldown_timer = max(0.0, self.cooldown_timer - dt)

        # 1. Death animation state (clamps at end of collapse)
        if self.state == "die":
            if self.anim_time >= ANIM_DURATIONS["die"]:
                self.anim_time = ANIM_DURATIONS["die"]
                self.is_dead = True
            return False

        to_player = glm.vec3(player_pos.x - self.position.x, 0.0, player_pos.z - self.position.z)
        dist = glm.length(to_player)
        if dist > 1e-4:
            self.yaw = math.atan2(-to_player.x, -to_player.z)

        # 2. Getting hit flinch state
        if self.state == "hit":
            if self.anim_time >= ANIM_DURATIONS["hit"]:
                self.set_state("walk" if dist <= self.aggro_range else "idle")
            return False

        if not self.activated:
            if dist <= self.aggro_range:
                self.activated = True
            elif world_boxes is not None:
                los_cd = getattr(self, "_los_cooldown", 0.0) - dt
                last_p = getattr(self, "_los_last_player_pos", None)
                moved_far = (
                    last_p is None
                    or glm.length2(player_pos - last_p) >= 0.25
                )
                if los_cd <= 0.0 or moved_far:
                    self._los_cooldown = 0.095
                    self._los_last_player_pos = glm.vec3(player_pos)
                    self.activated = self._has_line_of_sight(
                        player_pos,
                        world_boxes,
                        prop_collision_boxes,
                    )
                else:
                    self._los_cooldown = los_cd
            if not self.activated:
                self.set_state("idle")
                return False

        if collision is None:
            collision = getattr(self, "_shared_collision", None)
        if collision is None:
            all_boxes = list(world_boxes or []) + list(prop_collision_boxes or [])
            collision = Collision(
                type(
                    "World",
                    (),
                    {"boxes": all_boxes, "slopes": [], "floor_y": 0.0, "kill_y": -20.0},
                )()
            )

        # Simplified AI for distant/skipped enemies: throttle heavy collision to 20 Hz
        if simplify_ai:
            accum = getattr(self, "_simple_ai_accum", 0.0) + dt
            if accum < 0.05:
                self._simple_ai_accum = accum
                return False
            self._simple_ai_accum = 0.0
            step_dt = accum

            if dist <= self.attack_range and getattr(self, "cooldown_timer", 0.0) <= 0.0:
                self.set_state("attack")
            elif dist <= self.attack_range:
                self.set_state("idle")
            else:
                self.set_state("walk")
                dir_xz = to_player / dist
                desired_move = dir_xz * self.move_speed * step_dt
                self.position = collision.resolve_horizontal(
                    self.position,
                    desired_move,
                    self.radius,
                    self.height,
                    self.on_ground,
                )

            # Vertical movement (fast ground check when already grounded)
            if self.on_ground and abs(self.position.y) < 0.05:
                self.position.y = 0.0
                self.vertical_velocity = 0.0
            else:
                self.vertical_velocity += self.gravity * step_dt
                vertical_move = self.vertical_velocity * step_dt
                self.position, grounded = collision.resolve_vertical(
                    self.position,
                    vertical_move,
                    self.height,
                    self.radius,
                )
                if grounded:
                    self.vertical_velocity = 0.0
                    self.on_ground = True
                else:
                    self.on_ground = False

            return False

        triggered_attack = False

        # 3. Attack / Shoot / Explode state
        if self.state == "attack":
            dur = ANIM_DURATIONS["attack"]
            progress = self.anim_time / dur

            if self.kind == "melee":
                if 0.45 <= progress <= 0.60 and not self._triggered_action_this_cycle:
                    self._triggered_action_this_cycle = True
                    if dist <= self.attack_range * 1.25:
                        triggered_attack = True
                if self.anim_time >= dur:
                    self.set_state("walk" if dist > self.attack_range else "idle")

            elif self.kind == "ranged":
                # Fires projectile/hitscan at progress == 0.42 (right as recoil kick begins)
                if 0.40 <= progress <= 0.55 and not self._triggered_action_this_cycle:
                    self._triggered_action_this_cycle = True
                    triggered_attack = True
                if self.anim_time >= dur:
                    self.cooldown_timer = getattr(self, "attack_cooldown", 1.65)
                    self.set_state("idle" if dist <= self.attack_range else "walk")

            else:  # "exploder"
                # Detonates at progress == 0.52 (spawning 3D particles & dealing AoE damage)
                if progress >= 0.52 and not self._triggered_action_this_cycle:
                    self._triggered_action_this_cycle = True
                    self.exploded = True
                    if dist <= self.explosion_radius:
                        triggered_attack = True
                if self.anim_time >= dur:
                    self.set_state("die")  # Play death collapse animation
                    self.health = 0.0
                    self.is_dead = True
        else:
            # 4. Idle / Walk chase logic
            has_los = True
            if self.kind == "ranged" and world_boxes is not None:
                has_los = self._has_line_of_sight(
                    player_pos,
                    world_boxes,
                    prop_collision_boxes,
                )
            cooldown_ready = getattr(self, "cooldown_timer", 0.0) <= 0.0

            if dist <= self.attack_range and has_los and cooldown_ready:
                self.set_state("attack")
            elif dist <= self.attack_range and has_los and not cooldown_ready:
                self.set_state("idle")
            else:
                self.set_state("walk")
                if dist > 1e-4:
                    dir_xz = to_player / dist
                    desired_move = dir_xz * self.move_speed * dt
                    self.position = collision.resolve_horizontal(
                        self.position,
                        desired_move,
                        self.radius,
                        self.height,
                        self.on_ground,
                    )

        # 5. Vertical movement (gravity + collision)
        self.vertical_velocity += self.gravity * dt
        vertical_move = self.vertical_velocity * dt
        self.position, grounded = collision.resolve_vertical(
            self.position,
            vertical_move,
            self.height,
            self.radius,
        )

        # 6. Ground state & step-up
        if grounded:
            self.vertical_velocity = 0.0
            self.on_ground = True
        else:
            self.on_ground = False

        # 7. Enemy-enemy separation (push apart overlapping enemies)
        self._separate_from_enemies(enemies, dt, collision)

        return triggered_attack

    def _separate_from_enemies(
        self,
        enemies: Sequence["Enemy3D"],
        dt: float,
        collision: Collision,
    ) -> None:
        """Push away from other living enemies that overlap horizontally."""
        if self.is_dead or self.health <= 0.0 or dt <= 0.0:
            return

        nudge = glm.vec3(0.0)
        for other in enemies:
            if other is self or other.is_dead or other.health <= 0.0:
                continue
            offset = glm.vec3(
                self.position.x - other.position.x,
                0.0,
                self.position.z - other.position.z,
            )
            distance = glm.length(offset)
            min_distance = self.radius + other.radius
            if distance >= min_distance or distance <= 1e-4:
                continue
            push = offset / distance
            nudge += push * ((min_distance - distance) * 2.0)

        nudge_len = glm.length(nudge)
        max_nudge = 3.0 * dt
        if nudge_len > max_nudge:
            nudge = nudge / nudge_len * max_nudge

        if nudge_len > 1e-4:
            self.position = collision.resolve_horizontal(
                self.position,
                nudge,
                self.radius,
                self.height,
                self.on_ground,
            )

    def get_head_aabb(self):
        """
        Returns (min_vec3, max_vec3) for the lethal headshot/core hitbox.
        """
        s = self.scale
        if self.kind == "exploder":
            # For the Blight-Husk, the fuel tank + skull is the critical weakspot.
            half_w = 0.32 * s
            return (
                glm.vec3(self.position.x - half_w, self.position.y + 1.12 * s, self.position.z - half_w),
                glm.vec3(self.position.x + half_w, self.position.y + 1.83 * s, self.position.z + half_w),
            )
        if self.kind == "ranged":
            half_w = 0.24 * s
            return (
                glm.vec3(self.position.x - half_w, self.position.y + 1.52 * s, self.position.z - half_w),
                glm.vec3(self.position.x + half_w, self.position.y + 1.89 * s, self.position.z + half_w),
            )
        half_w = 0.24 * s
        return (
            glm.vec3(self.position.x - half_w, self.position.y + 1.43 * s, self.position.z - half_w),
            glm.vec3(self.position.x + half_w, self.position.y + 1.92 * s, self.position.z + half_w),
        )

    def get_body_aabb(self):
        """
        Returns (min_vec3, max_vec3) for the lower torso & legs hitbox.
        """
        s = self.scale
        half_w = (0.38 if self.kind == "exploder" else 0.34) * s
        top_y = (
            1.12
            if self.kind == "exploder"
            else (1.52 if self.kind == "ranged" else 1.43)
        ) * s
        return (
            glm.vec3(self.position.x - half_w, self.position.y + 0.00 * s, self.position.z - half_w),
            glm.vec3(self.position.x + half_w, self.position.y + top_y,    self.position.z + half_w),
        )

    def draw(
        self,
        renderer: Enemy3DRenderer,
        view_matrix: glm.mat4,
        proj_matrix: glm.mat4,
        *,
        distance: float | None = None,
    ):
        if self.is_dead and self.kind == "exploder":
            return  # Exploder vaporizes after particle burst finishes
        if distance is None or distance <= ENEMY_SHADOW_LOD_DISTANCE:
            renderer.draw_shadow(
                self.position,
                self.kind,
                self.scale,
                self.state,
                view_matrix,
                proj_matrix,
            )
        renderer.draw_instance(
            world_pos=self.position,
            yaw_radians=self.yaw,
            state=self.state,
            anim_time=self.anim_time,
            view_matrix=view_matrix,
            proj_matrix=proj_matrix,
            kind=self.kind,
            scale=self.scale,
            hurt_flash=self.hurt_timer,
            lod_distance=distance,
        )


class MeleeEnemy3D(Enemy3D):
    def __init__(self, position=(0.0, 0.0, 0.0), scale: float = 1.0):
        super().__init__(kind="melee", position=position, scale=scale)


class RangedEnemy3D(Enemy3D):
    def __init__(self, position=(0.0, 0.0, 0.0), scale: float = 1.0):
        super().__init__(kind="ranged", position=position, scale=scale)


class ExplodingEnemy3D(Enemy3D):
    def __init__(self, position=(0.0, 0.0, 0.0), scale: float = 1.0):
        super().__init__(kind="exploder", position=position, scale=scale)