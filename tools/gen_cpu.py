"""Generate the Numba-friendly CPU dispatch table in pytari/core.py.

The dispatch is a plain if/elif chain (no dicts, no bound methods) so Numba can
compile it in nopython mode.  Run with: python tools/gen_cpu.py
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from instruction_set import C, D, IFLAG, INSTRUCTIONS, N, RMW_OPS, V, Z


def opcode_label(spec):
    # Preserve the labels used by core.OPCODE_TABLE and the generated comments.
    prefix = "ill_" if spec.unofficial else ""
    suffix = {"IMP": "", "REL": "", "ACC": "_a"}.get(spec.mode.name, "_" + spec.mode.name.lower())
    return prefix + spec.mnemonic.lower() + suffix


MODE_FETCHES = {
    "IMP": 0, "ACC": 0, "IMM": 1, "REL": 1,
    "ZP": 1, "ZPX": 1, "ZPY": 1,
    "ABS": 2, "ABSX": 2, "ABSY": 2,
    "INDX": 1, "INDY": 1, "IND": 2,
}


def address_lines(mode, is_read):
    if mode in ("IMP", "ACC"):
        return [], "0"
    if mode == "IMM":
        return ["value = _fetch(S)"], "0"
    if mode == "ZP":
        return ["addr = _fetch(S)"], "0"
    if mode == "ZPX":
        return ["addr = (_fetch(S) + st[I_X]) & 0xFF"], "0"
    if mode == "ZPY":
        return ["addr = (_fetch(S) + st[I_Y]) & 0xFF"], "0"
    if mode == "ABS":
        return ["lo = _fetch(S)", "hi = _fetch(S)", "addr = (hi << 8) | lo"], "0"
    if mode in ("ABSX", "ABSY"):
        reg = "I_X" if mode == "ABSX" else "I_Y"
        pen = ("1 if %s and ((base + st[%s]) & 0xFF00) != (base & 0xFF00) else 0" % ("True" if is_read else "False", reg))
        return [
            "lo = _fetch(S)", "hi = _fetch(S)", "base = (hi << 8) | lo",
            "addr = (base + st[%s]) & 0xFFFF" % reg,
            "penalty = %s" % pen,
        ], "penalty"
    if mode == "INDX":
        return [
            "zp = (_fetch(S) + st[I_X]) & 0xFF",
            "lo = _bus_read(S, zp)",
            "hi = _bus_read(S, (zp + 1) & 0xFF)",
            "addr = (hi << 8) | lo",
        ], "0"
    if mode == "INDY":
        pen = "1 if %s and ((base + st[I_Y]) & 0xFF00) != (base & 0xFF00) else 0" % ("True" if is_read else "False")
        return [
            "zp = _fetch(S)",
            "lo = _bus_read(S, zp)",
            "hi = _bus_read(S, (zp + 1) & 0xFF)",
            "base = (hi << 8) | lo",
            "addr = (base + st[I_Y]) & 0xFFFF",
            "penalty = %s" % pen,
        ], "penalty"
    if mode == "IND":
        return [
            "lo = _fetch(S)", "hi = _fetch(S)", "ptr = (hi << 8) | lo",
            "addr = _bus_read(S, ptr) | (_bus_read(S, (ptr & 0xFF00) | ((ptr + 1) & 0xFF)) << 8)",
        ], "0"
    if mode == "REL":
        return [
            "off = _fetch(S)",
            "if off & 0x80: off -= 0x100",
            "target = (st[I_PC] + off) & 0xFFFF",
        ], "penalty"
    raise ValueError(mode)


def operand_lines(spec):
    mode = spec.mode.name
    lines, penalty = address_lines(mode, spec.page_cross_read)
    if spec.reads_operand and mode not in ("IMM", "ACC"):
        lines.append("value = _bus_read(S, addr)")
    return lines, penalty


def op_lines(op, mode, cycles):
    lines = []
    timed_write = "_write_timed(S, addr, value, %d)" % (cycles - 1)
    if op == "LDA":
        lines += ["st[I_A] = value", "_set_zn(S, value)"]
    elif op == "LDX":
        lines += ["st[I_X] = value", "_set_zn(S, value)"]
    elif op == "LDY":
        lines += ["st[I_Y] = value", "_set_zn(S, value)"]
    elif op == "STA":
        lines += ["value = st[I_A]", timed_write]
    elif op == "STX":
        lines += ["value = st[I_X]", timed_write]
    elif op == "STY":
        lines += ["value = st[I_Y]", timed_write]
    elif op == "TAX":
        lines += ["st[I_X] = st[I_A]", "_set_zn(S, st[I_X])"]
    elif op == "TAY":
        lines += ["st[I_Y] = st[I_A]", "_set_zn(S, st[I_Y])"]
    elif op == "TXA":
        lines += ["st[I_A] = st[I_X]", "_set_zn(S, st[I_A])"]
    elif op == "TYA":
        lines += ["st[I_A] = st[I_Y]", "_set_zn(S, st[I_A])"]
    elif op == "TSX":
        lines += ["st[I_X] = st[I_SP]", "_set_zn(S, st[I_X])"]
    elif op == "TXS":
        lines += ["st[I_SP] = st[I_X]"]
    elif op == "PHA":
        lines += ["_push8(S, st[I_A])"]
    elif op == "PLA":
        lines += ["st[I_A] = _pop8(S)", "_set_zn(S, st[I_A])"]
    elif op == "PHP":
        lines += ["_push8(S, st[I_P] | 0x30)"]
    elif op == "PLP":
        lines += ["st[I_P] = _pop8(S) | 0x30"]
    elif op == "ADC":
        lines += ["_adc(S, value)"]
    elif op == "SBC":
        lines += ["_sbc(S, value)"]
    elif op == "AND":
        lines += ["st[I_A] &= value", "_set_zn(S, st[I_A])"]
    elif op == "ORA":
        lines += ["st[I_A] |= value", "_set_zn(S, st[I_A])"]
    elif op == "EOR":
        lines += ["st[I_A] ^= value", "_set_zn(S, st[I_A])"]
    elif op in ("CMP", "CPX", "CPY"):
        reg = {"CMP": "I_A", "CPX": "I_X", "CPY": "I_Y"}[op]
        lines += ["t = st[%s] - value" % reg, "_set_flag(S, C, t >= 0)", "_set_zn(S, t & 0xFF)"]
    elif op == "BIT":
        lines += [
            "_set_flag(S, Z, (value & st[I_A]) == 0)",
            "_set_flag(S, V, (value & V) != 0)",
            "_set_flag(S, N, (value & N) != 0)",
        ]
    elif op in RMW_OPS:
        if mode == "ACC":
            lines.append("value = st[I_A]")
        shifts = {
            "ASL": ["tmp = (value << 1) & 0xFF", "carry = (value >> 7) & 1"],
            "LSR": ["tmp = value >> 1", "carry = value & 1"],
            "ROL": ["carry = 1 if (st[I_P] & C) else 0", "tmp = ((value << 1) | carry) & 0xFF", "carry = (value >> 7) & 1"],
            "ROR": ["carry = 1 if (st[I_P] & C) else 0", "tmp = (value >> 1) | (carry << 7)", "carry = value & 1"],
            "INC": ["tmp = (value + 1) & 0xFF"],
            "DEC": ["tmp = (value - 1) & 0xFF"],
        }
        lines += shifts[op]
        lines += ["_set_flag(S, C, carry != 0)" if op in ("ASL", "LSR", "ROL", "ROR") else ""]
        lines += ["value = tmp", "_set_zn(S, value)"]
        if mode == "ACC":
            lines += ["st[I_A] = value"]
        else:
            lines += [timed_write]
    elif op in ("INX", "INY", "DEX", "DEY"):
        reg = {"INX": "I_X", "INY": "I_Y", "DEX": "I_X", "DEY": "I_Y"}[op]
        delta = 1 if op in ("INX", "INY") else -1
        lines += ["st[%s] = (st[%s] + %d) & 0xFF" % (reg, reg, delta), "_set_zn(S, st[%s])" % reg]
    elif op in ("CLC", "SEC", "CLI", "SEI", "CLV", "CLD", "SED"):
        flag = {"CLC": C, "SEC": C, "CLI": IFLAG, "SEI": IFLAG,
                "CLV": V, "CLD": D, "SED": D}[op]
        cond = "False" if op.startswith("CL") else "True"
        lines += ["_set_flag(S, %d, %s)" % (flag, cond)]
    elif op in ("BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ"):
        cond = {
            "BPL": "not (st[I_P] & N)", "BMI": "(st[I_P] & N) != 0",
            "BVC": "not (st[I_P] & V)", "BVS": "(st[I_P] & V) != 0",
            "BCC": "not (st[I_P] & C)", "BCS": "(st[I_P] & C) != 0",
            "BNE": "not (st[I_P] & Z)", "BEQ": "(st[I_P] & Z) != 0",
        }[op]
        lines += [
            "if %s:" % cond,
            "    if (target & 0xFF00) != (st[I_PC] & 0xFF00): penalty += 1",
            "    st[I_PC] = target",
            "    penalty += 1",
        ]
    elif op == "JMP":
        lines += ["st[I_PC] = addr"]
    elif op == "JSR":
        lines += [
            "ret = (st[I_PC] - 1) & 0xFFFF",
            "_push8(S, ret >> 8)", "_push8(S, ret & 0xFF)", "st[I_PC] = addr",
        ]
    elif op == "RTS":
        lines += ["lo = _pop8(S)", "hi = _pop8(S)", "st[I_PC] = (((hi << 8) | lo) + 1) & 0xFFFF"]
    elif op == "RTI":
        lines += [
            "st[I_P] = _pop8(S) | 0x30", "lo = _pop8(S)", "hi = _pop8(S)",
            "st[I_PC] = (hi << 8) | lo",
        ]
    elif op == "BRK":
        lines += [
            "ret = (st[I_PC] + 1) & 0xFFFF",
            "_push8(S, ret >> 8)", "_push8(S, ret & 0xFF)", "_push8(S, st[I_P] | 0x30)",
            "st[I_P] |= IFLAG",
            "st[I_PC] = _bus_read(S, 0xFFFE) | (_bus_read(S, 0xFFFF) << 8)",
        ]
    elif op == "ISC":
        lines += ["value = (value + 1) & 0xFF", timed_write, "_sbc(S, value)"]
    elif op == "DCP":
        lines += [
            "value = (value - 1) & 0xFF", timed_write,
            "t = st[I_A] - value", "_set_flag(S, C, t >= 0)", "_set_zn(S, t & 0xFF)",
        ]
    elif op == "KIL":
        lines += ["st[I_HALT] = 1"]
    elif op == "NOP":
        pass
    else:
        raise ValueError("unhandled operation " + op)
    return [ln for ln in lines if ln]


def generate(*, check=False):
    table = INSTRUCTIONS
    table_src = "OPCODE_TABLE = (\n" + "".join(
        "    (0x%02X, %r, %d),\n" % (spec.opcode, opcode_label(spec), spec.cycles)
        for spec in table
    ) + ")\n"

    lines = [
        "@njit(cache=True)",
        "def cpu_step(S):",
        "    st = S[0]",
        "    start_cycles = st[I_CYC]",
        "    st[I_TIA_PRE] = 0",
        "    opcode = _fetch(S)",
        "    penalty = 0",
        # Numba allows uninitialised locals, plain Python does not.  Seeding them
        # keeps the generated function importable/testable without JIT as well.
        "    value = 0",
        "    addr = 0",
        "    lo = 0",
        "    hi = 0",
        "    base = 0",
        "    tmp = 0",
        "    carry = 0",
        "    t = 0",
        "    ret = 0",
        "    target = 0",
        "    off = 0",
        "    zp = 0",
        "    ptr = 0",
    ]
    for spec in table:
        op, operation, mode, cycles, _ = spec
        name = opcode_label(spec)
        mode = mode.name
        mlines, pen = operand_lines(spec)
        olines = op_lines(operation, mode, cycles)
        nfetch = MODE_FETCHES[mode]
        add = "%d - 1 - %d + %s" % (cycles, nfetch, pen)
        block = [
            "    if opcode == 0x%02X:  # %s" % (op, name),
            "        penalty = 0",
        ]
        for ln in mlines:
            block.append("        " + ln)
        for ln in olines:
            block.append("        " + ln)
        block.append("        _add_cycles(S, %s)" % add)
        lines.extend(block)
    lines.append("    return")
    src = "\n".join(lines) + "\n"

    path = ROOT / "pytari" / "core.py"
    source = path.read_text()
    updated, table_count = re.subn(r"OPCODE_TABLE = \(\n.*?\n\)\n", table_src, source, count=1, flags=re.S)
    updated, step_count = re.subn(
        r"(?:@njit\(cache=True\)\n)?def cpu_step\(S\):\n.*?(?=\n\nclass Machine:)",
        src.rstrip(), updated, count=1, flags=re.S,
    )
    if table_count != 1 or step_count != 1:
        raise SystemExit("could not find the generated CPU blocks")
    if check:
        if source != updated:
            raise SystemExit("CPU dispatch is stale; run python tools/gen_cpu.py")
        print("CPU dispatch is up to date (%d opcodes)" % len(table))
    else:
        if source != updated:
            path.write_text(updated)
        print("generated %d opcodes" % len(table))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without writing")
    generate(check=parser.parse_args().check)
