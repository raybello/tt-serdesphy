/*
 * SerDes PHY CDR phase samplers (behavioral view of the analog-side std-cell samplers)
 *
 * On silicon: ten flip-flops clocked by the PLL VCO's ten phases (PH0..PH9, T/10 apart: the five ring
 * taps and their complements) sample the limiting amplifier's CMOS output; a two-stage retimer brings
 * the samples into the CLK_240M (= PH0) domain. Here: the clock period is measured from clk and sample
 * k is taken k*T/10 after each rising edge; snap holds the ten samples of the previous period.
 * Synthesis: snap = 0 (the real block is the transistor/std-cell circuit, not this model).
 */

`default_nettype none
`timescale 1ns / 1ps

module serdesphy_ana_cdr_samplers (
    input  wire       clk,         // phase 0 of the clock the samplers run on
    input  wire       rst_n,
    input  wire       enable,
    input  wire       data,        // limiting-amplifier output (CMOS)
    output reg  [9:0] snap         // samples of the previous period, snap[k] at k*T/10
);

`ifndef SYNTHESIS
    realtime t_last;
    realtime period;
    reg [9:0] s;

    initial begin
        t_last = 0.0;
        period = 1000.0 / 240.0;
        s = 10'd0;
        snap = 10'd0;
    end

    always @(posedge clk) begin
        if (t_last > 0.0 && ($realtime - t_last) > 0.5 && ($realtime - t_last) < 20.0)
            period = $realtime - t_last;
        t_last = $realtime;
    end

    // phase 0 of a period is sampled at its starting edge; at the next edge the whole period's
    // samples (s0 from the previous edge, s[9:1] taken since) move to snap
    reg s0;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            snap <= 10'd0;
            s0 <= 1'b0;
        end else begin
            snap <= enable ? {s[9:1], s0} : 10'd0;
            s0 <= data;
        end
    end

    genvar k;
    generate
        for (k = 1; k < 10; k = k + 1) begin : g_phase
            always @(posedge clk) begin
                #(period * k / 10.0);
                s[k] = data;
            end
        end
    endgenerate
`else
    always @(posedge clk) snap <= 10'd0;
`endif

endmodule
