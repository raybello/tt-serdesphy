/*
 * SerDes PHY RX framer + Manchester decoder (240 MHz).
 *
 * Chips arrive 0, 1 or 2 per cycle from the CDR (d0 first, then d1). A word is 16 chips of valid
 * Manchester (each pair 10 = 0, 01 = 1, MSB first) found in the sliding window; the byte is decoded
 * straight from the window (the second chip of each pair) into decoded_data, with decode_valid one cycle
 * later, so the FIFO write and the PRBS checker see one registered valid and one registered byte.
 *
 * Window ending at d0:  W = {shreg[14:0], d0}      pairs (W15,W14) .. (W1,W0)
 * Window ending at d1:  W = {shreg[13:0], d0, d1}  (two-chip cycles only)
 * The pair checks on shreg are computed from registers; d0 / d1 enter only the last gate.
 */
`default_nettype none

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
    reg [14:0] shreg;      // the chips before d0, newest in [0]

    wire p1_ok = (shreg[14] ^ shreg[13]) & (shreg[12] ^ shreg[11]) & (shreg[10] ^ shreg[9]) &
                 (shreg[8]  ^ shreg[7])  & (shreg[6]  ^ shreg[5])  & (shreg[4]  ^ shreg[3]) &
                 (shreg[2]  ^ shreg[1]);
    wire p2_ok = (shreg[13] ^ shreg[12]) & (shreg[11] ^ shreg[10]) & (shreg[9]  ^ shreg[8]) &
                 (shreg[7]  ^ shreg[6])  & (shreg[5]  ^ shreg[4])  & (shreg[3]  ^ shreg[2]) &
                 (shreg[1]  ^ shreg[0]);
    wire w1 = p1_ok & (shreg[0] ^ d0);
    wire w2 = p2_ok & (d0 ^ d1);
    wire [7:0] byte1 = {shreg[13], shreg[11], shreg[9], shreg[7], shreg[5], shreg[3], shreg[1], d0};
    wire [7:0] byte2 = {shreg[12], shreg[10], shreg[8], shreg[6], shreg[4], shreg[2], shreg[0], d1};
    wire use2  = two & ~w1;
    wire found = enable & ((one | two) & w1 | two & w2);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) decode_valid <= 1'b0;
        else        decode_valid <= found;
    end

    // datapath registers: no reset (decoded_data is read only with decode_valid)
    always @(posedge clk) begin
        decoded_data <= use2 ? byte2 : byte1;
        if (enable) begin
            if (two)      shreg <= {shreg[12:0], d0, d1};
            else if (one) shreg <= {shreg[13:0], d0};
        end
    end

endmodule

`default_nettype wire
