# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

OP_NOP = 0x0
OP_NST = 0x1
OP_LD  = 0x2
OP_ST  = 0x3
OP_LDI = 0x4
OP_ADD = 0x5
OP_SUB = 0x6
OP_XOR = 0x7
OP_OR  = 0x8
OP_AND = 0x9
OP_NOT = 0xA
OP_SHL = 0xB
OP_SHR = 0xC
OP_JZ  = 0xD
OP_JNZ = 0xE
OP_EXT = 0xF

OP_NST_MOV = 0x0
OP_NST_CMP = 0x1
OP_NST_KIL = 0x2

EXT_KIL    = 0x0
EXT_PUSH   = 0x1
EXT_POP    = 0x2
EXT_GREAD  = 0x3
EXT_GWRITE = 0x4

SPI_NOP       = 0x00
SPI_WRITE     = 0x01
SPI_READ      = 0x02
SPI_EXEC      = 0x03
SPI_EXEC_ADDR = 0x04
SPI_HALT      = 0x05

PIN_CS_N = 1 << 0
PIN_SCK  = 1 << 1
PIN_MOSI = 1 << 2
PIN_MISO = 1 << 0

SPI_HALF_CLKS = 8


def asm_inst(op, rd=0, opt1=0, opt2=0):
    b0 = ((op & 0xF) << 4) | (rd & 0x7)
    b1 = ((opt1 & 0xF) << 4) | (opt2 & 0xF)
    return [b0, b1]


def asm_nop():
    return asm_inst(OP_NOP)


def asm_ld(rd, r_addr):
    return asm_inst(OP_LD, rd=rd, opt1=r_addr)


def asm_st(r_val, r_addr):
    return asm_inst(OP_ST, opt1=r_val, opt2=r_addr)


def asm_ldi(rd, imm):
    return [((OP_LDI & 0xF) << 4) | (rd & 0x7), imm & 0xFF]


def asm_add(rd, r1, r2):
    return asm_inst(OP_ADD, rd=rd, opt1=r1, opt2=r2)


def asm_sub(rd, r1, r2):
    return asm_inst(OP_SUB, rd=rd, opt1=r1, opt2=r2)


def asm_xor(rd, r1, r2):
    return asm_inst(OP_XOR, rd=rd, opt1=r1, opt2=r2)


def asm_or(rd, r1, r2):
    return asm_inst(OP_OR, rd=rd, opt1=r1, opt2=r2)


def asm_and(rd, r1, r2):
    return asm_inst(OP_AND, rd=rd, opt1=r1, opt2=r2)


def asm_not(rd, r1):
    return asm_inst(OP_NOT, rd=rd, opt1=r1)


def asm_shl(rd, r1):
    return asm_inst(OP_SHL, rd=rd, opt1=r1)


def asm_shr(rd, r1):
    return asm_inst(OP_SHR, rd=rd, opt1=r1)


def asm_jz(addr):
    return [(OP_JZ << 4), addr & 0xFF]


def asm_jnz(addr):
    return [(OP_JNZ << 4), addr & 0xFF]


def asm_kil():
    return asm_inst(OP_EXT, opt1=EXT_KIL)


def asm_push(rs):
    return asm_inst(OP_EXT, rd=rs, opt1=EXT_PUSH)


def asm_pop(rd):
    return asm_inst(OP_EXT, rd=rd, opt1=EXT_POP)


def asm_gread(rd, port):
    return asm_inst(OP_EXT, rd=rd, opt1=EXT_GREAD, opt2=port)


def asm_gwrite(rs, port):
    return asm_inst(OP_EXT, rd=rs, opt1=EXT_GWRITE, opt2=port)


def encode_program(instructions):
    prog = []
    for ins in instructions:
        prog.extend(ins)
    return prog

def make_clock(clk, period=20, unit="ns"):
    try:
        return Clock(clk, period, unit=unit)
    except TypeError:
        return Clock(clk, period, units=unit)


async def reset_dut(dut):
    """Helper routine to apply and release reset."""
    clock = make_clock(dut.clk, 20, "ns")
    cocotb.start_soon(clock.start())

    ## Configure initial signal states
    dut.ena.value = 1
    dut.ui_in.value = PIN_CS_N 
    dut.uio_in.value = 0x00
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


def _drive_spi(dut, cs_n, sck, mosi, ui_upper=0):
    val = (ui_upper & 0xF8) | (PIN_CS_N if cs_n else 0) | (PIN_SCK if sck else 0) | (PIN_MOSI if mosi else 0)
    dut.ui_in.value = val


async def spi_cs_low(dut):
    _drive_spi(dut, cs_n=0, sck=0, mosi=0)
    await ClockCycles(dut.clk, 4)


async def spi_cs_high(dut, ui_upper=0):
    _drive_spi(dut, cs_n=1, sck=0, mosi=0, ui_upper=ui_upper)
    await ClockCycles(dut.clk, 4)


async def spi_transfer_byte(dut, tx_byte):
    """Transfer one byte MSB-first over SPI Mode 0 while CS_n is low."""
    rx_byte = 0
    for bit in range(7, -1, -1):
        mosi_bit = (tx_byte >> bit) & 1
        _drive_spi(dut, cs_n=0, sck=0, mosi=mosi_bit)
        await ClockCycles(dut.clk, SPI_HALF_CLKS)

        _drive_spi(dut, cs_n=0, sck=1, mosi=mosi_bit)
        await ClockCycles(dut.clk, SPI_HALF_CLKS)
        miso_bit = int(dut.uo_out.value) & PIN_MISO
        rx_byte = (rx_byte << 1) | miso_bit

    _drive_spi(dut, cs_n=0, sck=0, mosi=0)
    await ClockCycles(dut.clk, SPI_HALF_CLKS)
    return rx_byte


async def spi_write(dut, start_addr, data):
    """Write sequential bytes to SRAM starting at start_addr over SPI."""
    await spi_cs_low(dut)
    await spi_transfer_byte(dut, SPI_WRITE)
    await spi_transfer_byte(dut, start_addr & 0xFF)
    for b in data:
        await spi_transfer_byte(dut, b & 0xFF)
    await spi_cs_high(dut)


async def spi_read(dut, start_addr, length):
    """Read sequential bytes from SRAM starting at start_addr over SPI."""
    await spi_cs_low(dut)
    await spi_transfer_byte(dut, SPI_READ)
    await spi_transfer_byte(dut, start_addr & 0xFF)
    result = []
    for _ in range(length):
        result.append(await spi_transfer_byte(dut, 0x00))
    await spi_cs_high(dut)
    return result


async def spi_exec(dut, ui_upper=0):
    """Issue SPI_EXEC and release CS_n to begin execution."""
    await spi_cs_low(dut)
    await spi_transfer_byte(dut, SPI_EXEC)
    await spi_cs_high(dut, ui_upper=ui_upper)


async def spi_exec_addr(dut, addr, ui_upper=0):
    """Issue SPI_EXEC_ADDR and release CS_n to begin execution from address."""
    await spi_cs_low(dut)
    await spi_transfer_byte(dut, SPI_EXEC_ADDR)
    await spi_transfer_byte(dut, addr & 0xFF)
    await spi_cs_high(dut, ui_upper=ui_upper)


async def spi_halt(dut):
    """Issue SPI_HALT command over SPI."""
    await spi_cs_low(dut)
    await spi_transfer_byte(dut, SPI_HALT)
    await spi_cs_high(dut)


@cocotb.test()
async def test_spi_sram_rw(dut):
    """Verify SPI write and burst read across SRAM, including address wrap-around."""
    dut._log.info("Running Test: SPI SRAM Read/Write Verification")

    ## Reset the device under test
    await reset_dut(dut)

    assert int(dut.uo_out.value) == 0x00
    assert int(dut.uio_out.value) == 0x00
    assert int(dut.uio_oe.value) == 0x00

    ## Write and read test pattern
    pattern = [0x11, 0x22, 0x33, 0x44, 0xAA, 0x55, 0xDE, 0xAD]
    await spi_write(dut, 0x00, pattern)
    readback = await spi_read(dut, 0x00, len(pattern))
    assert readback == pattern, f"Expected {pattern}, got {readback}"

    ## Burst write/read wrapping across 0xFF -> 0x00
    wrap_pattern = [(i * 17 + 3) & 0xFF for i in range(16)]
    await spi_write(dut, 0xF8, wrap_pattern)
    readback_wrap = await spi_read(dut, 0xF8, len(wrap_pattern))
    assert readback_wrap == wrap_pattern, f"Wrap mismatch: {readback_wrap} != {wrap_pattern}"

    dut._log.info("SPI SRAM Read/Write verified successfully.")


@cocotb.test()
async def test_alu_and_gpio(dut):
    """Verify LDI, ALU ops, ST, GREAD, GWRITE, and EXT_KIL."""
    dut._log.info("Running Test: ALU and GPIO Operations")

    ## Reset the device under test
    await reset_dut(dut)

    ui_test_val = 0xA5
    uio_test_val = 0x5A
    dut.uio_in.value = uio_test_val

    ## Program instructions:
    ## Load immediate values, perform arithmetic/logic, store to memory, test GPIO
    prog = encode_program([
        asm_ldi(0, 0x15),       ## R0 = 0x15
        asm_ldi(1, 0x07),       ## R1 = 0x07
        asm_add(2, 0, 1),       ## R2 = 0x1C
        asm_sub(3, 0, 1),       ## R3 = 0x0E
        asm_xor(4, 0, 1),       ## R4 = 0x12
        asm_or(5, 0, 1),        ## R5 = 0x17
        asm_and(6, 0, 1),       ## R6 = 0x05
        asm_not(7, 1),          ## R7 = 0xF8

        asm_ldi(0, 0x80),       ## R0 = base addr 0x80
        asm_st(2, 0),           ## mem[0x80] = 0x1C
        asm_ldi(1, 0x01),       ## R1 = 1
        asm_add(0, 0, 1),
        asm_st(3, 0),           ## mem[0x81] = 0x0E
        asm_add(0, 0, 1),
        asm_st(4, 0),           ## mem[0x82] = 0x12
        asm_add(0, 0, 1),
        asm_st(5, 0),           ## mem[0x83] = 0x17
        asm_add(0, 0, 1),
        asm_st(6, 0),           ## mem[0x84] = 0x05
        asm_add(0, 0, 1),
        asm_st(7, 0),           ## mem[0x85] = 0xF8

        asm_shl(2, 2),          ## R2 = 0x38
        asm_shr(3, 3),          ## R3 = 0x07
        asm_add(0, 0, 1),
        asm_st(2, 0),           ## mem[0x86] = 0x38
        asm_add(0, 0, 1),
        asm_st(3, 0),           ## mem[0x87] = 0x07

        asm_gread(4, 0),        ## R4 = ui_in (0xA5)
        asm_gread(5, 1),        ## R5 = uio_in (0x5A)
        asm_add(0, 0, 1),
        asm_st(4, 0),           ## mem[0x88] = 0xA5
        asm_add(0, 0, 1),
        asm_st(5, 0),           ## mem[0x89] = 0x5A

        asm_ldi(6, 0xFF),
        asm_gwrite(6, 3),       ## uio_oe = 0xFF
        asm_gwrite(5, 1),       ## uio_out = 0x5A
        asm_gwrite(4, 2),       ## uo_out = 0xA5
        asm_kil(),
    ])

    await spi_write(dut, 0x00, prog)
    await spi_exec(dut, ui_upper=ui_test_val)
    await ClockCycles(dut.clk, 500)

    assert int(dut.uio_oe.value) == 0xFF, f"uio_oe expected 0xFF, got {int(dut.uio_oe.value):#x}"
    assert int(dut.uio_out.value) == uio_test_val, f"uio_out expected {uio_test_val:#x}, got {int(dut.uio_out.value):#x}"
    assert int(dut.uo_out.value) == ui_test_val, f"uo_out expected {ui_test_val:#x}, got {int(dut.uo_out.value):#x}"

    expected_mem = [0x1C, 0x0E, 0x12, 0x17, 0x05, 0xF8, 0x38, 0x07, ui_test_val, uio_test_val]
    actual_mem = await spi_read(dut, 0x80, len(expected_mem))
    assert actual_mem == expected_mem, f"SRAM mismatch: got {[hex(x) for x in actual_mem]}"
    dut._log.info("ALU and GPIO operations verified successfully.")


@cocotb.test()
async def test_branching_and_loop(dut):
    """Verify JNZ and JZ conditional jumps by computing sum(1..5) = 15."""
    dut._log.info("Running Test: Branching and Loop Operation")

    await reset_dut(dut)

    ## Program instructions:
    ## Compute sum from 1 to 5 using a conditional loop
    prog = encode_program([
        asm_ldi(0, 0x00),       ## 0x00: R0 = sum = 0
        asm_ldi(1, 0x05),       ## 0x02: R1 = counter = 5
        asm_ldi(2, 0x01),       ## 0x04: R2 = 1
        ## loop @ 0x06:
        asm_add(0, 0, 1),       ## 0x06: sum += counter
        asm_sub(1, 1, 2),       ## 0x08: counter -= 1 (sets Z when 0)
        asm_jnz(0x06),          ## 0x0A: loop while counter != 0
        asm_jz(0x10),           ## 0x0C: Z=1 -> skip next instruction
        asm_ldi(0, 0xEE),       ## 0x0E: poison (must be skipped)
        ## done @ 0x10:
        asm_gwrite(0, 2),       ## 0x10: uo_out = 15 (0x0F)
        asm_ldi(3, 0x40),       ## 0x12: R3 = 0x40
        asm_st(0, 3),           ## 0x14: mem[0x40] = 0x0F
        asm_kil(),              ## 0x16: halt
    ])

    await spi_write(dut, 0x00, prog)
    await spi_exec(dut)
    await ClockCycles(dut.clk, 400)

    assert int(dut.uo_out.value) == 0x0F, f"Expected 0x0F, got {int(dut.uo_out.value):#x}"
    mem_val = await spi_read(dut, 0x40, 1)
    assert mem_val == [0x0F], f"Expected [0x0F], got {mem_val}"
    dut._log.info("Branching and loop verified successfully.")


@cocotb.test()
async def test_ld_stack_and_exec_addr(dut):
    """Verify LD, PUSH, POP, and SPI_EXEC_ADDR from a non-zero address."""
    dut._log.info("Running Test: LD, Stack PUSH/POP, and EXEC_ADDR")

    ## Reset the device under test
    await reset_dut(dut)

    await spi_write(dut, 0x50, [0x42, 0x99])

    ## Program instructions:
    ## Test load from memory, stack operations, and custom execution address
    prog = encode_program([
        asm_ldi(0, 0x50),
        asm_ld(1, 0),           ## R1 = mem[0x50] = 0x42
        asm_ldi(0, 0x51),
        asm_ld(2, 0),           ## R2 = mem[0x51] = 0x99
        asm_push(1),            ## mem[0xFF] = 0x42, sp = 0xFE
        asm_push(2),            ## mem[0xFE] = 0x99, sp = 0xFD
        asm_pop(3),             ## R3 = 0x99
        asm_pop(4),             ## R4 = 0x42
        asm_ldi(0, 0x60),
        asm_st(3, 0),           ## mem[0x60] = 0x99
        asm_ldi(0, 0x61),
        asm_st(4, 0),           ## mem[0x61] = 0x42
        asm_gwrite(3, 2),       ## uo_out = 0x99
        asm_kil(),
    ])

    await spi_write(dut, 0x20, prog)
    await spi_exec_addr(dut, 0x20)
    await ClockCycles(dut.clk, 400)

    assert int(dut.uo_out.value) == 0x99, f"Expected 0x99, got {int(dut.uo_out.value):#x}"
    popped = await spi_read(dut, 0x60, 2)
    assert popped == [0x99, 0x42], f"Expected [0x99, 0x42], got {popped}"
    stack_mem = await spi_read(dut, 0xFE, 2)
    assert stack_mem == [0x99, 0x42], f"Stack memory mismatch: {stack_mem}"
    dut._log.info("LD, stack, and EXEC_ADDR verified successfully.")


@cocotb.test()
async def test_spi_halt(dut):
    """Verify SPI_HALT stops a running loop cleanly."""
    dut._log.info("Running Test: SPI Halt Operation")

    ## Reset the device under test
    await reset_dut(dut)

    ## Program instructions:
    ## Infinite increment loop to test halt interruption
    prog = encode_program([
        asm_ldi(0, 0x00),       ## 0x00: R0 = 0
        asm_ldi(1, 0x01),       ## 0x02: R1 = 1
        ## loop @ 0x04:
        asm_add(0, 0, 1),       ## 0x04: R0 += 1
        asm_gwrite(0, 2),       ## 0x06: uo_out = R0
        asm_sub(2, 2, 2),       ## 0x08: Z = 1
        asm_jz(0x04),           ## 0x0A: jump to 0x04
    ])

    await spi_write(dut, 0x00, prog)
    await spi_exec(dut)
    await ClockCycles(dut.clk, 120)

    ## Issue halt command and verify output freezes
    await spi_halt(dut)
    await ClockCycles(dut.clk, 20)
    val1 = int(dut.uo_out.value)
    await ClockCycles(dut.clk, 80)
    val2 = int(dut.uo_out.value)

    assert val1 != 0, "Expected counter loop to increment uo_out before halt"
    assert val1 == val2, f"CPU did not halt: uo_out changed from {val1:#x} to {val2:#x}"
    dut._log.info("SPI Halt verified successfully.")