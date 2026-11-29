# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles


SPI_WRITE = 0x01
SPI_READ = 0x02
SPI_EXEC = 0x03
SPI_EXEC_ADDR = 0x04
SPI_HALT = 0x05

SCK_HALF_CYCLES = 6


def set_spi(dut, cs_n, sck, mosi):
    dut.ui_in.value = ((mosi & 1) << 2) | ((sck & 1) << 1) | (cs_n & 1)


async def wait_for_sram_ready(dut):
    """Wait for the GF180 SRAM macro model's internal initialization delay to complete (~3.3s simulation time)."""
    ## The SRAM macro prints its readiness message at ~3.33s. We wait for enough cycles to clear this.
    await ClockCycles(dut.clk, 340000)


async def reset_dut(dut):
    """Helper routine to apply and release reset."""
    dut.ena.value = 1
    set_spi(dut, 1, 0, 0)
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)


async def spi_transfer_byte(dut, tx_byte):
    """Transfer one byte MSB-first over SPI Mode 0 while CS_n is low."""
    rx_byte = 0
    for bit_idx in range(7, -1, -1):
        mosi_bit = (tx_byte >> bit_idx) & 1

        set_spi(dut, 0, 0, mosi_bit)
        await ClockCycles(dut.clk, SCK_HALF_CYCLES)
        miso_bit = int(dut.uo_out.value) & 1
        rx_byte = (rx_byte << 1) | miso_bit

        set_spi(dut, 0, 1, mosi_bit)
        await ClockCycles(dut.clk, SCK_HALF_CYCLES)

    set_spi(dut, 0, 0, 0)
    await ClockCycles(dut.clk, SCK_HALF_CYCLES)
    return rx_byte


async def spi_write_bytes(dut, start_addr, data_bytes):
    """Write sequential bytes to SRAM starting at start_addr over SPI."""
    set_spi(dut, 0, 0, 0)
    await ClockCycles(dut.clk, 4)

    await spi_transfer_byte(dut, SPI_WRITE)
    await spi_transfer_byte(dut, start_addr & 0xFF)
    for b in data_bytes:
        await spi_transfer_byte(dut, b & 0xFF)

    await ClockCycles(dut.clk, 4)
    set_spi(dut, 1, 0, 0)
    await ClockCycles(dut.clk, 4)


async def spi_write_program(dut, instructions, start_addr=0x00):
    """Pack 16-bit instructions as two 8-bit SRAM writes and program over SPI."""
    byte_stream = []
    for instr in instructions:
        byte_stream.append((instr >> 8) & 0xFF)
        byte_stream.append(instr & 0xFF)
    await spi_write_bytes(dut, start_addr, byte_stream)


async def spi_read_bytes(dut, start_addr, count):
    """Read sequential bytes from SRAM starting at start_addr over SPI."""
    set_spi(dut, 0, 0, 0)
    await ClockCycles(dut.clk, 4)

    await spi_transfer_byte(dut, SPI_READ)
    await spi_transfer_byte(dut, start_addr & 0xFF)

    result = []
    for _ in range(count):
        result.append(await spi_transfer_byte(dut, 0x00))

    await ClockCycles(dut.clk, 4)
    set_spi(dut, 1, 0, 0)
    await ClockCycles(dut.clk, 4)
    return result


async def spi_exec(dut, start_addr=None):
    """Issue SPI_EXEC or SPI_EXEC_ADDR and release CS_n to begin execution."""
    set_spi(dut, 0, 0, 0)
    await ClockCycles(dut.clk, 4)

    if start_addr is None:
        await spi_transfer_byte(dut, SPI_EXEC)
    else:
        await spi_transfer_byte(dut, SPI_EXEC_ADDR)
        await spi_transfer_byte(dut, start_addr & 0xFF)

    await ClockCycles(dut.clk, 4)
    set_spi(dut, 1, 0, 0)
    await ClockCycles(dut.clk, 4)


@cocotb.test()
async def test_reset_state(dut):
    """Test that the CPU initializes correctly upon reset release."""
    dut._log.info("Running Test: Reset State Verification")

    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    ## Wait for SRAM model initialization
    await wait_for_sram_ready(dut)

    ## Apply reset sequence
    await reset_dut(dut)

    ## Verify output is zero after reset
    assert int(dut.uo_out.value) == 0, f"Expected uo_out to be 0 after reset, got {dut.uo_out.value}"
    dut._log.info("Reset state verified successfully.")


@cocotb.test()
async def test_immediate_load_and_add(dut):
    """Test loading an immediate value into a register and performing an addition."""
    dut._log.info("Running Test: LDI and ADD Operation")

    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    ## Wait for SRAM model initialization before starting tests
    await wait_for_sram_ready(dut)

    ## Reset the device under test
    await reset_dut(dut)

    ## Program instructions:
    ## LDI R0, 0x0A
    ## LDI R1, 0x05
    ## ADD R2, R0, R1
    ## NOP
    ## EXT_GWRITE R2 -> port 2 (uo_out)
    ## EXT_KIL
    program = [
        0x400A,
        0x4105,
        0x5201,
        0x0000,
        0xF242,
        0xF000,
    ]

    ## Write 16-bit instructions to SRAM over SPI (two bytes per instruction)
    await spi_write_program(dut, program, start_addr=0x00)

    ## Verify SRAM contents over MISO before executing
    expected_bytes = []
    for instr in program:
        expected_bytes.extend([(instr >> 8) & 0xFF, instr & 0xFF])
    readback = await spi_read_bytes(dut, 0x00, len(expected_bytes))
    assert readback == expected_bytes, f"SRAM readback mismatch: expected {expected_bytes}, got {readback}"

    ## Pass execute opcode to run from address 0x00
    await spi_exec(dut)

    ## Wait for all instructions to fetch and execute from SRAM
    await ClockCycles(dut.clk, 300)

    dut._log.info(f"Arithmetic Result on uo_out: {int(dut.uo_out.value)}")

    ## Expecting 10 + 5 = 15 (0x0F)
    assert int(dut.uo_out.value) == 15, f"Expected 15, got {int(dut.uo_out.value)}"
    dut._log.info("Arithmetic instruction verified successfully.")


@cocotb.test()
async def test_stack_push_pop(dut):
    """Test pushing and popping register values using the SRAM stack."""
    dut._log.info("Running Test: Stack PUSH and POP Operation")

    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    ## Wait for SRAM model initialization before starting tests
    await wait_for_sram_ready(dut)

    ## Reset the device under test
    await reset_dut(dut)

    ## Program instructions:
    ## LDI R0, 0x42
    ## EXT_PUSH R0
    ## LDI R0, 0x00
    ## EXT_POP R1
    ## EXT_GWRITE R1 -> port 2 (uo_out)
    ## EXT_KIL
    program = [
        0x4042,
        0xF010,
        0x4000,
        0xF120,
        0xF142,
        0xF000,
    ]

    ## Write program to SRAM and execute from start
    await spi_write_program(dut, program, start_addr=0x00)
    await spi_exec(dut)

    ## Wait for stack push/pop program to complete
    await ClockCycles(dut.clk, 350)

    dut._log.info(f"Stack Result on uo_out: {int(dut.uo_out.value)}")

    ## Expecting popped value 0x42 (66)
    assert int(dut.uo_out.value) == 0x42, f"Expected 0x42, got {int(dut.uo_out.value)}"
    dut._log.info("Stack PUSH and POP verified successfully.")