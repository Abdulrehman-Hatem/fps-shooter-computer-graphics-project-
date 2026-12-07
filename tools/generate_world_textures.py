"""Generate stylized Direction-A ('Brutalist Blood-Chrome') 256x256 world textures."""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
WORLD_TEXTURES = ROOT / "assets" / "textures" / "world"
SIZE = 256

MATERIALS = {
    0: ("concrete", 1.8, 0.0),
    1: ("metal", 1.4, 0.0),
    2: ("hazard", 1.0, 0.0),
    3: ("floor_tile", 1.0, 0.0),
    4: ("ceiling", 1.4, 0.0),
    5: ("rust", 1.2, 0.0),
    6: ("bone_trim", 1.0, 0.0),
    7: ("ember", 0.8, 0.85),
}


def periodic_noise(seed: int, size: int = SIZE) -> np.ndarray:
    """Make deterministic tileable noise from integer-frequency periodic waves."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    result = np.zeros((size, size), dtype=np.float32)
    total_weight = 0.0
    for octave, weight in ((1, 0.42), (2, 0.24), (4, 0.16), (8, 0.11), (16, 0.07)):
        phase_x, phase_y = rng.uniform(0.0, math.tau, size=2)
        wave_x = np.sin(math.tau * octave * x / size + phase_x)
        wave_y = np.cos(math.tau * octave * y / size + phase_y)
        cross = np.sin(
            math.tau * octave * (x + y) / size + phase_x - phase_y
        )
        result += weight * (wave_x * wave_y + 0.45 * cross)
        total_weight += weight * 1.45
    return result / total_weight


def build_height_maps() -> dict[str, np.ndarray]:
    noise = {name: periodic_noise(seed) for seed, name in enumerate(
        ("concrete", "metal", "hazard", "floor_tile",
         "ceiling", "rust", "bone_trim", "ember"),
        start=17,
    )}
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    cell64_x, cell64_y = x % 64, y % 64
    cell128_x, cell128_y = x % 128, y % 128
    seam64 = np.minimum.reduce((cell64_x, 63 - cell64_x, cell64_y, 63 - cell64_y))
    seam128 = np.minimum.reduce((cell128_x, 127 - cell128_x, cell128_y, 127 - cell128_y))
    chevron = (((x + y) % 64) < 32)
    rib_x = (x % 16 < 3)

    # Tie-rod holes on brutalist concrete panels
    hole_dx = np.minimum(np.abs(cell128_x - 16), np.abs(cell128_x - 112))
    hole_dy = np.minimum(np.abs(cell128_y - 16), np.abs(cell128_y - 112))
    tie_hole = (hole_dx ** 2 + hole_dy ** 2) < 18

    return {
        "concrete": np.clip(
            0.56 + noise["concrete"] * 0.12
            - (seam128 < 3) * 0.35
            - tie_hole * 0.42,
            0.0, 1.0,
        ),
        "metal": np.clip(
            0.54 + noise["metal"] * 0.04
            + (x % 32 < 4) * 0.16
            - (seam64 < 3) * 0.32,
            0.0, 1.0,
        ),
        "hazard": np.clip(
            np.where(chevron, 0.72, 0.22) + noise["hazard"] * 0.06
            - (seam64 < 2) * 0.25,
            0.0, 1.0,
        ),
        "floor_tile": np.clip(
            0.55 + noise["floor_tile"] * 0.08
            - (seam64 < 4) * 0.38
            - ((cell64_x + cell64_y < 14) | (cell64_x + cell64_y > 112)) * 0.24,
            0.0, 1.0,
        ),
        "ceiling": np.clip(
            0.46 + noise["ceiling"] * 0.06
            - (seam64 < 5) * 0.30
            - ((cell64_y % 8 < 2) & (seam64 > 10)) * 0.22,
            0.0, 1.0,
        ),
        "rust": np.clip(
            0.45 + noise["rust"] * 0.18 - (seam128 < 2) * 0.28,
            0.0, 1.0,
        ),
        "bone_trim": np.clip(
            0.66 + noise["bone_trim"] * 0.07
            - rib_x * 0.28
            - (y % 64 < 4) * 0.32,
            0.0, 1.0,
        ),
        "ember": np.clip(
            0.52 + noise["ember"] * 0.20,
            0.0, 1.0,
        ),
    }


def material_color(name: str, height: np.ndarray) -> np.ndarray:
    noise = periodic_noise(sum(name.encode("ascii")) + 131)
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    cell64_x, cell64_y = x % 64, y % 64
    cell128_x, cell128_y = x % 128, y % 128

    if name == "concrete":
        # High-contrast brutalist concrete panels with dark ink seams and form-tie pits
        seam = (cell128_x < 3) | (cell128_x > 124) | (cell128_y < 3) | (cell128_y > 124)
        bevel = (cell128_x == 3) | (cell128_y == 3)
        hole_dx = np.minimum(np.abs(cell128_x - 16), np.abs(cell128_x - 112))
        hole_dy = np.minimum(np.abs(cell128_y - 16), np.abs(cell128_y - 112))
        tie_hole = (hole_dx ** 2 + hole_dy ** 2) < 18
        plank_grain = np.sin(y * math.tau / 16.0) * 6.0
        base = 112.0 + height * 58.0 + noise * 22.0 + plank_grain
        rgb = np.stack((base - 2.0, base - 3.0, base - 6.0), axis=-1)
        rgb[bevel] += 28.0
        rgb[seam] = [24.0, 22.0, 26.0]
        rgb[tie_hole] = [20.0, 18.0, 22.0]

    elif name == "metal":
        # Dark gunmetal armor plates with bright specular bevels and rivets
        seam = (cell64_x < 3) | (cell64_y < 3)
        highlight = (cell64_x == 3) | (cell64_y == 3)
        rib = (x % 32 >= 14) & (x % 32 <= 17) & (~seam)
        rx = np.minimum(np.abs(cell64_x - 8), np.abs(cell64_x - 56))
        ry = np.minimum(np.abs(cell64_y - 8), np.abs(cell64_y - 56))
        rivet = (rx ** 2 + ry ** 2) <= 6
        base = 76.0 + height * 68.0 + noise * 14.0
        rgb = np.stack((base - 4.0, base, base + 8.0), axis=-1)
        rgb[rib] *= 0.68
        rgb[highlight] += 42.0
        rgb[rivet] = [175.0, 182.0, 195.0]
        rgb[seam] = [18.0, 20.0, 25.0]

    elif name == "hazard":
        # Bold industrial black & blood-crimson/amber warning chevrons
        chevron = (((x + y) % 64) < 32)
        border = np.isin((x + y) % 64, (0, 1, 31, 32))
        seam = (cell64_x < 2) | (cell64_y < 2)
        hi_r = 215.0 + noise * 20.0
        hi_g = 46.0 + noise * 10.0
        hi_b = 28.0 + noise * 8.0
        lo = 26.0 + noise * 8.0
        r = np.where(chevron, hi_r, lo)
        g = np.where(chevron, hi_g, lo * 0.9)
        b = np.where(chevron, hi_b, lo)
        rgb = np.stack((r, g, b), axis=-1)
        rgb[border] = [245.0, 165.0, 55.0]
        rgb[seam] = [14.0, 12.0, 15.0]

    elif name == "floor_tile":
        # Octagonal industrial catacomb deck grating with recessed dark channels
        seam = (cell64_x < 4) | (cell64_y < 4)
        corner_cut = (cell64_x + cell64_y < 14) | ((63 - cell64_x) + cell64_y < 14) | (cell64_x + (63 - cell64_y) < 14) | ((63 - cell64_x) + (63 - cell64_y) < 14)
        bevel = (cell64_x == 4) | (cell64_y == 4)
        grate_dots = ((cell64_x % 8 < 3) & (cell64_y % 8 < 3) & (cell64_x > 14) & (cell64_x < 50) & (cell64_y > 14) & (cell64_y < 50))
        checker = ((x // 64 + y // 64) % 2) * 14.0
        base = 98.0 + height * 62.0 + noise * 15.0 + checker
        rgb = np.stack((base, base * 0.97, base * 0.92), axis=-1)
        rgb[bevel] += 32.0
        rgb[grate_dots] *= 0.45
        rgb[seam | corner_cut] = [20.0, 19.0, 23.0]

    elif name == "ceiling":
        # Dark coffered brutalist ceiling with recessed industrial vents
        seam = (cell64_x < 4) | (cell64_y < 4)
        coffer = (cell64_x >= 12) & (cell64_x <= 52) & (cell64_y >= 12) & (cell64_y <= 52)
        louver = coffer & (cell64_y % 6 < 3)
        base = 54.0 + height * 46.0 + noise * 10.0
        rgb = np.stack((base * 0.90, base * 0.96, base * 1.05), axis=-1)
        rgb[coffer] *= 0.72
        rgb[louver] = [14.0, 16.0, 22.0]
        rgb[seam] = [16.0, 18.0, 24.0]

    elif name == "rust":
        # Blood-stained oxidized iron and flesh-corroded industrial plates
        seam = (cell128_x < 3) | (cell128_y < 3)
        patch = (noise > 0.12)
        deep_corr = (noise < -0.28)
        base = 78.0 + height * 72.0 + noise * 24.0
        r = base + 58.0 + patch * 35.0
        g = base * 0.52 - patch * 12.0
        b = base * 0.38 - patch * 14.0
        rgb = np.stack((r, g, b), axis=-1)
        rgb[deep_corr] = [42.0, 14.0, 14.0]
        rgb[seam] = [22.0, 10.0, 10.0]

    elif name == "bone_trim":
        # Carved ivory ossuary pillars & fluted gothic-industrial trim
        flute = (x % 16 < 3)
        flute_hi = (x % 16 == 3)
        band = (y % 64 < 5) | (y % 64 > 59)
        base = 152.0 + height * 58.0 + noise * 15.0
        rgb = np.stack((base, base * 0.92, base * 0.76), axis=-1)
        rgb[flute_hi] += 34.0
        rgb[flute] = [44.0, 36.0, 30.0]
        rgb[band] = [62.0, 48.0, 38.0]

    else:  # "ember"
        # Glowing plasma/hellfire rune conduits embedded in black obsidian plate
        conduit_x = (cell64_x >= 27) & (cell64_x <= 36)
        conduit_y = (cell64_y >= 27) & (cell64_y <= 36)
        diag_vein = np.abs((cell64_x - 32) - (cell64_y - 32)) < 3
        core = ((cell64_x - 32) ** 2 + (cell64_y - 32) ** 2) < 110
        lava_wave = np.maximum(0.0, np.sin((x + 2 * y) * math.tau / 32.0 + noise * 3.0))
        is_glow = conduit_x | conduit_y | diag_vein | core | (lava_wave > 0.68)

        dark_plate = 28.0 + height * 32.0
        rgb = np.stack((dark_plate * 1.2, dark_plate * 0.7, dark_plate * 0.75), axis=-1)
        pulse = np.clip(185.0 + height * 70.0 + noise * 35.0, 120.0, 255.0)
        glow_rgb = np.stack((pulse, pulse * 0.36, pulse * 0.08), axis=-1)
        rgb = np.where(is_glow[..., None], glow_rgb, rgb)
        rgb[core] = [255.0, 195.0, 65.0]

    return np.clip(rgb, 0.0, 255.0).astype(np.uint8)


def normal_map(height: np.ndarray) -> np.ndarray:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    x = -dx * 4.2
    y = dy * 4.2
    z = np.ones_like(height)
    length = np.sqrt(x * x + y * y + z * z)
    rgb = np.stack((x / length, y / length, z / length), axis=-1)
    rgb = ((rgb + 1.0) * 127.5).clip(0, 255).astype(np.uint8)
    alpha = np.full((SIZE, SIZE, 1), 255, dtype=np.uint8)
    return np.concatenate((rgb, alpha), axis=-1)


def save_map(filename: str, pixels: np.ndarray) -> None:
    Image.fromarray(pixels, "RGBA").save(WORLD_TEXTURES / filename)


def generate() -> None:
    WORLD_TEXTURES.mkdir(parents=True, exist_ok=True)
    heights = build_height_maps()
    roughness = {
        "concrete": 210,
        "metal": 78,
        "hazard": 145,
        "floor_tile": 160,
        "ceiling": 135,
        "rust": 225,
        "bone_trim": 168,
        "ember": 88,
    }
    manifest = {"materials": {}}
    for material_id, (name, tile_size, emission) in MATERIALS.items():
        height = np.clip(heights[name], 0.0, 1.0)
        albedo = material_color(name, height)
        rgba = np.concatenate(
            (albedo, np.full((SIZE, SIZE, 1), 255, dtype=np.uint8)),
            axis=-1,
        )
        save_map(f"{name}_albedo.png", rgba)
        save_map(f"{name}_normal.png", normal_map(height))
        rough = np.clip(
            roughness[name] + periodic_noise(material_id + 157) * 22.0,
            0,
            255,
        ).astype(np.uint8)
        rough_rgba = np.repeat(rough[..., None], 3, axis=-1)
        save_map(
            f"{name}_roughness.png",
            np.concatenate(
                (rough_rgba, np.full((SIZE, SIZE, 1), 255, dtype=np.uint8)),
                axis=-1,
            ),
        )
        manifest["materials"][str(material_id)] = {
            "name": name,
            "albedo": f"{name}_albedo.png",
            "normal": f"{name}_normal.png",
            "roughness": f"{name}_roughness.png",
            "tile_size_meters": tile_size,
            "emission": emission,
        }
    (WORLD_TEXTURES / "materials.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    generate()
