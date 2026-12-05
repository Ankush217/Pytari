"""Parity and guard checks for the compiled frame driver."""
import unittest

import numpy as np

from pytari.core import (
    AUDIO_CLOCKS_PER_SAMPLE, I_AUDIO_ACC, I_AUDIO_POS, I_CLOCK, I_CYC,
    I_FRAME_READY, I_HALT, I_SCANLINE, Machine, SCANLINE_CLOCKS, _tia_advance,
)


def make_machine(program):
    rom = bytearray(4096)
    rom[:len(program)] = program
    rom[0xFFC:0xFFE] = bytes([0, 0xF0])
    machine = Machine(bytes(rom))
    machine.reset()
    return machine


class FrameBatchTests(unittest.TestCase):
    def test_same_state_as_individual_steps(self):
        # Colour, WSYNC, VSYNC on, WSYNC, VSYNC off, jump back.
        program = bytes.fromhex('a9448509a902850285008502a90085004c00f0')
        single = make_machine(program)
        batch = make_machine(program)
        for _ in range(4):
            while not single.st[I_FRAME_READY]:
                single.step()
            single.st[I_FRAME_READY] = 0
            self.assertTrue(batch.advance_frame(100, 1000))
            for ref, got in zip(single.S, batch.S):
                np.testing.assert_array_equal(ref, got)

    def test_guards_and_stale_ready_flag(self):
        jump = bytes.fromhex('4c00f0')
        machine = make_machine(jump)
        machine.st[I_FRAME_READY] = 1
        self.assertFalse(machine.advance_frame(10, 1_000))
        self.assertEqual(machine.st[I_FRAME_READY], 0)
        self.assertEqual(machine.st[I_CYC], 30)
        self.assertFalse(machine.advance_frame(10, 7))
        self.assertEqual(machine.st[I_CYC], 39)
        machine.st[I_HALT] = 1
        self.assertFalse(machine.advance_frame(10, 100))
        self.assertEqual(machine.st[I_CYC], 39)

    def test_blank_scanlines_still_advance_audio_clock(self):
        machine = make_machine(bytes.fromhex('4c00f0'))
        # Cross the frame wrap, in invisible scanlines on both sides.
        machine.st[I_SCANLINE] = 261
        machine.st[I_CLOCK] = 220
        machine.st[I_AUDIO_ACC] = 110
        dt = 8 + SCANLINE_CLOCKS + 12
        _tia_advance(machine.S, dt)
        self.assertEqual((machine.st[I_SCANLINE], machine.st[I_CLOCK]), (1, 12))
        samples, residue = divmod(110 + dt, AUDIO_CLOCKS_PER_SAMPLE)
        self.assertEqual(machine.st[I_AUDIO_POS], samples)
        self.assertEqual(machine.st[I_AUDIO_ACC], residue)
        self.assertFalse(machine.frame().any())


if __name__ == '__main__':
    unittest.main()
