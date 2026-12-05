"""Validate the generated 6507 core with the Klaus 6502 functional test.

This is deliberately a standalone tool, not part of the fast unittest suite:
the test binary executes roughly 84 million cycles and takes a few minutes.

Usage:
    python tools/klaus.py /tmp/opencode/pytari-test/6502_functional_test.bin
    python tools/klaus.py test.bin --max-steps 10_000_000

The binary's own reset vector points at a reset trap, so the start PC is forced
to 0x0400 (the beginning of the functional test) after Machine.reset().
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

# Allow `python tools/klaus.py ...` from anywhere in the checkout.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pytari.core import I_CYC, I_HALT, I_PC, Machine, cpu_step  # noqa: E402

DEFAULT_ROM = "/tmp/opencode/pytari-test/6502_functional_test.bin"
DEFAULT_START = 0x0400
SUCCESS_TRAP = 0x3469


def _hex(value: str) -> int:
    return int(value, 0)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the Klaus 6502 functional test on the flat Pytari core."
    )
    parser.add_argument("rom", nargs="?", default=DEFAULT_ROM,
                        help=f"test binary (default: {DEFAULT_ROM})")
    parser.add_argument("--max-steps", type=int, default=80_000_000,
                        help="maximum instructions to execute (default: 80,000,000)")
    parser.add_argument("--start", type=_hex, default=DEFAULT_START,
                        help=f"forced start PC (default: ${DEFAULT_START:04X})")
    parser.add_argument("--success-trap", type=_hex, default=SUCCESS_TRAP,
                        help=f"PC of the success trap (default: ${SUCCESS_TRAP:04X})")
    args = parser.parse_args(argv)
    if args.max_steps < 1:
        parser.error("--max-steps must be positive")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    path = Path(args.rom)
    if not path.is_file():
        raise SystemExit(f"Test binary not found: {path}")

    data = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    if data.size > 65536:
        raise SystemExit(f"Binary is too large for the 64K address space: {data.size} bytes")

    # Flat mode routes every read/write straight to ram64, which is exactly what
    # a standalone CPU test needs: no cartridge or TIA decoding in the way.
    m = Machine(b"\x00" * 4096, flat=True)
    m.ram64[:data.size] = data
    m.reset()
    m.st[I_PC] = args.start

    print(f"Binary: {path} ({data.size} bytes)")
    print(f"Start PC: ${int(m.st[I_PC]):04X}, success trap: ${args.success_trap:04X}")
    started = time.monotonic()
    last_pc = -1
    same = 0

    for step in range(args.max_steps):
        pc = int(m.st[I_PC])
        if pc == last_pc:
            same += 1
            if same > 3:  # a stable PC means the test hit a JMP-to-self trap
                elapsed = time.monotonic() - started
                print(
                    f"Trap at ${pc:04X} after {step} instructions, "
                    f"{int(m.st[I_CYC])} cycles, {elapsed:.1f}s"
                )
                if pc == args.success_trap:
                    print("SUCCESS")
                    return 0
                print(f"FAIL: expected trap ${args.success_trap:04X}")
                return 1
        else:
            same = 0
            last_pc = pc

        cpu_step(m.S)
        if m.st[I_HALT]:
            print(
                f"HALT (illegal opcode) at ${int(m.st[I_PC]):04X} after "
                f"{step} instructions"
            )
            return 1
    else:
        print(
            f"Timeout at ${int(m.st[I_PC]):04X} after {args.max_steps} instructions, "
            f"{int(m.st[I_CYC])} cycles"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
