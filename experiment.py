"""Headless ROM runner with full machine synchronisation.

Unlike experiment_no_print.py, every instruction is followed by TIA and RIOT
ticks (Machine.step()), so this runner exercises the same path as the GUI but
without opening a window.  It prints a compact state line every N instructions.

Example:
    python experiment.py PM.a26 --steps 100000 --interval 10000
"""
from __future__ import annotations

import argparse
from pathlib import Path

from pytari.core import I_A, I_BS, I_CYC, I_FRAME, I_HALT, I_P, I_PC, I_SCANLINE, I_SP, I_X, I_Y, Machine


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run an A26 ROM headlessly with full TIA/RIOT sync.")
    parser.add_argument("rom", type=Path, help="path to the .a26 ROM")
    parser.add_argument("--steps", type=int, default=100_000,
                        help="maximum instructions to execute (default: 100000)")
    parser.add_argument("-n", "--interval", type=int, default=10_000,
                        help="print state every N instructions (default: 10000)")
    args = parser.parse_args(argv)
    if args.steps < 0:
        parser.error("--steps must not be negative")
    if args.interval < 1:
        parser.error("--interval must be positive")
    return args


def load_rom(path: Path) -> bytes:
    if not path.is_file():
        raise SystemExit(f"ROM not found: {path}")
    data = path.read_bytes()
    if not data:
        raise SystemExit(f"ROM is empty: {path}")
    return data


def format_state(step: int, m: Machine) -> str:
    s = m.st
    return (
        f"[{step:>8}] PC=${int(s[I_PC]):04X} "
        f"A=${int(s[I_A]):02X} X=${int(s[I_X]):02X} Y=${int(s[I_Y]):02X} "
        f"P={int(s[I_P]):08b} SP=${int(s[I_SP]):02X} CYC={int(s[I_CYC])} "
        f"scanline={int(s[I_SCANLINE])} frame={int(s[I_FRAME])}"
    )


def main(argv=None) -> None:
    args = parse_args(argv)
    rom = load_rom(args.rom)
    m = Machine(rom)
    m.reset()

    print(f"ROM: {args.rom} ({len(rom)} bytes, bankswitch scheme {int(m.st[I_BS])})")
    print(f"Reset PC: ${int(m.st[I_PC]):04X}")
    print("Running with full CPU/TIA/RIOT sync ...")

    executed = 0
    for executed in range(1, args.steps + 1):
        if m.st[I_HALT]:
            break
        m.step()  # CPU instruction + matching TIA colour clocks + RIOT ticks
        if executed % args.interval == 0 or m.st[I_HALT]:
            print(format_state(executed, m))

    if m.st[I_HALT]:
        print(f"CPU halted (illegal opcode) at ${int(m.st[I_PC]):04X}.")
    print(f"Stopped after {executed} instructions, {int(m.st[I_CYC])} cycles.")


if __name__ == "__main__":
    main()
