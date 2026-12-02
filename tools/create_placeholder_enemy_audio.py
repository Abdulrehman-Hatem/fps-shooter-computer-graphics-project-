#!/usr/bin/env python3
"""Create minimal placeholder WAV files for enemy audio (one per enemy type)."""

import wave
import struct
import math
from pathlib import Path

SAMPLE_RATE = 44100
DURATION = 0.5  # Short placeholder
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"

def write_wav(path: Path, samples):
    samples = [max(-1.0, min(1.0, s)) for s in samples]
    int_samples = [int(s * 32767) for s in samples]
    with wave.open(str(path), 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(struct.pack(f'<{len(int_samples)}h', *int_samples))

def generate_tone(freq, duration, sample_rate, fade=True):
    length = int(duration * sample_rate)
    t = [i / sample_rate for i in range(length)]
    samples = [math.sin(2 * math.pi * freq * ti) * 0.3 for ti in t]
    if fade:
        fade_len = min(int(0.05 * sample_rate), length // 2)
        for i in range(fade_len):
            samples[i] *= i / fade_len
            samples[-1 - i] *= i / fade_len
    return samples

# Development placeholders only. These never overwrite authored audio.
placeholders = {
    "melee_attack.wav": 150,   # Low thud
    "ranged_attack.wav": 800,  # High pew
    "exploder_attack.wav": 80, # Low boom
}

for name, freq in placeholders.items():
    path = OUTPUT_DIR / name
    if path.exists():
        print(f"Skipped {name} (already exists)")
        continue
    samples = generate_tone(freq, 0.3, SAMPLE_RATE)
    write_wav(path, samples)
    print(f"Created {name}")

print("\nDone. Enemy audio placeholders created.")
print("Set ENEMY_AUDIO_ENABLED = True in app.py to hear enemy audio.")