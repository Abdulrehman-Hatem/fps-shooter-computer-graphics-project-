"""Generate deterministic placeholder WAV files for the game audio layer.

Usage::

    python tools/generate_placeholders.py

The generator only uses the Python standard library (``wave``, ``math``,
``struct`` and ``array``) and writes 16-bit mono 44.1 kHz WAV files into
``assets/audio``.  Every run replaces the files with identical output.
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


def _finalize(values: list[float], peak: float = 0.9) -> list[float]:
    """Scale a float signal so its absolute peak does not exceed *peak*."""
    highest = max((abs(value) for value in values), default=0.0)
    if highest <= peak or highest <= 0.0:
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
# Individual placeholder sounds
# ----------------------------------------------------------------------
def _shoot(sample_rate: int) -> list[float]:
    """Sharp click followed by a fast descending zap (~0.12 s)."""
    count = _frame_count(0.12, sample_rate)
    rng = random.Random(1001)
    values: list[float] = []
    phase = 0.0
    for index in range(count):
        time = index / sample_rate
        frequency = 1500.0 * math.exp(-time * 18.0) + 120.0
        phase += _TWO_PI * frequency / sample_rate
        click = rng.uniform(-1.0, 1.0) * math.exp(-time * 260.0)
        zap = math.sin(phase) * math.exp(-time * 28.0)
        values.append(0.45 * zap + 0.55 * click)
    return _finalize(values)


def _wall_hit(sample_rate: int) -> list[float]:
    """Dull low thud with a little noise (~0.10 s)."""
    count = _frame_count(0.10, sample_rate)
    rng = random.Random(2002)
    values: list[float] = []
    phase = 0.0
    for index in range(count):
        time = index / sample_rate
        frequency = 190.0 * math.exp(-time * 22.0) + 55.0
        phase += _TWO_PI * frequency / sample_rate
        thud = math.sin(phase) * math.exp(-time * 38.0)
        noise = rng.uniform(-1.0, 1.0) * math.exp(-time * 70.0)
        values.append(0.7 * thud + 0.3 * noise)
    return _finalize(values, 0.85)


def _hit(sample_rate: int) -> list[float]:
    """Short mid-register thump (~0.08 s)."""
    count = _frame_count(0.08, sample_rate)
    rng = random.Random(3003)
    values: list[float] = []
    phase = 0.0
    for index in range(count):
        time = index / sample_rate
        frequency = 420.0 * math.exp(-time * 24.0) + 150.0
        phase += _TWO_PI * frequency / sample_rate
        body = math.sin(phase) * math.exp(-time * 45.0)
        noise = rng.uniform(-1.0, 1.0) * math.exp(-time * 120.0)
        values.append(0.8 * body + 0.2 * noise)
    return _finalize(values, 0.85)


def _headshot(sample_rate: int) -> list[float]:
    """Bright high ping (~0.18 s)."""
    count = _frame_count(0.18, sample_rate)
    values: list[float] = []
    for index in range(count):
        time = index / sample_rate
        envelope = math.exp(-time * 22.0)
        tone = (
            math.sin(_TWO_PI * 2200.0 * time)
            + 0.55 * math.sin(_TWO_PI * 3300.0 * time)
        )
        values.append(0.6 * tone * envelope)
    return _finalize(values, 0.8)


def _empty(sample_rate: int) -> list[float]:
    """Dry, high-passed click (~0.06 s)."""
    count = _frame_count(0.06, sample_rate)
    rng = random.Random(4004)
    values: list[float] = []
    previous = 0.0
    for index in range(count):
        time = index / sample_rate
        noise = rng.uniform(-1.0, 1.0)
        high_passed = noise - previous
        previous = noise
        values.append(0.8 * high_passed * math.exp(-time * 150.0))
    return _finalize(values, 0.75)


def _explosion(sample_rate: int) -> list[float]:
    """Filtered noise burst with a low rumble (~0.5 s)."""
    count = _frame_count(0.5, sample_rate)
    rng = random.Random(5005)
    values: list[float] = []
    filtered = 0.0
    for index in range(count):
        time = index / sample_rate
        filtered = filtered * 0.90 + rng.uniform(-1.0, 1.0) * 0.10
        body = filtered * 3.2 * math.exp(-time * 6.0)
        rumble = math.sin(_TWO_PI * (70.0 * math.exp(-time * 4.0) + 40.0) * time)
        values.append(body + 0.45 * rumble * math.exp(-time * 5.0))
    return _finalize(values, 0.95)


def _pickup(sample_rate: int) -> list[float]:
    """Two short rising tones (~0.15 s)."""
    count = _frame_count(0.15, sample_rate)
    values: list[float] = []
    for index in range(count):
        time = index / sample_rate
        if time < 0.075:
            local = time / 0.075
            frequency = 660.0
        else:
            local = (time - 0.075) / 0.075
            frequency = 990.0
        envelope = math.sin(math.pi * min(1.0, local)) ** 2
        values.append(0.55 * math.sin(_TWO_PI * frequency * time) * envelope)
    return _finalize(values, 0.8)


def _death(sample_rate: int) -> list[float]:
    """Long low descending tone (~0.6 s)."""
    count = _frame_count(0.6, sample_rate)
    values: list[float] = []
    phase = 0.0
    for index in range(count):
        time = index / sample_rate
        frequency = 300.0 * math.exp(-time * 3.0) + 55.0
        phase += _TWO_PI * frequency / sample_rate
        tremolo = 0.75 + 0.25 * math.sin(_TWO_PI * 7.0 * time)
        envelope = math.exp(-time * 3.0)
        values.append(0.6 * math.sin(phase) * envelope * tremolo)
    return _finalize(values, 0.85)


def _music(sample_rate: int) -> list[float]:
    """Eight-second dark industrial pulse designed to loop cleanly.

    The 55 Hz drone completes an integer number of cycles over 8 seconds and
    every percussive hit decays to near silence before the loop point.
    """
    duration = 8.0
    count = _frame_count(duration, sample_rate)
    rng = random.Random(7007)
    values: list[float] = [0.0] * count
    previous_noise = 0.0
    for index in range(count):
        time = index / sample_rate

        drone = 0.22 * math.sin(_TWO_PI * 55.0 * time)
        drone += 0.08 * math.sin(_TWO_PI * 110.0 * time)
        drone += 0.04 * math.sin(_TWO_PI * 165.0 * time)

        kick_time = time % 0.5
        kick = 0.0
        if kick_time < 0.45:
            kick_envelope = math.exp(-kick_time * 15.0)
            kick = 0.55 * kick_envelope * math.sin(_TWO_PI * 60.0 * kick_time)
            kick += 0.25 * math.exp(-kick_time * 90.0) * math.sin(
                _TWO_PI * 180.0 * kick_time
            )

        hat_time = (time + 0.125) % 0.25
        noise = rng.uniform(-1.0, 1.0)
        high_passed = noise - previous_noise
        previous_noise = noise
        hat = 0.10 * high_passed * math.exp(-hat_time * 110.0)

        values[index] = drone + kick + hat
    return _finalize(values, 0.85)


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


def generate_all(
    directory: Path = AUDIO_DIRECTORY,
    sample_rate: int = SAMPLE_RATE,
) -> list[Path]:
    """Generate every placeholder sound into *directory* and return the paths."""
    directory = Path(directory)
    written: list[Path] = []
    for name in EXPECTED_FILES:
        path = directory / f"{name}.wav"
        _write_wav(path, _BUILDERS[name](sample_rate), sample_rate)
        written.append(path)
    return written


def main() -> int:
    """Generate the placeholders in the project's ``assets/audio`` folder."""
    for path in generate_all():
        print(f"wrote {path.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
