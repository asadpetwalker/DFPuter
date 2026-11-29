# DFPuter (Dufocklian Puter)

A 16-bit CPU with 16-bit wide instructions implemented in Verilog.

- **GDS Layout Viewer:** https://asadpetwalker.github.io/DFPuter/

---

## Introduction

Dufocklian Puter, or DFPuter, is a 16-bit CPU with 16-bit wide instructions. Computers and how they work have always fascinated me, and as I progressed through my education, the knowledge gap closed, from breadboards to PCBs and now this.

Initially, I didn’t think I would be working on a full-blown computer until late in undergrad, but it appears I’ve been proved wrong. Through HackClub ASIC, I had a reason to develop the DFPuter for my club, Stuy Computer Engineering Club (CEC).

I began working on this since the beginning of November, so I’ve had about a month to brush up on Verilog syntax, fully cement my knowledge of logic and computer architecture, and implement it properly.

---

## Specs

- **Architecture:** 16-bit CPU with 16-bit wide instructions
- **Programmer:** QSPI Programmer
- **Memory:** 2 KB / 256 bytes of RAM
- **Control:** 7-state Finite State Machine (FSM)

---

## Instruction Set Architecture (ISA)

Opcodes are parsed 4 bits apiece. The first 4 bits are the primary opcode, and the next 12 bits depend on the first 4. If it is an `NST` or `EXT` opcode, the next 4 bits determine which nested or extended opcode is defined. For the other opcodes, it is typically `R_destination` or `R_read`, followed by two pairs of 4 bits representing either 2 registers, 1 memory location, or an immediate value.

Conditional branching is managed by the `JZ` (Jump Zero) or `JNZ` (Jump Not Zero) opcodes, which check the zero flag updated by the most immediately run opcode and set the program counter back to the next 8 bits (`{opt1, opt2}`).

### Instruction Word Format

| Bits `[15:12]` | Bits `[11:8]` | Bits `[7:4]` | Bits `[3:0]` |
| :--- | :--- | :--- | :--- |
| `opcode` | `opt1` / `R_dest` / sub-opcode | `opt2` / `R_src1` / `imm[7:4]` | `opt3` / `R_src2` / `imm[3:0]` |

### Status Flags (`sflags[3:0]`)

| Bit | Flag | Condition |
| :--- | :--- | :--- |
| `sflags[0]` | **Z** (Zero) | `datout == 8'h00` |
| `sflags[1]` | **N** (Sign) | `datout[7]` |
| `sflags[2]` | **C** (Carry) | `alu_sum[8]`, `reg_val1[7]` on `SHL`, `reg_val1[0]` on `SHR` |
| `sflags[3]` | **V** (Overflow) | Signed overflow on `OP_ADD`, `OP_SUB`, `OP_NST_CMP` |

### Primary Opcodes (`[15:12]`)

| Hex | Mnemonic | Description |
| :--- | :--- | :--- |
| `4'h0` | `NOP` | No operation |
| `4'h1` | `OP_NST` | Nested opcode (uses `opt1` as sub-opcode) |
| `4'h2` | `OP_LD` | Load from memory (via `RETR_MRY`) |
| `4'h3` | `OP_ST` | Store `reg_val1` to memory (`mem_write = 1`) |
| `4'h4` | `OP_LDI` | Load 8-bit immediate `{opt1, opt2}` into register (`reg_write = 1`) |
| `4'h5` | `OP_ADD` | `reg_val1 + reg_val2` (`reg_write = 1`, updates Z/N/C/V) |
| `4'h6` | `OP_SUB` | `reg_val1 - reg_val2` (`reg_write = 1`, updates Z/N/C/V) |
| `4'h7` | `OP_XOR` | `reg_val1 ^ reg_val2` (`reg_write = 1`, updates Z/N) |
| `4'h8` | `OP_OR` | `reg_val1 \| reg_val2` (`reg_write = 1`, updates Z/N) |
| `4'h9` | `OP_AND` | `reg_val1 & reg_val2` (`reg_write = 1`, updates Z/N) |
| `4'hA` | `OP_NOT` | `~reg_val1` (`reg_write = 1`, updates Z/N) |
| `4'hB` | `OP_SHL` | `reg_val1 << 1`, `C = reg_val1[7]` (`reg_write = 1`, updates Z/N/C) |
| `4'hC` | `OP_SHR` | `reg_val1 >> 1`, `C = reg_val1[0]` (`reg_write = 1`, updates Z/N/C) |
| `4'hD` | `OP_JZ` | Jump to `{opt1, opt2}` if `curr_sflags[0]` is set |
| `4'hE` | `OP_JNZ` | Jump to `{opt1, opt2}` if `curr_sflags[0]` is clear |
| `4'hF` | `OP_EXT` | Extended opcode (uses `opt1` as sub-opcode) |

### Nested Sub-Opcodes (`OP_NST = 4'h1`)

| Hex | Mnemonic | Description |
| :--- | :--- | :--- |
| `4'h0` | `OP_NST_MOV` | Move `reg_val1` to destination register (`reg_write = 1`) |
| `4'h1` | `OP_NST_CMP` | Compare `reg_val1 - reg_val2` (updates Z/N/C/V flags only) |
| `4'h2` | `OP_NST_KIL` | Kill / halt CPU |

### Extended Sub-Opcodes (`OP_EXT = 4'hF`)

| Hex | Mnemonic | Description |
| :--- | :--- | :--- |
| `4'h0` | `EXT_KIL` | Extended kill / halt |
| `4'h1` | `EXT_PUSH` | Push to stack |
| `4'h2` | `EXT_POP` | Pop from stack |
| `4'h3` | `EXT_GREAD` | General read |
| `4'h4` | `EXT_GWRITE` | General write (e.g., output to `uo_out`) |

### SPI Programmer Opcodes (`8-bit`)

| Hex | Mnemonic | Description |
| :--- | :--- | :--- |
| `8'h00` | `SPI_NOP` | No operation |
| `8'h01` | `SPI_WRITE` | Write to memory over SPI |
| `8'h02` | `SPI_READ` | Read from memory over SPI |
| `8'h03` | `SPI_EXEC` | Execute program |
| `8'h04` | `SPI_EXEC_ADDR` | Execute starting at address |
| `8'h05` | `SPI_HALT` | Halt CPU |

---

## Architecture

Initially I wanted to implement a full RV32I, but that would’ve been too complex and more importantly slow for me to have implemented it to the letter of the law at the pace I was currently going at, so I generalized the architecture. I decided to implement it as a finite state machine with 7 states:

| Encoding | State | Description |
| :--- | :--- | :--- |
| `3'd0` | `IDLE` | Do nothing |
| `3'd1` | `FETCH_HI` | Fetch upper half of instruction |
| `3'd2` | `FETCH_LO` | Fetch lower half of instruction |
| `3'd3` | `FETCH_WAIT` | Wait for instruction half to become available |
| `3'd4` | `EXECUTE` | Execute stored memory as instructions |
| `3'd5` | `RETR_MRY` | Retrieve the memory from the RAM macro |
| `3'd6` | `KILL` | Kill itself |

### GTKWave Simulation

![GTKWave Simulation Render](<img width="1423" height="309" alt="image" src="https://github.com/user-attachments/assets/9d40e384-2bc6-4688-b77e-d2f20b3400ca" />
)

---

## FPGA Simulation

Initially I had a great deal of trouble simulating it on an FPGA from [fpgas.online](https://fpgas.online), but I was able to properly simulate it afterwards.

Running the 36-byte `XOR + JUMP + ALU` test program on `FPGA:tt_u_dfputer` (`ASIC_RP_CONTROL`, clocked at `10 Hz` over SPI) produced the expected final output `uo_out = 0x5F (95)`:

![SRAM Program Disassembly](<img width="575" height="400" alt="image" src="https://github.com/user-attachments/assets/aa9a2839-72e2-474c-ad92-27057e7a6d86" />
)
![10 Hz FPGA Execution Output](<img width="575" height="400" alt="image" src="https://github.com/user-attachments/assets/25f370dc-73ce-4ac1-946c-e3603d61bfcf" />
)

---

## Conclusion & Next Steps

This was a fun and very challenging experience for me. It’s by far one of the widest scale projects I’ve ever worked on by hand, and definitely top 2 complexity.

I think the next project I’d like to try would be to make a proper RV32I CPU, with either a CORDIC or a Matrix accelerator, since trigonometry and linear algebra are particularly fun to optimize. Perhaps after that a graphics driver too.
