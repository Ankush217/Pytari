"""Regression coverage for the readable CPU and the shared opcode metadata."""

from pathlib import Path
from random import Random
import subprocess
import sys
import unittest

import numpy as np

from cpu import CPU6507
from instruction_set import INSTRUCTIONS
from pytari.core import (
    I_A, I_CYC, I_HALT, I_P, I_PC, I_SP, I_X, I_Y, Machine, cpu_step,
)


class FlatBus:
    def __init__(self, image=None):
        self.ram = bytearray(0x10000) if image is None else bytearray(image)
        self.reads = []
        self.writes = []
        self.tia = self
        self.ticks = 0

    def read(self, addr):
        self.reads.append(addr)
        return self.ram[addr]

    def write(self, addr, value):
        self.writes.append((addr, value))
        self.ram[addr] = value

    def tick(self):
        self.ticks += 1


def make_cpu(code, *, origin=0x400, memory=None):
    bus = FlatBus()
    for i, value in enumerate(code):
        bus.ram[(origin + i) & 0xFFFF] = value
    for addr, value in (memory or {}).items():
        bus.ram[addr] = value
    cpu = CPU6507(bus)
    cpu.PC = origin
    return cpu


class ReferenceCPUTests(unittest.TestCase):
    def test_nz_wraps_and_preserves_other_flags(self):
        cpu = make_cpu([])
        cpu.P = 0x7D
        self.assertEqual(cpu.nz(0x100), 0)
        self.assertEqual(cpu.P, 0x7F)
        self.assertEqual(cpu.nz(-1), 0xFF)
        self.assertEqual(cpu.P, 0xFD)
        self.assertEqual(cpu.nz(1), 1)
        self.assertEqual(cpu.P, 0x7D)

    def test_load_store_and_shift_at_zero_address(self):
        cpu = make_cpu([0xB5, 0xFF, 0x95, 0xFF, 0x06, 0x00, 0x0A],
                       memory={0: 0x80})
        cpu.X = 1

        cpu.step()  # LDA $FF,X wraps to zero page address zero.
        self.assertEqual((cpu.A, cpu.P, cpu.cycles), (0x80, 0xA4, 4))
        self.assertEqual(cpu.bus.reads, [0x400, 0x401, 0])
        cpu.bus.reads.clear()

        cpu.step()  # STA $FF,X must not read the destination.
        self.assertEqual(cpu.bus.reads, [0x402, 0x403])
        self.assertEqual(cpu.bus.writes, [(0, 0x80)])

        cpu.step()  # ASL $00 updates memory, not the accumulator.
        self.assertEqual((cpu.bus.ram[0], cpu.A, cpu.P), (0, 0x80, 0x27))
        self.assertEqual(cpu.bus.writes[-1], (0, 0))
        cpu.step()  # ASL A updates the accumulator, not memory.
        self.assertEqual((cpu.A, cpu.P, cpu.cycles, cpu.bus.ticks), (0, 0x27, 15, 45))
        self.assertEqual(len(cpu.bus.writes), 2)

    def test_zero_page_pointers_and_indirect_jmp_wrap(self):
        cpu = make_cpu([0xA1, 0xFE, 0xB1, 0xFF, 0x6C, 0xFF, 0x12],
                       memory={0xFF: 0xFF, 0: 0x12, 0x12FF: 0x56,
                               0x1300: 0x80, 0x1200: 0x34})
        cpu.X = cpu.Y = 1

        cpu.step()
        self.assertEqual((cpu.A, cpu.cycles), (0x56, 6))
        self.assertEqual(cpu.bus.reads, [0x400, 0x401, 0xFF, 0, 0x12FF])
        cpu.bus.reads.clear()

        cpu.step()
        self.assertEqual((cpu.A, cpu.cycles), (0x80, 12))
        self.assertEqual(cpu.bus.reads, [0x402, 0x403, 0xFF, 0, 0x1300])
        cpu.bus.reads.clear()

        cpu.step()
        self.assertEqual((cpu.PC, cpu.cycles), (0x3456, 17))
        self.assertEqual(cpu.bus.reads, [0x404, 0x405, 0x406, 0x12FF, 0x1200])

    def test_page_penalties_apply_to_reads_not_writes(self):
        for opcode, base_cycles in ((0xBD, 4), (0x9D, 5), (0x1E, 7)):
            for low, crossed in ((0xFE, False), (0xFF, True)):
                with self.subTest(opcode=hex(opcode), crossed=crossed):
                    cpu = make_cpu([opcode, low, 0x12], memory={0x12FF: 0x08, 0x1300: 0x10})
                    cpu.X = 1
                    cpu.step()
                    self.assertEqual(cpu.cycles, base_cycles + (crossed and opcode == 0xBD))

        cpu = make_cpu([0x91, 0xFF], memory={0xFF: 0xFF, 0: 0x12})  # STA ($FF),Y
        cpu.A, cpu.Y = 0x42, 1
        cpu.step()
        self.assertEqual(cpu.bus.reads, [0x400, 0x401, 0xFF, 0])
        self.assertEqual(cpu.bus.writes, [(0x1300, 0x42)])
        self.assertEqual(cpu.cycles, 6)

    def test_branch_taken_and_not_taken_cycles(self):
        for origin, status, expected_pc, cycles in (
            (0x04FD, 0x02, 0x04FF, 2),
            (0x04FD, 0x00, 0x0501, 4),
            (0x04FD, 0x00, 0x04FD, 3),
            (0xFFFD, 0x00, 0x0001, 4),
        ):
            with self.subTest(origin=hex(origin), pc=hex(expected_pc)):
                offset = 0xFE if expected_pc == 0x04FD else 0x02
                cpu = make_cpu([0xD0, offset], origin=origin)
                cpu.P = status
                cpu.step()
                self.assertEqual((cpu.PC, cpu.cycles, cpu.bus.ticks),
                                 (expected_pc, cycles, cycles * 3))
                self.assertEqual(cpu.bus.reads, [origin, origin + 1])

    def test_instruction_fetch_wraps_at_ffff(self):
        cpu = make_cpu([0xA9, 0x42], origin=0xFFFF)
        cpu.step()
        self.assertEqual((cpu.A, cpu.PC, cpu.cycles), (0x42, 1, 2))
        self.assertEqual(cpu.bus.reads, [0xFFFF, 0])

    def test_every_opcode_matches_numba_core(self):
        self.assertEqual(len({spec.opcode for spec in INSTRUCTIONS}), len(INSTRUCTIONS))
        machine = Machine(bytes(4096), flat=True)
        rng = Random(6507)
        reg_names = ("A", "X", "Y", "SP", "P", "PC", "cycles", "halted")
        indices = [I_A, I_X, I_Y, I_SP, I_P, I_PC, I_CYC, I_HALT]

        # Cover both flag polarities, decimal arithmetic, stack/PC wraparound,
        # and indexed accesses on both sides of a page boundary.
        for case in range(8):
            image = rng.randbytes(65536)
            pc = (0x0400, 0x04FD, 0xFFFF, 0x0400)[case % 4]
            lo = (0x10, 0xFF, 0xFF, 0x7F)[case % 4]
            status = (0x00, 0xFF, 0x01, 0x08, 0x02, 0x09, 0x40, 0x80)[case]
            initial = (rng.randrange(256), case, case + 1, 0 if case % 2 else 0xFF,
                       status, pc, 17, 0)
            for spec in INSTRUCTIONS:
                with self.subTest(opcode=f"{spec.opcode:02X}", case=case):
                    bus = FlatBus(image)
                    bus.ram[pc] = spec.opcode
                    bus.ram[(pc + 1) & 0xFFFF] = lo
                    bus.ram[(pc + 2) & 0xFFFF] = 0x92
                    reference = CPU6507(bus)
                    for name, val in zip(reg_names, initial):
                        setattr(reference, name, bool(val) if name == "halted" else val)
                    machine.ram64[:] = np.frombuffer(bus.ram, dtype=np.uint8)
                    machine.st[indices] = initial

                    reference.step()
                    cpu_step(machine.S)

                    actual = tuple(int(getattr(reference, name)) for name in reg_names)
                    self.assertEqual(actual, tuple(machine.st[indices]))
                    self.assertEqual(bus.ram, machine.ram64.tobytes())
                    self.assertEqual(bus.ticks, (reference.cycles - initial[-2]) * 3)

    def test_generated_dispatch_is_current(self):
        root = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, "tools/gen_cpu.py", "--check"],
                       cwd=root, check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
