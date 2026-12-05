"""Fast, unittest-based checks for the rebuilt Numba core.

All tests use tiny hand-written programs; none depend on a full ROM or a
complete frame, so the whole suite finishes in a couple of seconds (plus a
short one-time Numba compilation).  Use tools/klaus.py for the long CPU
functional validation.
"""
from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from pytari.core import (
    B,
    C,
    D,
    I_A,
    I_BHI,
    I_BLO,
    I_BS,
    I_CLOCK,
    I_CYC,
    I_FRAME_READY,
    I_HALT,
    I_P,
    I_PC,
    I_SCANLINE,
    I_SP,
    I_WSYNC,
    I_VBLANK,
    IFLAG,
    N,
    PALETTE,
    T_COLUBK,
    T_COLUPF,
    T_CTRLPF,
    T_PF0,
    T_PF1,
    T_PF2,
    U,
    Machine,
    _sync_tia,
    cpu_step,
    Z,
)

ORIGIN = 0x0400
JMP_SELF = (0x4C, ORIGIN & 0xFF, ORIGIN >> 8)


def as_bytes(values) -> np.ndarray:
    return np.frombuffer(bytes(values), dtype=np.uint8)


def make_flat(program, *, origin=ORIGIN, size=4096, extra=None) -> Machine:
    """Build a flat-mode Machine with a program and reset vector in ram64."""
    m = Machine(bytes(size), flat=True)
    m.ram64[origin:origin + len(program)] = as_bytes(program)
    m.ram64[0xFFFC:0xFFFE] = as_bytes((origin & 0xFF, origin >> 8))
    for addr, value in (extra or {}).items():
        m.ram64[addr] = value
    m.reset()
    return m


def step(m: Machine, count: int = 1) -> None:
    for _ in range(count):
        cpu_step(m.S)


class CPUCoreTests(unittest.TestCase):
    def test_lda_sta_round_trip(self):
        m = make_flat([
            0xA9, 0x42,       # LDA #$42
            0x85, 0x10,       # STA $10
            0xA5, 0x10,       # LDA $10
            *JMP_SELF,
        ])
        step(m, 3)
        self.assertEqual(int(m.ram64[0x10]), 0x42)
        self.assertEqual(int(m.st[I_A]), 0x42)
        self.assertEqual(int(m.st[I_PC]), ORIGIN + 6)
        self.assertFalse(int(m.st[I_P]) & Z)
        self.assertFalse(int(m.st[I_P]) & N)

    def test_adc_binary_sets_flags_correctly(self):
        m = make_flat([
            0x18,             # CLC
            0xA9, 0x7F,       # LDA #$7F
            0x69, 0x01,       # ADC #$01 -> $80, V and N set, C clear
            *JMP_SELF,
        ])
        step(m, 3)
        self.assertEqual(int(m.st[I_A]), 0x80)
        self.assertFalse(int(m.st[I_P]) & C)
        self.assertTrue(int(m.st[I_P]) & N)
        self.assertTrue(int(m.st[I_P]) & 64)  # overflow

        m = make_flat([
            0x18,             # CLC
            0xA9, 0xFF,       # LDA #$FF
            0x69, 0x01,       # ADC #$01 -> $00, C and Z set
            *JMP_SELF,
        ])
        step(m, 3)
        self.assertEqual(int(m.st[I_A]), 0x00)
        self.assertTrue(int(m.st[I_P]) & C)
        self.assertTrue(int(m.st[I_P]) & Z)
        self.assertFalse(int(m.st[I_P]) & 64)

    def test_adc_decimal_bcd(self):
        # 0x09 + 0x01 = 0x10 BCD; no carry out (carry means >= 100 decimal).
        m = make_flat([
            0xF8,             # SED
            0x18,             # CLC
            0xA9, 0x09,       # LDA #$09
            0x69, 0x01,       # ADC #$01
            *JMP_SELF,
        ])
        step(m, 4)
        self.assertEqual(int(m.st[I_A]), 0x10)
        self.assertFalse(int(m.st[I_P]) & C)
        self.assertTrue(int(m.st[I_P]) & D)

        # 0x99 + 0x01 = 0x00 BCD with carry out.
        m = make_flat([
            0xF8,             # SED
            0x18,             # CLC
            0xA9, 0x99,       # LDA #$99
            0x69, 0x01,       # ADC #$01
            *JMP_SELF,
        ])
        step(m, 4)
        self.assertEqual(int(m.st[I_A]), 0x00)
        self.assertTrue(int(m.st[I_P]) & C)

    def test_sbc_decimal_bcd(self):
        m = make_flat([
            0xF8,             # SED
            0x38,             # SEC
            0xA9, 0x10,       # LDA #$10
            0xE9, 0x01,       # SBC #$01 -> $09
            *JMP_SELF,
        ])
        step(m, 4)
        self.assertEqual(int(m.st[I_A]), 0x09)
        self.assertTrue(int(m.st[I_P]) & C)
        self.assertTrue(int(m.st[I_P]) & D)

    def test_cli_clears_interrupt_flag(self):
        m = make_flat([
            0x58,             # CLI
            *JMP_SELF,
        ])
        m.st[I_P] = 0x34      # I, B and U set
        step(m)
        self.assertEqual(int(m.st[I_P]), 0x30)
        self.assertFalse(int(m.st[I_P]) & IFLAG)
        self.assertEqual(int(m.st[I_P]) & (B | U), B | U)  # B/U untouched
        self.assertEqual(int(m.st[I_PC]), ORIGIN + 1)

    def test_brk_pushes_pc_plus_two_and_status(self):
        m = make_flat([
            0x00,             # BRK at $0400
            0xEA,             # padding byte after BRK
            *JMP_SELF,
        ], extra={0xFFFE: 0x00, 0xFFFF: 0x90})  # IRQ/BRK vector -> $9000
        step(m)
        self.assertEqual(int(m.st[I_PC]), 0x9000)
        self.assertEqual(int(m.st[I_SP]), 0xFC)
        self.assertEqual(int(m.ram64[0x01FF]), 0x04)  # return PC high
        self.assertEqual(int(m.ram64[0x01FE]), 0x02)  # return PC low ($0402)
        pushed = int(m.ram64[0x01FD])
        self.assertEqual(pushed & (B | U), B | U)  # B and U set on stack
        self.assertTrue(int(m.st[I_P]) & IFLAG)      # I set in the CPU

    def test_f8_bank_switch_changes_visible_bank(self):
        rom = bytearray(8192)  # 8K is auto-detected as F8
        program = bytes([
            0xA9, 0x01,        # LDA #$01
            0x8D, 0xF8, 0x1F,  # STA $1FF8 -> select bank 1
            0xAD, 0x00, 0x10,  # LDA $1000 -> read bank 1 offset 0
            0xA9, 0x00,        # LDA #$00
            0x8D, 0xF9, 0x1F,  # STA $1FF9 -> back to bank 0
            0xAD, 0x00, 0x10,  # LDA $1000 -> read bank 0 offset 0
            0x4C, 0x00, 0x10,  # JMP $1000
        ])
        rom[:len(program)] = program
        bank1 = bytearray(program)  # mirror the code as real F8 carts must
        bank1[0] = 0x5A             # ...but make bank 0/1 data distinguishable
        rom[0x1000:0x1000 + len(bank1)] = bank1
        rom[0x0FFC:0x0FFE] = bytes([0x00, 0x10])  # reset vector -> $1000

        m = Machine(bytes(rom))
        m.reset()
        self.assertEqual(int(m.st[I_BS]), 2)
        step(m, 3)
        self.assertEqual(int(m.st[I_BHI]), 1)
        self.assertEqual(int(m.st[I_A]), 0x5A)
        step(m, 3)
        self.assertEqual(int(m.st[I_BHI]), 0)
        self.assertEqual(int(m.st[I_A]), program[0])

    def test_f4_f6_upper_window_uses_second_half_of_bank(self):
        rom = bytearray(16384)  # 16K is auto-detected as F4/F6
        program = bytes([
            0xA9, 0x01,        # LDA #$01
            0x8D, 0xF9, 0x1F,  # STA $1FF9 -> upper window bank 1
            0xAD, 0x00, 0x18,  # LDA $1800 -> bank 1, offset $800
            0x85, 0x80,        # STA $80
            0xA9, 0x00,        # LDA #$00
            0x8D, 0xF9, 0x1F,  # STA $1FF9 -> upper window bank 0
            0xAD, 0x00, 0x18,  # LDA $1800 -> bank 0, offset $800
            0x4C, 0x00, 0x10,  # JMP $1000
        ])
        rom[:len(program)] = program
        rom[0x0800] = 0x5A    # bank 0, upper 2K
        rom[0x1800] = 0x37    # bank 1, upper 2K
        rom[0x0FFC:0x0FFE] = bytes([0x00, 0x10])  # reset vector -> $1000

        m = Machine(bytes(rom))
        m.reset()
        self.assertEqual(int(m.st[I_BS]), 3)
        step(m, 3)
        self.assertEqual(int(m.st[I_BHI]), 1)
        self.assertEqual(int(m.st[I_A]), 0x37)
        step(m, 4)
        self.assertEqual(int(m.st[I_BHI]), 0)
        self.assertEqual(int(m.riot[0]), 0x37)  # $80 is RIOT RAM, not ram64
        self.assertEqual(int(m.st[I_A]), 0x5A)

    def test_2k_rom_is_mirrored_every_2k(self):
        rom = bytearray(2048)  # auto-detected as the 2K mirror scheme
        program = bytes([
            0xAD, 0x00, 0x10,  # LDA $1000 -> rom offset $000
            0x85, 0x80,        # STA $80   -> RIOT RAM (safe zero page)
            0xAD, 0x00, 0x18,  # LDA $1800 -> mirrored rom offset $000
            0xC5, 0x80,        # CMP $80   -> equal if the mirror works
            0xAD, 0x00, 0x14,  # LDA $1400 -> mirrored rom offset $400
            0x4C, 0x00, 0x10,  # JMP $1000
        ])
        rom[:len(program)] = program
        rom[0x400] = 0x5A
        rom[0x07FC:0x07FE] = bytes([0x00, 0x10])  # reset vector -> $1000

        m = Machine(bytes(rom))
        m.reset()
        self.assertEqual(int(m.st[I_BS]), 1)
        step(m, 4)
        self.assertTrue(int(m.st[I_P]) & Z, "$1000 and $1800 should read the same byte")
        step(m)
        self.assertEqual(int(m.st[I_A]), 0x5A, "$1400 should read rom offset $400")


class TIATests(unittest.TestCase):
    def test_palette_covers_all_color_codes(self):
        # _render_pixel indexes with (color & $FE) >> 1, so $FE needs entry 127.
        self.assertEqual(len(PALETTE), 128)
        # The top 16 entries used to be padded with black, which hid Pac-Man
        # ($FB -> entry 125) and other bright sprites in real ROMs.
        self.assertEqual(int(PALETTE[125]), 0xCDAF4A)
        self.assertEqual(int(PALETTE[127]), 0xFDDD64)


class PacManControlTests(unittest.TestCase):
    """End-to-end check that joystick input moves the visible sprite."""

    ROM = Path(__file__).resolve().parents[1] / "PM.a26"
    FRAMES = 150

    @classmethod
    def setUpClass(cls):
        if not cls.ROM.exists():
            raise unittest.SkipTest(f"{cls.ROM} is not available")
        cls.rom = cls.ROM.read_bytes()

    def run_frames(self, swcha: int):
        machine = Machine(self.rom)
        machine.reset()
        for frame in range(self.FRAMES):
            # Two-frame console reset pulse, then hold one direction.
            machine.inputs[0] = swcha if frame >= 2 else 0xFF
            machine.inputs[2] = 0xFE if frame < 2 else 0xFF
            machine.inputs[8] = 0x80   # INPT4: fire released
            machine.inputs[9] = 0x80   # INPT5: fire released
            while not machine.st[I_FRAME_READY]:
                machine.step()
            machine.st[I_FRAME_READY] = 0
        return machine, machine.frame()[:, :, :3]

    def pacman_x(self, frame: np.ndarray) -> float:
        # Sprite 1 gets colour table entry $FB, i.e. palette entry 125.
        rgb = PALETTE[125]
        colour = np.array([(rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF], dtype=np.uint8)
        mask = np.all(frame == colour, axis=2)
        self.assertGreater(mask.sum(), 0, "Pac-Man's sprite must be drawn")
        ys, xs = np.nonzero(mask)
        # Ignore any score/life markers; Pac-Man is the compact blob in the maze.
        xs = xs[(ys >= 100) & (ys <= 150)]
        self.assertGreater(xs.size, 0)
        return float(np.median(xs))

    def test_visible_pacman_follows_joystick(self):
        _, base = self.run_frames(0xFF)
        _, right = self.run_frames(0x7F)
        _, left = self.run_frames(0xBF)

        base_x = self.pacman_x(base)
        self.assertGreater(self.pacman_x(right), base_x + 4)
        self.assertLess(self.pacman_x(left), base_x - 4)


class TimingTests(unittest.TestCase):
    def test_wsync_write_stalls_until_next_scanline(self):
        rom = bytearray(4096)
        rom[:7] = bytes([
            0xA9, 0x00,        # LDA #$00
            0x85, 0x02,        # STA $02 -> hardware WSYNC
            0xEA,              # NOP
            0x4C, 0x00, 0x10,  # JMP $1000
        ])
        rom[0x0FFC:0x0FFE] = bytes([0x00, 0x10])  # reset vector -> $1000

        m = Machine(bytes(rom))
        m.reset()
        m.st[I_CLOCK] = 100    # start in the middle of scanline 0

        m.step()               # LDA #$00
        m.step()               # STA $02 stalls until the next scanline
        self.assertEqual(int(m.st[I_WSYNC]), 0)
        self.assertEqual(int(m.st[I_SCANLINE]), 1)
        self.assertLess(int(m.st[I_CLOCK]), 10)
        self.assertEqual(int(m.st[I_PC]), 0x1004)
        self.assertEqual(int(m.st[I_CYC]), 5)  # 2 + 3 cycles; stalls are free

        m.step()               # execution resumes with the NOP
        self.assertEqual(int(m.st[I_PC]), 0x1005)
        self.assertGreaterEqual(int(m.st[I_CLOCK]), 6)
        self.assertFalse(int(m.st[I_HALT]))

    def test_wsync_stall_keeps_rendering_pixels(self):
        m = Machine(bytes(4096))
        m.reset()
        m.tia[T_COLUBK] = 0x00
        m.tia[T_COLUPF] = 0x28       # bright orange playfield
        m.tia[T_CTRLPF] = 0x00
        m.tia[T_PF0] = 0xF0
        m.tia[T_PF1] = 0xFF
        m.tia[T_PF2] = 0xFF
        m.st[I_VBLANK] = 0
        m.st[I_SCANLINE] = 40        # first visible line -> frame row 0
        m.st[I_CLOCK] = 200          # x = 200 - HBLANK_CLOCKS = 132
        m.st[I_WSYNC] = 1

        _sync_tia(m.S, 0)            # stall to the next scanline

        self.assertEqual(int(m.st[I_WSYNC]), 0)
        self.assertEqual(int(m.st[I_SCANLINE]), 41)
        self.assertEqual(int(m.st[I_CLOCK]), 0)

        fb = m.frame()
        # The beam keeps drawing during the stall: clocks 200..227 must have
        # playfield pixels even though the CPU was suspended.
        self.assertTrue(np.all(fb[0, 132:160, :3].sum(axis=1) > 0))
        # Nothing was drawn before the stall started in this fresh frame.
        self.assertTrue(np.all(fb[0, :132, :3].sum(axis=1) == 0))


if __name__ == "__main__":
    unittest.main()
