#!/usr/bin/env python3
"""
Map generated enemy sounds to the expected audio system names.
Copies best variants to the root audio directory with expected names.
"""

import shutil
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio" / "enemies"
DST_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"

# Map expected sound names to generated files (best variant per sound)
# We'll pick the first variant for each, but could choose based on quality
SOUND_MAP = {
    # Core game sounds (already exist, but we can enhance)
    # "hit.wav": "melee/attack_01.wav",           # Melee swing impact
    # "headshot.wav": "melee/attack_02.wav",      # Headshot crunch
    # "death.wav": "melee/death_01.wav",          # Enemy death
    # "explosion.wav": "exploder/attack_01.wav",  # Exploder boom
    # "wall_hit.wav": "melee/attack_03.wav",      # Wall impact

    # New enemy-specific sounds (will need code changes to use)
    # TODO: replace the *_damaged stand-ins with dedicated hurt takes
    # once they are authored.
    "melee_idle.wav": "melee/idle_01.wav",
    "melee_aggro.wav": "melee/aggro_01.wav",
    "melee_attack.wav": "melee/attack_01.wav",
    "melee_damaged.wav": "melee/death_01.wav",

    "ranged_idle.wav": "ranged/idle_01.wav",
    "ranged_aggro.wav": "ranged/aggro_01.wav",
    "ranged_attack.wav": "ranged/attack_01.wav",
    "ranged_damaged.wav": "ranged/death_01.wav",
    "ranged_bullet.wav": "ranged/attack_02.wav",

    "exploder_idle.wav": "exploder/idle_01.wav",
    "exploder_aggro.wav": "exploder/aggro_01.wav",
    "exploder_attack.wav": "exploder/attack_01.wav",
    "exploder_damaged.wav": "exploder/death_01.wav",
}

# Also create enhanced versions of core sounds using generated variants
CORE_ENHANCEMENTS = {
    # Use best generated variants to replace/augment core sounds
    "hit_enhanced.wav": "melee/attack_01.wav",
    "headshot_enhanced.wav": "melee/attack_02.wav",
    "death_enhanced.wav": "melee/death_01.wav",
    "explosion_enhanced.wav": "exploder/attack_01.wav",
}


def main():
    print("Mapping generated enemy sounds to audio system...")

    copied = 0
    for dst_name, src_rel in SOUND_MAP.items():
        src = SRC_DIR / src_rel
        dst = DST_DIR / dst_name
        if src.exists():
            shutil.copy2(src, dst)
            print(f"  Copied: {src_rel} -> {dst_name}")
            copied += 1
        else:
            print(f"  MISSING: {src_rel}")

    print(f"\nCopied {copied} new enemy sounds to {DST_DIR}")

    # Also create enhanced core sounds
    copied_core = 0
    for dst_name, src_rel in CORE_ENHANCEMENTS.items():
        src = SRC_DIR / src_rel
        dst = DST_DIR / dst_name
        if src.exists():
            shutil.copy2(src, dst)
            print(f"  Enhanced: {src_rel} -> {dst_name}")
            copied_core += 1

    print(f"Copied {copied_core} enhanced core sounds")
    print(f"\nTotal new files: {copied + copied_core}")

    print("\nTo hear these in game, set ENEMY_AUDIO_ENABLED = True in app.py.")
    print("Hooks currently used:")
    print("  - '<kind>_idle' for nearby ambient")
    print("  - '<kind>_aggro' when an enemy first notices the player")
    print("  - '<kind>_attack' when an enemy attacks")
    print("  - '<kind>_damaged' when an enemy is hit")
    print("  - 'ranged_bullet' when a ranged enemy fires")
    print("  - 'explosion' when an exploder detonates")


if __name__ == "__main__":
    main()