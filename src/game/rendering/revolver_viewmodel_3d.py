from __future__ import annotations
"""
revolver_viewmodel_3d.py
========================
Drop-in Low-Poly 3D First-Person Revolver + Articulated 5-Finger Hand Viewmodel for PyOpenGL + PyGLM + GLFW.
Matches the retro PS1 / dark-fantasy industrial-catacomb aesthetic of your enemies, props & pickups.

Features a 10-Node Sculpted & Articulated 3D Hierarchy:
  0. "Forearm"       : Tapered octagonal armored bracer, leather cuff & glowing blood-rune wrist band
  1. "HandPalm"      : Sculpted metacarpal palm, armored dorsal hand plate & knuckle ridge
  2. "Thumb"         : 2-jointed articulated thumb (checks the hammer on flips & pushes the cylinder latch on Long Inspect!)
  3. "TriggerFinger" : 3-jointed index finger inside the trigger guard (squeezes trigger on Fire/Dry-Fire & acts as the pivot axle for Ocelot spins!)
  4. "GripFingers"   : 3 distinct multi-jointed fingers (Middle, Ring, Pinky) with individual phalanges that uncurl/open wide during spins & aerial tosses and clamp shut on the catch!
  5. "GunFrame"      : Authentic revolver silhouette — curved swept-back walnut & bone grip, rounded 5-segment trigger guard loop, sculpted curved trigger blade, open cylinder window with top strap, 8-sided octagonal heavy barrel, ventilated top rib with 4 cooling bridge posts, under-barrel ejector rod shroud, and glowing sights
  6. "CraneYoke"     : Swinging cylinder crane hinge + ejector rod (swings the cylinder 95° out to the left during Long Inspect!)
  7. "Cylinder"      : 12-sided fluted 6-chamber revolver cylinder with 6 recessed chamber bores, 6 gleaming brass cartridge rims, and copper primers
  8. "Hammer"        : Sculpted curved revolver hammer with textured thumb spur (cocks back and snaps forward on Fire & Empty Dry-Fire)
  9. "MuzzleFlash"   : Multi-fin 3D star muzzle blast at the barrel crown (active during early frames of "fire")

Includes 6 Choreographed Hand + Revolver Animations (+ automatic walk/sprint bob & tilt blending):
  1. "idle"            : Ready stance with subtle finger grip micro-motion & walking figure-8 bob
  2. "fire"            : Trigger finger squeezes, GripFingers tighten, 3D muzzle flash erupts, hammer snaps,
                         cylinder indexes 60°, and wrist kicks up 42° before hydraulic recovery
  3. "dry_fire"        : Firing when empty (0 ammo): trigger finger pulls all the way back, hammer cocks and
                         snaps down dry with a sharp metallic *click* jolt, cylinder advances 60°, and the hand
                         gives a frustrated wrist twitch (no muzzle flash)
  4. "inspect_short_1" : Short Trick 1 (0.85s) — "Ocelot 720° Trigger-Guard Spin":
                         GripFingers & Thumb open wide to release the handle while the index finger stays inside
                         the rounded trigger guard as the spin axle; revolver spins 720° and the fingers clamp
                         back around the walnut grip on the catch!
  5. "inspect_short_2" : Short Trick 2 (0.95s) — "Coin-Toss Aerial Barrel Roll":
                         Fingers flick open to launch the revolver upward for a 360° flip + 360° barrel roll in
                         mid-air, then snap shut on the grip while the Thumb cocks/checks the hammer!
  6. "inspect_long"    : Long Showoff Trick (2.50s) — "Roulette Cylinder Whip & Tornado Flourish":
                         Thumb pushes the latch, CraneYoke swings the fluted 6-round cylinder 95° out to the left,
                         fingers flare open as the cylinder spins 4 full turns at high speed, wrist snaps right to
                         whip the cylinder shut, fingers release for a 720° multi-axis tornado spin around the
                         index finger, and clamp tight back into ready stance!
"""

import math
import ctypes
import numpy as np
try:
    from OpenGL.GL import *
    from OpenGL.GL import shaders
    import glm
except ImportError:
    pass


# ==============================================================================
# 1. PROCEDURAL 64x64 RETRO PS1 VIEWMODEL TEXTURE ATLAS
# ==============================================================================
def generate_revolver_texture_rgba(seed: int = 66) -> np.ndarray:
    """
    64x64 RGBA uint8 pixel-art texture atlas for the Revolver & Articulated Hand:
      - Q1 (Top-Left     0..31,  0..31): Brushed Dark Gunmetal Steel, Barrel Fluting & Highlight Bevels
      - Q2 (Top-Right   32..63,  0..31): Emissive Muzzle Flash Core, Crimson Barrel Rune & Cyan Sight Dots
      - Q3 (Bottom-Left  0..31, 32..63): Armored Finger Chitin/Leather Glove & Rusted Iron Wrist Bracer
      - Q4 (Bottom-Right32..63, 32..63): Checkered Walnut/Bone Revolver Grip & Gleaming Brass Cartridges
    """
    rng = np.random.default_rng(seed)
    tex = np.zeros((64, 64, 4), dtype=np.uint8)

    for y in range(64):
        for x in range(64):
            noise = int(rng.integers(-9, 10))
            if x < 32 and y < 32:
                vent = (y in (6, 7, 14, 15, 22, 23)) and (6 <= x <= 25)
                edge_hi = (y in (1, 2, 29, 30) or x in (1, 2, 29, 30))
                if vent:
                    r, g, b = 26 + noise // 2, 26 + noise // 2, 30 + noise // 2
                elif edge_hi:
                    r, g, b = 135 + noise, 140 + noise, 150 + noise
                else:
                    streak = int(9 * math.sin(x * 0.45))
                    r, g, b = 76 + streak + noise, 80 + streak + noise, 90 + streak + noise

            elif x >= 32 and y < 32:
                lx, ly = x - 32, y
                if ly < 16:
                    dist = math.hypot(lx - 15.5, ly - 7.5)
                    r = 255
                    g = int(np.clip(245 - dist * 9 + noise, 110, 255))
                    b = int(np.clip(170 - dist * 14 + noise, 20, 240))
                else:
                    if lx < 16:
                        r, g, b = 250 + noise // 2, 50 + noise, 42 + noise
                    else:
                        r, g, b = 80 + noise, 250 + noise // 2, 235 + noise // 2

            elif x < 32 and y >= 32:
                lx, ly = x, y - 32
                strap = (ly in (5, 6, 16, 17, 26, 27))
                knuckle = (8 <= ly <= 14) and ((lx % 8) < 6)
                if strap:
                    r, g, b = 94 + noise, 58 + noise, 44 + noise
                elif knuckle:
                    r, g, b = 126 + noise, 114 + noise, 98 + noise
                else:
                    r, g, b = 62 + noise, 52 + noise, 48 + noise

            else:
                lx, ly = x - 32, y - 32
                if ly < 16:
                    checker = ((lx // 3 + ly // 3) % 2 == 0)
                    if checker:
                        r, g, b = 112 + noise, 72 + noise, 48 + noise
                    else:
                        r, g, b = 82 + noise, 50 + noise, 34 + noise
                else:
                    hi = (10 <= lx <= 20)
                    if hi:
                        r, g, b = 240 + noise, 198 + noise, 98 + noise
                    else:
                        r, g, b = 188 + noise, 145 + noise, 62 + noise

            tex[y, x] = [
                int(np.clip(r, 8, 255)),
                int(np.clip(g, 8, 255)),
                int(np.clip(b, 8, 255)),
                255,
            ]
    return tex


# ==============================================================================
# 2. SCULPTURAL 3D GEOMETRY HELPERS (LATHE BARRELS, FLUTED CYLINDER & PHALANGES)
# ==============================================================================
UV_GUNMETAL = (0.02, 0.02, 0.48, 0.48)
UV_DARKBORE = (0.20, 0.20, 0.30, 0.24)  # Deep dark vent/bore recess
UV_FLASH    = (0.53, 0.02, 0.97, 0.23)  # Emissive Muzzle Flash Core
UV_RUNE     = (0.53, 0.27, 0.73, 0.48)  # Emissive Crimson Barrel Rune
UV_SIGHT    = (0.77, 0.27, 0.97, 0.48)  # Emissive Cyan Iron Sight Dot
UV_GAUNTLET = (0.02, 0.52, 0.48, 0.98)  # Dark Leather Glove & Bracer
UV_KNUCKLE  = (0.10, 0.64, 0.40, 0.72)  # Lighter Chitin Knuckle Armor
UV_GRIP     = (0.52, 0.52, 0.98, 0.73)  # Checkered Walnut/Bone Grip
UV_BRASS    = (0.52, 0.77, 0.98, 0.98)  # Brass Cartridge Rims


def _make_prism(w_bot, d_bot, w_top, d_top, y0, y1, uv_rect, base_offset=(0.0, 0.0), top_offset=(0.0, 0.0)):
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
    for q in quads:
        p0, p1, p2, p3 = [np.array(p, dtype=np.float32) for p in q]
        n = np.cross(p1 - p0, p3 - p0)
        nl = np.linalg.norm(n)
        n = (n / nl) if nl > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        uv_c = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
        pts = [p0, p1, p2, p3]
        for idx in (0, 1, 2, 0, 2, 3):
            px, py, pz = pts[idx]
            tu, tv = uv_c[idx]
            verts.append([px, py, pz, n[0], n[1], n[2], tu, tv])

    return np.array(verts, dtype=np.float32)


def _make_lathe_z(r_back, r_front, z_back, z_front, sides, uv_rect, cx=0.0, cy=0.0, fluted=False):
    """
    Builds an N-sided cylindrical or octagonal tube along the Z axis (for revolver barrel,
    muzzle crown, ejector shroud, fluted 6-shot cylinder, and brass cartridges).
    """
    u0, v0, u1, v1 = uv_rect
    verts = []
    ring_b, ring_f = [], []
    for i in range(sides):
        ang = (i / float(sides)) * 2.0 * math.pi + (math.pi / sides)
        sc = 0.86 if (fluted and (i % 2 == 1)) else 1.0
        c, s = math.cos(ang), math.sin(ang)
        ring_b.append(np.array([cx + c * r_back * sc,  cy + s * r_back * sc,  z_back],  dtype=np.float32))
        ring_f.append(np.array([cx + c * r_front * sc, cy + s * r_front * sc, z_front], dtype=np.float32))

    center_b = np.array([cx, cy, z_back], dtype=np.float32)
    center_f = np.array([cx, cy, z_front], dtype=np.float32)
    n_b = np.array([0.0, 0.0,  1.0], dtype=np.float32)
    n_f = np.array([0.0, 0.0, -1.0], dtype=np.float32)

    for i in range(sides):
        nxt = (i + 1) % sides
        b0, b1 = ring_b[i], ring_b[nxt]
        f0, f1 = ring_f[i], ring_f[nxt]
        n = np.cross(b1 - b0, f0 - b0)
        nl = np.linalg.norm(n)
        n = (n / nl) if nl > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        uv_c = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
        pts = [b0, b1, f1, f0]
        for idx in (0, 1, 2, 0, 2, 3):
            pt = pts[idx]
            tu, tv = uv_c[idx]
            verts.append([pt[0], pt[1], pt[2], n[0], n[1], n[2], tu, tv])

        # Rear & Front caps
        qm_u, qm_v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
        for pt, (tu, tv) in zip([center_b, b1, b0], [(qm_u, qm_v), (u0, v1), (u1, v0)]):
            verts.append([pt[0], pt[1], pt[2], n_b[0], n_b[1], n_b[2], tu, tv])
        for pt, (tu, tv) in zip([center_f, f0, f1], [(qm_u, qm_v), (u0, v1), (u1, v0)]):
            verts.append([pt[0], pt[1], pt[2], n_f[0], n_f[1], n_f[2], tu, tv])

    return np.array(verts, dtype=np.float32)


def _make_segment(p_start, p_end, r_start, r_end, sides, uv_rect):
    """
    Builds a 3D multi-sided bone/phalanx/frame strut between arbitrary 3D points `p_start` and `p_end`.
    Used for articulated finger phalanges, thumb joints, curved trigger guard, and swept revolver grip!
    """
    u0, v0, u1, v1 = uv_rect
    p0 = np.array(p_start, dtype=np.float32)
    p1 = np.array(p_end, dtype=np.float32)
    axis = p1 - p0
    length = np.linalg.norm(axis)
    axis = (axis / length) if length > 1e-5 else np.array([0.0, 1.0, 0.0], dtype=np.float32)

    ref = np.array([0.0, 1.0, 0.0], dtype=np.float32) if abs(axis[1]) < 0.88 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
    u_vec = np.cross(ref, axis)
    u_vec = u_vec / np.linalg.norm(u_vec)
    v_vec = np.cross(axis, u_vec)

    ring0, ring1 = [], []
    for i in range(sides):
        ang = (i / float(sides)) * 2.0 * math.pi + (math.pi / sides)
        c, s = math.cos(ang), math.sin(ang)
        off = c * u_vec + s * v_vec
        ring0.append(p0 + off * r_start)
        ring1.append(p1 + off * r_end)

    verts = []
    for i in range(sides):
        nxt = (i + 1) % sides
        q0, q1, q2, q3 = ring0[i], ring0[nxt], ring1[nxt], ring1[i]
        n = np.cross(q1 - q0, q3 - q0)
        nl = np.linalg.norm(n)
        n = (n / nl) if nl > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        uv_c = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
        pts = [q0, q1, q2, q3]
        for idx in (0, 1, 2, 0, 2, 3):
            pt = pts[idx]
            tu, tv = uv_c[idx]
            verts.append([pt[0], pt[1], pt[2], n[0], n[1], n[2], tu, tv])

    # End caps
    qm_u, qm_v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    for i in range(sides):
        nxt = (i + 1) % sides
        for pt, (tu, tv) in zip([p0, ring0[nxt], ring0[i]], [(qm_u, qm_v), (u0, v1), (u1, v0)]):
            verts.append([pt[0], pt[1], pt[2], -axis[0], -axis[1], -axis[2], tu, tv])
        for pt, (tu, tv) in zip([p1, ring1[i], ring1[nxt]], [(qm_u, qm_v), (u0, v1), (u1, v0)]):
            verts.append([pt[0], pt[1], pt[2], axis[0], axis[1], axis[2], tu, tv])

    return np.array(verts, dtype=np.float32)


def build_revolver_hierarchy_specs():
    """
    Builds the 10-node sculpted hierarchy for the First-Person Revolver & 5-Finger Hand:
      0: Forearm       (Root)
      1: HandPalm      (Child of Forearm)
      2: Thumb         (Child of HandPalm)
      3: TriggerFinger (Child of HandPalm)
      4: GripFingers   (Child of HandPalm — Middle, Ring & Pinky fingers with 3 phalanges each!)
      5: GunFrame      (Child of HandPalm — pivots around index finger at trigger guard)
      6: CraneYoke     (Child of GunFrame — swings cylinder out to the left)
      7: Cylinder      (Child of CraneYoke — 12-sided fluted 6-chamber cylinder)
      8: Hammer        (Child of GunFrame — spurred revolver hammer)
      9: MuzzleFlash   (Child of GunFrame — 3D star blast at barrel tip)
    """
    # 0. Forearm (Tapered octagonal armored bracer & wrist cuff)
    forearm_v = np.vstack([
        _make_segment((0.04, -0.18, 0.28), (0.00, 0.00, 0.02), 0.082, 0.064, 8, UV_GAUNTLET),
        # Armored dorsal wrist plate & glowing blood-rune cuff band
        _make_segment((0.02, -0.05, 0.12), (0.00, 0.01, 0.01), 0.072, 0.068, 6, UV_KNUCKLE),
        _make_segment((0.01, -0.02, 0.06), (0.00, 0.00, 0.02), 0.070, 0.069, 8, UV_RUNE),
    ])

    # 1. HandPalm (Sculpted metacarpal palm, defined dorsal anatomy, proper thenar eminence)
    palm_parts = [
        # Main palm block - wider at wrist, tapering to knuckles, slight concavity
        _make_prism(0.105, 0.125, 0.115, 0.12, -0.035, 0.055, UV_GAUNTLET, (0.0, -0.06), (0.0, -0.07)),
        # Dorsal hand armor - follows metacarpal contours
        _make_prism(0.085, 0.095, 0.095, 0.09,  0.048, 0.072, UV_KNUCKLE,  (0.003, -0.058), (0.003, -0.068)),
        # Thenar eminence (thumb base) - proper anatomical bulge
        _make_segment((-0.038, -0.005, -0.025), (-0.068, 0.035, -0.082), 0.042, 0.032, 8, UV_GAUNTLET),
        # Hypothenar eminence (pinky side) - subtle bulge
        _make_segment((0.055, -0.01, -0.03), (0.075, 0.02, -0.075), 0.028, 0.022, 6, UV_GAUNTLET),
        # Palm center concavity (subtle dip)
        _make_prism(0.06, 0.06, 0.05, 0.05, 0.005, 0.025, UV_DARKBORE, (0.0, -0.02), (0.0, -0.02)),
    ]
    # 4 Individual raised knuckle guards - properly spaced for metacarpal heads
    for kz, ky in [(-0.118, 0.052), (-0.110, 0.018), (-0.098, -0.016), (-0.086, -0.05)]:
        palm_parts.append(_make_segment((0.04, ky, kz + 0.012), (0.058, ky, kz - 0.012), 0.02, 0.016, 8, UV_KNUCKLE))
    # Metacarpal shafts (subtle ridges running from wrist to knuckles)
    for mx in [-0.035, 0.0, 0.035]:
        palm_parts.append(_make_segment((mx, -0.02, -0.02), (mx, 0.02, -0.105), 0.008, 0.006, 4, UV_KNUCKLE))
    palm_v = np.vstack(palm_parts)

    # 2. Thumb (Child of HandPalm, pivot at [-0.058, 0.025, -0.072])
    # 3 phalanges (proximal, distal, tip) with proper saddle joint articulation
    thumb_v = np.vstack([
        # Metacarpal (extends from palm pivot)
        _make_segment((0.0, 0.0, 0.0), (-0.015, 0.045, -0.035), 0.028, 0.024, 8, UV_GAUNTLET),
        # Proximal phalanx
        _make_segment((-0.015, 0.045, -0.035), (-0.022, 0.078, -0.062), 0.024, 0.020, 8, UV_KNUCKLE),
        # Distal phalanx with tip curving toward hammer
        _make_segment((-0.022, 0.078, -0.062), (-0.018, 0.102, -0.088), 0.020, 0.014, 8, UV_KNUCKLE),
        # Thumb tip pad
        _make_segment((-0.018, 0.102, -0.088), (-0.012, 0.112, -0.082), 0.016, 0.010, 6, UV_KNUCKLE),
    ])

    # 3. TriggerFinger (Child of HandPalm, pivot at index knuckle [0.045, 0.042, -0.115])
    # 4 phalanges (metacarpal, proximal, middle, distal) with proper trigger guard wrap
    trigger_finger_v = np.vstack([
        # Metacarpal (extends from knuckle)
        _make_segment((0.0, 0.0, 0.0), (0.003, 0.012, -0.038), 0.020, 0.018, 8, UV_KNUCKLE),
        # Proximal phalanx - extends along frame
        _make_segment((0.003, 0.012, -0.038), (0.008, 0.015, -0.068), 0.018, 0.016, 8, UV_KNUCKLE),
        # Middle phalanx - hooks into trigger guard
        _make_segment((0.008, 0.015, -0.068), (-0.022, 0.012, -0.082), 0.016, 0.014, 8, UV_GAUNTLET),
        # Distal phalanx - fingertip on trigger
        _make_segment((-0.022, 0.012, -0.082), (-0.038, 0.008, -0.065), 0.014, 0.011, 8, UV_KNUCKLE),
    ])

    # 4. GripFingers (Child of HandPalm, pivot at front-right palm [0.045, -0.015, -0.105])
    # 3 distinct fingers (Middle, Ring, Pinky), each with 4 phalanges (metacarpal + 3 phalanges)
    # Proper anatomical proportions: proximal > middle > distal
    grip_parts = []
    finger_specs = [
        # (y_off, z_off, radius_scale, length_scale, metacarpal_len)
        ( 0.028, -0.005, 1.00, 1.04, 1.00),  # Middle Finger (longest)
        ( 0.000,  0.008, 0.94, 0.98, 0.95),  # Ring Finger
        (-0.028,  0.020, 0.84, 0.86, 0.88),  # Pinky Finger (shortest)
    ]
    for fy, fz, r_sc, l_sc, mc_sc in finger_specs:
        # Metacarpal (from palm to proximal knuckle)
        j0 = (0.0, fy, fz)
        j1 = (0.008 * mc_sc, fy - 0.003, fz - 0.032 * mc_sc)
        # Proximal phalanx
        j2 = (0.015 * l_sc, fy - 0.005, fz - 0.058 * l_sc)
        # Middle phalanx (wraps around grip)
        j3 = (-0.035 * l_sc, fy - 0.010, fz - 0.062 * l_sc)
        # Distal phalanx (tip on left grip panel)
        j4 = (-0.058 * l_sc, fy - 0.005, fz - 0.025 * l_sc)
        
        grip_parts.append(_make_segment(j0, j1, 0.019 * r_sc, 0.017 * r_sc, 6, UV_KNUCKLE))
        grip_parts.append(_make_segment(j1, j2, 0.017 * r_sc, 0.015 * r_sc, 6, UV_KNUCKLE))
        grip_parts.append(_make_segment(j2, j3, 0.015 * r_sc, 0.013 * r_sc, 6, UV_GAUNTLET))
        grip_parts.append(_make_segment(j3, j4, 0.013 * r_sc, 0.010 * r_sc, 6, UV_KNUCKLE))
    grip_fingers_v = np.vstack(grip_parts)

    # 5. GunFrame (Child of HandPalm, pivot at trigger-guard spin center [0.0, 0.055, -0.165])
    # Sculpted to look 100% like an authentic heavy magnum / dark-fantasy revolver!
    frame_parts = [
        # A. Curved, ergonomic swept-back Walnut & Bone Revolver Grip (4 segments, checkered panels)
        _make_prism(0.062, 0.088, 0.058, 0.078, -0.04,  0.04, UV_GRIP,  (0.0, 0.11), (0.0, 0.08)),
        _make_prism(0.068, 0.098, 0.062, 0.088, -0.12, -0.04, UV_GRIP,  (0.0, 0.14), (0.0, 0.11)),
        _make_prism(0.074, 0.108, 0.068, 0.098, -0.18, -0.12, UV_GRIP,  (0.0, 0.165), (0.0, 0.14)),
        _make_prism(0.080, 0.115, 0.074, 0.108, -0.23, -0.18, UV_GRIP,  (0.0, 0.175), (0.0, 0.165)),
        # Brass grip frame backstrap & flared pommel
        _make_prism(0.086, 0.122, 0.080, 0.115, -0.25,-0.23, UV_BRASS, (0.0, 0.18), (0.0, 0.175)),
        _make_segment((0.0, -0.25, 0.17), (0.0, -0.275, 0.172), 0.03, 0.012, 8, UV_BRASS),


        # B. Rounded 5-Segment Trigger Guard Loop & Curved Brass Trigger Blade
        _make_segment((0.0,  0.018,  0.058), (0.0, -0.028,  0.045), 0.013, 0.012, 8, UV_GUNMETAL),
        _make_segment((0.0, -0.028,  0.045), (0.0, -0.045,  0.005), 0.012, 0.012, 8, UV_GUNMETAL),
        _make_segment((0.0, -0.045,  0.005), (0.0, -0.032, -0.042), 0.012, 0.012, 8, UV_GUNMETAL),
        _make_segment((0.0, -0.032, -0.042), (0.0,  0.018, -0.052), 0.012, 0.013, 8, UV_GUNMETAL),
        # Curved brass trigger inside the guard loop
        _make_segment((0.0,  0.028,  0.015), (0.0, -0.002,  0.005), 0.011, 0.010, 6, UV_BRASS),
        _make_segment((0.0, -0.002,  0.005), (0.0, -0.020,  0.018), 0.010, 0.008, 6, UV_BRASS),

        # C. Sculpted Receiver Frame
        # Standing breech & recoil shield
        _make_prism(0.082, 0.078, 0.076, 0.073, 0.015, 0.15, UV_GUNMETAL, (0.0, 0.058), (0.0, 0.052)),
        # Recoil shield domes (left/right)
        _make_lathe_z(0.062, 0.068, 0.048, 0.02, 12, UV_GUNMETAL, cx=0.0, cy=0.085),
        # Bottom frame strap (reinforced)
        _make_prism(0.058, 0.24, 0.062, 0.24, 0.008, 0.028, UV_GUNMETAL, (0.0, -0.095), (0.0, -0.095)),
        # Top frame strap (arched over cylinder window)
        _make_prism(0.055, 0.25, 0.047, 0.25, 0.15, 0.172, UV_GUNMETAL, (0.0, -0.088), (0.0, -0.088)),
        # Forward frame block
        _make_prism(0.072, 0.052, 0.066, 0.050, 0.025, 0.16, UV_GUNMETAL, (0.0, -0.20), (0.0, -0.20)),
        # Cylinder window upper frame reinforcement
        _make_prism(0.078, 0.012, 0.078, 0.012, 0.15, 0.16, UV_GUNMETAL, (0.0, -0.09), (0.0, -0.09)),

        # D. 8-Sided Octagonal Heavy Barrel + Ventilated Top Rib + Underlug
        _make_lathe_z(0.038, 0.036, -0.19, -0.74, 8, UV_GUNMETAL, cx=0.0, cy=0.118),
        # Muzzle crown with recessed bore
        _make_lathe_z(0.024, 0.024, -0.735, -0.745, 8, UV_DARKBORE, cx=0.0, cy=0.118),
        # Under-barrel ejector shroud / full lug
        _make_lathe_z(0.026, 0.024, -0.19, -0.70, 8, UV_GUNMETAL, cx=0.0, cy=0.068),
        # Webbed slab sides + blood-rune channel
        _make_prism(0.050, 0.52, 0.056, 0.52, 0.068, 0.118, UV_GUNMETAL, (0.0, -0.46), (0.0, -0.46)),
        _make_prism(0.060, 0.40, 0.060, 0.40, 0.085, 0.102, UV_RUNE,     (0.0, -0.46), (0.0, -0.46)),
        # Ventilated top rib (5 vent bridges)
        _make_prism(0.038, 0.55, 0.032, 0.55, 0.156, 0.172, UV_GUNMETAL, (0.0, -0.47), (0.0, -0.47)),
        _make_prism(0.036, 0.038, 0.036, 0.038, 0.138, 0.158, UV_GUNMETAL, (0.0, -0.22), (0.0, -0.22)),
        _make_prism(0.036, 0.038, 0.036, 0.038, 0.138, 0.158, UV_GUNMETAL, (0.0, -0.35), (0.0, -0.35)),
        _make_prism(0.036, 0.038, 0.036, 0.038, 0.138, 0.158, UV_GUNMETAL, (0.0, -0.48), (0.0, -0.48)),
        _make_prism(0.036, 0.038, 0.036, 0.038, 0.138, 0.158, UV_GUNMETAL, (0.0, -0.61), (0.0, -0.61)),

        # E. Front Sight (ramp) & Rear Sight (notched leaf) - Glowing Cyan
        _make_prism(0.020, 0.058, 0.015, 0.028, 0.172, 0.21, UV_SIGHT, (0.0, -0.69), (0.0, -0.705)),
        _make_prism(0.052, 0.032, 0.052, 0.027, 0.172, 0.195, UV_SIGHT, (0.0,  0.038), (0.0,  0.038)),
        # Sight dots
        _make_lathe_z(0.012, 0.012, -0.69, -0.68, 8, UV_SIGHT, cx=0.0, cy=0.185),
        _make_lathe_z(0.010, 0.010, 0.035, 0.04, 8, UV_SIGHT, cx=0.0, cy=0.185),
    ]
    gun_frame_v = np.vstack(frame_parts)

    # 6. CraneYoke (Child of GunFrame, hinged at lower-left of frame [-0.038, 0.028, -0.088])
    crane_v = np.vstack([
        # Crane arm (hinge to cylinder)
        _make_segment((0.0, 0.0, -0.08), (0.038, 0.054, -0.08), 0.016, 0.016, 8, UV_GUNMETAL),
        # Crane latch/detent
        _make_prism(0.018, 0.022, 0.018, 0.022, -0.01, 0.015, UV_BRASS, (-0.01, 0.02), (-0.01, 0.02)),
        # Ejector rod housing
        _make_lathe_z(0.012, 0.016, -0.07, -0.25, 8, UV_BRASS, cx=0.038, cy=0.054),
        # Ejector rod tip
        _make_lathe_z(0.008, 0.008, -0.25, -0.26, 6, UV_BRASS, cx=0.038, cy=0.054),
    ])

    # 7. Cylinder (Child of CraneYoke, centered at [0.038, 0.054, 0.0] -> [0.0, 0.082, -0.088] in GunFrame)
    # True 12-sided Fluted Revolver Cylinder with 6 chambers, extractor star, flutes, and cartridge details!
    cyl_parts = [
        # Main cylinder body - 12-sided with deep fluting
        _make_lathe_z(0.066, 0.066, 0.078, -0.078, 12, UV_GUNMETAL, cx=0.0, cy=0.0, fluted=True),
        # Center extractor ratchet star on rear face
        _make_lathe_z(0.020, 0.020, 0.081,  0.072, 6,  UV_BRASS,    cx=0.0, cy=0.0),
        # Front face - recessed cylinder face with 6 chamber mouths
        _make_lathe_z(0.060, 0.060, -0.078, -0.082, 12, UV_DARKBORE, cx=0.0, cy=0.0, fluted=False),
        # Rear face - cylinder face with extractor cut
        _make_lathe_z(0.060, 0.060, 0.078,  0.082, 12, UV_GUNMETAL, cx=0.0, cy=0.0, fluted=False),
        # Cylinder flutes (6 longitudinal grooves between chambers)
        # Front bevel
        _make_lathe_z(0.064, 0.064, -0.078, -0.080, 12, UV_GUNMETAL, cx=0.0, cy=0.0, fluted=False),
        # Rear bevel
        _make_lathe_z(0.064, 0.064, 0.078,  0.080, 12, UV_GUNMETAL, cx=0.0, cy=0.0, fluted=False),
    ]
    for i in range(6):
        ang = i * (2.0 * math.pi / 6.0)
        cx = math.cos(ang) * 0.040
        cy = math.sin(ang) * 0.040
        # Rear - brass cartridge rim (thick)
        cyl_parts.append(_make_lathe_z(0.022, 0.022, 0.083, 0.074, 12, UV_BRASS, cx=cx, cy=cy))
        # Primer cap (centered)
        cyl_parts.append(_make_lathe_z(0.007, 0.007, 0.084, 0.083, 8, UV_BRASS, cx=cx, cy=cy))
        # Primer anvil (tiny)
        cyl_parts.append(_make_lathe_z(0.003, 0.003, 0.085, 0.084, 4, UV_BRASS, cx=cx, cy=cy))
        # Front - chamber mouth (dark, slightly tapered)
        cyl_parts.append(_make_lathe_z(0.017, 0.015, -0.075, -0.085, 10, UV_DARKBORE, cx=cx, cy=cy))
        # Bullet ogive (protrudes slightly)
        cyl_parts.append(_make_lathe_z(0.014, 0.010, -0.085, -0.092, 8, UV_DARKBORE, cx=cx, cy=cy))
    cylinder_v = np.vstack(cyl_parts)

    # 8. Hammer (Child of GunFrame, pivot at [0.0, 0.125, 0.075])
    hammer_v = np.vstack([
        # Hammer body (curved, with spur)
        _make_segment((0.0, 0.0, 0.0), (0.0, 0.045, 0.018), 0.016, 0.014, 8, UV_GUNMETAL),
        # Thumb spur (checkered)
        _make_segment((0.0, 0.040, 0.015), (0.0, 0.062, 0.055), 0.014, 0.010, 8, UV_BRASS),
        # Hammer nose (firing pin)
        _make_segment((0.0, 0.015, -0.005), (0.0, 0.022, -0.012), 0.005, 0.003, 4, UV_BRASS),
        # Hammer strut (internal, visible from side)
        _make_segment((0.0, -0.01, -0.01), (0.0, 0.02, -0.025), 0.006, 0.005, 4, UV_GUNMETAL),
    ])

    # 9. MuzzleFlash (Child of GunFrame, located at barrel crown [0.0, 0.118, -0.74])
    flash_v = np.vstack([
        # Core flash (bright center)
        _make_prism(0.48, 0.08, 0.04, 0.02, -0.05, 0.05, UV_FLASH),
        # X-cross flash
        _make_prism(0.08, 0.08, 0.04, 0.02, -0.25, 0.25, UV_FLASH),
        _make_prism(0.55, 0.05, 0.03, 0.01, -0.02, 0.02, UV_FLASH),
        # Outer glow cone
        _make_lathe_z(0.14, 0.01, 0.0, -0.32, 8, UV_FLASH),
        # Side vents flash
        _make_prism(0.04, 0.35, 0.04, 0.02, -0.15, 0.15, UV_FLASH),
    ])

    return [
        # Moved further right/down/forward for corner positioning, less arm visible
        {"name": "Forearm",       "parent": None, "pivot": ( 0.380, -0.420, -0.520), "verts": forearm_v},
        {"name": "HandPalm",      "parent": 0,    "pivot": ( 0.000,  0.020, -0.020), "verts": palm_v},
        {"name": "Thumb",         "parent": 1,    "pivot": (-0.058,  0.025, -0.072), "verts": thumb_v},
        {"name": "TriggerFinger", "parent": 1,    "pivot": ( 0.045,  0.042, -0.115), "verts": trigger_finger_v},
        {"name": "GripFingers",   "parent": 1,    "pivot": ( 0.045, -0.015, -0.105), "verts": grip_fingers_v},
        {"name": "GunFrame",      "parent": 1,    "pivot": ( 0.000,  0.055, -0.165), "verts": gun_frame_v},
        {"name": "CraneYoke",     "parent": 5,    "pivot": (-0.038,  0.028, -0.088), "verts": crane_v},
        {"name": "Cylinder",      "parent": 6,    "pivot": ( 0.038,  0.054,  0.000), "verts": cylinder_v},
        {"name": "Hammer",        "parent": 5,    "pivot": ( 0.000,  0.125,  0.075), "verts": hammer_v},
        {"name": "MuzzleFlash",   "parent": 5,    "pivot": ( 0.000,  0.118, -0.740), "verts": flash_v},
    ]


# ==============================================================================
# 3. 6-CLIP CHOREOGRAPHED HAND + REVOLVER ANIMATION EVALUATOR
# ==============================================================================
VIEWMODEL_DURATIONS = {
    "idle":            2.00,
    "fire":            0.34,
    "dry_fire":        0.32,
    "reload":          1.15,   # Arcade wave-clear cylinder reload
    "inspect_short_1": 0.85,   # Loop duration
    "inspect_short_2": 0.95,   # Loop duration
    "inspect_long":    2.50,   # Loop duration
}

# Inspect animations that should loop until interrupted by fire
LOOPING_INSPECT_STATES = {"inspect_short_1", "inspect_short_2", "inspect_long"}


def evaluate_revolver_pose(
    state: str,
    anim_time: float,
    nodes_spec,
    walk_time: float = 0.0,
    walk_speed_norm: float = 0.0,
    cylinder_base_angle: float = 0.0,
    aim_offset: tuple[float, float] = (0.0, 0.0),
):
    """
    Evaluates local position, Euler XYZ rotation (radians), and scale for all 10 viewmodel nodes,
    including full finger articulation (Thumb, TriggerFinger, and 3-finger GripFingers)!
    """
    key = state.lower()
    dur = VIEWMODEL_DURATIONS.get(key, 1.0)
    # Looping for inspect animations, clamping for others
    if key in LOOPING_INSPECT_STATES:
        t_norm = (anim_time % dur) / dur
    elif key == "idle":
        t_norm = (anim_time % dur) / dur
    else:
        t_norm = min(1.0, max(0.0, anim_time / dur))

    pose = {
        n["name"]: {
            "pos": list(n["pivot"]),
            "rot": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0],
        }
        for n in nodes_spec
    }

    pose["MuzzleFlash"]["scale"] = [0.0, 0.0, 0.0]
    pose["Cylinder"]["rot"][2] = cylinder_base_angle

    breath = math.sin(anim_time * math.pi)
    wb_x = math.cos(walk_time * 7.5) * 0.018 * walk_speed_norm
    wb_y = abs(math.sin(walk_time * 7.5)) * -0.022 * walk_speed_norm
    aim_x, aim_y = aim_offset
    aim_x = max(-1.0, min(1.0, float(aim_x)))
    aim_y = max(-1.0, min(1.0, float(aim_y)))
    pose["Forearm"]["pos"][0] += wb_x + aim_x * 0.11
    pose["Forearm"]["pos"][1] += 0.006 * breath + wb_y + aim_y * 0.075
    pose["Forearm"]["rot"] = [
        0.02 * breath + aim_y * 0.34,
        -0.015 * math.cos(anim_time * 1.5) - aim_x * 0.44,
        -0.03 * wb_x - aim_x * 0.14,
    ]

    # --------------------------------------------------------------------------
    # 1. IDLE (Ready Stance with subtle finger breathing flex)
    # --------------------------------------------------------------------------
    if key == "idle":
        s = math.sin(t_norm * 2.0 * math.pi)
        pose["HandPalm"]["rot"] = [0.02 * s, 0.0, 0.0]
        pose["Thumb"]["rot"] = [0.03 * s, 0.02 * s, 0.0]
        pose["GripFingers"]["rot"] = [0.0, 0.03 * s, 0.0]

    # --------------------------------------------------------------------------
    # 2. FIRE (Trigger Finger Squeezes, Grip Fingers Clamp, Muzzle Flash, 42° Recoil)
    # --------------------------------------------------------------------------
    elif key == "fire":
        if t_norm < 0.24:
            f_sc = 1.15 - (t_norm / 0.24) * 0.6
            pose["MuzzleFlash"]["scale"] = [f_sc, f_sc, f_sc]
            pose["MuzzleFlash"]["rot"][2] = t_norm * 18.0

        trig = math.sin(min(1.0, t_norm * 3.5) * math.pi)
        pose["TriggerFinger"]["rot"] = [-0.45 * trig, 0.25 * trig, 0.0]
        pose["GripFingers"]["rot"]   = [0.0, 0.16 * trig, 0.08 * trig]  # Clamp tight on recoil!
        pose["Thumb"]["rot"]         = [-0.15 * trig, -0.10 * trig, 0.0]

        if t_norm < 0.15:
            pose["Hammer"]["rot"][0] = -0.75 * (1.0 - t_norm / 0.15)
        else:
            pose["Hammer"]["rot"][0] = 0.0

        adv = min(1.0, t_norm / 0.25)
        pose["Cylinder"]["rot"][2] = cylinder_base_angle + adv * (math.pi / 3.0)

        if t_norm < 0.20:
            k = math.sin((t_norm / 0.20) * (math.pi * 0.5))
        else:
            p = (t_norm - 0.20) / 0.80
            k = math.cos(p * math.pi * 0.5) * math.exp(-2.2 * p)

        pose["Forearm"]["pos"][1] += 0.055 * k
        pose["Forearm"]["pos"][2] += 0.085 * k
        pose["Forearm"]["rot"][0] += 0.28 * k
        pose["HandPalm"]["rot"][0] = 0.48 * k
        pose["GunFrame"]["rot"][0] = 0.18 * k

    # --------------------------------------------------------------------------
    # 3. DRY_FIRE (Empty Click: Trigger Finger Squeezes, Hammer Cocks & Snaps, Thumb/Fingers Flinch)
    # --------------------------------------------------------------------------
    elif key == "dry_fire":
        trig = math.sin(t_norm * math.pi)
        pose["TriggerFinger"]["rot"] = [-0.55 * trig, 0.35 * trig, 0.0]
        pose["GripFingers"]["rot"]   = [0.0, 0.12 * trig, 0.0]

        if t_norm < 0.38:
            p = t_norm / 0.38
            pose["Hammer"]["rot"][0] = -0.82 * p
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + p * (math.pi / 3.0)
        elif t_norm < 0.55:
            p = (t_norm - 0.38) / 0.17
            pose["Hammer"]["rot"][0] = -0.82 * (1.0 - p)
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + (math.pi / 3.0)
        else:
            pose["Hammer"]["rot"][0] = 0.0
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + (math.pi / 3.0)

        if t_norm >= 0.36:
            p = (t_norm - 0.36) / 0.64
            jolt = math.sin(p * math.pi * 2.0) * math.exp(-3.5 * p)
            cant = math.sin(p * math.pi)
            pose["Forearm"]["pos"][2] += 0.018 * jolt
            pose["HandPalm"]["rot"] = [-0.14 * jolt, 0.08 * cant, 0.16 * cant]
            pose["Thumb"]["rot"]    = [0.22 * cant, -0.18 * cant, 0.0]

    # --------------------------------------------------------------------------
    # 4. INSPECT_SHORT_1 (0.85s — "Ocelot 720° Trigger-Guard Spin" with Finger Release & Catch!)
    # --------------------------------------------------------------------------
    elif key == "inspect_short_1":
        s_env = math.sin(t_norm * math.pi)
        smooth = 0.5 - 0.5 * math.cos(t_norm * math.pi)
        spin_angle = smooth * (4.0 * math.pi)

        # Hand rises to center screen; GripFingers & Thumb flare open so the handle clears the palm!
        pose["Forearm"]["pos"][0] -= 0.07 * s_env
        pose["Forearm"]["pos"][1] += 0.06 * s_env
        pose["HandPalm"]["rot"] = [0.15 * s_env, 0.28 * s_env, -0.18 * s_env]

        # Middle/Ring/Pinky fingers uncurl (-Y rotation) and Thumb abducts outward (-Z/+Y) while spinning
        finger_open = math.sin(min(1.0, t_norm / 0.85) * math.pi)
        pose["GripFingers"]["rot"]   = [0.15 * finger_open, -0.95 * finger_open, -0.35 * finger_open]
        pose["Thumb"]["rot"]         = [-0.35 * finger_open, -0.55 * finger_open,  0.40 * finger_open]
        # Index finger straightens slightly inside the trigger guard to act as the spin axle
        pose["TriggerFinger"]["rot"] = [0.22 * s_env, -0.18 * s_env, 0.0]

        pose["GunFrame"]["rot"] = [spin_angle, 0.16 * math.sin(t_norm * 2.0 * math.pi), 0.10 * s_env]
        pose["Cylinder"]["rot"][2] = cylinder_base_angle + smooth * (2.0 * math.pi)

        # Crisp finger-clamp catch in final 16% of clip
        if t_norm > 0.84:
            c_p = (t_norm - 0.84) / 0.16
            catch_jolt = math.sin(c_p * math.pi)
            pose["HandPalm"]["rot"][0] -= 0.18 * catch_jolt
            pose["GripFingers"]["rot"][1] = 0.18 * catch_jolt

    # --------------------------------------------------------------------------
    # 5. INSPECT_SHORT_2 (0.95s — "Coin-Toss Aerial Flip" with Open-Palm Toss & Thumb Hammer Check!)
    # --------------------------------------------------------------------------
    elif key == "inspect_short_2":
        if t_norm < 0.22:
            p = t_norm / 0.22
            dip = math.sin(p * math.pi)
            pose["Forearm"]["pos"][1] -= 0.04 * dip
            pose["HandPalm"]["rot"][0] = -0.25 * dip
            # Fingers tighten before flicking open
            pose["GripFingers"]["rot"][1] = 0.15 * dip
        elif t_norm < 0.78:
            p = (t_norm - 0.22) / 0.56
            arc = math.sin(p * math.pi)
            smooth = 0.5 - 0.5 * math.cos(p * math.pi)

            pose["Forearm"]["pos"][0] -= 0.06 * arc
            pose["Forearm"]["pos"][1] += 0.04 * arc
            pose["HandPalm"]["rot"] = [0.22 * arc, 0.20 * arc, -0.15 * arc]

            # All 5 fingers open wide while the revolver flips in mid-air above the palm!
            pose["GripFingers"]["rot"]   = [0.20 * arc, -1.05 * arc, -0.30 * arc]
            pose["TriggerFinger"]["rot"] = [0.30 * arc, -0.45 * arc,  0.0]
            pose["Thumb"]["rot"]         = [-0.40 * arc, -0.50 * arc, 0.45 * arc]

            pose["GunFrame"]["pos"][1] = 0.055 + 0.16 * arc
            pose["GunFrame"]["pos"][2] = -0.165 - 0.06 * arc
            pose["GunFrame"]["rot"] = [smooth * 2.0 * math.pi, 0.35 * arc, smooth * 2.0 * math.pi]
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + p * 4.0 * math.pi
        else:
            p = (t_norm - 0.78) / 0.22
            impact = math.sin(p * math.pi)
            pose["Forearm"]["pos"][1] -= 0.035 * impact
            pose["HandPalm"]["rot"][0] = -0.22 * impact
            # Fingers slam shut around grip while Thumb reaches up and checks the hammer!
            pose["GripFingers"]["rot"][1] = 0.20 * impact
            pose["Thumb"]["rot"]          = [0.35 * impact, 0.25 * impact, -0.20 * impact]
            pose["Hammer"]["rot"][0]      = -0.50 * impact

    # --------------------------------------------------------------------------
    # 6. INSPECT_LONG (2.50s — "Roulette Cylinder Whip & Tornado Flourish" with Full Hand Choreography!)
    # --------------------------------------------------------------------------
    elif key == "inspect_long":
        if t_norm < 0.28:
            p = t_norm / 0.28
            e = 0.5 - 0.5 * math.cos(p * math.pi)
            pose["Forearm"]["pos"][0] -= 0.11 * e
            pose["Forearm"]["pos"][1] += 0.07 * e
            pose["HandPalm"]["rot"] = [0.20 * e, 0.58 * e, -0.35 * e]
            # Thumb pushes the cylinder release latch forward, then CraneYoke swings out 95°!
            latch_push = math.sin(min(1.0, p * 2.0) * math.pi)
            pose["Thumb"]["rot"] = [0.28 * latch_push, 0.22 * latch_push, -0.25 * e]
            pose["CraneYoke"]["rot"][2] = 1.65 * e
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + e * 1.5

        elif t_norm < 0.54:
            p = (t_norm - 0.28) / 0.26
            sway = math.sin(p * math.pi * 2.0)
            pose["Forearm"]["pos"][0] -= 0.11
            pose["Forearm"]["pos"][1] += 0.07 + 0.02 * sway
            pose["HandPalm"]["rot"] = [0.20 + 0.12 * sway, 0.58 - 0.15 * sway, -0.35 + 0.10 * sway]
            # Thumb flicks the open cylinder to start its high-speed 4-turn roulette spin!
            flick = math.sin(min(1.0, p * 3.0) * math.pi)
            pose["Thumb"]["rot"]       = [0.45 * flick, -0.35 * flick, 0.30 * flick]
            pose["GripFingers"]["rot"] = [0.0, -0.22 * abs(sway), 0.0]
            pose["CraneYoke"]["rot"][2] = 1.65
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + 1.5 + (p * 8.0 * math.pi)

        elif t_norm < 0.68:
            p = (t_norm - 0.54) / 0.14
            whip = math.sin(p * math.pi)
            close = 1.0 - (0.5 - 0.5 * math.cos(p * math.pi))
            pose["Forearm"]["pos"][0] -= 0.11 * close - 0.05 * whip
            pose["Forearm"]["pos"][1] += 0.07 * close
            pose["HandPalm"]["rot"] = [0.20 * close, 0.58 * close - 0.45 * whip, -0.35 * close + 0.55 * whip]
            # Fingers clamp tight to snap-whip the cylinder crane shut
            pose["GripFingers"]["rot"][1] = 0.22 * whip
            pose["CraneYoke"]["rot"][2] = 1.65 * (1.0 - min(1.0, p * 1.35))
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + (1.0 - close) * math.pi

        else:
            p = (t_norm - 0.68) / 0.32
            env = math.sin(p * math.pi)
            smooth = 0.5 - 0.5 * math.cos(p * math.pi)
            pose["Forearm"]["pos"][0] -= 0.08 * env
            pose["Forearm"]["pos"][1] += 0.08 * env
            pose["HandPalm"]["rot"] = [0.30 * env, 0.25 * env, -0.20 * env]
            # Fingers & Thumb flare wide open for the final 720° Tornado Spin around the index finger, then clamp shut!
            pose["GripFingers"]["rot"]   = [0.20 * env, -0.95 * env, -0.30 * env]
            pose["Thumb"]["rot"]         = [-0.35 * env, -0.55 * env, 0.40 * env]
            pose["TriggerFinger"]["rot"] = [0.25 * env, -0.20 * env, 0.0]
            pose["GunFrame"]["rot"] = [
                smooth * 4.0 * math.pi,
                math.sin(p * math.pi * 2.0) * 0.65,
                0.25 * env,
            ]
            pose["Hammer"]["rot"][0] = -0.50 * env

    # --------------------------------------------------------------------------
    # 7. RELOAD (1.15s — Fast Tactical Cylinder Swing-Out, Dump, Load & Whip Shut)
    # --------------------------------------------------------------------------
    elif key == "reload":
        if t_norm < 0.22:
            p = t_norm / 0.22
            e = 0.5 - 0.5 * math.cos(p * math.pi)
            pose["Forearm"]["pos"][0] -= 0.09 * e
            pose["Forearm"]["pos"][1] += 0.04 * e
            pose["HandPalm"]["rot"] = [0.22 * e, 0.52 * e, -0.40 * e]
            latch = math.sin(min(1.0, p * 2.0) * math.pi)
            pose["Thumb"]["rot"] = [0.30 * latch, 0.24 * latch, -0.22 * e]
            pose["CraneYoke"]["rot"][2] = 1.62 * e
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + e * 1.2
        elif t_norm < 0.62:
            p = (t_norm - 0.22) / 0.40
            dip = math.sin(p * math.pi)
            pose["Forearm"]["pos"][0] -= 0.09
            pose["Forearm"]["pos"][1] += 0.04 - 0.10 * dip
            pose["HandPalm"]["rot"] = [0.22 - 0.42 * dip, 0.52, -0.40 - 0.18 * dip]
            pose["Thumb"]["rot"] = [0.18 * dip, -0.20 * dip, 0.15 * dip]
            pose["CraneYoke"]["rot"][2] = 1.62
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + 1.2 + p * 4.0 * math.pi
        elif t_norm < 0.84:
            p = (t_norm - 0.62) / 0.22
            whip = math.sin(p * math.pi)
            close = 1.0 - (0.5 - 0.5 * math.cos(p * math.pi))
            pose["Forearm"]["pos"][0] -= 0.09 * close - 0.04 * whip
            pose["Forearm"]["pos"][1] += 0.04 * close
            pose["HandPalm"]["rot"] = [0.22 * close, 0.52 * close - 0.42 * whip, -0.40 * close + 0.52 * whip]
            pose["GripFingers"]["rot"][1] = 0.22 * whip
            pose["CraneYoke"]["rot"][2] = 1.62 * (1.0 - min(1.0, p * 1.35))
            pose["Cylinder"]["rot"][2] = cylinder_base_angle + (1.0 - close) * math.pi
        else:
            p = (t_norm - 0.84) / 0.16
            settle = math.sin(p * math.pi)
            pose["HandPalm"]["rot"][0] = -0.10 * settle
            pose["GripFingers"]["rot"][1] = 0.12 * settle

    return pose


# ==============================================================================
# 4. PYOPENGL VIEWMODEL RENDERER (DEPTH-CLEARED OVERLAY + EMISSIVE SIGHTS/FLASH)
# ==============================================================================
VIEWMODEL_VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aTexCoord;

uniform mat4 uModel;
uniform mat4 uProj;

out vec3 vNormal;
out vec2 vTexCoord;

void main() {
    vec4 viewPos = uModel * vec4(aPos, 1.0);
    vNormal = mat3(transpose(inverse(uModel))) * aNormal;
    vTexCoord = aTexCoord;
    gl_Position = uProj * viewPos;
}
"""

VIEWMODEL_FRAGMENT_SHADER = """
#version 330 core
in vec3 vNormal;
in vec2 vTexCoord;

uniform sampler2D uTexture;
uniform vec3 uLightDir;
uniform float uEmissiveBoost;

out vec4 FragColor;

void main() {
    vec4 texColor = texture(uTexture, vTexCoord);
    vec3 norm = normalize(vNormal);
    vec3 lightDir = normalize(uLightDir);

    bool isEmissive = (vTexCoord.x > 0.50 && vTexCoord.y < 0.50);

    float lighting;
    if (isEmissive) {
        lighting = 1.40 * uEmissiveBoost;
    } else {
        float diff = max(dot(norm, lightDir), 0.0);
        float quantizedDiff = floor(diff * 4.0) / 4.0;
        lighting = 0.42 + 0.68 * quantizedDiff;
    }

    FragColor = vec4(texColor.rgb * lighting, texColor.a);
}
"""


class RevolverViewModel3D:
    """
    Complete First-Person 3D Revolver & 5-Finger Articulated Hand Viewmodel controller + OpenGL renderer.
    """
    def __init__(self):
        self.shader = shaders.compileProgram(
            shaders.compileShader(VIEWMODEL_VERTEX_SHADER, GL_VERTEX_SHADER),
            shaders.compileShader(VIEWMODEL_FRAGMENT_SHADER, GL_FRAGMENT_SHADER),
        )
        self.u_model = glGetUniformLocation(self.shader, "uModel")
        self.u_proj = glGetUniformLocation(self.shader, "uProj")
        self.u_light = glGetUniformLocation(self.shader, "uLightDir")
        self.u_emissive = glGetUniformLocation(self.shader, "uEmissiveBoost")
        self.u_tex = glGetUniformLocation(self.shader, "uTexture")

        tex_rgba = generate_revolver_texture_rgba()
        self.texture_id = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self.texture_id)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 64, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, tex_rgba.tobytes())

        self.nodes = build_revolver_hierarchy_specs()
        stride = 8 * 4
        for node in self.nodes:
            verts = node["verts"]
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

            node["vao"] = vao
            node["vbo"] = vbo
            node["vertex_count"] = len(verts)

        glBindVertexArray(0)
        glBindTexture(GL_TEXTURE_2D, 0)

        self.state = "idle"
        self.anim_time = 0.0
        self.walk_time = 0.0
        self.walk_speed_norm = 0.0
        self.cylinder_angle = 0.0
        self._inspect_cycle_idx = 0
        self.reload_just_finished = False

    def trigger_fire(self, has_ammo: bool = True):
        # Fire interrupts any inspect animation
        self.state = "fire" if has_ammo else "dry_fire"
        self.anim_time = 0.0

    def trigger_reload(self):
        self.state = "reload"
        self.anim_time = 0.0
        self.reload_just_finished = False

    def trigger_inspect(self, which: str = "cycle"):
        # Allow cycling between inspect animations, but block during early fire/dry_fire
        if self.state in ("fire", "dry_fire") and self.anim_time < 0.22:
            return
        
        # Define the inspect cycle order
        inspect_states = ["inspect_short_1", "inspect_short_2", "inspect_long"]
        
        if which == "short_1":
            self.state = "inspect_short_1"
        elif which == "short_2":
            self.state = "inspect_short_2"
        elif which == "long":
            self.state = "inspect_long"
        else:
            # Cycle to next inspect animation based on current state
            if self.state in inspect_states:
                current_idx = inspect_states.index(self.state)
                next_idx = (current_idx + 1) % len(inspect_states)
                self.state = inspect_states[next_idx]
            else:
                # Not in an inspect state, start with first
                self.state = inspect_states[0]
        self.anim_time = 0.0

    def update(self, dt: float, player_move_speed: float = 0.0, max_move_speed: float = 8.0):
        self.anim_time += dt
        self.walk_speed_norm = min(1.5, max(0.0, player_move_speed / max(0.1, max_move_speed)))
        if self.walk_speed_norm > 0.05:
            self.walk_time += dt * (0.7 + 0.6 * self.walk_speed_norm)

        # Safety: ensure MuzzleFlash is hidden when not firing
        if self.state not in ("fire", "dry_fire"):
            pass  # evaluate_revolver_pose handles this, but explicit is safer

        # Inspect animations loop until interrupted by fire
        if self.state in LOOPING_INSPECT_STATES:
            # Keep looping - anim_time wraps in evaluate_revolver_pose
            pass
        elif self.state != "idle":
            dur = VIEWMODEL_DURATIONS.get(self.state, 1.0)
            if self.anim_time >= dur:
                if self.state in ("fire", "dry_fire"):
                    self.cylinder_angle = (self.cylinder_angle + math.pi / 3.0) % (2.0 * math.pi)
                elif self.state == "reload":
                    self.cylinder_angle = 0.0
                    self.reload_just_finished = True
                self.state = "idle"
                self.anim_time = 0.0

    def draw(
        self,
        proj_matrix: glm.mat4,
        clear_depth_buffer: bool = True,
        aim_offset: tuple[float, float] = (0.0, 0.0),
    ):
        if clear_depth_buffer:
            glClear(GL_DEPTH_BUFFER_BIT)

        pose = evaluate_revolver_pose(
            state=self.state,
            anim_time=self.anim_time,
            nodes_spec=self.nodes,
            walk_time=self.walk_time,
            walk_speed_norm=self.walk_speed_norm,
            cylinder_base_angle=self.cylinder_angle,
            aim_offset=aim_offset,
        )

        world_mats = [None] * len(self.nodes)
        for i, node in enumerate(self.nodes):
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
            world_mats[i] = local_m if parent_idx is None else (world_mats[parent_idx] * local_m)

        glUseProgram(self.shader)
        glUniformMatrix4fv(self.u_proj, 1, GL_FALSE, glm.value_ptr(proj_matrix))
        glUniform3f(self.u_light, 0.35, 0.80, 0.50)

        emissive_boost = 1.65 if (self.state == "fire" and self.anim_time < 0.09) else 1.15
        glUniform1f(self.u_emissive, emissive_boost)

        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self.texture_id)
        glUniform1i(self.u_tex, 0)

        for i, node in enumerate(self.nodes):
            if node["name"] == "MuzzleFlash" and pose["MuzzleFlash"]["scale"][0] <= 0.001:
                continue
            glUniformMatrix4fv(self.u_model, 1, GL_FALSE, glm.value_ptr(world_mats[i]))
            glBindVertexArray(node["vao"])
            glDrawArrays(GL_TRIANGLES, 0, node["vertex_count"])

        glBindVertexArray(0)
        glUseProgram(0)