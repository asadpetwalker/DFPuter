`ifndef DEFINES_VH
`define DEFINES_VH

// OPCODES
`define NOP        4'h0
`define OP_NST     4'h1
`define OP_LD      4'h2
`define OP_ST      4'h3
`define OP_LDI     4'h4

`define OP_ADD     4'h5
`define OP_SUB     4'h6

`define OP_XOR     4'h7
`define OP_OR      4'h8
`define OP_AND     4'h9
`define OP_NOT     4'hA
`define OP_SHL     4'hB
`define OP_SHR     4'hC

`define OP_JZ      4'hD
`define OP_JNZ     4'hE
`define OP_EXT     4'hF

// SUBOPCODES
`define OP_NST_MOV 4'h0
`define OP_NST_CMP 4'h1
`define OP_NST_KIL 4'h2

`define EXT_KIL    4'h0
`define EXT_PUSH   4'h1
`define EXT_POP    4'h2
`define EXT_GREAD  4'h3
`define EXT_GWRITE 4'h4

// STATES
`define IDLE       3'd0
`define FETCH_HI   3'd1
`define FETCH_LO   3'd2
`define FETCH_WAIT 3'd3
`define EXECUTE    3'd4
`define RETR_MRY   3'd5
`define KILL       3'd6

// SPI OPCODES
`define SPI_NOP       8'h00
`define SPI_WRITE     8'h01
`define SPI_READ      8'h02
`define SPI_EXEC      8'h03
`define SPI_EXEC_ADDR 8'h04
`define SPI_HALT      8'h05

`endif