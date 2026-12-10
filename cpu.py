"""Readable, instruction-level 6507 CPU for the educational bus."""

from instruction_set import AddrMode, IFLAG, INSTRUCTIONS, N, Z
from opcodes import Opcodes


class CPU6507:
    def __init__(self, bus):
        self.bus = bus
        self.halted = False

        self.A = 0
        self.X = 0
        self.Y = 0
        self.SP = 0xFF
        self.P = IFLAG | 0x20
        self.PC = 0
        self.cycles = 0

        self.ops = Opcodes()
        self.opcode_table = {}
        for spec in INSTRUCTIONS:
            name = "and_" if spec.mnemonic == "AND" else spec.mnemonic.lower()
            self.opcode_table[spec.opcode] = (spec, getattr(self.ops, name))

    def reset(self):
        """Start at the cartridge entry used by the educational bus."""
        self.PC = 0xF000
        self.SP = 0xFF
        self.P = IFLAG | 0x20
        self.cycles = 0
        self.halted = False

    def set_flag(self, mask, enabled):
        if enabled:
            self.P |= mask
        else:
            self.P &= ~mask

    def nz(self, value):
        """Return an 8-bit result, updating only N and Z."""
        value &= 0xFF
        self.P = (self.P & ~(N | Z)) | (value & N) | (Z if value == 0 else 0)
        return value

    def fetch_byte(self):
        value = self.bus.read(self.PC)
        self.PC = (self.PC + 1) & 0xFFFF
        self.cycles += 1
        return value

    def fetch_word(self):
        lo = self.fetch_byte()
        return lo | (self.fetch_byte() << 8)

    def read_word(self, low_addr, high_addr):
        return self.bus.read(low_addr) | (self.bus.read(high_addr) << 8)

    def push_byte(self, value):
        self.bus.write(0x100 | self.SP, value & 0xFF)
        self.SP = (self.SP - 1) & 0xFF

    def pop_byte(self):
        self.SP = (self.SP + 1) & 0xFF
        return self.bus.read(0x100 | self.SP)

    def fetch_arg(self, mode, *, read=True):
        """Decode (value, address, page_crossed); None means no address.

        Stores and control transfers decode an address without reading its
        contents. Indirect modes still do the reads needed to find the address.
        """
        crossed = False
        if mode is AddrMode.IMM:
            return self.fetch_byte(), None, crossed
        if mode is AddrMode.ACC:
            return self.A, None, crossed
        if mode is AddrMode.IMP:
            return None, None, crossed

        if mode is AddrMode.ZP:
            addr = self.fetch_byte()
        elif mode in (AddrMode.ZPX, AddrMode.ZPY):
            index = self.X if mode is AddrMode.ZPX else self.Y
            addr = (self.fetch_byte() + index) & 0xFF
        elif mode is AddrMode.ABS:
            addr = self.fetch_word()
        elif mode in (AddrMode.ABSX, AddrMode.ABSY, AddrMode.INDY):
            if mode is AddrMode.INDY:
                zp = self.fetch_byte()
                base = self.read_word(zp, (zp + 1) & 0xFF)
            else:
                base = self.fetch_word()
            index = self.X if mode is AddrMode.ABSX else self.Y
            addr = (base + index) & 0xFFFF
            crossed = (base & 0xFF00) != (addr & 0xFF00)
        elif mode is AddrMode.INDX:
            zp = (self.fetch_byte() + self.X) & 0xFF
            addr = self.read_word(zp, (zp + 1) & 0xFF)
        elif mode is AddrMode.IND:
            ptr = self.fetch_word()
            # NMOS JMP ($xxFF) gets its high byte from $xx00.
            addr = self.read_word(ptr, (ptr & 0xFF00) | ((ptr + 1) & 0xFF))
        elif mode is AddrMode.REL:
            offset = self.fetch_byte()
            if offset & 0x80:
                offset -= 0x100
            addr = (self.PC + offset) & 0xFFFF
            crossed = (self.PC & 0xFF00) != (addr & 0xFF00)
        else:
            raise ValueError(f"Unknown addressing mode: {mode!r}")

        value = self.bus.read(addr) if read else None
        return value, addr, crossed

    def step(self):
        if self.halted:
            return

        start_cycles = self.cycles
        opcode_pc = self.PC
        opcode = self.fetch_byte()
        entry = self.opcode_table.get(opcode)
        if entry is None:
            raise RuntimeError(f"Unknown opcode {opcode:02X} at PC={opcode_pc:04X}")
        spec, handler = entry

        value, addr, crossed = self.fetch_arg(spec.mode, read=spec.reads_operand)
        # Opcode and operand bytes already contributed one cycle each.
        remaining = spec.cycles - (self.cycles - start_cycles)
        if crossed and spec.page_cross_read:
            remaining += 1
        handler(self, value, addr)
        self.cycles += remaining

        for _ in range((self.cycles - start_cycles) * 3):
            self.bus.tia.tick()
