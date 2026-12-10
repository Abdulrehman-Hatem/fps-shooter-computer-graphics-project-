import unittest
from unittest.mock import Mock

from src.game.rendering.hud import HUD
from src.game.rendering.sprite_renderer import SpriteTexture


class RecordingSpriteRenderer:
    def __init__(self) -> None:
        self.drawn_sprites = []

    def draw_sprite(
        self,
        texture: SpriteTexture,
        x: float,
        y: float,
        width: float,
        height: float,
    ) -> None:
        self.drawn_sprites.append((texture, x, y, width, height))


class HUDTests(unittest.TestCase):
    def test_results_include_optional_best_time(self) -> None:
        hud = HUD.__new__(HUD)
        hud.sprite_renderer = Mock()
        hud.sprite_renderer.load_text_texture.side_effect = (
            lambda text, *args, **kwargs: text
        )

        hud.show_results(
            elapsed_seconds=65.5,
            kills=3,
            hits=2,
            shots=4,
            best_seconds=60.0,
            is_new_best=True,
        )

        self.assertEqual(
            hud._results_textures,
            (
                "LEVEL COMPLETE",
                "TIME 1:05.5",
                "KILLS 3   ACCURACY 50%",
                "NEW BEST 1:00.0",
                "T RESTART   M MAIN MENU",
            ),
        )

    def test_results_without_record_omit_best_time(self) -> None:
        hud = HUD.__new__(HUD)
        hud.sprite_renderer = Mock()
        hud.sprite_renderer.load_text_texture.side_effect = (
            lambda text, *args, **kwargs: text
        )

        hud.show_results(65.5, 3, 2, 4)

        self.assertEqual(
            hud._results_textures,
            (
                "LEVEL COMPLETE",
                "TIME 1:05.5",
                "KILLS 3   ACCURACY 50%",
                "T RESTART   M MAIN MENU",
            ),
        )

    def test_results_offer_next_level_when_available(self) -> None:
        hud = HUD.__new__(HUD)
        hud.sprite_renderer = Mock()
        hud.sprite_renderer.load_text_texture.side_effect = (
            lambda text, *args, **kwargs: text
        )

        hud.show_results(65.5, 3, 2, 4, has_next_level=True)

        self.assertEqual(
            hud._results_textures[-1],
            "T RESTART   N NEXT LEVEL   M MAIN MENU",
        )

    def test_empty_ammo_has_specific_death_title(self) -> None:
        hud = HUD.__new__(HUD)
        hud._death_textures = {}
        hud.sprite_renderer = Mock()
        hud.sprite_renderer.load_text_texture.side_effect = (
            lambda text, *args, **kwargs: text
        )

        hud._death_overlay_textures("out_of_ammo")

        self.assertEqual(
            hud._death_textures["OUT OF AMMO"],
            ("OUT OF AMMO", "T RESTART   M MAIN MENU"),
        )

    def test_rounds_drain_from_alternating_sides(self) -> None:
        hud = HUD.__new__(HUD)
        hud.screen_width = 1280
        hud.screen_height = 720
        hud.use_3d_revolver = False  # Use 2D fallback for tests
        hud.sprite_renderer = RecordingSpriteRenderer()
        hud.bullet = SpriteTexture(1, 445, 909)
        hud.bullet_empty = SpriteTexture(2, 445, 909)
        hud.gun_idle = SpriteTexture(3, 814, 635)
        hud.gun_shoot = SpriteTexture(4, 1004, 986)

        drain_order = (0, 5, 1, 4, 2, 3)
        for current_ammo in range(7):
            hud.sprite_renderer.drawn_sprites.clear()
            hud.draw(current_ammo=current_ammo, is_shooting=False)

            spent_slots = set(drain_order[:6 - current_ammo])
            drawn = hud.sprite_renderer.drawn_sprites
            self.assertEqual(len(drawn), 7)
            self.assertEqual(
                [sprite[0].texture_id for sprite in drawn[:6]],
                [
                    2 if index in spent_slots else 1
                    for index in range(6)
                ],
            )
            self.assertEqual(drawn[-1][0].texture_id, 3)
            self.assertGreater(drawn[-1][1], 0.0)
            self.assertLess(
                drawn[-1][1] + drawn[-1][3],
                hud.screen_width,
            )
            self.assertAlmostEqual(
                drawn[-1][2] + drawn[-1][4],
                hud.screen_height,
            )

    def test_shooting_uses_fire_sprite(self) -> None:
        hud = HUD.__new__(HUD)
        hud.screen_width = 1280
        hud.screen_height = 720
        hud.use_3d_revolver = False  # Use 2D fallback for tests
        hud.sprite_renderer = RecordingSpriteRenderer()
        hud.bullet = SpriteTexture(1, 445, 909)
        hud.bullet_empty = SpriteTexture(2, 445, 909)
        hud.gun_idle = SpriteTexture(3, 814, 635)
        hud.gun_shoot = SpriteTexture(4, 1004, 986)

        hud.draw(current_ammo=6, is_shooting=True)

        self.assertEqual(
            hud.sprite_renderer.drawn_sprites[-1][0].texture_id,
            4,
        )

    def test_arm_is_larger_and_bullets_are_bigger_and_closer(self) -> None:
        hud = HUD.__new__(HUD)
        hud.screen_width = 1280
        hud.screen_height = 720
        hud.use_3d_revolver = False  # Use 2D fallback for tests
        hud.sprite_renderer = RecordingSpriteRenderer()
        hud.bullet = SpriteTexture(1, 445, 909)
        hud.bullet_empty = SpriteTexture(2, 445, 909)
        hud.gun_idle = SpriteTexture(3, 814, 635)
        hud.gun_shoot = SpriteTexture(4, 1004, 986)

        for is_shooting in (False, True):
            hud.sprite_renderer.drawn_sprites.clear()
            hud.draw(current_ammo=6, is_shooting=is_shooting)
            bullets = hud.sprite_renderer.drawn_sprites[:6]
            gun = hud.sprite_renderer.drawn_sprites[-1]

            self.assertAlmostEqual(bullets[0][4], 54.0 * 1.12)
            self.assertAlmostEqual(
                bullets[1][1] - (bullets[0][1] + bullets[0][3]),
                4.0,
            )
            self.assertAlmostEqual(gun[4], 720.0 * 0.70)


if __name__ == "__main__":
    unittest.main()
