"""Frontend input mapping checks (no display or audio device required)."""
from __future__ import annotations

import unittest
from collections import defaultdict
from unittest import mock

import pygame

from pytari.app import _apply_inputs
from pytari.core import Machine


class InputMappingTests(unittest.TestCase):
    def apply_keys(self, *keys: int) -> Machine:
        pressed = defaultdict(bool)
        for key in keys:
            pressed[key] = True
        machine = Machine(bytes(4096))
        with mock.patch.object(pygame.key, "get_pressed", return_value=pressed):
            _apply_inputs(machine, [])
        return machine

    def test_console_reset_is_swchb_bit_zero(self):
        for key in (pygame.K_r, pygame.K_F2):
            with self.subTest(key=key):
                machine = self.apply_keys(key)
                self.assertEqual(int(machine.inputs[2]), 0xFE)

    def test_reset_pulse_is_swchb_bit_zero(self):
        pressed = defaultdict(bool)
        machine = Machine(bytes(4096))
        with mock.patch.object(pygame.key, "get_pressed", return_value=pressed):
            _apply_inputs(machine, [], reset_pulse=2)
        self.assertEqual(int(machine.inputs[2]), 0xFE)

    def test_console_select_is_swchb_bit_one(self):
        machine = self.apply_keys(pygame.K_F1)
        self.assertEqual(int(machine.inputs[2]), 0xFD)

    def test_direction_and_trigger_bits(self):
        # P0 right clears SWCHA.7; Space drives INPT4 low.
        machine = self.apply_keys(pygame.K_RIGHT, pygame.K_SPACE)
        self.assertEqual(int(machine.inputs[0]), 0x7F)
        self.assertEqual(int(machine.inputs[8]), 0x00)

        # P1 left clears SWCHA.2; Left Shift drives INPT5 low.
        machine = self.apply_keys(pygame.K_a, pygame.K_LSHIFT)
        self.assertEqual(int(machine.inputs[0]), 0xFB)
        self.assertEqual(int(machine.inputs[9]), 0x00)


if __name__ == "__main__":
    unittest.main()
