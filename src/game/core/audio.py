"""Small real-time audio layer with a silent fallback.

The game can call :class:`Audio` unconditionally.  If ``miniaudio`` is
missing, no output device is available, or a WAV file cannot be decoded, the
object simply reports ``available is False`` (or skips the missing sound) and
every playback call becomes a no-op.

WAV files are looked up in ``assets/audio/<name>.wav`` (and enemy cues also
support randomized multi-variant playback from
``assets/audio/enemies/<kind>/<event>_0*.wav``).  All decoded clips are
normalised to 16-bit stereo at 44.1 kHz so the mixer callback can sum voices
without doing any conversion.
"""

from __future__ import annotations

import random
import threading
import warnings
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generator

PROJECT_ROOT = Path(__file__).resolve().parents[3]
AUDIO_DIRECTORY = PROJECT_ROOT / "assets" / "audio"

SAMPLE_RATE = 44100
CHANNELS = 2
MAX_VOICES = 20
_MIX_SCALE = 4096


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    """Clamp *value* into the inclusive range ``[low, high]``."""
    return max(low, min(high, float(value)))


def _clamp_sample(value: int) -> int:
    """Clip an integer PCM sample to the signed 16-bit range."""
    if value > 32767:
        return 32767
    if value < -32768:
        return -32768
    return value


@dataclass
class _Clip:
    """Decoded 16-bit stereo PCM samples plus their frame count."""

    samples: array
    frames: int


@dataclass
class _Voice:
    """One active playback cursor into a decoded clip."""

    clip: _Clip
    position: int = 0
    looping: bool = False
    music: bool = False
    enemy: bool = False
    gain: float = 1.0


class Audio:
    """Best-effort sound effects, enemy cues, and music playback.

    Parameters match the persisted settings and are clamped to ``[0, 1]``.
    Construction never raises: when ``enabled`` is false, miniaudio is not
    installed, or the output device cannot be opened, ``available`` stays
    ``False`` and all public methods are harmless no-ops.
    """

    def __init__(
        self,
        enabled: bool = True,
        sfx_volume: float = 0.9,
        music_volume: float = 0.6,
        master_volume: float = 0.8,
        enemy_volume: float = 0.8,
    ) -> None:
        self.available = False
        self.enabled = bool(enabled)
        self.error: str | None = None
        self.master_volume = _clamp(master_volume)
        self.music_volume = _clamp(music_volume)
        self.sfx_volume = _clamp(sfx_volume)
        self.enemy_volume = _clamp(enemy_volume)

        self._lock = threading.Lock()
        self._voices: list[_Voice] = []
        self._music: _Voice | None = None
        self._clips: dict[str, _Clip | None] = {}
        self._variant_cache: dict[str, list[str]] = {}
        self._last_variant: dict[str, str] = {}
        self._rng = random.Random()
        self._miniaudio: Any = None
        self._device: Any = None
        self._generator: Generator[bytes | None, int, None] | None = None

        if not self.enabled:
            return

        device = None
        try:
            import miniaudio  # type: ignore[import-not-found]

            self._miniaudio = miniaudio
            generator = self._mix_generator()
            next(generator)  # Prime the generator at its first ``yield``.
            device = miniaudio.PlaybackDevice(
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=CHANNELS,
                sample_rate=SAMPLE_RATE,
                buffersize_msec=100,
            )
            device.start(generator)
        except Exception as error:
            # Missing module, missing backend/device, unsupported platform...
            # The game keeps running silently.
            self.error = str(error)
            warnings.warn(
                f"Audio output disabled: {error}",
                RuntimeWarning,
                stacklevel=2,
            )
            self._miniaudio = None
            if device is not None:
                try:
                    device.close()
                except Exception:
                    pass
            self._device = None
            self._generator = None
            return

        self._device = device
        self._generator = generator
        self.available = True

    # ------------------------------------------------------------------
    # Public playback API
    # ------------------------------------------------------------------
    def play(self, name: str) -> None:
        """Play a one-shot sound effect, ignoring unknown or missing names."""
        if not self.available:
            return
        clip = self._load_clip(name)
        if clip is None:
            return
        with self._lock:
            while len(self._voices) >= MAX_VOICES:
                self._voices.pop(0)
            self._voices.append(_Voice(clip))

    def play_enemy(self, name: str, gain: float = 1.0) -> None:
        """Play an enemy cue on the dedicated enemy volume channel.

        Automatically picks a randomized variant from
        ``assets/audio/enemies/<kind>/<event>_0*.wav`` when available,
        falling back to ``assets/audio/<name>.wav``.
        """
        if not self.available or self.enemy_volume <= 0.0:
            return
        chosen = self._pick_enemy_variant(name)
        clip = self._load_clip(chosen)
        if clip is None and chosen != name:
            clip = self._load_clip(name)
        if clip is None:
            return
        clamped_gain = _clamp(gain, 0.0, 1.5)
        with self._lock:
            while len(self._voices) >= MAX_VOICES:
                self._voices.pop(0)
            self._voices.append(_Voice(clip, enemy=True, gain=clamped_gain))

    def play_music(self, name: str = "music", loop: bool = True) -> None:
        """Start (or replace) the music track, looping by default."""
        if not self.available:
            return
        clip = self._load_clip(name)
        if clip is None:
            return
        with self._lock:
            self._music = _Voice(clip, looping=bool(loop), music=True)

    def stop_music(self) -> None:
        """Stop the current music track, if any."""
        with self._lock:
            self._music = None

    def set_volumes(
        self,
        master: float,
        music: float,
        sfx: float,
        enemy: float | None = None,
    ) -> None:
        """Update master, music, SFX, and optional enemy volumes (0..1)."""
        self.master_volume = _clamp(master)
        self.music_volume = _clamp(music)
        self.sfx_volume = _clamp(sfx)
        if enemy is not None:
            self.enemy_volume = _clamp(enemy)

    def close(self) -> None:
        """Stop the device and release every voice.  Safe to call twice."""
        device = self._device
        self._device = None
        self._generator = None
        self.available = False
        with self._lock:
            self._voices.clear()
            self._music = None
        if device is not None:
            try:
                device.close()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Asset loading
    # ------------------------------------------------------------------
    def _pick_enemy_variant(self, name: str) -> str:
        """Resolve ``<kind>_<event>`` to a randomized variant under ``enemies/``."""
        if name not in self._variant_cache:
            variants: list[str] = []
            parts = name.split("_", 1)
            if len(parts) == 2:
                kind, event = parts
                folder = AUDIO_DIRECTORY / "enemies" / kind
                if folder.is_dir():
                    for path in sorted(folder.glob(f"{event}_*.wav")):
                        rel = path.relative_to(AUDIO_DIRECTORY).with_suffix("")
                        variants.append(rel.as_posix())
            self._variant_cache[name] = variants

        variants = self._variant_cache[name]
        if not variants:
            return name
        if len(variants) == 1:
            return variants[0]
        last = self._last_variant.get(name)
        pool = [v for v in variants if v != last] or variants
        chosen = self._rng.choice(pool)
        self._last_variant[name] = chosen
        return chosen

    def _load_clip(self, name: str) -> _Clip | None:
        """Decode ``assets/audio/<name>.wav`` once, caching failures too."""
        if name in self._clips:
            return self._clips[name]

        clip: _Clip | None = None
        miniaudio = self._miniaudio
        if miniaudio is not None:
            path = AUDIO_DIRECTORY / f"{name}.wav"
            try:
                if path.is_file():
                    decoded = miniaudio.decode_file(
                        str(path),
                        output_format=miniaudio.SampleFormat.SIGNED16,
                        nchannels=CHANNELS,
                        sample_rate=SAMPLE_RATE,
                    )
                    samples = decoded.samples
                    if len(samples) >= CHANNELS:
                        clip = _Clip(samples, len(samples) // CHANNELS)
            except Exception as error:
                warnings.warn(
                    f"Could not decode audio clip '{name}' at {path}: {error}",
                    RuntimeWarning,
                    stacklevel=2,
                )
                clip = None

        self._clips[name] = clip
        if miniaudio is not None and clip is None and not path.is_file():
            warnings.warn(
                f"Audio clip '{name}' is missing: {path}",
                RuntimeWarning,
                stacklevel=2,
            )
        return clip

    # ------------------------------------------------------------------
    # Mixer
    # ------------------------------------------------------------------
    def _mix_generator(self) -> Generator[bytes | None, int, None]:
        """Generator callback expected by ``miniaudio.PlaybackDevice``."""
        frames = yield
        while True:
            if not frames or frames <= 0:
                data = b""
            else:
                frame_count = int(frames)
                try:
                    data = self._mix(frame_count)
                except Exception:
                    data = b"\x00" * (frame_count * CHANNELS * 2)
            frames = yield data

    def _mix(self, frames: int) -> bytes:
        """Mix all active voices into interleaved signed 16-bit stereo bytes."""
        left = [0] * frames
        right = [0] * frames

        with self._lock:
            master = self.master_volume
            if self._music is not None:
                self._mix_voice(
                    self._music,
                    frames,
                    master * self.music_volume,
                    left,
                    right,
                )
                if (
                    not self._music.looping
                    and self._music.position >= self._music.clip.frames
                ):
                    self._music = None
            for voice in self._voices:
                channel_vol = self.enemy_volume if voice.enemy else self.sfx_volume
                self._mix_voice(
                    voice,
                    frames,
                    master * channel_vol * voice.gain,
                    left,
                    right,
                )
            self._voices = [
                voice
                for voice in self._voices
                if voice.looping or voice.position < voice.clip.frames
            ]

        output = array("h", [0]) * (frames * CHANNELS)
        for index in range(frames):
            output[index * 2] = _clamp_sample(left[index])
            output[index * 2 + 1] = _clamp_sample(right[index])
        return output.tobytes()

    @staticmethod
    def _mix_voice(
        voice: _Voice,
        frames: int,
        gain: float,
        left: list[int],
        right: list[int],
    ) -> None:
        """Add one voice into the float-free integer mix buffers."""
        fixed_gain = int(_clamp(gain) * _MIX_SCALE)
        if fixed_gain <= 0:
            return
        samples = voice.clip.samples
        total = voice.clip.frames
        position = voice.position
        for index in range(frames):
            if position >= total:
                if not voice.looping:
                    break
                position = 0
            base = position * CHANNELS
            left[index] += (samples[base] * fixed_gain) >> 12
            right[index] += (samples[base + 1] * fixed_gain) >> 12
            position += 1
        voice.position = position
