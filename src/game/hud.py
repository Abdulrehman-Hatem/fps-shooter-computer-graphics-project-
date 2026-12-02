"""HUD layout and sprite selection."""

from pathlib import Path

from src.game.sprite_renderer import SpriteRenderer, SpriteTexture
from src.game.revolver_viewmodel_3d import RevolverViewModel3D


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
        # 3D Revolver Viewmodel
        self.revolver_3d = RevolverViewModel3D()
        self.use_3d_revolver = True

        # Legacy 2D sprites (kept for fallback/ammo display)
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
        self.solid = self.sprite_renderer.load_solid_texture()
        self._death_textures: dict[
            str,
            tuple[SpriteTexture, SpriteTexture],
        ] = {}
        self._results_textures: tuple[SpriteTexture, ...] | None = None
        self._controls_textures: tuple[SpriteTexture, ...] | None = None
        self._text_cache: dict[tuple, SpriteTexture] = {}

    def _text(
        self,
        text: str,
        size: int,
        color: tuple[int, int, int, int] = (255, 255, 255, 255),
        stroke_width: int = 2,
    ) -> SpriteTexture:
        """Cache dynamically generated HUD strings by content and style."""
        key = (text, size, color, stroke_width)
        texture = self._text_cache.get(key)
        if texture is None:
            texture = self.sprite_renderer.load_text_texture(
                text,
                size,
                color=color,
                stroke_color=(0, 0, 0, 255),
                stroke_width=stroke_width,
            )
            self._text_cache[key] = texture
        return texture

    def show_results(
        self,
        elapsed_seconds: float,
        kills: int,
        hits: int,
        shots: int,
        best_seconds: float | None = None,
        is_new_best: bool = False,
        has_next_level: bool = False,
    ) -> None:
        """Build the end-of-level result textures exactly once."""
        minutes = int(elapsed_seconds) // 60
        seconds = elapsed_seconds - minutes * 60
        accuracy = (hits / shots * 100.0) if shots else 0.0
        best_line = None
        if best_seconds is not None:
            best_minutes = int(best_seconds) // 60
            best_remainder = best_seconds - best_minutes * 60
            label = "NEW BEST" if is_new_best else "BEST"
            best_line = f"{label} {best_minutes}:{best_remainder:04.1f}"
        textures = [
            self.sprite_renderer.load_text_texture(
                "LEVEL COMPLETE",
                64,
                color=(238, 238, 238, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=4,
            ),
            self.sprite_renderer.load_text_texture(
                f"TIME {minutes}:{seconds:04.1f}",
                34,
                color=(215, 32, 32, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=2,
            ),
            self.sprite_renderer.load_text_texture(
                f"KILLS {kills}   ACCURACY {accuracy:.0f}%",
                28,
                color=(225, 225, 225, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=2,
            ),
        ]
        if best_line is not None:
            textures.append(
                self.sprite_renderer.load_text_texture(
                    best_line,
                    24,
                    color=(225, 225, 225, 255),
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=2,
                )
            )
        prompt = (
            "T RESTART   N NEXT LEVEL   M MAIN MENU"
            if has_next_level
            else "T RESTART   M MAIN MENU"
        )
        textures.append(
            self.sprite_renderer.load_text_texture(
                prompt,
                22,
                color=(190, 190, 190, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=2,
            ),
        )
        self._results_textures = tuple(textures)

    def _death_overlay_textures(
        self,
        death_reason: str | None,
    ) -> tuple[SpriteTexture, SpriteTexture]:
        """Build the death-screen text once, after the GL context exists."""
        title_text = (
            "OUT OF AMMO"
            if death_reason == "out_of_ammo"
            else "YOU DIED"
        )
        if title_text not in self._death_textures:
            self._death_textures[title_text] = (
                self.sprite_renderer.load_text_texture(
                    title_text,
                    84,
                    color=(210, 24, 24, 255),
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=5,
                ),
                self.sprite_renderer.load_text_texture(
                    "T RESTART   M MAIN MENU",
                    26,
                    color=(235, 235, 235, 255),
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=2,
                ),
            )
        return self._death_textures[title_text]

    def resize(self, width: int, height: int) -> None:
        self.screen_width = max(width, 1)
        self.screen_height = max(height, 1)
        self.sprite_renderer.resize(width, height)

    def draw(
        self,
        current_ammo: int,
        is_shooting: bool,
        is_dead: bool = False,
        is_complete: bool = False,
        show_stats: bool = False,
        health: float = 100.0,
        dash_charges: int = 2,
        elapsed_seconds: float = 0.0,
        death_reason: str | None = None,
        controls_card_timer: float = 0.0,
        proj_matrix=None,
        player_move_speed: float = 0.0,
        dt: float = 0.0,
    ) -> None:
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

        # Draw 3D Revolver Viewmodel
        if self.use_3d_revolver and proj_matrix is not None:
            self.revolver_3d.update(dt, player_move_speed)
            # Trigger fire animation if shooting
            if is_shooting and self.revolver_3d.state == "idle":
                self.revolver_3d.trigger_fire(has_ammo=(current_ammo > 0))
            self.revolver_3d.draw(proj_matrix, clear_depth_buffer=True)
        else:
            # Fallback to 2D sprites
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

        if show_stats:
            self._draw_stats(health, dash_charges, elapsed_seconds)

        if is_dead:
            self._draw_death_screen(death_reason)
        elif is_complete:
            self._draw_results_screen()
        elif controls_card_timer > 0.0:
            self._draw_controls_card(controls_card_timer)

    def _draw_results_screen(self) -> None:
        """Show the completion overlay and run stats."""
        if self._results_textures is None:
            return
        self.sprite_renderer.draw_rect(
            self.solid,
            0.0,
            0.0,
            float(self.screen_width),
            float(self.screen_height),
            (0.01, 0.01, 0.02, 0.72),
        )
        scale = self.screen_height / 720.0
        y = self.screen_height * 0.30
        for texture in self._results_textures:
            width = texture.width * scale
            height = texture.height * scale
            self.sprite_renderer.draw_sprite(
                texture,
                (self.screen_width - width) * 0.5,
                y,
                width,
                height,
            )
            y += height + 18.0 * scale

    def draw_menu(
        self,
        title: str,
        options: list[str],
        selected: int,
        footer: str = "",
    ) -> None:
        """Draw a dark full-screen menu with a highlighted option."""
        if getattr(self, "solid", None) is None:
            self.solid = self.sprite_renderer.load_solid_texture()
        self.sprite_renderer.draw_rect(
            self.solid,
            0.0,
            0.0,
            float(self.screen_width),
            float(self.screen_height),
            (0.015, 0.015, 0.02, 1.0),
        )
        scale = self.screen_height / 720.0
        title_texture = self._text(title, 58, (225, 30, 26, 255), 4)
        title_width = title_texture.width * scale
        title_height = title_texture.height * scale
        self.sprite_renderer.draw_sprite(
            title_texture,
            (self.screen_width - title_width) * 0.5,
            self.screen_height * 0.18,
            title_width,
            title_height,
        )

        option_size = 30
        line_gap = 54.0 * scale
        y = self.screen_height * 0.40
        for index, option in enumerate(options):
            is_selected = index == selected
            label = f"> {option}" if is_selected else option
            texture = self._text(
                label,
                option_size,
                (238, 238, 238, 255)
                if is_selected
                else (135, 135, 135, 255),
                3 if is_selected else 2,
            )
            width = texture.width * scale
            height = texture.height * scale
            self.sprite_renderer.draw_sprite(
                texture,
                (self.screen_width - width) * 0.5,
                y,
                width,
                height,
            )
            y += line_gap

        if footer:
            footer_texture = self._text(footer, 18, (150, 150, 150, 255), 2)
            footer_width = footer_texture.width * scale
            footer_height = footer_texture.height * scale
            self.sprite_renderer.draw_sprite(
                footer_texture,
                (self.screen_width - footer_width) * 0.5,
                self.screen_height - footer_height - 28.0 * scale,
                footer_width,
                footer_height,
            )

    def _draw_stats(
        self,
        health: float,
        dash_charges: int,
        elapsed_seconds: float,
    ) -> None:
        """Draw bottom-left health/dash and top-right run timer."""
        scale = self.screen_height / 720.0
        margin = 24.0 * scale

        health_color = (
            (235, 38, 30, 255) if health <= 30.0 else (238, 238, 238, 255)
        )
        health_texture = self._text(
            f"HP {int(round(max(0.0, health)))}",
            34,
            health_color,
        )
        health_width = health_texture.width * scale
        health_height = health_texture.height * scale
        self.sprite_renderer.draw_sprite(
            health_texture,
            margin,
            self.screen_height - margin - health_height - 18.0 * scale,
            health_width,
            health_height,
        )

        pip_width = 34.0 * scale
        pip_height = 7.0 * scale
        pip_gap = 6.0 * scale
        pip_y = self.screen_height - margin - pip_height
        for index in range(2):
            filled = index < max(0, min(2, dash_charges))
            self.sprite_renderer.draw_rect(
                self.solid,
                margin + index * (pip_width + pip_gap),
                pip_y,
                pip_width,
                pip_height,
                (0.95, 0.95, 0.95, 1.0)
                if filled
                else (0.30, 0.06, 0.06, 0.85),
            )

        minutes = int(elapsed_seconds) // 60
        seconds = elapsed_seconds - minutes * 60
        timer = self._text(f"{minutes}:{seconds:04.1f}", 26)
        timer_width = timer.width * scale
        timer_height = timer.height * scale
        self.sprite_renderer.draw_sprite(
            timer,
            self.screen_width - margin - timer_width,
            margin,
            timer_width,
            timer_height,
        )

    def _draw_death_screen(self, death_reason: str | None = None) -> None:
        """Darken the frame and show the restart prompt."""
        self.sprite_renderer.draw_rect(
            self.solid,
            0.0,
            0.0,
            float(self.screen_width),
            float(self.screen_height),
            (0.04, 0.01, 0.01, 0.78),
        )
        title, prompt = self._death_overlay_textures(death_reason)
        scale = self.screen_height / 720.0
        title_scale = 1.0 * scale
        title_width = title.width * title_scale
        title_height = title.height * title_scale
        self.sprite_renderer.draw_sprite(
            title,
            (self.screen_width - title_width) * 0.5,
            self.screen_height * 0.38 - title_height * 0.5,
            title_width,
            title_height,
        )
        prompt_width = prompt.width * scale
        prompt_height = prompt.height * scale
        self.sprite_renderer.draw_sprite(
            prompt,
            (self.screen_width - prompt_width) * 0.5,
            self.screen_height * 0.38 + title_height * 0.5 + 28.0 * scale,
            prompt_width,
            prompt_height,
        )

    def _draw_controls_card(self, timer: float) -> None:
        if self._controls_textures is None:
            self._controls_textures = tuple(
                self._text(text, size, color, 2)
                for text, size, color in (
                    ("CONTROLS", 19, (230, 34, 28, 255)),
                    ("WASD MOVE   MOUSE AIM   LMB FIRE   SPACE JUMP", 16, (235, 235, 235, 255)),
                    ("LSHIFT DASH   LCTRL SLIDE   ESC PAUSE", 16, (205, 205, 205, 255)),
                    ("COLLECT AMMO / HEALTH   FIND THE EXIT", 15, (175, 175, 175, 255)),
                )
            )
        scale = self.screen_height / 720.0
        line_gap = 7.0 * scale
        widths = [texture.width * scale for texture in self._controls_textures]
        heights = [texture.height * scale for texture in self._controls_textures]
        card_width = min(self.screen_width * 0.90, max(widths) + 32.0 * scale)
        card_height = sum(heights) + line_gap * 3 + 24.0 * scale
        x = (self.screen_width - card_width) * 0.5
        y = self.screen_height * 0.22
        alpha = min(0.82, timer / 2.0 * 0.82)
        self.sprite_renderer.draw_rect(
            self.solid,
            x,
            y,
            card_width,
            card_height,
            (0.01, 0.01, 0.02, alpha),
        )
        text_y = y + 12.0 * scale
        for texture, width, height in zip(
            self._controls_textures,
            widths,
            heights,
        ):
            self.sprite_renderer.draw_sprite(
                texture,
                (self.screen_width - width) * 0.5,
                text_y,
                width,
                height,
            )
            text_y += height + line_gap
