"""Logic checks for the visual feedback helpers (no GL context required)."""

import unittest

import glm

from src.game.visual_feedback import BloodDecal, ScreenShakeManager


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
