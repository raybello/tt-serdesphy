/* STUDY COPY (analog/build/dsyn_study): serdesphy_snap_retime without async reset on pure datapath
 * retiming flops (flushes in 1 clk_240m_rx cycle; cdr_picker gates snap on enable).
 * Category (a): saves 15 * 5 = 75 um2 (dfrtp/dfrtn -> dfxtp/dfxtn) and removes 15 reset loads.
 */
`default_nettype none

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
