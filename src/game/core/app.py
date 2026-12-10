"""Main application and game loop."""

import math
import time
import ctypes
import random
import numpy as np
from pathlib import Path

import glfw
import glm
from OpenGL.GL import (
    GL_ARRAY_BUFFER,
    GL_BLEND,
    GL_CLAMP_TO_EDGE,
    GL_COLOR_ATTACHMENT0,
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH24_STENCIL8,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_STENCIL_ATTACHMENT,
    GL_DEPTH_TEST,
    GL_DYNAMIC_DRAW,
    GL_FLOAT,
    GL_FRAMEBUFFER,
    GL_FRAMEBUFFER_COMPLETE,
    GL_LINEAR,
    GL_LINES,
    GL_LINE_SMOOTH,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_RENDERBUFFER,
    GL_RGBA,
    GL_RGBA8,
    GL_SRC_ALPHA,
    GL_STATIC_DRAW,
    GL_TEXTURE0,
    GL_TEXTURE_2D,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_TRIANGLES,
    GL_UNSIGNED_BYTE,
    glActiveTexture,
    glBindBuffer,
    glBindFramebuffer,
    glBindRenderbuffer,
    glBindTexture,
    glBindVertexArray,
    glBlendFunc,
    glBufferData,
    glCheckFramebufferStatus,
    glClear,
    glClearColor,
    glDeleteFramebuffers,
    glDeleteRenderbuffers,
    glDeleteTextures,
    glDepthMask,
    glDisable,
    glDrawArrays,
    glEnable,
    glEnableVertexAttribArray,
    glFramebufferRenderbuffer,
    glFramebufferTexture2D,
    glGenBuffers,
    glGenFramebuffers,
    glGenRenderbuffers,
    glGenTextures,
    glGenVertexArrays,
    glLineWidth,
    glRenderbufferStorage,
    glTexImage2D,
    glTexParameteri,
    glVertexAttribPointer,
    glViewport,
)

from src.game.rendering.primitives import CubeMesh
from src.game.world.lighting import (
    MAX_POINT_LIGHTS,
    PointLight,
    upload_point_lights,
)
from src.game.rendering.shader import Shader
from src.game.rendering.visual_feedback import VisualFeedbackSystem
from src.game.world.world import World
from src.game.rendering.world_renderer import WorldRenderer
from src.game.entities.player import Player
from src.game.world.collision import Collision
from src.game.rendering.hud import HUD
from src.game.entities.enemy import RangedProjectile
from src.game.rendering.melee_enemy_model import (
    ANIM_DURATIONS,
    Enemy3DRenderer,
    ExplodingEnemy3D,
    MeleeEnemy3D,
    RangedEnemy3D,
)
from src.game.world.level_props_3d import LevelProp3D, LevelPropRenderer
from src.game.entities.combat import resolve_shot
from src.game.entities.pickup import AmmoBox, HealthPickup
from src.game.rendering.psx_model_renderer import PsxModelRenderer
from src.game.core.audio import Audio
from src.game.generation import generate_floor
from src.game.core.records import save_record
from src.game.core.run_records import save_run_record
from src.game.core.run_state import RunState
from src.game.arcade.arcade_mode import (
    ARCADE_DARK_STYLE,
    ArcadeInputState,
    ArcadeModeController,
    draw_arcade_structures,
    load_arcade_course,
    screen_reticle_ray,
)
from src.game.arcade.arcade_nav import step_arcade_enemy
from src.game.arcade.arduino_gun import ArduinoGunController
from src.game.core.settings import SHADER_MODES, load_settings, save_settings
from src.game.world.level_config import (
    ACTIVE_LEVEL,
    BLOCKBENCH_SPAWNS,
    LEVELS_DIRECTORY,
)


# Enemy voice/attack sounds stay optional while their assets are being edited.
# Expected files in assets/audio/:
#   {melee,ranged,exploder}_{damaged,idle,aggro,attack}.wav
#   ranged_bullet.wav
#   explosion.wav (detonations only; always played)
ENEMY_AUDIO_ENABLED = True

MODIFIER_LABELS: dict[str, str] = {
    "open_cover": "MODIFIER: VOLATILE COVER (EXPLOSIVE BARRELS)",
    "deep_pits": "MODIFIER: DEEP PITS (+RANGED SIGHTLINES)",
    "restless_dead": "MODIFIER: RESTLESS DEAD (+12% MELEE SPEED)",
    "volatile_power": "MODIFIER: VOLATILE POWER (+25% BLAST RADIUS)",
    "blood_rites": "MODIFIER: BLOOD RITES (+8 HP ON HEADSHOT KILL)",
    "terminal_depth": "MODIFIER: TERMINAL DEPTH (+5 HP HEADSHOTS & +AGGRO)",
}


class App:
    SIMULATION_STEP = 1.0 / 120.0

    def __init__(self) -> None:
        if not glfw.init():
            raise RuntimeError("Could not initialize GLFW")

        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)

        level_name = Path(ACTIVE_LEVEL).stem.replace("_", " ").title()
        self.window = glfw.create_window(
            1280,
            720,
            f"6Shooter - {level_name}",
            None,
            None,
        )
        if not self.window:
            glfw.terminate()
            raise RuntimeError("Could not create GLFW window")

        glfw.make_context_current(self.window)
        self.settings = load_settings()
        glfw.swap_interval(1 if self.settings["vsync"] else 0)
        glfw.set_window_size_callback(self.window, self._resize)
        glfw.set_key_callback(self.window, self._key_callback)
        glfw.set_mouse_button_callback(self.window, self._mouse_button_callback)

        glEnable(GL_DEPTH_TEST)
        self.enemy_renderer = Enemy3DRenderer()
        self.prop_renderer = LevelPropRenderer()
        glViewport(0, 0, 1280, 720)
        self.window_width = 1280
        self.window_height = 720
        self.hud = HUD(
            self.window_width,
            self.window_height,
        )

        self.shader = Shader(
            "assets/shaders/basic.vert",
            "assets/shaders/basic.frag",
        )
        self.speed_lines_shader = Shader(
            "assets/shaders/fullscreen.vert",
            "assets/shaders/speed_lines.frag",
        )
        self.post_process_shader = Shader(
            "assets/shaders/fullscreen.vert",
            "assets/shaders/post_process.frag",
        )
        self.screen_shader = Shader(
            "assets/shaders/fullscreen.vert",
            "assets/shaders/screen_shader.frag",
        )
        self._screen_fbo = 0
        self._screen_color_tex = 0
        self._screen_depth_rbo = 0
        self._screen_fbo_size = (0, 0)
        self._init_screen_fbo(self.window_width, self.window_height)
        self.enemy_shader = Shader(
            "assets/shaders/enemy.vert",
            "assets/shaders/enemy.frag",
        )
        self.speed_lines_opacity = 0.0
        fullscreen_vertices = np.array([
            -1.0, -1.0,
             1.0, -1.0,
            -1.0,  1.0,
            -1.0,  1.0,
             1.0, -1.0,
             1.0,  1.0,
        ], dtype=np.float32)
        self.fullscreen_vao = glGenVertexArrays(1)
        self.fullscreen_vbo = glGenBuffers(1)
        glBindVertexArray(self.fullscreen_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.fullscreen_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            fullscreen_vertices.nbytes,
            fullscreen_vertices,
            GL_STATIC_DRAW,
        )
        glVertexAttribPointer(0, 2, GL_FLOAT, False, 2 * 4, ctypes.c_void_p(0))
        glEnableVertexAttribArray(0)
        self.tracer_vao = glGenVertexArrays(1)
        self.tracer_vbo = glGenBuffers(1)
        glBindVertexArray(self.tracer_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            12 * 4,
            None,
            GL_DYNAMIC_DRAW,
        )
        glVertexAttribPointer(0, 3, GL_FLOAT, False, 6 * 4, None)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(1, 3, GL_FLOAT, False, 6 * 4, ctypes.c_void_p(12))
        glEnableVertexAttribArray(1)
        self.cube = CubeMesh()
        self.world_renderer = WorldRenderer()
        self.psx_model_renderer = self._create_psx_model_renderer()
        self.current_level = ACTIVE_LEVEL
        self.available_level_files = self._scan_available_levels()
        self.run_state: RunState | None = None
        self.arcade_mode: ArcadeModeController | None = None
        self._last_projection = glm.mat4(1.0)
        self._last_view = glm.mat4(1.0)
        self.run_finished = False
        self.floor_card_timer = 0.0
        self.active_modifier: str | None = None
        self.inspector_enabled = False
        self.god_mode = False
        self.arduino_gun = ArduinoGunController()
        self.scene = "menu"
        self.menu_index = 0
        self.settings_return = "menu"
        self.windowed_size = (1280, 720)
        if self.settings["fullscreen"]:
            self._apply_video_settings()
        self.tutorial_seen = False
        self.controls_card_timer = 0.0
        self.damage_flash_timer = 0.0
        self._simulation_accumulator = 0.0
        self._load_level(ACTIVE_LEVEL)
        self._set_scene("menu")
        glfw.set_cursor_pos_callback(self.window, self._mouse_callback)

        self.first_mouse = True
        self.last_mouse_x = 640.0
        self.last_mouse_y = 360.0
        self.last_time = glfw.get_time()
        self.audio = Audio(
            master_volume=self.settings["master_volume"],
            music_volume=self.settings["music_volume"],
            sfx_volume=self.settings["sfx_volume"],
            enemy_volume=self.settings.get("enemy_volume", 0.8),
        )
        self.audio.play_music()

        # Visual feedback system (blood, hit markers, screen shake)
        self.visual_feedback = VisualFeedbackSystem(
            self.hud.sprite_renderer,
            self.window_width,
            self.window_height,
        )

    @staticmethod
    def _create_psx_model_renderer() -> PsxModelRenderer | None:
        """Load the pickup meshes, falling back to the procedural cubes."""
        try:
            renderer = PsxModelRenderer()
        except Exception:
            return None
        renderer.load_pickup("health")
        renderer.load_pickup("ammo")
        return renderer

    def _scan_available_levels(self) -> list[str]:
        """List finishable levels so work-in-progress maps stay hidden."""
        try:
            levels = sorted(
                path.name
                for path in LEVELS_DIRECTORY.iterdir()
                if path.suffix.lower() == ".bbmodel"
                and path.stem.lower().startswith("level")
                and World.is_playable_level(path)
            )
        except OSError:
            levels = []
        return levels or [ACTIVE_LEVEL]

    def _available_levels(self) -> list[str]:
        """Return the cached list of finishable levels."""
        levels = getattr(self, "available_level_files", None)
        if levels is None:
            levels = self._scan_available_levels()
            self.available_level_files = levels
        return list(levels)

    @staticmethod
    def _display_level_name(level_name: str) -> str:
        """Turn 'level1' into 'Level 1' for menus and the window title."""
        stem = Path(level_name).stem.replace("_", " ").title()
        spaced = []
        for index, character in enumerate(stem):
            if (
                character.isdigit()
                and index
                and not stem[index - 1].isdigit()
                and stem[index - 1] not in " ."
            ):
                spaced.append(" ")
            spaced.append(character)
        return "".join(spaced)

    def _load_level(self, level_name: str) -> None:
        """Load a level, its spawn, and a fresh run state."""
        self.current_level = level_name
        self.run_state = None
        self.run_finished = False
        self.arcade_mode = None
        self.floor_card_timer = 0.0
        self.active_modifier = None
        glfw.set_window_title(
            self.window,
            "6Shooter - " + self._display_level_name(level_name),
        )
        self.world = World()
        level_path = LEVELS_DIRECTORY / level_name
        self.world.load_level(level_path)
        if hasattr(self, "world_renderer"):
            self.world_renderer.load_level(self.world, level_path)
        self.collision = Collision(self.world)
        if self.world.spawn_position is not None:
            self.spawn_position = glm.vec3(self.world.spawn_position)
        elif level_name in BLOCKBENCH_SPAWNS:
            self.spawn_position = glm.vec3(*BLOCKBENCH_SPAWNS[level_name])
        else:
            raise RuntimeError(
                f"No spawn position configured for level: {level_name}"
            )
        self.spawn_yaw = self._infer_level_spawn_yaw()
        self._reset_level_state()

    def _start_run(self, seed: int | None = None) -> None:
        """Start a new five-floor procedural run."""
        self.arcade_mode = None
        if seed is None:
            seed = random.SystemRandom().randrange(1, 2**31)
        self.run_state = RunState(seed=int(seed))
        self.run_finished = False
        self._load_generated_floor(1)
        self._set_scene("play")

    def _start_arcade(
        self,
        seed: int | None = None,
        *,
        loop_count: int = 1,
        carry_score: int = 0,
        carry_combo: int = 1,
        carry_health: float | None = None,
        carry_ammo: int | None = None,
        carry_hs_prog: int = 0,
        carry_player_pos: glm.vec3 | None = None,
        carry_aim: tuple[float, float] | None = None,
    ) -> None:
        """Start (or loop) the 4-room Arcade Mode built on assets/levels/arcade.bbmodel."""
        if seed is None:
            seed = random.SystemRandom().randrange(1, 2**31)
        self.run_state = None
        self.run_finished = False
        self.current_level = f"arcade-loop-{loop_count}"
        if hasattr(self, "window"):
            glfw.set_window_title(self.window, f"6Shooter - ARCADE MODE (Loop {loop_count})")

        box_specs, rooms, spawn_pos = load_arcade_course(
            include_spawn_wall=(loop_count == 1)
        )
        self.world = World()
        self.world.boxes = [(b.position, b.scale, glm.vec3(0.45)) for b in box_specs]
        self.world.box_materials = [b.material for b in box_specs]
        self.world.box_texture_slots = [b.texture_slot for b in box_specs]
        self.world.slopes = []
        self.world.spawn_position = glm.vec3(spawn_pos)
        self.world.visual_style = ARCADE_DARK_STYLE
        self.world.theme_name = f"Arcade Loop {loop_count}"
        if hasattr(self, "world_renderer"):
            self.world_renderer.load_generated(self.world)
        self.collision = Collision(self.world)

        self.arcade_mode = ArcadeModeController(rooms, seed=int(seed), loop_count=loop_count)
        self.arcade_mode.score = carry_score
        self.arcade_mode.combo = carry_combo
        self.arcade_mode.headshot_ammo_progress = carry_hs_prog
        if carry_aim is not None:
            self.arcade_mode.aim_x, self.arcade_mode.aim_y = carry_aim
            self.arcade_mode.banner_text = ""
            self.arcade_mode.banner_subtext = ""
            self.arcade_mode.banner_timer = 0.0

        # Build permanent 3D light props for all 4 rooms (dark moody lighting!)
        self._arcade_light_props = []
        for room in rooms:
            for pid, lpos, lyaw in room.light_specs:
                self._arcade_light_props.append(
                    LevelProp3D(pid, (float(lpos.x), float(lpos.y), float(lpos.z)), lyaw, 1.0)
                )

        self.spawn_position = glm.vec3(carry_player_pos) if carry_player_pos is not None else glm.vec3(spawn_pos)
        self.spawn_yaw = 90.0  # Face +Z straight down Room 1 hallway into Post 1
        self.active_modifier = None
        self._reset_level_state()
        self.enemies = []
        self.ranged_enemies = []
        self.exploders = []
        self.pickups = []
        if carry_health is not None:
            self.player.health = max(25.0, min(100.0, float(carry_health)))
        if carry_ammo is not None:
            self.player.weapons[0].current_ammo = max(1, min(6, int(carry_ammo)))

        self._sync_arcade_props_and_collision()
        if hasattr(self, "prop_renderer"):
            self.arcade_mode.rebuild_room_nav_grid(self.world.boxes, self.prop_renderer)
        if carry_player_pos is not None:
            self.arcade_mode.apply_post_aim_parallax(self.player.camera)
            self.scene = "play"
        else:
            self._set_scene("play")

    def _sync_arcade_props_and_collision(self) -> None:
        """Keep level_props and prop_collision_boxes synced with active Arcade props & doors."""
        arcade = getattr(self, "arcade_mode", None)
        if arcade is None:
            return
        self.level_props = list(getattr(self, "_arcade_light_props", ())) + arcade.get_all_ground_props()
        self._rebuild_prop_collision_boxes()
        # Append closed doors & Post front cover walls to prop_collision_boxes
        self.world.prop_collision_boxes.extend(arcade.get_active_door_boxes())

    def _spawn_arcade_wave(self) -> None:
        """Open enemy spawner doors and spawn wave enemies inside the L-shaped alcoves."""
        arcade = getattr(self, "arcade_mode", None)
        if arcade is None:
            return
        self.enemies = []
        self.ranged_enemies = []
        self.exploders = []
        self.ranged_projectiles = []
        for door in arcade.current_room.enemy_doors:
            door.spawned_enemies.clear()
        for door, kind, pos in arcade.plan_wave_spawns():
            coords = (float(pos.x), float(pos.y), float(pos.z))
            if kind == "ranged":
                enemy = RangedEnemy3D(position=coords)
                enemy.activated = True
                self.ranged_enemies.append(enemy)
            elif kind == "exploder":
                enemy = ExplodingEnemy3D(position=coords)
                enemy.activated = True
                self.exploders.append(enemy)
            else:
                enemy = MeleeEnemy3D(position=coords)
                enemy.activated = True
                self.enemies.append(enemy)
            door.open_for_wave()
            door.spawned_enemies.append(enemy)

    def _load_generated_floor(
        self,
        floor_index: int,
        *,
        restore_snapshot: bool = False,
    ) -> None:
        """Generate a floor in memory and build its runtime state."""
        state = self.run_state
        if state is None:
            raise RuntimeError("cannot load a generated floor without a run")
        layout = generate_floor(state.seed, floor_index, state.floor_count)
        self.current_level = f"run-{state.seed}-floor-{floor_index}"
        if hasattr(self, "window"):
            glfw.set_window_title(
                self.window,
                f"6Shooter - Floor {floor_index}/{state.floor_count} - "
                f"{layout.theme.name}",
            )
        self.world = World()
        self.world.from_layout(layout)
        if hasattr(self, "world_renderer"):
            self.world_renderer.load_generated(self.world)
        self.collision = Collision(self.world)
        if self.world.spawn_position is None:
            raise RuntimeError("generated floor has no spawn position")
        self.spawn_position = glm.vec3(self.world.spawn_position)
        self.spawn_yaw = self._infer_generated_spawn_yaw(layout)
        self.active_modifier = layout.theme.modifier
        self._reset_level_state()
        self._apply_floor_modifier(self.active_modifier)
        health = (
            state.floor_entry_health
            if restore_snapshot
            else state.carried_health
        )
        ammo = (
            state.floor_entry_ammo
            if restore_snapshot
            else state.carried_ammo
        )
        health, ammo = self._apply_run_loadout(health, ammo)
        state.enter_floor(health, ammo)
        self.floor_card_timer = 4.0
        hud = getattr(self, "hud", None)
        if hud is not None:
            modifier_line = MODIFIER_LABELS.get(self.active_modifier or "", "")
            try:
                hud.show_floor_card(
                    floor_index,
                    state.floor_count,
                    layout.theme.name,
                    state.seed,
                    layout.theme.intro_line,
                    modifier_line=modifier_line,
                )
            except TypeError:
                hud.show_floor_card(
                    floor_index,
                    state.floor_count,
                    layout.theme.name,
                    state.seed,
                    layout.theme.intro_line,
                )

    def _apply_run_loadout(self, health: float, ammo: int) -> tuple[float, int]:
        """Carry health/chambers into a floor without letting a run softlock."""
        player = getattr(self, "player", None)
        applied_health = max(1.0, min(100.0, float(health)))
        applied_ammo = max(1, min(6, int(ammo)))
        if player is None:
            return applied_health, applied_ammo
        player.health = applied_health
        player.is_dead = False
        weapon = player.weapons[player.active_weapon_index]
        applied_ammo = max(1, min(weapon.max_ammo, int(ammo)))
        weapon.current_ammo = applied_ammo
        return applied_health, applied_ammo

    def _complete_run_floor(self) -> None:
        """Bank the current floor and either load the next one or finish."""
        state = self.run_state
        if state is None or state.finished:
            return
        weapon = self.player.weapons[self.player.active_weapon_index]
        state.complete_floor(
            health=self.player.health,
            ammo=weapon.current_ammo,
            kills=self.kills,
            shots_fired=self.shots_fired,
            shots_hit=self.shots_hit,
        )
        if state.finished:
            self._complete_run(completed=True)
            return
        self._load_generated_floor(state.floor_index)
        self._set_scene("play")

    def _retry_run_floor(self) -> None:
        """Spend an attempt and restore the floor-entry snapshot."""
        state = self.run_state
        if state is None or state.finished:
            return
        if not state.retry_floor():
            self._complete_run(completed=False)
            return
        self._load_generated_floor(
            state.floor_index,
            restore_snapshot=True,
        )
        self._set_scene("play")

    def _complete_run(self, completed: bool) -> None:
        """Freeze the run and show/save its results."""
        state = self.run_state
        if state is None:
            return
        if not state.finished:
            state.finish(completed)
        self.run_finished = True
        self.level_complete = True
        record = state.record()
        best = None
        is_new_best = False
        try:
            is_new_best, best = save_run_record(record)
        except (OSError, ValueError):
            best = record
        subtitle = (
            f"FLOORS {state.floors_cleared}/{state.floor_count}   "
            f"SEED {state.seed}"
        )
        hud = getattr(self, "hud", None)
        if hud is not None:
            hud.show_results(
                state.elapsed,
                state.kills,
                state.shots_hit,
                state.shots_fired,
                best_seconds=best["seconds"] if best else None,
                is_new_best=is_new_best,
                has_next_level=False,
                title="RUN COMPLETE" if completed else "RUN OVER",
                subtitle=subtitle,
                prompt="ENTER NEW RUN   T NEW RUN   M MAIN MENU",
            )

    def _restart_current(self) -> None:
        """Restart an Arcade session, campaign level, or spend an attempt in a run."""
        if getattr(self, "arcade_mode", None) is not None:
            self._start_arcade()
            return
        run_state = getattr(self, "run_state", None)
        if run_state is not None and not run_state.finished:
            self._retry_run_floor()
            return
        self._reset_level_state()
        self._set_scene("play")

    def _set_scene(self, scene: str) -> None:
        """Switch UI scenes and keep cursor capture in sync."""
        if scene == "menu":
            self.run_state = None
            self.run_finished = False
            self.floor_card_timer = 0.0
            self.arcade_mode = None
        self.scene = scene
        self.menu_index = 0
        capture = scene == "play"
        self.mouse_captured = capture
        if capture and not getattr(self, "tutorial_seen", False):
            self.controls_card_timer = 12.0
            self.tutorial_seen = True
        mode = glfw.CURSOR_DISABLED if capture else glfw.CURSOR_NORMAL
        glfw.set_input_mode(self.window, glfw.CURSOR, mode)
        self.first_mouse = True
        # Disarm the click guard so the first click in play always fires.
        self._previous_fire_pressed = False

    def _apply_video_settings(self) -> None:
        """Apply vsync and fullscreen changes from the settings menu."""
        glfw.swap_interval(1 if self.settings["vsync"] else 0)
        monitor = glfw.get_primary_monitor()
        if self.settings["fullscreen"] and monitor is not None:
            mode = glfw.get_video_mode(monitor)
            glfw.set_window_monitor(
                self.window,
                monitor,
                0,
                0,
                mode.size.width,
                mode.size.height,
                mode.refresh_rate,
            )
        else:
            width, height = self.windowed_size
            glfw.set_window_monitor(
                self.window,
                None,
                80,
                80,
                width,
                height,
                glfw.DONT_CARE,
            )

    def _rebuild_prop_collision_boxes(self) -> None:
        """Recompute solid prop AABBs, omitting destroyed plasma canisters."""
        self.world.prop_collision_boxes = []
        if not hasattr(self, "prop_renderer"):
            return
        for prop in getattr(self, "level_props", ()):
            for minimum, maximum in prop.get_world_aabbs(self.prop_renderer):
                scale = maximum - minimum
                position = (minimum + maximum) * 0.5
                self.world.prop_collision_boxes.append((
                    position,
                    scale,
                    glm.vec3(0.25),
                ))

    def _apply_floor_modifier(self, modifier: str | None) -> None:
        """Apply per-theme gameplay modifiers to enemies on the active floor."""
        if not modifier:
            return
        if modifier == "restless_dead":
            for enemy in getattr(self, "enemies", ()):
                enemy.move_speed = round(enemy.move_speed * 1.12, 2)
        elif modifier == "deep_pits":
            for enemy in getattr(self, "ranged_enemies", ()):
                enemy.aggro_range = 14.5
        elif modifier == "volatile_power":
            for enemy in getattr(self, "exploders", ()):
                enemy.explosion_radius = 5.0
                enemy.explosion_enemy_radius = 9.2
        elif modifier == "terminal_depth":
            for enemy in self._all_enemies():
                enemy.aggro_range = 15.0

    @staticmethod
    def _yaw_toward(origin: glm.vec3, target: glm.vec3) -> float:
        """Return camera yaw in degrees facing horizontally from origin to target."""
        dx = float(target.x - origin.x)
        dz = float(target.z - origin.z)
        if math.hypot(dx, dz) < 0.25:
            return -90.0
        return math.degrees(math.atan2(dz, dx))

    def _infer_generated_spawn_yaw(self, layout) -> float:
        """Face directly down the first corridor leaving the spawn room."""
        corridors = getattr(layout, "corridors", None) or ()
        if corridors:
            first = corridors[0]
            midpoint = glm.vec3(
                (float(first.start.x) + float(first.end.x)) * 0.5,
                float(self.spawn_position.y),
                (float(first.start.z) + float(first.end.z)) * 0.5,
            )
            return self._yaw_toward(self.spawn_position, midpoint)
        return self._infer_level_spawn_yaw()

    def _infer_level_spawn_yaw(self) -> float:
        """Face toward the nearest enemy or level exit on authored maps."""
        candidates = list(getattr(self.world, "melee_enemy_spawns", ()))
        candidates.extend(getattr(self.world, "ranged_enemy_spawns", ()))
        candidates.extend(getattr(self.world, "exploder_enemy_spawns", ()))
        if candidates:
            nearest = min(
                candidates,
                key=lambda p: math.hypot(
                    float(p.x - self.spawn_position.x),
                    float(p.z - self.spawn_position.z),
                ),
            )
            return self._yaw_toward(self.spawn_position, nearest)
        exit_pos = getattr(self.world, "level_exit_position", None)
        if exit_pos is not None:
            return self._yaw_toward(self.spawn_position, exit_pos)
        return -90.0

    def _init_screen_fbo(self, width: int, height: int) -> None:
        """Create or resize the offscreen framebuffer used by full-game screen shaders."""
        w = max(1, int(width))
        h = max(1, int(height))
        if self._screen_fbo and self._screen_fbo_size == (w, h):
            return
        self._cleanup_screen_fbo()
        fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, fbo)

        color_tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, color_tex)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, None)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        glFramebufferTexture2D(
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, color_tex, 0
        )

        depth_rbo = glGenRenderbuffers(1)
        glBindRenderbuffer(GL_RENDERBUFFER, depth_rbo)
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, w, h)
        glFramebufferRenderbuffer(
            GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, depth_rbo
        )

        complete = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        if complete:
            self._screen_fbo = fbo
            self._screen_color_tex = color_tex
            self._screen_depth_rbo = depth_rbo
            self._screen_fbo_size = (w, h)
        else:
            glDeleteFramebuffers(1, [fbo])
            glDeleteTextures(1, [color_tex])
            glDeleteRenderbuffers(1, [depth_rbo])
            self._screen_fbo = 0
            self._screen_color_tex = 0
            self._screen_depth_rbo = 0
            self._screen_fbo_size = (0, 0)

    def _cleanup_screen_fbo(self) -> None:
        if getattr(self, "_screen_fbo", 0):
            glDeleteFramebuffers(1, [self._screen_fbo])
            self._screen_fbo = 0
        if getattr(self, "_screen_color_tex", 0):
            glDeleteTextures(1, [self._screen_color_tex])
            self._screen_color_tex = 0
        if getattr(self, "_screen_depth_rbo", 0):
            glDeleteRenderbuffers(1, [self._screen_depth_rbo])
            self._screen_depth_rbo = 0
        self._screen_fbo_size = (0, 0)

    def _screen_shader_mode_index(self) -> int:
        mode = str(self.settings.get("shader_mode", "none")).strip().lower()
        try:
            return SHADER_MODES.index(mode)
        except ValueError:
            return 0

    def _present_screen_fbo(self, mode_index: int, elapsed_time: float) -> None:
        glBindFramebuffer(GL_FRAMEBUFFER, 0)
        glViewport(0, 0, self.window_width, self.window_height)
        glDisable(GL_DEPTH_TEST)
        glDisable(GL_BLEND)
        self.screen_shader.use()
        self.screen_shader.set_int("uSceneTexture", 0)
        self.screen_shader.set_vec2(
            "uResolution",
            float(self.window_width),
            float(self.window_height),
        )
        self.screen_shader.set_float("uTime", float(elapsed_time))
        self.screen_shader.set_int("uShaderMode", int(mode_index))
        self.screen_shader.set_float("uBrightness", float(self.settings.get("brightness", 1.0)))
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, self._screen_color_tex)
        glBindVertexArray(self.fullscreen_vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)
        glEnable(GL_DEPTH_TEST)

    def _reset_level_state(self) -> None:
        """Restore the player, enemies, and pickups to the level start."""
        self.level_props = []
        self.world.prop_collision_boxes = []
        if self.world.level_prop_spawns and not hasattr(self, "prop_renderer"):
            raise RuntimeError("Level props require an initialized renderer")
        for spawn in self.world.level_prop_spawns:
            if spawn.prop_id not in self.prop_renderer.specs:
                raise ValueError(f"Unknown level prop: {spawn.prop_id}")
            prop = LevelProp3D(
                spawn.prop_id,
                position=(
                    spawn.position.x,
                    spawn.position.y,
                    spawn.position.z,
                ),
                yaw_degrees=spawn.yaw_degrees,
                scale=spawn.scale,
            )
            self.level_props.append(prop)
        self._rebuild_prop_collision_boxes()

        self.player = Player(glm.vec3(self.spawn_position))
        self.player.mouse_sensitivity = self.settings["mouse_sensitivity"]
        spawn_yaw = getattr(self, "spawn_yaw", None)
        if spawn_yaw is not None and hasattr(self.player, "camera"):
            self.player.camera.yaw = float(spawn_yaw)
            self.player.camera.pitch = 0.0
            self.player.camera.update_vectors()
        # Every spawn and pickup comes from Blockbench markers. A level with no
        # markers simply has no enemies or pickups.
        self.enemies = [
            MeleeEnemy3D(
                position=(position.x, position.y, position.z)
            )
            for position in self.world.melee_enemy_spawns
        ]
        self.ranged_enemies = [
            RangedEnemy3D(
                position=(position.x, position.y, position.z)
            )
            for position in self.world.ranged_enemy_spawns
        ]
        self.exploders = [
            ExplodingEnemy3D(
                position=(position.x, position.y, position.z)
            )
            for position in self.world.exploder_enemy_spawns
        ]
        self.ranged_projectiles = []
        self.tracers = []
        self.pickups = [
            AmmoBox(position)
            for position in self.world.ammo_box_spawns
        ] + [
            HealthPickup(position)
            for position in self.world.health_pickup_spawns
        ]
        self.level_complete = False
        self.level_time = 0.0
        self.kills = 0
        self.shots_fired = 0
        self.shots_hit = 0
        self._previous_fire_pressed = False
        self.gun_shoot_timer = 0.0
        self.hitmarker_timer = 0.0
        self.hitmarker_headshot = False
        self.hitstop_timer = 0.0
        self._simulation_accumulator = 0.0
        self.fov = self.settings["fov"]
        self.speed_lines_opacity = 0.0
        self.damage_flash_timer = 0.0
        self.controls_card_timer = 0.0
        self.first_mouse = True
        visual_feedback = getattr(self, "visual_feedback", None)
        if visual_feedback is not None:
            visual_feedback.reset()

    def _at_level_exit(self) -> bool:
        """Return True when the player is standing on the level exit marker."""
        exit_position = self.world.level_exit_position
        if exit_position is None:
            return False
        offset = glm.vec3(
            self.player.position.x - exit_position.x,
            0.0,
            self.player.position.z - exit_position.z,
        )
        return glm.length(offset) <= 1.5

    def _check_ammo_failure(self) -> None:
        weapon = self.player.weapons[self.player.active_weapon_index]
        has_ammo_box = any(
            isinstance(pickup, AmmoBox) and not pickup.collected
            for pickup in getattr(self, "pickups", ())
        )
        if (
            weapon.current_ammo <= 0
            and not has_ammo_box
            and not getattr(self.player, "is_dead", False)
        ):
            self.player.health = 0.0
            self.player.is_dead = True
            self.player.death_reason = "out_of_ammo"
            self._play_sound("death")

    def _next_level(self) -> str | None:
        levels = self._available_levels()
        try:
            current_index = levels.index(self.current_level)
        except ValueError:
            return None
        next_index = current_index + 1
        return levels[next_index] if next_index < len(levels) else None

    def _start_next_level(self) -> None:
        next_level = self._next_level()
        if next_level is None:
            self._set_scene("levels")
            return
        self._load_level(next_level)
        self._set_scene("play")

    def _resize(self, _window, width: int, height: int) -> None:
        # Keep the rendered viewport and perspective matching the resized window.
        if width <= 0 or height <= 0:
            return
        glViewport(0, 0, width, height)
        self.window_width = width
        self.window_height = height
        self.hud.resize(width, height)
        if getattr(self, "visual_feedback", None) is not None:
            self.visual_feedback.resize(width, height)
        if getattr(self, "_screen_fbo", 0):
            self._init_screen_fbo(width, height)
        if not self.settings.get("fullscreen", False):
            self.windowed_size = (width, height)

    def _menu_rows(self) -> tuple[str, list[str], str]:
        """Return title, options, and footer for the active menu scene."""
        if self.scene == "settings":
            s = self.settings
            return (
                "SETTINGS",
                [
                    f"SENSITIVITY <{s['mouse_sensitivity']:.2f}>",
                    f"FOV <{s['fov']:.0f}>",
                    f"BRIGHTNESS <{s.get('brightness', 1.0) * 100:.0f}%>",
                    f"FULLSCREEN <{'ON' if s['fullscreen'] else 'OFF'}>",
                    f"VSYNC <{'ON' if s['vsync'] else 'OFF'}>",
                    f"SHADER <{str(s.get('shader_mode', 'none')).replace('_', ' ').upper()}>",
                    f"MASTER VOLUME <{s['master_volume'] * 100:.0f}%>",
                    f"MUSIC VOLUME <{s['music_volume'] * 100:.0f}%>",
                    f"SFX VOLUME <{s['sfx_volume'] * 100:.0f}%>",
                    f"ENEMY VOLUME <{s.get('enemy_volume', 0.8) * 100:.0f}%>",
                    "BACK",
                ],
                "CLICK OR DRAG SLIDERS   A/D ADJUST   ESC BACK",
            )
        if self.scene == "levels":
            choices = [
                self._display_level_name(name)
                for name in self._available_levels()
            ]
            return (
                "SELECT LEVEL",
                choices + ["BACK"],
                "CLICK OR ENTER TO PLAY   ESC BACK   F3 INSPECTOR",
            )
        if self.scene == "paused":
            return (
                "PAUSED",
                ["RESUME", "RESTART", "SETTINGS", "MAIN MENU"],
                "CLICK OR ENTER SELECT   ESC RESUME   T RESTART",
            )
        return (
            "6SHOOTER",
            ["RUN", "ARCADE", "CAMPAIGN", "SETTINGS", "QUIT"],
            "MOUSE OR W/S NAVIGATE   CLICK OR ENTER SELECT",
        )

    def _adjust_setting(self, direction: int) -> None:
        """Change the highlighted settings row."""
        index = self.menu_index
        s = self.settings
        if index == 0:
            s["mouse_sensitivity"] = max(
                0.02, min(0.40, s["mouse_sensitivity"] + direction * 0.01)
            )
        elif index == 1:
            s["fov"] = max(65.0, min(95.0, s["fov"] + direction * 1.0))
            self.fov = s["fov"]
        elif index == 2:
            s["brightness"] = round(max(0.50, min(1.80, float(s.get("brightness", 1.0)) + direction * 0.05)), 2)
        elif index in (3, 4):
            key = "fullscreen" if index == 3 else "vsync"
            s[key] = not s[key]
            self._apply_video_settings()
        elif index == 5:
            current = str(s.get("shader_mode", "none")).strip().lower()
            try:
                cur_idx = SHADER_MODES.index(current)
            except ValueError:
                cur_idx = 0
            step = 1 if direction >= 0 else -1
            s["shader_mode"] = SHADER_MODES[(cur_idx + step) % len(SHADER_MODES)]
        elif index in (6, 7, 8, 9):
            key = ("master_volume", "music_volume", "sfx_volume", "enemy_volume")[index - 6]
            s[key] = round(max(0.0, min(1.0, float(s.get(key, 0.8)) + direction * 0.05)), 2)
        if index <= 1:
            self.player.mouse_sensitivity = s["mouse_sensitivity"]
        save_settings(s)
        self._sync_audio_volumes()

    def _set_setting_from_ratio(self, index: int, ratio: float) -> None:
        """Set a numeric/volume settings slider directly from a [0, 1] mouse click."""
        r = max(0.0, min(1.0, float(ratio)))
        s = self.settings
        if index == 0:
            val = round(0.02 + r * (0.40 - 0.02), 2)
            s["mouse_sensitivity"] = max(0.02, min(0.40, val))
        elif index == 1:
            val = round(65.0 + r * (95.0 - 65.0))
            s["fov"] = max(65.0, min(95.0, float(val)))
            self.fov = s["fov"]
        elif index == 2:
            raw_b = 0.50 + r * (1.80 - 0.50)
            val = round(raw_b * 20.0) / 20.0
            s["brightness"] = max(0.50, min(1.80, val))
        elif index in (6, 7, 8, 9):
            key = ("master_volume", "music_volume", "sfx_volume", "enemy_volume")[index - 6]
            val = round((r * 20.0)) / 20.0
            s[key] = max(0.0, min(1.0, val))
        else:
            return
        if index <= 1 and getattr(self, "player", None) is not None:
            self.player.mouse_sensitivity = s["mouse_sensitivity"]
        save_settings(s)
        self._sync_audio_volumes()

    def _sync_audio_volumes(self) -> None:
        audio = getattr(self, "audio", None)
        if audio is not None:
            if "enemy_volume" in self.settings:
                audio.set_volumes(
                    self.settings["master_volume"],
                    self.settings["music_volume"],
                    self.settings["sfx_volume"],
                    self.settings["enemy_volume"],
                )
            else:
                audio.set_volumes(
                    self.settings["master_volume"],
                    self.settings["music_volume"],
                    self.settings["sfx_volume"],
                )

    def _play_sound(self, name: str) -> None:
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play(name)

    def _play_enemy_sound(
        self,
        name: str,
        distance: float | None = None,
        cooldown: float = 0.0,
        cooldown_key: str | None = None,
    ) -> None:
        """Play an enemy cue on the enemy channel with distance rolloff & throttling."""
        if not ENEMY_AUDIO_ENABLED:
            return
        audio = getattr(self, "audio", None)
        if audio is None or not hasattr(audio, "play_enemy"):
            return
        if distance is not None and distance > 24.0:
            return
        if cooldown > 0.0:
            now = time.monotonic()
            cds = getattr(self, "_enemy_audio_cooldowns", None)
            if cds is None:
                cds = {}
                self._enemy_audio_cooldowns = cds
            key = cooldown_key or name
            if now - cds.get(key, -1e9) < cooldown:
                return
            cds[key] = now
        gain = 1.0
        if distance is not None:
            gain = max(0.24, min(1.0, 1.0 - max(0.0, distance - 3.0) / 21.0))
        audio.play_enemy(name, gain=gain)

    def _all_enemies(self) -> tuple:
        return (
            *getattr(self, "enemies", ()),
            *getattr(self, "ranged_enemies", ()),
            *getattr(self, "exploders", ()),
        )

    def _prune_dead_enemies(self) -> None:
        for collection_name in (
            "enemies",
            "ranged_enemies",
            "exploders",
        ):
            if not hasattr(self, collection_name):
                continue
            retained = []
            for enemy in getattr(self, collection_name):
                if hasattr(enemy, "is_dead"):
                    if enemy.kind != "exploder" or not enemy.is_dead:
                        retained.append(enemy)
                elif (
                    enemy.health > 0.0
                    or getattr(enemy, "is_dying", False)
                ):
                    retained.append(enemy)
            setattr(
                self,
                collection_name,
                retained,
            )

    def _resolve_enemy_wall_collision(
        self,
        enemy,
        previous_position: glm.vec3,
    ) -> None:
        body_min, body_max = enemy.get_body_aabb()
        minimum_offset = body_min - enemy.position
        maximum_offset = body_max - enemy.position
        desired_position = glm.vec3(enemy.position)
        enemy.position = self.collision.resolve_aabb_motion(
            previous_position,
            desired_position - previous_position,
            minimum_offset,
            maximum_offset,
        )

    # Distance beyond which enemy AI is fully suspended (no movement, no LOS checks)
    ENEMY_AI_CULL_DISTANCE = 32.0
    # Distance at which enemy AI starts simplifying (no pathfinding, just basic chase)
    ENEMY_AI_SIMPLIFY_DISTANCE = 18.0
    # At most this many nearest enemies within the cull distance run full AI.
    # The rest of the live enemies inside the cull radius use throttled simplified AI so
    # skipping rooms and building large chase packs never spikes frame time.
    MAX_FULL_AI_ENEMIES = 10

    def _update_enemy_audio(
        self,
        enemy,
        delta_time: float,
        distance_to_player: float,
    ) -> None:
        """Play distance-attenuated, throttled voice/telegraph cues for one enemy."""
        if not ENEMY_AUDIO_ENABLED or enemy.is_dead:
            return
        if not hasattr(enemy, "_audio_activated"):
            enemy._audio_activated = bool(enemy.activated)
            enemy._idle_sound_timer = 3.5 + (
                abs(enemy.position.x) + abs(enemy.position.z)
            ) % 4.5
            enemy._attack_sound_played = False
        if enemy.activated and not enemy._audio_activated:
            self._play_enemy_sound(
                f"{enemy.kind}_aggro",
                distance=distance_to_player,
                cooldown=0.55,
                cooldown_key=f"aggro:{enemy.kind}",
            )
        enemy._audio_activated = bool(enemy.activated)
        if enemy.state == "attack" and not enemy._attack_sound_played:
            enemy._attack_sound_played = True
            self._play_enemy_sound(
                f"{enemy.kind}_attack",
                distance=distance_to_player,
                cooldown=0.22,
                cooldown_key=f"attack:{enemy.kind}",
            )
        elif enemy.state != "attack":
            enemy._attack_sound_played = False
        if distance_to_player <= 13.0 and enemy.state in ("idle", "walk"):
            enemy._idle_sound_timer -= delta_time
            if enemy._idle_sound_timer <= 0.0:
                self._play_enemy_sound(
                    f"{enemy.kind}_idle",
                    distance=distance_to_player,
                    cooldown=2.8,
                    cooldown_key="idle:global",
                )
                enemy._idle_sound_timer = 5.5 + abs(enemy.position.z) % 4.0

    def _apply_exploder_blast(self, enemy) -> None:
        """Damage nearby enemies exactly once when an exploder detonates."""
        if getattr(enemy, "_blast_applied", False):
            return
        enemy._blast_applied = True
        blast_center = glm.vec3(enemy.position)
        blast_radius = getattr(enemy, "explosion_enemy_radius", 7.5)
        blast_damage = getattr(enemy, "attack_damage", 55.0)
        enemy_multiplier = getattr(
            enemy,
            "explosion_enemy_damage_multiplier",
            3.0,
        )
        for other in self._all_enemies():
            if (
                other is enemy
                or other.health <= 0.0
                or getattr(other, "is_dead", False)
            ):
                continue
            other_distance = glm.length(glm.vec3(
                other.position.x - blast_center.x,
                0.0,
                other.position.z - blast_center.z,
            ))
            if other_distance <= blast_radius:
                other.on_hit(
                    blast_damage * enemy_multiplier,
                    is_headshot=False,
                )
                if ENEMY_AUDIO_ENABLED:
                    self._play_enemy_sound(
                        f"{other.kind}_damaged",
                        distance=other_distance,
                        cooldown=0.14,
                        cooldown_key="damaged:global",
                    )

    def _apply_canister_blast(self, prop: LevelProp3D) -> None:
        """Detonate a shot volatile_plasma_canister, damaging nearby enemies and player."""
        if getattr(prop, "_blast_applied", False):
            return
        prop._blast_applied = True
        self._play_sound("explosion")
        visual_feedback = getattr(self, "visual_feedback", None)
        if visual_feedback is not None and hasattr(visual_feedback, "shake"):
            visual_feedback.shake.add_trauma(0.45)

        blast_center = glm.vec3(prop.position)
        modifier = getattr(self, "active_modifier", None)
        radius_scale = 1.25 if modifier == "volatile_power" else 1.0
        player_radius = 3.8 * radius_scale
        enemy_radius = 6.5 * radius_scale
        enemy_damage = 150.0

        player = getattr(self, "player", None)
        if player is not None and not getattr(player, "is_dead", False):
            player_dist = glm.length(glm.vec3(
                player.position.x - blast_center.x,
                0.0,
                player.position.z - blast_center.z,
            ))
            if player_dist <= player_radius:
                player.take_damage(45.0)

        for enemy in self._all_enemies():
            if enemy.health <= 0.0 or getattr(enemy, "is_dead", False):
                continue
            enemy_dist = glm.length(glm.vec3(
                enemy.position.x - blast_center.x,
                0.0,
                enemy.position.z - blast_center.z,
            ))
            if enemy_dist <= enemy_radius:
                was_alive = enemy.health > 0.0
                if hasattr(enemy, "on_hit"):
                    enemy.on_hit(enemy_damage, is_headshot=False)
                else:
                    enemy.take_damage(enemy_damage, enemy.position.y, headshot_multiplier=1.0)
                if was_alive and enemy.health <= 0.0:
                    self.kills = getattr(self, "kills", 0) + 1
                    if visual_feedback is not None:
                        visual_feedback.on_kill()

        self._rebuild_prop_collision_boxes()

    def _update_enemies(self, delta_time: float) -> None:
        all_enemies = list(self._all_enemies())
        player_pos = self.player.position

        arcade = getattr(self, "arcade_mode", None)
        if arcade is not None and arcade.nav_grid is not None:
            solid_los_boxes = self.world.boxes + self.world.prop_collision_boxes
            # Fair attack token budget: max 2 simultaneous ranged shooters (3 on Loop 2+)
            max_shooters = 2 if arcade.loop_count <= 1 else 3
            active_shooters = sum(
                1 for e in all_enemies
                if not e.is_dead and e.kind == "ranged" and e.state == "attack"
            )
            for enemy in all_enemies:
                if enemy.is_dead:
                    continue
                allow_fire = active_shooters < max_shooters
                post_front_z = float(arcade.current_room.post.center.z) + arcade.current_room.post.depth * 0.5
                triggered, aim_override = step_arcade_enemy(
                    enemy,
                    delta_time,
                    player_pos,
                    arcade.nav_grid,
                    solid_los_boxes,
                    self.collision,
                    allow_ranged_fire=allow_fire,
                    post_front_z=post_front_z,
                    arena_bounds=arcade.current_room.arena_bounds,
                    speed_scales=arcade.enemy_speed_scales(),
                )
                dist_to_player = glm.length(enemy.position - player_pos)
                self._update_enemy_audio(enemy, delta_time, dist_to_player)
                if enemy.kind == "ranged" and enemy.state == "attack" and allow_fire:
                    active_shooters += 1
                if enemy.kind == "exploder" and getattr(enemy, "exploded", False):
                    self._apply_exploder_blast(enemy)
                    if not getattr(enemy, "_explosion_sound_played", False):
                        enemy._explosion_sound_played = True
                        self._play_sound("explosion")
                if not triggered:
                    continue
                if enemy.kind in ("melee", "exploder"):
                    self.player.take_damage(enemy.attack_damage)
                elif enemy.kind == "ranged":
                    if ENEMY_AUDIO_ENABLED:
                        self._play_enemy_sound(
                            "ranged_bullet",
                            distance=dist_to_player,
                            cooldown=0.12,
                            cooldown_key="ranged_bullet",
                        )
                    target = glm.vec3(aim_override) if aim_override is not None else (
                        self.player.position + glm.vec3(0.0, 1.32, 0.0)
                    )
                    if arcade.rng.random() < arcade.ranged_miss_chance():
                        # Deliberate near-miss whiz past the player's shoulder (30% in R1, scaling down)
                        miss_side = -1.0 if arcade.rng.random() < 0.5 else 1.0
                        target = target + glm.vec3(
                            miss_side * arcade.rng.uniform(0.90, 1.45),
                            arcade.rng.uniform(-0.18, 0.28),
                            0.0,
                        )
                    proj = RangedProjectile(
                        enemy.position + glm.vec3(0.0, 1.35, 0.0),
                        target,
                        enemy.attack_damage,
                    )
                    proj.speed = arcade.ranged_bullet_speed()
                    self.ranged_projectiles.append(proj)
            self._prune_dead_enemies()
            return

        # Compute the player distance once per live enemy. It is reused for the
        # AI cull, the full-AI budget, and the simplify flag.
        distances: dict[int, float] = {}
        for enemy in all_enemies:
            if enemy.is_dead:
                continue
            distances[id(enemy)] = glm.length(glm.vec3(
                enemy.position.x - player_pos.x,
                0.0,
                enemy.position.z - player_pos.z,
            ))

        # Keep full AI only for the nearest few enemies inside the cull radius.
        # Everything else in range still updates, but with simplified AI.
        in_range = [
            (distances[id(enemy)], enemy)
            for enemy in all_enemies
            if id(enemy) in distances
            and distances[id(enemy)] <= self.ENEMY_AI_CULL_DISTANCE
        ]
        in_range.sort(key=lambda item: item[0])
        full_ai = {id(enemy) for _, enemy in in_range[:self.MAX_FULL_AI_ENEMIES]}

        for enemy in all_enemies:
            if enemy.is_dead:
                continue

            dist_to_player = distances[id(enemy)]

            if dist_to_player > self.ENEMY_AI_CULL_DISTANCE:
                # Too far - only run gravity/vertical collision, skip AI entirely
                enemy.vertical_velocity += enemy.gravity * delta_time
                vertical_move = enemy.vertical_velocity * delta_time
                # Simple ground check without full collision
                if enemy.position.y + vertical_move <= 0.0:
                    enemy.position.y = 0.0
                    enemy.vertical_velocity = 0.0
                    enemy.on_ground = True
                else:
                    enemy.position.y += vertical_move
                    enemy.on_ground = False
                continue

            previous_position = glm.vec3(enemy.position)
            # Pass simplify flag for distant or over-budget enemies
            simplify_ai = (
                id(enemy) not in full_ai
                or dist_to_player > self.ENEMY_AI_SIMPLIFY_DISTANCE
            )
            enemy._shared_collision = getattr(self, "collision", None)
            triggered = enemy.update(
                delta_time,
                self.player.position,
                self.world.boxes,
                self.world.prop_collision_boxes,
                all_enemies,
                simplify_ai,
            )

            self._update_enemy_audio(enemy, delta_time, dist_to_player)

            # Explosions are core feedback, so they play even while optional
            # enemy voice lines are disabled.
            if enemy.kind == "exploder" and getattr(enemy, "exploded", False):
                self._apply_exploder_blast(enemy)
                if not getattr(enemy, "_explosion_sound_played", False):
                    enemy._explosion_sound_played = True
                    self._play_sound("explosion")

            if enemy.state != "die" and glm.length2(enemy.position - previous_position) > 1e-8:
                self._resolve_enemy_wall_collision(
                    enemy,
                    previous_position,
                )

            if not triggered:
                continue
            if enemy.kind in ("melee", "exploder"):
                self.player.take_damage(enemy.attack_damage)
            elif enemy.kind == "ranged":
                if ENEMY_AUDIO_ENABLED:
                    self._play_enemy_sound(
                        "ranged_bullet",
                        distance=dist_to_player,
                        cooldown=0.12,
                        cooldown_key="ranged_bullet",
                    )
                self.ranged_projectiles.append(
                    RangedProjectile(
                        enemy.position + glm.vec3(0.0, 1.35, 0.0),
                        self.player.position + glm.vec3(
                            0.0,
                            self.player.height * 0.5,
                            0.0,
                        ),
                        enemy.attack_damage,
                    )
                )

        self._prune_dead_enemies()

    def _confirm_menu(self) -> None:
        """Activate the highlighted menu row."""
        if self.scene == "menu":
            if self.menu_index == 0:
                self._start_run()
            elif self.menu_index == 1:
                self._start_arcade()
            elif self.menu_index == 2:
                self._set_scene("levels")
            elif self.menu_index == 3:
                self.settings_return = "menu"
                self._set_scene("settings")
            else:
                glfw.set_window_should_close(self.window, True)
        elif self.scene == "levels":
            choices = self._available_levels()
            if self.menu_index < len(choices):
                self._load_level(choices[self.menu_index])
                self._set_scene("play")
            else:
                self._set_scene("menu")
        elif self.scene == "paused":
            if self.menu_index == 0:
                self._set_scene("play")
            elif self.menu_index == 1:
                self._restart_current()
            elif self.menu_index == 2:
                self.settings_return = "paused"
                self._set_scene("settings")
            else:
                self._set_scene("menu")
        elif self.scene == "settings":
            if self.menu_index == len(self._menu_rows()[1]) - 1:
                save_settings(self.settings)
                self._set_scene(self.settings_return)
            elif self.menu_index in (3, 4, 5):
                self._adjust_setting(1)

    def _menu_key(self, key: int) -> None:
        options = self._menu_rows()[1]
        count = len(options)
        if key in (glfw.KEY_W, glfw.KEY_UP):
            self.menu_index = (self.menu_index - 1) % count
        elif key in (glfw.KEY_S, glfw.KEY_DOWN):
            self.menu_index = (self.menu_index + 1) % count
        elif self.scene == "settings" and key in (glfw.KEY_A, glfw.KEY_LEFT):
            self._adjust_setting(-1)
        elif self.scene == "settings" and key in (glfw.KEY_D, glfw.KEY_RIGHT):
            self._adjust_setting(1)
        elif key in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER, glfw.KEY_SPACE):
            self._confirm_menu()
        elif key == glfw.KEY_T and self.scene == "paused":
            self._restart_current()
        elif key == glfw.KEY_ESCAPE:
            if self.scene == "settings":
                save_settings(self.settings)
                self._set_scene(self.settings_return)
            elif self.scene == "paused":
                self._set_scene("play")
            elif self.scene == "levels":
                self._set_scene("menu")
            else:
                glfw.set_window_should_close(self.window, True)

    def _key_callback(self, _window, key: int, _scancode: int, action: int, _mods: int) -> None:
        if action != glfw.PRESS:
            return
        if key == getattr(glfw, "KEY_F11", 300):
            self.settings["fullscreen"] = not self.settings.get("fullscreen", False)
            self._apply_video_settings()
            save_settings(self.settings)
            return
        if key == getattr(glfw, "KEY_F6", 295):
            arcade = getattr(self, "arcade_mode", None)
            if arcade is not None and self.scene == "play":
                self.enemies = []
                self.ranged_enemies = []
                self.exploders = []
                self.ranged_projectiles = []
                if arcade.state == "countdown":
                    arcade.state = "combat"
                    arcade.state_timer = 0.0
            return
        if key == getattr(glfw, "KEY_F8", 297):
            arcade = getattr(self, "arcade_mode", None)
            if arcade is not None:
                arcade.aim_x = 0.5
                arcade.aim_y = 0.5
            return
        if key == getattr(glfw, "KEY_F7", 296):
            self.god_mode = not getattr(self, "god_mode", False)
            if self.god_mode and getattr(self, "player", None) is not None:
                self.player.health = 100.0
                self.player.is_dead = False
                weapon = self.player.weapons[self.player.active_weapon_index]
                weapon.current_ammo = weapon.max_ammo
            return
        if self.scene != "play":
            self._menu_key(key)
            return
        if getattr(self, "run_finished", False):
            if key in (
                glfw.KEY_T,
                glfw.KEY_N,
                glfw.KEY_ENTER,
                glfw.KEY_KP_ENTER,
                glfw.KEY_SPACE,
            ):
                self._start_run()
            elif key in (glfw.KEY_ESCAPE, glfw.KEY_M):
                self._set_scene("menu")
            return
        if key == glfw.KEY_ESCAPE:
            self._set_scene("paused")
        elif key == getattr(glfw, "KEY_F3", 292):
            self.inspector_enabled = not getattr(self, "inspector_enabled", False)
        elif key == glfw.KEY_R:
            # R key triggers random inspect animation (interruptible by shooting)
            if hasattr(self.hud, 'revolver_3d') and self.hud.use_3d_revolver:
                self.hud.revolver_3d.trigger_inspect("cycle")
        elif key == glfw.KEY_T:
            # T restarts the level; in a run this spends an attempt.
            self._restart_current()
        elif key == glfw.KEY_M and (
            self.player.is_dead
            or self.level_complete
            or (getattr(self, "arcade_mode", None) is not None and self.arcade_mode.is_finished)
        ):
            self._set_scene("menu")
        elif key in (glfw.KEY_N, glfw.KEY_ENTER, glfw.KEY_KP_ENTER) and self.level_complete:
            if getattr(self, "run_state", None) is not None:
                self._start_run()
            else:
                self._start_next_level()
        elif key == glfw.KEY_SPACE and not (
            self.player.is_dead or self.level_complete
        ):
            self.player.try_jump()

    def _cursor_to_hud_coords(
        self,
        mouse_x: float,
        mouse_y: float,
    ) -> tuple[float, float]:
        """Map GLFW window cursor coordinates into HUD framebuffer pixel space."""
        hud = getattr(self, "hud", None)
        hud_w = float(getattr(hud, "screen_width", getattr(self, "window_width", 1280)))
        hud_h = float(getattr(hud, "screen_height", getattr(self, "window_height", 720)))
        window = getattr(self, "window", None)
        if window is not None and hasattr(glfw, "get_window_size"):
            try:
                win_w, win_h = glfw.get_window_size(window)
                if win_w > 0 and win_h > 0:
                    return (
                        mouse_x * (hud_w / float(win_w)),
                        mouse_y * (hud_h / float(win_h)),
                    )
            except Exception:
                pass
        return float(mouse_x), float(mouse_y)

    def _mouse_button_callback(
        self,
        _window,
        button: int,
        action: int,
        _mods: int,
    ) -> None:
        if button != glfw.MOUSE_BUTTON_LEFT:
            return
        if action == glfw.RELEASE:
            self._dragging_slider_index = None
            return
        if action != glfw.PRESS or self.scene == "play":
            return

        hud = getattr(self, "hud", None)
        if hud is None or not hasattr(hud, "menu_hit_test"):
            if self.scene == "paused":
                self._set_scene("play")
            return

        mx, my = getattr(self, "_menu_cursor_pos", (0.0, 0.0))
        if getattr(self, "window", None) is not None and hasattr(glfw, "get_cursor_pos"):
            try:
                cx, cy = glfw.get_cursor_pos(self.window)
                mx, my = self._cursor_to_hud_coords(cx, cy)
            except Exception:
                pass

        hit_index, slider_ratio = hud.menu_hit_test(mx, my)
        if hit_index is None:
            return

        options = self._menu_rows()[1]
        if not 0 <= hit_index < len(options):
            return

        self.menu_index = hit_index
        if self.scene == "settings" and hit_index in (0, 1, 2, 6, 7, 8, 9):
            if slider_ratio is not None:
                self._set_setting_from_ratio(hit_index, slider_ratio)
                self._dragging_slider_index = hit_index
            else:
                self._adjust_setting(1)
        else:
            self._confirm_menu()
            if self.scene == "play":
                # Keep click guard armed until the menu click button is released
                self._previous_fire_pressed = True

    def _mouse_callback(self, _window, mouse_x: float, mouse_y: float) -> None:
        if self.scene != "play":
            hud_x, hud_y = self._cursor_to_hud_coords(mouse_x, mouse_y)
            self._menu_cursor_pos = (hud_x, hud_y)
            hud = getattr(self, "hud", None)
            if hud is not None and hasattr(hud, "menu_hit_test"):
                drag_idx = getattr(self, "_dragging_slider_index", None)
                if drag_idx is not None and self.scene == "settings":
                    slider_rect = getattr(hud, "_menu_slider_rects", {}).get(drag_idx)
                    if slider_rect is not None and slider_rect[2] > 0.0:
                        ratio = (hud_x - slider_rect[0]) / slider_rect[2]
                        self._set_setting_from_ratio(drag_idx, ratio)
                        return
                hit_index, _ = hud.menu_hit_test(hud_x, hud_y)
                if hit_index is not None:
                    options = self._menu_rows()[1]
                    if 0 <= hit_index < len(options):
                        self.menu_index = hit_index
            return

        if not self.mouse_captured:
            return

        if self.first_mouse:
            self.last_mouse_x = mouse_x
            self.last_mouse_y = mouse_y
            self.first_mouse = False

        offset_x = mouse_x - self.last_mouse_x
        offset_y = self.last_mouse_y - mouse_y
        self.last_mouse_x = mouse_x
        self.last_mouse_y = mouse_y

        arcade = getattr(self, "arcade_mode", None)
        if arcade is not None:
            sens = max(0.02, float(self.settings.get("mouse_sensitivity", 0.12)))
            scale_x = sens * 0.0085
            scale_y = sens * 0.0110
            arcade.aim_x = max(0.04, min(0.96, arcade.aim_x + offset_x * scale_x))
            arcade.aim_y = max(0.04, min(0.96, arcade.aim_y - offset_y * scale_y))
            return
        self.player.process_mouse_movement(offset_x, offset_y)

    def _fire_revolver(self) -> None:
        arcade = getattr(self, "arcade_mode", None)
        if arcade is not None and arcade.is_ducked:
            return
        weapon = self.player.weapons[self.player.active_weapon_index]
        aim_cam = self.player.camera
        if arcade is not None:
            ray_o, ray_d = screen_reticle_ray(
                arcade.aim_x,
                arcade.aim_y,
                self._last_projection,
                self._last_view,
                self.player.camera.position,
            )
            aim_cam = type("ArcadeReticleCam", (), {"position": ray_o, "front": ray_d})()
        result = resolve_shot(
            aim_cam,
            self.collision,
            self._all_enemies(),
            weapon,
            fire_shot=lambda: self.player.fire_weapon(self.collision),
            props=getattr(self, "level_props", ()),
        )
        if arcade is not None and result.fired:
            bonus_bullet = arcade.register_shot(
                result.hit,
                result.killed,
                result.headshot,
                weapon.current_ammo,
                weapon.max_ammo,
            )
            if bonus_bullet and weapon.current_ammo < weapon.max_ammo:
                weapon.current_ammo += 1
                self._play_sound("pickup")
        if not result.fired:
            # A rate-limited click is not an empty-chamber sound.
            if weapon.current_ammo <= 0:
                self._play_sound("empty")
            self.gun_shoot_timer = 0.06
            if arcade is None:
                self._check_ammo_failure()
            return

        if getattr(self, "god_mode", False):
            weapon.current_ammo = weapon.max_ammo
        self._play_sound("shoot")
        self.shots_fired += 1
        self.gun_shoot_timer = 0.2
        # Trigger 3D viewmodel fire animation (interrupts inspect)
        if getattr(self, 'hud', None) and hasattr(self.hud, 'revolver_3d') and self.hud.use_3d_revolver:
            self.hud.revolver_3d.trigger_fire(has_ammo=(weapon.current_ammo > 0))
        if result.hit:
            self._play_sound("headshot" if result.headshot else "hit")
            self.shots_hit += 1
            if result.killed and result.enemy is not None:
                self.kills += 1
                self.visual_feedback.on_kill()
                modifier = getattr(self, "active_modifier", None)
                if result.headshot and modifier in ("blood_rites", "terminal_depth"):
                    heal_amount = 8.0 if modifier == "blood_rites" else 5.0
                    if hasattr(self.player, "heal"):
                        self.player.heal(heal_amount)
            self.hitmarker_timer = 0.14
            self.hitmarker_headshot = result.headshot
            # 30 ms of hitstop makes landed shots feel weighty.
            self.hitstop_timer = 0.03
            if ENEMY_AUDIO_ENABLED and result.enemy is not None:
                kind = getattr(result.enemy, "kind", "enemy")
                cue = f"{kind}_death" if result.killed else f"{kind}_damaged"
                dist = glm.length(result.end - result.origin)
                self._play_enemy_sound(
                    cue,
                    distance=dist,
                    cooldown=0.16 if result.killed else 0.14,
                    cooldown_key="death:global" if result.killed else "damaged:global",
                )
            # Visual feedback - calculate direction from origin to end
            shot_offset = result.end - result.origin
            if glm.length(shot_offset) > 1e-6:
                hit_dir = glm.normalize(shot_offset)
            else:
                hit_dir = -glm.normalize(self.player.camera.front)
            wall_hit = None
            if self.collision is not None:
                hit_wall, _, w_box, w_point = self.collision.raycast(
                    result.end + hit_dir * 0.05,
                    hit_dir,
                    4.5,
                )
                if hit_wall and w_box is not None:
                    b_pos, b_scale, _ = w_box
                    rel = (w_point - b_pos) / glm.vec3(
                        max(float(b_scale.x), 1e-4),
                        max(float(b_scale.y), 1e-4),
                        max(float(b_scale.z), 1e-4),
                    )
                    ax, ay, az = abs(float(rel.x)), abs(float(rel.y)), abs(float(rel.z))
                    if ax >= ay and ax >= az:
                        w_norm = glm.vec3(1.0 if rel.x >= 0.0 else -1.0, 0.0, 0.0)
                    elif ay >= ax and ay >= az:
                        w_norm = glm.vec3(0.0, 1.0 if rel.y >= 0.0 else -1.0, 0.0)
                    else:
                        w_norm = glm.vec3(0.0, 0.0, 1.0 if rel.z >= 0.0 else -1.0)
                    wall_hit = (w_point, w_norm)

            hit_screen_pos = (arcade.aim_x, arcade.aim_y) if arcade is not None else (0.5, 0.5)
            if result.headshot:
                self.hitstop_timer = 0.055
                self.visual_feedback.on_hit("headshot", result.end, -hit_dir, screen_pos=hit_screen_pos, wall_hit=wall_hit)
            elif result.killed:
                self.hitstop_timer = 0.042
                self.visual_feedback.on_hit("kill", result.end, -hit_dir, screen_pos=hit_screen_pos, wall_hit=wall_hit)
            else:
                self.visual_feedback.on_hit("body", result.end, -hit_dir, screen_pos=hit_screen_pos, wall_hit=wall_hit)

        if result.enemy is None and result.prop is None and result.world_box is not None:
            box_position = result.world_box[0]
            if self.world.is_target_box(box_position):
                # Targets are legacy practice props; they never refill ammo.
                self.world.hit_target(box_position)
                if hasattr(self, "world_renderer"):
                    self.world_renderer.load_level(
                        self.world,
                        LEVELS_DIRECTORY / self.current_level,
                    )
                self._play_sound("hit")
            else:
                self._play_sound("wall_hit")

        self.tracers.append({
            "start": result.origin,
            "end": result.end,
            "life": 0.12,
            "duration": 0.12,
        })
        self._prune_dead_enemies()
        self._check_ammo_failure()

    def _draw_tracers(
        self,
        delta_time: float,
        projection,
        view,
    ) -> None:
        for tracer in self.tracers:
            tracer["life"] -= delta_time

        self.tracers = [
            tracer for tracer in self.tracers
            if tracer["life"] > 0.0
        ]
        aiming_ranged = [
            enemy for enemy in getattr(self, "ranged_enemies", ())
            if not getattr(enemy, "is_dead", False)
            and enemy.health > 0.0
            and getattr(enemy, "state", "") == "attack"
            and 0.02 <= (getattr(enemy, "anim_time", 0.0) / ANIM_DURATIONS["attack"]) < 0.42
        ]
        if not self.tracers and not aiming_ranged:
            return

        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glEnable(GL_LINE_SMOOTH)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        self.shader.use()
        identity = glm.mat4(1.0)
        self.shader.set_mat4("uModel", identity)
        self.shader.set_mat4("uProjection", projection)
        self.shader.set_mat4("uView", view)
        self.shader.set_float("uEmissiveStrength", 1.35)

        glBindVertexArray(self.tracer_vao)
        for tracer in self.tracers:
            duration = tracer["duration"]
            fade = tracer["life"] / duration
            progress = 1.0 - fade
            segment_length = min(
                0.18,
                glm.length(tracer["end"] - tracer["start"]) * 0.12,
            )
            travel_start = (
                tracer["start"]
                + (tracer["end"] - tracer["start"]) * progress
            )
            direction = glm.normalize(
                tracer["end"] - tracer["start"]
            )
            segment_start = travel_start - direction * segment_length
            segment_end = travel_start + direction * segment_length
            vertices = np.array([
                segment_start.x, segment_start.y, segment_start.z, 0.0, 0.0, 0.0,
                segment_end.x, segment_end.y, segment_end.z, 0.0, 0.0, 0.0,
            ], dtype=np.float32)
            glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
            glBufferData(
                GL_ARRAY_BUFFER,
                vertices.nbytes,
                vertices,
                GL_DYNAMIC_DRAW,
            )
            glLineWidth(5.0)
            self.shader.set_vec3(
                "uObjectColor",
                1.0 * fade,
                0.20 * fade,
                0.02 * fade,
            )
            glDrawArrays(GL_LINES, 0, 2)
            glLineWidth(2.2)
            self.shader.set_vec3(
                "uObjectColor",
                1.0,
                0.72 * fade,
                0.18 * fade,
            )
            glDrawArrays(GL_LINES, 0, 2)

        # Draw live 3D cyan-crimson laser sight telegraph for RangedEnemy3D windup
        if aiming_ranged and hasattr(self, "player"):
            target_pos = self.player.position + glm.vec3(0.0, self.player.height * 0.55, 0.0)
            glEnable(GL_DEPTH_TEST)
            for enemy in aiming_ranged:
                progress = enemy.anim_time / ANIM_DURATIONS["attack"]
                urgency = min(1.0, progress / 0.40)
                muzzle = enemy.position + glm.vec3(0.0, 1.35, 0.0)
                laser_verts = np.array([
                    muzzle.x, muzzle.y, muzzle.z, 0.0, 0.0, 0.0,
                    target_pos.x, target_pos.y, target_pos.z, 0.0, 0.0, 0.0,
                ], dtype=np.float32)
                glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
                glBufferData(
                    GL_ARRAY_BUFFER,
                    laser_verts.nbytes,
                    laser_verts,
                    GL_DYNAMIC_DRAW,
                )
                glLineWidth(2.4 if urgency > 0.7 else 1.6)
                # Shift from electric cyan to warning crimson right before shot fires
                r_col = 0.15 + 0.85 * (urgency ** 2)
                g_col = 0.95 * (1.0 - 0.65 * (urgency ** 2))
                b_col = 1.00 * (1.0 - 0.75 * (urgency ** 2))
                self.shader.set_vec3("uObjectColor", r_col, g_col, b_col)
                glDrawArrays(GL_LINES, 0, 2)

        glLineWidth(1.0)
        glDisable(GL_LINE_SMOOTH)
        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)
        self.shader.set_float("uEmissiveStrength", 0.0)

    def _scene_point_lights(self, delta_time: float) -> list[PointLight]:
        point_lights: list[PointLight] = []
        for enemy in self.exploders:
            if len(point_lights) >= MAX_POINT_LIGHTS:
                break
            if enemy.is_dead:
                continue
            attack_progress = 0.0
            if enemy.state == "attack":
                attack_progress = min(
                    1.0,
                    enemy.anim_time / ANIM_DURATIONS["attack"],
                )
            flicker_phase = (
                enemy.anim_time * 31.0
                + enemy.position.x * 1.7
                + enemy.position.z * 2.3
            )
            pulse = 0.5 + 0.5 * math.sin(flicker_phase)
            detonation_glow = attack_progress ** 2.0
            point_lights.append((
                enemy.position + glm.vec3(0.0, 1.2, 0.0),
                glm.vec3(1.0, 0.24, 0.035),
                3.8 + 1.4 * detonation_glow,
                0.45 + 0.45 * pulse + 2.6 * detonation_glow,
            ))

        for tracer in reversed(self.tracers):
            life = tracer["life"] - delta_time
            duration = tracer["duration"]
            if life <= 0.0 or duration <= 0.0:
                continue
            fade = life / duration
            progress = 1.0 - fade
            position = tracer["start"] + (
                tracer["end"] - tracer["start"]
            ) * progress
            point_lights.append((
                position,
                glm.vec3(1.0, 0.38, 0.08),
                3.2,
                1.8 * fade,
            ))
            if len(point_lights) >= MAX_POINT_LIGHTS:
                break

        for prop in getattr(self, "level_props", ()):
            if len(point_lights) >= MAX_POINT_LIGHTS:
                break
            if getattr(prop, "prop_id", None) == "volatile_plasma_canister" and getattr(prop, "detonating", False) and not getattr(prop, "destroyed", False):
                point_lights.append((
                    prop.position + glm.vec3(0.0, 0.8, 0.0),
                    glm.vec3(1.0, 0.35, 0.08),
                    6.5,
                    2.8,
                ))

        player = getattr(self, "player", None)
        if player is not None and hasattr(self, "prop_renderer"):
            nearby_props = sorted(
                getattr(self, "level_props", []),
                key=lambda prop: glm.length2(
                    prop.position - player.position
                ),
            )
            for prop in nearby_props:
                if len(point_lights) >= MAX_POINT_LIGHTS:
                    break
                light = prop.get_point_light_data(self.prop_renderer)
                if light is None:
                    continue
                if glm.length2(light["position"] - player.position) > (
                    light["radius"] ** 2
                ):
                    continue
                point_lights.append((
                    light["position"],
                    light["color"],
                    light["radius"],
                    light["intensity"],
                ))
        for projectile in getattr(self, "ranged_projectiles", ()):
            if len(point_lights) >= MAX_POINT_LIGHTS:
                break
            if not getattr(projectile, "active", False):
                continue
            point_lights.append((
                projectile.position,
                glm.vec3(1.0, 0.42, 0.12),
                3.4,
                1.35,
            ))
        return point_lights[:MAX_POINT_LIGHTS]

    def _draw_crosshair(self, center_x: float = 0.0, center_y: float = 0.0) -> None:
        """Draw a compact, layered Brutalist 6-Chamber Revolving Reticle at NDC (center_x, center_y)."""
        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_LINE_SMOOTH)

        aspect = self.window_width / max(self.window_height, 1)
        inv_aspect = 1.0 / max(aspect, 0.01)

        identity = glm.mat4(1.0)
        self.shader.use()
        self.shader.set_mat4("uModel", identity)
        self.shader.set_mat4("uProjection", identity)
        self.shader.set_mat4("uView", identity)
        self.shader.set_float("uEmissiveStrength", 1.15)

        weapon = self.player.weapons[self.player.active_weapon_index]
        ammo = weapon.current_ammo
        recoil_kick = max(0.0, self.gun_shoot_timer / 0.20)
        speed_spread = min(1.0, glm.length(self.player.horizontal_velocity) / 14.0) * 0.0035
        spread = recoil_kick * 0.011 + speed_spread

        glBindVertexArray(self.tracer_vao)
        glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)

        def _draw_lines(pairs: list[tuple[float, float, float, float]], color: tuple[float, float, float], width: float) -> None:
            if not pairs:
                return
            flat = []
            for x0, y0, x1, y1 in pairs:
                flat.extend([
                    center_x + x0 * inv_aspect, center_y + y0, 0.0, 0.0, 0.0, 0.0,
                    center_x + x1 * inv_aspect, center_y + y1, 0.0, 0.0, 0.0, 0.0,
                ])
            arr = np.array(flat, dtype=np.float32)
            self.shader.set_vec3("uObjectColor", *color)
            glLineWidth(width)
            glBufferData(GL_ARRAY_BUFFER, arr.nbytes, arr, GL_DYNAMIC_DRAW)
            glDrawArrays(GL_LINES, 0, len(pairs) * 2)

        # 1. Compact Central Precision Pip + Tight 4-Way Tactical Ticks
        d = 0.0028
        gap = 0.0085 + spread
        arm = 0.0175 + spread
        tick_h = 0.0030
        center_diamond = [
            (-d, 0.0, 0.0, d), (0.0, d, d, 0.0), (d, 0.0, 0.0, -d), (0.0, -d, -d, 0.0),
        ]
        cross_arms = [
            (-arm, 0.0, -gap, 0.0), (gap, 0.0, arm, 0.0),
            (0.0, -arm, 0.0, -gap), (0.0, gap, 0.0, arm),
            # Subtle outer caliper end-caps on horizontal arms
            (-arm, -tick_h, -arm, tick_h), (arm, -tick_h, arm, tick_h),
        ]
        _draw_lines(cross_arms, (0.04, 0.02, 0.03), 3.2)
        _draw_lines(cross_arms, (0.96, 0.93, 0.86), 1.5)
        _draw_lines(center_diamond, (0.04, 0.02, 0.03), 3.4)
        _draw_lines(center_diamond, (1.0, 0.24, 0.18), 1.8)

        # 2. Sleek Compact 6-Chamber Revolving Cylinder Ring (with dark ink backing)
        ring_radius = 0.0295 + spread * 0.70
        spin_offset = (1.0 - (1.0 - recoil_kick) ** 2) * (math.pi / 3.0)
        loaded_arcs: list[tuple[float, float, float, float]] = []
        spent_arcs: list[tuple[float, float, float, float]] = []
        all_chamber_notches: list[tuple[float, float, float, float]] = []

        for chamber_idx in range(6):
            center_ang = (math.pi * 0.5) - chamber_idx * (math.pi / 3.0) + spin_offset
            span = 0.29
            # 3 smooth arc segments per chamber
            steps = 3
            chamber_segs = []
            for s in range(steps):
                a0 = center_ang - span + (2.0 * span * s / steps)
                a1 = center_ang - span + (2.0 * span * (s + 1) / steps)
                chamber_segs.append((
                    math.cos(a0) * ring_radius, math.sin(a0) * ring_radius,
                    math.cos(a1) * ring_radius, math.sin(a1) * ring_radius,
                ))
            # Fine radial divider notch between chambers
            div_ang = center_ang - (math.pi / 6.0)
            all_chamber_notches.append((
                math.cos(div_ang) * (ring_radius - 0.0025), math.sin(div_ang) * (ring_radius - 0.0025),
                math.cos(div_ang) * (ring_radius + 0.0025), math.sin(div_ang) * (ring_radius + 0.0025),
            ))
            if chamber_idx < ammo:
                loaded_arcs.extend(chamber_segs)
            else:
                spent_arcs.extend(chamber_segs)

        # Ink shadow backing under the entire ring for crisp readability
        _draw_lines(loaded_arcs + spent_arcs, (0.04, 0.02, 0.03), 3.4)
        if all_chamber_notches:
            _draw_lines(all_chamber_notches, (0.14, 0.12, 0.14), 1.4)
        if spent_arcs:
            _draw_lines(spent_arcs, (0.34, 0.10, 0.10), 1.6)
        if loaded_arcs:
            chamber_color = (
                (1.0, 0.84, 0.30)
                if self.hitmarker_timer > 0.0
                else (0.95, 0.22, 0.18)
                if ammo <= 2
                else (0.94, 0.86, 0.68)
            )
            _draw_lines(loaded_arcs, chamber_color, 1.9)

        # 3. Sharp Compact Hit / Headshot Kill-Star Flare
        if self.hitmarker_timer > 0.0:
            fade = min(1.0, self.hitmarker_timer / 0.09)
            inner = 0.013
            outer = (0.036 if self.hitmarker_headshot else 0.026) + (1.0 - fade) * 0.008
            hit_lines = [
                (-outer, -outer, -inner, -inner),
                ( outer, -outer,  inner, -inner),
                (-outer,  outer, -inner,  inner),
                ( outer,  outer,  inner,  inner),
            ]
            if self.hitmarker_headshot:
                spike = outer * 1.25
                hit_lines.extend([
                    (-spike, 0.0, -inner * 1.35, 0.0),
                    ( spike, 0.0,  inner * 1.35, 0.0),
                    (0.0, -spike, 0.0, -inner * 1.35),
                    (0.0,  spike, 0.0,  inner * 1.35),
                ])
                flare_color = (1.0, 0.16 * fade, 0.10 * fade)
                width = 2.6
            else:
                flare_color = (1.0 * fade, 0.92 * fade, 0.72 * fade)
                width = 2.1
            _draw_lines(hit_lines, (0.05, 0.01, 0.01), width + 1.4)
            _draw_lines(hit_lines, flare_color, width)

        glLineWidth(1.0)
        glDisable(GL_LINE_SMOOTH)
        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)
        self.shader.set_float("uEmissiveStrength", 0.0)

    def _inspector_hud_label(self) -> str:
        """Return live Blockbench/layout authoring stats when F3 inspector or F7 God Mode is active."""
        god = getattr(self, "god_mode", False)
        gun = getattr(self, "arduino_gun", None)
        gun_ok = gun is not None and getattr(gun, "_connected", False)
        if not getattr(self, "inspector_enabled", False):
            return "F7 GOD MODE" if god else ""
        enemies_alive = sum(
            1 for e in self._all_enemies()
            if not getattr(e, "is_dead", False) and e.health > 0.0
        )
        pickups_left = sum(
            1 for p in getattr(self, "pickups", ())
            if not getattr(p, "collected", False)
        )
        props_count = len(getattr(self, "level_props", ()))
        boxes_count = len(getattr(self.world, "boxes", ()))
        return (
            f"F3 BLOCKBENCH INSPECTOR [{self.current_level}]   "
            f"BOXES {boxes_count}   ENEMIES {enemies_alive}   "
            f"PICKUPS {pickups_left}   3D PROPS {props_count}"
        )

    def _draw_aabb_wireframe(
        self,
        min_corner: glm.vec3,
        max_corner: glm.vec3,
        color: tuple[float, float, float],
    ) -> None:
        """Draw a 12-edge 3D wireframe box using the dynamic tracer VBO."""
        x0, y0, z0 = float(min_corner.x), float(min_corner.y), float(min_corner.z)
        x1, y1, z1 = float(max_corner.x), float(max_corner.y), float(max_corner.z)
        edges = [
            (x0, y0, z0, x1, y0, z0), (x1, y0, z0, x1, y0, z1),
            (x1, y0, z1, x0, y0, z1), (x0, y0, z1, x0, y0, z0),
            (x0, y1, z0, x1, y1, z0), (x1, y1, z0, x1, y1, z1),
            (x1, y1, z1, x0, y1, z1), (x0, y1, z1, x0, y1, z0),
            (x0, y0, z0, x0, y1, z0), (x1, y0, z0, x1, y1, z0),
            (x1, y0, z1, x1, y1, z1), (x0, y0, z1, x0, y1, z1),
        ]
        verts = []
        for ax, ay, az, bx, by, bz in edges:
            verts.extend([ax, ay, az, 0.0, 0.0, 0.0, bx, by, bz, 0.0, 0.0, 0.0])
        vertex_array = np.array(verts, dtype=np.float32)
        self.shader.set_vec3("uObjectColor", *color)
        glBindBuffer(GL_ARRAY_BUFFER, self.tracer_vbo)
        glBufferData(
            GL_ARRAY_BUFFER,
            vertex_array.nbytes,
            vertex_array,
            GL_DYNAMIC_DRAW,
        )
        glDrawArrays(GL_LINES, 0, 24)

    def _draw_authoring_inspector(self, projection, view) -> None:
        """Render color-coded Blockbench marker, prop, and hitbox wireframes (F3)."""
        if not getattr(self, "inspector_enabled", False):
            return
        glEnable(GL_BLEND)
        glEnable(GL_LINE_SMOOTH)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        self.shader.use()
        identity = glm.mat4(1.0)
        self.shader.set_mat4("uModel", identity)
        self.shader.set_mat4("uProjection", projection)
        self.shader.set_mat4("uView", view)
        self.shader.set_float("uEmissiveStrength", 1.5)
        glBindVertexArray(self.tracer_vao)
        glLineWidth(2.0)

        # 1. Enemy Headshot (Red) and Body (Amber) Hitboxes
        for enemy in self._all_enemies():
            if getattr(enemy, "is_dead", False) or enemy.health <= 0.0:
                continue
            if hasattr(enemy, "get_head_aabb") and hasattr(enemy, "get_body_aabb"):
                h_min, h_max = enemy.get_head_aabb()
                b_min, b_max = enemy.get_body_aabb()
                self._draw_aabb_wireframe(h_min, h_max, (1.0, 0.18, 0.18))
                self._draw_aabb_wireframe(b_min, b_max, (1.0, 0.72, 0.15))

        # 2. 3D Level Props & Shootable Canisters (Cyan / Orange)
        if hasattr(self, "prop_renderer"):
            for prop in getattr(self, "level_props", ()):
                if getattr(prop, "destroyed", False):
                    continue
                color = (
                    (1.0, 0.45, 0.10)
                    if prop.prop_id == "volatile_plasma_canister"
                    else (0.20, 0.90, 1.0)
                )
                for p_min, p_max in prop.get_world_aabbs(self.prop_renderer):
                    self._draw_aabb_wireframe(p_min, p_max, color)

        # 3. Pickups & Level Exit Marker (Green / Magenta)
        for pickup in getattr(self, "pickups", ()):
            if getattr(pickup, "collected", False):
                continue
            p = pickup.position
            self._draw_aabb_wireframe(
                p + glm.vec3(-0.35, 0.0, -0.35),
                p + glm.vec3(0.35, 0.9, 0.35),
                (0.20, 1.0, 0.35),
            )
        if self.world.level_exit_position is not None:
            ex = self.world.level_exit_position
            self._draw_aabb_wireframe(
                ex + glm.vec3(-1.5, 0.0, -1.5),
                ex + glm.vec3(1.5, 2.6, 1.5),
                (0.95, 0.20, 1.0),
            )

        glLineWidth(1.0)
        glDisable(GL_LINE_SMOOTH)
        glDisable(GL_BLEND)
        self.shader.set_float("uEmissiveStrength", 0.0)

    def _draw(self, delta_time: float) -> None:
        style = self.world.visual_style
        glClearColor(*style.clear_color, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        # Apply shake before building the view so world and decals agree.
        self.player.camera.shake_offset = self.visual_feedback.get_shake_offset()
        self.player.camera.roll = math.degrees(
            self.visual_feedback.get_shake_rotation()
        )

        is_dashing = self.player.is_dashing
        is_sliding = self.player.is_sliding
        base_fov = self.settings["fov"]
        target_fov = min(100.0, base_fov + 20.0) if (
            is_dashing
            or getattr(self.player, "_dash_coasting", False)
            or is_sliding
        ) else (
            min(100.0, base_fov + 7.0)
            if glm.length(self.player.horizontal_velocity) > 0.5
            else base_fov
        )
        interpolation = 1.0 - math.exp(-10.0 * delta_time)
        self.fov += (target_fov - self.fov) * interpolation

        aspect_ratio = self.window_width / max(self.window_height, 1)
        projection = glm.perspective(
            glm.radians(self.fov),
            aspect_ratio,
            0.1,
            500.0,
        )
        view = self.player.camera.get_view_matrix()
        # Update frustum for culling
        self._last_projection = projection
        self._last_view = view
        self.player.camera.update_frustum(projection, view)
        point_lights = self._scene_point_lights(delta_time)

        self.shader.use()
        self.shader.set_mat4("uProjection", projection)
        self.shader.set_mat4("uView", view)
        self.shader.set_vec3(
            "uCameraPosition",
            self.player.camera.position.x,
            self.player.camera.position.y,
            self.player.camera.position.z,
        )
        self.shader.set_vec3("uFogColor", *style.fog_color)
        self.shader.set_float("uFogDensity", style.fog_density)
        self.shader.set_float("uEmissiveStrength", 0.0)
        upload_point_lights(self.shader.program, point_lights)
        self.world_renderer.draw(
            projection,
            view,
            self.player.camera.position,
            point_lights,
            style=style,
        )
        # Frustum-cull props (non-solid light props return empty collision aabbs -> sphere-cull!)
        for prop in getattr(self, "level_props", []):
            aabbs = prop.get_world_aabbs(self.prop_renderer)
            if not aabbs:
                visible = self.player.camera.is_sphere_in_frustum(prop.position, 2.5)
            else:
                visible = False
                for min_corner, max_corner in aabbs:
                    if self.player.camera.is_box_in_frustum(min_corner, max_corner):
                        visible = True
                        break
            if visible:
                prop.draw(self.prop_renderer, view, projection)

        arcade = getattr(self, "arcade_mode", None)
        if arcade is not None:
            self.shader.use()
            self.shader.set_mat4("uProjection", projection)
            self.shader.set_mat4("uView", view)
            self.shader.set_vec3(
                "uCameraPosition",
                self.player.camera.position.x,
                self.player.camera.position.y,
                self.player.camera.position.z,
            )
            self.shader.set_vec3("uFogColor", *style.fog_color)
            self.shader.set_float("uFogDensity", style.fog_density)
            upload_point_lights(self.shader.program, point_lights)
            draw_arcade_structures(arcade, self.shader, self.cube)

        # Pickups: PSX meshes when available, else the procedural cube assembly.
        if getattr(self, "pickups", None):
            clock = glfw.get_time()
            for pickup in self.pickups:
                # Frustum cull pickups (small sphere)
                if not self.player.camera.is_sphere_in_frustum(
                    pickup.position + glm.vec3(0.0, 0.6, 0.0), 0.5
                ):
                    continue
                model_renderer = getattr(self, "psx_model_renderer", None)
                if (
                    model_renderer is not None
                    and model_renderer.has(pickup.model_key)
                ):
                    pickup.draw_model(
                        model_renderer,
                        view,
                        projection,
                        self.player.camera.position,
                        point_lights,
                        style,
                        clock,
                    )
                else:
                    self.shader.use()
                    self.shader.set_mat4("uProjection", projection)
                    self.shader.set_mat4("uView", view)
                    self.shader.set_float("uEmissiveStrength", 0.0)
                    pickup.draw(self.shader, self.cube, clock)

        visible_enemies = sorted(
            self._all_enemies(),
            key=lambda enemy: glm.length(
                enemy.position - self.player.camera.position
            ),
            reverse=True,
        )
        self.enemy_renderer.set_point_lights(point_lights)
        for enemy in visible_enemies:
            # Frustum cull enemies (sphere at body center)
            enemy_center = enemy.position + glm.vec3(0.0, enemy.height * 0.5, 0.0)
            enemy_radius = max(enemy.radius, enemy.height * 0.5)
            enemy_distance = glm.length(glm.vec3(
                enemy.position.x - self.player.position.x,
                0.0,
                enemy.position.z - self.player.position.z,
            ))
            if enemy_distance <= 36.0 and self.player.camera.is_sphere_in_frustum(enemy_center, enemy_radius):
                enemy.draw(
                    self.enemy_renderer,
                    view,
                    projection,
                    distance=enemy_distance,
                )

        if self.ranged_projectiles:
            self.shader.use()
            self.shader.set_mat4("uProjection", projection)
            self.shader.set_mat4("uView", view)
            camera_position = self.player.camera.position
            self.shader.set_vec3(
                "uCameraPosition",
                camera_position.x,
                camera_position.y,
                camera_position.z,
            )
            self.shader.set_vec3("uFogColor", *style.fog_color)
            self.shader.set_float("uFogDensity", style.fog_density)
            upload_point_lights(self.shader.program, point_lights)
            clock = glfw.get_time()
            for projectile in self.ranged_projectiles:
                projectile.draw_3d(self.shader, clock)

        self._draw_tracers(delta_time, projection, view)
        self._draw_authoring_inspector(projection, view)

        movement_state = 0
        if is_dashing:
            movement_state = 1
        elif is_sliding:
            movement_state = 2

        target_opacity = 0.0
        if is_dashing:
            target_opacity = 0.58
        elif is_sliding:
            target_opacity = 0.38
        opacity_interpolation = 1.0 - math.exp(-10.0 * delta_time)
        self.speed_lines_opacity += (
            target_opacity - self.speed_lines_opacity
        ) * opacity_interpolation

        if self.speed_lines_opacity > 0.01:
            glDisable(GL_DEPTH_TEST)
            glEnable(GL_BLEND)
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            self.speed_lines_shader.use()
            self.speed_lines_shader.set_float(
                "uOpacity",
                self.speed_lines_opacity,
            )
            self.speed_lines_shader.set_float("uTime", glfw.get_time())
            self.speed_lines_shader.set_vec2(
                "uResolution",
                float(self.window_width),
                float(self.window_height),
            )
            self.speed_lines_shader.set_int(
                "u_movement_state",
                movement_state,
            )
            glBindVertexArray(self.fullscreen_vao)
            glDrawArrays(GL_TRIANGLES, 0, 6)
            glDisable(GL_BLEND)
            glEnable(GL_DEPTH_TEST)

        self._draw_post_process()

        # Draw blood decals after the world, before the HUD.
        self.visual_feedback.draw_blood_decals(view, projection)

        arcade = getattr(self, "arcade_mode", None)
        if not self.player.is_dead:
            if arcade is not None:
                self._draw_crosshair(arcade.aim_x * 2.0 - 1.0, 1.0 - arcade.aim_y * 2.0)
            else:
                self._draw_crosshair()
        weapon = self.player.weapons[self.player.active_weapon_index]
        # Calculate horizontal speed for walk animation
        horiz_speed = glm.length(self.player.horizontal_velocity)
        run_state = getattr(self, "run_state", None)
        run_finished = getattr(self, "run_finished", False)
        self.hud.draw(
            weapon.current_ammo,
            self.gun_shoot_timer > 0.0,
            is_dead=self.player.is_dead and not run_finished and arcade is None,
            is_complete=self.level_complete or run_finished,
            show_stats=True,
            health=self.player.health,
            dash_charges=self.player.dash_charges,
            elapsed_seconds=self.level_time,
            death_reason=self.player.death_reason,
            controls_card_timer=self.controls_card_timer,
            proj_matrix=projection,
            player_move_speed=horiz_speed,
            dt=delta_time,
            run_label=run_state.hud_label if run_state else "",
            run_elapsed=run_state.elapsed if run_state else None,
            floor_card_timer=self.floor_card_timer,
            inspector_label=self._inspector_hud_label(),
            run_floor_index=run_state.floor_index if run_state else None,
            run_floor_count=run_state.floor_count if run_state else None,
            run_attempts_left=run_state.attempts_left if run_state else None,
            aim_offset=((arcade.aim_x * 2.0 - 1.0, 1.0 - arcade.aim_y * 2.0) if arcade is not None else (0.0, 0.0)),
        )

        if arcade is not None and hasattr(self.hud, "draw_arcade_overlay"):
            incoming = bool(self.ranged_projectiles) or any(
                e.state == "attack" and not e.is_dead for e in self._all_enemies()
            )
            gun = getattr(self, "arduino_gun", None)
            gun_ok = gun is not None and getattr(gun, "_connected", False)
            self.hud.draw_arcade_overlay(
                arcade,
                weapon.current_ammo,
                incoming_danger=incoming,
                gun_connected=gun_ok,
                is_dead=self.player.is_dead and not run_finished,
                death_reason=self.player.death_reason,
                elapsed_seconds=self.level_time,
            )

        # Draw hit markers (cross/X/skull) on top of everything
        self.visual_feedback.draw_hit_markers()

    def _draw_post_process(self) -> None:
        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        self.post_process_shader.use()
        self.post_process_shader.set_vec2(
            "uResolution",
            float(self.window_width),
            float(self.window_height),
        )
        self.post_process_shader.set_float("uVignetteStrength", 0.34)
        self.post_process_shader.set_float(
            "uDamageFlash",
            min(1.0, self.damage_flash_timer / 0.28),
        )
        glBindVertexArray(self.fullscreen_vao)
        glDrawArrays(GL_TRIANGLES, 0, 6)
        glDisable(GL_BLEND)
        glEnable(GL_DEPTH_TEST)

    def _complete_level(self) -> None:
        run_state = getattr(self, "run_state", None)
        if run_state is not None and not run_state.finished:
            self._complete_run_floor()
            return
        self.level_complete = True
        is_new_best, best_seconds = save_record(
            Path(self.current_level).stem,
            self.level_time,
        )
        self.hud.show_results(
            self.level_time,
            self.kills,
            self.shots_hit,
            self.shots_fired,
            best_seconds=best_seconds,
            is_new_best=is_new_best,
            has_next_level=self._next_level() is not None,
        )

    def _simulation_is_frozen(self) -> bool:
        return (
            self.player.is_dead
            or self.level_complete
            or not self.mouse_captured
            or self.hitstop_timer > 0.0
        )

    def _update_gameplay(self, delta_time: float) -> None:
        health_before_update = self.player.health
        self.level_time += delta_time
        run_state = getattr(self, "run_state", None)
        if run_state is not None:
            run_state.add_elapsed(delta_time)
        for prop in getattr(self, "level_props", []):
            if prop.update(delta_time):
                self._apply_canister_blast(prop)
        arcade = getattr(self, "arcade_mode", None)
        self.player.update(
            self.window,
            self.collision,
            delta_time,
        )
        if arcade is not None:
            # Clamp player XZ inside Post when locked (allows left/right + diagonal dodging, blocks backing up!)
            if arcade.is_locked_in_post:
                cx, cz = arcade.current_room.post.clamp_player_xz(
                    float(self.player.position.x),
                    float(self.player.position.z),
                )
                self.player.position.x = cx
                self.player.position.z = cz
                self.player.camera.position.x = cx
                self.player.camera.position.z = cz

            gun_ctrl = getattr(self, "arduino_gun", None)
            gun_state = gun_ctrl.poll(delta_time) if gun_ctrl is not None else None
            if gun_state is not None and gun_state.connected:
                arcade.aim_x = max(0.04, min(0.96, arcade.aim_x + gun_state.delta_aim_x))
                arcade.aim_y = max(0.04, min(0.96, arcade.aim_y + gun_state.delta_aim_y))
                if gun_state.recenter_just_pressed:
                    arcade.aim_x = 0.5
                    arcade.aim_y = 0.5
                if gun_state.pause_held:
                    self._set_scene("paused")
                    return
                # Apply KY-023 joystick movement (X = strafe, Y = forward/back along +Z)
                if abs(gun_state.joy_x) > 0.01 or abs(gun_state.joy_y) > 0.01:
                    move_speed = 6.2
                    # Facing +Z: right is -X, forward is +Z
                    desired = glm.vec3(-gun_state.joy_x * move_speed * delta_time, 0.0, gun_state.joy_y * move_speed * delta_time)
                    self.player.position = self.collision.resolve_horizontal(
                        self.player.position,
                        desired,
                        self.player.radius,
                        self.player.height,
                        True,
                    )
                    if arcade.is_locked_in_post:
                        cx, cz = arcade.current_room.post.clamp_player_xz(
                            float(self.player.position.x),
                            float(self.player.position.z),
                        )
                        self.player.position.x = cx
                        self.player.position.z = cz
                    self.player.camera.position.x = float(self.player.position.x)
                    self.player.camera.position.z = float(self.player.position.z)

            duck_held = (
                glfw.get_mouse_button(self.window, glfw.MOUSE_BUTTON_RIGHT) == glfw.PRESS
                or glfw.get_key(self.window, glfw.KEY_SPACE) == glfw.PRESS
                or glfw.get_key(self.window, glfw.KEY_C) == glfw.PRESS
                or (gun_state is not None and gun_state.connected and gun_state.duck_held)
            )
            alive_count = sum(
                1 for e in self._all_enemies() if not e.is_dead and e.health > 0.0
            )
            weapon = self.player.weapons[self.player.active_weapon_index]
            events = arcade.update(
                delta_time,
                self.player.position,
                duck_held,
                alive_count,
                weapon.current_ammo,
            )
            # Apply smooth ducking eye height behind the 1.08m Post cover wall
            if arcade.duck_blend > 0.001:
                stand_y = float(self.player.position.y) + arcade.EYE_HEIGHT_STAND
                duck_y = float(self.player.position.y) + arcade.EYE_HEIGHT_DUCK
                self.player.camera.position.y = stand_y + (duck_y - stand_y) * arcade.duck_blend

            arcade.apply_post_aim_parallax(self.player.camera)
            if events.get("wave_clear") or events.get("room_unlocked"):
                self.player.health = min(100.0, self.player.health + 20.0)
                hud_obj = getattr(self, "hud", None)
                if hud_obj is not None and getattr(hud_obj, "use_3d_revolver", False) and hasattr(hud_obj, "revolver_3d"):
                    hud_obj.revolver_3d.trigger_reload()
                    self._arcade_pending_reload = True
                else:
                    weapon.current_ammo = weapon.max_ammo
                    self._arcade_pending_reload = False
            if getattr(self, "_arcade_pending_reload", False):
                hud_obj = getattr(self, "hud", None)
                vm = getattr(hud_obj, "revolver_3d", None) if hud_obj is not None else None
                if vm is None or getattr(vm, "reload_just_finished", False) or vm.state != "reload":
                    weapon.current_ammo = weapon.max_ammo
                    self._arcade_pending_reload = False
                    if vm is not None:
                        vm.reload_just_finished = False
                    self._play_sound("pickup")
            if events["spawn_wave"]:
                self._spawn_arcade_wave()
            if events["rebuild_props"] or events["room_unlocked"]:
                self._sync_arcade_props_and_collision()
            if events["rebuild_nav"] and hasattr(self, "prop_renderer"):
                arcade.rebuild_room_nav_grid(self.world.boxes, self.prop_renderer)
            if events["loop_next"]:
                seamless_pos = glm.vec3(
                    float(self.player.position.x) + 6.0,
                    float(self.player.position.y),
                    float(self.player.position.z) - 194.0,
                )
                self._start_arcade(
                    loop_count=arcade.loop_count + 1,
                    carry_score=arcade.score,
                    carry_combo=arcade.combo,
                    carry_health=self.player.health,
                    carry_ammo=weapon.current_ammo,
                    carry_hs_prog=arcade.headshot_ammo_progress,
                    carry_player_pos=seamless_pos,
                    carry_aim=(arcade.aim_x, arcade.aim_y),
                )
                return
            # Only rebuild door/prop collision boxes when a door crosses its open/closed threshold
            door_mask = tuple(
                (r.end_door.open_t >= 0.75, tuple(ed.open_t >= 0.72 for ed in r.enemy_doors))
                for r in arcade.rooms
            )
            if door_mask != getattr(self, "_arcade_door_mask", None):
                self._arcade_door_mask = door_mask
                self._sync_arcade_props_and_collision()
        if (
            run_state is not None
            and not run_state.finished
            and self.player.is_dead
            and run_state.attempts_left <= 1
        ):
            run_state.attempts_left = 0
            self._complete_run(completed=False)
        # Update visual feedback (screen shake, hit markers, blood decals)
        self.visual_feedback.update(delta_time)
        self._update_enemies(delta_time)
        saved_height = self.player.height
        if arcade is not None and arcade.is_ducked:
            self.player.height = 0.85
        for projectile in self.ranged_projectiles:
            projectile.update(
                delta_time,
                self.player,
                self.world.boxes + self.world.prop_collision_boxes,
            )
        self.player.height = saved_height
        self.ranged_projectiles = [
            projectile for projectile in self.ranged_projectiles
            if projectile.active
        ]
        for pickup in self.pickups:
            pickup.update(self.player)
            if pickup.collected:
                self._play_sound("pickup")
        self.pickups = [
            pickup for pickup in self.pickups
            if not pickup.collected
        ]
        # When ducked behind the 1.08m cover wall, shrink player's projectile hit height
        # (ranged shots fly over / hit the cover wall, while melee/exploders still threaten!)
        if getattr(self, "god_mode", False):
            self.player.health = 100.0
            self.player.is_dead = False
        if self.player.health < health_before_update:
            if arcade is not None:
                arcade.register_damage()
            self.damage_flash_timer = 0.28
            self.visual_feedback.on_damage_taken()
            self._play_sound(
                "death" if self.player.is_dead else "hit"
            )
        if not self.level_complete and self._at_level_exit():
            self._complete_level()
        if not self.level_complete:
            fire_pressed = (
                glfw.get_mouse_button(
                    self.window,
                    glfw.MOUSE_BUTTON_LEFT,
                ) == glfw.PRESS
            )
            gun_fire = (
                arcade is not None
                and gun_state is not None
                and gun_state.connected
                and gun_state.fire_just_pressed
            )
            if (fire_pressed and not self._previous_fire_pressed) or gun_fire:
                self._fire_revolver()
            self._previous_fire_pressed = fire_pressed
        if arcade is None:
            self._check_ammo_failure()

    def _tick_dead_enemies(self, delta_time: float) -> None:
        player_position = self.player.position
        for enemy in self._all_enemies():
            if enemy.is_dead or enemy.state != "die":
                continue
            enemy.update(delta_time, player_position)
        self._prune_dead_enemies()

    def _advance_fixed_simulation(self, frame_delta: float) -> None:
        if self._simulation_is_frozen():
            self._simulation_accumulator = 0.0
            self._previous_fire_pressed = True
            self._tick_dead_enemies(frame_delta)
            return

        self._simulation_accumulator += frame_delta
        while self._simulation_accumulator >= self.SIMULATION_STEP:
            if self._simulation_is_frozen():
                self._simulation_accumulator = 0.0
                break
            self._update_gameplay(self.SIMULATION_STEP)
            self._simulation_accumulator -= self.SIMULATION_STEP

    def run(self) -> None:
        try:
            while not glfw.window_should_close(self.window):
                current_time = glfw.get_time()
                delta_time = min(current_time - self.last_time, 0.05)
                self.last_time = current_time
                self.gun_shoot_timer = max(
                    0.0,
                    self.gun_shoot_timer - delta_time,
                )
                self.hitmarker_timer = max(
                    0.0,
                    self.hitmarker_timer - delta_time,
                )
                self.hitstop_timer = max(
                    0.0,
                    self.hitstop_timer - delta_time,
                )
                self.damage_flash_timer = max(
                    0.0,
                    self.damage_flash_timer - delta_time,
                )
                self.controls_card_timer = max(
                    0.0,
                    self.controls_card_timer - delta_time,
                )
                self.floor_card_timer = max(
                    0.0,
                    self.floor_card_timer - delta_time,
                )

                self._advance_fixed_simulation(delta_time)

                shader_mode_idx = self._screen_shader_mode_index()
                brightness_val = float(self.settings.get("brightness", 1.0))
                use_screen_fbo = (
                    (shader_mode_idx > 0 or abs(brightness_val - 1.0) > 0.005)
                    and getattr(self, "_screen_fbo", 0) != 0
                )
                if use_screen_fbo:
                    if self._screen_fbo_size != (self.window_width, self.window_height):
                        self._init_screen_fbo(self.window_width, self.window_height)
                    glBindFramebuffer(GL_FRAMEBUFFER, self._screen_fbo)
                    glViewport(0, 0, self.window_width, self.window_height)
                else:
                    glBindFramebuffer(GL_FRAMEBUFFER, 0)

                if self.scene == "play":
                    self._draw(delta_time)
                else:
                    if self.scene == "paused":
                        gun_ctrl = getattr(self, "arduino_gun", None)
                        if gun_ctrl is not None:
                            gun_state = gun_ctrl.poll(delta_time)
                            if gun_state.connected and gun_state.pause_just_released:
                                self._set_scene("play")
                        self._draw(delta_time)
                    else:
                        glClearColor(0.02, 0.02, 0.03, 1.0)
                        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
                    title, options, footer = self._menu_rows()
                    self.hud.draw_menu(
                        title,
                        options,
                        self.menu_index,
                        footer,
                        scene=self.scene,
                    )

                if use_screen_fbo:
                    self._present_screen_fbo(shader_mode_idx, current_time)

                glfw.swap_buffers(self.window)
                glfw.poll_events()
        finally:
            if getattr(self, "arduino_gun", None) is not None:
                self.arduino_gun.close()
            self._cleanup_screen_fbo()
            self.audio.close()
            self.enemy_renderer.close()
            self.prop_renderer.close()
            self.world_renderer.close()
            if getattr(self, "psx_model_renderer", None) is not None:
                self.psx_model_renderer.close()
            glfw.destroy_window(self.window)
            glfw.terminate()
