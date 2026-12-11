/*
 * SerDes PHY RX word disassembler: RX FIFO bytes to RXD nibbles (low nibble first), 24 MHz.
 *
 * Reads the FIFO head in place (no copy): the low-nibble cycle presents head[3:0], the high-nibble
 * cycle presents head[7:4] and pops the FIFO, so a byte takes two cycles and bytes follow back to back
 * (RX_VALID high on consecutive cycles while the FIFO holds data: up to 12 MB/s, faster than the line's
 * 8 MB/s, so the RX FIFO cannot overflow). RXD / RX_VALID are registered.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_word_disassembler (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] rx_data_word,    // FIFO head
    input  wire       rx_word_valid,   // FIFO not empty (and RX FIFO path enabled)
    output reg  [3:0] rx_data_nibble,
    output reg        rx_valid,
    output wire       rx_word_ready    // pop: the high-nibble cycle
);
    reg high;   // 1: the low nibble of the head is out, the high nibble goes next

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            high           <= 1'b0;
            rx_data_nibble <= 4'h0;
            rx_valid       <= 1'b0;
        end else if (high) begin
            rx_data_nibble <= rx_data_word[7:4];
            rx_valid       <= 1'b1;
            high           <= 1'b0;
        end else if (rx_word_valid) begin
            rx_data_nibble <= rx_data_word[3:0];
            rx_valid       <= 1'b1;
            high           <= 1'b1;
        end else begin
            rx_valid       <= 1'b0;
        end
    end

    assign rx_word_ready = high;

endmodule

`default_nettype wire
