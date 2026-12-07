"""Generate dry, punchy industrial WAV files and a 160 BPM breakbeat track for 6Shooter.

Usage::

    python tools/generate_placeholders.py

Produces 16-bit mono 44.1 kHz WAV files in ``assets/audio`` using multi-layer
transient + waveshaped saturation synthesis (dry upfront punch, no muddy room
reverb, no harsh high-frequency whistling).
"""

from __future__ import annotations

import array
import math
import random
import sys
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
AUDIO_DIRECTORY = PROJECT_ROOT / "assets" / "audio"
SAMPLE_RATE = 44100

EXPECTED_FILES: tuple[str, ...] = (
    "shoot",
    "wall_hit",
    "hit",
    "headshot",
    "empty",
    "explosion",
    "pickup",
    "death",
    "music",
)

_TWO_PI = math.pi * 2.0


def _frame_count(duration: float, sample_rate: int) -> int:
    """Number of samples for *duration* seconds, at least one."""
    return max(1, int(round(duration * sample_rate)))


def _finalize(values: list[float], peak: float = 0.92) -> list[float]:
    """Scale a float signal so its absolute peak does not exceed *peak*."""
    highest = max((abs(value) for value in values), default=0.0)
    if highest <= 0.0:
        return values
    scale = peak / highest
    return [value * scale for value in values]


def _to_pcm(values: list[float]) -> list[int]:
    """Convert float samples in ``[-1, 1]`` to clipped signed 16-bit ints."""
    pcm: list[int] = []
    for value in values:
        sample = int(round(value * 32767.0))
        if sample > 32767:
            sample = 32767
        elif sample < -32768:
            sample = -32768
        pcm.append(sample)
    return pcm


def _write_wav(path: Path, values: list[float], sample_rate: int = SAMPLE_RATE) -> None:
    """Write mono signed 16-bit PCM samples to *path* as a WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = array.array("h", _to_pcm(values))
    if sys.byteorder != "little":
        pcm.byteswap()
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


# ----------------------------------------------------------------------
# Dry Industrial Weapon, Impact & Breakbeat Synthesizers
# ----------------------------------------------------------------------
def _shoot(sample_rate: int) -> list[float]:
    """Heavy industrial revolver hand-cannon report (~0.21 s, dry & punchy)."""
    count = _frame_count(0.21, sample_rate)
    rng = random.Random(1001)
    values: list[float] = []
    phase_sub = 0.0
    phase_mid = 0.0
    lp_noise = 0.0
    for index in range(count):
        t = index / sample_rate
        # 1. Sub-bass chest punch (175 Hz -> 48 Hz rapid drop)
        freq_sub = 135.0 * math.exp(-t * 36.0) + 46.0
        phase_sub += _TWO_PI * freq_sub / sample_rate
        sub_punch = math.sin(phase_sub) * math.exp(-t * 19.0)

        # 2. Mid-range gunpowder body (340 Hz -> 95 Hz)
        freq_mid = 245.0 * math.exp(-t * 45.0) + 90.0
        phase_mid += _TWO_PI * freq_mid / sample_rate
        mid_body = math.sin(phase_mid) * math.exp(-t * 34.0)

        # 3. Band-limited dry blast crack (no piercing highs)
        raw_n = rng.uniform(-1.0, 1.0)
        lp_noise = lp_noise * 0.52 + raw_n * 0.48
        blast_noise = lp_noise * math.exp(-t * 42.0)

        # 4. Crisp mechanical hammer strike at t=0 and cylinder index clack at t=0.095s
        hammer = raw_n * math.exp(-t * 320.0)
        clack = 0.0
        if t >= 0.092:
            tc = t - 0.092
            clack = (
                math.sin(_TWO_PI * 680.0 * tc)
                + 0.6 * math.sin(_TWO_PI * 1120.0 * tc)
            ) * math.exp(-tc * 180.0) * 0.35

        raw = 1.35 * sub_punch + 0.95 * mid_body + 1.10 * blast_noise + 0.70 * hammer + clack
        # Dry waveshaped saturation for heavy industrial punch
        values.append(math.tanh(raw * 1.45))
    return _finalize(values, 0.95)


def _wall_hit(sample_rate: int) -> list[float]:
    """Heavy concrete/steel slug impact with dry grit (~0.13 s)."""
    count = _frame_count(0.13, sample_rate)
    rng = random.Random(2002)
    values: list[float] = []
    phase = 0.0
    lp = 0.0
    for index in range(count):
        t = index / sample_rate
        freq = 220.0 * math.exp(-t * 32.0) + 52.0
        phase += _TWO_PI * freq / sample_rate
        thud = math.sin(phase) * math.exp(-t * 34.0)
        metal_knock = math.sin(_TWO_PI * 510.0 * t) * math.exp(-t * 95.0)
        lp = lp * 0.60 + rng.uniform(-1.0, 1.0) * 0.40
        grit = lp * math.exp(-t * 58.0)
        values.append(math.tanh((0.95 * thud + 0.45 * metal_knock + 0.65 * grit) * 1.3))
    return _finalize(values, 0.88)


def _hit(sample_rate: int) -> list[float]:
    """Meaty kinetic body impact + dry chitin crack (~0.11 s)."""
    count = _frame_count(0.11, sample_rate)
    rng = random.Random(3003)
    values: list[float] = []
    phase = 0.0
    lp = 0.0
    for index in range(count):
        t = index / sample_rate
        freq = 310.0 * math.exp(-t * 35.0) + 75.0
        phase += _TWO_PI * freq / sample_rate
        punch = math.sin(phase) * math.exp(-t * 36.0)
        crunch_tone = math.sin(_TWO_PI * 640.0 * t) * math.exp(-t * 85.0)
        lp = lp * 0.48 + rng.uniform(-1.0, 1.0) * 0.52
        snap = lp * math.exp(-t * 75.0)
        values.append(math.tanh((1.1 * punch + 0.55 * crunch_tone + 0.65 * snap) * 1.4))
    return _finalize(values, 0.90)


def _headshot(sample_rate: int) -> list[float]:
    """Visceral armored skull crush + heavy industrial steel confirmation (~0.20 s)."""
    count = _frame_count(0.20, sample_rate)
    rng = random.Random(3505)
    values: list[float] = []
    phase = 0.0
    lp = 0.0
    for index in range(count):
        t = index / sample_rate
        # Low-mid skull impact punch
        freq = 280.0 * math.exp(-t * 30.0) + 65.0
        phase += _TWO_PI * freq / sample_rate
        sub = math.sin(phase) * math.exp(-t * 26.0)

        # Warm mid-register steel chord (no ear-piercing 3kHz whistle)
        steel = (
            math.sin(_TWO_PI * 585.0 * t)
            + 0.75 * math.sin(_TWO_PI * 878.0 * t)
            + 0.45 * math.sin(_TWO_PI * 1170.0 * t)
        ) * math.exp(-t * 21.0)

        # Crisp secondary bone-crunch transient at t=18ms
        crunch = 0.0
        if t >= 0.016:
            tc = t - 0.016
            crunch = rng.uniform(-1.0, 1.0) * math.exp(-tc * 95.0) * 0.75

        lp = lp * 0.55 + rng.uniform(-1.0, 1.0) * 0.45
        impact_snap = lp * math.exp(-t * 110.0)
        raw = 0.95 * sub + 0.70 * steel + 0.75 * impact_snap + crunch
        values.append(math.tanh(raw * 1.35))
    return _finalize(values, 0.92)


def _empty(sample_rate: int) -> list[float]:
    """Tactile metallic dry-fire hammer snap & cylinder pawl click (~0.08 s)."""
    count = _frame_count(0.08, sample_rate)
    rng = random.Random(4004)
    values: list[float] = []
    for index in range(count):
        t = index / sample_rate
        # Sharp primary hammer strike
        click1 = (
            math.sin(_TWO_PI * 740.0 * t)
            + 0.7 * math.sin(_TWO_PI * 1280.0 * t)
            + 0.5 * rng.uniform(-1.0, 1.0)
        ) * math.exp(-t * 170.0)
        # Secondary cylinder lock click at 24ms
        click2 = 0.0
        if t >= 0.024:
            t2 = t - 0.024
            click2 = (
                math.sin(_TWO_PI * 920.0 * t2) + 0.4 * rng.uniform(-1.0, 1.0)
            ) * math.exp(-t2 * 210.0) * 0.65
        values.append(math.tanh((click1 + click2) * 1.3))
    return _finalize(values, 0.82)


def _explosion(sample_rate: int) -> list[float]:
    """Heavy industrial detonation with overdriven sub-bass shockwave (~0.58 s)."""
    count = _frame_count(0.58, sample_rate)
    rng = random.Random(5005)
    values: list[float] = []
    filtered = 0.0
    sub_phase = 0.0
    for index in range(count):
        t = index / sample_rate
        freq = 115.0 * math.exp(-t * 9.0) + 31.0
        sub_phase += _TWO_PI * freq / sample_rate
        sub_wave = math.sin(sub_phase) * math.exp(-t * 4.5)

        filtered = filtered * 0.84 + rng.uniform(-1.0, 1.0) * 0.16
        roar = filtered * 2.8 * math.exp(-t * 5.5)
        crack = rng.uniform(-1.0, 1.0) * math.exp(-t * 55.0) * 0.8
        values.append(math.tanh((1.25 * sub_wave + 1.05 * roar + crack) * 1.45))
    return _finalize(values, 0.96)


def _pickup(sample_rate: int) -> list[float]:
    """Mechanical speedloader latch clack + warm industrial power-up interval (~0.18 s)."""
    count = _frame_count(0.18, sample_rate)
    rng = random.Random(6006)
    values: list[float] = []
    for index in range(count):
        t = index / sample_rate
        clack = rng.uniform(-1.0, 1.0) * math.exp(-t * 140.0) * 0.6
        if t < 0.08:
            freq = 330.0
            env = math.exp(-t * 18.0)
        else:
            t2 = t - 0.08
            freq = 495.0
            env = math.exp(-t2 * 16.0)
        synth = (
            math.sin(_TWO_PI * freq * t)
            + 0.45 * math.sin(_TWO_PI * (freq * 1.5) * t)
        ) * env
        values.append(math.tanh((0.65 * synth + clack) * 1.2))
    return _finalize(values, 0.84)


def _death(sample_rate: int) -> list[float]:
    """Crushing industrial power-down sub-drop & hydraulic brake (~0.65 s)."""
    count = _frame_count(0.65, sample_rate)
    rng = random.Random(6500)
    values: list[float] = []
    phase = 0.0
    lp = 0.0
    for index in range(count):
        t = index / sample_rate
        freq = 240.0 * math.exp(-t * 3.8) + 36.0
        phase += _TWO_PI * freq / sample_rate
        sub = math.sin(phase)
        grit = math.sin(phase * 2.0) * 0.45
        lp = lp * 0.85 + rng.uniform(-1.0, 1.0) * 0.15
        env = math.exp(-t * 2.8)
        values.append(math.tanh((sub + grit + lp * 0.5) * env * 1.4))
    return _finalize(values, 0.88)


def _music(sample_rate: int) -> list[float]:
    """12-second (8-bar) 160 BPM dark industrial breakbeat & D-Phrygian distorted bass loop.

    At 160 BPM:
      - 1 beat (quarter note) = 0.375 s
      - 1 bar (4 beats)       = 1.500 s
      - 8 bars                = 12.000 s (exact integer cycle loop)
    """
    duration = 12.0
    count = _frame_count(duration, sample_rate)
    rng = random.Random(7007)
    values: list[float] = [0.0] * count

    step_dur = 0.375 / 4.0  # 16th-note grid = 0.09375 s (128 steps in 12s)
    # 16-step industrial breakbeat pattern (amen/cyberpunk syncopation)
    kick_steps  = {0, 2, 7, 10}
    snare_steps = {4, 12, 15}
    hat_steps   = {0, 2, 4, 6, 8, 9, 10, 12, 14, 15}

    # D-Phrygian industrial bass riff (D1=36.71Hz, Eb1=38.89Hz, F1=43.65Hz, G1=49.00Hz, A1=55.00Hz)
    bass_notes = [
        36.71, 36.71, 36.71, 38.89,
        36.71, 36.71, 43.65, 38.89,
        36.71, 36.71, 36.71, 49.00,
        43.65, 38.89, 55.00, 38.89,
    ]

    bass_phase = 0.0
    sub_phase = 0.0
    lp_snare = 0.0
    prev_noise = 0.0

    for index in range(count):
        t = index / sample_rate
        total_step = int(t / step_dur)
        step_in_bar = total_step % 16
        bar_idx = (total_step // 16) % 8
        step_t = t - total_step * step_dur

        # 1. Punchy 160 BPM Industrial Kick
        kick = 0.0
        if step_in_bar in kick_steps:
            k_freq = 135.0 * math.exp(-step_t * 38.0) + 44.0
            kick = math.tanh(
                math.sin(_TWO_PI * k_freq * step_t) * math.exp(-step_t * 16.0) * 1.8
            ) * 0.62

        # 2. Dry Industrial Snare (mid-body + band-limited crack)
        snare = 0.0
        raw_n = rng.uniform(-1.0, 1.0)
        lp_snare = lp_snare * 0.58 + raw_n * 0.42
        if step_in_bar in snare_steps:
            amp = 0.52 if step_in_bar in (4, 12) else 0.30  # Ghost snare on step 15
            s_body = math.sin(_TWO_PI * 195.0 * step_t) * math.exp(-step_t * 32.0)
            s_snap = lp_snare * math.exp(-step_t * 26.0)
            snare = math.tanh((0.85 * s_body + 1.15 * s_snap) * 1.5) * amp

        # 3. Crisp Metallic Hi-Hat (soft high-pass, not piercing)
        hat = 0.0
        hp_n = raw_n - prev_noise
        prev_noise = raw_n
        if step_in_bar in hat_steps:
            hat = hp_n * math.exp(-step_t * 75.0) * 0.14

        # 4. Gritty FM/Reese Industrial Bassline (sidechained slightly under kick)
        note_freq = bass_notes[(step_in_bar // 2 + (bar_idx % 2) * 8) % len(bass_notes)]
        bass_phase += _TWO_PI * note_freq / sample_rate
        sub_phase += _TWO_PI * (note_freq * 2.005) / sample_rate
        sidechain = 0.35 + 0.65 * (1.0 - math.exp(-step_t * 22.0)) if step_in_bar in kick_steps else 1.0
        bass_env = math.exp(-step_t * 7.5) * sidechain
        fm_mod = math.sin(sub_phase) * 0.65
        bass = math.tanh((math.sin(bass_phase + fm_mod) + 0.5 * math.sin(bass_phase)) * 1.6) * 0.34 * bass_env

        values[index] = math.tanh((kick + snare + hat + bass) * 1.15)
    return _finalize(values, 0.88)


_BUILDERS = {
    "shoot": _shoot,
    "wall_hit": _wall_hit,
    "hit": _hit,
    "headshot": _headshot,
    "empty": _empty,
    "explosion": _explosion,
    "pickup": _pickup,
    "death": _death,
    "music": _music,
}


def generate_all(directory: Path = AUDIO_DIRECTORY, *, overwrite: bool = False) -> list[Path]:
    """Generate the placeholder WAV set inside *directory*.

    When *overwrite* is False, only missing or empty (0-byte) files are created;
    pass ``overwrite=True`` to regenerate the full industrial audio suite.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in EXPECTED_FILES:
        path = directory / f"{name}.wav"
        if overwrite or not path.exists() or path.stat().st_size <= 44:
            samples = _BUILDERS[name](SAMPLE_RATE)
            _write_wav(path, samples, SAMPLE_RATE)
        written.append(path)
    return written


if __name__ == "__main__":
    created = generate_all(overwrite=True)
    for item in created:
        print(f"Wrote {item.relative_to(PROJECT_ROOT)} ({item.stat().st_size} bytes)")
