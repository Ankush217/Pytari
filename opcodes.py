"""Instruction semantics for CPU6507, independent of addressing modes."""

from instruction_set import C, D, IFLAG, N, V, Z


class Opcodes:
    def lda(self, cpu, value, addr):
        cpu.A = cpu.nz(value)

    def ldx(self, cpu, value, addr):
        cpu.X = cpu.nz(value)

    def ldy(self, cpu, value, addr):
        cpu.Y = cpu.nz(value)

    def sta(self, cpu, value, addr):
        cpu.bus.write(addr, cpu.A)

    def stx(self, cpu, value, addr):
        cpu.bus.write(addr, cpu.X)

    def sty(self, cpu, value, addr):
        cpu.bus.write(addr, cpu.Y)

    def and_(self, cpu, value, addr):
        cpu.A = cpu.nz(cpu.A & value)

    def ora(self, cpu, value, addr):
        cpu.A = cpu.nz(cpu.A | value)

    def eor(self, cpu, value, addr):
        cpu.A = cpu.nz(cpu.A ^ value)

    def adc(self, cpu, value, addr):
        a = cpu.A
        carry = int(bool(cpu.P & C))
        result = a + value + carry
        if cpu.P & D:
            if (a & 0x0F) + (value & 0x0F) + carry > 9:
                result += 6
            carry_out = result > 0x99
            if carry_out:
                result += 0x60
        else:
            carry_out = result > 0xFF
        cpu.set_flag(C, carry_out)
        cpu.set_flag(V, ~(a ^ value) & (a ^ result) & N)
        cpu.A = cpu.nz(result)

    def sbc(self, cpu, value, addr):
        a = cpu.A
        borrow = int(not (cpu.P & C))
        result = a - value - borrow
        if cpu.P & D:
            if (a & 0x0F) - (value & 0x0F) - borrow < 0:
                result -= 6
            carry_out = result >= 0
            if not carry_out:
                result -= 0x60
        else:
            carry_out = result >= 0
        cpu.set_flag(C, carry_out)
        cpu.set_flag(V, (a ^ value) & (a ^ result) & N)
        cpu.A = cpu.nz(result)

    @staticmethod
    def _compare(cpu, register, value):
        result = register - value
        cpu.set_flag(C, result >= 0)
        cpu.nz(result)

    def cmp(self, cpu, value, addr):
        self._compare(cpu, cpu.A, value)

    def cpx(self, cpu, value, addr):
        self._compare(cpu, cpu.X, value)

    def cpy(self, cpu, value, addr):
        self._compare(cpu, cpu.Y, value)

    def bit(self, cpu, value, addr):
        cpu.set_flag(Z, (cpu.A & value) == 0)
        cpu.set_flag(V, value & V)
        cpu.set_flag(N, value & N)

    @staticmethod
    def _write_result(cpu, addr, value):
        value = cpu.nz(value)
        if addr is None:
            cpu.A = value
        else:
            cpu.bus.write(addr, value)

    def asl(self, cpu, value, addr):
        cpu.set_flag(C, value & 0x80)
        self._write_result(cpu, addr, value << 1)

    def lsr(self, cpu, value, addr):
        cpu.set_flag(C, value & 1)
        self._write_result(cpu, addr, value >> 1)

    def rol(self, cpu, value, addr):
        carry = cpu.P & C
        cpu.set_flag(C, value & 0x80)
        self._write_result(cpu, addr, (value << 1) | carry)

    def ror(self, cpu, value, addr):
        carry = cpu.P & C
        cpu.set_flag(C, value & 1)
        self._write_result(cpu, addr, (value >> 1) | (carry << 7))

    def inc(self, cpu, value, addr):
        self._write_result(cpu, addr, value + 1)

    def dec(self, cpu, value, addr):
        self._write_result(cpu, addr, value - 1)

    def inx(self, cpu, value, addr):
        cpu.X = cpu.nz(cpu.X + 1)

    def iny(self, cpu, value, addr):
        cpu.Y = cpu.nz(cpu.Y + 1)

    def dex(self, cpu, value, addr):
        cpu.X = cpu.nz(cpu.X - 1)

    def dey(self, cpu, value, addr):
        cpu.Y = cpu.nz(cpu.Y - 1)

    def tax(self, cpu, value, addr):
        cpu.X = cpu.nz(cpu.A)

    def tay(self, cpu, value, addr):
        cpu.Y = cpu.nz(cpu.A)

    def txa(self, cpu, value, addr):
        cpu.A = cpu.nz(cpu.X)

    def tya(self, cpu, value, addr):
        cpu.A = cpu.nz(cpu.Y)

    def tsx(self, cpu, value, addr):
        cpu.X = cpu.nz(cpu.SP)

    def txs(self, cpu, value, addr):
        cpu.SP = cpu.X

    def pha(self, cpu, value, addr):
        cpu.push_byte(cpu.A)

    def pla(self, cpu, value, addr):
        cpu.A = cpu.nz(cpu.pop_byte())

    def php(self, cpu, value, addr):
        cpu.push_byte(cpu.P | 0x30)

    def plp(self, cpu, value, addr):
        cpu.P = cpu.pop_byte() | 0x30

    @staticmethod
    def _branch(cpu, addr, take):
        if take:
            cpu.cycles += 1 + ((cpu.PC & 0xFF00) != (addr & 0xFF00))
            cpu.PC = addr

    def bpl(self, cpu, value, addr):
        self._branch(cpu, addr, not (cpu.P & N))

    def bmi(self, cpu, value, addr):
        self._branch(cpu, addr, cpu.P & N)

    def bvc(self, cpu, value, addr):
        self._branch(cpu, addr, not (cpu.P & V))

    def bvs(self, cpu, value, addr):
        self._branch(cpu, addr, cpu.P & V)

    def bcc(self, cpu, value, addr):
        self._branch(cpu, addr, not (cpu.P & C))

    def bcs(self, cpu, value, addr):
        self._branch(cpu, addr, cpu.P & C)

    def bne(self, cpu, value, addr):
        self._branch(cpu, addr, not (cpu.P & Z))

    def beq(self, cpu, value, addr):
        self._branch(cpu, addr, cpu.P & Z)

    def jmp(self, cpu, value, addr):
        cpu.PC = addr

    def jsr(self, cpu, value, addr):
        ret = (cpu.PC - 1) & 0xFFFF
        cpu.push_byte(ret >> 8)
        cpu.push_byte(ret)
        cpu.PC = addr

    @staticmethod
    def _pop_pc(cpu):
        lo = cpu.pop_byte()
        return lo | (cpu.pop_byte() << 8)

    def rts(self, cpu, value, addr):
        cpu.PC = (self._pop_pc(cpu) + 1) & 0xFFFF

    def rti(self, cpu, value, addr):
        self.plp(cpu, value, addr)
        cpu.PC = self._pop_pc(cpu)

    def brk(self, cpu, value, addr):
        ret = (cpu.PC + 1) & 0xFFFF
        cpu.push_byte(ret >> 8)
        cpu.push_byte(ret)
        self.php(cpu, value, addr)
        cpu.set_flag(IFLAG, True)
        cpu.PC = cpu.read_word(0xFFFE, 0xFFFF)

    def clc(self, cpu, value, addr):
        cpu.set_flag(C, False)

    def sec(self, cpu, value, addr):
        cpu.set_flag(C, True)

    def cli(self, cpu, value, addr):
        cpu.set_flag(IFLAG, False)

    def sei(self, cpu, value, addr):
        cpu.set_flag(IFLAG, True)

    def clv(self, cpu, value, addr):
        cpu.set_flag(V, False)

    def cld(self, cpu, value, addr):
        cpu.set_flag(D, False)

    def sed(self, cpu, value, addr):
        cpu.set_flag(D, True)

    def nop(self, cpu, value, addr):
        pass

    def kil(self, cpu, value, addr):
        cpu.halted = True

    def isc(self, cpu, value, addr):
        value = (value + 1) & 0xFF
        cpu.bus.write(addr, value)
        self.sbc(cpu, value, addr)

    def dcp(self, cpu, value, addr):
        value = (value - 1) & 0xFF
        cpu.bus.write(addr, value)
        self._compare(cpu, cpu.A, value)
