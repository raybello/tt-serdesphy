/*
 * SerDes PHY RX framer + Manchester decoder (240 MHz).
 *
 * Chips arrive 0, 1 or 2 per cycle from the CDR (d0 first, then d1). The TX sends each word as a start
 * chip (1) and 16 chips of Manchester (each pair 10 = 0, 01 = 1, MSB first), after >= 13 low chips. A
 * word is an 18-chip window: a low chip, the start chip, then 8 valid pairs. The preamble makes the
 * framing unique: without it the all-equal bytes 0x00 / 0xFF also match one chip early / late (they
 * decoded as two bytes). Any gap of >= 3 low chips between words keeps every other offset invalid.
 * The byte is decoded straight from the window (the second chip of each pair) into decoded_data, with
 * decode_valid, so the FIFO write and the PRBS checker see one registered valid and one registered byte.
 *
 * Window ending at d0:  W = {shreg[16:0], d0}      W17 = 0, W16 = 1, pairs (W15,W14) .. (W1,W0)
 * Window ending at d1:  W = {shreg[15:0], d0, d1}  (two-chip cycles only)
 * The checks on shreg are computed from registers; d0 / d1 enter only the last gate.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_manchester_decoder (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        enable,         // chips valid this cycle (RX enabled, CDR tracking)
    input  wire        two,            // two chips this cycle (d0, d1)
    input  wire        one,            // one chip this cycle (d0)
    input  wire        d0,
    input  wire        d1,
    output reg  [7:0]  decoded_data,
    output reg         decode_valid
);
    reg [16:0] shreg;      // the chips before d0, newest in [0]

    wire p1_ok = ~shreg[16] & shreg[15] &
                 (shreg[14] ^ shreg[13]) & (shreg[12] ^ shreg[11]) & (shreg[10] ^ shreg[9]) &
                 (shreg[8]  ^ shreg[7])  & (shreg[6]  ^ shreg[5])  & (shreg[4]  ^ shreg[3]) &
                 (shreg[2]  ^ shreg[1]);
    wire p2_ok = ~shreg[15] & shreg[14] &
                 (shreg[13] ^ shreg[12]) & (shreg[11] ^ shreg[10]) & (shreg[9]  ^ shreg[8]) &
                 (shreg[7]  ^ shreg[6])  & (shreg[5]  ^ shreg[4])  & (shreg[3]  ^ shreg[2]) &
                 (shreg[1]  ^ shreg[0]);
    wire w1 = p1_ok & (shreg[0] ^ d0);
    wire w2 = p2_ok & (d0 ^ d1);
    wire [7:0] byte1 = {shreg[13], shreg[11], shreg[9], shreg[7], shreg[5], shreg[3], shreg[1], d0};
    wire [7:0] byte2 = {shreg[12], shreg[10], shreg[8], shreg[6], shreg[4], shreg[2], shreg[0], d1};
    wire use2  = two & ~w1;
    wire found = enable & ((one | two) & w1 | two & w2);

    // shreg is reset: a stale window must never decode into a word after reset
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            decode_valid <= 1'b0;
            shreg        <= 17'd0;
        end else begin
            decode_valid <= found;
            if (enable) begin
                if (two)      shreg <= {shreg[14:0], d0, d1};
                else if (one) shreg <= {shreg[15:0], d0};
            end
        end
    end

    // datapath register: no reset (decoded_data is read only with decode_valid)
    always @(posedge clk)
        decoded_data <= use2 ? byte2 : byte1;

endmodule

`default_nettype wire
