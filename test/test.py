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
async def test_cpu_suite(dut):
    """Run all CPU verification tests in a single continuous session."""
    dut._log.info("Running Test Suite: Reset, Arithmetic, and Stack Operations")

    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    ## Wait once for the GF180 SRAM macro model's internal initialization delay to complete
    dut._log.info("Waiting for SRAM model initialization...")
    await ClockCycles(dut.clk, 340000)

    ## 1. Test Reset State
    dut._log.info("Running Test: Reset State Verification")
    await reset_dut(dut)
    assert int(dut.uo_out.value) == 0, f"Expected uo_out to be 0 after reset, got {dut.uo_out.value}"
    dut._log.info("Reset state verified successfully.")

    ## 2. Test LDI and ADD Operation
    dut._log.info("Running Test: LDI and ADD Operation")
    await reset_dut(dut)

    program_add = [
        0x400A,
        0x4105,
        0x5201,
        0x0000,
        0xF242,
        0xF000,
    ]

    await spi_write_program(dut, program_add, start_addr=0x00)

    expected_bytes = []
    for instr in program_add:
        expected_bytes.extend([(instr >> 8) & 0xFF, instr & 0xFF])
    readback = await spi_read_bytes(dut, 0x00, len(expected_bytes))
    assert readback == expected_bytes, f"SRAM readback mismatch: expected {expected_bytes}, got {readback}"

    await spi_exec(dut)
    await ClockCycles(dut.clk, 300)

    dut._log.info(f"Arithmetic Result on uo_out: {int(dut.uo_out.value)}")
    assert int(dut.uo_out.value) == 15, f"Expected 15, got {int(dut.uo_out.value)}"
    dut._log.info("Arithmetic instruction verified successfully.")

    ## 3. Test Stack PUSH and POP Operation
    dut._log.info("Running Test: Stack PUSH and POP Operation")
    await reset_dut(dut)

    program_stack = [
        0x4042,
        0xF010,
        0x4000,
        0xF120,
        0xF142,
        0xF000,
    ]

    await spi_write_program(dut, program_stack, start_addr=0x00)
    await spi_exec(dut)
    await ClockCycles(dut.clk, 350)

    dut._log.info(f"Stack Result on uo_out: {int(dut.uo_out.value)}")
    assert int(dut.uo_out.value) == 0x42, f"Expected 0x42, got {int(dut.uo_out.value)}"
    dut._log.info("Stack PUSH and POP verified successfully.")