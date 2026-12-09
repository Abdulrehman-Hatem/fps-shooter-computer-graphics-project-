# PSX Survival-Horror 3D Assets & 5-Floor Texture Suite

## Included 3D Models (`models/`)
Each model is provided in **Binary glTF 2.0 (`.glb`)**, **Wavefront (`.obj` + `.mtl`)**, **Blockbench 4.10 Free-Mesh (`.bbmodel`)**, and **256x256 / 128x128 15-Bit Dithered PSX Texture (`.png`)**:

1. **`melee_buff_zombie`** (936 tris) — Buff muscular humanoid zombie at the final stage of zombification:
   - Both arms amputated at mid-bicep (`Special` part) with jagged fractured humerus bones jutting from bloody stumps.
   - Gaping unhinged lower jaw hanging askew (`Head` part) + stark pale corpse skull for clear headshot targeting.
   - Peeling/flayed necrotic skin exposing mottled crimson subdermal muscle on the chest, ribs, and back; wears only soiled khaki canvas trousers.
   - **`attack` animation**: Full-body headbutt / skull-slam lunge.
   - **Hitboxes**: `head_aabb` wraps the pale skull (`y: 1.46 .. 1.92`), `body_aabb` wraps the torso and legs.

2. **`ranged_suit_zombie`** (848 tris) — Gaunt, skinny early-stage zombie in a roughened-up suit:
   - Proportions and bruised corpse palette modeled directly after the reference image (`image_ad98a3.jpg`).
   - Stark pale face & hollow eye sockets (`Head` part) contrasting sharply against the dark charcoal pinstripe suit jacket, bloodied white dress shirt, and crooked red tie for headshots.
   - Grips a boxy PSX semi-auto service pistol in his extended right hand (`Special` part).
   - **`attack` animation**: Aims and fires the pistol with upward recoil snap.

3. **`exploder_tank_zombie`** (688 tris) — Smaller, hunched skinny zombie creature carrying a HUGE volatile fuel tank:
   - Hunched emaciated body (`1.48 m`) with its small gaunt screeching zombie head jutting forward at chest height (`Torso` part).
   - Hoists an oversized hazard-striped orange/red pressurized Fuel Tank across its upper back and shoulders.
   - **1-Hit Fuel-Tank "Headshot"**: The huge Fuel Tank IS the `Head` bone/part (`head_aabb`, `y: 1.12 .. 1.83`), so any shot hitting the fuel tank triggers an instant 1-hit headshot detonation!

4. **`health_drop_plus`** (176 tris) — 3D Floating Plus Sign (`+`) with crisp flat faces, 45-degree beveled edges, bone-white cross inlays, and gritty blood-specked crimson enamel.

5. **`ammo_drop_cartridge`** (672 tris) — 3D Revolver Ammo Cartridge / Speedloader Cluster holding 6 rimmed `.357` brass cartridges with copper-jacketed hollow-point tips inside a fluted gunmetal speedloader collar.

## Included 5-Floor Environment Textures (`assets/textures/world/`)
30 seamless, tileable (`GL_REPEAT` + `GL_NEAREST`) 128x128 15-bit Bayer-dithered PSX textures across **5 distinct floors** and **6 surface / in-between categories** (`wall`, `floor`, `ceiling`, `trim`, `pillar`, `door`):

- **`floor1_*` (Floor 1: Cinder Foundry & Slaughterhouse)**: Soot-charred industrial bricks, dried arterial rust streaks, oiled checkerplate grates, yellow/black hazard baseboard trim, riveted pillars, and iron blast doors.
- **`floor2_*` (Floor 2: Drowned Sewer Works & Cistern)**: Slime-streaked damp slate masonry, verdigris copper drainage trim, flooded iron grates, moss-crusted pillars, and cistern sluice gates.
- **`floor3_*` (Floor 3: Ivory Ossuary & Blood Crypt)**: Cracked bleached bone-limestone walls, blood-channeled crypt slabs, coffered ossuary ceilings, crimson frieze molding, and sanctuary doors.
- **`floor4_*` (Floor 4: Necrotic Lab & Quarantine Ward)**: Cracked institutional ceramic tiles stained with bruised violet-blue necrotic fluid, biohazard wainscoting trim, conduit pillars, and airlock doors.
- **`floor5_*` (Floor 5: Abyssal Flesh-Core & Hell Furnace)**: Charred obsidian stone fused with visceral muscle sinew, glowing ember floor vents, bone-tooth trim, and furnace gates.
