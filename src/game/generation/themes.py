"""Code-authored visual and gameplay identities for generated floors."""

from __future__ import annotations

import random

from src.game.world.level_layout import Theme, VisualStyle


THEMES: tuple[Theme, ...] = (
    Theme(
        theme_id="cinder-foundry",
        name="Cinder Foundry",
        style=VisualStyle(
            name="Cinder Foundry",
            fog_color=(0.105, 0.055, 0.030),
            fog_density=0.029,
            ambient_color=(0.15, 0.105, 0.070),
            light_color=(0.95, 0.66, 0.38),
            light_direction=(-0.5, 1.0, 0.35),
            clear_color=(0.040, 0.020, 0.012),
            texture_set="floor1",
        ),
        wall_materials=(0, 1),
        floor_materials=(3, 0),
        ceiling_materials=(4, 1),
        accent_materials=(2, 6),
        archetypes=(
            "cross_arena",
            "crate_yard",
            "pillar_hall",
            "split_level",
        ),
        enemy_weights={"melee": 0.58, "ranged": 0.27, "exploder": 0.15},
        light_props=(
            "portable_tripod_worklight",
            "industrial_flood_bar",
            "caged_ceiling_pendant",
        ),
        clutter_props=(
            "rusted_ammo_crate",
            "corroded_pipe_cluster",
            "barbed_iron_barricade",
        ),
        modifier="open_cover",
        intro_line="The furnaces are cold. The workers are not.",
    ),
    Theme(
        theme_id="drowned-works",
        name="Drowned Works",
        style=VisualStyle(
            name="Drowned Works",
            fog_color=(0.025, 0.105, 0.125),
            fog_density=0.038,
            ambient_color=(0.055, 0.135, 0.155),
            light_color=(0.38, 0.78, 0.88),
            light_direction=(0.35, 1.0, -0.55),
            clear_color=(0.010, 0.035, 0.045),
            texture_set="floor2",
        ),
        wall_materials=(1, 4),
        floor_materials=(0, 3),
        ceiling_materials=(4, 1),
        accent_materials=(6, 5),
        archetypes=(
            "cross_arena",
            "pit_and_bridge",
            "catwalk_ring",
            "pillar_hall",
        ),
        enemy_weights={"melee": 0.46, "ranged": 0.36, "exploder": 0.18},
        light_props=(
            "industrial_flood_bar",
            "caged_ceiling_pendant",
            "portable_tripod_worklight",
        ),
        clutter_props=(
            "corroded_pipe_cluster",
            "volatile_plasma_canister",
            "chained_stone_coffin",
        ),
        modifier="deep_pits",
        intro_line="Black water moves beneath the walkways.",
    ),
    Theme(
        theme_id="ivory-ossuary",
        name="Ivory Ossuary",
        style=VisualStyle(
            name="Ivory Ossuary",
            fog_color=(0.115, 0.105, 0.080),
            fog_density=0.034,
            ambient_color=(0.145, 0.130, 0.105),
            light_color=(0.82, 0.73, 0.52),
            light_direction=(-0.25, 1.0, 0.65),
            clear_color=(0.035, 0.030, 0.022),
            texture_set="floor3",
        ),
        wall_materials=(6, 0),
        floor_materials=(3, 6),
        ceiling_materials=(4, 0),
        accent_materials=(5, 2),
        archetypes=(
            "cross_arena",
            "pillar_hall",
            "split_level",
            "crate_yard",
        ),
        enemy_weights={"melee": 0.64, "ranged": 0.18, "exploder": 0.18},
        light_props=(
            "wall_torch_sconce",
            "sacrificial_floor_brazier",
            "caged_ceiling_pendant",
        ),
        clutter_props=(
            "skull_cairn_totem",
            "chained_stone_coffin",
            "sacrificial_blood_altar",
        ),
        modifier="restless_dead",
        intro_line="Every wall is a reliquary. Every relic is awake.",
    ),
    Theme(
        theme_id="plasma-vault",
        name="Plasma Vault",
        style=VisualStyle(
            name="Plasma Vault",
            fog_color=(0.055, 0.035, 0.120),
            fog_density=0.030,
            ambient_color=(0.100, 0.070, 0.180),
            light_color=(0.62, 0.48, 1.00),
            light_direction=(0.55, 1.0, 0.25),
            clear_color=(0.018, 0.010, 0.050),
            texture_set="floor4",
        ),
        wall_materials=(4, 1),
        floor_materials=(1, 3),
        ceiling_materials=(4, 0),
        accent_materials=(6, 2),
        archetypes=(
            "cross_arena",
            "catwalk_ring",
            "pit_and_bridge",
            "split_level",
            "crate_yard",
        ),
        enemy_weights={"melee": 0.35, "ranged": 0.35, "exploder": 0.30},
        light_props=(
            "industrial_flood_bar",
            "portable_tripod_worklight",
            "caged_ceiling_pendant",
        ),
        clutter_props=(
            "volatile_plasma_canister",
            "rusted_ammo_crate",
            "corroded_pipe_cluster",
        ),
        modifier="volatile_power",
        intro_line="Containment failed. The core is still hungry.",
    ),
    Theme(
        theme_id="blood-cathedral",
        name="Blood Cathedral",
        style=VisualStyle(
            name="Blood Cathedral",
            fog_color=(0.120, 0.018, 0.025),
            fog_density=0.041,
            ambient_color=(0.160, 0.045, 0.055),
            light_color=(0.95, 0.30, 0.20),
            light_direction=(-0.65, 1.0, -0.20),
            clear_color=(0.045, 0.005, 0.010),
            texture_set="floor5",
        ),
        wall_materials=(0, 5),
        floor_materials=(3, 5),
        ceiling_materials=(4, 0),
        accent_materials=(2, 6, 5),
        archetypes=(
            "cross_arena",
            "pillar_hall",
            "catwalk_ring",
            "pit_and_bridge",
            "split_level",
        ),
        enemy_weights={"melee": 0.52, "ranged": 0.20, "exploder": 0.28},
        light_props=(
            "sacrificial_floor_brazier",
            "wall_torch_sconce",
            "caged_ceiling_pendant",
        ),
        clutter_props=(
            "sacrificial_blood_altar",
            "skull_cairn_totem",
            "chained_stone_coffin",
        ),
        modifier="blood_rites",
        intro_line="The congregation has been waiting for you.",
    ),
    Theme(
        theme_id="abyssal-core",
        name="Abyssal Core",
        style=VisualStyle(
            name="Abyssal Core",
            fog_color=(0.018, 0.045, 0.065),
            fog_density=0.045,
            ambient_color=(0.045, 0.080, 0.115),
            light_color=(0.30, 0.70, 0.82),
            light_direction=(0.20, 1.0, 0.75),
            clear_color=(0.004, 0.012, 0.022),
            texture_set="floor5",
        ),
        wall_materials=(4, 0),
        floor_materials=(1, 0),
        ceiling_materials=(4, 1),
        accent_materials=(6, 5, 2),
        archetypes=(
            "cross_arena",
            "catwalk_ring",
            "pit_and_bridge",
            "pillar_hall",
            "split_level",
            "crate_yard",
        ),
        enemy_weights={"melee": 0.40, "ranged": 0.30, "exploder": 0.30},
        light_props=(
            "sacrificial_floor_brazier",
            "industrial_flood_bar",
            "wall_torch_sconce",
        ),
        clutter_props=(
            "volatile_plasma_canister",
            "skull_cairn_totem",
            "rusted_ammo_crate",
        ),
        modifier="terminal_depth",
        intro_line="There is no floor below this one. Make it count.",
    ),
)

_THEME_BY_ID = {theme.theme_id: theme for theme in THEMES}
_EASY_THEME_IDS = ("cinder-foundry", "drowned-works", "ivory-ossuary")
_CLIMAX_THEME_IDS = ("plasma-vault", "blood-cathedral", "abyssal-core")

# Fixed 5-floor theme sequence for corridor-first linear generation
FLOOR_THEMES = (
    _THEME_BY_ID["cinder-foundry"],     # Floor 1
    _THEME_BY_ID["drowned-works"],      # Floor 2
    _THEME_BY_ID["ivory-ossuary"],      # Floor 3
    _THEME_BY_ID["plasma-vault"],       # Floor 4
    _THEME_BY_ID["abyssal-core"],       # Floor 5
)

# Encounter type weights per floor (1-5)
ENCOUNTER_WEIGHTS_BY_FLOOR: dict[int, dict[str, float]] = {
    1: {"arena": 0.4, "cover_hall": 0.4, "hazard_crossing": 0.2},
    2: {"arena": 0.3, "cover_hall": 0.3, "vertical_gauntlet": 0.2, "hazard_crossing": 0.2},
    3: {"flank_arena": 0.3, "vertical_gauntlet": 0.3, "cover_hall": 0.2, "ammo_cache": 0.2},
    4: {"flank_arena": 0.3, "arena": 0.3, "vertical_gauntlet": 0.2, "hazard_crossing": 0.2},
    5: {"arena": 0.3, "flank_arena": 0.3, "vertical_gauntlet": 0.2, "cover_hall": 0.2},
}

# Corridor segment length range (min, max) in metres per floor
# Non-overlapping ranges to ensure strict route length ramp
CORRIDOR_LENGTH_BY_FLOOR: dict[int, tuple[int, int]] = {
    1: (14, 18),
    2: (24, 28),
    3: (34, 38),
    4: (44, 48),
    5: (54, 58),
}


def _selection_seed(run_seed: int, floor_index: int, floor_count: int) -> int:
    """Return a stable integer seed without using salted string hashes."""
    return (
        (run_seed & 0xFFFFFFFFFFFFFFFF)
        ^ ((floor_index * 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF)
        ^ ((floor_count * 0xD1B54A32D192ED03) & 0xFFFFFFFFFFFFFFFF)
    )


def theme_for_floor(run_seed: int, floor_index: int, floor_count: int) -> Theme:
    """Return the fixed theme for the given floor index (1-based).

    Themes follow a fixed sequence: cinder-foundry → drowned-works →
    ivory-ossuary → plasma-vault → abyssal-core. No randomness, no repeat
    prevention needed since the sequence is predetermined.
    """
    if floor_count < 1:
        raise ValueError("floor_count must be positive")
    if not 1 <= floor_index <= floor_count:
        raise ValueError("floor_index must be within the run")

    if 1 <= floor_index <= len(FLOOR_THEMES):
        return FLOOR_THEMES[floor_index - 1]

    # Fallback for floor counts > 5: cycle through climax themes
    climax_themes = [_THEME_BY_ID[tid] for tid in _CLIMAX_THEME_IDS]
    rng = random.Random(_selection_seed(run_seed, floor_index, floor_count))
    return rng.choice(climax_themes)