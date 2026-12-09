/*
 * serdesphy_digital: the hardened digital macro of the analog tile (analog/openlane/serdesphy_digital).
 *
 * The Tiny Tapeout digital pins (ui_in / uo_out / uio_*; pin map in docs/info.md section 3) and the ana_*
 * interface to the analog blocks. Everything here is synthesizable; the analog blocks are transistor
 * circuits next to it in the tile (src/project.v is the tile's stub; src/serdesphy_tile_model.v the RTL
 * model of the whole tile, with behavioral analog blocks, for the UVM regression).
 *
 * ua[] pins (analog, not through the macro): ua[0] TXP, ua[1] TXN, ua[2] RXP, ua[3] RXN, ua[4] DBG_ANA,
 * ua[5] VCTRL_EXT. The 24 MHz reference (ui_in[0]) goes on to the PLL's PFD (pll_ref).
 */
`default_nettype none

module serdesphy_digital (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    // analog interface
    output wire       pll_ref,      // the 24 MHz reference (ui_in[0]) to the PLL's PFD
    input  wire       clk_240m,     // PLL phase 0
    input  wire       clk_240m_rx,  // the RX samplers' phase 0 (the same net on silicon)
    input  wire [9:0] snap,         // sampler outputs
    input  wire       la_out,       // RX amplifier output
    input  wire       rx_sd,        // RX signal detect (tied high on silicon)
    input  wire       vctrl_hi,     // vctrl window flags (tied low on silicon)
    input  wire       vctrl_lo,
    output wire       bias_en,
    output wire       pll_en,
    output wire       pll_rst_n,
    output wire [2:0] cp_isel,
    output wire [3:0] vco_trim,
    output wire       tx_en,
    output wire       tx_d,
    output wire       tx_db,
    output wire [1:0] tx_swing,
    output wire       rx_en,
    output wire       rx_d,
    output wire [4:0] dbg_en,
    output wire       vext_en
);
    wire sda_out_internal, sda_oe_internal;
    wire pll_div16, rxbit_div16, fb_div, cdr_step, dbg_dig, dbg_ana_ctl;

    assign pll_ref    = ui_in[0];
    assign uio_out[0] = sda_out_internal;       // SDA
    assign uio_oe[0]  = sda_oe_internal;
    assign uio_oe[1]  = 1'b0;                   // SCL (input)
    assign uio_out[1] = 1'b0;
    assign uio_oe[6]  = 1'b0;                   // LPBK_EN (input)
    assign uio_out[6] = 1'b0;
    assign uio_oe[5:2]  = 4'b1111;              // PLL_DIV16, RXBIT_DIV16, FB_DIV, CDR_STEP
    assign uio_out[2]   = pll_div16;
    assign uio_out[3]   = rxbit_div16;
    assign uio_out[4]   = fb_div;
    assign uio_out[5]   = cdr_step;
    assign uio_oe[7]    = 1'b1;                 // DBG_DIG
    assign uio_out[7]   = dbg_dig;
    wire _unused = &{dbg_ana_ctl, uio_in[7], uio_in[5:2], 1'b0};

    serdesphy_top u_top (
        .clk_ref_24m (ui_in[0]),
        .rst_n       (ui_in[1]),
        .pll_lock    (uo_out[4]),
        .sda_in      (uio_in[0]),
        .sda_out     (sda_out_internal),
        .sda_oe      (sda_oe_internal),
        .scl         (uio_in[1]),
        .tx_data     (ui_in[5:2]),
        .tx_valid    (ui_in[6]),
        .rx_data     (uo_out[3:0]),
        .rx_valid    (uo_out[7]),
        .cdr_lock    (uo_out[5]),
        .prbs_err    (uo_out[6]),
        .test_mode   (ui_in[7]),
        .lpbk_en     (uio_in[6]),
        .dbg_ana     (dbg_ana_ctl),
        .pll_div16   (pll_div16),
        .rxbit_div16 (rxbit_div16),
        .fb_div      (fb_div),
        .cdr_step    (cdr_step),
        .dbg_dig     (dbg_dig),
        .tx_active   (),
        .tx_error    (),
        .rx_active   (),
        .rx_error    (),
        .rx_aligned  (),
        .phy_ready   (),
        .dvdd_ok     (ena),
        .avdd_ok     (ena),
        .ana_clk_240m_tx (clk_240m),
        .ana_clk_240m_rx (clk_240m_rx),
        .ana_snap        (snap),
        .ana_la_out      (la_out),
        .ana_rx_sd       (rx_sd),
        .ana_vctrl_hi    (vctrl_hi),
        .ana_vctrl_lo    (vctrl_lo),
        .ana_bias_en     (bias_en),
        .ana_pll_en      (pll_en),
        .ana_pll_rst_n   (pll_rst_n),
        .ana_cp_isel     (cp_isel),
        .ana_vco_trim    (vco_trim),
        .ana_tx_en       (tx_en),
        .ana_tx_d        (tx_d),
        .ana_tx_db       (tx_db),
        .ana_tx_swing    (tx_swing),
        .ana_rx_en       (rx_en),
        .ana_rx_d        (rx_d),
        .ana_dbg_en      (dbg_en),
        .ana_vext_en     (vext_en)
    );
endmodule

`default_nettype wire
