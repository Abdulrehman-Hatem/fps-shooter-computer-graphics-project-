"""HUD layout and sprite selection."""

from pathlib import Path

from src.game.sprite_renderer import SpriteRenderer, SpriteTexture


class HUD:
    """Draw the revolver and its six-round ammunition display."""

    _BULLET_HEIGHTS = (54.0, 72.0, 90.0, 90.0, 72.0, 54.0)
    _BULLET_GAP = 4.0
    _BULLET_SIZE_SCALE = 1.12
    _BULLET_TOP = 18.0
    _DRAIN_ORDER = (0, 5, 1, 4, 2, 3)
    _GUN_HEIGHT_RATIO = 0.70
    _GUN_MARGIN_RATIO = 0.02

    def __init__(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = max(screen_width, 1)
        self.screen_height = max(screen_height, 1)
        self.sprite_renderer = SpriteRenderer(
            self.screen_width,
            self.screen_height,
        )
        self.gun_idle = self.sprite_renderer.load_texture(
            Path("assets/textures/gun_idle.png")
        )
        self.gun_shoot = self.sprite_renderer.load_texture(
            Path("assets/textures/gun_shoot.png")
        )
        self.bullet = self.sprite_renderer.load_texture(
            Path("assets/textures/bullet.png")
        )
        self.bullet_empty = self.sprite_renderer.load_texture(
            Path("assets/textures/bullet_not.png")
        )

    def resize(self, width: int, height: int) -> None:
        self.screen_width = max(width, 1)
        self.screen_height = max(height, 1)
        self.sprite_renderer.resize(width, height)

    def draw(self, current_ammo: int, is_shooting: bool) -> None:
        if not 0 <= current_ammo <= len(self._BULLET_HEIGHTS):
            raise ValueError("Current ammo must be between 0 and 6")

        scale = self.screen_height / 720.0
        heights = [
            height * scale * self._BULLET_SIZE_SCALE
            for height in self._BULLET_HEIGHTS
        ]
        widths = [
            height * self.bullet.width / self.bullet.height
            for height in heights
        ]
        gap = self._BULLET_GAP * scale
        row_width = sum(widths) + gap * (len(widths) - 1)
        x = (self.screen_width - row_width) / 2.0
        max_height = max(heights)
        spent_slots = set(
            self._DRAIN_ORDER[:len(self._BULLET_HEIGHTS) - current_ammo]
        )

        for index, (width, height) in enumerate(zip(widths, heights)):
            texture = (
                self.bullet_empty if index in spent_slots else self.bullet
            )
            y = self._BULLET_TOP * scale + (max_height - height) * 0.5
            self.sprite_renderer.draw_sprite(texture, x, y, width, height)
            x += width + gap

        gun = self.gun_shoot if is_shooting else self.gun_idle
        gun_height = self.screen_height * self._GUN_HEIGHT_RATIO
        gun_width = gun_height * gun.width / gun.height
        gun_margin = (
            min(self.screen_width, self.screen_height)
            * self._GUN_MARGIN_RATIO
        )
        gun_x = self.screen_width - gun_width - gun_margin
        gun_y = self.screen_height - gun_height
        self.sprite_renderer.draw_sprite(
            gun,
            gun_x,
            gun_y,
            gun_width,
            gun_height,
        )
