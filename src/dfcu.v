`default_nettype none

module ControlUnit (
    input wire [3:0] opcode,
    input wire [3:0] opt1,
    input wire [3:0] opt2,
    input wire [7:0] reg_val1,
    input wire [7:0] reg_val2,
    input wire [3:0] curr_sflags,
    input wire [2:0] state,

    output reg [3:0] sflags,
    output reg mem_write,
    output reg reg_write,
    output reg flag_write,
    output reg [7:0] datout,
    output reg [7:0] jmp_target,
    output reg jmp_en
);

// OPCODES
localparam [3:0] NOP     = 4'h0;
localparam [3:0] OP_NST  = 4'h1;
localparam [3:0] OP_LD   = 4'h2;
localparam [3:0] OP_ST   = 4'h3;
localparam [3:0] OP_LDI  = 4'h4;

localparam [3:0] OP_ADD  = 4'h5;
localparam [3:0] OP_SUB  = 4'h6;

localparam [3:0] OP_XOR  = 4'h7;
localparam [3:0] OP_OR   = 4'h8;
localparam [3:0] OP_AND  = 4'h9;
localparam [3:0] OP_NOT  = 4'hA;
localparam [3:0] OP_SHL  = 4'hB;
localparam [3:0] OP_SHR  = 4'hC;

localparam [3:0] OP_JZ   = 4'hD;
localparam [3:0] OP_JNZ  = 4'hE;
localparam [3:0] OP_EXT  = 4'hF;

// SUBOPCODES
localparam [3:0] OP_NST_MOV = 4'h0;
localparam [3:0] OP_NST_CMP = 4'h1;
localparam [3:0] OP_NST_KIL = 4'h2;

localparam [3:0] EXT_KIL    = 4'h0;
localparam [3:0] EXT_PUSH   = 4'h1;
localparam [3:0] EXT_POP    = 4'h2;
localparam [3:0] EXT_GREAD  = 4'h3;
localparam [3:0] EXT_GWRITE = 4'h4;

// STATES
localparam [2:0] IDLE       = 3'd0;
localparam [2:0] FETCH_HI   = 3'd1;
localparam [2:0] FETCH_LO   = 3'd2;
localparam [2:0] FETCH_WAIT = 3'd3;
localparam [2:0] EXECUTE    = 3'd4;
localparam [2:0] RETR_MRY   = 3'd5;
localparam [2:0] KILL       = 3'd6;

// SPI OPCODES
localparam [7:0] SPI_NOP       = 8'h00;
localparam [7:0] SPI_WRITE     = 8'h01;
localparam [7:0] SPI_READ      = 8'h02;
localparam [7:0] SPI_EXEC      = 8'h03;
localparam [7:0] SPI_EXEC_ADDR = 8'h04;
localparam [7:0] SPI_HALT      = 8'h05;

wire is_sub = (opcode == OP_SUB) || (opcode == OP_NST && opt1 == OP_NST_CMP);
wire [7:0] alu_b = is_sub ? ~reg_val2 : reg_val2;
wire [8:0] alu_sum = {1'b0, reg_val1} + {1'b0, alu_b} + {8'b0, is_sub};

wire _unused = &{curr_sflags[3:1], 1'b0};

always @(*) begin
    reg_write  = 1'b0;
    mem_write  = 1'b0;
    flag_write = 1'b0;
    datout     = 8'h00;
    sflags     = 4'h0;
    jmp_target = {opt1, opt2};
    jmp_en     = 1'b0;

    if (state == EXECUTE) begin
        case (opcode)
            OP_NST: begin
                case (opt1)
                    OP_NST_MOV: begin
                        datout = reg_val1;
                        reg_write = 1'b1;
                    end

                    OP_NST_CMP: begin
                        datout = alu_sum[7:0];
                        sflags[2] = alu_sum[8];
                        sflags[3] = (reg_val1[7] ^ reg_val2[7]) &
                                    (reg_val1[7] ^ datout[7]);
                        flag_write = 1'b1;
                    end

                    OP_NST_KIL: begin
                    end

                    default: ;
                endcase
            end

            OP_ST: begin
                datout = reg_val1;
                mem_write = 1'b1;
            end

            OP_LDI: begin
                datout = {opt1, opt2};
                reg_write = 1'b1;
            end

            OP_ADD: begin
                datout = alu_sum[7:0];
                sflags[2] = alu_sum[8];
                sflags[3] = ~(reg_val1[7] ^ reg_val2[7]) &
                            (reg_val1[7] ^ datout[7]);
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_SUB: begin
                datout = alu_sum[7:0];
                sflags[2] = alu_sum[8];
                sflags[3] = (reg_val1[7] ^ reg_val2[7]) &
                            (reg_val1[7] ^ datout[7]);
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_XOR: begin
                datout = reg_val1 ^ reg_val2;
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_OR: begin
                datout = reg_val1 | reg_val2;
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_AND: begin
                datout = reg_val1 & reg_val2;
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_NOT: begin
                datout = ~reg_val1;
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_SHL: begin
                datout = reg_val1 << 1;
                sflags[2] = reg_val1[7];
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_SHR: begin
                datout = reg_val1 >> 1;
                sflags[2] = reg_val1[0];
                reg_write = 1'b1;
                flag_write = 1'b1;
            end

            OP_JZ: begin
                jmp_en = curr_sflags[0];
            end

            OP_JNZ: begin
                jmp_en = !curr_sflags[0];
            end

            default: ;
        endcase

        if (flag_write) begin
            sflags[0] = (datout == 8'h00);
            sflags[1] = datout[7];
        end
    end
end

endmodule