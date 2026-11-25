import unittest

from src.game.hud import HUD
from src.game.sprite_renderer import SpriteTexture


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
    def test_rounds_drain_from_alternating_sides(self) -> None:
        hud = HUD.__new__(HUD)
        hud.screen_width = 1280
        hud.screen_height = 720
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
            self.assertGreater(drawn[-1][1], hud.screen_width / 2)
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


if __name__ == "__main__":
    unittest.main()
