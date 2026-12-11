/*
 * SerDes PHY TX FIFO: 4 entries of 8 bits, single clock (24 MHz). Full / empty straight from the
 * pointers; a write while full is refused (overflow) and a read while empty is ignored (underflow),
 * both as one-cycle event pulses (the sticky STATUS bits live in serdesphy_tx_top).
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_tx_fifo #(
    parameter FIFO_DEPTH = 4,
    parameter ADDR_WIDTH = 2
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,
    input  wire       write_enable,
    input  wire       read_enable,
    input  wire [7:0] data_in,
    input  wire       write_valid,
    output wire [7:0] data_out,
    output wire       read_valid,
    output wire       full,
    output wire       empty,
    output wire       overflow,
    output wire       underflow
);
    reg [ADDR_WIDTH:0] write_ptr;
    reg [ADDR_WIDTH:0] read_ptr;
    reg [7:0]          fifo_mem [0:FIFO_DEPTH-1];
    reg                overflow_ev, underflow_ev;

    // full / empty straight from the pointers (no lag: a write the cycle after the FIFO fills is refused)
    wire full_flag  = (write_ptr[ADDR_WIDTH] != read_ptr[ADDR_WIDTH]) &&
                      (write_ptr[ADDR_WIDTH-1:0] == read_ptr[ADDR_WIDTH-1:0]);
    wire empty_flag = (write_ptr == read_ptr);

    wire wr_try  = enable && write_enable && write_valid;
    wire rd_try  = enable && read_enable;
    wire wr_fire = wr_try && !full_flag;
    wire rd_fire = rd_try && !empty_flag;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            write_ptr    <= {(ADDR_WIDTH+1){1'b0}};
            read_ptr     <= {(ADDR_WIDTH+1){1'b0}};
            overflow_ev  <= 1'b0;
            underflow_ev <= 1'b0;
        end else begin
            if (wr_fire) write_ptr <= write_ptr + {{ADDR_WIDTH{1'b0}}, 1'b1};
            if (rd_fire) read_ptr  <= read_ptr  + {{ADDR_WIDTH{1'b0}}, 1'b1};
            overflow_ev  <= wr_try && full_flag;     // a write refused because the FIFO is full (word lost)
            underflow_ev <= rd_try && empty_flag;    // a read of an empty FIFO
        end
    end

    always @(posedge clk) begin
        if (wr_fire)
            fifo_mem[write_ptr[ADDR_WIDTH-1:0]] <= data_in;
    end

    assign data_out   = fifo_mem[read_ptr[ADDR_WIDTH-1:0]];
    assign read_valid = enable && !empty_flag;
    assign full       = full_flag;
    assign empty      = empty_flag;
    assign overflow   = overflow_ev;     // one-cycle event pulses: the sticky STATUS bits live in tx_top
    assign underflow  = underflow_ev;

endmodule

`default_nettype wire
