/*
 * SerDes PHY CDR sampler retimer (synthesizable; part of the digital macro)
 *
 * The ten RX samplers (analog/xschem/rx_samplers.sch) sit outside the macro, each clocked by its own PLL
 * phase: s[k] changes k*T/10 (+ clock-to-q) after the phase-0 edge. This brings the ten samples of one
 * period into the clk (phase 0) domain together, snap[k] = s[k] of the previous period:
 *   s[5..9] (launched 0.5..0.9 T) are captured on the next rising edge: 0.1 T + insertion delay to the
 *     setup limit, >= 0.1 T of hold;
 *   s[0..4] (launched 0..0.4 T) are captured on the falling edge in between (setup margin 0.1 T +
 *     insertion delay, hold up to 0.5 T), then moved to the rising edge.
 * Every capture window is ~0.6 T wide, so the macro's clock insertion delay may be anywhere in 0..~2 ns.
 */
`default_nettype none

module serdesphy_snap_retime (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [9:0] s,
    output reg  [9:0] snap
);
    reg [4:0] early_n;
    always @(negedge clk or negedge rst_n)
        if (!rst_n) early_n <= 5'd0;
        else        early_n <= s[4:0];
    always @(posedge clk or negedge rst_n)
        if (!rst_n) snap <= 10'd0;
        else        snap <= {s[9:5], early_n};
endmodule

`default_nettype wire
