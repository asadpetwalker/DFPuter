`default_nettype none

module SpiController (
    input  wire       clk,
    input  wire       rst_n,

    input  wire       spi_cs_n,
    input  wire       spi_sck,
    input  wire       spi_mosi,
    output wire       spi_miso,
    output wire       spi_active,

    input  wire [7:0] ram_dout,
    output reg        ram_read_req,
    output reg        ram_write_req,
    output reg  [7:0] ram_addr,
    output reg  [7:0] ram_din,

    output reg        exec_req,
    output reg  [7:0] exec_addr,
    output reg        halt_req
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

localparam [2:0]
    SPI_ST_CMD     = 3'd0,
    SPI_ST_ADDR    = 3'd1,
    SPI_ST_DATA_WR = 3'd2,
    SPI_ST_RD_INIT = 3'd3,
    SPI_ST_DATA_RD = 3'd4,
    SPI_ST_EXEC_A  = 3'd5,
    SPI_ST_DONE    = 3'd6;

reg [2:0] sck_sync;
reg [1:0] cs_sync;
reg [1:0] mosi_sync;

wire cs_n     = cs_sync[1];
wire sck_rise = (sck_sync[2:1] == 2'b01);
wire sck_fall = (sck_sync[2:1] == 2'b10);
wire mosi_bit = mosi_sync[1];

reg [2:0] spi_state;
reg [2:0] bit_cnt;
reg [7:0] rx_shift;
reg [7:0] tx_shift;
reg       is_write;
reg       ram_write_hold;
reg [1:0] ram_read_phase;

wire [7:0] rx_byte = {rx_shift[6:0], mosi_bit};

assign spi_active = !cs_n;
assign spi_miso   = tx_shift[7];

always @(posedge clk) begin
    if (!rst_n) begin
        sck_sync  <= 3'b000;
        cs_sync   <= 2'b11;
        mosi_sync <= 2'b00;
    end else begin
        sck_sync  <= {sck_sync[1:0], spi_sck};
        cs_sync   <= {cs_sync[0], spi_cs_n};
        mosi_sync <= {mosi_sync[0], spi_mosi};
    end
end

always @(posedge clk) begin
    if (!rst_n) begin
        spi_state      <= SPI_ST_CMD;
        bit_cnt        <= 3'd0;
        rx_shift       <= 8'h00;
        tx_shift       <= 8'h00;
        is_write       <= 1'b0;
        ram_read_req   <= 1'b0;
        ram_read_phase <= 2'd0;
        ram_write_req  <= 1'b0;
        ram_write_hold <= 1'b0;
        ram_addr       <= 8'h00;
        ram_din        <= 8'h00;
        exec_req       <= 1'b0;
        exec_addr      <= 8'h00;
        halt_req       <= 1'b0;
    end else begin
        exec_req <= 1'b0;
        halt_req <= 1'b0;

        // Hold SRAM write signals for 2 clk cycles so CEN/GWEN/A/D remain
        // stable past the SRAM model's internal clk_dly before advancing.
        if (ram_write_req) begin
            if (ram_write_hold) begin
                ram_write_hold <= 1'b0;
            end else begin
                ram_write_req <= 1'b0;
                ram_addr      <= ram_addr + 8'd1;
            end
        end

        // 3-cycle SRAM read pipeline:
        //   phase 1: hold ram_read_req=1 across the sampling posedge
        //   phase 2: deassert ram_read_req=0 (ram_dout updates after phase 1 edge)
        //   phase 3: latch valid ram_dout into tx_shift
        case (ram_read_phase)
            2'd1: begin
                ram_read_phase <= 2'd2;
            end
            2'd2: begin
                ram_read_req   <= 1'b0;
                ram_read_phase <= 2'd3;
            end
            2'd3: begin
                tx_shift       <= ram_dout;
                ram_read_phase <= 2'd0;
            end
            default: ;
        endcase

        if (spi_state == SPI_ST_RD_INIT) begin
            ram_read_req   <= 1'b1;
            ram_read_phase <= 2'd1;
            spi_state      <= SPI_ST_DATA_RD;
        end

        if (cs_n) begin
            spi_state      <= SPI_ST_CMD;
            bit_cnt        <= 3'd0;
            rx_shift       <= 8'h00;
            tx_shift       <= 8'h00;
            is_write       <= 1'b0;
            ram_read_req   <= 1'b0;
            ram_read_phase <= 2'd0;
            ram_write_req  <= 1'b0;
            ram_write_hold <= 1'b0;
        end else begin
            if (sck_fall && (bit_cnt != 3'd0)) begin
                tx_shift <= {tx_shift[6:0], 1'b0};
            end

            if (sck_rise) begin
                rx_shift <= rx_byte;
                bit_cnt  <= bit_cnt + 3'd1;

                if (bit_cnt == 3'd7) begin
                    case (spi_state)
                        SPI_ST_CMD: begin
                            case (rx_byte)
                                `SPI_WRITE: begin
                                    is_write  <= 1'b1;
                                    spi_state <= SPI_ST_ADDR;
                                end
                                `SPI_READ: begin
                                    is_write  <= 1'b0;
                                    spi_state <= SPI_ST_ADDR;
                                end
                                `SPI_EXEC: begin
                                    exec_addr <= 8'h00;
                                    exec_req  <= 1'b1;
                                    spi_state <= SPI_ST_DONE;
                                end
                                `SPI_EXEC_ADDR: begin
                                    spi_state <= SPI_ST_EXEC_A;
                                end
                                `SPI_HALT: begin
                                    halt_req  <= 1'b1;
                                    spi_state <= SPI_ST_DONE;
                                end
                                default: begin
                                    spi_state <= SPI_ST_DONE;
                                end
                            endcase
                        end

                        SPI_ST_ADDR: begin
                            ram_addr <= rx_byte;
                            if (is_write) begin
                                spi_state <= SPI_ST_DATA_WR;
                            end else begin
                                spi_state <= SPI_ST_RD_INIT;
                            end
                        end

                        SPI_ST_DATA_WR: begin
                            ram_din        <= rx_byte;
                            ram_write_req  <= 1'b1;
                            ram_write_hold <= 1'b1;
                        end

                        SPI_ST_DATA_RD: begin
                            ram_addr       <= ram_addr + 8'd1;
                            ram_read_req   <= 1'b1;
                            ram_read_phase <= 2'd1;
                        end

                        SPI_ST_EXEC_A: begin
                            exec_addr <= rx_byte;
                            exec_req  <= 1'b1;
                            spi_state <= SPI_ST_DONE;
                        end

                        default: ;
                    endcase
                end
            end
        end
    end
end

endmodule