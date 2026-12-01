"""Generate seamless starter textures for the shared world material library."""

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
    7: ("ember", 0.8, 0.75),
}


def periodic_noise(seed: int, size: int = SIZE) -> np.ndarray:
    """Make deterministic noise from integer-frequency periodic waves."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    result = np.zeros((size, size), dtype=np.float32)
    total_weight = 0.0
    for octave, weight in ((1, 0.48), (2, 0.25), (4, 0.14), (8, 0.08), (16, 0.05)):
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
        start=7,
    )}
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    cell_x = x % 64
    cell_y = y % 64
    seam = np.minimum.reduce((cell_x, 63 - cell_x, cell_y, 63 - cell_y))
    diagonal = ((x + y) % 64) < 31
    return {
        "concrete": 0.52 + noise["concrete"] * 0.10,
        "metal": 0.50 + noise["metal"] * 0.035
        + np.sin(y * math.tau / 5.0) * 0.018,
        "hazard": np.where(diagonal, 0.20, 0.68) + noise["hazard"] * 0.05,
        "floor_tile": 0.48 + noise["floor_tile"] * 0.08
        - (seam < 3) * 0.22,
        "ceiling": 0.42 + noise["ceiling"] * 0.07 - (seam < 3) * 0.14,
        "rust": 0.42 + noise["rust"] * 0.12,
        "bone_trim": 0.65 + noise["bone_trim"] * 0.06,
        "ember": 0.48 + noise["ember"] * 0.16,
    }


def material_color(name: str, height: np.ndarray) -> np.ndarray:
    noise = periodic_noise(sum(name.encode("ascii")) + 91)
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    if name == "concrete":
        base = 125.0 + height * 48.0 + noise * 18.0
        pits = (noise < -0.62) * 30.0
        rgb = np.stack((base - 3, base - 2, base - 4), axis=-1) - pits[..., None]
    elif name == "metal":
        brushing = np.sin(y * math.tau / 3.5) * 7.0
        panel_edge = ((x % 128 < 2) | (y % 128 < 2)) * 20.0
        rivets = ((x % 64 - 7) ** 2 + (y % 64 - 7) ** 2 < 7) * 35.0
        base = 88.0 + height * 70.0 + noise * 12.0 + brushing
        rgb = np.stack((base - 2, base, base + 3), axis=-1)
        rgb -= panel_edge[..., None]
        rgb += rivets[..., None]
    elif name == "hazard":
        stripe = ((x + y) % 64) < 31
        base = np.where(stripe, 155.0, 38.0) + noise * 12.0
        rgb = np.stack((base, base * 0.82, base * 0.74), axis=-1)
    elif name == "floor_tile":
        tile_shade = ((x // 64 + y // 64) % 2) * 8.0
        base = 105.0 + height * 65.0 + noise * 14.0 + tile_shade
        base -= ((x % 64 < 3) | (y % 64 < 3)) * 38.0
        rgb = np.stack((base, base * 0.99, base * 0.96), axis=-1)
    elif name == "ceiling":
        panel = ((x // 64 + y // 64) % 2) * 12.0
        base = 57.0 + height * 45.0 + noise * 10.0 + panel
        base -= ((x % 64 < 2) | (y % 64 < 2)) * 25.0
        rgb = np.stack((base * 0.93, base * 0.98, base), axis=-1)
    elif name == "rust":
        base = 83.0 + height * 78.0 + noise * 20.0
        rgb = np.stack((base + 45.0, base * 0.62, base * 0.47), axis=-1)
    elif name == "bone_trim":
        base = 150.0 + height * 55.0 + noise * 12.0
        rgb = np.stack((base, base * 0.94, base * 0.81), axis=-1)
    else:
        crack = np.maximum(0.0, np.sin((x + 2 * y) * math.tau / 48.0))
        glow = np.clip(90.0 + height * 110.0 + crack * 45.0, 0.0, 255.0)
        rgb = np.stack((glow, glow * 0.34, glow * 0.07), axis=-1)
    return np.clip(rgb, 0.0, 255.0).astype(np.uint8)


def normal_map(height: np.ndarray) -> np.ndarray:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    x = -dx * 3.0
    y = dy * 3.0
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
        "concrete": 218,
        "metal": 92,
        "hazard": 168,
        "floor_tile": 184,
        "ceiling": 142,
        "rust": 232,
        "bone_trim": 178,
        "ember": 110,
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
            roughness[name] + periodic_noise(material_id + 157) * 18.0,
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
