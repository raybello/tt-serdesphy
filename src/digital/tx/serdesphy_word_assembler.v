/*
 * SerDes PHY TX word assembler: two 4-bit nibbles (low first) into one byte.
 *
 * The low nibble is held; the high nibble's cycle writes {high, low} straight into the TX FIFO, so a
 * nibble is accepted on every TX_VALID cycle (up to the full 24 MHz). The documented rate is 12 MHz
 * (one nibble every other cycle); faster input overruns the FIFO (FIFO_ERR) only if the line cannot
 * drain it (8 MB/s, see serdesphy_tx_word.v). Disabling (TX_EN / TX_FIFO_EN low) restarts at a low nibble.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_word_assembler (
    input  wire       clk,            // 24 MHz
    input  wire       rst_n,
    input  wire       enable,         // TX_EN && TX_FIFO_EN
    input  wire [3:0] tx_data_nibble,
    input  wire       tx_valid,
    output wire [7:0] tx_data_word,
    output wire       tx_word_valid   // one cycle per byte (the high nibble's cycle)
);
    reg [3:0] low_nibble;
    reg       have_low;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            low_nibble <= 4'h0;
            have_low   <= 1'b0;
        end else if (!enable) begin
            have_low   <= 1'b0;
        end else if (tx_valid) begin
            if (!have_low)
                low_nibble <= tx_data_nibble;
            have_low <= ~have_low;
        end
    end

    assign tx_word_valid = enable && tx_valid && have_low;
    assign tx_data_word  = {tx_data_nibble, low_nibble};

endmodule

`default_nettype wire
