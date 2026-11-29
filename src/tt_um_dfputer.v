/*
- Copyright (c) 2024 Asad Patwekar
- SPDX-License-Identifier: Apache-2.0
 */

/*
asadpetwalker
StuyCEC
Dufocklian Puter
 */

`default_nettype none

module tt_um_dfputer (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

`include "defines.vh"

wire _unused = &{ena, 1'b0};

reg [3:0] curr_sflags;
wire [3:0] sflags;

reg [7:0] regfile [0:7];

reg [2:0] state;
reg [7:0] pc;
reg [7:0] sp;
reg       ram_hold;

reg [3:0] op;
reg [2:0] regdest;
reg [3:0] opt1;
reg [3:0] opt2;

wire [7:0] cu_datout;
wire reg_wdata;
wire mem_wdata;
wire flag_write;

wire [7:0] jmp_target;
wire jmp_en;

reg [7:0] gpio_out;
reg [7:0] gpio_uio_out;
reg [7:0] gpio_uio_oe;

reg        ram_cen;
reg        ram_gwen;
reg  [7:0] ram_wen;
reg  [7:0] ram_addr;
reg  [7:0] ram_din;
wire [7:0] ram_dout;

wire       spi_miso;
wire       spi_active;
wire       spi_ram_read_req;
wire       spi_ram_write_req;
wire [7:0] spi_ram_addr;
wire [7:0] spi_ram_din;
wire       spi_exec_req;
wire [7:0] spi_exec_addr;
wire       spi_halt_req;

integer i;

// SPI pins
// CS = ui_in[0]
// SCK = ui_in[1]
// MOSI = ui_in[2]
// MISO = uo_out[0]
assign uo_out  = spi_active ? {gpio_out[7:1], spi_miso} : gpio_out;
assign uio_out = gpio_uio_out;
assign uio_oe  = gpio_uio_oe;

`ifdef SYNTH
reg [7:0] sram_array [0:63];

always @(posedge clk) begin
    if (!ram_cen && !ram_gwen) begin
        sram_array[ram_addr[5:0]] <= ram_din;
    end
end

assign ram_dout = ram_cen ? 8'h00 : sram_array[ram_addr[5:0]];

`else
gf180mcu_ocd_ip_sram__sram256x8m8wm1 sram_inst (
    .CLK  (clk),
    .CEN  (ram_cen),
    .GWEN (ram_gwen),
    .WEN  (ram_wen),
    .A    (ram_addr),
    .D    (ram_din),
    .Q    (ram_dout)
);
`endif

SpiController spi_ctrl (
    .clk           (clk),
    .rst_n         (rst_n),
    .spi_cs_n      (ui_in[0]),
    .spi_sck       (ui_in[1]),
    .spi_mosi      (ui_in[2]),
    .spi_miso      (spi_miso),
    .spi_active    (spi_active),
    .ram_dout      (ram_dout),
    .ram_read_req  (spi_ram_read_req),
    .ram_write_req (spi_ram_write_req),
    .ram_addr      (spi_ram_addr),
    .ram_din       (spi_ram_din),
    .exec_req      (spi_exec_req),
    .exec_addr     (spi_exec_addr),
    .halt_req      (spi_halt_req)
);

ControlUnit exec (
    .opcode      (op),
    .opt1        (opt1),
    .opt2        (opt2),
    .reg_val1    (regfile[opt1[2:0]]),
    .reg_val2    (regfile[opt2[2:0]]),
    .curr_sflags (curr_sflags),
    .state       (state),
    .sflags      (sflags),
    .mem_write   (mem_wdata),
    .reg_write   (reg_wdata),
    .flag_write  (flag_write),
    .datout      (cu_datout),
    .jmp_target  (jmp_target),
    .jmp_en      (jmp_en)
);

always @(*) begin
    ram_cen  = 1'b1;
    ram_gwen = 1'b1;
    ram_wen  = 8'hFF;
    ram_addr = 8'h00;
    ram_din  = 8'h00;

    if (rst_n) begin
        if (spi_active) begin
            if (spi_ram_write_req) begin
                ram_cen  = 1'b0;
                ram_gwen = 1'b0;
                ram_wen  = 8'h00;
                ram_addr = spi_ram_addr;
                ram_din  = spi_ram_din;
            end else if (spi_ram_read_req) begin
                ram_cen  = 1'b0;
                ram_gwen = 1'b1;
                ram_addr = spi_ram_addr;
            end
        end else begin
            case (state)
                `FETCH_HI,
                `FETCH_LO: begin
                    ram_cen  = 1'b0;
                    ram_gwen = 1'b1;
                    ram_addr = pc;
                end

                `EXECUTE: begin
                    if (op == `OP_LD) begin
                        ram_cen  = 1'b0;
                        ram_gwen = 1'b1;
                        ram_addr = regfile[opt1[2:0]];
                    end else if (mem_wdata) begin
                        ram_cen  = 1'b0;
                        ram_gwen = 1'b0;
                        ram_wen  = 8'h00;
                        ram_addr = regfile[opt2[2:0]];
                        ram_din  = cu_datout;
                    end else if (op == `OP_EXT) begin
                        case (opt1)
                            `EXT_PUSH: begin
                                ram_cen  = 1'b0;
                                ram_gwen = 1'b0;
                                ram_wen  = 8'h00;
                                ram_addr = sp;
                                ram_din  = regfile[regdest];
                            end

                            `EXT_POP: begin
                                ram_cen  = 1'b0;
                                ram_gwen = 1'b1;
                                ram_addr = sp + 8'd1;
                            end

                            default: ;
                        endcase
                    end
                end

                default: ;
            endcase
        end
    end
end

always @(posedge clk) begin
    if (!rst_n) begin
        state        <= `IDLE;
        pc           <= 8'h00;
        sp           <= 8'hFF;
        ram_hold     <= 1'b0;
        op           <= 4'h0;
        regdest      <= 3'h0;
        opt1         <= 4'h0;
        opt2         <= 4'h0;
        curr_sflags  <= 4'h0;
        gpio_out     <= 8'h00;
        gpio_uio_out <= 8'h00;
        gpio_uio_oe  <= 8'h00;

        for (i = 0; i < 8; i = i + 1)
            regfile[i] <= 8'h00;
    end else if (spi_halt_req) begin
        state    <= `IDLE;
        ram_hold <= 1'b0;
    end else if (spi_exec_req) begin
        state       <= `FETCH_HI;
        pc          <= spi_exec_addr;
        sp          <= 8'hFF;
        ram_hold    <= 1'b0;
        op          <= 4'h0;
        regdest     <= 3'h0;
        opt1        <= 4'h0;
        opt2        <= 4'h0;
        curr_sflags <= 4'h0;
    end else if (!spi_active) begin
        case (state)
            `IDLE: begin
                state <= `IDLE;
            end

            `FETCH_HI: begin
                if (!ram_hold) begin
                    ram_hold <= 1'b1;
                end else begin
                    ram_hold <= 1'b0;
                    op       <= ram_dout[7:4];
                    regdest  <= ram_dout[2:0];
                    pc       <= pc + 8'd1;
                    state    <= `FETCH_LO;
                end
            end

            `FETCH_LO: begin
                if (!ram_hold) begin
                    ram_hold <= 1'b1;
                end else begin
                    ram_hold <= 1'b0;
                    opt1     <= ram_dout[7:4];
                    opt2     <= ram_dout[3:0];
                    pc       <= pc + 8'd1;
                    state    <= `EXECUTE;
                end
            end

            `EXECUTE: begin
                if (!ram_hold && ((op == `OP_LD) || mem_wdata ||
                    (op == `OP_EXT && (opt1 == `EXT_PUSH || opt1 == `EXT_POP)))) begin
                    ram_hold <= 1'b1;
                end else begin
                    ram_hold <= 1'b0;
                    state    <= `FETCH_HI;

                    if (op == `OP_NST && opt1 == `OP_NST_KIL) begin
                        state <= `KILL;
                    end

                    if (reg_wdata)
                        regfile[regdest] <= cu_datout;

                    if (flag_write)
                        curr_sflags <= sflags;

                    if (jmp_en)
                        pc <= jmp_target;

                    if (op == `OP_LD)
                        state <= `RETR_MRY;

                    if (op == `OP_EXT) begin
                        case (opt1)
                            `EXT_KIL: begin
                                state <= `KILL;
                            end

                            `EXT_PUSH: begin
                                sp <= sp - 8'd1;
                            end

                            `EXT_POP: begin
                                sp    <= sp + 8'd1;
                                state <= `RETR_MRY;
                            end

                            `EXT_GREAD: begin
                                case (opt2)
                                    4'h0: regfile[regdest] <= ui_in;
                                    4'h1: regfile[regdest] <= uio_in;
                                    4'h2: regfile[regdest] <= gpio_out;
                                    4'h3: regfile[regdest] <= gpio_uio_oe;
                                    default: regfile[regdest] <= 8'h00;
                                endcase
                            end

                            `EXT_GWRITE: begin
                                case (opt2)
                                    4'h1: gpio_uio_out <= regfile[regdest];
                                    4'h2: gpio_out     <= regfile[regdest];
                                    4'h3: gpio_uio_oe  <= regfile[regdest];
                                    default: ;
                                endcase
                            end

                            default: ;
                        endcase
                    end
                end
            end

            `RETR_MRY: begin
                regfile[regdest] <= ram_dout;
                state <= `FETCH_HI;
            end

            `KILL: begin
                state <= `KILL;
            end

            default: begin
                state <= `IDLE;
            end
        endcase
    end
end

endmodule