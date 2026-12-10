"""Content checks for the shipped Level 1."""

import unittest
from collections import deque
from types import SimpleNamespace

import glm

from src.game.world.level_config import LEVELS_DIRECTORY
from src.game.world.level_props_3d import LevelProp3D, build_all_15_prop_specs
from src.game.world.world import World

JUMPABLE_TOP = 1.15
SLIDE_CLEARANCE = 0.85
PLAYER_HEIGHT = 1.80
PLAYER_RADIUS = 0.35
CELL_SIZE = 0.5


class Level1LayoutTests(unittest.TestCase):
    """Validate the marker layout without requiring a GL context."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.world = World()
        cls.world.load_level(LEVELS_DIRECTORY / "level1.bbmodel")
        cls.reachable = cls._reachable_cells(cls.world)

    @staticmethod
    def _wall_boxes(world: World) -> list[tuple[float, float, float, float]]:
        """Return boxes that block walking even while sliding."""
        walls = []
        for position, scale, _ in world.boxes:
            bottom = position.y - scale.y * 0.5
            top = position.y + scale.y * 0.5
            if top <= JUMPABLE_TOP:
                continue
            if bottom >= SLIDE_CLEARANCE:
                continue
            if bottom >= PLAYER_HEIGHT:
                continue
            walls.append((
                position.x,
                position.z,
                scale.x * 0.5,
                scale.z * 0.5,
            ))
        return walls

    @classmethod
    def _reachable_cells(cls, world: World) -> set[tuple[int, int]]:
        walls = cls._wall_boxes(world)
        x0, z0 = -222.5, -27.5
        nx = int((16.5 - x0) / CELL_SIZE) + 1
        nz = int((46.0 - z0) / CELL_SIZE) + 1

        def blocked(x: float, z: float) -> bool:
            for bx, bz, hx, hz in walls:
                closest_x = max(bx - hx, min(x, bx + hx))
                closest_z = max(bz - hz, min(z, bz + hz))
                if (x - closest_x) ** 2 + (z - closest_z) ** 2 < (
                    PLAYER_RADIUS ** 2
                ):
                    return True
            return False

        def cell(position: glm.vec3) -> tuple[int, int]:
            return (
                round((position.x - x0) / CELL_SIZE),
                round((position.z - z0) / CELL_SIZE),
            )

        start = cell(world.spawn_position)
        seen = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                neighbour = (current[0] + dx, current[1] + dz)
                if neighbour in seen:
                    continue
                if not (0 <= neighbour[0] < nx and 0 <= neighbour[1] < nz):
                    continue
                x = x0 + neighbour[0] * CELL_SIZE
                z = z0 + neighbour[1] * CELL_SIZE
                if blocked(x, z):
                    continue
                seen.add(neighbour)
                queue.append(neighbour)
        return seen

    def _cell(self, position: glm.vec3) -> tuple[int, int]:
        return (
            round((position.x + 222.5) / CELL_SIZE),
            round((position.z + 27.5) / CELL_SIZE),
        )

    def test_spawn_and_exit_exist(self) -> None:
        self.assertIsNotNone(self.world.spawn_position)
        self.assertIsNotNone(self.world.level_exit_position)

    def test_marker_counts_match_the_plan(self) -> None:
        enemies = (
            len(self.world.melee_enemy_spawns)
            + len(self.world.ranged_enemy_spawns)
            + len(self.world.exploder_enemy_spawns)
        )
        self.assertEqual(enemies, 47)
        late_enemies = (
            self.world.melee_enemy_spawns
            + self.world.ranged_enemy_spawns
            + self.world.exploder_enemy_spawns
        )
        self.assertGreaterEqual(
            sum(position.x <= -100.0 for position in late_enemies),
            24,
        )
        self.assertEqual(len(self.world.level_prop_spawns), 5)
        self.assertEqual(
            {
                prop.prop_id
                for prop in self.world.level_prop_spawns
            },
            {
                "caged_ceiling_pendant",
                "industrial_flood_bar",
                "wall_torch_sconce",
                "sacrificial_floor_brazier",
                "portable_tripod_worklight",
            },
        )
        self.assertGreaterEqual(len(self.world.ammo_box_spawns), 6)
        self.assertLessEqual(len(self.world.ammo_box_spawns), 10)
        self.assertGreaterEqual(len(self.world.health_pickup_spawns), 2)
        self.assertLessEqual(len(self.world.health_pickup_spawns), 4)

    def test_every_marker_is_reachable_from_the_spawn(self) -> None:
        markers = (
            self.world.melee_enemy_spawns
            + self.world.ranged_enemy_spawns
            + self.world.exploder_enemy_spawns
            + self.world.ammo_box_spawns
            + self.world.health_pickup_spawns
        )
        unreachable = [
            (round(position.x, 1), round(position.z, 1))
            for position in markers
            if self._cell(position) not in self.reachable
        ]
        self.assertEqual(unreachable, [])
        self.assertIn(
            self._cell(self.world.level_exit_position),
            self.reachable,
        )

    def test_solid_light_props_do_not_block_the_route(self) -> None:
        renderer = SimpleNamespace(specs=build_all_15_prop_specs())
        prop_boxes = []
        for spawn in self.world.level_prop_spawns:
            prop = LevelProp3D(
                spawn.prop_id,
                (
                    spawn.position.x,
                    spawn.position.y,
                    spawn.position.z,
                ),
                yaw_degrees=spawn.yaw_degrees,
                scale=spawn.scale,
            )
            for minimum, maximum in prop.get_world_aabbs(renderer):
                prop_boxes.append((
                    (minimum + maximum) * 0.5,
                    maximum - minimum,
                    glm.vec3(0.25),
                ))

        world_with_props = SimpleNamespace(
            boxes=self.world.boxes + prop_boxes,
            spawn_position=self.world.spawn_position,
        )
        reachable = self._reachable_cells(world_with_props)
        markers = (
            self.world.melee_enemy_spawns
            + self.world.ranged_enemy_spawns
            + self.world.exploder_enemy_spawns
            + self.world.ammo_box_spawns
            + self.world.health_pickup_spawns
        )
        self.assertTrue(all(
            self._cell(position) in reachable
            for position in markers
        ))
        self.assertIn(self._cell(self.world.level_exit_position), reachable)

    def test_markers_are_not_buried_in_geometry(self) -> None:
        markers = (
            [self.world.spawn_position, self.world.level_exit_position]
            + self.world.melee_enemy_spawns
            + self.world.ranged_enemy_spawns
            + self.world.exploder_enemy_spawns
            + self.world.ammo_box_spawns
            + self.world.health_pickup_spawns
        )
        buried = []
        for position in markers:
            for box_position, scale, _ in self.world.boxes:
                bottom = box_position.y - scale.y * 0.5
                top = box_position.y + scale.y * 0.5
                if top <= 0.05 or bottom >= 0.4:
                    continue
                if (
                    abs(position.x - box_position.x) < scale.x * 0.5
                    and abs(position.z - box_position.z) < scale.z * 0.5
                ):
                    buried.append(
                        (round(position.x, 1), round(position.z, 1))
                    )
                    break
        self.assertEqual(buried, [])


class LevelSelectionTests(unittest.TestCase):
    """Work-in-progress maps must not appear in the level selector."""

    def test_level1_is_playable(self) -> None:
        self.assertTrue(
            World.is_playable_level(LEVELS_DIRECTORY / "level1.bbmodel")
        )

    def test_marker_requirements(self) -> None:
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            level = Path(directory) / "level_test.bbmodel"
            level.write_text(
                json.dumps({"elements": [{"name": "spawnpoint"}]}),
                encoding="utf-8",
            )
            self.assertFalse(World.is_playable_level(level))

            level.write_text(
                json.dumps({
                    "elements": [
                        {"name": "spawnpoint"},
                        {"name": "level_exit"},
                    ],
                }),
                encoding="utf-8",
            )
            self.assertTrue(World.is_playable_level(level))

    def test_non_blockbench_files_are_never_playable(self) -> None:
        self.assertFalse(
            World.is_playable_level(LEVELS_DIRECTORY / "level1.json")
        )


if __name__ == "__main__":
    unittest.main()
