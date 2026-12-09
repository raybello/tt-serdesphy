/*
 * serdesphy_pma: behavioral model of the analog blocks of the tile (simulation only, for the UVM
 * regression; on silicon these are the transistor circuits in analog/xschem/). Same interface as the
 * digital macro's ana_* ports (src/digital/serdesphy_digital.v):
 *   PLL (pll.sch)            ref, pll_en, pll_rst_n, cp_isel, vco_trim  -> clk_240m, vctrl_hi / lo
 *   TX CML driver (tx_cml)   tx_en, tx_d, tx_db, tx_swing               -> txp, txn (ua[0], ua[1])
 *   RX amplifier (rx_la)     rx_en, rxp, rxn (ua[2], ua[3])             -> la_out, rx_sd
 *   RX samplers              rx_d, the PLL phases                        -> snap[9:0] (sample k on phase k)
 *   bias, DBG_ANA mux, VCTRL_EXT switch: no behavioral effect
 * CDR_FREQ_OFFSET_PPM != 0 stands in a free-running oscillator at 240 MHz x (1 + ppm) for the receiving
 * chip's own PLL (frequency-offset tests): the samplers then run on it.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_pma #(
    parameter real CDR_FREQ_OFFSET_PPM = 0.0
)(
    input  wire       clk_ref_24m,
    input  wire       bias_en,
    input  wire       pll_en,
    input  wire       pll_rst_n,
    input  wire [2:0] cp_isel,
    input  wire [3:0] vco_trim,
    output wire       clk_240m,
    output wire       clk_240m_rx,
    output wire       vctrl_hi,
    output wire       vctrl_lo,
    input  wire       tx_en,
    input  wire       tx_d,
    input  wire       tx_db,
    input  wire [1:0] tx_swing,
    output wire       txp,
    output wire       txn,
    input  wire       rx_en,
    input  wire       rxp,
    input  wire       rxn,
    output wire       la_out,
    output wire       rx_sd,
    input  wire       rx_d,
    output wire [9:0] snap,
    input  wire [4:0] dbg_en,
    input  wire       vext_en
);
    // ---- PLL
    wire [7:0] vco_control;
    wire       pll_clk;
    serdesphy_ana_pll u_pll (
        .clk_ref_24m  (clk_ref_24m),
        .rst_n        (pll_rst_n),
        .pll_rst      (1'b0),
        .pll_bypass   (1'b0),
        .enable       (pll_en && bias_en),
        .vco_trim     (vco_trim),
        .cp_current   (cp_isel[2] ? 2'd3 : cp_isel[1] ? 2'd2 : cp_isel[0] ? 2'd1 : 2'd0),
        .clk_240m_out (pll_clk),
        .pll_lock     (),
        .vco_control  (vco_control)
    );
    assign clk_240m = pll_clk;
    // the calibration window (serdesphy_pll_ctrl: 128 +- 16) as two comparator flags
    assign vctrl_hi = vco_control > 8'd144;
    assign vctrl_lo = vco_control < 8'd112;

    // ---- TX CML driver: the macro's flops drive the pair; off = both legs low
    assign txp = tx_en ? tx_d  : 1'b0;
    assign txn = tx_en ? tx_db : 1'b0;

    // ---- RX amplifier (continuous time; equal inputs hold the last state)
    serdesphy_ana_rx_differential_receiver u_rx (
        .clk             (clk_240m_rx),
        .rst_n           (1'b1),
        .enable          (rx_en && bias_en),
        .rxp             (rxp),
        .rxn             (rxn),
        .iso_en          (1'b0),
        .lpbk_en         (1'b0),
        .lpbk_txp        (1'b0),
        .lpbk_txn        (1'b0),
        .serial_data     (la_out),
        .signal_detected (rx_sd)
    );

    // ---- the RX sampling clock: this PLL, or the far chip's (frequency-offset tests)
    generate
        if (CDR_FREQ_OFFSET_PPM != 0.0) begin : g_rx_far_pll
            serdesphy_ana_cdr_vco #(
                .FREQ_OFFSET_PPM(CDR_FREQ_OFFSET_PPM)
            ) u_rx_far_pll (
                .rst_n       (pll_rst_n),
                .enable      (rx_en),
                .cdr_control (8'd128),
                .vco_out     (clk_240m_rx),
                .vco_ready   ()
            );
        end else begin : g_rx_pll
            assign clk_240m_rx = pll_clk;
        end
    endgenerate

    // ---- ten phase samplers
    serdesphy_ana_cdr_samplers u_samplers (
        .clk  (clk_240m_rx),
        .data (rx_d),
        .s    (snap)
    );

    wire _unused = &{tx_swing, dbg_en, vext_en, 1'b0};
endmodule

`default_nettype wire
