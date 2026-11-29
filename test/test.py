@cocotb.test()
async def test_immediate_load_and_add(dut):
    """Test loading an immediate value into a register and performing an addition."""
    dut._log.info("Running Test: LDI and ADD Operation")

    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    ## Reset the device under test
    await reset_dut(dut)

    ## Wait for the SRAM internal startup delay to pass so memory is operational
    await ClockCycles(dut.clk, 330000)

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

    ## Reset the device under test
    await reset_dut(dut)

    ## Wait for the SRAM internal startup delay to pass so memory is operational
    await ClockCycles(dut.clk, 330000)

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