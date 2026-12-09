/*
 * RTL model of the whole analog tile, for the UVM regression (uvm_tb/filelist.f): the digital macro
 * (src/digital/serdesphy_digital.v, the same RTL that is hardened) wired to the behavioral analog blocks
 * (src/analog/serdesphy_pma.v) as the tile wires the real ones (analog/xschem/serdesphy_tile.sch).
 * src/project.v is the Tiny Tapeout stub of the same module (ports only; the tile is a custom GDS).
 */
`default_nettype none

module tt_um_raybello_serdesphy_top #(
    parameter real CDR_FREQ_OFFSET_PPM = 0.0
)(
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    inout  wire [7:0] ua,       // ua[0] TXP, ua[1] TXN, ua[2] RXP, ua[3] RXN, ua[4] DBG_ANA, ua[5] VCTRL_EXT
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    wire       pll_ref, clk_240m, clk_240m_rx, la_out, rx_sd, vctrl_hi, vctrl_lo;
    wire [9:0] snap;
    wire       bias_en, pll_en, pll_rst_n, tx_en, tx_d, tx_db, rx_en, rx_d, vext_en;
    wire [2:0] cp_isel;
    wire [3:0] vco_trim;
    wire [1:0] tx_swing;
    wire [4:0] dbg_en;
    wire       txp, txn;

    serdesphy_digital u_dig (
        .ui_in (ui_in), .uo_out (uo_out), .uio_in (uio_in), .uio_out (uio_out), .uio_oe (uio_oe), .ena (ena),
        .pll_ref (pll_ref), .clk_240m (clk_240m), .clk_240m_rx (clk_240m_rx), .snap (snap), .la_out (la_out), .rx_sd (rx_sd),
        .vctrl_hi (vctrl_hi), .vctrl_lo (vctrl_lo), .bias_en (bias_en), .pll_en (pll_en),
        .pll_rst_n (pll_rst_n), .cp_isel (cp_isel), .vco_trim (vco_trim), .tx_en (tx_en), .tx_d (tx_d),
        .tx_db (tx_db), .tx_swing (tx_swing), .rx_en (rx_en), .rx_d (rx_d), .dbg_en (dbg_en),
        .vext_en (vext_en)
    );

    serdesphy_pma #(.CDR_FREQ_OFFSET_PPM(CDR_FREQ_OFFSET_PPM)) u_ana (
        .clk_ref_24m (pll_ref), .bias_en (bias_en), .pll_en (pll_en), .pll_rst_n (pll_rst_n),
        .cp_isel (cp_isel), .vco_trim (vco_trim), .clk_240m (clk_240m), .clk_240m_rx (clk_240m_rx),
        .vctrl_hi (vctrl_hi), .vctrl_lo (vctrl_lo), .tx_en (tx_en), .tx_d (tx_d), .tx_db (tx_db),
        .tx_swing (tx_swing), .txp (txp), .txn (txn), .rx_en (rx_en), .rxp (ua[2]), .rxn (ua[3]),
        .la_out (la_out), .rx_sd (rx_sd), .rx_d (rx_d), .snap (snap), .dbg_en (dbg_en), .vext_en (vext_en)
    );

    assign ua[0] = txp;
    assign ua[1] = txn;
    assign ua[4] = 1'bz;
    assign ua[5] = 1'bz;
    assign ua[6] = 1'bz;
    assign ua[7] = 1'bz;

    wire _unused = &{clk, rst_n, 1'b0};
endmodule

`default_nettype wire
