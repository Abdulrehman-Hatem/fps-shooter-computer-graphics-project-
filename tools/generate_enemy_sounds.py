#!/usr/bin/env python3
"""
Procedural Enemy Sound Generator for 6Shooter
Generates distinct WAV sounds for each enemy type and state:
- Melee: growl (idle), rising growl (aggro), swing+impact (attack), wet crunch (death)
- Ranged: electronic hum (idle), chirp sequence (aggro), charge+pew (attack), digital glitch (death)
- Exploder: hiss+beeps (idle), accelerating beeps (aggro), swell+BOOM (attack), bass explosion (death)

All sounds synthesized from math - no samples needed. Retro/PS1 aesthetic.
"""

import os
import wave
import struct
import math
import random
import numpy as np
from pathlib import Path

# Configuration
SAMPLE_RATE = 44100
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio" / "enemies"
MASTER_VOLUME = 0.7

# Ensure output directories exist
for enemy in ["melee", "ranged", "exploder"]:
    (OUTPUT_DIR / enemy).mkdir(parents=True, exist_ok=True)


def write_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE):
    """Write float32 samples [-1, 1] to 16-bit WAV."""
    samples = np.clip(samples, -1.0, 1.0)
    int_samples = (samples * 32767).astype(np.int16)
    with wave.open(str(path), 'wb') as wf:
        wf.setnchannels(1)  # Mono
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(int_samples.tobytes())


def envelope_adsr(length: int, attack: float, decay: float, sustain: float, release: float, sample_rate: int) -> np.ndarray:
    """ADSR envelope."""
    env = np.ones(length, dtype=np.float32)
    a = int(attack * sample_rate)
    d = int(decay * sample_rate)
    r = int(release * sample_rate)
    s = length - a - d - r
    if s < 0:
        s = 0
        # Adjust proportionally
        total = a + d + r
        a = int(a * length / total)
        d = int(d * length / total)
        r = length - a - d

    # Attack
    if a > 0:
        env[:a] = np.linspace(0, 1, a, dtype=np.float32)
    # Decay
    if d > 0:
        env[a:a+d] = np.linspace(1, sustain, d, dtype=np.float32)
    # Sustain
    if s > 0:
        env[a+d:a+d+s] = sustain
    # Release
    if r > 0:
        env[-r:] = np.linspace(sustain, 0, r, dtype=np.float32)
    return env


def noise(length: int, sample_rate: int, color: str = 'white') -> np.ndarray:
    """Colored noise."""
    if color == 'white':
        return np.random.uniform(-1, 1, length).astype(np.float32)
    elif color == 'pink':
        # Simple pink noise approximation
        white = np.random.uniform(-1, 1, length).astype(np.float32)
        # Simple low-pass
        b = np.array([0.049922035, -0.095993537, 0.050612699, -0.004408786])
        a = np.array([1, -2.494956002, 2.017265875, -0.522189400])
        from scipy.signal import lfilter
        try:
            return lfilter(b, a, white).astype(np.float32)
        except ImportError:
            return white * 0.5
    elif color == 'brown':
        # Brownian/red noise
        white = np.random.uniform(-1, 1, length).astype(np.float32)
        return np.cumsum(white) / np.max(np.abs(np.cumsum(white)))
    return np.random.uniform(-1, 1, length).astype(np.float32)


def tone(freq: float, length: int, sample_rate: int, wave_type: str = 'sine') -> np.ndarray:
    """Generate tone."""
    t = np.arange(length) / sample_rate
    if wave_type == 'sine':
        return np.sin(2 * np.pi * freq * t).astype(np.float32)
    elif wave_type == 'square':
        return np.sign(np.sin(2 * np.pi * freq * t)).astype(np.float32)
    elif wave_type == 'saw':
        return (2 * (freq * t - np.floor(freq * t + 0.5))).astype(np.float32)
    return np.sin(2 * np.pi * freq * t).astype(np.float32)


# ============================================================
# MELEE ENEMY SOUNDS
# ============================================================

def generate_melee_idle(index: int, seed: int = 42) -> np.ndarray:
    """Low, rumbling growl with subtle variation."""
    random.seed(seed + index)
    duration = random.uniform(2.0, 3.5)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Base growl: multiple low sine waves with noise
    f0 = random.uniform(55, 75)  # ~A1 to D2
    growl = (
        0.4 * np.sin(2 * np.pi * f0 * t) +
        0.2 * np.sin(2 * np.pi * f0 * 2 * t) +
        0.15 * np.sin(2 * np.pi * f0 * 3 * t) +
        0.1 * noise(length, SAMPLE_RATE, 'brown') * 0.3
    )

    # Slow amplitude modulation for "breathing"
    mod = 0.7 + 0.3 * np.sin(2 * np.pi * random.uniform(0.3, 0.8) * t)
    growl *= mod

    # Formant filter simulation (simple)
    growl = growl * (0.8 + 0.2 * np.sin(2 * np.pi * random.uniform(2, 4) * t))

    env = envelope_adsr(length, 0.3, 0.5, 0.6, 0.8, SAMPLE_RATE)
    return growl * env * MASTER_VOLUME


def generate_melee_aggro(index: int, seed: int = 42) -> np.ndarray:
    """Rising intensity growl - pitch and volume increase."""
    random.seed(seed + 100 + index)
    duration = random.uniform(1.5, 2.5)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Pitch rises from low to mid
    f_start = random.uniform(55, 70)
    f_end = random.uniform(130, 180)
    freq_curve = f_start + (f_end - f_start) * (t / duration) ** 1.5

    # Harmonic-rich growl
    growl = np.zeros(length)
    for harmonic, amp in [(1, 0.5), (2, 0.25), (3, 0.15), (4, 0.1), (5, 0.05)]:
        phase = 2 * np.pi * np.cumsum(freq_curve * harmonic) / SAMPLE_RATE
        growl += amp * np.sin(phase)

    # Add noise for grit
    growl += 0.2 * noise(length, SAMPLE_RATE, 'brown') * (t / duration)

    # Volume rises
    volume_curve = 0.3 + 0.7 * (t / duration) ** 1.2
    growl *= volume_curve

    env = envelope_adsr(length, 0.1, 0.2, 0.8, 0.3, SAMPLE_RATE)
    return growl * env * MASTER_VOLUME


def generate_melee_attack(index: int, seed: int = 42) -> np.ndarray:
    """Swing whoosh + heavy impact."""
    random.seed(seed + 200 + index)
    swing_dur = random.uniform(0.3, 0.5)
    impact_dur = random.uniform(0.15, 0.25)
    tail_dur = random.uniform(0.2, 0.4)
    total_dur = swing_dur + impact_dur + tail_dur
    length = int(total_dur * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    samples = np.zeros(length)
    swing_end = int(swing_dur * SAMPLE_RATE)
    impact_end = swing_end + int(impact_dur * SAMPLE_RATE)

    # SWING: rising whoosh (filtered noise)
    swing_t = t[:swing_end]
    whoosh = noise(swing_end, SAMPLE_RATE, 'pink')
    # Low-pass sweep
    cutoff = 200 + 3000 * (swing_t / swing_dur) ** 2
    # Simple approximation: amplitude modulation
    whoosh *= np.linspace(0.1, 1.0, swing_end) ** 1.5
    # Pitch sweep
    whoosh *= np.sin(2 * np.pi * (800 * swing_t + 2000 * swing_t**2 / swing_dur))
    samples[:swing_end] = whoosh * 0.6

    # IMPACT: sharp transient + low thud
    impact_t = t[swing_end:impact_end] - swing_dur
    # Click
    click_len = min(int(0.005 * SAMPLE_RATE), len(impact_t))
    samples[swing_end:swing_end+click_len] += np.linspace(1, 0, click_len) * 0.8
    # Low thud
    thud = np.sin(2 * np.pi * 60 * impact_t) * np.exp(-impact_t * 80)
    samples[swing_end:impact_end] += thud * 0.9

    # TAIL: ringing decay
    tail_t = t[impact_end:] - (swing_dur + impact_dur)
    tail = np.sin(2 * np.pi * 120 * tail_t) * np.exp(-tail_t * 15)
    samples[impact_end:] += tail * 0.4

    env = envelope_adsr(length, 0.01, 0.05, 0.3, 0.5, SAMPLE_RATE)
    return samples * env * MASTER_VOLUME


def generate_melee_death(index: int, seed: int = 42) -> np.ndarray:
    """Wet crunch + final gurgle."""
    random.seed(seed + 300 + index)
    duration = random.uniform(1.0, 1.8)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Initial crunch (high freq noise burst)
    crunch_dur = 0.08
    crunch_len = int(crunch_dur * SAMPLE_RATE)
    crunch = noise(crunch_len, SAMPLE_RATE, 'white') * np.exp(-np.arange(crunch_len) / (0.005 * SAMPLE_RATE))
    crunch *= np.linspace(1, 0, crunch_len) ** 2

    # Wet gurgle (low freq modulated noise)
    gurgle_t = t[crunch_len:]
    gurgle = noise(len(gurgle_t), SAMPLE_RATE, 'brown')
    # Formant-like modulation
    gurgle *= 0.5 + 0.5 * np.sin(2 * np.pi * random.uniform(3, 6) * gurgle_t)
    gurgle *= np.exp(-gurgle_t * 3)

    samples = np.zeros(length)
    samples[:crunch_len] = crunch * 0.8
    samples[crunch_len:] = gurgle * 0.5

    env = envelope_adsr(length, 0.001, 0.05, 0.4, 0.6, SAMPLE_RATE)
    return samples * env * MASTER_VOLUME


# ============================================================
# RANGED ENEMY SOUNDS
# ============================================================

def generate_ranged_idle(index: int, seed: int = 42) -> np.ndarray:
    """Electronic hum with subtle modulation."""
    random.seed(seed + 400 + index)
    duration = random.uniform(3.0, 5.0)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Base hum: 60Hz + harmonics (electrical)
    base_freq = random.uniform(55, 65)
    hum = (
        0.5 * np.sin(2 * np.pi * base_freq * t) +
        0.3 * np.sin(2 * np.pi * base_freq * 2 * t) +
        0.2 * np.sin(2 * np.pi * base_freq * 3 * t) +
        0.1 * np.sin(2 * np.pi * base_freq * 4 * t)
    )

    # Subtle PWM-like modulation
    mod = 0.85 + 0.15 * np.sin(2 * np.pi * random.uniform(0.15, 0.3) * t)
    hum *= mod

    # High-frequency whine (capacitor)
    whine = 0.1 * np.sin(2 * np.pi * random.uniform(8000, 12000) * t)
    whine *= 0.5 + 0.5 * np.sin(2 * np.pi * random.uniform(0.05, 0.1) * t)

    return (hum + whine) * envelope_adsr(length, 0.5, 1.0, 0.8, 1.0, SAMPLE_RATE) * MASTER_VOLUME


def generate_ranged_aggro(index: int, seed: int = 42) -> np.ndarray:
    """Chirp sequence - rising pitch, rhythmic."""
    random.seed(seed + 500 + index)
    chirps = random.randint(3, 6)
    chirp_dur = random.uniform(0.15, 0.25)
    gap_dur = random.uniform(0.1, 0.2)
    total_dur = chirps * (chirp_dur + gap_dur)
    length = int(total_dur * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    samples = np.zeros(length)

    for i in range(chirps):
        start = int(i * (chirp_dur + gap_dur) * SAMPLE_RATE)
        end = start + int(chirp_dur * SAMPLE_RATE)
        if end > length:
            end = length
        chirp_t = np.arange(end - start) / SAMPLE_RATE

        # Rising chirp
        f_start = random.uniform(800, 1500)
        f_end = random.uniform(2500, 4000)
        freq = f_start + (f_end - f_start) * (chirp_t / chirp_dur) ** 1.5
        phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        chirp = np.sin(phase) * np.exp(-chirp_t * 30)

        # Add harmonic
        chirp += 0.3 * np.sin(2 * phase)

        # Envelope
        chirp_env = np.exp(-chirp_t * 15)
        samples[start:end] = chirp * chirp_env * 0.7

    return samples * MASTER_VOLUME


def generate_ranged_attack(index: int, seed: int = 42) -> np.ndarray:
    """Charge-up whine + sharp PEW."""
    random.seed(seed + 600 + index)
    charge_dur = random.uniform(0.4, 0.7)
    pew_dur = random.uniform(0.08, 0.15)
    tail_dur = random.uniform(0.2, 0.4)
    total_dur = charge_dur + pew_dur + tail_dur
    length = int(total_dur * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    samples = np.zeros(length)
    charge_end = int(charge_dur * SAMPLE_RATE)
    pew_end = charge_end + int(pew_dur * SAMPLE_RATE)

    # CHARGE: rising whine
    charge_t = t[:charge_end]
    f_start = random.uniform(200, 400)
    f_end = random.uniform(3000, 5000)
    charge_freq = f_start + (f_end - f_start) * (charge_t / charge_dur) ** 2
    charge_phase = 2 * np.pi * np.cumsum(charge_freq) / SAMPLE_RATE
    charge = np.sin(charge_phase) * (charge_t / charge_dur) ** 1.5
    # Add harmonics
    charge += 0.5 * np.sin(2 * charge_phase)
    charge += 0.25 * np.sin(3 * charge_phase)
    samples[:charge_end] = charge * 0.5

    # PEW: sharp burst with downward pitch
    pew_t = t[charge_end:pew_end] - charge_dur
    pew_f_start = random.uniform(4000, 6000)
    pew_f_end = random.uniform(800, 1500)
    pew_freq = pew_f_start + (pew_f_end - pew_f_start) * (pew_t / pew_dur) ** 0.5
    pew_phase = 2 * np.pi * np.cumsum(pew_freq) / SAMPLE_RATE
    pew = np.sin(pew_phase) * np.exp(-pew_t * 50)
    # Add noise burst
    pew += 0.4 * noise(len(pew_t), SAMPLE_RATE, 'white') * np.exp(-pew_t * 80)
    samples[charge_end:pew_end] = pew * 0.9

    # TAIL: decaying ring
    tail_t = t[pew_end:] - (charge_dur + pew_dur)
    tail = np.sin(2 * np.pi * random.uniform(800, 1200) * tail_t) * np.exp(-tail_t * 8)
    samples[pew_end:] = tail * 0.3

    return samples * MASTER_VOLUME


def generate_ranged_death(index: int, seed: int = 42) -> np.ndarray:
    """Digital glitch + power-down."""
    random.seed(seed + 700 + index)
    duration = random.uniform(1.0, 1.5)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Glitch bursts
    samples = noise(length, SAMPLE_RATE, 'white') * 0.3
    # Bit-crush effect: sample rate reduction simulation
    crush_factor = 8
    crush = np.repeat(np.repeat(samples[::crush_factor], crush_factor)[:length], 1)
    samples = crush * np.exp(-t * 4)

    # Descending power-down tone
    f_start = random.uniform(800, 1200)
    f_end = random.uniform(60, 120)
    freq = f_start + (f_end - f_start) * (t / duration) ** 1.5
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    powerdown = np.sin(phase) * np.exp(-t * 3) * 0.4

    return (samples + powerdown) * MASTER_VOLUME


# ============================================================
# EXPLODER ENEMY SOUNDS
# ============================================================

def generate_exploder_idle(index: int, seed: int = 42) -> np.ndarray:
    """Hiss + random beeps."""
    random.seed(seed + 800 + index)
    duration = random.uniform(4.0, 6.0)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Steady hiss (filtered noise)
    hiss = noise(length, SAMPLE_RATE, 'pink') * 0.3
    # Low-pass
    hiss = np.convolve(hiss, np.ones(5)/5, mode='same')[:length]

    # Random beeps
    beeps = np.zeros(length)
    num_beeps = random.randint(4, 8)
    for _ in range(num_beeps):
        start = random.randint(0, max(1, length - int(0.2 * SAMPLE_RATE)))
        beep_len = int(random.uniform(0.05, 0.15) * SAMPLE_RATE)
        end = min(start + beep_len, length)
        beep_t = np.arange(end - start) / SAMPLE_RATE
        freq = random.uniform(1200, 2500)
        beep = np.sin(2 * np.pi * freq * beep_t) * np.exp(-beep_t * 20)
        beeps[start:end] += beep * 0.4

    return (hiss + beeps) * envelope_adsr(length, 0.5, 1.0, 0.6, 1.5, SAMPLE_RATE) * MASTER_VOLUME


def generate_exploder_aggro(index: int, seed: int = 42) -> np.ndarray:
    """Accelerating beeps + rising hiss."""
    random.seed(seed + 900 + index)
    duration = random.uniform(2.0, 3.0)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Hiss intensity rises
    hiss = noise(length, SAMPLE_RATE, 'pink') * 0.2 * (0.3 + 0.7 * (t / duration) ** 2)

    # Accelerating beeps
    beeps = np.zeros(length)
    # Beep rate accelerates
    num_beeps = random.randint(10, 18)
    for i in range(num_beeps):
        # Exponential spacing
        progress = i / max(1, num_beeps - 1)
        start_time = duration * (progress ** 0.5)
        start = int(start_time * SAMPLE_RATE)
        if start >= length:
            break
        beep_len = int(random.uniform(0.03, 0.08) * SAMPLE_RATE)
        end = min(start + beep_len, length)
        beep_t = np.arange(end - start) / SAMPLE_RATE
        # Pitch rises
        freq = 1500 + 2000 * progress
        beep = np.sin(2 * np.pi * freq * beep_t) * np.exp(-beep_t * 40)
        beeps[start:end] += beep * 0.6

    return (hiss + beeps) * MASTER_VOLUME


def generate_exploder_attack(index: int, seed: int = 42) -> np.ndarray:
    """Swell + massive BOOM."""
    random.seed(seed + 1000 + index)
    swell_dur = random.uniform(1.0, 1.5)
    boom_dur = random.uniform(0.1, 0.2)
    tail_dur = random.uniform(1.5, 2.5)
    total_dur = swell_dur + boom_dur + tail_dur
    length = int(total_dur * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    samples = np.zeros(length)
    swell_end = int(swell_dur * SAMPLE_RATE)
    boom_end = swell_end + int(boom_dur * SAMPLE_RATE)

    # SWELL: rising rumble + accelerating beeps
    swell_t = t[:swell_end]
    # Low rumble
    rumble = noise(len(swell_t), SAMPLE_RATE, 'brown') * 0.4 * (swell_t / swell_dur) ** 1.5
    # Pitch sweep
    rumble_freq = 40 + 120 * (swell_t / swell_dur) ** 2
    rumble_phase = 2 * np.pi * np.cumsum(rumble_freq) / SAMPLE_RATE
    rumble += 0.3 * np.sin(rumble_phase) * (swell_t / swell_dur)
    samples[:swell_end] = rumble * 0.6

    # BOOM: massive low-frequency impact
    boom_t = t[swell_end:boom_end] - swell_dur
    # Sub-bass
    sub = np.sin(2 * np.pi * 35 * boom_t) * np.exp(-boom_t * 15) * 1.0
    # Mid punch
    punch = noise(len(boom_t), SAMPLE_RATE, 'white') * np.exp(-boom_t * 80) * 0.8
    # High crack
    crack = np.exp(-boom_t * 200) * 0.5
    samples[swell_end:boom_end] = (sub + punch + crack) * 1.2

    # TAIL: long decaying rumble + debris
    tail_t = t[boom_end:] - (swell_dur + boom_dur)
    tail_rumble = noise(len(tail_t), SAMPLE_RATE, 'brown') * np.exp(-tail_t * 0.8) * 0.4
    tail_debris = noise(len(tail_t), SAMPLE_RATE, 'white') * np.exp(-tail_t * 5) * 0.2
    samples[boom_end:] = (tail_rumble + tail_debris) * 0.5

    return samples * MASTER_VOLUME


def generate_exploder_death(index: int, seed: int = 42) -> np.ndarray:
    """Secondary explosion + settling debris."""
    random.seed(seed + 1100 + index)
    duration = random.uniform(1.5, 2.5)
    length = int(duration * SAMPLE_RATE)
    t = np.arange(length) / SAMPLE_RATE

    # Secondary smaller boom
    boom_len = int(0.15 * SAMPLE_RATE)
    boom_t = np.arange(boom_len) / SAMPLE_RATE
    boom = (
        np.sin(2 * np.pi * 40 * boom_t) * np.exp(-boom_t * 12) * 0.8 +
        noise(boom_len, SAMPLE_RATE, 'white') * np.exp(-boom_t * 60) * 0.6
    )

    # Long debris settling
    debris_t = t[boom_len:] - boom_len / SAMPLE_RATE
    debris = noise(len(debris_t), SAMPLE_RATE, 'brown') * np.exp(-debris_t * 1.5) * 0.3

    samples = np.zeros(length)
    samples[:boom_len] = boom
    samples[boom_len:] = debris

    return samples * MASTER_VOLUME


# ============================================================
# MAIN GENERATION
# ============================================================

def generate_all():
    """Generate all enemy sound variants."""
    variants = 4  # 4 variations per state per enemy

    configs = {
        "melee": {
            "idle": generate_melee_idle,
            "aggro": generate_melee_aggro,
            "attack": generate_melee_attack,
            "death": generate_melee_death,
        },
        "ranged": {
            "idle": generate_ranged_idle,
            "aggro": generate_ranged_aggro,
            "attack": generate_ranged_attack,
            "death": generate_ranged_death,
        },
        "exploder": {
            "idle": generate_exploder_idle,
            "aggro": generate_exploder_aggro,
            "attack": generate_exploder_attack,
            "death": generate_exploder_death,
        },
    }

    total = 0
    for enemy_type, states in configs.items():
        for state_name, generator in states.items():
            for i in range(variants):
                samples = generator(i)
                path = OUTPUT_DIR / enemy_type / f"{state_name}_{i+1:02d}.wav"
                write_wav(path, samples)
                total += 1
                print(f"Generated: {path.name} ({len(samples)/SAMPLE_RATE:.2f}s)")

    print(f"\nGenerated {total} sound files in {OUTPUT_DIR}")
    print(f"   {variants} variants x 4 states x 3 enemies = {total}")


if __name__ == "__main__":
    print("Generating procedural enemy sounds...")
    print(f"Output: {OUTPUT_DIR}")
    print(f"Sample rate: {SAMPLE_RATE} Hz")
    print(f"Variants per state: 4")
    print()
    generate_all()