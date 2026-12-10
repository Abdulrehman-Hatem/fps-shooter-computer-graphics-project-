"""Logic checks for the visual feedback helpers (no GL context required)."""

import unittest

import glm

from src.game.rendering.visual_feedback import (
    BloodDecal,
    HitMarker,
    HitMarkerSystem,
    ScreenShakeManager,
)


class _RecordingSpriteRenderer:
    """Minimal stand-in that records sprite quads instead of drawing them."""

    def __init__(self, width: int, height: int) -> None:
        self.screen_width = width
        self.screen_height = height
        self.calls: list[tuple[float, float, float, float]] = []

    def resize(self, width: int, height: int) -> None:
        self.screen_width = max(width, 1)
        self.screen_height = max(height, 1)

    def draw_sprite(self, texture, x, y, width, height, tint=(1.0, 1.0, 1.0, 1.0)):
        self.calls.append((x, y, width, height))


class ScreenShakeTests(unittest.TestCase):
    def test_trauma_is_clamped_and_decays(self) -> None:
        shake = ScreenShakeManager()
        shake.add_trauma(0.8)
        shake.add_trauma(0.8)

        self.assertEqual(shake.trauma, 1.0)

        shake.update(0.1)

        self.assertAlmostEqual(shake.trauma, 1.0 - 3.5 * 0.1)

    def test_trauma_never_goes_negative(self) -> None:
        shake = ScreenShakeManager()
        shake.add_trauma(0.2)

        shake.update(10.0)

        self.assertEqual(shake.trauma, 0.0)

    def test_no_offset_without_trauma(self) -> None:
        shake = ScreenShakeManager()

        self.assertEqual(glm.length(shake.get_shake_offset()), 0.0)
        self.assertEqual(shake.get_shake_rotation(), 0.0)

    def test_offset_scales_with_trauma(self) -> None:
        shake = ScreenShakeManager()
        shake.trauma = 1.0
        strong = abs(shake.get_shake_offset().x)

        shake.trauma = 0.5
        weak = abs(shake.get_shake_offset().x)

        self.assertLess(weak, strong)


class HitMarkerLayoutTests(unittest.TestCase):
    def _marker_system(self, width: int, height: int) -> HitMarkerSystem:
        system = object.__new__(HitMarkerSystem)
        system.sprite_renderer = _RecordingSpriteRenderer(width, height)
        system.screen_width = width
        system.screen_height = height
        system.body_tex = object()
        system.headshot_tex = object()
        system.kill_tex = object()
        system.markers = [HitMarker("headshot", 0.25, 0.25)]
        return system

    def test_headshot_marker_stays_centred_after_a_window_resize(self) -> None:
        system = self._marker_system(1280, 720)
        for width, height in ((1280, 720), (1920, 1080), (960, 600)):
            with self.subTest(size=(width, height)):
                system.sprite_renderer.resize(width, height)
                system.draw()
                x, y, size, _ = system.sprite_renderer.calls[-1]
                self.assertAlmostEqual(x + size * 0.5, width * 0.5)
                self.assertAlmostEqual(y + size * 0.5, height * 0.5)

    def test_resize_clamps_to_positive_pixels(self) -> None:
        system = self._marker_system(1280, 720)
        system.resize(0, -5)
        self.assertEqual(system.screen_width, 1)
        self.assertEqual(system.screen_height, 1)


class BloodDecalTests(unittest.TestCase):
    def test_alpha_tracks_life(self) -> None:
        decal = BloodDecal(
            position=glm.vec3(0.0),
            normal=glm.vec3(0.0, 1.0, 0.0),
            rotation=0.0,
            scale=1.0,
            life=20.0,
        )

        self.assertAlmostEqual(decal.alpha, 20.0 / 25.0)

        decal.life = 0.0

        self.assertEqual(decal.alpha, 0.0)

    def test_alpha_is_clamped_to_one(self) -> None:
        decal = BloodDecal(
            position=glm.vec3(0.0),
            normal=glm.vec3(0.0, 1.0, 0.0),
            rotation=0.0,
            scale=1.0,
            life=100.0,
        )

        self.assertEqual(decal.alpha, 1.0)


if __name__ == "__main__":
    unittest.main()
