"""Focused tests for one-time pickups."""

import unittest

import glm

from src.game.entities.pickup import AmmoBox, HealthPickup
from src.game.entities.player import Player


class PickupTests(unittest.TestCase):
    def test_health_pickup_restores_25_once(self) -> None:
        player = Player(glm.vec3(0.0))
        player.health = 40.0
        pickup = HealthPickup(glm.vec3(0.0))

        self.assertTrue(pickup.update(player))
        self.assertEqual(player.health, 65.0)
        self.assertFalse(pickup.update(player))
        self.assertEqual(player.health, 65.0)

    def test_health_pickup_is_not_wasted_at_full_health(self) -> None:
        player = Player(glm.vec3(0.0))
        pickup = HealthPickup(glm.vec3(0.0))

        self.assertFalse(pickup.update(player))
        self.assertFalse(pickup.collected)
        self.assertEqual(player.health, 100.0)

    def test_health_pickup_never_exceeds_100(self) -> None:
        player = Player(glm.vec3(0.0))
        player.health = 90.0

        player.heal(25.0)

        self.assertEqual(player.health, 100.0)

    def test_ammo_box_refills_all_six_chambers_once(self) -> None:
        player = Player(glm.vec3(0.0))
        player.weapons[0].current_ammo = 2
        pickup = AmmoBox(glm.vec3(0.0))

        self.assertTrue(pickup.update(player))
        self.assertEqual(player.weapons[0].current_ammo, 6)
        self.assertTrue(pickup.collected)

    def test_ammo_box_is_not_wasted_with_a_full_cylinder(self) -> None:
        player = Player(glm.vec3(0.0))
        pickup = AmmoBox(glm.vec3(0.0))

        self.assertFalse(pickup.update(player))
        self.assertFalse(pickup.collected)

    def test_pickups_require_the_player_to_be_close(self) -> None:
        player = Player(glm.vec3(5.0, 0.0, 0.0))
        player.health = 50.0
        pickup = HealthPickup(glm.vec3(0.0))

        self.assertFalse(pickup.update(player))
        self.assertEqual(player.health, 50.0)


if __name__ == "__main__":
    unittest.main()
