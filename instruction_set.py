"""Opcode bytes, addressing modes and base cycles shared by both CPU paths."""

from enum import Enum, auto
from typing import NamedTuple

C, Z, IFLAG, D, V, N = 1, 2, 4, 8, 64, 128


class AddrMode(Enum):
    IMP = auto()   # Implied
    ACC = auto()   # Accumulator
    IMM = auto()   # Immediate
    REL = auto()   # PC-relative branch
    ZP = auto()    # Zero page
    ZPX = auto()
    ZPY = auto()
    ABS = auto()   # Absolute
    ABSX = auto()
    ABSY = auto()
    INDX = auto()  # (zp,X)
    INDY = auto()  # (zp),Y
    IND = auto()   # (abs), JMP only


READ_OPS = frozenset({
    "LDA", "LDX", "LDY", "ADC", "SBC", "AND", "ORA", "EOR",
    "CMP", "CPX", "CPY", "BIT",
})
RMW_OPS = frozenset({"ASL", "LSR", "ROL", "ROR", "INC", "DEC"})
OPERAND_READS = READ_OPS | RMW_OPS | {"ISC", "DCP"}
INDEXED_PAGE_MODES = frozenset({AddrMode.ABSX, AddrMode.ABSY, AddrMode.INDY})


class Instruction(NamedTuple):
    opcode: int
    mnemonic: str
    mode: AddrMode
    cycles: int
    unofficial: bool = False

    @property
    def reads_operand(self):
        return self.mnemonic in OPERAND_READS

    @property
    def page_cross_read(self):
        return self.mnemonic in READ_OPS and self.mode in INDEXED_PAGE_MODES


M = AddrMode

# Base cycles exclude any taken-branch or indexed-read penalties.
INSTRUCTIONS = (
    Instruction(0x00, "BRK", M.IMP, 7),
    Instruction(0x01, "ORA", M.INDX, 6),
    Instruction(0x05, "ORA", M.ZP, 3),
    Instruction(0x06, "ASL", M.ZP, 5),
    Instruction(0x08, "PHP", M.IMP, 3),
    Instruction(0x09, "ORA", M.IMM, 2),
    Instruction(0x0A, "ASL", M.ACC, 2),
    Instruction(0x0D, "ORA", M.ABS, 4),
    Instruction(0x0E, "ASL", M.ABS, 6),
    Instruction(0x10, "BPL", M.REL, 2),
    Instruction(0x11, "ORA", M.INDY, 5),
    Instruction(0x15, "ORA", M.ZPX, 4),
    Instruction(0x16, "ASL", M.ZPX, 6),
    Instruction(0x18, "CLC", M.IMP, 2),
    Instruction(0x19, "ORA", M.ABSY, 4),
    Instruction(0x1D, "ORA", M.ABSX, 4),
    Instruction(0x1E, "ASL", M.ABSX, 7),
    Instruction(0x20, "JSR", M.ABS, 6),
    Instruction(0x21, "AND", M.INDX, 6),
    Instruction(0x24, "BIT", M.ZP, 3),
    Instruction(0x25, "AND", M.ZP, 3),
    Instruction(0x26, "ROL", M.ZP, 5),
    Instruction(0x28, "PLP", M.IMP, 4),
    Instruction(0x29, "AND", M.IMM, 2),
    Instruction(0x2A, "ROL", M.ACC, 2),
    Instruction(0x2C, "BIT", M.ABS, 4),
    Instruction(0x2D, "AND", M.ABS, 4),
    Instruction(0x2E, "ROL", M.ABS, 6),
    Instruction(0x30, "BMI", M.REL, 2),
    Instruction(0x31, "AND", M.INDY, 5),
    Instruction(0x35, "AND", M.ZPX, 4),
    Instruction(0x36, "ROL", M.ZPX, 6),
    Instruction(0x38, "SEC", M.IMP, 2),
    Instruction(0x39, "AND", M.ABSY, 4),
    Instruction(0x3D, "AND", M.ABSX, 4),
    Instruction(0x3E, "ROL", M.ABSX, 7),
    Instruction(0x40, "RTI", M.IMP, 6),
    Instruction(0x41, "EOR", M.INDX, 6),
    Instruction(0x45, "EOR", M.ZP, 3),
    Instruction(0x46, "LSR", M.ZP, 5),
    Instruction(0x48, "PHA", M.IMP, 3),
    Instruction(0x49, "EOR", M.IMM, 2),
    Instruction(0x4A, "LSR", M.ACC, 2),
    Instruction(0x4C, "JMP", M.ABS, 3),
    Instruction(0x4D, "EOR", M.ABS, 4),
    Instruction(0x4E, "LSR", M.ABS, 6),
    Instruction(0x50, "BVC", M.REL, 2),
    Instruction(0x51, "EOR", M.INDY, 5),
    Instruction(0x55, "EOR", M.ZPX, 4),
    Instruction(0x56, "LSR", M.ZPX, 6),
    Instruction(0x58, "CLI", M.IMP, 2),
    Instruction(0x59, "EOR", M.ABSY, 4),
    Instruction(0x5D, "EOR", M.ABSX, 4),
    Instruction(0x5E, "LSR", M.ABSX, 7),
    Instruction(0x60, "RTS", M.IMP, 6),
    Instruction(0x61, "ADC", M.INDX, 6),
    Instruction(0x62, "KIL", M.IMP, 2, unofficial=True),
    Instruction(0x65, "ADC", M.ZP, 3),
    Instruction(0x66, "ROR", M.ZP, 5),
    Instruction(0x68, "PLA", M.IMP, 4),
    Instruction(0x69, "ADC", M.IMM, 2),
    Instruction(0x6A, "ROR", M.ACC, 2),
    Instruction(0x6C, "JMP", M.IND, 5),
    Instruction(0x6D, "ADC", M.ABS, 4),
    Instruction(0x6E, "ROR", M.ABS, 6),
    Instruction(0x70, "BVS", M.REL, 2),
    Instruction(0x71, "ADC", M.INDY, 5),
    Instruction(0x75, "ADC", M.ZPX, 4),
    Instruction(0x76, "ROR", M.ZPX, 6),
    Instruction(0x78, "SEI", M.IMP, 2),
    Instruction(0x79, "ADC", M.ABSY, 4),
    Instruction(0x7D, "ADC", M.ABSX, 4),
    Instruction(0x7E, "ROR", M.ABSX, 7),
    Instruction(0x81, "STA", M.INDX, 6),
    Instruction(0x84, "STY", M.ZP, 3),
    Instruction(0x85, "STA", M.ZP, 3),
    Instruction(0x86, "STX", M.ZP, 3),
    Instruction(0x88, "DEY", M.IMP, 2),
    Instruction(0x8A, "TXA", M.IMP, 2),
    Instruction(0x8C, "STY", M.ABS, 4),
    Instruction(0x8D, "STA", M.ABS, 4),
    Instruction(0x8E, "STX", M.ABS, 4),
    Instruction(0x90, "BCC", M.REL, 2),
    Instruction(0x91, "STA", M.INDY, 6),
    Instruction(0x94, "STY", M.ZPX, 4),
    Instruction(0x95, "STA", M.ZPX, 4),
    Instruction(0x96, "STX", M.ZPY, 4),
    Instruction(0x98, "TYA", M.IMP, 2),
    Instruction(0x99, "STA", M.ABSY, 5),
    Instruction(0x9A, "TXS", M.IMP, 2),
    Instruction(0x9D, "STA", M.ABSX, 5),
    Instruction(0xA0, "LDY", M.IMM, 2),
    Instruction(0xA1, "LDA", M.INDX, 6),
    Instruction(0xA2, "LDX", M.IMM, 2),
    Instruction(0xA4, "LDY", M.ZP, 3),
    Instruction(0xA5, "LDA", M.ZP, 3),
    Instruction(0xA6, "LDX", M.ZP, 3),
    Instruction(0xA8, "TAY", M.IMP, 2),
    Instruction(0xA9, "LDA", M.IMM, 2),
    Instruction(0xAA, "TAX", M.IMP, 2),
    Instruction(0xAC, "LDY", M.ABS, 4),
    Instruction(0xAD, "LDA", M.ABS, 4),
    Instruction(0xAE, "LDX", M.ABS, 4),
    Instruction(0xB0, "BCS", M.REL, 2),
    Instruction(0xB1, "LDA", M.INDY, 5),
    Instruction(0xB4, "LDY", M.ZPX, 4),
    Instruction(0xB5, "LDA", M.ZPX, 4),
    Instruction(0xB6, "LDX", M.ZPY, 4),
    Instruction(0xB8, "CLV", M.IMP, 2),
    Instruction(0xB9, "LDA", M.ABSY, 4),
    Instruction(0xBA, "TSX", M.IMP, 2),
    Instruction(0xBC, "LDY", M.ABSX, 4),
    Instruction(0xBD, "LDA", M.ABSX, 4),
    Instruction(0xBE, "LDX", M.ABSY, 4),
    Instruction(0xC0, "CPY", M.IMM, 2),
    Instruction(0xC1, "CMP", M.INDX, 6),
    Instruction(0xC4, "CPY", M.ZP, 3),
    Instruction(0xC5, "CMP", M.ZP, 3),
    Instruction(0xC6, "DEC", M.ZP, 5),
    Instruction(0xC7, "DCP", M.ZP, 5, unofficial=True),
    Instruction(0xC8, "INY", M.IMP, 2),
    Instruction(0xC9, "CMP", M.IMM, 2),
    Instruction(0xCA, "DEX", M.IMP, 2),
    Instruction(0xCC, "CPY", M.ABS, 4),
    Instruction(0xCD, "CMP", M.ABS, 4),
    Instruction(0xCE, "DEC", M.ABS, 6),
    Instruction(0xD0, "BNE", M.REL, 2),
    Instruction(0xD1, "CMP", M.INDY, 5),
    Instruction(0xD5, "CMP", M.ZPX, 4),
    Instruction(0xD6, "DEC", M.ZPX, 6),
    Instruction(0xD8, "CLD", M.IMP, 2),
    Instruction(0xD9, "CMP", M.ABSY, 4),
    Instruction(0xDD, "CMP", M.ABSX, 4),
    Instruction(0xDE, "DEC", M.ABSX, 7),
    Instruction(0xE0, "CPX", M.IMM, 2),
    Instruction(0xE1, "SBC", M.INDX, 6),
    Instruction(0xE4, "CPX", M.ZP, 3),
    Instruction(0xE5, "SBC", M.ZP, 3),
    Instruction(0xE6, "INC", M.ZP, 5),
    Instruction(0xE8, "INX", M.IMP, 2),
    Instruction(0xE9, "SBC", M.IMM, 2),
    Instruction(0xEA, "NOP", M.IMP, 2),
    Instruction(0xEC, "CPX", M.ABS, 4),
    Instruction(0xED, "SBC", M.ABS, 4),
    Instruction(0xEE, "INC", M.ABS, 6),
    Instruction(0xF0, "BEQ", M.REL, 2),
    Instruction(0xF1, "SBC", M.INDY, 5),
    Instruction(0xF5, "SBC", M.ZPX, 4),
    Instruction(0xF6, "INC", M.ZPX, 6),
    Instruction(0xF8, "SED", M.IMP, 2),
    Instruction(0xF9, "SBC", M.ABSY, 4),
    Instruction(0xFC, "NOP", M.ABSX, 4, unofficial=True),
    Instruction(0xFD, "SBC", M.ABSX, 4),
    Instruction(0xFE, "INC", M.ABSX, 7),
    Instruction(0xFF, "ISC", M.ABSX, 7, unofficial=True),
)
