/*
 * Copyright (c) 2024 raybello
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

/*
 * Tiny Tapeout stub of the analog tile (custom GDS: gds/tt_um_raybello_serdesphy_top.gds, lef/).
 *
 * The tile (analog/layout/gen/tile.py) holds the hardened digital macro serdesphy_digital
 * (src/digital/serdesphy_digital.v, macros/serdesphy_digital/) and the analog blocks of analog/xschem/:
 * pll, tx_cml, rx_la, rx_samplers, serdes_bias, dbg_mux and a dbg_tg switch (connectivity:
 * analog/layout/gen/tile_nets.py). The RTL model of the whole tile, for the UVM regression, is
 * src/serdesphy_tile_model.v (the same macro RTL with behavioral analog blocks).
 *
 *   ua[0] TXP, ua[1] TXN    CML outputs
 *   ua[2] RXP, ua[3] RXN    receiver inputs
 *   ua[4] DBG_ANA           analog debug mux (ANA_CONFIG.DBG_ANA_SEL), 220 kOhm source
 *   ua[5] VCTRL_EXT         VCO control node: sense, or force with ANA_CONFIG.VCTRL_EXT_EN
 */
module tt_um_raybello_serdesphy_top (
    input  wire       VGND,
    input  wire       VDPWR,    // 1.8 V supply
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    inout  wire [7:0] ua,       // Analog pins, ua[5:0] used
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

endmodule
