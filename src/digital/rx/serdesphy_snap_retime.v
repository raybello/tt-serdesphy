/*
 * SerDes PHY CDR sampler retiming: the ten sampler outputs into the clk_240m_rx domain. Samples 0..4
 * (the phases in the first half of the period) pass a falling-edge flop first, samples 5..9 go straight
 * to the rising edge. Datapath flops only, no reset (rst_n unused).
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_snap_retime (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [9:0] s,
    output reg  [9:0] snap
);
    wire _unused = &{rst_n, 1'b0};
    reg [4:0] early_n;
    always @(negedge clk)
        early_n <= s[4:0];
    always @(posedge clk)
        snap <= {s[9:5], early_n};
endmodule
`default_nettype wire
