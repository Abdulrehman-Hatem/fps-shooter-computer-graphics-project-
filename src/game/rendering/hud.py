"""HUD layout, ULTRAKILL-inspired translucent tactical HUD, and stylized menus."""

from pathlib import Path
import re

from src.game.rendering.sprite_renderer import SpriteRenderer, SpriteTexture
from src.game.rendering.revolver_viewmodel_3d import RevolverViewModel3D


_RUN_LABEL_RE = re.compile(
    r"FLOOR\s+(\d+)\s*/\s*(\d+)(?:.*?ATTEMPTS\s+(\d+))?",
    re.IGNORECASE,
)


class HUD:
    """Draw the revolver, bottom-left ULTRAKILL-style HUD, timer, and menus."""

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
        menu_bg_path = Path("assets/textures/menu_bg.png")
        self.menu_bg: SpriteTexture | None = (
            self.sprite_renderer.load_texture(menu_bg_path)
            if menu_bg_path.exists()
            else None
        )
        self.solid = self.sprite_renderer.load_solid_texture()
        self._death_textures: dict[
            str,
            tuple[SpriteTexture, SpriteTexture],
        ] = {}
        self._results_textures: tuple[SpriteTexture, ...] | None = None
        self._controls_textures: tuple[SpriteTexture, ...] | None = None
        self._floor_card_textures: tuple[SpriteTexture, ...] | None = None
        self._text_cache: dict[tuple, SpriteTexture] = {}
        self._menu_button_rects: list[tuple[float, float, float, float]] = []
        self._menu_slider_rects: dict[int, tuple[float, float, float, float]] = {}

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

    def _draw_panel(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: tuple[float, float, float, float] = (0.03, 0.03, 0.04, 0.48),
        border: tuple[float, float, float, float] | None = (0.70, 0.74, 0.78, 0.14),
        border_width: float = 1.5,
        accent: tuple[float, float, float, float] | None = None,
        accent_side: str = "left",
        accent_width: float = 4.0,
    ) -> None:
        """Draw a translucent smoked-glass or brutalist UI plate."""
        sr = self.sprite_renderer
        solid = self.solid
        sr.draw_rect(solid, x, y, width, height, fill)
        if border is not None and border_width > 0.0:
            bw = border_width
            sr.draw_rect(solid, x, y, width, bw, border)
            sr.draw_rect(solid, x, y + height - bw, width, bw, border)
            sr.draw_rect(solid, x, y, bw, height, border)
            sr.draw_rect(solid, x + width - bw, y, bw, height, border)
        if accent is not None and accent_width > 0.0:
            if accent_side == "left":
                sr.draw_rect(solid, x, y, accent_width, height, accent)
            elif accent_side == "top":
                sr.draw_rect(solid, x, y, width, accent_width, accent)
            elif accent_side == "bottom":
                sr.draw_rect(
                    solid, x, y + height - accent_width, width, accent_width, accent
                )

    def show_results(
        self,
        elapsed_seconds: float,
        kills: int,
        hits: int,
        shots: int,
        best_seconds: float | None = None,
        is_new_best: bool = False,
        has_next_level: bool = False,
        title: str = "LEVEL COMPLETE",
        subtitle: str | None = None,
        prompt: str | None = None,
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
                title,
                64,
                color=(242, 236, 224, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=4,
            ),
            self.sprite_renderer.load_text_texture(
                f"TIME {minutes}:{seconds:04.1f}",
                34,
                color=(225, 48, 36, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=2,
            ),
            self.sprite_renderer.load_text_texture(
                f"KILLS {kills}   ACCURACY {accuracy:.0f}%",
                28,
                color=(232, 224, 210, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=2,
            ),
        ]
        if best_line is not None:
            textures.append(
                self.sprite_renderer.load_text_texture(
                    best_line,
                    24,
                    color=(230, 186, 92, 255),
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=2,
                )
            )
        if subtitle:
            textures.append(
                self.sprite_renderer.load_text_texture(
                    subtitle,
                    22,
                    color=(205, 198, 190, 255),
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=2,
                )
            )
        prompt_text = prompt or (
            "T RESTART   N NEXT LEVEL   M MAIN MENU"
            if has_next_level
            else "T RESTART   M MAIN MENU"
        )
        textures.append(
            self.sprite_renderer.load_text_texture(
                prompt_text,
                22,
                color=(195, 190, 184, 255),
                stroke_color=(0, 0, 0, 255),
                stroke_width=2,
            ),
        )
        self._results_textures = tuple(textures)

    def show_floor_card(
        self,
        floor_index: int,
        floor_count: int,
        theme_name: str,
        seed: int,
        intro_line: str = "",
        modifier_line: str = "",
    ) -> None:
        """Build a clean, minimal floor-name banner shown on entering a floor."""
        lines = [
            (f"FLOOR {floor_index} OF {floor_count}", 20, (225, 52, 40, 255)),
            (theme_name.upper(), 44, (242, 236, 224, 255)),
        ]
        if modifier_line:
            lines.append((modifier_line.upper(), 16, (232, 180, 74, 255)))
        self._floor_card_textures = tuple(
            self._text(text, size, color, 2)
            for text, size, color in lines
        )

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
                    color=(220, 30, 26, 255),
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=5,
                ),
                self.sprite_renderer.load_text_texture(
                    "T RESTART   M MAIN MENU",
                    26,
                    color=(238, 232, 222, 255),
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
        run_label: str = "",
        run_elapsed: float | None = None,
        floor_card_timer: float = 0.0,
        inspector_label: str = "",
        run_floor_index: int | None = None,
        run_floor_count: int | None = None,
        run_attempts_left: int | None = None,
        aim_offset: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        if not 0 <= current_ammo <= len(self._BULLET_HEIGHTS):
            raise ValueError("Current ammo must be between 0 and 6")

        scale = self.screen_height / 720.0
        spent_slots = set(
            self._DRAIN_ORDER[:len(self._BULLET_HEIGHTS) - current_ammo]
        )

        # In live gameplay (show_stats=True), bullets live inside the bottom-left
        # ULTRAKILL-style HUD panel instead of top-center. Preserve the legacy
        # top-center bullet row when show_stats=False for unit-test compatibility.
        if not show_stats:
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
            if is_shooting and self.revolver_3d.state == "idle":
                self.revolver_3d.trigger_fire(has_ammo=(current_ammo > 0))
            self.revolver_3d.draw(proj_matrix, clear_depth_buffer=True, aim_offset=aim_offset)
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
            self._draw_stats(
                health,
                dash_charges,
                elapsed_seconds,
                current_ammo=current_ammo,
                spent_slots=spent_slots,
                run_label=run_label,
                run_elapsed=run_elapsed,
                inspector_label=inspector_label,
                run_floor_index=run_floor_index,
                run_floor_count=run_floor_count,
                run_attempts_left=run_attempts_left,
            )
        if (
            floor_card_timer > 0.0
            and self._floor_card_textures is not None
            and not is_dead
            and not is_complete
        ):
            self._draw_floor_card(floor_card_timer)

        if is_dead:
            self._draw_death_screen(death_reason)
        elif is_complete:
            self._draw_results_screen()
        # Controls popup intentionally omitted on gameplay entry to keep HUD clean.

    def _draw_results_screen(self) -> None:
        """Show the completion overlay and run stats inside an armored frame."""
        if self._results_textures is None:
            return
        self.sprite_renderer.draw_rect(
            self.solid,
            0.0,
            0.0,
            float(self.screen_width),
            float(self.screen_height),
            (0.015, 0.012, 0.018, 0.78),
        )
        scale = self.screen_height / 720.0
        widths = [t.width * scale for t in self._results_textures]
        heights = [t.height * scale for t in self._results_textures]
        gap = 18.0 * scale
        pad_x = 46.0 * scale
        pad_y = 34.0 * scale
        panel_w = min(self.screen_width * 0.86, max(widths) + pad_x * 2.0)
        panel_h = sum(heights) + gap * (len(heights) - 1) + pad_y * 2.0
        panel_x = (self.screen_width - panel_w) * 0.5
        panel_y = (self.screen_height - panel_h) * 0.46
        self._draw_panel(
            panel_x,
            panel_y,
            panel_w,
            panel_h,
            fill=(0.05, 0.042, 0.052, 0.94),
            border=(0.36, 0.30, 0.30, 0.92),
            border_width=max(2.0, 2.5 * scale),
            accent=(0.86, 0.16, 0.14, 1.0),
            accent_side="top",
            accent_width=max(4.0, 5.0 * scale),
        )
        y = panel_y + pad_y
        for texture, width, height in zip(self._results_textures, widths, heights):
            self.sprite_renderer.draw_sprite(
                texture,
                (self.screen_width - width) * 0.5,
                y,
                width,
                height,
            )
            y += height + gap

    @staticmethod
    def _parse_setting_option(option: str) -> tuple[str, str | None, float | None]:
        """Parse 'LABEL <VAL>' into (label, value_text, normalized_0_to_1)."""
        match = re.match(r"^(.*?)\s*<([^>]+)>$", option.strip())
        if not match:
            return option, None, None
        label = match.group(1).strip()
        val = match.group(2).strip()
        upper_val = val.upper()
        if upper_val in ("ON", "OFF"):
            return label, upper_val, None
        if val.endswith("%"):
            try:
                pct = float(val[:-1]) / 100.0
                if "BRIGHTNESS" in label.upper():
                    norm = (pct - 0.50) / (1.80 - 0.50)
                    return label, val, max(0.0, min(1.0, norm))
                return label, val, max(0.0, min(1.0, pct))
            except ValueError:
                return label, val, None
        try:
            num = float(val)
        except ValueError:
            return label, val, None
        upper_label = label.upper()
        if "SENSITIVITY" in upper_label:
            norm = (num - 0.02) / (0.40 - 0.02)
            return label, val, max(0.0, min(1.0, norm))
        if "FOV" in upper_label:
            norm = (num - 65.0) / (95.0 - 65.0)
            return label, val, max(0.0, min(1.0, norm))
        return label, val, None

    def menu_hit_test(
        self,
        mouse_x: float,
        mouse_y: float,
    ) -> tuple[int | None, float | None]:
        """Return (row_index, slider_ratio_or_None) for a screen-space cursor."""
        rects = getattr(self, "_menu_button_rects", ())
        sliders = getattr(self, "_menu_slider_rects", {})
        for index, (bx, by, bw, bh) in enumerate(rects):
            if bx <= mouse_x <= bx + bw and by <= mouse_y <= by + bh:
                slider_rect = sliders.get(index)
                if slider_rect is not None:
                    sx, _sy, sw, _sh = slider_rect
                    if sw > 0.0 and sx - 18.0 <= mouse_x <= sx + sw + 18.0:
                        ratio = max(0.0, min(1.0, (mouse_x - sx) / sw))
                        return index, ratio
                return index, None
        return None, None

    def draw_menu(
        self,
        title: str,
        options: list[str],
        selected: int,
        footer: str = "",
        scene: str = "menu",
    ) -> None:
        """Draw a rich atmospheric PSX blood-chrome menu with full mouse hitboxes."""
        if getattr(self, "solid", None) is None:
            self.solid = self.sprite_renderer.load_solid_texture()

        sr = self.sprite_renderer
        scale = self.screen_height / 720.0
        w = float(self.screen_width)
        h = float(self.screen_height)
        is_main = scene == "menu" and title.strip().upper() == "6SHOOTER"
        is_settings = scene == "settings" or title.strip().upper() == "SETTINGS"

        # 1. Backdrop
        menu_bg = getattr(self, "menu_bg", None)
        if scene == "paused":
            sr.draw_rect(self.solid, 0.0, 0.0, w, h, (0.025, 0.02, 0.03, 0.78))
        elif menu_bg is not None:
            sr.draw_sprite(menu_bg, 0.0, 0.0, w, h)
            if not is_main:
                sr.draw_rect(self.solid, 0.0, 0.0, w, h, (0.02, 0.015, 0.024, 0.64))
        else:
            sr.draw_rect(self.solid, 0.0, 0.0, w, h, (0.032, 0.026, 0.036, 1.0))

        # Top & bottom crimson hazard trim rails
        rail_h = 5.0 * scale
        sr.draw_rect(self.solid, 0.0, 0.0, w, rail_h, (0.82, 0.13, 0.11, 0.96))
        sr.draw_rect(self.solid, 0.0, h - rail_h, w, rail_h, (0.82, 0.13, 0.11, 0.96))

        self._menu_button_rects = []
        self._menu_slider_rects = {}

        # ==============================================================
        # MAIN MENU: Asymmetric pro boomer-shooter title screen
        # ==============================================================
        if is_main:
            left_x = max(56.0 * scale, w * 0.065)
            col_w = min(w * 0.42, 410.0 * scale)

            # Vertical crimson spine accent along left margin
            sr.draw_rect(
                self.solid,
                left_x - 18.0 * scale,
                58.0 * scale,
                4.0 * scale,
                h - 130.0 * scale,
                (0.84, 0.14, 0.12, 0.85),
            )

            # Title block
            title_tex = self._text("6SHOOTER", 86, (238, 42, 34, 255), 5)
            tw = title_tex.width * scale
            th = title_tex.height * scale
            title_y = 66.0 * scale
            sr.draw_sprite(title_tex, left_x, title_y, tw, th)

            # Crimson slash underline + tagline
            div_y = title_y + th + 6.0 * scale
            sr.draw_rect(self.solid, left_x, div_y, col_w, 3.0 * scale, (0.88, 0.16, 0.14, 0.96))
            sub_tex = self._text("SIX ROUNDS.  NO RELOADS.", 17, (212, 186, 140, 255), 2)
            sw = sub_tex.width * scale
            sh = sub_tex.height * scale
            sr.draw_sprite(sub_tex, left_x, div_y + 10.0 * scale, sw, sh)

            # 6 gritty PSX bullets lined up beneath the tagline
            bullets_y = div_y + sh + 16.0 * scale
            if getattr(self, "bullet", None) is not None:
                bh = 36.0 * scale
                bw = bh * self.bullet.width / self.bullet.height
                bgap = 7.0 * scale
                for i in range(6):
                    sr.draw_sprite(
                        self.bullet, left_x + i * (bw + bgap), bullets_y, bw, bh
                    )
                btn_start_y = bullets_y + bh + 28.0 * scale
            else:
                btn_start_y = bullets_y + 20.0 * scale

            # Translucent smoked-glass menu buttons
            btn_h = 54.0 * scale
            btn_gap = 12.0 * scale
            for index, option in enumerate(options):
                by = btn_start_y + index * (btn_h + btn_gap)
                self._menu_button_rects.append((left_x, by, col_w, btn_h))
                is_selected = index == selected

                fill_col = (
                    (0.30, 0.055, 0.055, 0.88)
                    if is_selected
                    else (0.04, 0.035, 0.045, 0.68)
                )
                border_col = (
                    (0.96, 0.84, 0.72, 0.90)
                    if is_selected
                    else (0.52, 0.44, 0.44, 0.30)
                )
                accent_col = (
                    (0.98, 0.20, 0.14, 1.0)
                    if is_selected
                    else (0.58, 0.14, 0.14, 0.70)
                )
                self._draw_panel(
                    left_x,
                    by,
                    col_w,
                    btn_h,
                    fill=fill_col,
                    border=border_col,
                    border_width=max(1.5, 2.0 * scale),
                    accent=accent_col,
                    accent_side="left",
                    accent_width=max(4.0, (7.0 if is_selected else 3.0) * scale),
                )

                label = f">  {option}" if is_selected else option
                text_col = (
                    (250, 244, 234, 255) if is_selected else (196, 188, 182, 255)
                )
                tex = self._text(label, 27, text_col, 2)
                lw = tex.width * scale
                lh = tex.height * scale
                sr.draw_sprite(
                    tex,
                    left_x + 24.0 * scale,
                    by + (btn_h - lh) * 0.5,
                    lw,
                    lh,
                )

            # Bottom-right translucent tactical dossier card
            card_w = 310.0 * scale
            card_h = 104.0 * scale
            card_x = w - card_w - max(42.0 * scale, w * 0.045)
            card_y = h - card_h - 58.0 * scale
            self._draw_panel(
                card_x,
                card_y,
                card_w,
                card_h,
                fill=(0.03, 0.025, 0.035, 0.62),
                border=(0.68, 0.56, 0.52, 0.22),
                border_width=max(1.5, 1.5 * scale),
                accent=(0.86, 0.16, 0.14, 0.92),
                accent_side="left",
                accent_width=max(3.0, 4.0 * scale),
            )
            dossier_lines = (
                ("PROTOCOL // 06", 15, (232, 62, 48, 255)),
                ("6 CHAMBERS  -  ZERO RELOADS", 14, (232, 224, 212, 255)),
                ("5 PROCEDURAL FLOORS  -  3 ATTEMPTS", 13, (186, 174, 162, 255)),
                ("AMMO DROPS & HEADSHOTS KEEP YOU ALIVE", 12, (158, 148, 140, 255)),
            )
            dy = card_y + 12.0 * scale
            for line_text, fsz, fcol in dossier_lines:
                lt = self._text(line_text, fsz, fcol, 2)
                sr.draw_sprite(
                    lt,
                    card_x + 16.0 * scale,
                    dy,
                    lt.width * scale,
                    lt.height * scale,
                )
                dy += lt.height * scale + 6.0 * scale

            if footer:
                footer_tex = self._text(footer, 15, (168, 160, 154, 255), 2)
                fw = footer_tex.width * scale
                fh = footer_tex.height * scale
                sr.draw_sprite(footer_tex, left_x, h - fh - 20.0 * scale, fw, fh)
            return

        # ==============================================================
        # SUB-MENUS (PAUSED, SETTINGS, SELECT LEVEL): Centered smoked-glass card
        # ==============================================================
        title_tex = self._text(title, 54, (242, 234, 222, 255), 4)
        tw = title_tex.width * scale
        th = title_tex.height * scale
        header_top = h * (0.11 if len(options) <= 5 else 0.065)

        sr.draw_sprite(title_tex, (w - tw) * 0.5, header_top, tw, th)
        div_w = max(tw + 80.0 * scale, 340.0 * scale)
        div_y = header_top + th + 8.0 * scale
        sr.draw_rect(
            self.solid, (w - div_w) * 0.5, div_y, div_w, 3.0 * scale, (0.86, 0.16, 0.14, 0.95)
        )
        list_top = div_y + 22.0 * scale

        def _draw_row(
            index: int,
            option: str,
            rx: float,
            ry: float,
            rw: float,
            rh: float,
            compact: bool = False,
        ) -> None:
            is_selected = index == selected
            fill_col = (
                (0.28, 0.055, 0.055, 0.94)
                if is_selected
                else (0.06, 0.054, 0.068, 0.86)
            )
            border_col = (
                (0.94, 0.86, 0.74, 0.92)
                if is_selected
                else (0.34, 0.30, 0.32, 0.60)
            )
            accent_col = (
                (0.98, 0.18, 0.14, 1.0)
                if is_selected
                else (0.48, 0.14, 0.14, 0.65)
            )
            self._draw_panel(
                rx,
                ry,
                rw,
                rh,
                fill=fill_col,
                border=border_col,
                border_width=max(1.5, 2.0 * scale),
                accent=accent_col,
                accent_side="left",
                accent_width=max(4.0, (6.0 if is_selected else 3.0) * scale),
            )

            label, val_text, slider_norm = self._parse_setting_option(option)
            font_size = 19 if compact else (22 if is_settings else 26)
            text_col = (
                (248, 242, 232, 255) if is_selected else (192, 186, 180, 255)
            )

            if val_text is None:
                tex = self._text(label, 22 if compact else font_size, text_col, 2)
                lw = tex.width * scale
                lh = tex.height * scale
                sr.draw_sprite(
                    tex,
                    rx + (rw - lw) * 0.5,
                    ry + (rh - lh) * 0.5,
                    lw,
                    lh,
                )
            else:
                lbl_tex = self._text(label, font_size, text_col, 2)
                lw = lbl_tex.width * scale
                lh = lbl_tex.height * scale
                sr.draw_sprite(
                    lbl_tex,
                    rx + (16.0 if compact else 20.0) * scale,
                    ry + (rh - lh) * 0.5,
                    lw,
                    lh,
                )

                if slider_norm is None:
                    is_on = val_text not in ("OFF", "NONE")
                    is_cycle = val_text not in ("ON", "OFF")
                    pill_w = ((122.0 if compact else 128.0) if is_cycle else (82.0 if compact else 86.0)) * scale
                    pill_h = rh * 0.62
                    pill_x = rx + rw - pill_w - (14.0 if compact else 18.0) * scale
                    pill_y = ry + (rh - pill_h) * 0.5
                    pill_fill = (
                        ((0.06, 0.42, 0.50, 0.94) if is_cycle else (0.82, 0.14, 0.12, 0.96))
                        if is_on
                        else (0.12, 0.11, 0.13, 0.94)
                    )
                    pill_border = (
                        ((0.36, 0.92, 0.98, 0.92) if is_cycle else (0.96, 0.86, 0.72, 0.92))
                        if is_on
                        else (0.36, 0.32, 0.34, 0.85)
                    )
                    self._draw_panel(
                        pill_x,
                        pill_y,
                        pill_w,
                        pill_h,
                        fill=pill_fill,
                        border=pill_border,
                        border_width=max(1.5, 1.5 * scale),
                    )
                    display_val = f"< {val_text} >" if is_cycle else val_text
                    v_tex = self._text(
                        display_val,
                        16 if (compact and is_cycle) else (17 if is_cycle else 18),
                        (250, 246, 238, 255) if is_on else (160, 155, 155, 255),
                        2,
                    )
                    vw = v_tex.width * scale
                    vh = v_tex.height * scale
                    sr.draw_sprite(
                        v_tex,
                        pill_x + (pill_w - vw) * 0.5,
                        pill_y + (pill_h - vh) * 0.5,
                        vw,
                        vh,
                    )
                else:
                    val_tex = self._text(val_text, 18 if compact else 19, (238, 206, 124, 255), 2)
                    vw = val_tex.width * scale
                    vh = val_tex.height * scale
                    val_x = rx + rw - vw - (14.0 if compact else 18.0) * scale
                    sr.draw_sprite(val_tex, val_x, ry + (rh - vh) * 0.5, vw, vh)

                    track_w = (138.0 if compact else 160.0) * scale
                    track_h = 10.0 * scale
                    track_x = rx + rw - (76.0 if compact else 88.0) * scale - track_w
                    track_y = ry + (rh - track_h) * 0.5
                    self._menu_slider_rects[index] = (track_x, track_y, track_w, track_h)

                    sr.draw_rect(
                        self.solid, track_x, track_y, track_w, track_h, (0.12, 0.10, 0.14, 0.95)
                    )
                    fill_ratio = 0.5 if slider_norm is None else slider_norm
                    fill_w = max(4.0 * scale, track_w * fill_ratio)
                    bar_col = (
                        (0.94, 0.18, 0.14, 1.0) if is_selected else (0.08, 0.78, 0.88, 0.92)
                    )
                    sr.draw_rect(self.solid, track_x, track_y, fill_w, track_h, bar_col)
                    thumb_w = 6.0 * scale
                    thumb_h = 18.0 * scale
                    thumb_x = track_x + fill_w - thumb_w * 0.5
                    thumb_y = ry + (rh - thumb_h) * 0.5
                    sr.draw_rect(
                        self.solid, thumb_x, thumb_y, thumb_w, thumb_h, (0.96, 0.92, 0.84, 1.0)
                    )

        footer_reserve = 66.0 * scale
        avail_h = max(160.0 * scale, h - list_top - footer_reserve)

        if is_settings and len(options) >= 11:
            # 2-COLUMN SETTINGS LAYOUT:
            # Left column (0..5): VIDEO & CONTROLS
            # Right column (6..9): AUDIO (all sound sliders on the right)
            # Bottom centered (10): BACK
            left_indices = list(range(0, 6))
            right_indices = list(range(6, len(options) - 1))
            back_index = len(options) - 1

            col_gap = 28.0 * scale
            col_w = min((w * 0.88 - col_gap) * 0.5, 490.0 * scale)
            total_w = col_w * 2.0 + col_gap
            left_x = (w - total_w) * 0.5
            right_x = left_x + col_w + col_gap

            col_header_h = 30.0 * scale
            btn_gap = 10.0 * scale
            back_gap = 22.0 * scale
            max_rows = max(len(left_indices), len(right_indices))
            btn_h = min(
                50.0 * scale,
                max(36.0 * scale, (avail_h - col_header_h - back_gap - 54.0 * scale - (max_rows - 1) * btn_gap) / max_rows),
            )
            back_h = min(48.0 * scale, btn_h)
            cols_h = col_header_h + max_rows * btn_h + (max_rows - 1) * btn_gap
            total_h = cols_h + back_gap + back_h
            start_y = list_top + max(0.0, (avail_h - total_h) * 0.25)

            # Smoked-glass container behind the 2-column settings grid
            pad_box = 20.0 * scale
            self._draw_panel(
                left_x - pad_box,
                start_y - pad_box,
                total_w + pad_box * 2.0,
                cols_h + pad_box * 2.0,
                fill=(0.03, 0.025, 0.036, 0.66),
                border=(0.64, 0.58, 0.58, 0.24),
                border_width=max(1.5, 1.5 * scale),
            )

            # Subtle vertical divider between columns
            div_cx = left_x + col_w + col_gap * 0.5
            sr.draw_rect(
                self.solid,
                div_cx - 1.0 * scale,
                start_y,
                2.0 * scale,
                cols_h,
                (0.54, 0.48, 0.50, 0.22),
            )

            # Column section headers
            for hdr_text, hx, accent in (
                ("VIDEO & CONTROLS", left_x, (0.94, 0.22, 0.16, 0.92)),
                ("AUDIO", right_x, (0.14, 0.80, 0.90, 0.92)),
            ):
                ht = self._text(hdr_text, 16, (218, 210, 200, 255), 2)
                sr.draw_sprite(ht, hx + 4.0 * scale, start_y, ht.width * scale, ht.height * scale)
                sr.draw_rect(
                    self.solid,
                    hx,
                    start_y + col_header_h - 6.0 * scale,
                    col_w,
                    2.0 * scale,
                    accent,
                )

            rows_y = start_y + col_header_h
            # Pre-allocate rect list so indices 0..len(options)-1 match options exactly
            self._menu_button_rects = [(0.0, 0.0, 0.0, 0.0)] * len(options)

            for pos, idx in enumerate(left_indices):
                by = rows_y + pos * (btn_h + btn_gap)
                self._menu_button_rects[idx] = (left_x, by, col_w, btn_h)
                _draw_row(idx, options[idx], left_x, by, col_w, btn_h, compact=True)

            for pos, idx in enumerate(right_indices):
                by = rows_y + pos * (btn_h + btn_gap)
                self._menu_button_rects[idx] = (right_x, by, col_w, btn_h)
                _draw_row(idx, options[idx], right_x, by, col_w, btn_h, compact=True)

            # Centered BACK button underneath both columns
            back_w = min(280.0 * scale, col_w * 0.72)
            back_x = (w - back_w) * 0.5
            back_y = start_y + cols_h + back_gap
            self._menu_button_rects[back_index] = (back_x, back_y, back_w, back_h)
            _draw_row(back_index, options[back_index], back_x, back_y, back_w, back_h, compact=True)
        else:
            count = max(1, len(options))
            btn_h = min(
                52.0 * scale, max(36.0 * scale, (avail_h - (count - 1) * 10.0 * scale) / count)
            )
            btn_gap = min(
                12.0 * scale, max(6.0 * scale, (avail_h - btn_h * count) / max(1, count - 1))
            )
            btn_w = min(w * 0.80, (580.0 if is_settings else 430.0) * scale)
            btn_x = (w - btn_w) * 0.5

            total_list_h = count * btn_h + (count - 1) * btn_gap
            start_y = list_top + max(0.0, (avail_h - total_list_h) * 0.28)

            # Translucent smoked-glass container behind sub-menu buttons
            pad_box = 18.0 * scale
            self._draw_panel(
                btn_x - pad_box,
                start_y - pad_box,
                btn_w + pad_box * 2.0,
                total_list_h + pad_box * 2.0,
                fill=(0.03, 0.025, 0.036, 0.62),
                border=(0.64, 0.58, 0.58, 0.22),
                border_width=max(1.5, 1.5 * scale),
            )

            for index, option in enumerate(options):
                by = start_y + index * (btn_h + btn_gap)
                self._menu_button_rects.append((btn_x, by, btn_w, btn_h))
                _draw_row(index, option, btn_x, by, btn_w, btn_h, compact=False)

        if footer:
            footer_tex = self._text(footer, 16, (168, 160, 154, 255), 2)
            fw = footer_tex.width * scale
            fh = footer_tex.height * scale
            sr.draw_sprite(
                footer_tex,
                (w - fw) * 0.5,
                h - fh - 22.0 * scale,
                fw,
                fh,
            )

    def _draw_stats(
        self,
        health: float,
        dash_charges: int,
        elapsed_seconds: float,
        current_ammo: int = 6,
        spent_slots: set[int] | None = None,
        run_label: str = "",
        run_elapsed: float | None = None,
        inspector_label: str = "",
        run_floor_index: int | None = None,
        run_floor_count: int | None = None,
        run_attempts_left: int | None = None,
    ) -> None:
        """Draw ULTRAKILL-inspired bottom-left HUD cluster and top-right translucent timers."""
        sr = self.sprite_renderer
        scale = self.screen_height / 720.0
        margin = 24.0 * scale
        card_gap = 6.0 * scale
        glass_fill = (0.025, 0.028, 0.036, 0.48)
        glass_border = (0.72, 0.78, 0.84, 0.14)

        # Parse floor/attempt state from explicit args or run_label
        floor_idx = run_floor_index
        floor_cnt = run_floor_count
        attempts = run_attempts_left
        if (floor_idx is None or floor_cnt is None) and run_label:
            m = _RUN_LABEL_RE.search(run_label)
            if m:
                floor_idx = int(m.group(1))
                floor_cnt = int(m.group(2))
                if m.group(3) is not None and attempts is None:
                    attempts = int(m.group(3))
        has_run_pips = floor_idx is not None and floor_cnt is not None and floor_cnt > 0

        # ==============================================================
        # 1. BOTTOM-LEFT ULTRAKILL-STYLE STACKED TRANSLUCENT HUD
        # ==============================================================
        hud_w = 286.0 * scale
        hud_x = margin

        # --- Bottom Tier: Health Bar (+100 red) + 2 Cyan Dash Bars ---
        bar_pad = 7.0 * scale
        hp_h = 26.0 * scale
        dash_h = 16.0 * scale
        inner_bar_gap = 5.0 * scale
        bars_card_h = bar_pad * 2.0 + hp_h + inner_bar_gap + dash_h
        bars_card_y = self.screen_height - margin - bars_card_h

        self._draw_panel(
            hud_x,
            bars_card_y,
            hud_w,
            bars_card_h,
            fill=glass_fill,
            border=glass_border,
            border_width=max(1.0, 1.5 * scale),
        )

        bx = hud_x + bar_pad
        bw = hud_w - bar_pad * 2.0
        hp_y = bars_card_y + bar_pad

        clamped_hp = max(0.0, min(100.0, float(health)))
        hp_frac = clamped_hp / 100.0
        hp_int = int(round(clamped_hp))

        # Red health bar trough + vibrant ULTRAKILL crimson fill
        sr.draw_rect(self.solid, bx, hp_y, bw, hp_h, (0.20, 0.025, 0.03, 0.64))
        if hp_frac > 0.0:
            fill_w = bw * hp_frac
            sr.draw_rect(self.solid, bx, hp_y, fill_w, hp_h, (0.94, 0.07, 0.07, 0.96))
            # Crisp bright top highlight edge
            sr.draw_rect(
                self.solid,
                bx,
                hp_y,
                fill_w,
                max(2.0, 2.5 * scale),
                (1.0, 0.36, 0.32, 0.78),
            )

        # Bold "+" icon + numeric HP overlaid on the left of the red bar
        cross_cx = bx + 13.0 * scale
        cross_cy = hp_y + hp_h * 0.5
        cross_arm = 11.0 * scale
        cross_thick = 3.2 * scale
        sr.draw_rect(
            self.solid,
            cross_cx - cross_arm * 0.5,
            cross_cy - cross_thick * 0.5,
            cross_arm,
            cross_thick,
            (0.98, 0.98, 0.98, 0.92),
        )
        sr.draw_rect(
            self.solid,
            cross_cx - cross_thick * 0.5,
            cross_cy - cross_arm * 0.5,
            cross_thick,
            cross_arm,
            (0.98, 0.98, 0.98, 0.92),
        )

        hp_val_tex = self._text(f"{hp_int}", 22, (255, 255, 255, 255), 2)
        hvw = hp_val_tex.width * scale
        hvh = hp_val_tex.height * scale
        sr.draw_sprite(
            hp_val_tex,
            bx + 26.0 * scale,
            hp_y + (hp_h - hvh) * 0.5,
            hvw,
            hvh,
        )

        # 2 Electric-Cyan ULTRAKILL Dash Bars directly below Health
        dash_y = hp_y + hp_h + inner_bar_gap
        dash_gap = 5.0 * scale
        dash_w = (bw - dash_gap) * 0.5
        charges = max(0, min(2, int(dash_charges)))
        for idx in range(2):
            dx = bx + idx * (dash_w + dash_gap)
            if idx < charges:
                sr.draw_rect(
                    self.solid, dx, dash_y, dash_w, dash_h, (0.04, 0.86, 0.95, 0.95)
                )
                sr.draw_rect(
                    self.solid,
                    dx,
                    dash_y,
                    dash_w,
                    max(2.0, 2.5 * scale),
                    (0.60, 0.98, 1.0, 0.92),
                )
            else:
                sr.draw_rect(
                    self.solid, dx, dash_y, dash_w, dash_h, (0.03, 0.14, 0.19, 0.58)
                )
                sr.draw_rect(
                    self.solid,
                    dx,
                    dash_y + dash_h - max(1.5, 2.0 * scale),
                    dash_w,
                    max(1.5, 2.0 * scale),
                    (0.10, 0.42, 0.52, 0.55),
                )

        # --- Middle Tier: 6 Gritty PSX Bullets Panel (replaces pistol image) ---
        bullet_card_h = 98.0 * scale
        bullet_card_y = bars_card_y - card_gap - bullet_card_h
        self._draw_panel(
            hud_x,
            bullet_card_y,
            hud_w,
            bullet_card_h,
            fill=glass_fill,
            border=glass_border,
            border_width=max(1.0, 1.5 * scale),
        )

        if spent_slots is None:
            spent_slots = set(
                self._DRAIN_ORDER[:len(self._BULLET_HEIGHTS) - current_ammo]
            )
        # Stepped iconic 6-round rack scaled to sit cleanly inside the glass card
        slot_heights = (56.0, 68.0, 78.0, 78.0, 68.0, 56.0)
        b_heights = [h_val * scale for h_val in slot_heights]
        b_widths = [
            bh * self.bullet.width / self.bullet.height for bh in b_heights
        ]
        b_gap = 7.0 * scale
        total_bw = sum(b_widths) + b_gap * (len(b_widths) - 1)
        cur_bx = hud_x + (hud_w - total_bw) * 0.5
        for idx, (slot_w, slot_h) in enumerate(zip(b_widths, b_heights)):
            tex = self.bullet_empty if idx in spent_slots else self.bullet
            slot_y = bullet_card_y + (bullet_card_h - slot_h) * 0.5
            sr.draw_sprite(tex, cur_bx, slot_y, slot_w, slot_h)
            cur_bx += slot_w + b_gap

        # --- Top Tier (replaces SPEED strip): Visual Floor Track + Attempt Pips ---
        if has_run_pips:
            floor_strip_h = 32.0 * scale
            floor_strip_y = bullet_card_y - card_gap - floor_strip_h
            self._draw_panel(
                hud_x,
                floor_strip_y,
                hud_w,
                floor_strip_h,
                fill=glass_fill,
                border=glass_border,
                border_width=max(1.0, 1.5 * scale),
            )

            # Left side of strip: Connected Floor Progression Nodes
            node_count = max(1, int(floor_cnt))
            node_size = 13.0 * scale
            node_gap = 10.0 * scale
            nodes_x = hud_x + 14.0 * scale
            node_y = floor_strip_y + (floor_strip_h - node_size) * 0.5
            node_cy = floor_strip_y + floor_strip_h * 0.5
            track_total_w = node_count * node_size + (node_count - 1) * node_gap

            if node_count > 1:
                sr.draw_rect(
                    self.solid,
                    nodes_x + node_size * 0.5,
                    node_cy - 1.5 * scale,
                    track_total_w - node_size,
                    3.0 * scale,
                    (0.75, 0.80, 0.85, 0.30),
                )

            for i in range(1, node_count + 1):
                nx = nodes_x + (i - 1) * (node_size + node_gap)
                if i < floor_idx:
                    # Cleared floor: glowing cyan-gold
                    sr.draw_rect(
                        self.solid, nx, node_y, node_size, node_size, (0.06, 0.86, 0.94, 0.92)
                    )
                elif i == floor_idx:
                    # Current floor: bright crimson node with white core
                    sr.draw_rect(
                        self.solid,
                        nx - 1.5 * scale,
                        node_y - 1.5 * scale,
                        node_size + 3.0 * scale,
                        node_size + 3.0 * scale,
                        (0.96, 0.14, 0.14, 1.0),
                    )
                    core = node_size * 0.44
                    sr.draw_rect(
                        self.solid,
                        nx + (node_size - core) * 0.5,
                        node_y + (node_size - core) * 0.5,
                        core,
                        core,
                        (1.0, 1.0, 1.0, 1.0),
                    )
                else:
                    # Upcoming floor: translucent smoked hollow node
                    self._draw_panel(
                        nx,
                        node_y,
                        node_size,
                        node_size,
                        fill=(0.06, 0.07, 0.09, 0.60),
                        border=(0.75, 0.80, 0.85, 0.45),
                        border_width=max(1.2, 1.5 * scale),
                    )

            # Right side of strip: 3 Crimson Attempt Pips
            if attempts is not None:
                max_att = max(3, int(attempts))
                pip_w = 18.0 * scale
                pip_h = 9.0 * scale
                pip_gap = 5.0 * scale
                pips_total_w = max_att * pip_w + (max_att - 1) * pip_gap
                pips_x = hud_x + hud_w - 14.0 * scale - pips_total_w
                pip_y = floor_strip_y + (floor_strip_h - pip_h) * 0.5
                for i in range(max_att):
                    px = pips_x + i * (pip_w + pip_gap)
                    if i < attempts:
                        sr.draw_rect(
                            self.solid, px, pip_y, pip_w, pip_h, (0.94, 0.12, 0.12, 0.95)
                        )
                        sr.draw_rect(
                            self.solid,
                            px,
                            pip_y,
                            pip_w,
                            max(1.5, 2.0 * scale),
                            (1.0, 0.46, 0.42, 0.85),
                        )
                    else:
                        sr.draw_rect(
                            self.solid, px, pip_y, pip_w, pip_h, (0.16, 0.05, 0.06, 0.55)
                        )

        # ==============================================================
        # 2. TOP-RIGHT CORNER: TIMERS ONLY WITH TRANSLUCENT BACKGROUND
        # ==============================================================
        minutes = int(elapsed_seconds) // 60
        seconds = elapsed_seconds - minutes * 60
        timer_tex = self._text(f"{minutes}:{seconds:04.1f}", 28, (248, 246, 242, 255), 2)
        tw = timer_tex.width * scale
        th = timer_tex.height * scale

        run_timer_tex = None
        rtw = 0.0
        rth = 0.0
        if run_elapsed is not None:
            rmin = int(run_elapsed) // 60
            rsec = run_elapsed - rmin * 60
            run_timer_tex = self._text(
                f"RUN  {rmin}:{rsec:04.1f}", 16, (190, 224, 232, 255), 2
            )
            rtw = run_timer_tex.width * scale
            rth = run_timer_tex.height * scale

        pad_tx = 16.0 * scale
        pad_ty = 10.0 * scale
        timer_box_w = max(tw, rtw) + pad_tx * 2.0
        timer_box_h = th + pad_ty * 2.0 + (rth + 4.0 * scale if run_timer_tex is not None else 0.0)
        timer_box_x = self.screen_width - margin - timer_box_w
        timer_box_y = margin

        self._draw_panel(
            timer_box_x,
            timer_box_y,
            timer_box_w,
            timer_box_h,
            fill=glass_fill,
            border=glass_border,
            border_width=max(1.0, 1.5 * scale),
        )

        sr.draw_sprite(
            timer_tex,
            timer_box_x + timer_box_w - pad_tx - tw,
            timer_box_y + pad_ty,
            tw,
            th,
        )
        if run_timer_tex is not None:
            sr.draw_sprite(
                run_timer_tex,
                timer_box_x + timer_box_w - pad_tx - rtw,
                timer_box_y + pad_ty + th + 4.0 * scale,
                rtw,
                rth,
            )

        # F3 Authoring Inspector Badge (top-left, only when F3 toggled)
        if inspector_label:
            badge = self._text(inspector_label, 15, (95, 235, 255, 255), 2)
            bw_i = badge.width * scale
            bh_i = badge.height * scale
            self._draw_panel(
                margin - 6.0 * scale,
                margin - 4.0 * scale,
                bw_i + 16.0 * scale,
                bh_i + 10.0 * scale,
                fill=(0.015, 0.035, 0.055, 0.72),
                border=(0.24, 0.72, 0.85, 0.70),
                border_width=max(1.5, 1.5 * scale),
            )
            sr.draw_sprite(badge, margin + 2.0 * scale, margin + 1.0 * scale, bw_i, bh_i)

    def _draw_floor_card(self, timer: float) -> None:
        """Fade a clean, minimal floor-name banner at the top of the screen."""
        scale = self.screen_height / 720.0
        alpha = max(0.0, min(1.0, timer / 0.7))
        textures = self._floor_card_textures or ()
        if not textures:
            return
        widths = [texture.width * scale for texture in textures]
        heights = [texture.height * scale for texture in textures]
        card_width = min(self.screen_width * 0.82, max(widths) + 56.0 * scale)
        card_height = sum(heights) + 8.0 * scale * (len(textures) - 1) + 26.0 * scale
        x = (self.screen_width - card_width) * 0.5
        y = self.screen_height * 0.08
        self._draw_panel(
            x,
            y,
            card_width,
            card_height,
            fill=(0.03, 0.028, 0.038, 0.62 * alpha),
            border=(0.72, 0.76, 0.82, 0.20 * alpha),
            border_width=max(1.0, 1.5 * scale),
            accent=(0.88, 0.14, 0.14, 0.92 * alpha),
            accent_side="bottom",
            accent_width=max(2.0, 3.0 * scale),
        )
        line_y = y + 12.0 * scale
        for texture, width, height in zip(textures, widths, heights):
            self.sprite_renderer.draw_sprite(
                texture,
                (self.screen_width - width) * 0.5,
                line_y,
                width,
                height,
                tint=(1.0, 1.0, 1.0, alpha),
            )
            line_y += height + 8.0 * scale

    def _draw_death_screen(self, death_reason: str | None = None) -> None:
        """Darken the frame and show a brutalist blood-stained death banner."""
        self.sprite_renderer.draw_rect(
            self.solid,
            0.0,
            0.0,
            float(self.screen_width),
            float(self.screen_height),
            (0.06, 0.01, 0.012, 0.80),
        )
        title, prompt = self._death_overlay_textures(death_reason)
        scale = self.screen_height / 720.0
        title_width = title.width * scale
        title_height = title.height * scale
        prompt_width = prompt.width * scale
        prompt_height = prompt.height * scale

        banner_w = min(self.screen_width * 0.86, max(title_width, prompt_width) + 88.0 * scale)
        banner_h = title_height + prompt_height + 68.0 * scale
        banner_x = (self.screen_width - banner_w) * 0.5
        banner_y = self.screen_height * 0.42 - banner_h * 0.5
        self._draw_panel(
            banner_x,
            banner_y,
            banner_w,
            banner_h,
            fill=(0.045, 0.02, 0.025, 0.92),
            border=(0.56, 0.14, 0.12, 0.92),
            border_width=max(2.0, 2.5 * scale),
            accent=(0.94, 0.16, 0.12, 1.0),
            accent_side="top",
            accent_width=max(4.0, 5.0 * scale),
        )
        self.sprite_renderer.draw_sprite(
            title,
            (self.screen_width - title_width) * 0.5,
            banner_y + 22.0 * scale,
            title_width,
            title_height,
        )
        self.sprite_renderer.draw_sprite(
            prompt,
            (self.screen_width - prompt_width) * 0.5,
            banner_y + 22.0 * scale + title_height + 20.0 * scale,
            prompt_width,
            prompt_height,
        )

    def _draw_controls_card(self, timer: float) -> None:
        """Retained as a no-op; controls popup was removed for cleaner HUD entry."""
        return

    def _get_gun_bulb_texture(self, connected: bool) -> SpriteTexture:
        cache = getattr(self, "_gun_bulb_textures", None)
        if cache is None:
            cache = {}
            self._gun_bulb_textures = cache
        key = bool(connected)
        if key in cache:
            return cache[key]
        from PIL import Image, ImageDraw
        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        cx, cy = size // 2, size // 2
        if key:
            # Soft crimson outer glow halo
            draw.ellipse([4, 4, size - 4, size - 4], fill=(220, 26, 28, 52))
            draw.ellipse([10, 10, size - 10, size - 10], fill=(245, 36, 36, 98))
            # Dark metallic housing ring
            draw.ellipse([14, 14, size - 14, size - 14], fill=(26, 22, 24, 245))
            # Glowing crimson glass bulb
            draw.ellipse([18, 18, size - 18, size - 18], fill=(242, 34, 34, 255))
            draw.ellipse([21, 21, size - 21, size - 21], fill=(255, 78, 68, 255))
            # Crisp specular glass highlight
            draw.ellipse([23, 22, 31, 30], fill=(255, 225, 220, 235))
        else:
            # Subtle dark ring + unlit grey glass bulb
            draw.ellipse([14, 14, size - 14, size - 14], fill=(22, 24, 28, 235))
            draw.ellipse([18, 18, size - 18, size - 18], fill=(104, 108, 114, 245))
            draw.ellipse([21, 21, size - 21, size - 21], fill=(128, 132, 138, 245))
            draw.ellipse([23, 22, 30, 29], fill=(182, 186, 192, 190))
        tex = self.sprite_renderer._upload_texture(img)
        cache[key] = tex
        return tex

    def draw_arcade_overlay(
        self,
        arcade,
        current_ammo: int,
        incoming_danger: bool = False,
        gun_connected: bool = False,
        is_dead: bool = False,
        death_reason: str | None = None,
        elapsed_seconds: float = 0.0,
    ) -> None:
        """Draw clean Arcade HUD: top-left gun bulb, top-center ULTRAKILL style bar, and death summary."""
        sr = self.sprite_renderer
        scale = self.screen_height / 720.0
        w = float(self.screen_width)
        h = float(self.screen_height)
        margin = 22.0 * scale
        glass_fill = (0.025, 0.028, 0.036, 0.58)
        glass_border = (0.72, 0.78, 0.84, 0.20)

        # 1. Top-Left Gun Connection Status Bulb (grey = disconnected, glowing red = connected)
        bulb_tex = self._get_gun_bulb_texture(gun_connected)
        bulb_sz = 34.0 * scale
        sr.draw_sprite(bulb_tex, margin, margin, bulb_sz, bulb_sz)

        # 2. Top-Center ULTRAKILL-Style Rank Bar (Grade + Rank Name + Progress Bar + Live Style Feed)
        grade, rank_title, prog, rgb = arcade.style_rank_info()
        r_f, g_f, b_f = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
        bar_w = 340.0 * scale
        bar_h = 54.0 * scale
        bar_x = (w - bar_w) * 0.5
        bar_y = margin
        self._draw_panel(
            bar_x,
            bar_y,
            bar_w,
            bar_h,
            fill=glass_fill,
            border=glass_border,
            border_width=max(1.0, 1.5 * scale),
            accent=(r_f, g_f, b_f, 0.96),
            accent_side="left",
            accent_width=max(3.5, 4.5 * scale),
        )
        grade_tex = self._text(grade, 30, (rgb[0], rgb[1], rgb[2], 255), 3)
        gw = grade_tex.width * scale
        gh = grade_tex.height * scale
        sr.draw_sprite(grade_tex, bar_x + 14.0 * scale, bar_y + (bar_h - 8.0 * scale - gh) * 0.5, gw, gh)

        title_tex = self._text(rank_title, 17, (244, 240, 232, 255), 2)
        sr.draw_sprite(
            title_tex,
            bar_x + 22.0 * scale + gw,
            bar_y + 7.0 * scale,
            title_tex.width * scale,
            title_tex.height * scale,
        )

        room_num = getattr(arcade, "display_room_number", arcade.current_room_idx + 1)
        wave_lbl = (
            f"ROOM {room_num}  ·  WAVE {arcade.wave_number}/{arcade.WAVES_PER_ROOM}"
            if arcade.wave_number > 0
            else f"ROOM {room_num}  ·  POST"
        )
        wv_tex = self._text(wave_lbl, 12, (176, 198, 210, 240), 1)
        sr.draw_sprite(
            wv_tex,
            bar_x + 22.0 * scale + gw,
            bar_y + 27.0 * scale,
            wv_tex.width * scale,
            wv_tex.height * scale,
        )

        # Style progress bar along the bottom edge of the top-center bar
        meter_h = max(4.0, 5.0 * scale)
        meter_x = bar_x + 6.0 * scale
        meter_w = bar_w - 12.0 * scale
        meter_y = bar_y + bar_h - meter_h - 3.0 * scale
        sr.draw_rect(self.solid, meter_x, meter_y, meter_w, meter_h, (0.12, 0.13, 0.16, 0.80))
        if prog > 0.005:
            sr.draw_rect(self.solid, meter_x, meter_y, meter_w * prog, meter_h, (r_f, g_f, b_f, 0.96))

        # Live ULTRAKILL style bonus pop-tags right under the bar
        if not is_dead and getattr(arcade, "style_feed", None):
            fy = bar_y + bar_h + 6.0 * scale
            for tag, ttl, tcol in arcade.style_feed[:3]:
                alpha = int(max(0.0, min(1.0, ttl / 0.6)) * 255)
                tag_tex = self._text(tag, 14, (tcol[0], tcol[1], tcol[2], alpha), 2)
                tw = tag_tex.width * scale
                th = tag_tex.height * scale
                sr.draw_sprite(tag_tex, (w - tw) * 0.5, fy, tw, th)
                fy += th + 2.0 * scale

        # 3. Arcade Death Summary Card (when dead)
        if is_dead:
            sr.draw_rect(self.solid, 0.0, 0.0, w, h, (0.015, 0.012, 0.018, 0.78))
            is_ammo_death = (death_reason == "out_of_ammo")
            header_txt = "OUT OF AMMO" if is_ammo_death else "YOU DIED"
            header_col = (255, 198, 72, 255) if is_ammo_death else (246, 56, 52, 255)
            p_grade, p_title, p_rgb = arcade.peak_style_grade()

            mins = int(max(0.0, elapsed_seconds)) // 60
            secs = max(0.0, elapsed_seconds) - mins * 60
            time_str = f"{mins}:{secs:04.1f}"
            reached_wave = max(1, arcade.wave_number) if arcade.wave_number > 0 else 0
            reached_str = (
                f"ROOM {room_num}   WAVE {reached_wave}/{arcade.WAVES_PER_ROOM}"
                if reached_wave > 0
                else f"ROOM {room_num}"
            )

            card_w = min(w * 0.84, 470.0 * scale)
            card_h = 340.0 * scale
            card_x = (w - card_w) * 0.5
            card_y = (h - card_h) * 0.48
            self._draw_panel(
                card_x,
                card_y,
                card_w,
                card_h,
                fill=(0.045, 0.040, 0.052, 0.94),
                border=(0.40, 0.34, 0.36, 0.90),
                border_width=max(2.0, 2.5 * scale),
                accent=(header_col[0] / 255.0, header_col[1] / 255.0, header_col[2] / 255.0, 1.0),
                accent_side="top",
                accent_width=max(4.0, 5.0 * scale),
            )

            hdr_tex = self._text(header_txt, 44, header_col, 3)
            sr.draw_sprite(
                hdr_tex,
                (w - hdr_tex.width * scale) * 0.5,
                card_y + 22.0 * scale,
                hdr_tex.width * scale,
                hdr_tex.height * scale,
            )

            rank_badge = self._text(f"STYLE  {p_grade}  —  {p_title}", 20, (p_rgb[0], p_rgb[1], p_rgb[2], 255), 2)
            sr.draw_sprite(
                rank_badge,
                (w - rank_badge.width * scale) * 0.5,
                card_y + 78.0 * scale,
                rank_badge.width * scale,
                rank_badge.height * scale,
            )

            rows = [
                ("SCORE", f"{arcade.score:,}"),
                ("TIME", time_str),
                ("REACHED", reached_str),
                ("KILLS", f"{arcade.kills}   ({arcade.headshots} HS)"),
            ]
            ry = card_y + 122.0 * scale
            row_h = 36.0 * scale
            pad_x = 34.0 * scale
            for lbl, val in rows:
                lbl_tex = self._text(lbl, 16, (168, 174, 184, 255), 2)
                val_tex = self._text(val, 18, (246, 242, 232, 255), 2)
                sr.draw_sprite(lbl_tex, card_x + pad_x, ry, lbl_tex.width * scale, lbl_tex.height * scale)
                sr.draw_sprite(
                    val_tex,
                    card_x + card_w - pad_x - val_tex.width * scale,
                    ry - 1.0 * scale,
                    val_tex.width * scale,
                    val_tex.height * scale,
                )
                ry += row_h

            foot_tex = self._text("T  RESTART     M  MAIN MENU", 16, (214, 208, 196, 245), 2)
            sr.draw_sprite(
                foot_tex,
                (w - foot_tex.width * scale) * 0.5,
                card_y + card_h - 38.0 * scale,
                foot_tex.width * scale,
                foot_tex.height * scale,
            )
            return

        # 4. Duck / Incoming Callout (no bottom-right controls box)
        if arcade.is_ducked:
            cov_tex = self._text("DUCKED IN COVER", 21, (110, 244, 255, 255), 2)
            sr.draw_sprite(
                cov_tex, (w - cov_tex.width * scale) * 0.5, h * 0.84, cov_tex.width * scale, cov_tex.height * scale
            )
        elif incoming_danger and arcade.is_locked_in_post and arcade.state == "combat":
            warn_tex = self._text("INCOMING!  STRAFE OR DUCK", 18, (255, 198, 64, 255), 2)
            sr.draw_sprite(
                warn_tex, (w - warn_tex.width * scale) * 0.5, h * 0.16, warn_tex.width * scale, warn_tex.height * scale
            )

        # 5. Center Arcade Callout Banner
        if arcade.banner_text:
            bt = self._text(arcade.banner_text, 56, (250, 232, 118, 255), 4)
            bw = bt.width * scale
            bh = bt.height * scale
            sub_tex = (
                self._text(arcade.banner_subtext, 22, (242, 236, 224, 255), 2)
                if arcade.banner_subtext
                else None
            )
            sw = sub_tex.width * scale if sub_tex else 0.0
            sh = sub_tex.height * scale if sub_tex else 0.0
            pan_w = max(bw, sw) + 60.0 * scale
            pan_h = bh + (sh + 12.0 * scale if sub_tex else 0.0) + 32.0 * scale
            pan_x = (w - pan_w) * 0.5
            pan_y = h * 0.34 - pan_h * 0.5
            self._draw_panel(
                pan_x,
                pan_y,
                pan_w,
                pan_h,
                fill=(0.03, 0.025, 0.035, 0.72),
                border=(0.88, 0.22, 0.18, 0.75),
                border_width=max(1.5, 2.0 * scale),
                accent=(0.96, 0.22, 0.16, 0.96),
                accent_side="top",
                accent_width=max(3.0, 4.0 * scale),
            )
            sr.draw_sprite(bt, (w - bw) * 0.5, pan_y + 14.0 * scale, bw, bh)
            if sub_tex is not None:
                sr.draw_sprite(sub_tex, (w - sw) * 0.5, pan_y + 22.0 * scale + bh, sw, sh)
