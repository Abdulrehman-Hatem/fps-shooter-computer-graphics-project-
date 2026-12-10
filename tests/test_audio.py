"""Tests for the silent audio fallback and placeholder WAV generator."""

import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from src.game.core.audio import Audio
from tools.generate_placeholders import EXPECTED_FILES, generate_all


class AudioFallbackTests(unittest.TestCase):
    def test_disabled_audio_never_raises(self) -> None:
        audio = Audio(enabled=False)

        self.assertFalse(audio.available)
        audio.play("shoot")
        audio.play("missing_sound")
        audio.play_music()
        audio.play_music("music", loop=False)
        audio.set_volumes(0.4, 0.5, 0.6)
        audio.stop_music()
        audio.close()
        audio.close()

        self.assertFalse(audio.available)

    def test_mixer_yields_audio_for_every_callback_request(self) -> None:
        audio = Audio(enabled=False)
        generator = audio._mix_generator()
        next(generator)

        with mock.patch.object(
            audio,
            "_mix",
            side_effect=[b"first", b"second"],
        ) as mix:
            self.assertEqual(generator.send(128), b"first")
            self.assertEqual(generator.send(256), b"second")

        self.assertEqual(
            [call.args[0] for call in mix.call_args_list],
            [128, 256],
        )


class PlaceholderGeneratorTests(unittest.TestCase):
    def test_generates_valid_wav_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir) / "audio"
            written = generate_all(directory)

            self.assertEqual(
                [path.name for path in written],
                [f"{name}.wav" for name in EXPECTED_FILES],
            )

            for name in EXPECTED_FILES:
                path = directory / f"{name}.wav"
                self.assertTrue(path.is_file(), name)
                self.assertGreater(path.stat().st_size, 44, name)

                data = path.read_bytes()
                self.assertEqual(data[:4], b"RIFF", name)
                self.assertEqual(data[8:12], b"WAVE", name)

                with wave.open(str(path), "rb") as handle:
                    self.assertEqual(handle.getnchannels(), 1, name)
                    self.assertEqual(handle.getsampwidth(), 2, name)
                    self.assertEqual(handle.getframerate(), 44100, name)
                    self.assertGreater(handle.getnframes(), 0, name)


if __name__ == "__main__":
    unittest.main()
