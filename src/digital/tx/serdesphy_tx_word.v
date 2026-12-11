/*
 * SerDes PHY TX word stage (24 MHz): picks the next byte and paces the line.
 *
 * Source: the TX FIFO head (TX_DATA_SEL=1) or the PRBS generator (TX_DATA_SEL=0). TX_IDLE, TX_EN low
 * or no PLL lock: nothing is sent (the line stays low). One byte is taken every SLOT reference cycles
 * at most (3 cycles = 30 line chips per word: the 17-chip word plus a >= 13-chip low gap, i.e. up to
 * 8 MB/s, above the 6 MB/s of the documented 12 MHz nibble rate, so the FIFO drains faster than it is
 * filled). The byte is held in word_data until the next one is taken and word_tog flips at each take:
 * the 240 MHz serializer (serdesphy_tx_top) loads the word on the synchronised toggle edge.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_tx_word #(
    parameter integer SLOT = 3
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,        // TX_EN && PLL locked
    input  wire       tx_idle,
    input  wire       tx_data_sel,   // 1 = FIFO, 0 = PRBS

    input  wire [7:0] fifo_data,
    input  wire       fifo_valid,
    output wire       fifo_pop,

    input  wire [7:0] prbs_data,
    input  wire       prbs_valid,
    output wire       prbs_ready,

    output reg  [7:0] word_data,     // held between takes
    output reg        word_tog,      // flips once per word (to the 240 MHz domain)
    output reg        word_load      // one-cycle pulse after each take (observability)
);
    reg  [1:0] gap;
    wire       src_valid = tx_data_sel ? fifo_valid : prbs_valid;
    wire       take      = enable && !tx_idle && (gap == 2'd0) && src_valid;

    assign fifo_pop   = take &&  tx_data_sel;
    assign prbs_ready = take && !tx_data_sel;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            gap       <= 2'd0;
            word_tog  <= 1'b0;
            word_load <= 1'b0;
        end else begin
            word_load <= take;
            if (take) begin
                word_tog <= ~word_tog;
                gap      <= SLOT[1:0] - 2'd1;
            end else if (gap != 2'd0) begin
                gap <= gap - 2'd1;
            end
        end
    end

    // datapath register: only read after a toggle edge
    always @(posedge clk)
        if (take)
            word_data <= tx_data_sel ? fifo_data : prbs_data;

endmodule

`default_nettype wire
