# 6Shooter

A fast-paced PSX / brutalist blood-chrome first-person shooter built from scratch in **Python & OpenGL 3.3 Core**, featuring **three playable game modes** (Procedural Run, Light-Gun Arcade, and Blockbench Campaign), a custom **Arduino Nano gyro + joystick Light Gun controller**, an ULTRAKILL-inspired Style Rank system, real-time retro post-processing shaders, and procedural 3-variant enemy audio.

---



### Screenshots & Shader Modes

| Arcade Mode (`CRT` Shader & Style Rank) | Floor 1/5 — Cinder Foundry (`CRT` Shader) |
| :---: | :---: |
| ![Arcade Mode CRT](docs/media/arcade_crt.jpg) | ![Cinder Foundry CRT](docs/media/run_cinder_crt.jpg) |

| Floor 1/5 — Cinder Foundry (`NOIR` Shader) | Floor 3/5 — Ivory Ossuary (`AMBER` Shader) |
| :---: | :---: |
| ![Cinder Foundry Noir](docs/media/run_cinder_noir.jpg) | ![Ivory Ossuary Amber](docs/media/run_ivory_amber.jpg) |

| Floor 4/5 — Plasma Vault (3D Revolver Reload) | Floor 5/5 — Abyssal Core (Close-Quarters Combat) |
| :---: | :---: |
| ![Plasma Vault Reload](docs/media/run_plasma_reload.jpg) | ![Abyssal Core Combat](docs/media/run_abyssal_combat.jpg) |

---

## Table of Contents

1. [Gameplay Showcase](#gameplay-showcase)
2. [Core Gameplay & Mechanics](#core-gameplay--mechanics)
3. [Game Modes](#game-modes)
   - [Run Mode (Procedural 5-Floor Roguelite)](#1-run-mode-procedural-5-floor-roguelite)
   - [Arcade Mode (Light-Gun Wave Shooter)](#2-arcade-mode-light-gun-wave-shooter)
   - [Campaign Mode (Blockbench Handcrafted Levels)](#3-campaign-mode-blockbench-handcrafted-levels)
4. [Enemies & Combat System](#enemies--combat-system)
5. [Visuals, Shaders & HUD](#visuals-shaders--hud)
6. [Audio Engine & Settings](#audio-engine--settings)
7. [Arduino Nano Light Gun Controller](#arduino-nano-light-gun-controller)
8. [Controls](#controls)
9. [Blockbench Level Authoring](#blockbench-level-authoring)
10. [Project Structure](#project-structure)
11. [Installation & Running](#installation--running)
12. [Automated Test Suite](#automated-test-suite)

---

## Core Gameplay & Mechanics

- **6-Chamber Revolver**: High-impact hitscan revolver with 6 chambers, 3D animated viewmodel (recoil kick, hammer/cylinder rotation, reload animation, and dynamic aim-tilt toward the crosshair in Arcade Mode), muzzle flash, bullet tracers, and 30 ms hitstop on landed shots.
- **No Traditional Mid-Fight Reloading (Run & Campaign)**: Every shot counts—scavenge ammo boxes or clear rooms efficiently. In **Arcade Mode**, clearing each wave triggers an automatic 1.15 s revolver reload animation so the pace stays relentless.
- **Headshot Precision**: Separate head and body hitboxes with distinct hit markers, critical damage multipliers (instant 100-damage headshots), blood splatters/decals, and audio feedback.
- **Movement & Mobility**: Quake-style crisp horizontal movement, coyote-time jumping, sprint/dash with dual regenerating dash charges, and cover ducking in Arcade Mode.
- **Persistent Records & Settings**: Best level completion times (`save/times.json`), run records (`save/runs.json`), and full video/audio/control preferences (`save/settings.json`).

---

## Game Modes

### 1. Run Mode (Procedural 5-Floor Roguelite)
- Generates **5 distinct procedural floors** per run from a deterministic seed—every run produces a fresh layout with rooms, corridors, cover pillars, elevation, enemy waves, pickups, and volatile plasma canisters.
- **5 Visual & Gameplay Floor Themes** (`src/game/generation/themes.py`): Each floor rolls a unique lighting/texture theme and optional floor modifier (such as `blood_rites`, `restless_dead`, `volatile_power`, or `terminal_depth`).
- **3 Attempts per Run**: Clear all 5 floors to complete a Run and record your seed and split times.
- **Automated Playability Validator** (`src/game/generation/validator.py`): Every generated floor is verified for spawn clearance, reachability to the exit, and collision integrity.

### 2. Arcade Mode (Light-Gun Wave Shooter)
Built specifically for the **Arduino Nano Light Gun** (and fully playable with mouse + keyboard):
- **Room-by-Room Post Combat**: Step into a glowing combat post to lock the side barriers and trigger **5 escalating waves** per room.
- **Retractable Barriers & Status Lights**: Glowing cyan/red light strips sit directly beneath the left and right post barriers. Clearing all 5 waves unlocks and retracts the barriers into the floor so you can walk through to the next room.
- **Dynamic Difficulty Scaling**:
  - Each room increases enemy count, speed scaling, and wave pressure.
  - **Ranged Accuracy Scaling**: Ranged enemies start with a **30% deliberate near-miss chance** in Room 1 (whizzing bolts past your shoulder), tightening by 5% each room down to a 5% floor so early rooms feel fair while later rooms demand cover ducking.
  - **Fair Attack Token Budget**: Caps simultaneous ranged shooters (2 in Loop 1, 3 in Loop 2+) so waves stay intense without unfair unavoidable volleys.
- **Cover Ducking**: Hold Duck (`SW` on the gun joystick, or `Right-Click` / `Space` / `C`) to drop behind the 1.08 m post cover wall and dodge incoming plasma bolts.
- **ULTRAKILL-Style Rank System**: Live top-center rank bar (`D` → `C` → `B` → `A` → `S` → `SS` → `SSS`) with decaying style meter and live action feed (`+HEADSHOT`, `+QUICKDRAW`, `+MULTIKILL`, `+WAVE CLEAR`).
- **End-of-Run Summary Card**: Displays cause of defeat (`YOU DIED` or `OUT OF AMMO`), peak style rank, total score, survival time, room/wave reached, kills, and headshots.

### 3. Campaign Mode (Blockbench Handcrafted Levels)
- Play handcrafted 3D levels built directly in **[Blockbench](https://www.blockbench.net/)** (`.bbmodel`) with full geometry, textures, lighting props, enemies, pickups, and level exits (`level1.bbmodel`, `level1.1.bbmodel`).
- Select any playable level from the **Campaign / Select Level** menu and track per-level best completion times.

---

## Enemies & Combat System

| Enemy | Role | Behavior & Telegraph |
|---|---|---|
| **Melee Stalker** | Close-range rusher | High-speed pursuit with pathfinding/grid nav, guttural aggro rasp, and heavy melee slash. |
| **Ranged Sentinel** | Mid/long-range shooter | Maintains sightlines, plays a cybernetic target-lock chirp + plasma charge whine, and fires glowing dodgeable plasma bolts. |
| **Exploder (Volatile)** | Area-denial rusher | Urgent rising hazard klaxon on aggro; detonates on proximity or attack with chain-reaction blast damage to nearby enemies and the player. |

- **Environmental Hazards**: Shootable `volatile_plasma_canister` props detonate with screen shake and heavy area damage.
- **AI Performance Budget**: Nearest 10 enemies within cull distance run full pathfinding AI; distant enemies gracefully throttle to simplified pursuit so large waves keep frame rates locked.

---

## Visuals, Shaders & HUD

- **Custom OpenGL 3.3 Core Renderer**: Multi-pass rendering with dynamic point lights (`lighting.py`), 3D PSX-style textured models (`psx_model_renderer.py`), 3D revolver viewmodel (`revolver_viewmodel_3d.py`), dynamic wall blood decals, hit markers anchored to the live crosshair, and camera trauma shake (`visual_feedback.py`).
- **7 Post-Processing Shader Modes** (`assets/shaders/screen_shader.frag`):
  - `NONE` — Clean native rendering
  - `CRT` — Curved CRT scanlines & vignette
  - `CRT FLAT` — Flat scanline overlay
  - `PSX` — Retro PlayStation color quantization & dithering
  - `VHS` — Analog tape jitter & chromatic shift
  - `NOIR` — High-contrast monochrome
  - `AMBER` — Phosphor amber terminal aesthetic
- **Live Brightness Control**: Real-time `uBrightness` shader uniform (`50%`–`180%`) for tuning across different monitors.
- **Gun Status Indicator**: Top-left hardware bulb glows **grey** when disconnected and **crimson-red** when the Arduino Nano gun is live.

---

## Audio Engine & Settings

- **Real-Time 3-Channel Software Mixer** (`src/game/core/audio.py`): Powered by `miniaudio` (44.1 kHz, 16-bit stereo PCM, 20 simultaneous voices, silent fallback if no audio device is present).
  - **Music Channel**: Looping industrial breakbeat track (`master * music_volume`).
  - **SFX Channel**: Revolver fire, dry fire, hit/headshot ticks, pickups, explosions (`master * sfx_volume`).
  - **Enemy Channel**: Independent `enemy_volume` slider (`master * enemy_volume * distance_gain`) with **3 randomized variants per cue** across all 3 enemy types (`aggro`, `attack`, `damaged`, `death`, `idle`, plus `ranged_bullet`), smooth distance rolloff, and global anti-spam cooldown throttling.
- **2-Column Settings Menu**:
  - **Left Column (`VIDEO & CONTROLS`)**: Sensitivity, FOV, Brightness, Fullscreen, VSync, Shader Mode.
  - **Right Column (`AUDIO`)**: Master Volume, Music Volume, SFX Volume, Enemy Volume.
  - Supports mouse hover, click-and-drag sliders, and full keyboard navigation.

---

## Arduino Nano Light Gun Controller

Firmware source: `hardware/arduino/6shooter_gun.ino`  
Python serial driver: `src/game/arcade/arduino_gun.py`

### Hardware Wiring Pinout

| Component | Module Pin | Arduino Nano Pin | Function |
|---|---|---|---|
| **MPU6050 (GY-521)** *(mounted upside-down)* | `VCC` / `GND` / `SDA` / `SCL` | `5V` / `GND` / `A4` / `A5` | 6-axis gyro aiming (yaw + pitch) |
| **KY-023 Joystick** | `+5V` / `GND` / `VRx` / `VRy` | `5V` / `GND` / `A0` / `A1` | Strafe & forward/back movement |
| **KY-023 Push Button** | `SW` | `D8` *(to GND)* | Hold to **Duck** + press to **Recenter crosshair** |
| **Trigger Switch** | `NO` / `COM` | `A2` ↔ `GND` | **Fire** revolver |
| **Pause Switch** *(latching)* | `NO` / `COM` | `D7` ↔ `GND` | Pushed IN = **Paused**, pushed OUT = **Unpaused** |

### Serial Protocol & Reliability Features
- **Stream Format**: `57600` baud at `60 Hz`:
  ```text
  GUN <gx> <gy> <gz> <jx> <jy> <fire> <duck> <pause>
  ```
- **Zero-Lag Serial Draining**: The Python background reader thread flushes the OS RX buffer on connect and drains all waiting bytes per burst, always using the newest sensor packet while latching any fast trigger pull seen in skipped packets.
- **ADC Settling & Smooth Joystick Deadzone**: Firmware performs a throwaway `analogRead()` on channel switch (`A0` ↔ `A1`) to eliminate ATmega328P multiplexer cross-talk and applies a smoothly rescaled deadzone (`55` counts).
- **Drift & Brownout Protection**: Automatic stillness bias auto-zero (~0.3 s still locks gyro bias), `PWR_MGMT_1` sleep-bit brownout recovery, I2C timeout recovery, and joystick power-rail disconnect glitch rejection.
- **Auto-Detection**: Automatically locates CH340 / FTDI / Arduino COM ports on Windows without manual configuration.

---

## Controls

### Keyboard & Mouse
| Input | Action |
|---|---|
| `W / A / S / D` | Move / Navigate Menus |
| `Mouse` | Aim Camera / Arcade Crosshair |
| `Left Click` | Fire Revolver / Select Menu Item |
| `Right Click` / `Space` / `C` | Duck Behind Cover *(Arcade)* / Jump *(Run & Campaign)* |
| `Shift` | Dash *(Run & Campaign)* |
| `Esc` | Pause / Back |
| `F11` | Toggle Fullscreen |
| `F8` | Recenter Crosshair *(Arcade)* |
| `F3` | Level / Theme Inspector Overlay |
| `T` *(while paused)* | Quick Restart |

### Arduino Light Gun (Arcade Mode)
| Input | Action |
|---|---|
| Tilt / Aim Gun | Move Crosshair |
| Trigger (`A2`) | Fire Revolver |
| Joystick (`A0` / `A1`) | Walk & Strafe Between Rooms |
| Joystick Click (`D8`) | Duck Behind Cover + Recenter Crosshair |
| Latching Switch (`D7`) | Pause (IN) / Resume (OUT) |

---

## Blockbench Level Authoring

See **[`docs/LEVEL_MAKING.md`](docs/LEVEL_MAKING.md)** for the full Blockbench `.bbmodel` marker specification (`spawnpoint`, `level_exit`, `melee_enemy`, `ranged_enemy`, `exploder_enemy`, `ammo_box`, `health_pickup`, `level_prop`), custom 3D prop properties, and material rules.

---

## Project Structure

```text
6Shooter/
├── main.py                              # Application entry point
├── requirements.txt                     # Python dependencies (OpenGL, GLFW, miniaudio, pyserial, etc.)
├── README.md                            # Full project documentation
├── docs/
│   ├── LEVEL_MAKING.md                  # Blockbench .bbmodel level authoring reference
│   └── media/                           # README gameplay GIFs & screenshots
├── hardware/
│   └── arduino/
│       └── 6shooter_gun.ino             # Arduino Nano light gun firmware
├── assets/
│   ├── audio/                           # Core SFX, music, and 3-variant PSX enemy audio
│   │   └── enemies/{melee,ranged,exploder}/
│   ├── levels/                          # Campaign .bbmodel levels, Arcade arena, test maps
│   ├── models/psx/                      # PSX 3D model definitions
│   ├── shaders/                         # OpenGL 3.3 GLSL shaders + retro screen filters
│   └── textures/                        # HUD sprites, enemy sheets, world textures, app icons
├── src/
│   └── game/
│       ├── core/                        # App loop, 3-channel audio mixer, settings, save records, run state
│       ├── entities/                    # Player, camera, revolver weapon, combat hitscan, enemies, pickups
│       ├── world/                       # Blockbench/JSON world loader, AABB collision, raycast, props, lighting
│       ├── rendering/                   # OpenGL renderers, HUD, shaders, 3D revolver & enemy models, VFX
│       ├── arcade/                      # Arcade Mode wave/post controller, grid nav, Arduino gun driver
│       └── generation/                  # Procedural 5-floor Run generator, themes, prop catalog, validator
├── tools/                               # Asset generators (placeholder SFX & world textures)
└── tests/                               # 20 automated unit & integration test suites (243+ tests)
```

---

## Installation & Running

### Prerequisites
- **Python 3.11+** (tested on Windows 10/11 with Python 3.11 & 3.13)
- An OpenGL 3.3+ capable GPU
- *(Optional)* Arduino IDE to upload `hardware/arduino/6shooter_gun.ino` to an Arduino Nano

### Setup
```bash
# 1. Create and activate a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch 6Shooter
python main.py
```

---

## Automated Test Suite

Run all 20 unit & integration test suites from the project root:

```bash
python -m unittest discover -s tests -v
```

Coverage includes collision resolution, raycasting, combat & headshots, enemy AI & LOD, procedural generation across seeds & themes, Blockbench level loading, HUD layout, settings persistence, records, audio mixing, and Arduino gun serial parsing.
