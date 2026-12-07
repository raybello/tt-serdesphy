/*
 * Copyright (c) 2024 Your Name
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

/*
 * Tiny Tapeout top level.
 *
 * Two pin maps (docs/implementation/03-ook-integration-plan.md, decision D2):
 *
 *  SERDESPHY_ANALOG_TILE defined (the UVM regression): the analog-tile pinout of docs/info.md 3.1.
 *    ua[0] TXP, ua[1] TXN (CML outputs), ua[2] RXP, ua[3] RXN (inputs), ua[4] DBG_ANA,
 *    ua[5] VCTRL_EXT; uio[2] PLL_DIV16, uio[3] RXBIT_DIV16, uio[4] FB_DIV, uio[5] CDR_STEP,
 *    uio[7] DBG_DIG (outputs); uio[0] SDA, uio[1] SCL, uio[6] LPBK_EN.
 *    In this RTL model the CML pair is a logic level on ua[0]/ua[1]; ua[4]/ua[5] are analog circuits
 *    (high impedance here).
 *
 *  not defined (the interim Tiny Tapeout *digital* flow in CI: gds / gl_test / cocotb test): the
 *    digital template has no ua port, so TX/RX stay on uio[2..5] and DBG on uio[7] as before.
 *    This map disappears at tile integration, when this file becomes the analog tile's LVS stub.
 */
module tt_um_raybello_serdesphy_top #(
    // CDR frequency offset in ppm for testing frequency acquisition
    // Default 0 = no offset. Override in testbench for offset testing.
    parameter real CDR_FREQ_OFFSET_PPM = 0.0
)(
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
`ifdef SERDESPHY_ANALOG_TILE
    inout  wire [7:0] ua,       // Analog pins, ua[5:0] used
`endif
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // SDA open-drain: sda_out is always 0, sda_oe pulls the bus low
  wire sda_out_internal;
  wire sda_oe_internal;
  assign uio_out[0] = sda_out_internal;
  assign uio_oe[0]  = sda_oe_internal;

  wire txp_w, txn_w, rxp_w, rxn_w, lpbk_en_w;
  wire dbg_ana_ctl;                       // DEBUG_ENABLE bit 3 (analog debug control)
  wire pll_div16, rxbit_div16, fb_div, cdr_step, dbg_dig;

  assign uio_oe[1]  = 1'b0;               // SCL (input)
  assign uio_out[1] = 1'b0;
  assign uio_oe[6]  = 1'b0;               // LPBK_EN (input)
  assign uio_out[6] = 1'b0;
  assign lpbk_en_w  = uio_in[6];

`ifdef SERDESPHY_ANALOG_TILE
  assign ua[0] = txp_w;
  assign ua[1] = txn_w;
  assign ua[4] = 1'bz;
  assign ua[5] = 1'bz;
  assign ua[6] = 1'bz;
  assign ua[7] = 1'bz;
  assign rxp_w = ua[2];
  assign rxn_w = ua[3];

  assign uio_oe[5:2]  = 4'b1111;          // PLL_DIV16, RXBIT_DIV16, FB_DIV, CDR_STEP
  assign uio_out[2]   = pll_div16;
  assign uio_out[3]   = rxbit_div16;
  assign uio_out[4]   = fb_div;
  assign uio_out[5]   = cdr_step;
  assign uio_oe[7]    = 1'b1;             // DBG_DIG
  assign uio_out[7]   = dbg_dig;
  wire _unused_tile = &{dbg_ana_ctl, uio_in[7:2], 1'b0};
`else
  assign uio_oe[3:2]  = 2'b11;            // TXP, TXN
  assign uio_out[2]   = txp_w;
  assign uio_out[3]   = txn_w;
  assign uio_oe[5:4]  = 2'b00;            // RXP, RXN
  assign uio_out[5:4] = 2'b00;
  assign rxp_w        = uio_in[4];
  assign rxn_w        = uio_in[5];
  assign uio_oe[7]    = 1'b1;             // DBG_ANA (debug control level)
  assign uio_out[7]   = dbg_ana_ctl;
  wire _unused_dig = &{pll_div16, rxbit_div16, fb_div, cdr_step, dbg_dig, uio_in[3:2], uio_in[7], 1'b0};
`endif

  serdesphy_top #(
    .CDR_FREQ_OFFSET_PPM(CDR_FREQ_OFFSET_PPM)
  ) u_top(
    // Reset & Clock
    .clk_ref_24m(ui_in[0]),     // 24 MHz reference clock
    .rst_n      (ui_in[1]),     // Active-low reset
    .pll_lock   (uo_out[4]),    // PLL lock indicator

    // CSR Interface - I2C with separate signals for open-drain handling
    .sda_in     (uio_in[0]),
    .sda_out    (sda_out_internal),
    .sda_oe     (sda_oe_internal),
    .scl        (uio_in[1]),

    // Transmit
    .tx_data    (ui_in[5:2]),
    .tx_valid   (ui_in[6]),
    .txp        (txp_w),
    .txn        (txn_w),

    // Receive
    .rx_data    (uo_out[3:0]),
    .rx_valid   (uo_out[7]),
    .cdr_lock   (uo_out[5]),
    .prbs_err   (uo_out[6]),
    .rxp        (rxp_w),
    .rxn        (rxn_w),

    // Configuration and debug
    .test_mode  (ui_in[7]),
    .lpbk_en    (lpbk_en_w),
    .dbg_ana    (dbg_ana_ctl),
    .pll_div16  (pll_div16),
    .rxbit_div16(rxbit_div16),
    .fb_div     (fb_div),
    .cdr_step   (cdr_step),
    .dbg_dig    (dbg_dig),

    // Power Monitoring
    .dvdd_ok    (ena),
    .avdd_ok    (ena)
  );

  // List all unused inputs to prevent warnings
  wire _unused = &{clk, rst_n, 1'b0};

endmodule
