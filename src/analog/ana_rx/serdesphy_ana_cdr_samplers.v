/*
 * SerDes PHY CDR phase samplers (behavioral view of analog/xschem/rx_samplers.sch)
 *
 * On silicon: ten flip-flops clocked by the PLL VCO's ten phases (PH0..PH9, T/10 apart: the five ring
 * taps and their complements) sample the limiting amplifier's CMOS output; the digital macro retimes
 * them into the phase-0 domain (serdesphy_snap_retime). Here: the clock period is measured from clk and
 * s[k] takes the data k*T/10 after each rising edge, as flop k would.
 * Simulation only.
 */
`default_nettype none
`timescale 1ns / 1ps
module serdesphy_ana_cdr_samplers (
    input  wire       clk,         // phase 0
    input  wire       data,        // limiting-amplifier output (CMOS)
    output reg  [9:0] s            // sample k, updated on phase k
);
    realtime t_last;
    realtime period;
    initial begin
        t_last = 0.0;
        period = 1000.0 / 240.0;
        s = 10'd0;
    end
    always @(posedge clk) begin
        if (t_last > 0.0 && ($realtime - t_last) > 0.5 && ($realtime - t_last) < 50.0)
            period = $realtime - t_last;
        t_last = $realtime;
    end
    always @(posedge clk) s[0] <= data;
    genvar k;
    generate
        for (k = 1; k < 10; k = k + 1) begin : g_phase
            always @(posedge clk) begin
                #(period * k / 10.0);
                s[k] = data;
            end
        end
    endgenerate
endmodule
